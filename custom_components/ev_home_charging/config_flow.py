"""Konfigurationsfluss: alle Quellen sind frei wählbare Entitäten."""
from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.data_entry_flow import section
from homeassistant.helpers import selector

from .image import process_image
from .const import (
    CONF_BATT_POSITIVE,
    CONF_BATT_POWER,
    CONF_BATT_PRICE_ENTITY,
    CONF_BATT_PRICE_FIXED,
    CONF_BATT_PRICE_OFFSET,
    CONF_BATT_SOC,
    CONF_CAR_CONNECTED_STATES,
    CONF_P14A_ENTITY,
    CONF_REFERENCE_AMPS,
    DEFAULT_CAR_CONNECTED_STATES,
    CONF_CHARGER_METER,
    CONF_CHARGER_POWER,
    CONF_CHARGER_STATUS,
    CONF_END_STATES,
    CONF_FEEDIN_PRICE_ENTITY,
    CONF_FEEDIN_PRICE_FIXED,
    CONF_GRID_POSITIVE,
    CONF_GRID_POWER,
    CONF_GRID_PRICE_ENTITY,
    CONF_GRID_PRICE_FIXED,
    CONF_IDLE_TIMEOUT_MIN,
    CONF_MIN_CHARGE_W,
    CONF_SCAN_INTERVAL,
    MAX_SCAN_INTERVAL_S,
    MIN_SCAN_INTERVAL_S,
    SCAN_INTERVAL_S,
    CONF_LIMIT_ENTITY,
    CONF_CHARGE_SWITCH,
    CONF_POWER_SWITCH,
    CONF_CAR_SOC, CONF_CAR_RANGE, CONF_CAR_NAME,
    CONF_PV_FORECAST,
    CONF_CAR_IMAGE,
    CONF_FORECAST_MIN_KWH,
    DEFAULT_FORECAST_MIN_KWH,
    CONF_TARGET_SOC,
    DEFAULT_TARGET_SOC,
    CONF_CAR_IMAGE_FILE, CONF_CONTROL_ACTIVE, CONF_PLAN, CONF_BASE_SOC, CONF_DAY_TARGET_SOC, CONF_HOUSE_KWH, CONF_BATT_KWH, CONF_SOLAR_END_HOUR,
    CONF_WINDOW_START, CONF_WINDOW_END, CONF_WINDOW_AMPS, CONF_PRIORITY_ENTITIES,
    DEFAULT_BASE_SOC, DEFAULT_DAY_TARGET_SOC, DEFAULT_HOUSE_KWH, DEFAULT_BATT_KWH,
    DEFAULT_SOLAR_END_HOUR, DEFAULT_WINDOW_AMPS,
    CONF_PV_POWER,
    DEFAULT_END_STATES,
    DEFAULT_FEEDIN_PRICE,
    DEFAULT_GRID_PRICE,
    DEFAULT_IDLE_TIMEOUT_MIN,
    DEFAULT_MIN_CHARGE_W,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)
_LOGGER.debug("config_flow geladen")

_SENSOR = selector.EntitySelector(selector.EntitySelectorConfig(domain=["sensor", "input_number", "number"]))
_STATUS = selector.EntitySelector(selector.EntitySelectorConfig(domain=["sensor", "input_text", "select"]))


def _choice(options: list[str], key: str) -> selector.SelectSelector:
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=options, translation_key=key, mode=selector.SelectSelectorMode.DROPDOWN
        )
    )


def _num(lo: float, hi: float, step: float, unit: str) -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(min=lo, max=hi, step=step, unit_of_measurement=unit))


def _price(default: float | None) -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(min=-1, max=5, step=0.001, mode=selector.NumberSelectorMode.BOX,
                                      unit_of_measurement="EUR/kWh")
    )


# Gruppen im Formular (aufklappbar): (Schlüssel, Felder, eingeklappt)
_SECTIONS = (
    ("wallbox", (CONF_CHARGER_POWER, CONF_CHARGER_METER, CONF_CHARGER_STATUS, CONF_END_STATES, CONF_CAR_CONNECTED_STATES,
                 CONF_LIMIT_ENTITY, CONF_CHARGE_SWITCH, CONF_POWER_SWITCH, CONF_REFERENCE_AMPS, CONF_MIN_CHARGE_W,
                 CONF_IDLE_TIMEOUT_MIN), True),
    ("house", (CONF_GRID_POWER, CONF_GRID_POSITIVE, CONF_PV_POWER, CONF_BATT_POWER, CONF_BATT_POSITIVE, CONF_BATT_SOC,
               CONF_P14A_ENTITY, CONF_PRIORITY_ENTITIES), True),
    ("prices", (CONF_GRID_PRICE_ENTITY, CONF_GRID_PRICE_FIXED, CONF_FEEDIN_PRICE_ENTITY, CONF_FEEDIN_PRICE_FIXED,
                CONF_BATT_PRICE_ENTITY, CONF_BATT_PRICE_FIXED, CONF_BATT_PRICE_OFFSET), True),
    ("car", (CONF_CAR_NAME, CONF_CAR_SOC, CONF_CAR_RANGE, CONF_CAR_IMAGE), True),
    ("control", (CONF_CONTROL_ACTIVE, CONF_TARGET_SOC, CONF_WINDOW_START, CONF_WINDOW_END, CONF_WINDOW_AMPS), True),
    ("plan", (CONF_PLAN, CONF_PV_FORECAST, CONF_FORECAST_MIN_KWH, CONF_BASE_SOC, CONF_DAY_TARGET_SOC, CONF_HOUSE_KWH,
              CONF_BATT_KWH, CONF_SOLAR_END_HOUR), True),
    ("advanced", (CONF_SCAN_INTERVAL,), True),
)
_SECTION_NAMES = {n for n, _k, _c in _SECTIONS}


def _flat(user_input: dict[str, Any]) -> dict[str, Any]:
    """Werte aus den Gruppen in ein flaches Dict holen."""
    out: dict[str, Any] = {}
    for k, v in user_input.items():
        if k in _SECTION_NAMES and isinstance(v, dict):
            out.update(v)
        else:
            out[k] = v
    return out


_CAR_KEYS = (CONF_CAR_NAME, CONF_CAR_SOC, CONF_CAR_IMAGE, CONF_CAR_IMAGE_FILE)


def _ded_has_vehicles(hass) -> bool:
    """Hat Drive Energy Doc mindestens ein Elektrofahrzeug? Dann kommen die Fahrzeuge von dort und das Formular fragt sie nicht ab."""
    for e in hass.config_entries.async_entries("drive_energy_doc"):
        o = {**e.data, **e.options}
        if o.get("kind") != "settings" and (o.get("energy") == "electric" or (o.get("phev") and o.get("level_entity_electric"))):
            return True
    return False


def _schema(d: dict[str, Any], cars: bool = True) -> vol.Schema:
    """Ein Schema für Einrichtung und Optionen; d liefert die Vorgabewerte."""

    def opt(key: str, sel, default=None):
        if d.get(key) is not None:
            return vol.Optional(key, default=d[key]), sel
        if default is not None:
            return vol.Optional(key, default=default), sel
        return vol.Optional(key), sel

    def req(key: str, sel):
        return (vol.Required(key, default=d[key]) if d.get(key) is not None else vol.Required(key)), sel

    fields = [
        req(CONF_CHARGER_POWER, _SENSOR),
        req(CONF_CHARGER_METER, _SENSOR),
        opt(CONF_CHARGER_STATUS, _STATUS),
        opt(CONF_END_STATES, selector.TextSelector(), DEFAULT_END_STATES),
        req(CONF_GRID_POWER, _SENSOR),
        opt(CONF_GRID_POSITIVE, _choice(["import", "export"], "grid_positive"), "import"),
        opt(CONF_BATT_POWER, _SENSOR),
        opt(CONF_BATT_POSITIVE, _choice(["discharge", "charge"], "battery_positive"), "discharge"),
        opt(CONF_PV_POWER, _SENSOR),
        opt(CONF_GRID_PRICE_ENTITY, _SENSOR),
        opt(CONF_GRID_PRICE_FIXED, _price(DEFAULT_GRID_PRICE), DEFAULT_GRID_PRICE),
        opt(CONF_FEEDIN_PRICE_ENTITY, _SENSOR),
        opt(CONF_FEEDIN_PRICE_FIXED, _price(DEFAULT_FEEDIN_PRICE), DEFAULT_FEEDIN_PRICE),
        opt(CONF_BATT_PRICE_ENTITY, _SENSOR),
        opt(CONF_BATT_PRICE_FIXED, _price(None)),
        opt(CONF_BATT_PRICE_OFFSET, _price(None), 0),
        opt(CONF_BATT_SOC, _SENSOR),
        opt(CONF_CAR_CONNECTED_STATES, selector.TextSelector(), DEFAULT_CAR_CONNECTED_STATES),
        opt(CONF_P14A_ENTITY, selector.EntitySelector(selector.EntitySelectorConfig(domain=["binary_sensor"]))),
        opt(CONF_REFERENCE_AMPS, _SENSOR),
        opt(CONF_CONTROL_ACTIVE, selector.BooleanSelector(), False),
        opt(CONF_LIMIT_ENTITY, selector.EntitySelector(selector.EntitySelectorConfig(domain=["number", "input_number"]))),
        opt(CONF_CHARGE_SWITCH, selector.EntitySelector(selector.EntitySelectorConfig(domain=["switch", "input_boolean"]))),
        opt(CONF_POWER_SWITCH, selector.EntitySelector(selector.EntitySelectorConfig(domain=["switch", "input_boolean"]))),
        opt(CONF_CAR_RANGE, _SENSOR),     # auch mit Drive Energy Doc: es hat keine Reichweite
        *([
            opt(CONF_CAR_NAME, selector.TextSelector()),
            opt(CONF_CAR_SOC, _SENSOR),
            opt(CONF_CAR_IMAGE, selector.EntitySelector(selector.EntitySelectorConfig(domain=["image"]))),
            (vol.Optional("image_upload"), selector.FileSelector(selector.FileSelectorConfig(accept="image/*"))),
            *([(vol.Optional("image_remove", default=False), selector.BooleanSelector())] if d.get(CONF_CAR_IMAGE_FILE) else []),
        ] if cars else []),
        opt(CONF_PV_FORECAST, _SENSOR),
        opt(CONF_FORECAST_MIN_KWH, selector.NumberSelector(
            selector.NumberSelectorConfig(min=0, max=100, step=0.5, unit_of_measurement="kWh")),
            DEFAULT_FORECAST_MIN_KWH),
        opt(CONF_PLAN, selector.BooleanSelector(), True),
        opt(CONF_BASE_SOC, _num(0, 90, 1, "%"), DEFAULT_BASE_SOC),
        opt(CONF_DAY_TARGET_SOC, _num(50, 100, 1, "%"), DEFAULT_DAY_TARGET_SOC),
        opt(CONF_HOUSE_KWH, _num(0, 50, 0.5, "kWh"), DEFAULT_HOUSE_KWH),
        opt(CONF_BATT_KWH, _num(1, 100, 0.01, "kWh"), DEFAULT_BATT_KWH),
        opt(CONF_SOLAR_END_HOUR, _num(12, 23, 1, "h"), DEFAULT_SOLAR_END_HOUR),
        opt(CONF_WINDOW_START, selector.TimeSelector()),
        opt(CONF_WINDOW_END, selector.TimeSelector()),
        opt(CONF_WINDOW_AMPS, _num(6, 20, 1, "A"), DEFAULT_WINDOW_AMPS),
        opt(CONF_PRIORITY_ENTITIES, selector.EntitySelector(selector.EntitySelectorConfig(
            domain=["binary_sensor", "switch", "input_boolean"], multiple=True))),
        opt(CONF_TARGET_SOC, selector.NumberSelector(
            selector.NumberSelectorConfig(min=10, max=100, step=1, unit_of_measurement="%")), DEFAULT_TARGET_SOC),
        opt(CONF_MIN_CHARGE_W, selector.NumberSelector(
            selector.NumberSelectorConfig(min=0, max=2000, step=10, unit_of_measurement="W")),
            DEFAULT_MIN_CHARGE_W),
        opt(CONF_IDLE_TIMEOUT_MIN, selector.NumberSelector(
            selector.NumberSelectorConfig(min=1, max=720, step=1, unit_of_measurement="min")),
            DEFAULT_IDLE_TIMEOUT_MIN),
        # Erweitert: Takt der Messung und Regelung
        opt(CONF_SCAN_INTERVAL, selector.NumberSelector(selector.NumberSelectorConfig(
            min=MIN_SCAN_INTERVAL_S, max=MAX_SCAN_INTERVAL_S, step=1, mode=selector.NumberSelectorMode.SLIDER,
            unit_of_measurement="s")), SCAN_INTERVAL_S),
    ]
    by_key = {k.schema: (k, sl) for k, sl in fields}
    schema: dict[Any, Any] = {}
    for name, keys, collapsed in _SECTIONS:
        members = {by_key[k][0]: by_key[k][1] for k in keys if k in by_key}
        if name == "car" and cars:
            members = {by_key[k][0]: by_key[k][1] for k in (*keys, "image_upload", "image_remove") if k in by_key}
        if members:
            schema[vol.Required(name)] = section(vol.Schema(members), {"collapsed": collapsed})
    return vol.Schema(schema)


def _clean(user_input: dict[str, Any]) -> dict[str, Any]:
    """Leere Felder weglassen, Zahlen als float."""
    out = {k: v for k, v in user_input.items() if v not in (None, "")}
    for k in (CONF_MIN_CHARGE_W, CONF_IDLE_TIMEOUT_MIN, CONF_TARGET_SOC, CONF_SCAN_INTERVAL, CONF_FORECAST_MIN_KWH,
              CONF_BASE_SOC, CONF_DAY_TARGET_SOC, CONF_HOUSE_KWH, CONF_BATT_KWH, CONF_SOLAR_END_HOUR,
              CONF_WINDOW_AMPS):
        if k in out:
            out[k] = float(out[k])
    return out


def _validate(user_input: dict[str, Any]) -> dict[str, str]:
    errors: dict[str, str] = {}
    if not user_input.get(CONF_GRID_PRICE_ENTITY) and user_input.get(CONF_GRID_PRICE_FIXED) is None:
        errors["base"] = "grid_price_missing"
    elif not user_input.get(CONF_FEEDIN_PRICE_ENTITY) and user_input.get(CONF_FEEDIN_PRICE_FIXED) is None:
        errors["base"] = "feedin_price_missing"
    return errors


class EvHomeChargingConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input = _clean(_flat(user_input))
            errors = _validate(user_input)
            if not errors:
                user_input = await process_image(self.hass, user_input, None)
                return self.async_create_entry(title="EV Home Charging", data=user_input)
        try:
            schema = _schema(user_input or {}, cars=not _ded_has_vehicles(self.hass))
        except Exception:  # noqa: BLE001 - Diagnose: Fehler sichtbar machen
            _LOGGER.exception("Schema der Einrichtung konnte nicht gebaut werden")
            raise
        _LOGGER.debug("Einrichtungsformular mit %d Feldern", len(schema.schema))
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    @staticmethod
    def async_get_options_flow(config_entry) -> OptionsFlow:
        return EvHomeChargingOptionsFlow()


class EvHomeChargingOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        current = {**self.config_entry.data, **self.config_entry.options}
        if user_input is not None:
            user_input = _clean(_flat(user_input))
            errors = _validate(user_input)
            if not errors:
                user_input = await process_image(self.hass, user_input, current.get(CONF_CAR_IMAGE_FILE))
                if _ded_has_vehicles(self.hass):   # Felder des eigenen Autos sind ausgeblendet, vorhandene Werte bleiben als Rückfall erhalten
                    user_input.update({k: current[k] for k in _CAR_KEYS if current.get(k) is not None})
                return self.async_create_entry(title="", data=user_input)
            current = user_input
        return self.async_show_form(step_id="init", data_schema=_schema(current, cars=not _ded_has_vehicles(self.hass)), errors=errors)
