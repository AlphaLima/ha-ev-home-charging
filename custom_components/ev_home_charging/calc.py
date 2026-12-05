"""Reine Rechenlogik (ohne Home-Assistant-Importe, damit sie einzeln testbar ist).

Aufteilung der Ladeleistung je Takt: Das Auto ist der letzte Verbraucher im Haus.
Netzbezug zählt zuerst fürs Auto, dann die Akku-Entladung, der Rest ist PV.
"""
from __future__ import annotations

from dataclasses import dataclass
import math

# Vorzeichen-Konventionen (frei wählbar, weil jeder Wechselrichter anders zählt)
GRID_POSITIVE_IMPORT = "import"        # + = Netzbezug, - = Einspeisung
GRID_POSITIVE_EXPORT = "export"        # + = Einspeisung, - = Netzbezug
BATT_POSITIVE_DISCHARGE = "discharge"  # + = Akku entlädt
BATT_POSITIVE_CHARGE = "charge"        # + = Akku lädt


def _ok(value: float | None) -> bool:
    return value is not None and not (isinstance(value, float) and math.isnan(value))


def grid_import_w(value: float | None, positive: str = GRID_POSITIVE_IMPORT) -> float | None:
    """Netzbezug in W (>= 0) aus dem Rohwert; None, wenn der Wert fehlt."""
    if not _ok(value):
        return None
    v = value if positive == GRID_POSITIVE_IMPORT else -value
    return max(v, 0.0)


def battery_discharge_w(value: float | None, positive: str = BATT_POSITIVE_DISCHARGE) -> float | None:
    """Akku-Entladeleistung in W (>= 0) aus dem Rohwert; None, wenn der Wert fehlt."""
    if not _ok(value):
        return None
    v = value if positive == BATT_POSITIVE_DISCHARGE else -value
    return max(v, 0.0)


@dataclass(frozen=True)
class PowerSplit:
    """Aufteilung der Ladeleistung in W. `unknown_w` = Messwerte fehlten."""

    netz_w: float = 0.0
    akku_w: float = 0.0
    pv_w: float = 0.0
    unknown_w: float = 0.0

    @property
    def total_w(self) -> float:
        return self.netz_w + self.akku_w + self.pv_w + self.unknown_w


def split_power(
    charge_w: float | None,
    grid_import: float | None,
    batt_discharge: float | None,
) -> PowerSplit:
    """Teilt die Ladeleistung auf Netz, Akku und PV auf.

    grid_import / batt_discharge sind bereits normiert (>= 0, siehe oben).
    Fehlt einer der beiden Werte (None), ist die Aufteilung nicht verlässlich:
    die ganze Leistung gilt dann als "unbekannt" (wird beim Preis wie Netz
    gerechnet, also vorsichtig).
    """
    if not _ok(charge_w) or charge_w <= 0:
        return PowerSplit()
    if grid_import is None or batt_discharge is None:
        return PowerSplit(unknown_w=charge_w)
    netz = min(charge_w, grid_import)
    akku = min(charge_w - netz, batt_discharge)
    pv = charge_w - netz - akku
    return PowerSplit(netz_w=netz, akku_w=akku, pv_w=pv)


def mixed_price(
    split: PowerSplit,
    grid_price: float,
    feedin_price: float,
    batt_price: float | None = None,
) -> float | None:
    """Mischpreis in EUR/kWh für diesen Takt.

    Netz (und Unbekanntes) kostet den Netzpreis. PV kostet den entgangenen
    Einspeisepreis. Akku-Energie wird mit `batt_price` bewertet; ohne Angabe
    wie PV (der Akku wurde ja aus PV gefüllt).
    """
    total = split.total_w
    if total <= 0:
        return None
    if batt_price is None:
        batt_price = feedin_price
    eur_per_h = (
        (split.netz_w + split.unknown_w) * grid_price
        + split.akku_w * batt_price
        + split.pv_w * feedin_price
    )
    return eur_per_h / total
