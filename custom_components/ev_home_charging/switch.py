"""Schalter „Ladesteuerung aktiv“: AUS = nur beobachten (Vorgabe), EIN = Limit und Start werden gesetzt."""
from __future__ import annotations

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from ._control_entity import ControlEntity
from .const import DOMAIN


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([ControlActiveSwitch(hass.data[DOMAIN][entry.entry_id], entry)])


class ControlActiveSwitch(ControlEntity, SwitchEntity):
    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry, "control_active")

    def _restore(self, state: str) -> None:
        # Sicherheit: Nach jedem Neustart startet die Steuerung AUS, auch wenn sie vorher an war.
        self.coordinator.control_active = False

    @property
    def is_on(self) -> bool:
        return self.coordinator.control_active

    @property
    def extra_state_attributes(self) -> dict:
        return {"ready": self.coordinator.control_ready}

    async def async_turn_on(self, **kwargs) -> None:
        await self.coordinator.async_set_control(active=True)

    async def async_turn_off(self, **kwargs) -> None:
        await self.coordinator.async_set_control(active=False)
