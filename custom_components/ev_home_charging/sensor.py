"""Sensoren von EV Home Charging."""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfEnergy, UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import EvHomeChargingCoordinator

EUR_PER_KWH = "EUR/kWh"


@dataclass(frozen=True, kw_only=True)
class EvHomeChargingSensorDescription(SensorEntityDescription):
    value_fn: Callable[[dict[str, Any]], Any]
    attr_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None


def _shown(key: str, scale: float = 1.0, nd: int | None = None):
    def fn(d: dict[str, Any]):
        s = d.get("shown")
        if not s or s.get(key) is None:
            return None
        v = s[key] * scale
        return round(v, nd) if nd is not None else v
    return fn


def _ctl(d: dict[str, Any], fn):
    """Wert aus dem Reglerblock; None, wenn der Beobachter aus ist oder ein Messwert fehlt."""
    c = d.get("controller")
    if not c or not c.get("available"):
        return None
    return fn(c)


SENSORS: tuple[EvHomeChargingSensorDescription, ...] = (
    EvHomeChargingSensorDescription(
        key="charge_power", translation_key="charge_power",
        native_unit_of_measurement=UnitOfPower.WATT, device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT, value_fn=lambda d: d["charge_w"],
    ),
    EvHomeChargingSensorDescription(
        key="grid_power", translation_key="grid_share_power",
        native_unit_of_measurement=UnitOfPower.WATT, device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT, value_fn=lambda d: round(d["netz_w"]),
    ),
    EvHomeChargingSensorDescription(
        key="battery_power", translation_key="battery_share_power",
        native_unit_of_measurement=UnitOfPower.WATT, device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT, value_fn=lambda d: round(d["akku_w"]),
    ),
    EvHomeChargingSensorDescription(
        key="pv_power", translation_key="pv_share_power",
        native_unit_of_measurement=UnitOfPower.WATT, device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT, value_fn=lambda d: round(d["pv_w"]),
    ),
    EvHomeChargingSensorDescription(
        key="mix_price", translation_key="mix_price",
        native_unit_of_measurement=EUR_PER_KWH, state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=3,
        value_fn=lambda d: None if d["mix_price"] is None else round(d["mix_price"], 4),
    ),
    EvHomeChargingSensorDescription(
        key="session_energy", translation_key="session_energy",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR, device_class=SensorDeviceClass.ENERGY,
        suggested_display_precision=2, value_fn=_shown("energy_kwh"),
    ),
    EvHomeChargingSensorDescription(
        key="session_cost", translation_key="session_cost",
        native_unit_of_measurement="EUR", device_class=SensorDeviceClass.MONETARY,
        suggested_display_precision=2, value_fn=_shown("cost_eur"),
    ),
    EvHomeChargingSensorDescription(
        key="session_sun_share", translation_key="session_sun_share",
        native_unit_of_measurement=PERCENTAGE, suggested_display_precision=0,
        value_fn=_shown("sun_share", 100.0),
    ),
    EvHomeChargingSensorDescription(
        key="session_avg_price", translation_key="session_avg_price",
        native_unit_of_measurement=EUR_PER_KWH, suggested_display_precision=3,
        value_fn=_shown("avg_price_eur_kwh"),
    ),
    EvHomeChargingSensorDescription(
        key="session_state", translation_key="session_state",
        device_class=SensorDeviceClass.ENUM, options=["idle", "charging"],
        value_fn=lambda d: "charging" if d["active"] else "idle",
        attr_fn=lambda d: {"session": d.get("shown")},
    ),
    EvHomeChargingSensorDescription(
        key="session_count", translation_key="session_count",
        state_class=SensorStateClass.TOTAL, value_fn=lambda d: len(d["sessions"]),
        attr_fn=lambda d: {"sessions": d["sessions"][:20]},
    ),
    # Verständlicher Status (Text mit aktuellen Werten)
    EvHomeChargingSensorDescription(
        key="status", translation_key="status",
        value_fn=lambda d: d.get("status"),
        attr_fn=lambda d: {"control_active": d["control"]["active"], "mode": d["control"]["mode"]},
    ),
    EvHomeChargingSensorDescription(
        key="vehicle", translation_key="vehicle",
        value_fn=lambda d: (d.get("vehicle") or {}).get("name") or "unbekannt",
        attr_fn=lambda d: {"reason": (d.get("vehicle") or {}).get("reason"), "vehicles": (d.get("vehicle") or {}).get("names")},
    ),
    # Logbuch (Einträge stehen zusätzlich im HA-Logbuch)
    EvHomeChargingSensorDescription(
        key="last_entry", translation_key="last_entry",
        value_fn=lambda d: (e[0].message[:255] if (e := d["journal"].latest(1)) else None),
        attr_fn=lambda d: {"entries": [
            {"time": datetime.fromtimestamp(x.ts, timezone.utc).isoformat(), "name": x.name, "message": x.message}
            for x in d["journal"].latest(30)]},
    ),
    EvHomeChargingSensorDescription(
        key="entry_count", translation_key="entry_count",
        state_class=SensorStateClass.TOTAL, value_fn=lambda d: len(d["journal"]),
    ),
    # Überschussregler (nur beobachten, steuert nichts)
    EvHomeChargingSensorDescription(
        key="controller_amps", translation_key="controller_amps",
        native_unit_of_measurement="A", device_class=SensorDeviceClass.CURRENT,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: _ctl(d, lambda x: x["decision"].amps),
        attr_fn=lambda d: _ctl(d, lambda x: {
            "action": x["decision"].action, "mode": x["decision"].mode,
            "reason": x["decision"].reason, "wallbox_on": x["decision"].wallbox_on,
            "wallbox_off": x["decision"].wallbox_off, "wb_state": x["wb_state"],
            "surplus_w": x["surplus_w"], "reference_a": x["reference_a"],
            "plan": x.get("plan"), "sources": x.get("sources"),
        }) or {},
    ),
    EvHomeChargingSensorDescription(
        key="controller_mode", translation_key="controller_mode", entity_registry_enabled_default=False,
        value_fn=lambda d: _ctl(d, lambda x: x["decision"].mode),
    ),
    EvHomeChargingSensorDescription(
        key="controller_surplus", translation_key="controller_surplus",
        native_unit_of_measurement=UnitOfPower.WATT, device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT, entity_registry_enabled_default=False,
        value_fn=lambda d: _ctl(d, lambda x: x["surplus_w"]),
    ),
    EvHomeChargingSensorDescription(
        key="controller_deviation", translation_key="controller_deviation",
        native_unit_of_measurement="A", state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=False,
        value_fn=lambda d: _ctl(d, lambda x: x["deviation_a"]),
    ),
    # Summen über alle Sitzungen (aus der Leistungsintegration, für das Energie-Dashboard)
    *(
        EvHomeChargingSensorDescription(
            key=f"total_{k}", translation_key=f"total_{k}",
            native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR, device_class=SensorDeviceClass.ENERGY,
            state_class=SensorStateClass.TOTAL_INCREASING, suggested_display_precision=2,
            value_fn=lambda d, k=k: round(d["totals_kwh"][k], 3),
        )
        for k in ("pv", "akku", "netz")
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: EvHomeChargingCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(EvHomeChargingSensor(coordinator, entry, d) for d in SENSORS)


class EvHomeChargingSensor(CoordinatorEntity[EvHomeChargingCoordinator], SensorEntity):
    _attr_has_entity_name = True
    entity_description: EvHomeChargingSensorDescription

    def __init__(self, coordinator: EvHomeChargingCoordinator, entry: ConfigEntry,
                 description: EvHomeChargingSensorDescription) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)}, name="EV Home Charging", manufacturer="EV Home Charging",
            model="Virtuelle Heimtankstelle",
        )

    @property
    def native_value(self):
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self):
        fn = self.entity_description.attr_fn
        return fn(self.coordinator.data) if fn else None
