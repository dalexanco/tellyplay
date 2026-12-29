"""Seul module qui parle à la TV, à travers la commande `catt`.

Constats faits dans le code de catt 0.13.3, utiles pour lire ses sorties :
- `cast` sert le fichier et quitte avec le code 0 dès le premier état IDLE ou UNKNOWN, même passager ;
- un refus du fichier par la TV (load_media_failed) passe pour un démarrage, d'où le code 0 aussi ;
- sans --no-subs, il charge tout seul un .srt voisin.
"""

import json
import subprocess
import tempfile

RECEIVER_APP = "CC1AD845"
START_REFUSED = "Failed to execute start app"


class CattError(Exception):
    pass


def hms(seconds: float) -> str:
    s = max(0, int(seconds))
    return f"{s // 3600:02}:{s % 3600 // 60:02}:{s % 60:02}"


class CastProcess:
    """`catt cast` en cours : il doit vivre aussi longtemps que la lecture."""

    def __init__(self, cmd: list[str]):
        self._output = tempfile.TemporaryFile("w+", errors="replace")
        try:
            self._proc = subprocess.Popen(
                cmd, stdin=subprocess.DEVNULL, stdout=self._output, stderr=subprocess.STDOUT, start_new_session=True
            )
        except FileNotFoundError as err:
            self._output.close()
            raise CattError("catt est introuvable") from err
        self.pid = self._proc.pid

    def exit_code(self) -> int | None:
        return self._proc.poll()

    def wait(self, timeout: float) -> bool:
        try:
            self._proc.wait(timeout)
            return True
        except subprocess.TimeoutExpired:
            return False

    def close(self) -> str:
        """Arrête le processus s'il tourne encore et rend la fin de sa sortie."""
        if self._proc.poll() is None:
            self._proc.terminate()
            if not self.wait(3):
                self._proc.kill()
                self._proc.wait()
        if self._output.closed:
            return ""
        self._output.seek(0)
        text = self._output.read().strip()
        self._output.close()
        return text[-600:]


class Catt:
    def __init__(self, binary: str):
        self.binary = binary

    def _run(self, *args: str, timeout: float = 40) -> str:
        try:
            out = subprocess.run(
                [self.binary, *args], capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL
            )
        except FileNotFoundError as err:
            raise CattError("catt est introuvable") from err
        except subprocess.TimeoutExpired as err:
            raise CattError(f"catt {args[-1]} : pas de réponse en {timeout:.0f} s") from err
        if out.returncode != 0:
            raise CattError((out.stderr.strip() or out.stdout.strip() or f"code {out.returncode}")[-600:])
        return out.stdout

    def scan(self) -> list[dict]:
        found = json.loads(self._run("scan", "-j", timeout=60))
        return [
            {"ip": d["host"], "name": d["friendly_name"], "model": f"{d['manufacturer']} {d['model_name']}".strip()}
            for d in found.values()
        ]

    def cast(self, ip: str, file: str, title: str, at: float) -> CastProcess:
        cmd = [self.binary, "-d", ip, "cast", "--no-subs", "--title", title]
        if at >= 1:
            cmd += ["--seek-to", hms(at)]
        return CastProcess([*cmd, file])

    def info(self, ip: str) -> dict:
        return json.loads(self._run("-d", ip, "info", "-j", timeout=20))

    def pause(self, ip: str) -> None:
        self._run("-d", ip, "pause")

    def resume(self, ip: str) -> None:
        self._run("-d", ip, "play")

    def seek(self, ip: str, position: float) -> None:
        self._run("-d", ip, "seek", hms(position))

    def stop(self, ip: str) -> None:
        self._run("-d", ip, "stop")
