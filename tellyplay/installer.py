"""Install ffmpeg and ffprobe with Homebrew, only when the user asks for it."""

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
    """The installation cannot be started."""


def advice(missing: list[str], cfg: Config) -> str:
    """What to type yourself, for the command line."""
    names = " and ".join(missing)
    verb, them = ("are", "them") if len(missing) > 1 else ("is", "it")
    if cfg.brew:
        return f"{names} {verb} missing. To install {them}:\n  brew install {FORMULA}"
    return f"{names} {verb} missing. Install Homebrew first ({BREW_SITE}), then:\n  brew install {FORMULA}"


class Installer:
    """One installation at a time. States: idle, running, failed, done."""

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
        """`command` is exactly what start() will run, or None without Homebrew."""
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
                raise InstallError("An installation is already running")
            if not self.cfg.missing():
                raise InstallError("Nothing to install: ffmpeg and ffprobe are there")
            command = self._command()
            if not command:
                raise InstallError("Homebrew not found")
            self._lines.clear()
            self._error, self._cancelled = "", False
            try:
                # No terminal and no input: brew asks no questions, and sudo cannot prompt for a password.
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
                self._state, self._error = "failed", f"Could not start Homebrew: {err}"
                proc = None
            else:
                self._state = "running"
                proc = self._proc
                self._reader = threading.Thread(target=self._follow, args=(proc,), daemon=True)
                self._reader.start()
        if proc:
            self.log("Installation started", shlex.join(command))
        else:
            self.log("The installation failed", self._error, "error")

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
                self._state, self._error = "failed", f"Homebrew stopped with code {code}"
            elif missing:
                self._state = "failed"
                self._error = f"Homebrew finished, but {' and '.join(missing)} still cannot be found"
            else:
                self._state = "done"
            state, error, tail = self._state, self._error, "\n".join(list(self._lines)[-5:])
        if state == "done":
            self.log("Installation complete", "ffmpeg and ffprobe found")
        elif state == "failed":
            self.log("The installation failed", f"{error}\n{tail}".strip(), "error")
        else:
            self.log("Installation cancelled")

    def cancel(self) -> None:
        """Stop brew and whatever it started. No effect if nothing is running."""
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
