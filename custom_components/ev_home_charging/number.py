"""Zahl „Direkt-Ladestrom“ für den Modus Direkt."""
from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from ._control_entity import ControlEntity
from .const import DOMAIN, SETTING_NUMBERS


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    c = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([DirectAmpsNumber(c, entry), *(SettingNumber(c, entry, k) for k in SETTING_NUMBERS)])


class DirectAmpsNumber(ControlEntity, NumberEntity):
    _attr_native_min_value = 6
    _attr_native_max_value = 20
    _attr_native_step = 1
    _attr_native_unit_of_measurement = "A"
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry, "direct_amps")

    def _restore(self, state: str) -> None:
        try:
            self.coordinator.direct_amps = min(20.0, max(6.0, float(state)))
        except ValueError:
            pass

    @property
    def native_value(self) -> float:
        return self.coordinator.direct_amps

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_set_control(direct_amps=value)


class SettingNumber(ControlEntity, NumberEntity):
    """Zur Laufzeit einstellbarer Wert (Ziel, Zeitfenster-Strom, Plan-Parameter)."""
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator, entry, key: str) -> None:
        super().__init__(coordinator, entry, key)
        self._key = key
        _conf, _default, lo, hi, step, unit = SETTING_NUMBERS[key]
        self._attr_native_min_value, self._attr_native_max_value = lo, hi
        self._attr_native_step, self._attr_native_unit_of_measurement = step, unit

    def _restore(self, state: str) -> None:
        try:
            v = float(state)
        except ValueError:
            return
        if self._attr_native_min_value <= v <= self._attr_native_max_value:
            self.coordinator.settings[self._key] = v

    @property
    def native_value(self) -> float:
        return float(self.coordinator.settings[self._key])

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_set_setting(self._key, float(value))
