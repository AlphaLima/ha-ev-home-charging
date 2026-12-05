"""Konstanten für EV Home Charging."""
from __future__ import annotations

from .calc import (
    BATT_POSITIVE_CHARGE,
    BATT_POSITIVE_DISCHARGE,
    GRID_POSITIVE_EXPORT,
    GRID_POSITIVE_IMPORT,
)

DOMAIN = "ev_home_charging"
PLATFORMS = ["sensor"]
STORAGE_VERSION = 1
SCAN_INTERVAL_S = 10
SAVE_INTERVAL_S = 60
EVENT_SESSION_FINISHED = "ev_home_charging_session_finished"

# Wallbox (alles über Entitäten, keine feste Marke)
CONF_CHARGER_POWER = "charger_power_entity"      # Ladeleistung (W oder kW)
CONF_CHARGER_METER = "charger_meter_entity"      # steigender Gesamtzähler (kWh oder Wh)
CONF_CHARGER_STATUS = "charger_status_entity"    # optional: Anschluss-Status
CONF_END_STATES = "end_states"                   # Komma-Liste, z. B. available,finishing

# Haus
CONF_GRID_POWER = "grid_power_entity"
CONF_GRID_POSITIVE = "grid_positive"             # import | export
CONF_BATT_POWER = "battery_power_entity"         # optional
CONF_BATT_POSITIVE = "battery_positive"          # discharge | charge
CONF_PV_POWER = "pv_power_entity"                # optional, nur Anzeige

# Preise (je Preis: Entität ODER fester Wert)
CONF_GRID_PRICE_ENTITY = "grid_price_entity"
CONF_GRID_PRICE_FIXED = "grid_price_fixed"       # EUR/kWh
CONF_FEEDIN_PRICE_ENTITY = "feedin_price_entity"
CONF_FEEDIN_PRICE_FIXED = "feedin_price_fixed"
CONF_BATT_PRICE_ENTITY = "battery_price_entity"  # optional, sonst = Einspeisepreis
CONF_BATT_PRICE_FIXED = "battery_price_fixed"

# Überschussregler (Stufe 3, nur beobachten)
CONF_BATT_SOC = "battery_soc_entity"             # Akku-Ladestand in % (aktiviert den Beobachter)
CONF_CAR_CONNECTED_STATES = "car_connected_states"  # Status-Werte „Auto angesteckt“
CONF_P14A_ENTITY = "p14a_entity"                 # optional: binary_sensor, on = §14a-Sperre
CONF_REFERENCE_AMPS = "reference_amps_entity"    # optional: Ladelimit, das ein anderes System setzt

# Sitzung
CONF_MIN_CHARGE_W = "min_charge_w"
CONF_IDLE_TIMEOUT_MIN = "idle_timeout_min"

DEFAULT_END_STATES = "available,unavailable,faulted,finishing"
DEFAULT_CAR_CONNECTED_STATES = "preparing,charging,suspendedev,suspendedevse,finishing"
DEFAULT_MIN_CHARGE_W = 50
DEFAULT_IDLE_TIMEOUT_MIN = 30
DEFAULT_GRID_PRICE = 0.32
DEFAULT_FEEDIN_PRICE = 0.08

__all__ = [
    "GRID_POSITIVE_IMPORT", "GRID_POSITIVE_EXPORT",
    "BATT_POSITIVE_DISCHARGE", "BATT_POSITIVE_CHARGE",
]
