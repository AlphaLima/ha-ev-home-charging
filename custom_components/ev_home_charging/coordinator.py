"""Koordinator: liest alle 10 s die gewählten Entitäten und füttert den Tracker."""
from __future__ import annotations

from datetime import timedelta
import logging
import time
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .calc import battery_discharge_w, grid_import_w
from .const import (
    CONF_BATT_POSITIVE,
    CONF_BATT_POWER,
    CONF_BATT_PRICE_ENTITY,
    CONF_BATT_PRICE_FIXED,
    CONF_BATT_SOC,
    CONF_CAR_CONNECTED_STATES,
    CONF_P14A_ENTITY,
    CONF_REFERENCE_AMPS,
    DEFAULT_CAR_CONNECTED_STATES,
    CONF_CHARGER_METER,
    CONF_CHARGER_POWER,
    CONF_CHARGER_STATUS,
    CONF_END_STATES,
    CONF_FEEDIN_PRICE_ENTITY,
    CONF_FEEDIN_PRICE_FIXED,
    CONF_GRID_POSITIVE,
    CONF_GRID_POWER,
    CONF_GRID_PRICE_ENTITY,
    CONF_GRID_PRICE_FIXED,
    CONF_IDLE_TIMEOUT_MIN,
    CONF_MIN_CHARGE_W,
    CONF_PV_POWER,
    DEFAULT_END_STATES,
    DEFAULT_IDLE_TIMEOUT_MIN,
    DEFAULT_MIN_CHARGE_W,
    DOMAIN,
    EVENT_SESSION_FINISHED,
    SAVE_INTERVAL_S,
    SCAN_INTERVAL_S,
    STORAGE_VERSION,
)
from .controller import Config as CtlConfig, Inputs as CtlInputs, State as CtlState, step as ctl_step, surplus_w
from .tracker import Sample, SessionTracker

_LOGGER = logging.getLogger(__name__)
_BAD = ("unknown", "unavailable", "", None)

_POWER_FACTOR = {"w": 1.0, "kw": 1000.0, "mw": 1_000_000.0}
_ENERGY_FACTOR = {"wh": 0.001, "kwh": 1.0, "mwh": 1000.0}


class EV Home ChargingCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass, _LOGGER, name=DOMAIN, update_interval=timedelta(seconds=SCAN_INTERVAL_S)
        )
        self.entry = entry
        self.cfg: dict[str, Any] = {**entry.data, **entry.options}
        end_states = str(self.cfg.get(CONF_END_STATES, DEFAULT_END_STATES)).split(",")
        self.tracker = SessionTracker(
            min_charge_w=float(self.cfg.get(CONF_MIN_CHARGE_W, DEFAULT_MIN_CHARGE_W)),
            idle_timeout_s=60.0 * float(self.cfg.get(CONF_IDLE_TIMEOUT_MIN, DEFAULT_IDLE_TIMEOUT_MIN)),
            end_states=tuple(end_states),
        )
        self._ctl_cfg = CtlConfig()
        self._ctl_state = CtlState()
        self._store: Store = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}")
        self._last_save = 0.0

    async def async_load(self) -> None:
        data = await self._store.async_load()
        if data:
            try:
                self.tracker.load_dict(data)
            except (TypeError, ValueError, KeyError):  # beschädigter Speicher: neu anfangen
                _LOGGER.warning("Gespeicherter EV Home Charging-Stand unlesbar, starte neu")

    async def async_save(self) -> None:
        await self._store.async_save(self.tracker.to_dict())
        self._last_save = time.monotonic()

    # ── Entitäten lesen ──
    def _state(self, entity_id: str | None):
        return self.hass.states.get(entity_id) if entity_id else None

    def _number(self, entity_id: str | None, factors: dict[str, float] | None = None) -> float | None:
        st = self._state(entity_id)
        if st is None or st.state in _BAD:
            return None
        try:
            value = float(st.state)
        except ValueError:
            return None
        if factors:
            unit = str(st.attributes.get("unit_of_measurement", "")).lower()
            value *= factors.get(unit, 1.0)
        return value

    def _price(self, entity_key: str, fixed_key: str) -> float | None:
        """Preis in EUR/kWh aus Entität (auch ct/kWh) oder festem Wert."""
        entity_id = self.cfg.get(entity_key)
        if entity_id:
            st = self._state(entity_id)
            if st is None or st.state in _BAD:
                return None
            try:
                value = float(st.state)
            except ValueError:
                return None
            unit = str(st.attributes.get("unit_of_measurement", "")).lower()
            if unit.startswith(("ct", "cent", "c/")):
                value /= 100.0
            return value
        fixed = self.cfg.get(fixed_key)
        return float(fixed) if fixed is not None else None

    def _sample(self) -> Sample:
        c = self.cfg
        status_state = self._state(c.get(CONF_CHARGER_STATUS))
        batt_cfg = c.get(CONF_BATT_POWER)
        return Sample(
            ts=time.time(),
            power_w=self._number(c.get(CONF_CHARGER_POWER), _POWER_FACTOR),
            meter_kwh=self._number(c.get(CONF_CHARGER_METER), _ENERGY_FACTOR),
            grid_import_w=grid_import_w(
                self._number(c.get(CONF_GRID_POWER), _POWER_FACTOR), c.get(CONF_GRID_POSITIVE, "import")
            ),
            # Kein Akku konfiguriert: 0 W Entladung (gültig). Konfiguriert, aber ausgefallen: None.
            batt_discharge_w=(
                battery_discharge_w(
                    self._number(batt_cfg, _POWER_FACTOR), c.get(CONF_BATT_POSITIVE, "discharge")
                )
                if batt_cfg
                else 0.0
            ),
            status=None if status_state is None or status_state.state in _BAD else status_state.state,
            grid_price=self._price(CONF_GRID_PRICE_ENTITY, CONF_GRID_PRICE_FIXED),
            feedin_price=self._price(CONF_FEEDIN_PRICE_ENTITY, CONF_FEEDIN_PRICE_FIXED),
            batt_price=self._price(CONF_BATT_PRICE_ENTITY, CONF_BATT_PRICE_FIXED),
        )

    async def _async_update_data(self) -> dict[str, Any]:
        sample = self._sample()
        closed = self.tracker.update(sample)
        if closed is not None:
            self.hass.bus.async_fire(EVENT_SESSION_FINISHED, closed.summary())
        if closed is not None or time.monotonic() - self._last_save >= SAVE_INTERVAL_S:
            await self.async_save()
        snap = self._snapshot(sample)
        snap["controller"] = self._observe(sample)
        return snap

    def _observe(self, sample: Sample) -> dict[str, Any] | None:
        """Überschussregler im Nur-beobachten-Modus: rechnet mit, setzt nichts."""
        c = self.cfg
        if not c.get(CONF_BATT_SOC):
            return None
        soc = self._number(c.get(CONF_BATT_SOC))
        grid = self._number(c.get(CONF_GRID_POWER), _POWER_FACTOR)
        pv = self._number(c.get(CONF_PV_POWER), _POWER_FACTOR)
        batt_cfg = c.get(CONF_BATT_POWER)
        batt = self._number(batt_cfg, _POWER_FACTOR) if batt_cfg else 0.0
        if soc is None or grid is None or pv is None or batt is None:
            return {"available": False}   # Messwert fehlt: nicht raten
        # auf die Regler-Konvention bringen: Netz + = Bezug, Akku + = Entladen
        if c.get(CONF_GRID_POSITIVE, "import") == "export":
            grid = -grid
        if batt_cfg and c.get(CONF_BATT_POSITIVE, "discharge") == "charge":
            batt = -batt
        status = (sample.status or "").lower()
        connected = {s.strip().lower() for s in
                     str(c.get(CONF_CAR_CONNECTED_STATES, DEFAULT_CAR_CONNECTED_STATES)).split(",")}
        p14a_state = self._state(c.get(CONF_P14A_ENTITY))
        inp = CtlInputs(
            now_s=time.time(), pv_w=pv, grid_w=grid, batt_w=batt, batt_soc=soc,
            wallbox_online=bool(status),
            car_connected=status in connected,
            p14a=p14a_state is not None and p14a_state.state == "on",
        )
        decision, self._ctl_state = ctl_step(self._ctl_cfg, inp, self._ctl_state)
        ref = self._number(c.get(CONF_REFERENCE_AMPS))
        return {
            "available": True,
            "decision": decision,
            "surplus_w": round(surplus_w(self._ctl_cfg, inp)),
            "reference_a": ref,
            "deviation_a": None if ref is None else decision.amps - ref,
            "wb_state": self._ctl_state.wb_state,
        }

    def _snapshot(self, sample: Sample) -> dict[str, Any]:
        t = self.tracker
        live = t.live
        cur = t.current
        last = t.sessions[0] if t.sessions else None
        shown = cur.summary() if cur else last   # laufende Sitzung, sonst die letzte
        return {
            "charge_w": sample.power_w or 0.0,
            "netz_w": live.netz_w + live.unknown_w,
            "akku_w": live.akku_w,
            "pv_w": live.pv_w,
            "mix_price": t.live_price,
            "pv_house_w": self._number(self.cfg.get(CONF_PV_POWER), _POWER_FACTOR),
            "active": cur is not None,
            "shown": shown,
            "last": last,
            "sessions": t.sessions,
            "totals_kwh": {k: v / 1000.0 for k, v in t.totals_wh.items()},
        }
