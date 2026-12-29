"""Enchaîne analyse, copie, lancement et suivi de la lecture."""

import os
import subprocess
import threading
import time
from pathlib import Path

from . import media
from .config import Config
from .media import Analysis, Cancelled, MediaError
from .store import Store
from .tv import Session, StartRefused, Tv, TvError, hms

ACTIVE = ("analyzing", "converting", "starting", "playing", "paused")


class PlayerError(Exception):
    pass


class _Job:
    def __init__(self, path: str, device: dict, at: float | None, audio: int, convert: bool):
        self.path, self.device, self.at, self.audio, self.convert = path, device, at, audio, convert
        self.cancel = threading.Event()  # abandonner dès que possible
        self.quit_app = False  # à l'arrêt, ramener la TV à son accueil
        self.session: Session | None = None
        self.thread: threading.Thread | None = None


class Player:
    """Une seule lecture à la fois. Chaque lecture vit dans son propre thread."""

    def __init__(self, cfg: Config, store: Store, tv: Tv | None = None):
        self.cfg, self.store = cfg, store
        self.tv = tv or Tv()
        self._lock = threading.RLock()  # protège l'état
        self._start_lock = threading.Lock()  # un lancement à la fois
        self._job: _Job | None = None
        self._state: dict = {"phase": "idle"}

    # Lecture de l'état
    def status(self) -> dict:
        with self._lock:
            state, job = dict(self._state), self._job
            session = job.session if job else None
            if session and state["phase"] in ("playing", "paused"):
                state["phase"] = "paused" if session.paused else "playing"
                state["position"] = self._position(job)
            return state

    def _position(self, job: _Job) -> float:
        position = job.session.position() if job.session else self._state.get("position", 0.0)
        return round(max(0.0, min(position, self._state.get("duration") or position)), 1)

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
                self._state["position"] = at if at is not None else self.store.file(path).get("position", 0)
            job.thread = threading.Thread(target=self._run, args=(job,), daemon=True)
            job.thread.start()

    def _abandon(self) -> None:
        """Arrête la lecture en cours, position gardée, sans fermer l'app de la TV : la suivante la réutilise."""
        job = self._job
        if job and job.thread and job.thread.is_alive():
            job.cancel.set()
            job.thread.join(30)
            if job.thread.is_alive():
                raise PlayerError("La lecture précédente ne s'arrête pas")

    def close(self) -> None:
        """Avant de s'arrêter : le fichier ne sera plus servi, autant rendre la TV."""
        with self._start_lock:
            if self._job:
                self._job.quit_app = True
            self._abandon()

    def wait(self, timeout: float | None = None) -> None:
        if self._job and self._job.thread:
            self._job.thread.join(timeout)

    def control(self, action: str, value: float | None = None) -> None:
        job, phase = self._job, self.status()["phase"]
        if not job or phase not in ACTIVE:
            raise PlayerError("Aucune lecture en cours")
        if action == "stop":
            job.quit_app = True
            job.cancel.set()
            job.thread.join(30)
            return
        session = job.session
        if phase not in ("playing", "paused") or not session:
            raise PlayerError("La lecture n'a pas encore démarré")
        try:
            if action == "pause":
                session.pause()
            elif action == "resume":
                session.resume()
            elif action in ("seek", "skip"):
                if value is None:
                    raise PlayerError("Position manquante")
                target = value if action == "seek" else self._position(job) + value
                limit = (self._state.get("duration") or target + 1) - 1
                session.seek(max(0.0, min(target, limit)))
            else:
                raise PlayerError("Commande inconnue")
        except TvError as err:
            self.store.log("La TV n'a pas répondu à la commande", f"{action} : {err}", "warn")
            raise PlayerError("La TV n'a pas répondu") from err
        self.store.update_file(job.path, position=self._position(job))

    # Déroulé d'une lecture
    def _run(self, job: _Job) -> None:
        try:
            info = media.analyze(job.path, self.cfg, job.audio)
            file = self._prepare(job, info)
            self._cast(job, info, file)
        except Cancelled:
            self._set(job, phase="idle")
            self.store.log(f"Préparation annulée : {Path(job.path).name}")
        except (MediaError, TvError) as err:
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
            fixes = ", ".join(f"{c.name.lower()} : {c.fix}" for c in info.checks if c.fix)
            self.store.log(f"Préparation d'une copie : {info.title}", fixes)
            media.convert(info, self.cfg, lambda p: self._set(job, progress=round(p, 3)), job.cancel)
            self.store.log("Copie prête", str(copy))
        return str(copy)

    def _cast(self, job: _Job, info: Analysis, file: str) -> None:
        start = job.at if job.at is not None else self.store.file(job.path).get("position", 0)
        start = max(0.0, min(float(start), max(0.0, info.duration - 1)))
        keep_awake = self._keep_awake()
        try:
            session = self._start(job, info, file, start)
            job.session = session
            try:
                self._follow(job, session)
            finally:
                session.close()
            self._conclude(job, info, session)
        finally:
            if keep_awake:
                keep_awake.terminate()
                keep_awake.wait()

    def _start(self, job: _Job, info: Analysis, file: str, start: float) -> Session:
        for attempt in range(1, self.cfg.start_attempts + 1):
            if job.cancel.is_set():
                raise Cancelled
            self._set(job, phase="starting", attempt=attempt, position=start)
            try:
                return self.tv.cast(job.device, file, info.title, start)
            except StartRefused as err:
                if attempt == self.cfg.start_attempts:
                    raise MediaError("La TV refuse d'ouvrir le lecteur", str(err)) from err
                self.store.log("La TV a refusé d'ouvrir le lecteur, nouvel essai", str(err), "warn")
                job.cancel.wait(self.cfg.retry_seconds)
            except TvError as err:
                raise MediaError("La TV ne répond pas", str(err)) from err
        raise AssertionError("inatteignable")

    @staticmethod
    def _keep_awake() -> subprocess.Popen | None:
        """Un Mac qui s'endort ne sert plus le fichier."""
        try:
            return subprocess.Popen(["/usr/bin/caffeinate", "-i", "-w", str(os.getpid())])
        except OSError:
            return None

    def _follow(self, job: _Job, session: Session) -> None:
        """Suit la lecture jusqu'à sa fin ou jusqu'à l'abandon demandé."""
        announced, saved_at = False, time.monotonic()
        while not session.ended and not job.cancel.is_set():
            session.wait(0.2)
            if session.started and not announced:
                announced = True
                self._set(job, phase="playing")
                self.store.log(f"Lecture lancée sur {job.device['name']}", f"position {hms(session.position())}")
            if announced and not session.ended and time.monotonic() - saved_at >= self.cfg.poll_seconds:
                saved_at = time.monotonic()
                self.store.update_file(job.path, position=self._position(job), watched=time.time())
                session.refresh()
        if not session.ended:
            try:
                session.stop(job.quit_app)
            except TvError as err:
                self.store.log("La TV n'a pas confirmé l'arrêt", str(err), "warn")

    def _conclude(self, job: _Job, info: Analysis, session: Session) -> None:
        position, reason = self._position(job), session.ended
        detail = f"{reason} : {session.detail}, {session.requests} requête(s) reçue(s)"
        if session.started:
            self.store.update_file(job.path, position=position, watched=time.time())
        near_end = info.duration and position >= info.duration - max(10.0, self.cfg.poll_seconds)
        if not reason:
            self._set(job, phase="stopped", position=position)
            self.store.log("Lecture arrêtée", f"position {hms(position)}")
        elif reason == "finished" or (session.started and near_end):
            self.store.update_file(job.path, position=0)
            self._set(job, phase="finished", position=info.duration)
            self.store.log(f"Lecture terminée : {info.title}")
        elif reason == "rejected":
            self._fail(job, "rejected", "La TV n'a pas pu lire ce fichier", detail)
        elif not session.started:
            self._fail(job, "error", "La lecture n'a pas démarré", detail)
        elif reason in ("stopped", "closed"):
            # Geste probable à la télécommande : ce n'est pas une panne.
            self._set(job, phase="cut", position=position, message="Lecture quittée depuis la TV")
            self.store.log(f"Lecture quittée depuis la TV, position gardée à {hms(position)}", detail, "warn")
        else:
            self._set(job, position=position)
            self._fail(job, "cut", f"Lecture coupée, position gardée à {hms(position)}", detail)
