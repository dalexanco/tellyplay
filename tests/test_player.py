import time

from tvcast.player import PlayerError
from tvcast.store import Store

from .base import Case, hevc, multitrack, plain, subtitled


class Playing(Case):
    def test_compatible_file_is_sent_as_is(self):
        self.player.play(plain())
        self.until("playing")
        cast = self.calls("cast")[0]
        self.assertEqual(cast[-1], plain())
        self.assertIn("--no-subs", cast)
        self.assertFalse(self.cfg.cache_dir.exists())

    def test_subtitled_file_is_converted_then_resumed(self):
        path = subtitled()
        self.store.update_file(path, position=20)
        self.player.play(path)
        state = self.until("playing")
        cast = self.calls("cast")[0]
        self.assertTrue(cast[-1].startswith(str(self.cfg.cache_dir)))
        self.assertEqual(cast[cast.index("--seek-to") + 1], "00:00:20")
        self.assertGreaterEqual(state["position"], 20)

    def test_cut_keeps_position_across_restart(self):
        self.player.play(plain(), at=30)
        self.until("playing")
        time.sleep(0.5)
        (self.fake / "cut").touch()
        self.until("cut")
        saved = Store(self.cfg.data_dir).file(plain())["position"]
        self.assertTrue(30 <= saved < 35, saved)
        self.assertIn("catt : code 0", self.messages("error"))

    def test_silent_rejection(self):
        (self.fake / "scenario").write_text("reject")
        self.store.update_file(plain(), position=12)
        self.player.play(plain())
        self.until("rejected")
        self.assertEqual(self.store.file(plain())["position"], 12)
        self.assertEqual(len(self.calls("cast")), 1)

    def test_retry_when_app_is_refused(self):
        (self.fake / "scenario").write_text("refuse:2")
        self.player.play(plain())
        self.until("playing")
        self.assertEqual(len(self.calls("cast")), 3)

    def test_gives_up_after_three_refusals(self):
        (self.fake / "scenario").write_text("refuse:9")
        self.player.play(plain())
        self.until("error")
        self.assertEqual(len(self.calls("cast")), 3)
        self.assertIn("Failed to execute start app", self.messages("error"))

    def test_controls(self):
        self.player.play(plain())
        self.until("playing")
        self.player.control("seek", 40)
        self.assertAlmostEqual(self.player.status()["position"], 40, delta=1)
        self.player.control("skip", -30)
        self.assertAlmostEqual(self.player.status()["position"], 10, delta=2)
        self.player.control("skip", 9999)
        self.assertLess(self.player.status()["position"], 60.1)
        self.player.control("seek", 25)
        self.player.control("pause")
        time.sleep(0.5)
        self.assertEqual(self.player.status()["phase"], "paused")
        self.player.control("resume")
        self.assertEqual(self.player.status()["phase"], "playing")
        self.player.control("stop")
        self.assertEqual(self.player.status()["phase"], "stopped")
        self.assertAlmostEqual(self.store.file(plain())["position"], 25, delta=4)
        self.assertEqual(self.messages("error"), "")
        with self.assertRaises(PlayerError):
            self.player.control("pause")

    def test_finished_resets_position(self):
        self.player.play(plain(), at=55)
        self.until("playing")
        (self.fake / "cut").touch()
        self.until("finished")
        self.assertEqual(self.store.file(plain())["position"], 0)

    def test_new_file_replaces_current_without_error(self):
        self.player.play(plain(), at=10)
        self.until("playing")
        self.player.play(multitrack(), audio=1)
        state = self.until("playing")
        self.assertEqual(state["path"], multitrack())
        self.assertGreaterEqual(self.store.file(plain())["position"], 10)
        self.assertEqual(self.messages("error"), "")
        self.assertEqual(self.calls("stop"), [])

    def test_unsupported_never_reaches_tv(self):
        self.player.play(hevc())
        self.assertEqual(self.until("error")["message"], "Vidéo non prise en charge")
        self.assertEqual(self.calls("cast"), [])

    def test_missing_tv(self):
        self.store._data["device"] = None
        with self.assertRaises(PlayerError):
            self.player.play(plain())
