import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from tvcast.server import App, make_server

from .base import FAKE, Case, multitrack, plain, subtitled


def request(port, method, route, body=None, **headers):
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}{route}",
        method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={k.replace("_", "-"): v for k, v in headers.items()},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, r.read(), r.headers
    except urllib.error.HTTPError as err:
        with err:
            return err.code, err.read(), err.headers


class Api(Case):
    def setUp(self):
        super().setUp()
        self.server = make_server(App(self.cfg, self.store, self.player), 0)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def call(self, method, route, body=None, expect=200):
        status, raw, _ = request(self.port, method, route, body)
        self.assertEqual(status, expect, raw)
        return json.loads(raw)

    def test_full_flow(self):
        path = subtitled()
        info = self.call("POST", "/analyze", {"path": path})
        self.assertEqual((info["verdict"], info["ready"], info["position"]), ("convert", False, 0))
        self.call("POST", "/play", {"path": path, "at": 15})
        self.until("playing")
        self.call("DELETE", "/cache", expect=409)
        self.call("POST", "/control", {"action": "seek", "value": 33})
        self.call("POST", "/control", {"action": "stop"})
        recent = self.call("GET", "/recents")["files"][0]
        self.assertEqual((recent["path"], recent["ready"], recent["exists"]), (path, True, True))
        self.assertAlmostEqual(recent["position"], 33, delta=3)
        status, image, _ = request(self.port, "GET", "/frame?path=" + urllib.parse.quote(path))
        self.assertEqual((status, image[:2]), (200, b"\xff\xd8"))
        self.assertEqual(self.call("GET", "/cache")["count"], 1)
        self.assertEqual(self.call("DELETE", "/cache")["count"], 0)
        events = self.call("GET", "/events")["events"]
        self.assertEqual(self.call("GET", f"/events?since={events[-2]['id']}")["events"], events[-1:])

    def test_rescan(self):
        self.assertEqual(self.call("POST", "/rescan", {})["devices"][0]["name"], "Fausse TV")

    def test_errors(self):
        self.call("GET", "/nope", expect=404)
        self.call("POST", "/play", {}, expect=400)
        self.call("POST", "/play", {"path": "/absent.mp4"}, expect=409)
        self.call("POST", "/analyze", {"path": "/absent.mp4"}, expect=422)
        self.call("POST", "/analyze", {"path": multitrack(), "audio": "x"}, expect=400)
        self.call("POST", "/control", {"action": "pause"}, expect=409)
        self.call("GET", "/frame?path=/etc/passwd", expect=404)

    def test_websites_are_refused(self):
        for headers in ({"Origin": "https://evil.example"}, {"Host": "evil.example"}, {"Sec_Fetch_Site": "cross-site"}):
            with self.subTest(headers):
                self.assertEqual(request(self.port, "POST", "/play", {"path": plain()}, **headers)[0], 403)
        self.assertEqual(self.calls("cast"), [])
        status, _, headers = request(self.port, "OPTIONS", "/play", Origin="http://127.0.0.1:60100")
        self.assertEqual((status, headers["Access-Control-Allow-Origin"]), (204, "http://127.0.0.1:60100"))


class Process(Case):
    """Le vrai processus, comme launchd ou le terminal le lanceraient, toujours avec le faux catt."""

    def setUp(self):
        super().setUp()
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        env = {"TVCAST_CATT": FAKE, "TVCAST_DATA": str(self.dir / "data"), "TVCAST_CACHE": str(self.dir / "cache")}
        self.env = {**os.environ, **env, "TVCAST_PORT": str(self.port)}
        self.root = Path(__file__).parents[1]

    def tvcast(self, *args):
        cmd = [sys.executable, "-m", "tvcast", *args]
        return subprocess.run(
            cmd, env=self.env, cwd=self.root, capture_output=True, text=True, timeout=40, stdin=subprocess.DEVNULL
        )

    def test_cli_check_never_calls_catt(self):
        out = self.tvcast(multitrack(), "--check")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("--audio 1  eng", out.stdout)
        self.assertFalse((self.fake / "calls.jsonl").exists())

    def test_cli_foreground(self):
        (self.fake / "scenario").write_text("reject")
        out = self.tvcast(plain(), "--at", "0:10")
        self.assertEqual(out.returncode, 1)
        self.assertIn("La TV n'a pas pu lire ce fichier", out.stderr)

    def test_daemon_survives_client_and_stops_cleanly(self):
        cmd = [sys.executable, "-m", "tvcast", "daemon"]
        daemon = subprocess.Popen(cmd, env=self.env, cwd=self.root)
        self.addCleanup(daemon.wait)
        self.addCleanup(daemon.kill)
        for _ in range(100):
            try:
                request(self.port, "GET", "/status")
                break
            except urllib.error.URLError:
                time.sleep(0.05)
        out = self.tvcast(plain(), "--at", "0:20")
        self.assertIn("confiée au daemon", out.stdout, out.stderr)
        for _ in range(150):
            playback = json.loads(request(self.port, "GET", "/status")[1])["playback"]
            if playback["phase"] == "playing":
                break
            time.sleep(0.05)
        self.assertEqual(playback["phase"], "playing")
        pid = json.loads((self.fake / "state.json").read_text())["pid"]
        daemon.send_signal(signal.SIGTERM)
        self.assertEqual(daemon.wait(15), 0)
        with self.assertRaises(ProcessLookupError):
            os.kill(pid, 0)
        state = json.loads((self.dir / "data/state.json").read_text())
        self.assertGreaterEqual(state["files"][plain()]["position"], 20)
