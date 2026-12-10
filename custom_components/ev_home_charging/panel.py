"""Registriert das eigene Panel (Seitenleiste) der Integration."""
from __future__ import annotations

import json
from pathlib import Path

from homeassistant.components import panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant

from .const import DOMAIN

PANEL_URL_PATH = "ev-home-charging"
STATIC_URL = f"/{DOMAIN}_static"
_WWW = Path(__file__).parent / "www"


async def async_register_panel(hass: HomeAssistant) -> None:
    """Einmal pro Start: Datei ausliefern und Panel in die Seitenleiste hängen."""
    if hass.data.get(f"{DOMAIN}_panel"):
        return
    hass.data[f"{DOMAIN}_panel"] = True
    def _version() -> str:
        v = json.loads((Path(__file__).parent / "manifest.json").read_text(encoding="utf8"))["version"]
        return f"{v}-{int((_WWW / 'ev_home_charging_panel.js').stat().st_mtime)}"   # Browser-Cache umgehen, wenn die Datei sich ändert

    version = await hass.async_add_executor_job(_version)
    await hass.http.async_register_static_paths([StaticPathConfig(STATIC_URL, str(_WWW), False)])
    await panel_custom.async_register_panel(
        hass,
        webcomponent_name="ev-home-charging-panel",
        frontend_url_path=PANEL_URL_PATH,
        module_url=f"{STATIC_URL}/ev_home_charging_panel.js?v={version}",
        sidebar_title="Wallbox",
        sidebar_icon="mdi:ev-station",
        require_admin=False,
    )
