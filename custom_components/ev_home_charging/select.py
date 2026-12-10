"""Auswahl „Fahrzeug“: automatisch erkennen oder von Hand festlegen, welches Auto lädt."""
from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from ._control_entity import ControlEntity
from .const import DOMAIN

AUTO = "auto"


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([VehicleSelect(hass.data[DOMAIN][entry.entry_id], entry)])


class VehicleSelect(ControlEntity, SelectEntity):
    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry, "vehicle_select")

    def _restore(self, state: str) -> None:
        self.coordinator.vehicle_override = None if state in (AUTO, "unknown", "unavailable") else state

    @property
    def options(self) -> list[str]:
        names = [v.name for v in self.coordinator.vehicles]
        cur = self.coordinator.vehicle_override
        if cur and cur not in names:
            names.append(cur)
        return [AUTO, *names]

    @property
    def current_option(self) -> str:
        return self.coordinator.vehicle_override or AUTO

    async def async_select_option(self, option: str) -> None:
        self.coordinator.vehicle_override = None if option == AUTO else option
        await self.coordinator.async_request_refresh()
