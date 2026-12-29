"""État durable : positions par fichier, TV choisie, journal."""

import json
import os
import threading
import time
from pathlib import Path

MAX_EVENTS = 500


class Store:
    def __init__(self, data_dir: Path):
        self.path = data_dir / "state.json"
        self._lock = threading.RLock()
        self._data = {"files": {}, "device": None, "devices": [], "events": [], "next_event": 1}
        try:
            self._data.update(json.loads(self.path.read_text()))
        except FileNotFoundError:
            pass
        except (json.JSONDecodeError, TypeError, ValueError):
            # On garde le fichier abîmé de côté plutôt que d'écraser les positions.
            broken = self.path.with_name(f"state.broken-{int(time.time())}.json")
            self.path.replace(broken)
            self.log("État illisible, reparti de zéro", str(broken), "warn")

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._data, ensure_ascii=False, indent=1))
        os.replace(tmp, self.path)

    # Fichiers
    def file(self, path: str) -> dict:
        with self._lock:
            return dict(self._data["files"].get(path, {}))

    def update_file(self, path: str, **values) -> None:
        with self._lock:
            self._data["files"].setdefault(path, {"position": 0}).update(values)
            self._save()

    def files(self) -> dict[str, dict]:
        with self._lock:
            return {p: dict(f) for p, f in self._data["files"].items()}

    def forget(self, path: str) -> None:
        with self._lock:
            if self._data["files"].pop(path, None) is not None:
                self._save()

    # TV
    @property
    def device(self) -> dict | None:
        with self._lock:
            return self._data["device"]

    @property
    def devices(self) -> list[dict]:
        with self._lock:
            return list(self._data["devices"])

    def set_devices(self, devices: list[dict]) -> None:
        with self._lock:
            self._data["devices"] = devices
            current = self._data["device"]
            if current:  # même TV, IP éventuellement changée
                same = [d for d in devices if d["name"] == current["name"]]
                self._data["device"] = same[0] if same else current
                if not same:  # éteinte ou muette pour l'instant : elle reste proposée
                    self._data["devices"] = [current, *devices]
            elif len(devices) == 1:
                self._data["device"] = devices[0]
            self._save()

    def choose_device(self, ip: str) -> dict:
        with self._lock:
            device = next((d for d in self._data["devices"] if d["ip"] == ip), {"ip": ip, "name": ip, "model": ""})
            self._data["device"] = device
            self._save()
            return device

    # Journal
    def log(self, message: str, detail: str = "", level: str = "info") -> None:
        with self._lock:
            event = {"id": self._data["next_event"], "time": time.time(), "level": level}
            event |= {"message": message, "detail": detail}
            self._data["next_event"] += 1
            self._data["events"] = [*self._data["events"], event][-MAX_EVENTS:]
            self._save()

    def events(self, since: int = 0) -> list[dict]:
        with self._lock:
            return [e for e in self._data["events"] if e["id"] > since]
