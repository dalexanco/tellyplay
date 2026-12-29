"""Command line. Goes through the daemon if it is running, otherwise plays in the foreground."""

import argparse
import json
import shlex
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import media
from .config import HOST, Config
from .installer import advice
from .media import MediaError
from .store import Store

try:
    from .player import ACTIVE, Player, PlayerError
    from .server import serve
    from .tv import Tv, TvError, hms
except ModuleNotFoundError as err:
    if (err.name or "").startswith("tellyplay"):
        raise
    repo = shlex.quote(str(Path(__file__).resolve().parents[1]))
    sys.exit(
        f"Il manque le module Python « {err.name} ». Pour l'installer :\n"
        f"  {shlex.quote(sys.executable)} -m pip install -e {repo}"
    )

USAGE = """tellyplay FICHIER [--at HH:MM:SS] [--audio N] [--device IP] [--raw]
       tellyplay FICHIER --check     analyse seulement, sans parler à la TV
       tellyplay scan                cherche les TV du réseau
       tellyplay daemon              lance le service local, comme le fait l'app"""


def parse_time(text: str) -> float:
    try:
        parts = [int(p) for p in text.split(":")]
    except ValueError:
        parts = []
    if not 1 <= len(parts) <= 3 or any(p < 0 for p in parts):
        raise argparse.ArgumentTypeError("format attendu : HH:MM:SS")
    seconds = 0
    for part in parts:
        seconds = seconds * 60 + part
    return float(seconds)


def _call(cfg: Config, method: str, route: str, body: dict | None = None) -> dict | None:
    """Return None if the daemon is not running."""
    request = urllib.request.Request(
        f"http://{HOST}:{cfg.port}{route}",
        method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=90) as answer:
            return json.load(answer)
    except urllib.error.HTTPError as err:
        raise PlayerError(json.load(err).get("error", str(err))) from err
    except urllib.error.URLError:
        return None


def _warn_missing(missing: list[str], cfg: Config) -> None:
    if missing:
        print(advice(missing, cfg), file=sys.stderr)


def _check(path: str, cfg: Config, audio: int) -> int:
    info = media.analyze(path, cfg, audio)
    verdict = {"compatible": "Compatible, lecture directe", "convert": "Une copie sera préparée"}
    print(f"{info.title}  ({hms(info.duration)})\n{verdict.get(info.verdict, 'Vidéo non prise en charge')}")
    for c in info.checks:
        print(f"  {'!' if c.fix else '✓'} {c.name:<12} {c.found}{'  →  ' + c.fix if c.fix else ''}")
    if len(info.audio) > 1:
        for t in info.audio:
            print(f"    --audio {t['index']}  {t['language'] or '?'} {t['title']}".rstrip())
    return 1 if info.verdict == "unsupported" else 0


def _scan(cfg: Config) -> int:
    status = _call(cfg, "POST", "/rescan", {})
    if status is None:
        store = Store(cfg.data_dir)
        found = Tv().scan([d["ip"] for d in store.devices])
        store.set_devices(found)
        status = {"devices": store.devices, "device": store.device, "found": len(found)}
    chosen = (status["device"] or {}).get("ip")
    for d in status["devices"]:
        print(f"{'*' if d['ip'] == chosen else ' '} {d['ip']:<15} {d['name']}  ({d['model']})")
    if not status["found"]:
        print("Aucune TV n'a répondu")
    return 0 if status["found"] else 1


def _ask_resume(position: float) -> float:
    if position < 1 or not sys.stdin.isatty():
        return position
    answer = input(f"Reprendre à {hms(position)} ? [O/n] ").strip().lower()
    return 0.0 if answer.startswith("n") else position


def _foreground(player: Player) -> int:
    """Show progress until the end. Ctrl-C stops playback and keeps the position."""
    tty = sys.stdout.isatty()
    last = ""
    try:
        while True:
            s = player.status()
            phase = s["phase"]
            line = {
                "analyzing": "Analyse…",
                "converting": f"Préparation de la copie… {s.get('progress', 0) * 100:.0f} %",
                "starting": f"Ouverture sur {s.get('device', {}).get('name')}…",
                "playing": f"Lecture  {hms(s.get('position', 0))} / {hms(s.get('duration', 0))}",
                "paused": f"Pause    {hms(s.get('position', 0))}",
            }.get(phase, "")
            key = line if tty else phase
            if line and key != last:
                print(f"\r\033[K{line}" if tty else line, end="" if tty else "\n", flush=True)
                last = key
            if phase not in ACTIVE:
                break
            time.sleep(0.5)
    except KeyboardInterrupt:
        try:
            player.control("stop")
        except PlayerError:
            pass  # playback ended in the meantime
        s = player.status()
    if tty:
        print()
    end = {"finished": "Terminé", "stopped": f"Arrêté à {hms(s.get('position', 0))}", "idle": "Annulé"}
    if s["phase"] in end:
        print(end[s["phase"]])
        return 0
    print(s.get("message", "Échec"), file=sys.stderr)
    return 1


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    cfg = Config()
    try:
        if argv in (["daemon"], ["daemon", "--attached"]):
            _warn_missing(cfg.missing(), cfg)
            serve(cfg, attached=len(argv) == 2)
            return 0
        if argv == ["scan"]:
            return _scan(cfg)

        parser = argparse.ArgumentParser(prog="tellyplay", usage=USAGE)
        parser.add_argument("file")
        parser.add_argument("--at", type=parse_time)
        parser.add_argument("--audio", type=int)
        parser.add_argument("--device")
        parser.add_argument("--check", action="store_true")
        parser.add_argument("--raw", action="store_true", help="envoyer sans convertir")
        args = parser.parse_args(argv)
        path = media.canonical(args.file)

        remote = None if args.check else _call(cfg, "GET", "/status")
        tools = remote["tools"] if remote else cfg.tools()  # the daemon will do the playing, if it is running
        missing = [name for name, found in tools.items() if not found]
        _warn_missing(missing, cfg)
        if "ffprobe" in missing:
            return 1  # nothing works without the analysis; without ffmpeg, an already compatible video still plays
        if args.check:
            return _check(path, cfg, args.audio or 0)
        store = Store(cfg.data_dir)
        at = args.at if args.at is not None else _ask_resume(store.file(path).get("position", 0))
        if remote:
            body = {"path": path, "at": at, "audio": args.audio, "device": args.device, "convert": not args.raw}
            _call(cfg, "POST", "/play", body)
            print("Lecture confiée au daemon, tu peux fermer ce terminal.")
            return 0
        player = Player(cfg, store)
        player.play(path, args.device, at, args.audio, not args.raw)
        return _foreground(player)
    except PlayerError as err:
        hint = " : lance « tellyplay scan »" if str(err) == "Aucune TV choisie" else ""
        print(f"{err}{hint}", file=sys.stderr)
    except (MediaError, TvError) as err:
        print(err, getattr(err, "detail", ""), sep="\n", file=sys.stderr)
    except OSError as err:
        print(f"Impossible de démarrer : {err}", file=sys.stderr)
    return 1
