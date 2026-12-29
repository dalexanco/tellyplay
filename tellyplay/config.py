"""Paths and settings. Everything can be overridden with environment variables (tests)."""

import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

HOST = "127.0.0.1"
TOOLS = ("ffmpeg", "ffprobe")
FORMULA = "ffmpeg"  # the Homebrew formula that provides both


def _tool(name: str) -> str:
    """launchd does not know about /opt/homebrew/bin, so add it."""
    override = os.environ.get(f"TELLYPLAY_{name.upper()}")
    if override:
        return override
    extra = os.environ.get("TELLYPLAY_EXTRA_PATH", "/opt/homebrew/bin:/usr/local/bin")
    path = os.pathsep.join([os.environ.get("PATH", ""), extra])
    return shutil.which(name, path=path) or name


def _dir(var: str, default: str) -> Path:
    return Path(os.environ.get(var) or Path.home() / default)


@dataclass
class Config:
    data_dir: Path = field(default_factory=lambda: _dir("TELLYPLAY_DATA", "Library/Application Support/tellyplay"))
    cache_dir: Path = field(default_factory=lambda: _dir("TELLYPLAY_CACHE", "Library/Caches/tellyplay"))
    port: int = field(default_factory=lambda: int(os.environ.get("TELLYPLAY_PORT", "8421")))
    poll_seconds: float = 5.0  # how often the position is saved
    start_attempts: int = 3  # the TV sometimes refuses to open the player
    retry_seconds: float = 2.0

    # Looked up on every use: a tool installed while the daemon is running is picked up right away.
    @property
    def ffmpeg(self) -> str:
        return _tool("ffmpeg")

    @property
    def ffprobe(self) -> str:
        return _tool("ffprobe")

    @property
    def brew(self) -> str | None:
        return shutil.which(_tool("brew"))

    def tools(self) -> dict[str, bool]:
        return {n: shutil.which(_tool(n)) is not None for n in TOOLS}

    def missing(self) -> list[str]:
        return [name for name, found in self.tools().items() if not found]
