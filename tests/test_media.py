import hashlib
import json
import subprocess
import sys
import threading
import unicodedata
import unittest
from pathlib import Path

from tellyplay import media

from .base import Case, hevc, multitrack, plain, subtitled


class Titles(unittest.TestCase):
    def test_clean(self):
        for name, title in {
            "Les.Marées.S01e02.[720p].mp4": "Les Marées, S01E02",
            "La.Vallée.haute.1995.MULTi.1080p.mkv": "La Vallée haute",
            "Dernier tram (2019).mp4": "Dernier tram",
            "[Groupe] Mon film.mkv": "Mon film",
            "2012.mkv": "2012",
            "Un film; S02E03.mkv": "Un film, S02E03",
            "1917.2019.1080p.mkv": "1917",
            "S01E02.mkv": "S01E02",
        }.items():
            with self.subTest(name):
                self.assertEqual(media.clean_title("/x/" + name), title)


# ci.yml runs this class on macOS.
@unittest.skipUnless(sys.platform == "darwin", "needs macOS: F_GETPATH and a case-insensitive disk")
class Paths(Case):
    def test_one_name_per_file(self):
        real = self.dir.resolve() / "Été.mp4"
        real.touch()
        (self.dir / "lien").symlink_to(self.dir)
        for path in (real, self.dir / "lien" / "Été.mp4", self.dir / unicodedata.normalize("NFD", "Été.mp4"), self.dir / "ÉTÉ.MP4"):
            self.assertEqual(media.canonical(str(path)), str(real))


class Media(Case):
    def streams(self, path):
        cmd = [self.cfg.ffprobe, "-v", "error", "-show_streams", "-of", "json", str(path)]
        return json.loads(subprocess.check_output(cmd))["streams"]

    def test_verdicts(self):
        for path, verdict in ((plain(), "compatible"), (subtitled(), "convert"), (multitrack(), "convert")):
            with self.subTest(path):
                self.assertEqual(media.analyze(path, self.cfg).verdict, verdict)
        self.assertEqual(media.analyze(hevc(), self.cfg).verdict, "unsupported")

    def test_other_track_of_compatible_file(self):
        with self.assertRaises(media.MediaError):
            media.analyze(plain(), self.cfg, 3)

    def test_unreadable(self):
        junk = self.dir / "x.mp4"
        junk.write_text("pas une vidéo")
        with self.assertRaises(media.MediaError):
            media.analyze(str(junk), self.cfg)

    def test_remux_keeps_original_and_video(self):
        path = subtitled()
        before = hashlib.md5(Path(path).read_bytes()).hexdigest()
        progress = []
        copy = media.convert(media.analyze(path, self.cfg), self.cfg, progress.append)
        self.assertEqual(media.analyze(str(copy), self.cfg).verdict, "compatible")
        self.assertEqual(hashlib.md5(Path(path).read_bytes()).hexdigest(), before)
        self.assertEqual(progress[-1], 1.0)
        self.assertEqual(list(self.cfg.cache_dir.glob("*.part")), [])

    def test_chosen_track_becomes_stereo_aac(self):
        copy = media.convert(media.analyze(multitrack(), self.cfg, 1), self.cfg)
        audio = [s for s in self.streams(copy) if s["codec_type"] == "audio"]
        self.assertEqual([(a["codec_name"], a["channels"], a["tags"]["language"]) for a in audio], [("aac", 2, "eng")])

    def test_cancel_leaves_nothing(self):
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(media.Cancelled):
            media.convert(media.analyze(multitrack(), self.cfg), self.cfg, cancel=cancel)
        self.assertEqual(list(self.cfg.cache_dir.iterdir()), [])

    def test_frame(self):
        self.assertTrue(media.frame(subtitled(), 12.4, self.cfg).startswith(b"\xff\xd8"))
