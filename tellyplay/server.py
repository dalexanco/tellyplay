"""The daemon's local HTTP API."""

import json
import re
import signal
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import media
from .config import HOST, Config
from .installer import Installer, InstallError
from .media import MediaError
from .player import ACTIVE, Player, PlayerError
from .store import Store
from .tv import TvError

_LOCAL = re.compile(r"(127\.0\.0\.1|localhost)(:\d+)?")
_LOCAL_ORIGIN = re.compile(r"https?://(127\.0\.0\.1|localhost)(:\d+)?")


class ApiError(Exception):
    def __init__(self, status: int, message: str, detail: str = ""):
        super().__init__(message)
        self.status, self.detail = status, detail


class App:
    """The routes, independent of HTTP."""

    def __init__(self, cfg: Config, store: Store | None = None, player: Player | None = None):
        self.cfg = cfg
        self.store = store or Store(cfg.data_dir)
        self.player = player or Player(cfg, self.store)
        self.installer = Installer(cfg, self.store.log)
        self._scan = threading.Lock()
        self._analyzed: set[str] = set()
        self.routes = {
            ("GET", "/status"): self.status,
            ("GET", "/recents"): self.recents,
            ("GET", "/frame"): self.frame,
            ("GET", "/events"): self.events,
            ("GET", "/cache"): lambda _: media.cache_size(self.cfg),
            ("DELETE", "/cache"): self.clear_cache,
            ("DELETE", "/recents"): self.forget,
            ("POST", "/analyze"): self.analyze,
            ("POST", "/play"): self.play,
            ("POST", "/control"): self.control,
            ("POST", "/device"): self.device,
            ("POST", "/rescan"): self.rescan,
            ("POST", "/install"): self.install,
            ("DELETE", "/install"): self.cancel_install,
        }

    def status(self, _=None) -> dict:
        return {
            "tools": self.cfg.tools(),
            "install": self.installer.status(),
            "device": self.store.device,
            "devices": self.store.devices,
            "scanning": self._scan.locked(),
            "playback": self.player.status(),
        }

    def _is_ready(self, path: str, audio: int, verdict: str | None) -> bool:
        return verdict == "compatible" or media.copy_path(path, audio, self.cfg).exists()

    def recents(self, _) -> dict:
        items = []
        for path, f in self.store.files().items():
            if f.get("position", 0) <= 0:
                continue
            exists = Path(path).is_file()
            ready = exists and self._is_ready(path, f.get("audio", 0), f.get("verdict"))
            items.append({"path": path, **f, "exists": exists, "ready": ready})
        return {"files": sorted(items, key=lambda i: i.get("watched", 0), reverse=True)}

    def analyze(self, body: dict) -> dict:
        path = media.canonical(_text(body, "path"))
        saved = self.store.file(path)
        audio = _number(body, "audio", saved.get("audio", 0))
        info = media.analyze(path, self.cfg, int(audio))
        self._analyzed.add(path)
        return {
            **info.as_dict(),
            "position": saved.get("position", 0),
            "ready": self._is_ready(path, info.audio_index, info.verdict),
        }

    def play(self, body: dict) -> dict:
        audio = _number(body, "audio")
        self.player.play(
            _text(body, "path"),
            ip=body.get("device"),
            at=_number(body, "at"),
            audio=None if audio is None else int(audio),
            convert=body.get("convert", True) is not False,
        )
        return self.status()

    def control(self, body: dict) -> dict:
        self.player.control(_text(body, "action"), _number(body, "value"))
        return self.status()

    def device(self, body: dict) -> dict:
        if self.player.status()["phase"] in ACTIVE:
            raise ApiError(409, "Arrête la lecture avant de changer de TV")
        self.store.choose_device(_text(body, "ip"))
        return self.status()

    def rescan(self, _) -> dict:
        if not self._scan.acquire(blocking=False):
            raise ApiError(409, "Recherche déjà en cours")
        try:
            devices = self.player.tv.scan([d["ip"] for d in self.store.devices])
        except (TvError, OSError) as err:
            self.store.log("La recherche de TV a échoué", str(err), "error")
            raise ApiError(502, "La recherche de TV a échoué", str(err)) from err
        finally:
            self._scan.release()
        self.store.set_devices(devices)
        self.store.log(f"Recherche : {len(devices)} TV", ", ".join(f"{d['name']} ({d['ip']})" for d in devices))
        return {**self.status(), "found": len(devices)}

    def install(self, _) -> dict:
        """The command is fixed: nothing in the request is read."""
        self.installer.start()
        return self.status()

    def cancel_install(self, _) -> dict:
        self.installer.cancel()
        return self.status()

    def events(self, query: dict) -> dict:
        return {"events": self.store.events(int(_number(query, "since", 0)))}

    def frame(self, query: dict) -> bytes:
        path = media.canonical(_text(query, "path"))
        # Limited to files already analyzed or played: this route does not open arbitrary paths.
        if not (path in self._analyzed or self.store.file(path)) or not Path(path).is_file():
            raise ApiError(404, "Fichier inconnu")
        return media.frame(path, _number(query, "at", self.store.file(path).get("position", 0)), self.cfg)

    def forget(self, body: dict) -> dict:
        self.store.forget(_text(body, "path"))
        return self.recents({})

    def clear_cache(self, _) -> dict:
        if self.player.status()["phase"] in ACTIVE:
            raise ApiError(409, "Une lecture est en cours")
        media.clear_cache(self.cfg)
        self.store.log("Copies converties supprimées")
        return media.cache_size(self.cfg)


def _text(body: dict, key: str) -> str:
    value = body.get(key)
    if not isinstance(value, str) or not value:
        raise ApiError(400, f"Champ « {key} » manquant")
    return value


def _number(body: dict, key: str, default: float | None = None) -> float | None:
    value = body.get(key)
    if value is None:
        return default
    try:
        return float(value)
    except (TypeError, ValueError) as err:
        raise ApiError(400, f"Champ « {key} » invalide") from err


def make_server(app: App, port: int) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def _allowed(self) -> bool:
            """A site open in the browser must not be able to control the TV."""
            origin = self.headers.get("Origin")
            return (
                _LOCAL.fullmatch(self.headers.get("Host", "")) is not None
                and (origin is None or _LOCAL_ORIGIN.fullmatch(origin) is not None)
                and self.headers.get("Sec-Fetch-Site") != "cross-site"
            )

        def _send(self, status: int, body: bytes = b"", kind: str = "application/json") -> None:
            self.send_response(status)
            origin = self.headers.get("Origin")
            if origin and _LOCAL_ORIGIN.fullmatch(origin):
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE")
                self.send_header("Vary", "Origin")
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status: int, value: dict) -> None:
            self._send(status, json.dumps(value, ensure_ascii=False).encode())

        def _handle(self) -> None:
            length = self.headers.get("Content-Length") or "0"
            raw = self.rfile.read(min(int(length), 1_000_000)) if length.isdigit() else b""
            if not self._allowed():
                return self._json(403, {"error": "Accès refusé"})
            url = urlsplit(self.path)
            route = app.routes.get((self.command, url.path))
            if not route:
                return self._json(404, {"error": "Route inconnue"})
            try:
                if self.command == "GET":
                    args = {k: v[-1] for k, v in parse_qs(url.query).items()}
                else:
                    args = json.loads(raw or b"{}")
                    if not isinstance(args, dict):
                        raise ApiError(400, "Objet JSON attendu")
                result = route(args)
            except ApiError as err:
                return self._json(err.status, {"error": str(err), "detail": err.detail})
            except MediaError as err:
                return self._json(422, {"error": str(err), "detail": err.detail})
            except (PlayerError, InstallError) as err:
                return self._json(409, {"error": str(err)})
            except json.JSONDecodeError:
                return self._json(400, {"error": "JSON invalide"})
            except Exception as err:
                app.store.log("Erreur interne", f"{self.command} {url.path} : {type(err).__name__} : {err}", "error")
                return self._json(500, {"error": "Erreur interne"})
            if isinstance(result, bytes):
                return self._send(200, result, "image/jpeg")
            return self._json(200, result)

        do_GET = do_POST = do_DELETE = _handle

        def do_OPTIONS(self) -> None:
            self._send(204 if self._allowed() else 403)

        def log_message(self, *args) -> None:
            pass

    return ThreadingHTTPServer((HOST, port), Handler)


def serve(cfg: Config, attached: bool = False) -> None:
    """`attached`: stop along with the program that started us."""
    app = App(cfg)
    server = make_server(app, cfg.port)

    def stop(*_) -> None:
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    if attached:
        # The input pipe closes when the app goes away, even if it crashes: no orphan.
        threading.Thread(target=lambda: (sys.stdin.buffer.read(), stop()), daemon=True).start()
    missing = cfg.missing()
    app.store.log(
        "Daemon démarré",
        f"{HOST}:{cfg.port}" + (f", introuvable : {', '.join(missing)}" if missing else ""),
        "warn" if missing else "info",
    )
    try:
        server.serve_forever()
    finally:
        app.installer.cancel()
        app.player.close()
        app.store.log("Daemon arrêté")
