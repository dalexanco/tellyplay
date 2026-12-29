#!/usr/bin/env python3
"""Faux catt : même interface, aucun accès réseau. Piloté par des fichiers dans $FAKE_CATT_DIR."""

import json
import os
import sys
import time
from pathlib import Path

D = Path(os.environ["FAKE_CATT_DIR"])
STATE = D / "state.json"


def read():
    try:
        return json.loads(STATE.read_text())
    except FileNotFoundError:
        return {}


def write(state):
    tmp = STATE.with_suffix(f".{os.getpid()}")
    tmp.write_text(json.dumps(state))
    tmp.replace(STATE)


def now(s):
    return s["pos"] + (time.time() - s["since"] if s["state"] == "PLAYING" else 0)


def secs(text):
    total = 0
    for part in text.split(":"):
        total = total * 60 + int(part)
    return total


def main():
    args = sys.argv[1:]
    with (D / "calls.jsonl").open("a") as f:
        f.write(json.dumps(args) + "\n")
    if args[0] == "scan":
        tv = {"host": "192.0.2.1", "friendly_name": "Fausse TV", "manufacturer": "Test", "model_name": "TV"}
        print(json.dumps({"Fausse TV": tv}))
        return 0
    assert args[0] == "-d"
    cmd, rest = args[2], args[3:]
    s = read()
    if cmd == "cast":
        scenario = (D / "scenario").read_text() if (D / "scenario").exists() else "ok"
        if scenario.startswith("refuse:"):
            left = int(scenario.split(":")[1])
            (D / "scenario").write_text(f"refuse:{left - 1}" if left > 1 else "ok")
            print("pychromecast.error.RequestFailed: Failed to execute start app CC1AD845.", file=sys.stderr)
            return 1
        if scenario == "reject":
            time.sleep(0.1)
            return 0
        at = secs(rest[rest.index("--seek-to") + 1]) if "--seek-to" in rest else 0
        write({"pos": at, "since": time.time(), "state": "PLAYING", "pid": os.getpid()})
        while True:
            time.sleep(0.03)
            s = read()
            if s.get("pid") != os.getpid():
                return 0
            if s["state"] == "IDLE" or (D / "cut").exists():
                write({})
                return 0
    if cmd == "info":
        if not s:
            print(json.dumps({"app_id": None, "player_state": "UNKNOWN"}))
        else:
            info = {"app_id": "CC1AD845", "content_id": "http://x/?loaded_from_catt"}
            print(json.dumps({**info, "player_state": s["state"], "current_time": now(s)}))
        return 0
    if cmd == "stop":
        write({**s, "state": "IDLE"} if s else {})
        return 0
    if not s:
        print("Error: Nothing is currently playing", file=sys.stderr)
        return 1
    s["pos"], s["since"] = now(s), time.time()
    if cmd == "pause":
        s["state"] = "PAUSED"
    elif cmd == "play":
        s["state"] = "PLAYING"
    elif cmd == "seek":
        s["pos"] = secs(rest[0])
    write(s)
    return 0


sys.exit(main())
