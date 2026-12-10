"""Gelernter Hausverbrauch (ohne Auto) pro Stunde, getrennt nach Werktag und Wochenende.

Reine Logik, ohne Home Assistant. Jeder Takt liefert die Hausleistung; volle Stunden werden
zu einem gleitenden Mittel zusammengefasst. Daraus ergibt sich der Verbrauch bis zum Ende der Solarzeit.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

ALPHA = 0.3            # Gewicht des neuesten Tages im gleitenden Mittel
MIN_COVERAGE = 0.8     # nur Stunden zählen, die zu mindestens 80 % gemessen wurden
MIN_DAYS = 2           # so viele Beobachtungen pro Stunde, bevor gelernt statt fest gerechnet wird


def _kind(dt: datetime) -> int:
    return 1 if dt.weekday() >= 5 else 0


class HouseProfile:
    def __init__(self) -> None:
        # avg[kind][hour] = kWh in dieser Stunde, n[kind][hour] = Anzahl Beobachtungen
        self.avg = [[0.0] * 24 for _ in range(2)]
        self.n = [[0] * 24 for _ in range(2)]
        self._key: tuple[int, int, int] | None = None   # (Datum ordinal, Stunde, Art) der laufenden Stunde
        self._wh = 0.0
        self._sec = 0.0

    def add(self, now: datetime, house_w: float, dt_s: float) -> None:
        """Einen Takt eintragen: Hausleistung house_w über dt_s Sekunden."""
        key = (now.toordinal(), now.hour, _kind(now))
        if self._key is not None and key != self._key:
            self._commit()
        self._key = key
        if house_w < 0:
            house_w = 0.0
        dt_s = max(0.0, min(dt_s, 300.0))
        self._wh += house_w * dt_s / 3600.0
        self._sec += dt_s

    def _commit(self) -> None:
        _, hour, kind = self._key  # type: ignore[misc]
        if self._sec >= MIN_COVERAGE * 3600.0:
            kwh = self._wh / 1000.0 * (3600.0 / self._sec)
            n = self.n[kind][hour]
            self.avg[kind][hour] = kwh if n == 0 else (1 - ALPHA) * self.avg[kind][hour] + ALPHA * kwh
            self.n[kind][hour] = n + 1
        self._wh = 0.0
        self._sec = 0.0

    def remaining_kwh(self, now: datetime, end_hour: float) -> float | None:
        """Erwarteter Verbrauch von jetzt bis end_hour (kWh); None, wenn Stunden noch nicht gelernt sind."""
        kind = _kind(now)
        t = now.hour + now.minute / 60.0
        if t >= end_hour:
            return 0.0
        total = 0.0
        h = now.hour
        while h < end_hour and h < 24:
            if self.n[kind][h] < MIN_DAYS:
                return None
            frac = min(h + 1, end_hour) - max(h, t)
            total += self.avg[kind][h] * max(frac, 0.0)
            h += 1
        return total

    def days_known(self, now: datetime) -> int:
        """Wie viele Beobachtungen die am schwächsten gelernte Stunde 8–20 Uhr hat."""
        k = _kind(now)
        return min(self.n[k][8:21])

    def to_dict(self) -> dict[str, Any]:
        return {"avg": self.avg, "n": self.n}

    def load_dict(self, data: dict[str, Any]) -> None:
        avg, n = data.get("avg"), data.get("n")
        if (isinstance(avg, list) and isinstance(n, list) and len(avg) == 2 and len(n) == 2
                and all(len(r) == 24 for r in avg + n)):
            self.avg = [[float(x) for x in r] for r in avg]
            self.n = [[int(x) for x in r] for r in n]
