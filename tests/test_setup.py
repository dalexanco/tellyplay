"""Missing tools: detection, installation, advice. Everything here is fake, no real Homebrew is called."""

import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from tellyplay.config import Config
from tellyplay.installer import Installer, InstallError, advice
from tellyplay.server import App, make_server
from tellyplay.store import Store

from .test_server import request

ROOT = Path(__file__).parents[1]
SETUP = ROOT / "ui/src/setup.sh"
SYSTEM = "/usr/bin:/bin"  # no ffmpeg or Homebrew here, and Apple's Python is ignored


# setup.sh is run by the /bin/sh of macOS, and on Linux ffmpeg is in /usr/bin. ci.yml runs this module on macOS.
@unittest.skipUnless(sys.platform == "darwin", "simulates a bare Mac: needs macOS /bin/sh and no ffmpeg in /usr/bin")
class Sandbox(unittest.TestCase):
    """A bare Mac: only `self.bin` can contain tools."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="tellyplay-setup-")).resolve()
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.bin = self.dir / "bin"
        self.bin.mkdir()
        env = {k: v for k, v in os.environ.items() if not k.startswith("TELLYPLAY_")}
        env |= {"PATH": SYSTEM, "TELLYPLAY_EXTRA_PATH": str(self.bin), "TELLYPLAY_DATA": str(self.dir / "data")}
        env |= {"TELLYPLAY_CACHE": str(self.dir / "cache"), "TELLYPLAY_PORT": "1"}  # port 1: no daemon
        patch = mock.patch.dict(os.environ, env, clear=True)
        patch.start()
        self.addCleanup(patch.stop)

    def tool(self, name: str, script: str = "exit 0") -> Path:
        path = self.bin / name
        path.write_text(f"#!/bin/sh\n{script}\n")
        path.chmod(0o755)
        return path

    def brew(self, after: str = "") -> Path:
        """A fake brew that records its arguments and "installs" ffmpeg, unless `after` exits first."""
        make = "".join(f'printf "#!/bin/sh\\n" > "{self.bin}/{t}"; chmod +x "{self.bin}/{t}"\n' for t in ("ffmpeg", "ffprobe"))
        return self.tool("brew", f'echo "$@" >> "{self.dir}/calls"\necho "==> Fetching ffmpeg"\n{after}\n{make}')

    def calls(self) -> list[str]:
        path = self.dir / "calls"
        return path.read_text().splitlines() if path.exists() else []


class Detection(Sandbox):
    def test_tool_appears_and_disappears_while_running(self):
        cfg = Config()
        self.assertEqual(cfg.tools(), {"ffmpeg": False, "ffprobe": False})
        self.assertEqual(cfg.ffprobe, "ffprobe")
        path = self.tool("ffprobe")
        self.assertEqual(cfg.missing(), ["ffmpeg"])
        self.assertEqual(cfg.ffprobe, str(path))  # this is also what media.py will run
        path.unlink()
        self.assertEqual(cfg.missing(), ["ffmpeg", "ffprobe"])

    def test_advice(self):
        self.assertIn("https://brew.sh", advice(["ffmpeg", "ffprobe"], Config()))
        self.brew()
        text = advice(["ffprobe"], Config())
        self.assertIn("ffprobe is missing", text)
        self.assertIn("brew install ffmpeg", text)
        self.assertNotIn("brew.sh", text)


class Installation(Sandbox):
    def setUp(self):
        super().setUp()
        self.logged = []
        self.installer = Installer(Config(), lambda *args: self.logged.append(args))
        self.addCleanup(self.installer.cancel)

    def wait(self) -> dict:
        end = time.monotonic() + 10
        while time.monotonic() < end:
            status = self.installer.status()
            if status["state"] != "running":
                return status
            time.sleep(0.02)
        self.fail(f"The installation never ends: {status}")

    def test_without_homebrew(self):
        self.assertIsNone(self.installer.status()["command"])
        with self.assertRaisesRegex(InstallError, "Homebrew"):
            self.installer.start()

    def test_success(self):
        brew = self.brew()
        self.assertEqual(self.installer.status()["command"], f"{brew} install ffmpeg")
        self.assertEqual(self.calls(), [])  # nothing starts without being asked
        self.installer.start()
        status = self.wait()
        self.assertEqual((status["state"], status["error"]), ("done", ""))
        self.assertEqual(status["lines"], ["==> Fetching ffmpeg"])
        self.assertEqual(self.calls(), ["install ffmpeg"])
        with self.assertRaisesRegex(InstallError, "Nothing to install"):
            self.installer.start()

    def test_failure_then_retry(self):
        self.brew("echo 'Error: no network' >&2; exit 3")
        self.installer.start()
        status = self.wait()
        self.assertEqual(status["state"], "failed")
        self.assertIn("code 3", status["error"])
        self.assertIn("Error: no network", status["lines"])
        self.assertIn("no network", self.logged[-1][1])
        self.brew()
        self.installer.start()
        status = self.wait()
        self.assertEqual((status["state"], status["error"]), ("done", ""))
        self.assertNotIn("Error: no network", status["lines"])

    def test_brew_succeeds_but_tool_still_missing(self):
        self.brew("exit 0")
        self.installer.start()
        status = self.wait()
        self.assertEqual(status["state"], "failed")
        self.assertIn("still cannot be found", status["error"])

    def test_unlaunchable_brew(self):
        self.brew().write_text("#!/absent/interpreter\n")
        self.installer.start()
        status = self.wait()
        self.assertEqual(status["state"], "failed")
        self.assertIn("Could not start Homebrew", status["error"])

    def test_one_at_a_time_and_cancel(self):
        self.brew(f'sleep 60 & echo $! > "{self.dir}/child"; wait')
        self.installer.start()
        with self.assertRaisesRegex(InstallError, "already running"):
            self.installer.start()
        child = self.dir / "child"
        while not (child.exists() and child.read_text().strip()):
            time.sleep(0.02)
        self.installer.cancel()
        self.assertEqual(self.wait()["state"], "idle")
        time.sleep(0.1)
        with self.assertRaises(ProcessLookupError):  # what brew had started stops too
            os.kill(int(child.read_text()), 0)


class Route(Sandbox):
    def test_install_through_the_api(self):
        self.brew()
        cfg = Config()
        server = make_server(App(cfg, Store(cfg.data_dir)), 0)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        port = server.server_address[1]
        call = lambda *args: json.loads(request(port, *args)[1])  # noqa: E731

        self.assertEqual(call("GET", "/status")["tools"], {"ffmpeg": False, "ffprobe": False})
        # A command slipped into the request is ignored.
        call("POST", "/install", {"command": f"touch {self.dir}/pwned", "formula": "evil"})
        for _ in range(200):
            status = call("GET", "/status")
            if status["install"]["state"] != "running":
                break
            time.sleep(0.02)
        self.assertEqual(status["install"]["state"], "done")
        self.assertEqual(status["tools"], {"ffmpeg": True, "ffprobe": True})
        self.assertEqual(self.calls(), ["install ffmpeg"])
        self.assertFalse((self.dir / "pwned").exists())
        self.assertEqual(request(port, "POST", "/install", {})[0], 409)


class CommandLine(Sandbox):
    def tellyplay(self, *args, **env):
        cmd = [sys.executable, "-m", "tellyplay", *args]
        return subprocess.run(cmd, cwd=ROOT, env={**os.environ, **env}, capture_output=True, text=True, timeout=30)

    def test_missing_tools(self):
        out = self.tellyplay("film.mkv", "--check")
        self.assertEqual(out.returncode, 1)
        self.assertIn("ffmpeg and ffprobe are missing", out.stderr)
        self.assertIn("https://brew.sh", out.stderr)
        self.brew()
        self.assertIn("brew install ffmpeg", self.tellyplay("film.mkv").stderr)
        self.assertEqual(self.calls(), [])  # never installs automatically

    def test_missing_python_module(self):
        fake = self.dir / "modules/pychromecast"
        fake.mkdir(parents=True)
        (fake / "__init__.py").write_text("raise ModuleNotFoundError(\"No module\", name='pychromecast')")
        out = self.tellyplay("--help", PYTHONPATH=str(fake.parent))
        self.assertEqual(out.returncode, 1)
        self.assertIn("-m pip install -e", out.stderr)
        self.assertNotIn("Traceback", out.stderr)


class Diagnosis(Sandbox):
    """setup.sh, which the app runs when the daemon does not start."""

    def setUp(self):
        super().setUp()
        self.repo = self.dir / "mon dépôt d'essai"  # space, accent and apostrophe
        self.repo.mkdir()
        (self.repo / "pyproject.toml").touch()
        self.venv = self.repo / ".venv"

    def diagnose(self, binary: str = "") -> dict:
        cmd = ["/bin/sh", "-c", SETUP.read_text(), "tellyplay-setup", str(self.repo), binary or f"{self.venv}/bin/tellyplay"]
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=20, check=True)
        self.assertEqual(out.stderr, "")
        return dict(line.split("=", 1) for line in out.stdout.splitlines())

    def fake_python(self, version_ok: bool = True) -> None:
        """A python3 that can only create a .venv whose pip "installs" a tellyplay command."""
        inner = self.dir / "inner"
        inner.write_text(
            '#!/bin/sh\n[ "$1" = -c ] && exit 0\n[ "$3" = --version ] && exit 0\n'
            f'echo "$@" >> "{self.dir}/calls"\n'
            'here=$(dirname "$0"); printf "#!/bin/sh\\n" > "$here/tellyplay"; chmod +x "$here/tellyplay"\n'
        )
        inner.chmod(0o755)
        self.tool(
            "python3",
            f'[ "$1" = -c ] && exit {0 if version_ok else 1}\n[ "$3" = --clear ] && rm -r "$4" && shift\n'
            f'mkdir -p "$3/bin" && cp "{inner}" "$3/bin/python"',
        )

    def test_nothing_installed_then_homebrew_then_python(self):
        self.assertEqual((self.diagnose()["problem"], self.diagnose()["command"]), ("brew", ""))
        brew = self.tool("brew")
        found = self.diagnose()
        self.assertEqual((found["problem"], found["command"]), ("python", f"{brew} install python"))
        self.fake_python(version_ok=False)
        self.assertEqual(self.diagnose()["problem"], "python")
        self.fake_python()
        self.assertEqual(self.diagnose()["problem"], "venv")

    def test_command_builds_the_environment(self):
        self.fake_python()
        found = self.diagnose()
        self.assertEqual((found["problem"], found["python"]), ("venv", "1"))
        self.assertNotIn("--clear", found["command"])
        self.assertEqual(found["rebuild"], "")
        self.assertFalse(self.venv.exists())  # the diagnosis writes nothing
        subprocess.run(found["command"], shell=True, check=True)
        self.assertEqual(self.calls(), [f"-m pip install -e {self.repo}"])
        self.assertEqual(self.diagnose()["problem"], "")

    def test_missing_dependency_keeps_the_environment(self):
        self.fake_python()
        subprocess.run(self.diagnose()["command"], shell=True, check=True)
        self.venv.joinpath("bin/tellyplay").write_text("#!/bin/sh\nexit 1\n")
        found = self.diagnose()
        command = found["command"]
        self.assertEqual(found["rebuild"], "")
        self.assertEqual(shlex.split(command), [f"{self.venv}/bin/python", "-m", "pip", "install", "-e", str(self.repo)])

    def test_broken_environment_is_rebuilt(self):
        self.fake_python()
        (self.venv / "bin").mkdir(parents=True)
        (self.venv / "bin/python").symlink_to("/absent/python3")  # Python uninstalled since then
        found = self.diagnose()
        command = found["command"]
        self.assertIn("-m venv --clear ", command)
        self.assertEqual(found["rebuild"], "1")  # the screen warns that the folder will be erased
        subprocess.run(command, shell=True, check=True)
        self.assertEqual(self.diagnose()["problem"], "")

    def test_moved_repository_and_custom_command(self):
        (self.repo / "pyproject.toml").unlink()
        self.assertEqual((self.diagnose()["problem"], self.diagnose()["command"]), ("repo", ""))
        found = self.diagnose("/absent/bin/tellyplay")
        self.assertEqual((found["problem"], found["command"]), ("custom", ""))

    def test_command_in_the_home_folder(self):
        # Space, apostrophe, accent, and what a shell would expand if the path were not quoted.
        home = self.dir / "Zoé's \"home\" $USER `id`"
        os.environ["HOME"] = str(home)
        found = self.diagnose("~/.tellyplay/bin/tellyplay")
        self.assertEqual((found["problem"], found["command"], found["python"]), ("custom", "", ""))
        self.fake_python()
        self.assertEqual(self.diagnose("~/.tellyplay/bin/tellyplay")["python"], "1")
        command = home / ".tellyplay/bin/tellyplay"
        command.parent.mkdir(parents=True)
        command.write_text("#!/bin/sh\nexit 0\n")
        command.chmod(0o755)
        self.assertEqual(self.diagnose("~/.tellyplay/bin/tellyplay")["problem"], "")
        self.assertEqual(self.calls(), [])  # nothing is installed

    def test_only_the_home_prefix_is_expanded(self):
        os.environ["HOME"] = str(self.dir)
        self.tool("tellyplay")
        for path in ("$HOME/bin/tellyplay", "/~/bin/tellyplay", "~nobody/bin/tellyplay"):
            self.assertEqual(self.diagnose(path)["problem"], "custom", path)
        self.assertEqual(self.diagnose("~/bin/tellyplay")["problem"], "")

    def test_reports_ffmpeg(self):
        self.assertEqual(self.diagnose()["ffmpeg"], "")
        path = self.tool("ffmpeg")
        self.assertEqual((self.diagnose()["ffmpeg"], self.diagnose()["ffprobe"]), (str(path), ""))
