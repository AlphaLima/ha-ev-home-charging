"""Logbuch (rein, ohne Home-Assistant-Importe, einzeln testbar).

Erzeugt lesbare deutsche Einträge fürs HA-Logbuch: Sitzung gestartet/beendet und
Entscheidungswechsel des Überschussreglers (Nur-beobachten) mit Begründung.
Der Koordinator schreibt die Einträge per `logbook.log`. Nicht jeder 10-s-Takt
wird protokolliert, nur Wechsel (Modus, Wallbox an/aus, Messwerte verfügbar,
Abweichung zu Node-RED) und Stromänderungen höchstens alle 5 Minuten.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .i18n import DE, Translator

SOURCE_SESSION = "Ladesitzung"
SOURCE_CONTROLLER = "Überschussregler (beobachtet)"
SOURCE_CONTROL = "Ladesteuerung"

MODE_NAMES = {"off": "Aus", "timed": "Zeitplan", "solar": "Solar (Überschuss)", "direct": "Direkt"}

AMPS_MIN_INTERVAL_S = 300       # Stromänderungen sonst höchstens alle 5 min
DEVIATION_MIN_S = 300           # Abweichung zu Node-RED erst nach 5 min melden
DEVIATION_MIN_A = 2             # und ab 2 A Unterschied

MODE_TEXT = {
    "solar": "Laden mit Überschuss",
    "solar_bridge": "Laden, Akku überbrückt",
    "batt_protect": "Pause: Akku-Schutz",
    "solar_wait": "Warten auf Sonne",
    "solar_batt_wait": "Pause: Akku füllt sich",
    "restart_guard": "Einschaltsperre",
    "pv_off_timer": "PV zu schwach, Abschalt-Timer",
    "p14a": "§14a-Sperre",
    "off": "Wallbox aus",
    "forecast_low": "Warten: Prognose zu schwach",
    "plan_soc_wait": "Warten: Akku füllen",
    "priority_wait": "Warten: Verbraucher mit Vorrang",
    "timed": "Laden im Zeitfenster",
    "timed_wait": "Zeitplan: wartet auf Zeitfenster",
}

CLOSE_TEXT = {
    "status": "Wallbox meldet Ende",
    "idle": "Leerlauf-Timeout",
    "meter_reset": "Zähler zurückgesetzt",
    "manual": "manuell beendet",
}


@dataclass(frozen=True)
class Entry:
    name: str       # Quelle, in der Zeile fett
    message: str


def _duration(seconds: float) -> str:
    m = int(round(seconds / 60))
    if m < 1:
        return "< 1 min"
    h, m = divmod(m, 60)
    return f"{h} h {m} min" if h else f"{m} min"


def session_started(meter_kwh: float | None, power_w: float | None, tr: Translator = DE) -> Entry:
    parts = [tr("Ladung gestartet")]
    if power_w:
        parts.append(f"{tr.num(power_w / 1000, 1)} kW")
    if meter_kwh is not None:
        parts.append(tr("Zählerstand {0} kWh", tr.num(meter_kwh, 1)))
    return Entry(SOURCE_SESSION, " | ".join(parts))


def session_finished(s: dict[str, Any], tr: Translator = DE) -> Entry:
    """Aus Tracker `Session.summary()`."""
    e = s["energy_kwh"]
    dur = (s["end"] - s["start"]) if s.get("end") and s.get("start") else 0
    pv = round(s["sun_share"] * 100)
    akku = round((s["sun_share_incl_battery"] - s["sun_share"]) * 100)
    netz = max(0, 100 - pv - akku)
    who = f" ({s['vehicle']})" if s.get("vehicle") else ""
    text = f"{tr('Ladung beendet')}{who}: {tr.num(e, 2)} kWh {tr('in')} {_duration(dur)}, {tr.num(s['cost_eur'], 2)} €"
    if s.get("avg_price_eur_kwh") is not None:
        text += f" ({tr.num(s['avg_price_eur_kwh'], 3)} €/kWh)"
    text += f" | ☀ {pv} % 🔋 {akku} % ⚡ {netz} %"
    if s.get("unknown_kwh", 0) > 0.05:
        text += " | " + tr("{0} kWh Aufteilung unbekannt (Messwert fehlte)", tr.num(s["unknown_kwh"], 2))
    reason = s.get("close_reason", "")
    text += " | " + tr("Grund: {0}", tr(CLOSE_TEXT.get(reason, reason)))
    return Entry(SOURCE_SESSION, text)


def _context(ctx: dict[str, Any] | None, tr: Translator = DE) -> str:
    if not ctx:
        return ""
    bits = []
    if ctx.get("pv_w") is not None:
        bits.append(f"{tr('PV')} {round(ctx['pv_w'])} W")
    if ctx.get("grid_w") is not None:
        bits.append(f"{tr('Netz')} {round(ctx['grid_w'])} W")
    if ctx.get("batt_soc") is not None:
        bits.append(f"{tr('Akku')} {round(ctx['batt_soc'])} %")
    return " | " + ", ".join(bits) if bits else ""


class ControllerJournal:
    """Entscheidet, wann aus den Reglertakten ein Logbucheintrag wird."""

    def __init__(self, tr: Translator = DE) -> None:
        self.tr = tr
        self._mode: str | None = None
        self._available: bool | None = None
        self._amps: int | None = None
        self._amps_ts: float = -1e12
        self._dev_since: float | None = None
        self._dev_reported = False

    def observe(self, now_s: float, obs: dict[str, Any] | None) -> list[Entry]:
        """obs = coordinator-Reglerblock (available, decision, surplus_w, reference_a, inputs)."""
        out: list[Entry] = []
        tr = self.tr
        if not obs:
            return out
        available = bool(obs.get("available"))
        if available != self._available:
            first = self._available is None
            self._available = available
            if not available:
                out.append(Entry(SOURCE_CONTROLLER, tr("Regler pausiert: ein Messwert fehlt (PV, Netz, Akku oder SoC)")))
                self._mode = None
                return out
            if not first:
                out.append(Entry(SOURCE_CONTROLLER, tr("Messwerte wieder da, Regler läuft weiter")))
        if not available:
            return out

        d = obs["decision"]
        ctx = _context(obs.get("inputs"), tr)
        label = tr(MODE_TEXT.get(d.mode, d.mode))
        reason = tr.match(d.reason)

        if d.mode != self._mode:
            prefix = tr("Stand beim Start: ") if self._mode is None else ""
            if d.action == "charge":
                head = f"{prefix}{label} {d.amps} A"
            else:
                head = f"{prefix}{label}"
            if d.wallbox_off:
                head += " → " + tr("Wallbox aus")
            out.append(Entry(SOURCE_CONTROLLER, f"{head} – {reason}{ctx}"))
            self._mode = d.mode
            self._amps = d.amps
            self._amps_ts = now_s
        elif d.action == "charge" and d.amps != self._amps and now_s - self._amps_ts >= AMPS_MIN_INTERVAL_S:
            arrow = "↑" if (self._amps is not None and d.amps > self._amps) else "↓"
            out.append(Entry(SOURCE_CONTROLLER,
                             f"{tr('Strom')} {self._amps} → {d.amps} A {arrow} – {reason}{ctx}"))
            self._amps = d.amps
            self._amps_ts = now_s
        elif d.action == "charge" and d.amps != self._amps:
            pass    # zu früh: Stand merken, aber erst später melden
        # Vergleich mit dem anderen System (Node-RED) – nur wenn es lädt und lange abweicht
        ref = obs.get("reference_a")
        dev = obs.get("deviation_a")
        if ref is not None and dev is not None and abs(dev) >= DEVIATION_MIN_A and d.action == "charge":
            if self._dev_since is None:
                self._dev_since = now_s
            if not self._dev_reported and now_s - self._dev_since >= DEVIATION_MIN_S:
                out.append(Entry(SOURCE_CONTROLLER,
                                 tr("Abweichung zur Referenz: Regler würde {0} A setzen, Referenz {1} A ({2} A)", d.amps, f"{ref:g}", f"{dev:+g}") + ctx))
                self._dev_reported = True
        else:
            if self._dev_reported:
                out.append(Entry(SOURCE_CONTROLLER, tr("Abweichung zur Referenz beendet")))
            self._dev_since = None
            self._dev_reported = False
        return out
