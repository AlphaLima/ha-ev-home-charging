"""EV Home Charging – virtuelle Heimtankstelle (Stufe 1: messen, nur lesend)."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import DOMAIN, PLATFORMS
from .coordinator import EvHomeChargingCoordinator
from .image import CarImageView
from .panel import async_register_panel


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coordinator = EvHomeChargingCoordinator(hass, entry)
    await coordinator.async_load()
    await coordinator.async_config_entry_first_refresh()
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await async_register_panel(hass)
    if not hass.data.get(f"{DOMAIN}_view"):
        hass.data[f"{DOMAIN}_view"] = True
        hass.http.register_view(CarImageView)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        coordinator: EvHomeChargingCoordinator = hass.data[DOMAIN].pop(entry.entry_id)
        await coordinator.async_save()
    return ok


async def _async_reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
