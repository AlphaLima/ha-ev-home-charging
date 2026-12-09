"""Zahl „Direkt-Ladestrom“ für den Modus Direkt."""
from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from ._control_entity import ControlEntity
from .const import DOMAIN


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([DirectAmpsNumber(hass.data[DOMAIN][entry.entry_id], entry)])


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
