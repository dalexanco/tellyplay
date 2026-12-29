"""Outils communs. Les tests ne parlent qu'à une fausse TV locale : toute connexion sortante est bloquée."""

import atexit
import shutil
import socket
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from tellyplay.config import Config, _tool
from tellyplay.player import Player
from tellyplay.store import Store
from tellyplay.tv import Tv

from .fake_tv import FakeTv


def _only_local(name: str) -> None:
    original = getattr(socket.socket, name)

    def guarded(self, *args):
        if self.family != socket.AF_UNIX and args[-1][0] not in ("127.0.0.1", "localhost", "::1"):
            raise AssertionError(f"Connexion hors de cette machine interdite dans les tests : {args[-1]}")
        return original(self, *args)

    setattr(socket.socket, name, guarded)


for method in ("connect", "connect_ex", "sendto"):
    _only_local(method)

MEDIA = Path(tempfile.mkdtemp(prefix="tellyplay-media-")).resolve()
atexit.register(shutil.rmtree, MEDIA, True)

VIDEO = ["-f", "lavfi", "-i", "testsrc=s=320x180:r=10:d=60"]
TONE = ["-f", "lavfi", "-i", "sine=d=60"]
H264 = ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"]


def sample(name: str, *args: str) -> str:
    """Fabrique une vraie petite vidéo d'une minute, une seule fois."""
    path = MEDIA / name
    if not path.exists():
        srt = MEDIA / "sub.srt"
        srt.write_text("1\n00:00:00,000 --> 00:00:50,000\nBonjour\n")
        args = [str(srt) if a == "SRT" else a for a in args]
        subprocess.run([_tool("ffmpeg"), "-v", "error", "-y", *args, str(path)], check=True)
    return str(path)


def plain() -> str:
    return sample("Déjà prêt.mp4", *VIDEO, *TONE, *H264, "-c:a", "aac", "-ac", "2")


def subtitled() -> str:
    args = [*VIDEO, *TONE, "-i", "SRT", *H264, "-c:a", "aac", "-ac", "2", "-c:s", "mov_text"]
    return sample("Les Été's [720p] $HOME; S01E02.mp4", *args)


def multitrack() -> str:
    args = [*VIDEO, *TONE, *TONE, "-i", "SRT", "-map", "0", "-map", "1", "-map", "2", "-map", "3", *H264]
    args += ["-c:a", "ac3", "-ac", "6", "-metadata:s:a:0", "language=fre", "-metadata:s:a:1", "language=eng"]
    return sample("La.Vallée.1995.MULTi.1080p.mkv", *args)


def hevc() -> str:
    return sample("hevc.mkv", *VIDEO, "-c:v", "libx265", "-preset", "ultrafast", "-x265-params", "log-level=error")


class LocalTv(Tv):
    """Vrai client, mais la recherche ne sonde pas le réseau."""

    def __init__(self, found: list[dict]):
        super().__init__(grace=1.5, start_timeout=1.5, connect_timeout=3)
        self.found = found

    def scan(self) -> list[dict]:
        return self.found


class Case(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="tellyplay-test-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.tv = FakeTv(MEDIA)
        self.addCleanup(self.tv.close)
        self.cfg = Config(
            data_dir=self.dir / "data", cache_dir=self.dir / "cache", port=0, poll_seconds=0.2, retry_seconds=0.05
        )
        self.store = Store(self.cfg.data_dir)
        self.store.set_devices([self.tv.device])
        self.player = Player(self.cfg, self.store, LocalTv([self.tv.device]))
        self.addCleanup(self.player.close)

    def sent(self, kind: str) -> list[dict]:
        return [m for m in self.tv.received if m["type"] == kind]

    def until(self, phase: str, timeout: float = 15) -> dict:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            state = self.player.status()
            if state["phase"] == phase:
                return state
            time.sleep(0.02)
        self.fail(f"« {phase} » jamais atteint : {state}, {self.store.events()[-3:]}")

    def messages(self, level: str | None = None) -> str:
        return "\n".join(f"{e['message']} | {e['detail']}" for e in self.store.events() if level in (None, e["level"]))
