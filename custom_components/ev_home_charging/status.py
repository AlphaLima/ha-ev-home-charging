"""Verständlicher Status-Text für Sensor, Panel und Dashboard (rein, ohne HA-Importe).

Beispiele: „Lädt aus Überschuss mit 10 A (PV 5200 W)“, „Wartet auf Solarüberschuss
(PV 800 W, Start ab 1500 W)“, „Überbrückt Wolken – Akku speist (Akku 84 %)“.
"""
from __future__ import annotations

from dataclasses import dataclass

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


def _n(v: float | None) -> str:
    return "–" if v is None else str(round(v))


def _f(v: float | None) -> str:
    return "–" if v is None else f"{v:.1f}".replace(".", ",")


def status_line(i: StatusInput) -> str:
    if not i.available:
        return "Warte auf Messwerte (PV, Netz oder Akku-Ladestand fehlt)"
    if not i.control_active:
        if i.action == CHARGE and i.amps:
            return f"Nur beobachten – Regler würde {i.amps} A setzen"
        return "Nur beobachten – Regler würde nicht laden"
    if i.mode == "off":
        return "Wallbox ausgeschaltet" if i.wallbox_off else "Aus – es wird nicht geladen"
    if not i.car_connected:
        return "Kein Fahrzeug angesteckt"
    if i.dmode == "p14a":
        return "§14a-Sperre – max. 6 A, kein Start"
    if i.mode == "direct":
        return _direct(i)
    if i.mode == "timed":
        if i.dmode == "timed":
            return (f"Lädt im Zeitfenster mit {i.amps} A aus dem Netz"
                    f"{f' (bis {i.window_end})' if i.window_end else ''}")
        win = f" ({i.window_start}–{i.window_end})" if i.window_start and i.window_end else " (kein Zeitfenster gesetzt)"
        return f"Zeitplan – wartet auf das Zeitfenster{win}"
    return _solar(i)


def _direct(i: StatusInput) -> str:
    if i.dmode == "off":
        return f"Ziel {_n(i.target_soc)} % erreicht – fertig"
    car = ""
    if i.car_soc is not None and i.target_soc is not None:
        car = f", Auto {_n(i.car_soc)} % → Ziel {_n(i.target_soc)} %"
    if i.action != CHARGE:
        return f"Direkt – wartet{car}"
    if i.charge_w < i.min_charge_w:
        return f"Startet direkt mit {i.amps} A – wartet auf Wallbox{car}"
    return f"Lädt direkt mit {i.amps} A{car}"


def _solar(i: StatusInput) -> str:
    pv, soc = _n(i.pv_w), _n(i.batt_soc)
    m = i.dmode
    win = f" · Zeitfenster ab {i.window_start}" if i.window_start and i.window_end else ""
    if m == "timed":
        return (f"Lädt im Zeitfenster mit {i.amps} A aus dem Netz"
                f"{f' (bis {i.window_end})' if i.window_end else ''}")
    if m == "priority_wait":
        return f"Wartet – Verbraucher mit Vorrang läuft (PV {pv} W){win}"
    if m == "plan_soc_wait":
        return (f"Wartet auf vollen Akku (Akku {soc} % → Start ab {_n(i.min_start_soc)} %, "
                f"Prognose Rest {_f(i.forecast_kwh)} kWh){win}")
    if m == "batt_protect":
        return f"Pause – Akku-Schutz (Akku {soc} %)"
    if m == "solar_bridge":
        return f"Überbrückt Wolken – Akku speist (Akku {soc} %)"
    if m == "solar_batt_wait":
        return f"Wartet auf vollen Akku (Akku {soc} % → {_n(i.bridge_soc_resume)} %){win}"
    if m == "forecast_low":
        return (f"Lädt erst, wenn heute genug PV zu erwarten ist "
                f"(Prognose Rest {_f(i.forecast_kwh)} kWh, nötig {_n(i.forecast_min_kwh)} kWh){win}")
    if m == "solar_wait" and i.plan:
        return (f"Wartet auf Überschuss (verfügbar {_n(i.surplus_w)} W, nötig "
                f"{_n(i.start_avail_w)} W für 5 min){win}")
    if m == "solar_wait":
        fc = f", Prognose Rest {_f(i.forecast_kwh)} kWh" if i.forecast_kwh is not None else ""
        return f"Wartet auf Solarüberschuss (PV {pv} W, Start ab {_n(i.start_pv_w)} W{fc}){win}"
    if m == "restart_guard":
        return "Einschaltsperre – kurz nach dem Abschalten"
    if m == "pv_off_timer":
        return f"PV zu schwach ({pv} W) – Abschalt-Timer läuft"
    if i.action != CHARGE:
        return f"Pause (PV {pv} W, Akku {soc} %)"
    if i.charge_w < i.min_charge_w:
        return f"Startet mit {i.amps} A – wartet auf Wallbox (PV {pv} W)"
    return f"Lädt aus Überschuss mit {i.amps} A (PV {pv} W)"
