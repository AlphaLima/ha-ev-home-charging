"""Fahrzeuge an einer Wallbox: welches Auto lädt gerade? Reine Logik, ohne Home Assistant.

Reihenfolge der Erkennung (wie bei Drive Energy Doc: der Ladestand entscheidet):
1. Handauswahl (Override) gewinnt immer.
2. Ladestand: das Fahrzeug, dessen Stand seit dem Anstecken am meisten gestiegen ist (mindestens 1 Punkt).
3. Stecker-Sensor: genau ein Fahrzeug ist angesteckt.
4. Standort: genau ein Fahrzeug ist zuhause.
5. Nur ein Fahrzeug eingerichtet.
Sonst: unbekannt (None).
"""
from __future__ import annotations

from dataclasses import dataclass

MIN_RISE = 1.0
_PLUGGED = {"on", "true", "connected", "plugged", "plugged_in", "charging", "angesteckt", "preparing", "ready"}


@dataclass(frozen=True)
class Vehicle:
    id: str
    name: str
    soc_entity: str | None = None
    image_entity: str | None = None
    image_file: str | None = None
    plug_entity: str | None = None
    tracker_entity: str | None = None
    image_prefix: str = "/api/ev_home_charging/car_image"   # Pfad der Bild-Ansicht (eigene oder die von Drive Energy Doc)


def is_plugged(state: str | None) -> bool | None:
    """Stecker-Sensor lesen: True/False, None wenn unbekannt."""
    if state is None or state in ("unknown", "unavailable", ""):
        return None
    return state.strip().lower() in _PLUGGED


def pick(
    vehicles: list[Vehicle],
    soc: dict[str, float | None],
    start_soc: dict[str, float | None],
    plugged: dict[str, bool | None],
    home: dict[str, bool | None],
    override: str | None = None,
) -> tuple[str | None, str]:
    """(Fahrzeug-ID oder None, Grund). soc/start_soc/plugged/home sind nach Fahrzeug-ID geordnet."""
    ids = [v.id for v in vehicles]
    if not ids:
        return None, "kein Fahrzeug"
    if override in ids:
        return override, "Handauswahl"
    rises = {}
    for i in ids:
        a, b = soc.get(i), start_soc.get(i)
        if a is not None and b is not None and a - b >= MIN_RISE:
            rises[i] = a - b
    if rises:
        best = max(rises, key=rises.get)
        others = [r for k, r in rises.items() if k != best]
        if not others or rises[best] - max(others) >= MIN_RISE:
            return best, "Ladestand steigt"
    on = [i for i in ids if plugged.get(i)]
    if len(on) == 1:
        return on[0], "Stecker"
    at_home = [i for i in ids if home.get(i)]
    if len(at_home) == 1:
        return at_home[0], "Standort"
    if len(ids) == 1:
        return ids[0], "einziges Fahrzeug"
    return None, "unbekannt"
