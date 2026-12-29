"""Installation de ffmpeg et ffprobe par Homebrew, seulement quand l'utilisateur la demande."""

import os
import shlex
import signal
import subprocess
import threading
from collections import deque
from collections.abc import Callable

from .config import FORMULA, Config

BREW_SITE = "https://brew.sh"
MAX_LINES = 200


class InstallError(Exception):
    """L'installation ne peut pas être lancée."""


def advice(missing: list[str], cfg: Config) -> str:
    """Ce qu'il faut taper soi-même, pour la ligne de commande."""
    names = " et ".join(missing)
    verb = "sont introuvables" if len(missing) > 1 else "est introuvable"
    if cfg.brew:
        return f"{names} {verb}. Pour installer :\n  brew install {FORMULA}"
    return f"{names} {verb}. Installe d'abord Homebrew ({BREW_SITE}), puis :\n  brew install {FORMULA}"


class Installer:
    """Une installation à la fois. États : idle, running, failed, done."""

    def __init__(self, cfg: Config, log: Callable[..., None]):
        self.cfg, self.log = cfg, log
        self._lock = threading.Lock()
        self._state, self._error = "idle", ""
        self._lines: deque[str] = deque(maxlen=MAX_LINES)
        self._proc: subprocess.Popen | None = None
        self._reader: threading.Thread | None = None
        self._cancelled = False

    def _command(self) -> list[str] | None:
        brew = self.cfg.brew
        return [brew, "install", FORMULA] if brew else None

    def status(self) -> dict:
        """`command` est exactement ce que lancera start(), ou None sans Homebrew."""
        command = self._command()
        with self._lock:
            return {
                "command": shlex.join(command) if command else None,
                "state": self._state,
                "error": self._error,
                "lines": list(self._lines),
            }

    def start(self) -> None:
        with self._lock:
            if self._state == "running":
                raise InstallError("Une installation est déjà en cours")
            if not self.cfg.missing():
                raise InstallError("Rien à installer : ffmpeg et ffprobe sont là")
            command = self._command()
            if not command:
                raise InstallError("Homebrew est introuvable")
            self._lines.clear()
            self._error, self._cancelled = "", False
            try:
                # Sans terminal ni entrée : brew ne pose pas de question, et sudo ne peut pas demander de mot de passe.
                self._proc = subprocess.Popen(
                    command,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    errors="replace",
                    start_new_session=True,
                )
            except OSError as err:
                self._state, self._error = "failed", f"Impossible de lancer Homebrew : {err}"
                proc = None
            else:
                self._state = "running"
                proc = self._proc
                self._reader = threading.Thread(target=self._follow, args=(proc,), daemon=True)
                self._reader.start()
        if proc:
            self.log("Installation lancée", shlex.join(command))
        else:
            self.log("L'installation a échoué", self._error, "error")

    def _follow(self, proc: subprocess.Popen) -> None:
        with proc.stdout:
            for line in proc.stdout:
                if line.strip():
                    with self._lock:
                        self._lines.append(line.rstrip())
        code = proc.wait()
        missing = self.cfg.missing()
        with self._lock:
            if self._cancelled:
                self._state = "idle"
            elif code != 0:
                self._state, self._error = "failed", f"Homebrew s'est arrêté avec le code {code}"
            elif missing:
                self._state = "failed"
                self._error = f"Homebrew a terminé, mais {' et '.join(missing)} reste introuvable"
            else:
                self._state = "done"
            state, error, tail = self._state, self._error, "\n".join(list(self._lines)[-5:])
        if state == "done":
            self.log("Installation terminée", "ffmpeg et ffprobe trouvés")
        elif state == "failed":
            self.log("L'installation a échoué", f"{error}\n{tail}".strip(), "error")
        else:
            self.log("Installation annulée")

    def cancel(self) -> None:
        """Arrête brew et ce qu'il a lancé. Sans effet si rien ne tourne."""
        with self._lock:
            if self._state != "running":
                return
            self._cancelled = True
            proc, reader = self._proc, self._reader
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(proc.pid, sig)
            except ProcessLookupError:
                pass
            reader.join(5)
            if not reader.is_alive():
                return
