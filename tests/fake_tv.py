"""Local fake TV: speaks the real Cast protocol (TLS, protobuf) and really downloads the file."""

import json
import socket
import ssl
import struct
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

from pychromecast.generated.cast_channel_pb2 import CastMessage

RECEIVER = "urn:x-cast:com.google.cast.receiver"
MEDIA = "urn:x-cast:com.google.cast.media"
HEARTBEAT = "urn:x-cast:com.google.cast.tp.heartbeat"
APP = "CC1AD845"


class FakeTv:
    def __init__(self, folder: Path, duration: float = 60):
        self.duration = duration
        self.scenario = "ok"  # ok | reject | silent | mute
        self.refusals = 0  # how many times to refuse opening the player
        self.received: list[dict] = []
        self.launches = 0
        self.downloads: list[tuple[int, int]] = []  # (HTTP status, bytes)
        self._lock = threading.RLock()
        self._clients: list[ssl.SSLSocket] = []
        self.app: str | None = None
        self._session = 0
        self._media: dict | None = None
        self._state, self._pos, self._since, self._media_id = "IDLE", 0.0, 0.0, 0

        cert, key = folder / "cert.pem", folder / "key.pem"
        if not cert.exists():
            cmd = ["/usr/bin/openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=tv"]
            subprocess.run([*cmd, "-keyout", key, "-out", cert], check=True, capture_output=True)
        self._tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self._tls.load_cert_chain(cert, key)
        self._socket = socket.create_server(("127.0.0.1", 0))
        self.port = self._socket.getsockname()[1]
        threading.Thread(target=self._accept, daemon=True).start()

    @property
    def device(self) -> dict:
        uuid = "00000000-0000-4000-8000-000000000001"
        return {"ip": "127.0.0.1", "port": self.port, "name": "Fake TV", "model": "Test", "uuid": uuid, "type": "cast"}

    # Network
    def _accept(self) -> None:
        while True:
            try:
                raw, _ = self._socket.accept()
            except OSError:
                return
            threading.Thread(target=self._client, args=(raw,), daemon=True).start()

    def _client(self, raw: socket.socket) -> None:
        conn = None
        try:
            conn = self._tls.wrap_socket(raw, server_side=True)
            with self._lock:
                self._clients.append(conn)
            stream = conn.makefile("rb")
            while len(head := stream.read(4)) == 4:
                message = CastMessage()
                message.ParseFromString(stream.read(struct.unpack(">I", head)[0]))
                self._handle(conn, message.namespace, json.loads(message.payload_utf8))
        except (OSError, ValueError):
            pass
        finally:
            with self._lock:
                if conn in self._clients:
                    self._clients.remove(conn)
            (conn or raw).close()

    def _send(self, conn, namespace: str, data: dict) -> None:
        source = f"app-{self._session}" if namespace == MEDIA else "receiver-0"
        msg = CastMessage(protocol_version=CastMessage.CASTV2_1_0, source_id=source, destination_id="*")
        msg.namespace, msg.payload_type, msg.payload_utf8 = namespace, CastMessage.STRING, json.dumps(data)
        raw = msg.SerializeToString()
        try:
            with self._lock:
                conn.sendall(struct.pack(">I", len(raw)) + raw)
        except OSError:
            pass

    def _broadcast(self, namespace: str, data: dict) -> None:
        with self._lock:
            for conn in list(self._clients):
                self._send(conn, namespace, data)

    def drop_connections(self) -> None:
        """Brief network drop: the TV keeps playing."""
        with self._lock:
            for conn in self._clients:
                conn.shutdown(socket.SHUT_RDWR)

    def close(self) -> None:
        try:
            self._socket.shutdown(socket.SHUT_RDWR)  # on Linux, close() alone leaves a pending accept() listening
        except OSError:
            pass  # macOS refuses to shut down a listening socket
        self._socket.close()
        self.drop_connections()

    # State
    def _receiver_status(self, request: int = 0) -> dict:
        apps = []
        if self.app:
            app = {"appId": self.app, "displayName": "Player", "sessionId": f"s{self._session}", "statusText": ""}
            apps = [{**app, "transportId": f"app-{self._session}", "namespaces": [{"name": MEDIA}]}]
        volume = {"level": 1.0, "muted": False}
        return {"type": "RECEIVER_STATUS", "requestId": request, "status": {"applications": apps, "volume": volume}}

    def position(self) -> float:
        return self._pos + (time.monotonic() - self._since if self._state == "PLAYING" else 0)

    def _media_status(self, request: int = 0, reason: str | None = None) -> dict:
        status = []
        if self._media:
            entry = {"mediaSessionId": self._media_id, "playerState": self._state, "currentTime": self.position()}
            entry |= {"playbackRate": 1, "supportedMediaCommands": 15, "media": self._media}
            status = [entry | ({"idleReason": reason} if reason else {})]
        return {"type": "MEDIA_STATUS", "requestId": request, "status": status}

    def _become(self, state: str, position: float | None = None) -> None:
        self._pos = self.position() if position is None else position
        self._state, self._since = state, time.monotonic()

    # Remote control actions and incidents
    def announce(self, state: str, reason: str | None = None, position: float | None = None) -> None:
        with self._lock:
            self._become(state, position)
            self._broadcast(MEDIA, self._media_status(reason=reason))

    def go_home(self) -> None:
        with self._lock:
            self.app = self._media = None
            self._become("IDLE", 0)
            self._broadcast(RECEIVER, self._receiver_status())

    # Protocol
    def _handle(self, conn, namespace: str, data: dict) -> None:
        kind, request = data.get("type"), data.get("requestId", 0)
        if namespace == HEARTBEAT:
            if kind == "PING":
                self._send(conn, HEARTBEAT, {"type": "PONG"})
            return
        with self._lock:
            self.received.append({**data, "ns": namespace})
            if namespace == RECEIVER:
                if kind == "LAUNCH":
                    self.launches += 1
                    if self.refusals:
                        self.refusals -= 1
                        self._send(conn, RECEIVER, {"type": "LAUNCH_ERROR", "requestId": request, "reason": "ERROR"})
                        return
                    self.app, self._session, self._media = data["appId"], self._session + 1, None
                elif kind == "STOP":
                    self.app = self._media = None
                    self._become("IDLE")
                self._send(conn, RECEIVER, self._receiver_status(request))
            elif namespace == MEDIA:
                self._handle_media(conn, kind, request, data)

    def _handle_media(self, conn, kind: str, request: int, data: dict) -> None:
        if kind == "LOAD":
            if self.scenario == "mute":
                return
            self._media = {**data["media"], "duration": self.duration}
            self._media_id += 1
            if self.scenario == "reject":
                self._become("IDLE", 0)
                failed = {"type": "LOAD_FAILED", "requestId": request, "itemId": 1, "detailedErrorCode": 104}
                self._send(conn, MEDIA, failed)
                return
            self._become("BUFFERING", data.get("currentTime") or 0)
            self._send(conn, MEDIA, self._media_status(request))
            threading.Thread(target=self._start, args=(self._media["contentId"],), daemon=True).start()
            return
        if kind == "PAUSE":
            self._become("PAUSED")
        elif kind == "PLAY":
            self._become("PLAYING")
        elif kind == "SEEK":
            self._become("PLAYING", data["currentTime"])
        elif kind == "STOP":
            self._become("IDLE")
        self._send(conn, MEDIA, self._media_status(request, "CANCELLED" if kind == "STOP" else None))

    def _start(self, url: str) -> None:
        self.downloads.append(fetch(url, "bytes=0-"))
        if self.scenario == "silent":  # as with mov_text: the file is requested, then nothing
            self.announce("IDLE", "ERROR")
        else:
            self.announce("PLAYING")


def fetch(url: str, byte_range: str | None = None) -> tuple[int, int]:
    request = urllib.request.Request(url, headers={"Range": byte_range} if byte_range else {})
    with urllib.request.urlopen(request, timeout=5) as answer:
        return answer.status, len(answer.read())
