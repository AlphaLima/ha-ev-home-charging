"""Verständlicher Status-Text für Sensor, Panel und Dashboard (rein, ohne HA-Importe).

Beispiele: „Lädt aus Überschuss mit 10 A (PV 5200 W)“, „Wartet auf Solarüberschuss
(PV 800 W, Start ab 1500 W)“, „Überbrückt Wolken – Akku speist (Akku 84 %)“.
"""
from __future__ import annotations

from dataclasses import dataclass

from .i18n import DE, Translator

HOLD = "hold"
CHARGE = "charge"


@dataclass(frozen=True)
class StatusInput:
    control_active: bool        # Ladesteuerung aktiv (sonst nur beobachten)
    mode: str                   # off | solar | direct
    available: bool             # Regler hat Messwerte
    action: str = HOLD          # Entscheidung: charge | hold
    dmode: str = ""             # Entscheidungs-Modus des Reglers (z. B. solar_wait)
    amps: int = 0
    wallbox_off: bool = False
    pv_w: float | None = None
    batt_soc: float | None = None
    charge_w: float = 0.0       # gemessene Ladeleistung der Wallbox
    car_connected: bool = True
    target_soc: float | None = None
    car_soc: float | None = None
    car_range_km: float | None = None      # Reichweite des Autos, nur Anzeige
    start_pv_w: float = 1500.0  # Einschaltschwelle PV
    min_charge_w: float = 50.0  # ab hier gilt die Wallbox als „lädt“
    bridge_soc_resume: float = 95.0
    forecast_kwh: float | None = None      # PV-Prognose Rest heute
    forecast_min_kwh: float = 8.0
    plan: bool = False                     # Prognose-Plan aktiv
    surplus_w: float | None = None         # verfügbarer Überschuss (Plan)
    start_avail_w: float = 2800.0
    min_start_soc: float | None = None     # Plan: Mindest-Akkustand für den Autostart
    window_start: str | None = None        # Zeitfenster "HH:MM"
    window_end: str | None = None
    car_paused: bool = False               # Wallbox meldet „SuspendedEV“: das Auto hat die Ladung selbst angehalten


def _n(v: float | None) -> str:
    return "–" if v is None else str(round(v))


def status_line(i: StatusInput, tr: Translator = DE) -> str:
    """Status in der Sprache von ``tr`` (Schlüssel = deutscher Text, siehe i18n.py)."""
    def f(v: float | None) -> str:
        return "–" if v is None else tr.num(v, 1)

    if not i.available:
        return tr("Warte auf Messwerte (PV, Netz oder Akku-Ladestand fehlt)")
    if not i.control_active:
        if i.action == CHARGE and i.amps:
            return tr("Nur beobachten – Regler würde {0} A setzen", i.amps)
        return tr("Nur beobachten – Regler würde nicht laden")
    if i.mode == "off":
        return tr("Wallbox ausgeschaltet") if i.wallbox_off else tr("Aus – es wird nicht geladen")
    if not i.car_connected:
        return tr("Kein Fahrzeug angesteckt")
    if i.dmode == "p14a":
        return tr("§14a-Sperre – max. 6 A, kein Start")
    if i.car_paused and i.action == CHARGE and i.charge_w < i.min_charge_w:
        car = _car(i, tr)
        return tr("Auto pausiert die Ladung (Ladegrenze im Auto erreicht?){0}", car)
    if i.mode == "direct":
        return _direct(i, tr)
    if i.mode == "timed":
        if i.dmode == "timed":
            return _timed(i, tr)
        if i.window_start and i.window_end:
            return tr("Zeitplan – wartet auf das Zeitfenster ({0}–{1})", i.window_start, i.window_end)
        return tr("Zeitplan – wartet auf das Zeitfenster (kein Zeitfenster gesetzt)")
    return _solar(i, tr, f)


def _car(i: StatusInput, tr: Translator) -> str:
    """„, Auto 15 % → Ziel 60 % · Reichweite 45 km“ (Teile fehlen, wenn der Wert unbekannt ist)."""
    car = ""
    if i.car_soc is not None and i.target_soc is not None:
        car = tr(", Auto {0} % → Ziel {1} %", _n(i.car_soc), _n(i.target_soc))
    if car and i.car_range_km is not None:
        car += tr(" · Reichweite {0} km", _n(i.car_range_km))
    return car


def _timed(i: StatusInput, tr: Translator) -> str:
    if i.window_end:
        return tr("Lädt im Zeitfenster mit {0} A aus dem Netz (bis {1})", i.amps, i.window_end)
    return tr("Lädt im Zeitfenster mit {0} A aus dem Netz", i.amps)


def _direct(i: StatusInput, tr: Translator) -> str:
    if i.dmode == "off":
        return tr("Ziel {0} % erreicht – fertig", _n(i.target_soc))
    car = _car(i, tr)
    if i.action != CHARGE:
        return tr("Direkt – wartet{0}", car)
    if i.charge_w < i.min_charge_w:
        return tr("Startet direkt mit {0} A – wartet auf Wallbox{1}", i.amps, car)
    return tr("Lädt direkt mit {0} A{1}", i.amps, car)


def _solar(i: StatusInput, tr: Translator, f) -> str:
    pv, soc = _n(i.pv_w), _n(i.batt_soc)
    m = i.dmode
    win = tr(" · Zeitfenster ab {0}", i.window_start) if i.window_start and i.window_end else ""
    if m == "timed":
        return _timed(i, tr)
    if m == "priority_wait":
        return tr("Wartet – Verbraucher mit Vorrang läuft (PV {0} W){1}", pv, win)
    if m == "plan_soc_wait":
        return tr("Wartet auf vollen Akku (Akku {0} % → Start ab {1} %, Prognose Rest {2} kWh){3}", soc, _n(i.min_start_soc), f(i.forecast_kwh), win)
    if m == "batt_protect":
        return tr("Pause – Akku-Schutz (Akku {0} %)", soc)
    if m == "solar_bridge":
        return tr("Überbrückt Wolken – Akku speist (Akku {0} %)", soc)
    if m == "solar_batt_wait":
        return tr("Wartet auf vollen Akku (Akku {0} % → {1} %){2}", soc, _n(i.bridge_soc_resume), win)
    if m == "forecast_low":
        return tr("Lädt erst, wenn heute genug PV zu erwarten ist (Prognose Rest {0} kWh, nötig {1} kWh){2}", f(i.forecast_kwh), _n(i.forecast_min_kwh), win)
    if m == "solar_wait" and i.plan:
        return tr("Wartet auf Überschuss (verfügbar {0} W, nötig {1} W für 5 min){2}", _n(i.surplus_w), _n(i.start_avail_w), win)
    if m == "solar_wait":
        fc = tr(", Prognose Rest {0} kWh", f(i.forecast_kwh)) if i.forecast_kwh is not None else ""
        return tr("Wartet auf Solarüberschuss (PV {0} W, Start ab {1} W{2}){3}", pv, _n(i.start_pv_w), fc, win)
    if m == "restart_guard":
        return tr("Einschaltsperre – kurz nach dem Abschalten")
    if m == "pv_off_timer":
        return tr("PV zu schwach ({0} W) – Abschalt-Timer läuft", pv)
    if i.action != CHARGE:
        return tr("Pause (PV {0} W, Akku {1} %)", pv, soc)
    if i.charge_w < i.min_charge_w:
        return tr("Startet mit {0} A – wartet auf Wallbox (PV {1} W)", i.amps, pv)
    return tr("Lädt aus Überschuss mit {0} A (PV {1} W)", i.amps, pv)
