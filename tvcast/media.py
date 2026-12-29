"""Analyse d'un fichier, verdict de compatibilité et copie convertie."""

import fcntl
import functools
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import unicodedata
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .config import Config


class MediaError(Exception):
    """Erreur à montrer telle quelle ; `detail` va dans le journal."""

    def __init__(self, message: str, detail: str = ""):
        super().__init__(message)
        self.detail = detail


class Cancelled(Exception):
    pass


@dataclass
class Check:
    name: str
    found: str
    fix: str = ""  # vide : rien à changer
    blocking: bool = False


@dataclass
class Analysis:
    path: str
    title: str
    size: int
    duration: float
    verdict: str  # "compatible" | "convert" | "unsupported"
    checks: list[Check]
    audio: list[dict] = field(default_factory=list)
    audio_index: int = 0
    audio_copy: bool = True

    def as_dict(self) -> dict:
        return asdict(self)


def canonical(path: str) -> str:
    """Un seul nom par fichier, sinon la position se perd.

    Un dossier synchronisé est souvent un lien, « é » s'écrit de deux façons, et macOS confond « Films » et « films ».
    """
    real = os.path.realpath(os.path.expanduser(path))
    try:
        fd = os.open(real, os.O_RDONLY)
        try:
            real = os.fsdecode(fcntl.fcntl(fd, fcntl.F_GETPATH, bytes(1024)).rstrip(b"\0"))  # nom exact sur le disque
        finally:
            os.close(fd)
    except (OSError, AttributeError):
        pass  # fichier absent, ou autre système que macOS
    composed = unicodedata.normalize("NFC", real)
    return composed if os.path.exists(composed) else real


_CUT = re.compile(
    r"[\s(\[]+((19|20)\d\d|\d{3,4}p|multi|vostfr|vff?|truefrench|french|bluray|bdrip|web(-?dl|rip)?|hdtv|dvdrip"
    r"|x26[45]|h\.?26[45]|hevc)\b.*",
    re.I,
)
_EPISODE = re.compile(r"[\s\-]*\bs(\d{1,2})\s?e(\d{1,3})\b.*", re.I)


def clean_title(path: str) -> str:
    stem = Path(path).stem
    name = re.sub(r"^\[[^\]]*\]\s*", "", stem)
    if " " not in name:
        name = re.sub(r"[._]+", " ", name)
    episode = _EPISODE.search(name)
    if episode and episode.start() > 0:
        return f"{name[: episode.start()].strip(' -,;')}, S{int(episode[1]):02}E{int(episode[2]):02}"
    return _CUT.sub("", name).strip(" -,;") or stem


def _run_probe(path: str, cfg: Config) -> dict:
    cmd = [cfg.ffprobe, "-hide_banner", "-v", "error", "-show_format", "-show_streams", "-of", "json", "-i", path]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    except FileNotFoundError as err:
        raise MediaError("ffprobe est introuvable", str(err)) from err
    except subprocess.TimeoutExpired as err:
        raise MediaError("L'analyse du fichier n'a pas abouti", "ffprobe : délai de 60 s dépassé") from err
    if out.returncode != 0:
        raise MediaError("Ce fichier n'est pas une vidéo lisible", out.stderr.strip()[-500:])
    return json.loads(out.stdout)


def _audio_ok(stream: dict) -> bool:
    return (
        stream.get("codec_name") == "aac"
        and stream.get("profile", "LC") == "LC"
        and 1 <= int(stream.get("channels") or 0) <= 2
    )


def _channels(n: int) -> str:
    return {1: "mono", 2: "stéréo", 6: "5.1", 8: "7.1"}.get(n, f"{n} canaux")


def analyze(path: str, cfg: Config, audio_index: int = 0) -> Analysis:
    """Règle de départ : MP4, H.264 8 bits, AAC-LC stéréo, aucun flux de sous-titres."""
    file = Path(path)
    if not file.is_file():
        raise MediaError("Fichier introuvable", path)
    probe = _run_probe(path, cfg)
    streams, fmt = probe.get("streams", []), probe.get("format", {})
    videos = [
        s for s in streams if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")
    ]
    audios = [s for s in streams if s.get("codec_type") == "audio"]
    subs = [s for s in streams if s.get("codec_type") == "subtitle"]
    if not videos:
        raise MediaError("Ce fichier ne contient pas de vidéo", path)
    if not 0 <= audio_index < max(1, len(audios)):
        raise MediaError("Cette piste audio n'existe pas", f"piste {audio_index} sur {len(audios)}")

    checks = []
    names = fmt.get("format_name", "")
    brand = (fmt.get("tags", {}).get("major_brand") or "").strip()
    is_mp4 = "mp4" in names.split(",") and brand != "qt"
    label = "MP4" if is_mp4 else "QuickTime" if brand == "qt" else "Matroska" if "matroska" in names else names
    checks.append(Check("Conteneur", label, "" if is_mp4 else "MP4"))

    video = videos[0]
    codec, pix = video.get("codec_name", "?"), video.get("pix_fmt", "?")
    # Seul le 4:2:0 8 bits a été vérifié sur la TV ; l'app ne réencode jamais l'image.
    video_ok = codec == "h264" and pix in ("yuv420p", "yuvj420p")
    size = f"{video.get('width')}×{video.get('height')}"
    codec_label = {"h264": "H.264", "hevc": "HEVC", "av1": "AV1", "mpeg4": "MPEG-4"}.get(codec, codec)
    found = f"{codec_label}, {size}" + ("" if pix in ("yuv420p", "yuvj420p") else f", {pix}")
    checks.append(Check("Vidéo", found, "" if video_ok else "Non géré", not video_ok))

    tracks = []
    for i, s in enumerate(audios):
        tags = s.get("tags", {})
        tracks.append(
            {
                "index": i,
                "language": tags.get("language", ""),
                "title": tags.get("title", ""),
                "codec": s.get("codec_name", "?"),
                "channels": int(s.get("channels") or 0),
            }
        )
    audio_copy = bool(audios) and _audio_ok(audios[audio_index])
    if not audios:
        checks.append(Check("Audio", "Aucune piste"))
    else:
        found = " + ".join(f"{t['codec'].upper()} {_channels(t['channels'])}" for t in tracks)
        fix = ""
        if not all(_audio_ok(s) for s in audios):
            fix = "Une piste gardée" if audio_copy else "Une piste, en AAC stéréo"
        elif audio_index:
            fix = "Piste choisie seule"
        checks.append(Check("Audio", found, fix))

    kinds = ", ".join(sorted({s.get("codec_name", "?") for s in subs}))
    checks.append(Check("Sous-titres", f"{len(subs)} ({kinds})" if subs else "Aucun", "Retirés" if subs else ""))

    verdict = (
        "unsupported" if any(c.blocking for c in checks) else "convert" if any(c.fix for c in checks) else "compatible"
    )
    return Analysis(
        path=path,
        title=clean_title(path),
        size=file.stat().st_size,
        duration=float(fmt.get("duration") or 0),
        verdict=verdict,
        checks=checks,
        audio=tracks,
        audio_index=audio_index,
        audio_copy=audio_copy,
    )


def copy_path(path: str, audio_index: int, cfg: Config) -> Path:
    """La copie dépend du contenu (taille, date) : un fichier remplacé est reconverti."""
    stat = Path(path).stat()
    key = f"{path}\0{stat.st_size}\0{stat.st_mtime_ns}\0{audio_index}"
    return cfg.cache_dir / f"{hashlib.sha256(key.encode()).hexdigest()[:24]}.mp4"


@functools.cache
def _aac_encoder(ffmpeg: str) -> str:
    """L'encodeur d'Apple est bien plus rapide que celui de ffmpeg, et c'est lui qui fait durer la préparation."""
    try:
        out = subprocess.run([ffmpeg, "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        out = ""
    return "aac_at" if " aac_at " in out else "aac"


def convert(
    info: Analysis,
    cfg: Config,
    on_progress: Callable[[float], None] = lambda _: None,
    cancel: threading.Event | None = None,
) -> Path:
    """Remux en MP4 : image copiée, une piste audio, pas de sous-titres. L'original n'est jamais touché."""
    target = copy_path(info.path, info.audio_index, cfg)
    if target.exists():
        return target
    cfg.cache_dir.mkdir(parents=True, exist_ok=True)
    # +faststart réécrit le fichier, mais sur place : une fois la taille suffit, avec une marge.
    if shutil.disk_usage(cfg.cache_dir).free < info.size * 1.1 + 200e6:
        raise MediaError("Pas assez de place sur le disque pour la copie", f"{info.size / 1e9:.1f} Go nécessaires")

    part = target.with_suffix(".part")
    cmd = [cfg.ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-y", "-i", info.path, "-map", "0:V:0"]
    cmd += ["-c:v", "copy"]
    if info.audio:
        cmd += ["-map", f"0:a:{info.audio_index}"]
        cmd += ["-c:a", "copy"] if info.audio_copy else ["-c:a", _aac_encoder(cfg.ffmpeg), "-b:a", "192k", "-ac", "2"]
    cmd += ["-sn", "-movflags", "+faststart", "-progress", "pipe:1", "-nostats", "-f", "mp4", str(part)]

    with tempfile.TemporaryFile("w+") as errors:
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=errors, text=True)
        except FileNotFoundError as err:
            raise MediaError("ffmpeg est introuvable", str(err)) from err
        try:
            for line in proc.stdout:
                if cancel and cancel.is_set():
                    raise Cancelled
                key, _, value = line.strip().partition("=")
                if key == "out_time_us" and value.isdigit() and info.duration:
                    on_progress(min(1.0, int(value) / 1e6 / info.duration))
            code = proc.wait()
            if cancel and cancel.is_set():
                raise Cancelled
            if code != 0:
                errors.seek(0)
                raise MediaError("La conversion a échoué", f"ffmpeg : code {code}, {errors.read().strip()[-500:]}")
            part.replace(target)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            proc.stdout.close()
            part.unlink(missing_ok=True)
    on_progress(1.0)
    return target


def frame(path: str, position: float, cfg: Config) -> bytes:
    """Image de repère, à la position de reprise."""
    target = cfg.cache_dir / "frames" / f"{copy_path(path, 0, cfg).stem}-{int(position)}.jpg"
    if target.exists():
        return target.read_bytes()
    cmd = [cfg.ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-ss", str(int(position)), "-i", path]
    cmd += ["-map", "0:V:0", "-frames:v", "1", "-vf", "scale=640:-2", "-q:v", "4", "-f", "mjpeg", "pipe:1"]
    try:
        out = subprocess.run(cmd, capture_output=True, timeout=30)
    except (FileNotFoundError, subprocess.TimeoutExpired) as err:
        raise MediaError("Image indisponible", str(err)) from err
    if out.returncode != 0 or not out.stdout:
        raise MediaError("Image indisponible", out.stderr.decode(errors="replace")[-300:])
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(out.stdout)
    return out.stdout


def cache_size(cfg: Config) -> dict:
    files = list(cfg.cache_dir.glob("*.mp4"))
    return {"count": len(files), "bytes": sum(f.stat().st_size for f in files)}


def clear_cache(cfg: Config) -> None:
    for pattern in ("*.mp4", "frames/*.jpg"):
        for file in cfg.cache_dir.glob(pattern):
            file.unlink(missing_ok=True)
