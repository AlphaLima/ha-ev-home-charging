"""Eintragsspeicher (rein, ohne Home-Assistant-Importe, einzeln testbar)."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

MAX_NAME = 80
MAX_MESSAGE = 1000


@dataclass(frozen=True)
class LogEntry:
    ts: float                  # Unixzeit in s
    name: str                  # Quelle, z. B. "Überschussregler (beobachtet)"
    message: str
    entity_id: str | None = None


class EntryLog:
    """Ringpuffer der letzten Einträge, neueste zuerst."""

    def __init__(self, max_entries: int = 500) -> None:
        self.max_entries = max(1, int(max_entries))
        self._entries: list[LogEntry] = []

    def add(self, ts: float, name: Any, message: Any, entity_id: Any = None) -> LogEntry | None:
        """Fügt einen Eintrag hinzu; leere Meldungen werden verworfen."""
        msg = str(message or "").strip()[:MAX_MESSAGE]
        if not msg:
            return None
        entry = LogEntry(
            ts=float(ts),
            name=(str(name or "").strip() or "EV Home Charging")[:MAX_NAME],
            message=msg,
            entity_id=str(entity_id) if entity_id else None,
        )
        self._entries.insert(0, entry)
        del self._entries[self.max_entries:]
        return entry

    def __len__(self) -> int:
        return len(self._entries)

    def latest(self, n: int = 30, name: str | None = None) -> list[LogEntry]:
        items = [e for e in self._entries if name is None or e.name == name]
        return items[:n]

    def set_max(self, max_entries: int) -> None:
        self.max_entries = max(1, int(max_entries))
        del self._entries[self.max_entries:]

    def to_dict(self) -> dict[str, Any]:
        return {"entries": [asdict(e) for e in self._entries]}

    def load_dict(self, data: dict[str, Any]) -> None:
        loaded = []
        for raw in data.get("entries") or []:
            try:
                loaded.append(LogEntry(float(raw["ts"]), str(raw["name"]), str(raw["message"]),
                                       raw.get("entity_id")))
            except (KeyError, TypeError, ValueError):
                continue    # beschädigten Eintrag überspringen
        self._entries = loaded[: self.max_entries]
