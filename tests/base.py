"""Outils communs. Les tests n'utilisent JAMAIS le vrai catt : rien ne sort sur le réseau."""

import atexit
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from tvcast.config import Config, _tool
from tvcast.player import Player
from tvcast.store import Store

FAKE = str(Path(__file__).with_name("fake_catt.py"))
MEDIA = Path(tempfile.mkdtemp(prefix="tvcast-media-")).resolve()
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


class Case(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="tvcast-test-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.fake = self.dir / "catt"
        self.fake.mkdir()
        os.environ["FAKE_CATT_DIR"] = str(self.fake)
        self.cfg = Config(
            data_dir=self.dir / "data",
            cache_dir=self.dir / "cache",
            port=0,
            catt=FAKE,
            poll_seconds=0.2,
            retry_seconds=0.05,
        )
        self.store = Store(self.cfg.data_dir)
        self.store.set_devices([{"ip": "192.0.2.1", "name": "Fausse TV", "model": "Test"}])
        self.player = Player(self.cfg, self.store)
        self.addCleanup(self.player.close)

    def calls(self, command: str) -> list[list[str]]:
        file = self.fake / "calls.jsonl"
        lines = file.read_text().splitlines() if file.exists() else []
        return [c for c in map(json.loads, lines) if command in c[:3]]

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
