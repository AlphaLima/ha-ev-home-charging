"""Schalter „Ladesteuerung aktiv“: AUS = nur beobachten (Vorgabe), EIN = Limit und Start werden gesetzt."""
from __future__ import annotations

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from ._control_entity import ControlEntity
from .const import DOMAIN


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coord = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([ControlActiveSwitch(coord, entry)] + [ModeSwitch(coord, entry, k) for k in _FLAGS] + [AutoValuesSwitch(coord, entry)])


_FLAGS = {"mode_solar": "solar_on", "mode_direct": "direct_on", "mode_timed": "timed_on"}


class ModeSwitch(ControlEntity, SwitchEntity):
    """Unabhängige Lade-Schalter: Solar, Direkt, Zeitplan (Direkt vor Solar vor Zeitplan)."""

    def __init__(self, coordinator, entry, key: str) -> None:
        super().__init__(coordinator, entry, key)
        self._flag = _FLAGS[key]

    def _restore(self, state: str) -> None:
        if state in ("on", "off"):
            setattr(self.coordinator, self._flag, state == "on")

    @property
    def is_on(self) -> bool:
        return getattr(self.coordinator, self._flag)

    async def async_turn_on(self, **kwargs) -> None:
        await self.coordinator.async_set_flag(self._flag, True)

    async def async_turn_off(self, **kwargs) -> None:
        await self.coordinator.async_set_flag(self._flag, False)


class ControlActiveSwitch(ControlEntity, SwitchEntity):
    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry, "control_active")

    def _restore(self, state: str) -> None:
        # Der Anfangswert kommt aus der Konfiguration (Vorgabe: aus), nicht aus dem letzten Zustand.
        pass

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


class AutoValuesSwitch(ControlEntity, SwitchEntity):
    """Hausverbrauch bis Abend und Ende der Solarzeit selbst ermitteln (feste Werte als Rückfall)."""

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry, "auto_values")

    def _restore(self, state: str) -> None:
        if state in ("on", "off"):
            self.coordinator.auto_values = state == "on"

    @property
    def is_on(self) -> bool:
        return self.coordinator.auto_values

    async def async_turn_on(self, **kwargs) -> None:
        self.coordinator.auto_values = True
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs) -> None:
        self.coordinator.auto_values = False
        await self.coordinator.async_request_refresh()
