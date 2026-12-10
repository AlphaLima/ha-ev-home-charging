"""Zeiten „Zeitfenster Beginn/Ende“ (Zeitladen), zur Laufzeit einstellbar."""
from __future__ import annotations

from datetime import time as dt_time

from homeassistant.components.time import TimeEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from ._control_entity import ControlEntity
from .const import DOMAIN, SETTING_TIMES


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    c = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([SettingTime(c, entry, k) for k in SETTING_TIMES])


class SettingTime(ControlEntity, TimeEntity):
    def __init__(self, coordinator, entry, key: str) -> None:
        super().__init__(coordinator, entry, key)
        self._key = key

    def _restore(self, state: str) -> None:
        try:
            dt_time.fromisoformat(state)
        except ValueError:
            return
        self.coordinator.settings[self._key] = state[:5]

    @property
    def native_value(self) -> dt_time | None:
        v = self.coordinator.settings.get(self._key)
        try:
            return dt_time.fromisoformat(v) if v else None
        except ValueError:
            return None

    async def async_set_value(self, value: dt_time) -> None:
        await self.coordinator.async_set_setting(self._key, value.strftime("%H:%M"))
