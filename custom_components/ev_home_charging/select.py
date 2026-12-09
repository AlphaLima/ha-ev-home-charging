"""Auswahl „Lademodus“: Aus / Solar / Direkt."""
from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from ._control_entity import ControlEntity
from .const import DOMAIN, MODES


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([ChargeModeSelect(hass.data[DOMAIN][entry.entry_id], entry)])


class ChargeModeSelect(ControlEntity, SelectEntity):
    _attr_options = MODES

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry, "charge_mode")

    def _restore(self, state: str) -> None:
        if state in MODES:
            self.coordinator.mode = state

    @property
    def current_option(self) -> str:
        return self.coordinator.mode

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_set_control(mode=option)
