"""Konstanten für EV Home Charging."""
from __future__ import annotations

from .calc import (
    BATT_POSITIVE_CHARGE,
    BATT_POSITIVE_DISCHARGE,
    GRID_POSITIVE_EXPORT,
    GRID_POSITIVE_IMPORT,
)

DOMAIN = "ev_home_charging"
PLATFORMS = ["sensor", "switch", "select", "number", "time"]
STORAGE_VERSION = 1
SCAN_INTERVAL_S = 10           # Vorgabe, einstellbar (erweiterte Option)
MIN_SCAN_INTERVAL_S = 2
MAX_SCAN_INTERVAL_S = 300
CONF_SCAN_INTERVAL = "scan_interval_s"   # Regel-/Messtakt in Sekunden (erweitert)
SAVE_INTERVAL_S = 60
JOURNAL_MAX_ENTRIES = 500   # Logbuch: so viele Einträge bleiben im eigenen Speicher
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
CONF_BATT_PRICE_OFFSET = "battery_price_offset"  # EUR/kWh auf den Einspeisepreis, wenn kein eigener Akku-Wert gesetzt ist (z. B. -0,01 für Verschleiß)

# Überschussregler (Stufe 3, nur beobachten)
CONF_BATT_SOC = "battery_soc_entity"             # Akku-Ladestand in % (aktiviert den Beobachter)
CONF_CAR_CONNECTED_STATES = "car_connected_states"  # Status-Werte „Auto angesteckt“
CONF_P14A_ENTITY = "p14a_entity"                 # optional: binary_sensor, on = §14a-Sperre
CONF_REFERENCE_AMPS = "reference_amps_entity"    # optional: Ladelimit, das ein anderes System setzt

# Aktive Ladesteuerung (alles optional, Vorgabe: nur beobachten)
CONF_LIMIT_ENTITY = "limit_entity"               # number: Ladestrom in A (z. B. OCPP „Maximum current“)
CONF_CHARGE_SWITCH = "charge_switch_entity"      # switch: Ladevorgang freigeben (OCPP „Charge control“)
CONF_POWER_SWITCH = "power_switch_entity"        # switch: Netzschalter der Wallbox (z. B. Shelly), optional
CONF_CAR_RANGE = "car_range_entity"              # Reichweite des Autos in km, nur zur Anzeige im Status
CONF_CAR_SOC = "car_soc_entity"                  # Ladestand des Autos in %, für „Direkt“ bis Ziel
CONF_TARGET_SOC = "target_soc"                   # Ziel in %
CONF_CAR_IMAGE = "car_image_entity"             # Bild des Autos (image-Entität) für das Panel
CONF_PV_FORECAST = "pv_forecast_entity"          # PV-Prognose: Restertrag heute (kWh), z. B. Solcast
CONF_FORECAST_MIN_KWH = "forecast_min_kwh"       # Start nur, wenn heute noch mindestens so viel erwartet wird

# Sitzung
CONF_MIN_CHARGE_W = "min_charge_w"
CONF_IDLE_TIMEOUT_MIN = "idle_timeout_min"

DEFAULT_END_STATES = "available,unavailable,faulted,finishing"
DEFAULT_CAR_CONNECTED_STATES = "preparing,charging,suspendedev,suspendedevse,finishing"
DEFAULT_TARGET_SOC = 80
DEFAULT_FORECAST_MIN_KWH = 8.0
# Zur Laufzeit einstellbar (Entitäten); Vorgabe aus der Konfiguration. key -> (Konfig-Schlüssel, Vorgabe, min, max, Schritt, Einheit)
SETTING_NUMBERS = {
    "target_soc": ("target_soc", 80, 10, 100, 5, "%"),   # 5-%-Stufen wie das Auto-Limit; −/+ auf Displays passen dazu
    "window_amps": ("window_amps", 10, 6, 20, 1, "A"),
    "base_soc": ("base_soc", 35, 0, 90, 1, "%"),
    "day_target_soc": ("day_target_soc", 95, 50, 100, 1, "%"),
    "house_kwh": ("house_kwh", 5.0, 0, 50, 0.5, "kWh"),
    "solar_end_hour": ("solar_end_hour", 18, 12, 23, 1, "h"),
    "forecast_min_kwh": ("forecast_min_kwh", 8.0, 0, 100, 0.5, "kWh"),
}
SETTING_TIMES = ("window_start", "window_end")
CONF_CAR_IMAGE_FILE = "car_image_file"            # hochgeladenes Fahrzeugbild (Dateiname)
CONF_CAR_NAME = "car_name"                       # Name des eigenen Fahrzeugs (ohne Drive Energy Doc)
CONF_CONTROL_ACTIVE = "control_active"             # Ladesteuerung aktiv (sonst nur beobachten)
CONF_PLAN = "plan_enabled"                       # Prognose-Plan statt klassischer Schwellen
CONF_BASE_SOC = "base_soc"
CONF_DAY_TARGET_SOC = "day_target_soc"
CONF_HOUSE_KWH = "house_kwh"
CONF_BATT_KWH = "batt_kwh"
CONF_SOLAR_END_HOUR = "solar_end_hour"
CONF_WINDOW_START = "window_start"               # Zeitladen: Beginn "HH:MM:SS"
CONF_WINDOW_END = "window_end"
CONF_WINDOW_AMPS = "window_amps"
CONF_PRIORITY_ENTITIES = "priority_entities"     # Verbraucher mit Vorrang (an = Auto wartet)
DEFAULT_BASE_SOC = 35
DEFAULT_DAY_TARGET_SOC = 95
DEFAULT_HOUSE_KWH = 5.0
DEFAULT_BATT_KWH = 10.24
DEFAULT_SOLAR_END_HOUR = 18
DEFAULT_WINDOW_AMPS = 10
DEFAULT_DIRECT_AMPS = 16
MODES = ["off", "timed", "solar", "direct"]
DEFAULT_MIN_CHARGE_W = 50
DEFAULT_IDLE_TIMEOUT_MIN = 30
DEFAULT_GRID_PRICE = 0.32
DEFAULT_FEEDIN_PRICE = 0.08

__all__ = [
    "GRID_POSITIVE_IMPORT", "GRID_POSITIVE_EXPORT",
    "BATT_POSITIVE_DISCHARGE", "BATT_POSITIVE_CHARGE",
]
