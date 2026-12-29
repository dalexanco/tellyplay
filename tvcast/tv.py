"""Seul module qui parle à la TV, avec pychromecast."""

import socket
import threading
import time
from uuid import UUID

import pychromecast
from pychromecast.config import APP_MEDIA_RECEIVER
from pychromecast.controllers.media import MEDIA_PLAYER_ERROR_CODES, MediaStatusListener
from pychromecast.controllers.receiver import CastStatusListener
from pychromecast.dial import get_device_info
from pychromecast.discovery import CastBrowser, SimpleCastListener
from pychromecast.error import PyChromecastError, RequestFailed
from pychromecast.models import CastInfo, HostServiceInfo
from pychromecast.response_handler import WaitResponse
from pychromecast.socket_client import ConnectionStatusListener

from .fileserver import FileServer

MEDIA_NAMESPACE = "urn:x-cast:com.google.cast.media"
ACTIVE_STATES = ("PLAYING", "PAUSED", "BUFFERING")


class TvError(Exception):
    pass


class StartRefused(TvError):
    """La TV n'a pas voulu ouvrir le lecteur. Intermittent : à retenter."""


def hms(seconds: float) -> str:
    s = max(0, int(seconds))
    return f"{s // 3600:02}:{s % 3600 // 60:02}:{s % 60:02}"


def local_address(ip: str) -> str:
    """Adresse de ce Mac vue par la TV. Un « connect » UDP n'envoie rien."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect((ip, 9))
        return s.getsockname()[0]


class Session(MediaStatusListener, CastStatusListener, ConnectionStatusListener):
    """Une lecture : la connexion à la TV, le fichier servi et ce que la TV en dit.

    La TV annonce elle-même ses changements. `ended` reste None tant que la lecture vit, puis vaut
    « finished », « rejected », « stopped » (télécommande), « closed » (app fermée ou remplacée),
    « failed » ou « lost ». Un état inconnu ou une connexion perdue ne sont pas une fin : on patiente `grace` secondes.
    """

    def __init__(self, device: dict, file: str, title: str, at: float, grace: float, start_timeout: float, connect_timeout: float):
        self._changed = threading.Condition()
        self._grace, self._start_timeout = grace, start_timeout
        self._position, self._position_at = float(at), time.monotonic()
        self._state = "LOADING"
        self._absent_since: float | None = None
        self._loaded = False
        self._closing = False
        self.started = False
        self.ended: str | None = None
        self.detail = ""
        self._server: FileServer | None = None
        self._cast = self._connect(device, connect_timeout)
        try:
            self._open_receiver()
            self._load(device, file, title, at)
        except PyChromecastError as err:
            self.close()
            raise TvError(f"{type(err).__name__} : {err}") from err
        except BaseException:
            self.close()
            raise

    # Mise en route
    @staticmethod
    def _connect(device: dict, timeout: float) -> pychromecast.Chromecast:
        uuid, name, model, kind = (device.get(k) for k in ("uuid", "name", "model", "type"))
        if not uuid or not kind:  # TV donnée par son adresse seulement
            found = get_device_info(device["ip"])
            if not found:
                raise TvError(f"Aucune TV à l'adresse {device['ip']}")
            uuid, name, model, kind = str(found.uuid), found.friendly_name, found.model_name, found.cast_type
        port = device.get("port") or 8009
        info = CastInfo({HostServiceInfo(device["ip"], port)}, UUID(uuid), model, name, device["ip"], port, kind, None)
        cast = pychromecast.Chromecast(info, timeout=10, retry_wait=2)
        try:
            cast.wait(timeout=timeout)
        except PyChromecastError as err:
            _disconnect(cast)
            raise TvError(f"La TV {name or device['ip']} ne répond pas") from err
        return cast

    def _open_receiver(self) -> None:
        cast = self._cast
        try:
            cast.start_app(APP_MEDIA_RECEIVER, timeout=20)
        except RequestFailed as err:
            raise StartRefused(str(err)) from err
        deadline = time.monotonic() + 20
        while not self._receiver_ready():
            if time.monotonic() > deadline:
                raise StartRefused("Le lecteur de la TV ne s'est pas ouvert")
            time.sleep(0.05)
        # Sinon pychromecast rouvre le lecteur sur la TV à la moindre demande d'état,
        # y compris quand l'utilisateur vient d'en sortir avec sa télécommande.
        cast.media_controller.supporting_app_id = None

    def _receiver_ready(self) -> bool:
        status = self._cast.status
        return bool(status and status.app_id == APP_MEDIA_RECEIVER and MEDIA_NAMESPACE in status.namespaces)

    def _load(self, device: dict, file: str, title: str, at: float) -> None:
        self._server = FileServer(file, local_address(device["ip"]))
        self._cast.media_controller.register_status_listener(self)
        self._cast.register_status_listener(self)
        self._cast.register_connection_listener(self)
        self._load_until = time.monotonic() + self._start_timeout
        self._loaded = True
        self._cast.media_controller.play_media(
            self._server.url,
            self._server.content_type,
            title=title,
            current_time=at,
            stream_type="BUFFERED",
            callback_function=self._load_answer,
        )

    # Annonces de la TV (thread de pychromecast)
    def _load_answer(self, sent: bool, response: dict | None) -> None:
        kind = (response or {}).get("type")
        if kind in ("LOAD_FAILED", "LOAD_CANCELLED", "INVALID_REQUEST", "ERROR"):
            code = (response or {}).get("detailedErrorCode")
            self._end("rejected", f"{kind} {_code(code)}".strip())

    def load_media_failed(self, queue_item_id: int, error_code: int) -> None:
        self._end("rejected", f"LOAD_FAILED {_code(error_code)}")

    def new_media_status(self, status) -> None:
        with self._changed:
            state, ours = status.player_state, self._server and status.content_id == self._server.url
            if self.ended or self._closing:
                return
            if not ours:
                if self.started and status.content_id and state in ACTIVE_STATES:
                    self._end("closed", "une autre vidéo a été lancée sur la TV")
                elif self.started:
                    self._absent(state)
                return
            if state in ACTIVE_STATES:
                self._position, self._position_at = float(status.current_time or 0), time.monotonic()
                self._state, self._absent_since = state, None
                self.started = self.started or state != "BUFFERING"
                self._changed.notify_all()
                return
            reason = status.idle_reason if state == "IDLE" else None
            if reason == "FINISHED":
                self._end("finished", "IDLE FINISHED")
            elif reason == "ERROR":
                self._end("failed" if self.started else "rejected", "IDLE ERROR")
            elif reason == "CANCELLED":
                self._end("stopped", "IDLE CANCELLED")
            elif reason == "INTERRUPTED":
                self._end("closed", "IDLE INTERRUPTED")
            else:
                self._absent(state)

    def new_cast_status(self, status) -> None:
        if self._loaded and status and status.app_id != APP_MEDIA_RECEIVER:
            self._end("closed", f"app active sur la TV : {status.display_name or status.app_id or 'aucune'}")

    def new_connection_status(self, status) -> None:
        if status.status in ("LOST", "FAILED", "DISCONNECTED"):
            with self._changed:
                self._absent(f"connexion {status.status}")

    def _absent(self, why: str) -> None:
        with self._changed:
            if self._absent_since is None and not self.ended and not self._closing:
                self._freeze()
                self._absent_since = time.monotonic()
                self.detail = why

    def _freeze(self) -> None:
        self._position, self._position_at = self.position(), time.monotonic()
        if self._state == "PLAYING":
            self._state = "BUFFERING"

    def _end(self, reason: str, detail: str) -> None:
        with self._changed:
            if self.ended or self._closing:
                return
            self._freeze()
            self.ended, self.detail = reason, detail
            self._changed.notify_all()

    # Suivi
    def position(self) -> float:
        with self._changed:
            if self._state == "PLAYING":
                return self._position + time.monotonic() - self._position_at
            return self._position

    @property
    def paused(self) -> bool:
        return self._state == "PAUSED"

    @property
    def requests(self) -> int:
        return self._server.requests if self._server else 0

    def wait(self, seconds: float) -> None:
        """Rend la main au premier changement, ou après `seconds`. Constate aussi les absences trop longues."""
        with self._changed:
            if not self.ended:
                self._changed.wait(seconds)
            now = time.monotonic()
            if self._absent_since and now - self._absent_since > self._grace:
                self._end("lost", f"{self.detail}, sans retour en {self._grace:.0f} s")
            elif not self.started and now > self._load_until:
                self._end("rejected", f"aucune image en {self._start_timeout:.0f} s, état {self._state}")

    def refresh(self) -> None:
        """Demande une position fraîche ; la réponse arrive par new_media_status."""
        if self._receiver_ready():
            try:
                self._cast.media_controller.update_status()
            except PyChromecastError:
                pass  # déconnexion : new_connection_status s'en occupe

    # Commandes
    def _command(self, name: str, *args) -> None:
        if self.ended or not self._receiver_ready():
            raise TvError("La lecture n'est plus active sur la TV")
        try:
            getattr(self._cast.media_controller, name)(*args, timeout=8)
        except PyChromecastError as err:
            raise TvError(f"{type(err).__name__} : {err}") from err

    def pause(self) -> None:
        self._command("pause")

    def resume(self) -> None:
        self._command("play")

    def seek(self, position: float) -> None:
        self._command("seek", float(position))

    def stop(self, quit_app: bool) -> None:
        """Arrête la vidéo. `quit_app` ramène la TV à son accueil."""
        with self._changed:
            if self.ended:
                return
            self._freeze()
            self._closing = True
        try:
            if quit_app and self._receiver_ready():
                self._cast.quit_app(timeout=8)
            elif self._receiver_ready():
                self._cast.media_controller.stop(timeout=8)
        except PyChromecastError as err:
            raise TvError(f"{type(err).__name__} : {err}") from err

    def close(self) -> None:
        with self._changed:
            self._closing = True
        _disconnect(self._cast)
        if self._server:
            self._server.close()


def _code(code: int | None) -> str:
    return f"{code} {MEDIA_PLAYER_ERROR_CODES.get(code, '')}".strip() if code is not None else ""


def _disconnect(cast: pychromecast.Chromecast) -> None:
    try:
        cast.disconnect(timeout=5)
    except (TimeoutError, RuntimeError):
        pass  # thread jamais lancé, ou qui finira seul


class Tv:
    def __init__(self, grace=30.0, start_timeout=45.0, connect_timeout=15.0, scan_seconds=5.0):
        self.grace, self.start_timeout = grace, start_timeout
        self.connect_timeout, self.scan_seconds = connect_timeout, scan_seconds

    def scan(self, known: list[str] = ()) -> list[dict]:
        """Écoute le réseau (mDNS) et interroge les adresses déjà connues.

        L'annonce mDNS d'une TV se perd parfois : si rien ne vient, on insiste une seconde fois.
        """
        browser = CastBrowser(SimpleCastListener(), pychromecast.create_zeroconf(), list(known) or None)
        browser.start_discovery()
        try:
            time.sleep(self.scan_seconds)
            if not browser.devices:
                time.sleep(self.scan_seconds)
            found = list(browser.devices.values())
        finally:
            browser.stop_discovery()
        return sorted(
            (
                {
                    "ip": d.host,
                    "port": d.port,
                    "name": d.friendly_name or d.host,
                    "model": d.model_name or "",
                    "uuid": str(d.uuid),
                    "type": d.cast_type or "cast",
                }
                for d in found
                if d.cast_type not in ("audio", "group")
            ),
            key=lambda d: d["name"],
        )

    def cast(self, device: dict, file: str, title: str, at: float) -> Session:
        return Session(device, file, title, at, self.grace, self.start_timeout, self.connect_timeout)
