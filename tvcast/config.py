"""Chemins et réglages. Tout est surchargeable par variable d'environnement (tests)."""

import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

HOST = "127.0.0.1"


def _tool(name: str) -> str:
    """launchd ne connaît ni ~/.local/bin ni /opt/homebrew/bin : on les ajoute."""
    override = os.environ.get(f"TVCAST_{name.upper()}")
    if override:
        return override
    extra = [str(Path.home() / ".local/bin"), "/opt/homebrew/bin", "/usr/local/bin"]
    path = os.pathsep.join([os.environ.get("PATH", ""), *extra])
    return shutil.which(name, path=path) or name


def _dir(var: str, default: str) -> Path:
    return Path(os.environ.get(var) or Path.home() / default)


@dataclass
class Config:
    data_dir: Path = field(default_factory=lambda: _dir("TVCAST_DATA", "Library/Application Support/tvcast"))
    cache_dir: Path = field(default_factory=lambda: _dir("TVCAST_CACHE", "Library/Caches/tvcast"))
    port: int = field(default_factory=lambda: int(os.environ.get("TVCAST_PORT", "8421")))
    catt: str = field(default_factory=lambda: _tool("catt"))
    ffmpeg: str = field(default_factory=lambda: _tool("ffmpeg"))
    ffprobe: str = field(default_factory=lambda: _tool("ffprobe"))
    poll_seconds: float = 5.0  # relevé de position
    start_attempts: int = 3  # la TV refuse parfois d'ouvrir le lecteur
    retry_seconds: float = 2.0

    def tools(self) -> dict[str, bool]:
        return {n: shutil.which(getattr(self, n)) is not None for n in ("ffmpeg", "ffprobe", "catt")}
