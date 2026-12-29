"""Daemon complet branché sur la fausse TV, avec des vidéos d'exemple : pour essayer la fenêtre sans vraie TV.

    .venv/bin/python -m tests.demo [port]

Incidents : curl -d '{"do":"home"}' 127.0.0.1:8421/demo   (home, drop, idle, reject, ok, refuse)
"""

import sys

from tellyplay.server import App, make_server

from .base import Case, hevc, multitrack, plain, subtitled


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8421
    case = Case()
    case.setUp()
    case.cfg.poll_seconds = 2
    app = App(case.cfg, case.store, case.player)
    gestures = {
        "home": case.tv.go_home,
        "drop": case.tv.drop_connections,
        "idle": lambda: case.tv.announce("IDLE", position=0),
        "reject": lambda: setattr(case.tv, "scenario", "reject"),
        "ok": lambda: setattr(case.tv, "scenario", "ok"),
        "refuse": lambda: setattr(case.tv, "refusals", 2),
    }
    app.routes[("POST", "/demo")] = lambda body: gestures[body["do"]]() or {}
    print(f"127.0.0.1:{port}", subtitled(), multitrack(), plain(), hevc(), sep="\n", flush=True)
    try:
        make_server(app, port).serve_forever()
    except KeyboardInterrupt:
        case.doCleanups()


if __name__ == "__main__":
    main()
