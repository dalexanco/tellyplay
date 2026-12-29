import threading
import time
import unittest
import urllib.error
from pathlib import Path

from tellyplay.fileserver import FileServer, parse_range
from tellyplay.player import PlayerError
from tellyplay.store import Store

from .base import Case, hevc, multitrack, plain, subtitled
from .fake_tv import fetch


class Playing(Case):
    def start(self, path=None, **options):
        self.player.play(path or plain(), **options)
        return self.until("playing")

    def test_compatible_file_is_sent_as_is(self):
        self.start()
        self.assertEqual(self.tv.downloads, [(206, Path(plain()).stat().st_size)])
        self.assertFalse(self.cfg.cache_dir.exists())
        load = self.sent("LOAD")[0]
        self.assertEqual((load["media"]["contentType"], load["media"]["streamType"]), ("video/mp4", "BUFFERED"))

    def test_subtitled_file_is_converted_then_resumed(self):
        self.store.update_file(subtitled(), position=20)
        self.player.play(subtitled())
        self.assertEqual(self.player.status()["position"], 20)  # known from the preparation on, for the preview frame
        state = self.until("playing")
        copy = next(self.cfg.cache_dir.glob("*.mp4"))
        self.assertEqual(self.tv.downloads[0][1], copy.stat().st_size)
        self.assertEqual(self.sent("LOAD")[0]["currentTime"], 20)
        self.assertGreaterEqual(state["position"], 20)

    def test_rejection_reports_tv_error(self):
        self.tv.scenario = "reject"
        self.store.update_file(plain(), position=12)
        self.player.play(plain())
        self.until("rejected")
        self.assertIn("104 MEDIA_SRC_NOT_SUPPORTED", self.messages("error"))
        self.assertEqual(self.store.file(plain())["position"], 12)

    def test_rejection_after_download(self):
        self.tv.scenario = "silent"
        self.player.play(plain())
        self.until("rejected")
        self.assertIn("1 requête(s)", self.messages("error"))

    def test_tv_never_answers(self):
        self.tv.scenario = "mute"
        self.player.play(plain())
        self.until("rejected")

    def test_retry_when_app_is_refused(self):
        self.tv.refusals = 2
        self.start()
        self.assertEqual(self.tv.launches, 3)

    def test_gives_up_after_three_refusals(self):
        self.tv.refusals = 9
        self.player.play(plain())
        self.assertEqual(self.until("error")["message"], "La TV refuse d'ouvrir le lecteur")
        self.assertEqual(self.tv.launches, 3)

    def test_transient_idle_does_not_stop_playback(self):
        """catt's flaw: a brief idle state would cut the film off."""
        self.start(at=10)
        url = self.sent("LOAD")[0]["media"]["contentId"]
        self.tv.announce("IDLE")
        time.sleep(0.6)
        self.assertEqual(fetch(url, "bytes=10-19"), (206, 10))
        self.tv.announce("PLAYING")
        time.sleep(1.5)
        self.assertEqual(self.player.status()["phase"], "playing")
        self.assertEqual(self.messages("error"), "")

    def test_lasting_idle_is_a_cut(self):
        self.start(at=30)
        self.tv.announce("IDLE", position=0)
        self.until("cut")
        saved = Store(self.cfg.data_dir).file(plain())["position"]
        self.assertTrue(30 <= saved < 33, saved)

    def test_survives_network_drop(self):
        self.start(at=10)
        before = len(self.sent("CONNECT")) + len(self.sent("GET_STATUS"))
        self.tv.drop_connections()
        time.sleep(2.5)  # past the grace period
        self.assertGreater(len(self.sent("CONNECT")) + len(self.sent("GET_STATUS")), before)
        self.assertEqual(self.player.status()["phase"], "playing")
        self.assertAlmostEqual(self.player.status()["position"], self.tv.position(), delta=0.5)
        self.player.control("pause")
        self.assertEqual(self.tv._state, "PAUSED")

    def test_home_button_keeps_position_and_never_reopens_app(self):
        self.start(at=30)
        self.tv.go_home()
        self.assertEqual(self.until("cut")["message"], "Lecture quittée depuis la TV")
        time.sleep(0.6)
        self.assertEqual(self.tv.launches, 1)
        self.assertIsNone(self.tv.app)
        self.assertTrue(30 <= self.store.file(plain())["position"] < 32)

    def test_remote_control_is_followed(self):
        self.start()
        self.tv.announce("PAUSED")
        self.until("paused", 1)
        self.tv.announce("PLAYING", position=44)
        self.assertGreaterEqual(self.until("playing", 1)["position"], 44)

    def test_controls(self):
        self.start()
        self.player.control("seek", 40)
        self.assertAlmostEqual(self.player.status()["position"], 40, delta=1)
        self.player.control("skip", -30)
        self.assertAlmostEqual(self.player.status()["position"], 10, delta=1)
        self.player.control("skip", 9999)
        self.assertAlmostEqual(self.tv.position(), 59, delta=1)
        self.player.control("seek", 25)
        self.player.control("pause")
        self.assertEqual(self.player.status()["phase"], "paused")
        self.player.control("resume")
        self.assertEqual(self.player.status()["phase"], "playing")
        self.player.control("stop")
        self.assertEqual(self.player.status()["phase"], "stopped")
        self.assertIsNone(self.tv.app)
        self.assertAlmostEqual(self.store.file(plain())["position"], 25, delta=1)
        self.assertEqual(self.messages("error") + self.messages("warn"), "")
        with self.assertRaises(PlayerError):
            self.player.control("pause")

    def test_finished_resets_position(self):
        self.start(at=20)
        self.tv.announce("IDLE", "FINISHED", 0)
        self.until("finished")
        self.assertEqual(self.store.file(plain())["position"], 0)

    def test_new_file_replaces_current(self):
        self.start(at=10)
        first = self.sent("LOAD")[0]["media"]["contentId"]
        state = self.start(multitrack(), audio=1)
        self.assertEqual(state["path"], multitrack())
        self.assertGreaterEqual(self.store.file(plain())["position"], 10)
        self.assertEqual(self.messages("error"), "")
        self.assertEqual(self.tv.launches, 1)
        with self.assertRaises(urllib.error.URLError):  # the old file is no longer served
            fetch(first)

    def test_unsupported_never_reaches_tv(self):
        self.player.play(hevc())
        self.assertEqual(self.until("error")["message"], "Vidéo non prise en charge")
        self.assertEqual(self.tv.received, [])

    def test_unreachable_tv(self):
        self.tv.close()
        self.player.play(plain())
        self.assertEqual(self.until("error")["message"], "La TV ne répond pas")

    def test_missing_tv(self):
        self.store._data["device"] = None
        with self.assertRaises(PlayerError):
            self.player.play(plain())


class Files(unittest.TestCase):
    def test_ranges(self):
        for header, expected in {
            None: None,
            "bytes=0-": (0, 99),
            "bytes=10-19": (10, 19),
            "bytes=90-500": (90, 99),
            "bytes=-10": (90, 99),
            "bytes=1-2,5-6": None,
        }.items():
            with self.subTest(header):
                self.assertEqual(parse_range(header, 100), expected)
        with self.assertRaises(ValueError):
            parse_range("bytes=100-", 100)

    def test_parallel_requests_and_secret_url(self):
        server = FileServer(plain(), "127.0.0.1")
        self.addCleanup(server.close)
        size = Path(plain()).stat().st_size
        results = []
        threads = [threading.Thread(target=lambda: results.append(fetch(server.url, "bytes=5-"))) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(results, [(206, size - 5)] * 8)
        self.assertEqual(fetch(server.url), (200, size))
        with self.assertRaises(urllib.error.HTTPError) as caught:
            fetch(server.url.rsplit("/", 1)[0] + "/video.mp4")
        caught.exception.close()
