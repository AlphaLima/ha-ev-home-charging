"""Gemeinsame Basis der Bedien-Entitäten (Schalter, Auswahl, Zahl)."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import EvHomeChargingCoordinator


class ControlEntity(CoordinatorEntity[EvHomeChargingCoordinator], RestoreEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator: EvHomeChargingCoordinator, entry: ConfigEntry, key: str) -> None:
        super().__init__(coordinator)
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)}, name="EV Home Charging", manufacturer="EV Home Charging",
            model="Virtuelle Heimtankstelle",
        )

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_state()) is not None:
            self._restore(last.state)

    def _restore(self, state: str) -> None:  # von Unterklassen überschrieben
        raise NotImplementedError

    @callback
    def _handle_coordinator_update(self) -> None:
        self.async_write_ha_state()
