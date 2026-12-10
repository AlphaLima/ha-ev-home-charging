"""Sitzungs-Tracker (ohne Home-Assistant-Importe, einzeln testbar).

Eine Sitzung beginnt beim ersten Takt mit Ladeleistung >= Schwelle und endet,
wenn (a) der Anschluss-Status einen Endzustand meldet, (b) die Leistung länger
als das Leerlauf-Timeout unter der Schwelle bleibt oder (c) der Zählerstand
zurückgeht. Die Sitzungsenergie kommt aus der Differenz des steigenden
Gesamtzählers der Wallbox, NICHT aus der OCPP-Sitzungsgröße (die spannt mehrere
Zeitladungen). Die Leistungsintegration liefert nur die Anteile (Netz/Akku/PV).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from .calc import PowerSplit, mixed_price, split_power

MAX_DT_S = 60.0          # Lücken (z. B. HA hängt) höchstens so lang werten
METER_TOLERANCE = 0.001  # kWh


@dataclass
class Sample:
    """Ein Messtakt. None = Wert nicht verfügbar."""

    ts: float                       # Unixzeit in s
    power_w: float | None           # Ladeleistung der Wallbox in W
    meter_kwh: float | None         # steigender Gesamtzähler der Wallbox
    grid_import_w: float | None     # normiert, >= 0
    batt_discharge_w: float | None  # normiert, >= 0
    status: str | None = None       # Anschluss-Status (optional)
    grid_price: float | None = None     # EUR/kWh
    feedin_price: float | None = None   # EUR/kWh
    batt_price: float | None = None     # EUR/kWh, None = wie Einspeisung


@dataclass
class Session:
    id: str
    start_ts: float
    start_meter: float | None
    end_ts: float | None = None
    end_meter: float | None = None
    int_wh: float = 0.0
    netz_wh: float = 0.0
    akku_wh: float = 0.0
    pv_wh: float = 0.0
    unknown_wh: float = 0.0
    cost_int_eur: float = 0.0
    cost_gap_wh: float = 0.0   # Energie, für die kein Preis vorlag
    charge_s: float = 0.0
    max_w: float = 0.0
    close_reason: str = ""
    vehicle: str = ""          # erkanntes Fahrzeug (Name)

    # ── abgeleitete Werte ──
    @property
    def energy_kwh(self) -> float:
        """Zählerdifferenz; Rückfall auf die Leistungsintegration."""
        if self.start_meter is not None and self.end_meter is not None:
            diff = self.end_meter - self.start_meter
            if diff > 0:
                return diff
        return self.int_wh / 1000.0

    @property
    def _scale(self) -> float:
        # Kosten aus der Integration auf die genauere Zählerenergie hochrechnen
        return self.energy_kwh * 1000.0 / self.int_wh if self.int_wh > 0 else 1.0

    def _share(self, wh: float) -> float:
        return wh / self.int_wh if self.int_wh > 0 else 0.0

    @property
    def netz_kwh(self) -> float:
        """Netzanteil inklusive unbekannter Anteile (vorsichtig wie Netz gerechnet)."""
        return self.energy_kwh * self._share(self.netz_wh + self.unknown_wh)

    @property
    def akku_kwh(self) -> float:
        return self.energy_kwh * self._share(self.akku_wh)

    @property
    def pv_kwh(self) -> float:
        return self.energy_kwh * self._share(self.pv_wh)

    @property
    def unknown_kwh(self) -> float:
        return self.energy_kwh * self._share(self.unknown_wh)

    @property
    def sun_share(self) -> float:
        """Sonnenanteil 0..1: direkte PV (Akku separat, siehe sun_share_incl_battery)."""
        return self._share(self.pv_wh)

    @property
    def sun_share_incl_battery(self) -> float:
        return self._share(self.pv_wh + self.akku_wh)

    @property
    def cost_eur(self) -> float:
        return self.cost_int_eur * self._scale

    @property
    def avg_price(self) -> float | None:
        e = self.energy_kwh
        return self.cost_eur / e if e > 0 else None

    def summary(self) -> dict[str, Any]:
        """Flache, JSON-taugliche Zusammenfassung (Sitzungsliste, Event, Beleg)."""
        return {
            "id": self.id,
            "start": self.start_ts,
            "end": self.end_ts,
            "energy_kwh": round(self.energy_kwh, 3),
            "pv_kwh": round(self.pv_kwh, 3),
            "battery_kwh": round(self.akku_kwh, 3),
            "grid_kwh": round(self.netz_kwh, 3),
            "unknown_kwh": round(self.unknown_kwh, 3),
            "sun_share": round(self.sun_share, 4),
            "sun_share_incl_battery": round(self.sun_share_incl_battery, 4),
            "cost_eur": round(self.cost_eur, 4),
            "avg_price_eur_kwh": None if self.avg_price is None else round(self.avg_price, 4),
            "max_power_w": round(self.max_w),
            "charging_s": round(self.charge_s),
            "close_reason": self.close_reason,
            "vehicle": self.vehicle,
        }


class SessionTracker:
    def __init__(
        self,
        min_charge_w: float = 50.0,
        idle_timeout_s: float = 30 * 60,
        end_states: tuple[str, ...] = ("available", "unavailable", "faulted", "finishing"),
        max_sessions: int = 200,
        max_dt_s: float = MAX_DT_S,
    ) -> None:
        self.max_dt_s = max_dt_s
        self.min_charge_w = min_charge_w
        self.idle_timeout_s = idle_timeout_s
        self.end_states = tuple(s.strip().lower() for s in end_states if s.strip())
        self.max_sessions = max_sessions
        self.current: Session | None = None
        self.sessions: list[dict[str, Any]] = []   # abgeschlossen, neueste zuerst
        self.totals_wh: dict[str, float] = {"netz": 0.0, "akku": 0.0, "pv": 0.0}
        self.live: PowerSplit = PowerSplit()
        self.live_price: float | None = None
        self._last_ts: float | None = None
        self._last_meter: float | None = None
        self._last_charge_ts: float = 0.0
        self._last_prices: tuple[float, float, float | None] | None = None

    # ── Takt ──
    def update(self, s: Sample) -> Session | None:
        """Verarbeitet einen Takt. Gibt die gerade abgeschlossene Sitzung zurück (oder None)."""
        closed: Session | None = None
        power = s.power_w if s.power_w is not None and s.power_w > 0 else 0.0
        charging = power >= self.min_charge_w
        dt = 0.0 if self._last_ts is None else min(self.max_dt_s, max(0.0, s.ts - self._last_ts))

        # Preise merken (letzter bekannter Wert, falls eine Preis-Entität kurz ausfällt)
        if s.grid_price is not None and s.feedin_price is not None:
            self._last_prices = (s.grid_price, s.feedin_price, s.batt_price)
        prices = self._last_prices

        split = split_power(power, s.grid_import_w, s.batt_discharge_w) if charging else PowerSplit()
        self.live = split
        self.live_price = mixed_price(split, *prices) if (charging and prices) else None

        # (c) Zähler zurückgesetzt -> laufende Sitzung beenden
        if (
            self.current is not None
            and s.meter_kwh is not None
            and self._last_meter is not None
            and s.meter_kwh < self._last_meter - METER_TOLERANCE
        ):
            closed = self._close(self._last_ts or s.ts, "meter_reset")
            self._last_meter = None

        status = (s.status or "").lower()
        if self.current is None and charging and status not in self.end_states:
            self.current = Session(
                id=f"{int(s.ts)}",
                start_ts=s.ts - dt,
                # Zählerstand vor dem ersten Ladetakt, sonst gehen die ersten Wh verloren
                start_meter=self._last_meter if self._last_meter is not None else s.meter_kwh,
            )
            self._last_charge_ts = s.ts

        cur = self.current
        if cur is not None:
            if dt > 0 and power > 0:
                self._integrate(cur, power, dt, split, prices)
            if charging:
                self._last_charge_ts = s.ts
            if s.meter_kwh is not None:
                cur.end_meter = s.meter_kwh
            if status in self.end_states and not charging:
                closed = self._close(s.ts, "status") or closed
            elif not charging and s.ts - self._last_charge_ts >= self.idle_timeout_s:
                closed = self._close(self._last_charge_ts, "idle") or closed

        self._last_ts = s.ts
        if s.meter_kwh is not None:
            self._last_meter = s.meter_kwh
        return closed

    def _integrate(self, cur: Session, power: float, dt: float, split: PowerSplit, prices) -> None:
        h = dt / 3600.0
        cur.int_wh += power * h
        cur.netz_wh += split.netz_w * h
        cur.akku_wh += split.akku_w * h
        cur.pv_wh += split.pv_w * h
        cur.unknown_wh += split.unknown_w * h
        self.totals_wh["netz"] += (split.netz_w + split.unknown_w) * h
        self.totals_wh["akku"] += split.akku_w * h
        self.totals_wh["pv"] += split.pv_w * h
        if power >= self.min_charge_w:
            cur.charge_s += dt
        cur.max_w = max(cur.max_w, power)
        price = mixed_price(split, *prices) if prices else None
        if price is None:
            cur.cost_gap_wh += power * h
        else:
            cur.cost_int_eur += power * h / 1000.0 * price

    def _close(self, end_ts: float, reason: str) -> Session | None:
        cur = self.current
        if cur is None:
            return None
        cur.end_ts = end_ts
        cur.close_reason = reason
        self.current = None
        # winzige Sitzungen (Messrauschen) nicht in die Liste aufnehmen
        if cur.energy_kwh < 0.01:
            return None
        self.sessions.insert(0, cur.summary())
        del self.sessions[self.max_sessions:]
        return cur

    def close_now(self, ts: float, reason: str = "manual") -> Session | None:
        return self._close(ts, reason)

    # ── Persistenz ──
    def to_dict(self) -> dict[str, Any]:
        return {
            "current": asdict(self.current) if self.current else None,
            "sessions": self.sessions,
            "totals_wh": self.totals_wh,
            "last_meter": self._last_meter,
            "last_charge_ts": self._last_charge_ts,
            "last_prices": list(self._last_prices) if self._last_prices else None,
        }

    def load_dict(self, data: dict[str, Any]) -> None:
        cur = data.get("current")
        self.current = Session(**cur) if cur else None
        self.sessions = list(data.get("sessions") or [])
        self.totals_wh.update(data.get("totals_wh") or {})
        self._last_meter = data.get("last_meter")
        self._last_charge_ts = data.get("last_charge_ts") or 0.0
        lp = data.get("last_prices")
        self._last_prices = tuple(lp) if lp else None  # type: ignore[assignment]
        # _last_ts bleibt None: die Lücke bis zum ersten Takt nach dem Neustart wird nicht integriert
