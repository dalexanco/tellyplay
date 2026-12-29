"""Enchaîne analyse, copie, lancement et suivi de la lecture."""

import subprocess
import threading
import time
from pathlib import Path

from . import media
from .catt import RECEIVER_APP, START_REFUSED, CastProcess, Catt, CattError, hms
from .config import Config
from .media import Analysis, Cancelled, MediaError
from .store import Store

ACTIVE = ("analyzing", "converting", "starting", "playing", "paused")


class PlayerError(Exception):
    pass


class _Job:
    def __init__(self, path: str, device: dict, at: float | None, audio: int, convert: bool):
        self.path, self.device, self.at, self.audio, self.convert = path, device, at, audio, convert
        self.cancel = threading.Event()  # abandonner dès que possible
        self.stopping = False  # arrêt demandé : la sortie de catt n'est pas une coupure
        self.thread: threading.Thread | None = None


class Player:
    """Une seule lecture à la fois. Chaque lecture vit dans son propre thread."""

    def __init__(self, cfg: Config, store: Store, catt: Catt | None = None):
        self.cfg, self.store = cfg, store
        self.catt = catt or Catt(cfg.catt)
        self._lock = threading.RLock()  # protège l'état
        self._start_lock = threading.Lock()  # un lancement à la fois
        self._tv = threading.Lock()  # une commande à la fois : un relevé périmé n'écrase pas un saut
        self._job: _Job | None = None
        self._state: dict = {"phase": "idle"}
        self._seen_at = 0.0

    # Lecture de l'état
    def status(self) -> dict:
        with self._lock:
            state = dict(self._state)
            if state["phase"] == "playing":
                state["position"] = self._position()
            return state

    def _position(self) -> float:
        """Position estimée entre deux relevés."""
        position = self._state.get("position", 0.0)
        if self._state["phase"] == "playing":
            position += time.monotonic() - self._seen_at
        duration = self._state.get("duration") or position
        return round(min(position, duration), 1)

    def _set(self, job: _Job, **values) -> None:
        with self._lock:
            if self._job is job:
                self._state.update(values)

    # Commandes
    def play(self, path: str, ip: str | None = None, at: float | None = None, audio: int | None = None, convert=True):
        """`at` à None : reprendre à la dernière position relevée."""
        path = media.canonical(path)
        if not Path(path).is_file():
            raise PlayerError("Fichier introuvable")
        device = self.store.choose_device(ip) if ip else self.store.device
        if not device:
            raise PlayerError("Aucune TV choisie")
        if audio is None:
            audio = self.store.file(path).get("audio", 0)
        with self._start_lock:
            self._abandon()
            job = _Job(path, device, at, audio, convert)
            with self._lock:
                self._job = job
                self._state = {"phase": "analyzing", "path": path, "title": media.clean_title(path), "device": device}
            job.thread = threading.Thread(target=self._run, args=(job,), daemon=True)
            job.thread.start()

    def _abandon(self) -> None:
        """Libère la lecture en cours, position gardée, sans fermer l'app de la TV : la suivante la remplace."""
        job = self._job
        if job and job.thread and job.thread.is_alive():
            job.cancel.set()
            job.thread.join(30)
            if job.thread.is_alive():
                raise PlayerError("La lecture précédente ne s'arrête pas")

    def close(self) -> None:
        with self._start_lock:
            self._abandon()

    def wait(self, timeout: float | None = None) -> None:
        if self._job and self._job.thread:
            self._job.thread.join(timeout)

    def control(self, action: str, value: float | None = None) -> None:
        with self._lock:
            job, phase = self._job, self._state["phase"]
        if not job or phase not in ACTIVE:
            raise PlayerError("Aucune lecture en cours")
        if action == "stop":
            return self._stop(job, phase)
        if phase not in ("playing", "paused"):
            raise PlayerError("La lecture n'a pas encore démarré")
        ip = job.device["ip"]
        try:
            with self._tv:
                if action == "pause":
                    self.catt.pause(ip)
                    self._set(job, position=self._position(), phase="paused")
                elif action == "resume":
                    self.catt.resume(ip)
                    self._seen(job, self._position(), "playing")
                elif action in ("seek", "skip"):
                    if value is None:
                        raise PlayerError("Position manquante")
                    target = value if action == "seek" else self._position() + value
                    limit = (self._state.get("duration") or target + 1) - 1
                    target = max(0.0, min(target, limit))
                    self.catt.seek(ip, target)
                    self._seen(job, target, self._state["phase"])
                else:
                    raise PlayerError("Commande inconnue")
        except CattError as err:
            self.store.log("La TV n'a pas répondu à la commande", f"{action} : {err}", "warn")
            raise PlayerError("La TV n'a pas répondu") from err
        self.store.update_file(job.path, position=self._position())

    def _stop(self, job: _Job, phase: str) -> None:
        job.stopping = True
        if phase in ("playing", "paused"):
            try:
                with self._tv:
                    self.catt.stop(job.device["ip"])
            except CattError as err:
                self.store.log("La TV n'a pas confirmé l'arrêt", str(err), "warn")
            job.thread.join(5)  # catt sort normalement tout seul
        job.cancel.set()
        job.thread.join(30)

    # Déroulé d'une lecture
    def _run(self, job: _Job) -> None:
        try:
            info = media.analyze(job.path, self.cfg, job.audio)
            file = self._prepare(job, info)
            self._cast(job, info, file)
        except Cancelled:
            self._set(job, phase="idle")
            self.store.log(f"Préparation annulée : {Path(job.path).name}")
        except (MediaError, CattError) as err:
            self._fail(job, "error", str(err), getattr(err, "detail", ""))
        except Exception as err:  # un bug ne doit pas laisser la fenêtre bloquée sur « en cours »
            self._fail(job, "error", "Erreur interne", f"{type(err).__name__} : {err}")

    def _fail(self, job: _Job, phase: str, message: str, detail: str = "") -> None:
        self._set(job, phase=phase, message=message)
        self.store.log(message, detail, "error")

    def _prepare(self, job: _Job, info: Analysis) -> str:
        if info.verdict == "unsupported":
            blocking = next(c for c in info.checks if c.blocking)
            raise MediaError("Vidéo non prise en charge", f"{Path(job.path).name} : {blocking.found}")
        self.store.update_file(
            job.path, title=info.title, duration=info.duration, audio=job.audio, verdict=info.verdict
        )
        self._set(job, title=info.title, duration=info.duration, audio=job.audio)
        if info.verdict == "compatible":
            return job.path
        if not job.convert:
            self.store.log("Envoi sans conversion, la TV peut le refuser", Path(job.path).name, "warn")
            return job.path
        copy = media.copy_path(job.path, job.audio, self.cfg)
        if not copy.exists():
            self._set(job, phase="converting", progress=0.0)
            fixes = ", ".join(f"{c.name.lower()} : {c.fix.lower()}" for c in info.checks if c.fix)
            self.store.log(f"Préparation d'une copie : {info.title}", fixes)
            media.convert(info, self.cfg, lambda p: self._set(job, progress=round(p, 3)), job.cancel)
            self.store.log("Copie prête", str(copy))
        return str(copy)

    def _cast(self, job: _Job, info: Analysis, file: str) -> None:
        start = job.at if job.at is not None else self.store.file(job.path).get("position", 0)
        start = max(0.0, min(float(start), max(0.0, info.duration - 1)))
        for attempt in range(1, self.cfg.start_attempts + 1):
            if job.cancel.is_set():
                raise Cancelled
            self._set(job, phase="starting", attempt=attempt, position=start)
            proc = self.catt.cast(job.device["ip"], file, info.title, start)
            keep_awake = self._keep_awake(proc.pid)
            try:
                played = self._follow(job, proc)
                code = proc.exit_code()
            finally:
                output = proc.close()
                if keep_awake:
                    keep_awake.terminate()
                    keep_awake.wait()
            if not played and START_REFUSED in output and attempt < self.cfg.start_attempts:
                self.store.log("La TV a refusé d'ouvrir le lecteur, nouvel essai", output.splitlines()[-1], "warn")
                job.cancel.wait(self.cfg.retry_seconds)
                continue
            return self._conclude(job, info, played, code, output)

    @staticmethod
    def _keep_awake(pid: int) -> subprocess.Popen | None:
        """Un Mac qui s'endort ne sert plus le fichier."""
        try:
            return subprocess.Popen(["/usr/bin/caffeinate", "-i", "-w", str(pid)])
        except OSError:
            return None

    def _seen(self, job: _Job, position: float, phase: str) -> None:
        with self._lock:
            self._seen_at = time.monotonic()
            self._set(job, position=float(position), phase=phase)

    def _follow(self, job: _Job, proc: CastProcess) -> bool:
        """Relève la position jusqu'à la fin de catt. Rend vrai si la lecture a réellement démarré."""
        played = False
        while not self._pause_between_polls(job, proc, played):
            with self._tv:
                try:
                    now = self.catt.info(job.device["ip"])
                except (CattError, ValueError):
                    continue  # un relevé manqué n'est pas une coupure
                ours = now.get("app_id") == RECEIVER_APP and str(now.get("content_id")).endswith("?loaded_from_catt")
                state = now.get("player_state")
                if not ours or state not in ("PLAYING", "PAUSED", "BUFFERING") or job.cancel.is_set():
                    continue
                if not played and state == "BUFFERING":
                    continue
                position = float(now.get("current_time") or 0)
                self._seen(job, position, "paused" if state == "PAUSED" else "playing")
            if not played:
                played = True
                self.store.log(f"Lecture lancée sur {job.device['name']}", f"position {hms(position)}")
            self.store.update_file(job.path, position=position, watched=time.time())
        if played:
            self.store.update_file(job.path, position=self._final_position())
        return played

    def _pause_between_polls(self, job: _Job, proc: CastProcess, played: bool) -> bool:
        """Attend le prochain relevé. Rend vrai s'il n'y a plus rien à suivre."""
        until = time.monotonic() + (self.cfg.poll_seconds if played else min(1.0, self.cfg.poll_seconds))
        while (left := until - time.monotonic()) > 0:
            if job.cancel.is_set() or proc.wait(min(0.2, left)):
                return True
        return job.cancel.is_set() or proc.exit_code() is not None

    def _final_position(self) -> float:
        with self._lock:
            return self._position()

    def _conclude(self, job: _Job, info: Analysis, played: bool, code: int | None, output: str) -> None:
        position = self._final_position()
        last_line = output.splitlines()[-1] if output else "aucune sortie"
        detail = f"catt : code {code}, {last_line}"
        if job.cancel.is_set() or job.stopping:
            self._set(job, phase="stopped", position=position)
            self.store.log("Lecture arrêtée", f"position {hms(position)}")
        elif not played and code == 0:
            self._fail(job, "rejected", "La TV n'a pas pu lire ce fichier", detail)
        elif not played:
            self._fail(job, "error", "La lecture n'a pas démarré", detail)
        elif info.duration and position >= info.duration - max(10.0, self.cfg.poll_seconds):
            self.store.update_file(job.path, position=0)
            self._set(job, phase="finished", position=info.duration)
            self.store.log(f"Lecture terminée : {info.title}")
        else:
            self._set(job, position=position)
            self._fail(job, "cut", f"Lecture coupée, position gardée à {hms(position)}", detail)
