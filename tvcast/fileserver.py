"""Sert un seul fichier à la TV, le temps d'une lecture."""

import re
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

CHUNK = 256 * 1024
TYPES = {".mp4": "video/mp4", ".m4v": "video/mp4", ".mkv": "video/x-matroska", ".mov": "video/quicktime"}
_RANGE = re.compile(r"bytes=(\d*)-(\d*)")


def parse_range(header: str | None, size: int) -> tuple[int, int] | None:
    """Bornes incluses. None : fichier entier. Lève ValueError si la plage est hors du fichier."""
    match = _RANGE.fullmatch(header.strip()) if header else None
    if not match or match.groups() == ("", ""):
        return None  # en-tête absent ou forme non gérée : la norme permet de l'ignorer
    first, last = match.groups()
    if not first:
        start, end = max(0, size - int(last)), size - 1
    else:
        start, end = int(first), min(int(last), size - 1) if last else size - 1
    if start > end or start >= size:
        raise ValueError(header)
    return start, end


class FileServer:
    """Plusieurs requêtes à la fois : pendant un saut, la TV en ouvre une avant d'avoir fermé la précédente."""

    def __init__(self, file: str, address: str):
        path = Path(file)
        size = path.stat().st_size
        kind = TYPES.get(path.suffix.lower(), "application/octet-stream")
        # Le jeton évite que le reste du réseau devine l'adresse ; il distingue aussi deux lectures.
        route = f"/{secrets.token_urlsafe(16)}{path.suffix.lower()}"
        self.content_type = kind
        self.requests = 0
        outer = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            timeout = 120

            def _cors(self) -> None:
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Headers", "Range, Content-Type, Accept-Encoding")
                self.send_header("Access-Control-Expose-Headers", "Content-Length, Content-Range, Accept-Ranges")

            def _empty(self, status: int, **headers: str) -> None:
                self.send_response(status)
                self._cors()
                for name, value in headers.items():
                    self.send_header(name.replace("_", "-"), value)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def do_OPTIONS(self) -> None:
                self._empty(204)

            def do_GET(self) -> None:
                if self.path != route:
                    return self._empty(404)
                outer.requests += 1
                try:
                    bounds = parse_range(self.headers.get("Range"), size)
                except ValueError:
                    return self._empty(416, Content_Range=f"bytes */{size}")
                start, end = bounds or (0, size - 1)
                self.send_response(206 if bounds else 200)
                self._cors()
                self.send_header("Content-Type", kind)
                self.send_header("Accept-Ranges", "bytes")
                if bounds:
                    self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                self.send_header("Content-Length", str(end - start + 1))
                self.end_headers()
                if self.command == "HEAD":
                    return None
                left = end - start + 1
                try:
                    with path.open("rb") as source:
                        source.seek(start)
                        while left and (data := source.read(min(CHUNK, left))):
                            self.wfile.write(data)
                            left -= len(data)
                except OSError:
                    pass  # normal : la TV ferme la connexion quand elle saute ou s'arrête
                if left:
                    self.close_connection = True
                return None

            do_HEAD = do_GET

            def log_message(self, *args) -> None:
                pass

        class Server(ThreadingHTTPServer):
            def handle_error(self, *args) -> None:
                pass  # connexion rompue par la TV

        self._server = Server((address, 0), Handler)
        self.url = f"http://{address}:{self._server.server_address[1]}{route}"
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
