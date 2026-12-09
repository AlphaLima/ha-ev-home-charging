"""Koordinator: liest alle 10 s die gewählten Entitäten und füttert den Tracker."""
from __future__ import annotations

from dataclasses import replace
from datetime import time as dt_time, timedelta
import logging
import time
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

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
    CONF_SCAN_INTERVAL,
    MAX_SCAN_INTERVAL_S,
    MIN_SCAN_INTERVAL_S,
    CONF_LIMIT_ENTITY,
    CONF_CHARGE_SWITCH,
    CONF_POWER_SWITCH,
    CONF_CAR_SOC,
    CONF_TARGET_SOC,
    CONF_PV_FORECAST,
    CONF_PLAN, CONF_BASE_SOC, CONF_DAY_TARGET_SOC, CONF_HOUSE_KWH, CONF_BATT_KWH, CONF_SOLAR_END_HOUR,
    CONF_WINDOW_START, CONF_WINDOW_END, CONF_WINDOW_AMPS, CONF_PRIORITY_ENTITIES,
    DEFAULT_BASE_SOC, DEFAULT_DAY_TARGET_SOC, DEFAULT_HOUSE_KWH, DEFAULT_BATT_KWH,
    DEFAULT_SOLAR_END_HOUR, DEFAULT_WINDOW_AMPS,
    CONF_FORECAST_MIN_KWH,
    DEFAULT_FORECAST_MIN_KWH,
    DEFAULT_TARGET_SOC,
    DEFAULT_DIRECT_AMPS,
    CONF_PV_POWER,
    DEFAULT_END_STATES,
    DEFAULT_IDLE_TIMEOUT_MIN,
    DEFAULT_MIN_CHARGE_W,
    DOMAIN,
    EVENT_SESSION_FINISHED,
    JOURNAL_MAX_ENTRIES,
    SAVE_INTERVAL_S,
    SCAN_INTERVAL_S,
    STORAGE_VERSION,
)
from .actuator import ActConfig, ActState, Observed, Plan, act
from .controller import CHARGE, HOLD, Config as CtlConfig, Inputs as CtlInputs, State as CtlState, step as ctl_step, surplus_w, min_start_soc
from .entries import EntryLog
from .journal import SOURCE_CONTROL, ControllerJournal, Entry, MODE_NAMES, session_finished, session_started
from .status import StatusInput, status_line
from .tracker import Sample, SessionTracker

_LOGGER = logging.getLogger(__name__)
_BAD = ("unknown", "unavailable", "", None)

_POWER_FACTOR = {"w": 1.0, "kw": 1000.0, "mw": 1_000_000.0}
_ENERGY_FACTOR = {"wh": 0.001, "kwh": 1.0, "mwh": 1000.0}


def _hm(v) -> str | None:
    """\"22:00:00\" -> \"22:00\"; leer/ungültig -> None."""
    return str(v)[:5] if v else None


class EvHomeChargingCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.cfg: dict[str, Any] = {**entry.data, **entry.options}
        interval = min(MAX_SCAN_INTERVAL_S, max(MIN_SCAN_INTERVAL_S,
                       float(self.cfg.get(CONF_SCAN_INTERVAL, SCAN_INTERVAL_S))))
        super().__init__(hass, _LOGGER, name=DOMAIN, update_interval=timedelta(seconds=interval))
        self.entry = entry
        end_states = str(self.cfg.get(CONF_END_STATES, DEFAULT_END_STATES)).split(",")
        self.tracker = SessionTracker(
            min_charge_w=float(self.cfg.get(CONF_MIN_CHARGE_W, DEFAULT_MIN_CHARGE_W)),
            idle_timeout_s=60.0 * float(self.cfg.get(CONF_IDLE_TIMEOUT_MIN, DEFAULT_IDLE_TIMEOUT_MIN)),
            end_states=tuple(end_states),
            max_dt_s=max(60.0, 3 * interval),
        )
        c = self.cfg
        self._ctl_cfg = CtlConfig(
            forecast_min_kwh=float(c.get(CONF_FORECAST_MIN_KWH, DEFAULT_FORECAST_MIN_KWH)),
            plan=bool(c.get(CONF_PLAN, True)),
            base_soc=float(c.get(CONF_BASE_SOC, DEFAULT_BASE_SOC)),
            day_target_soc=float(c.get(CONF_DAY_TARGET_SOC, DEFAULT_DAY_TARGET_SOC)),
            house_kwh=float(c.get(CONF_HOUSE_KWH, DEFAULT_HOUSE_KWH)),
            batt_kwh=float(c.get(CONF_BATT_KWH, DEFAULT_BATT_KWH)),
        )
        self._ctl_state = CtlState()
        self._act_cfg = ActConfig()
        self._act_state = ActState()
        # Bedienung (Entitäten schreiben hierher, RestoreEntity stellt den Wert wieder her)
        self.control_active = False      # False = nur beobachten
        self.mode = "solar"              # off | solar | direct
        self.direct_amps = float(DEFAULT_DIRECT_AMPS)
        self._warned_not_ready = False
        self._journal = ControllerJournal()
        self._entries = EntryLog(JOURNAL_MAX_ENTRIES)
        self._journal_store: Store = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}.journal")
        self._store: Store = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}")
        self._last_save = 0.0

    async def async_load(self) -> None:
        jdata = await self._journal_store.async_load()
        if jdata:
            self._entries.load_dict(jdata)
        data = await self._store.async_load()
        if data:
            try:
                self.tracker.load_dict(data)
            except (TypeError, ValueError, KeyError):  # beschädigter Speicher: neu anfangen
                _LOGGER.warning("Gespeicherter EV Home Charging-Stand unlesbar, starte neu")

    async def async_save(self) -> None:
        await self._store.async_save(self.tracker.to_dict())
        await self._journal_store.async_save(self._entries.to_dict())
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
        was_open = self.tracker.current is not None
        closed = self.tracker.update(sample)
        entries: list[Entry] = []
        if not was_open and self.tracker.current is not None:
            entries.append(session_started(sample.meter_kwh, sample.power_w))
        if closed is not None:
            summary = closed.summary()
            self.hass.bus.async_fire(EVENT_SESSION_FINISHED, summary)
            entries.append(session_finished(summary))
        if closed is not None or time.monotonic() - self._last_save >= SAVE_INTERVAL_S:
            await self.async_save()
        snap = self._snapshot(sample)
        snap["controller"] = self._observe(sample)
        entries += self._journal.observe(time.time(), snap["controller"])
        entries += await self._async_control(snap["controller"], sample)
        snap["control"] = {
            "active": self.control_active, "mode": self.mode, "direct_amps": self.direct_amps,
            "ready": self.control_ready,
        }
        snap["status"] = self._status_text(sample, snap)
        await self._async_log(entries)
        return snap

    async def _async_log(self, entries: list[Entry]) -> None:
        """Einträge ins HA-Logbuch (logbook.log) schreiben und im eigenen Speicher behalten."""
        if not entries:
            return
        entity_id = er.async_get(self.hass).async_get_entity_id(
            "sensor", DOMAIN, f"{self.entry.entry_id}_session_state"
        )
        for e in entries:
            self._entries.add(time.time(), e.name, e.message, entity_id)
            data = {"name": e.name, "message": e.message, "domain": DOMAIN}
            if entity_id:
                data["entity_id"] = entity_id
            try:
                await self.hass.services.async_call("logbook", "log", data, blocking=False)
            except HomeAssistantError:  # Logbuch-Komponente nicht geladen
                _LOGGER.debug("Logbuch nicht verfügbar: %s", e.message)
        self._journal_store.async_delay_save(self._entries.to_dict, 30)

    def _observe(self, sample: Sample) -> dict[str, Any] | None:
        """Überschussregler im Nur-beobachten-Modus: rechnet mit, setzt nichts."""
        c = self.cfg
        solar = self.mode == "solar"
        if solar and not c.get(CONF_BATT_SOC):
            return None                    # Überschuss braucht den Akku-Ladestand
        soc = self._number(c.get(CONF_BATT_SOC)) if c.get(CONF_BATT_SOC) else None
        grid = self._number(c.get(CONF_GRID_POWER), _POWER_FACTOR)
        pv = self._number(c.get(CONF_PV_POWER), _POWER_FACTOR)
        batt_cfg = c.get(CONF_BATT_POWER)
        batt = self._number(batt_cfg, _POWER_FACTOR) if batt_cfg else 0.0
        if not solar:
            # Aus/Direkt brauchen nur Auto und Wallbox: fehlende Werte neutral ersetzen
            soc = 100.0 if soc is None else soc
            grid = 0.0 if grid is None else grid
            pv = 0.0 if pv is None else pv
            batt = 0.0 if batt is None else batt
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
            forecast_kwh=(self._number(c.get(CONF_PV_FORECAST), _ENERGY_FACTOR)
                          if c.get(CONF_PV_FORECAST) else None),
        )
        now_l = dt_util.now()
        end_h = float(c.get(CONF_SOLAR_END_HOUR, DEFAULT_SOLAR_END_HOUR))
        inp = replace(
            inp,
            hours_left=max(end_h - (now_l.hour + now_l.minute / 60.0), 1.0),
            priority_busy=any((s := self._state(e)) is not None and s.state == "on"
                              for e in (c.get(CONF_PRIORITY_ENTITIES) or [])),
            window_amps=int(c.get(CONF_WINDOW_AMPS, DEFAULT_WINDOW_AMPS)),
            in_window=self._in_window(now_l) and not self._car_full(),
        )
        forced = None
        if self.mode == "off":
            forced = (HOLD, "off", 0, "Modus Aus")
        elif self.mode == "direct":
            car = self._number(c.get(CONF_CAR_SOC))
            target = float(c.get(CONF_TARGET_SOC, DEFAULT_TARGET_SOC))
            if car is not None and car >= target:
                forced = (HOLD, "off", 0, f"Ziel {target:.0f}% erreicht | Auto: {car:.0f}%")
            else:
                a = int(self.direct_amps)
                forced = (CHARGE, "direkt", a, f"Direkt {a}A")
        decision, self._ctl_state = ctl_step(self._ctl_cfg, inp, self._ctl_state, forced)
        ref = self._number(c.get(CONF_REFERENCE_AMPS))
        return {
            "available": True,
            "decision": decision,
            "surplus_w": round(surplus_w(self._ctl_cfg, inp)),
            "reference_a": ref,
            "deviation_a": None if ref is None else decision.amps - ref,
            "wb_state": self._ctl_state.wb_state,
            "inputs": {"pv_w": pv, "grid_w": grid, "batt_w": batt, "batt_soc": soc,
                       "forecast_kwh": inp.forecast_kwh},
            "car_connected": inp.car_connected,
            "min_start_soc": min_start_soc(self._ctl_cfg, inp.forecast_kwh),
        }

    def _car_full(self) -> bool:
        car = self._number(self.cfg.get(CONF_CAR_SOC))
        return car is not None and car >= float(self.cfg.get(CONF_TARGET_SOC, DEFAULT_TARGET_SOC))

    def _in_window(self, now) -> bool:
        """Zeitfenster (auch über Mitternacht) aktiv? Ohne Start und Ende: nie."""
        try:
            a = dt_time.fromisoformat(str(self.cfg.get(CONF_WINDOW_START) or ""))
            b = dt_time.fromisoformat(str(self.cfg.get(CONF_WINDOW_END) or ""))
        except ValueError:
            return False
        t = now.time()
        return a <= t < b if a <= b else (t >= a or t < b)

    def _status_text(self, sample: Sample, snap: dict[str, Any]) -> str:
        """Verständlicher Satz zum aktuellen Stand (Sensor „Status“, Panel, Dashboard)."""
        c = self.cfg
        obs = snap.get("controller")
        ok = bool(obs and obs.get("available"))
        d = obs["decision"] if ok else None
        inp = obs.get("inputs", {}) if ok else {}
        return status_line(StatusInput(
            control_active=self.control_active,
            mode=self.mode,
            available=ok,
            action=d.action if d else HOLD,
            dmode=d.mode if d else "",
            amps=d.amps if d else 0,
            wallbox_off=bool(d and d.wallbox_off),
            pv_w=inp.get("pv_w"),
            batt_soc=inp.get("batt_soc"),
            charge_w=sample.power_w or 0.0,
            car_connected=obs.get("car_connected", True) if ok else True,
            target_soc=float(c.get(CONF_TARGET_SOC, DEFAULT_TARGET_SOC)),
            car_soc=self._number(c.get(CONF_CAR_SOC)),
            forecast_kwh=inp.get("forecast_kwh"),
            forecast_min_kwh=self._ctl_cfg.forecast_min_kwh,
            plan=self._ctl_cfg.plan,
            surplus_w=obs.get("surplus_w") if ok else None,
            start_avail_w=self._ctl_cfg.start_avail_w,
            min_start_soc=obs.get("min_start_soc") if ok else None,
            window_start=_hm(c.get(CONF_WINDOW_START)),
            window_end=_hm(c.get(CONF_WINDOW_END)),
        ))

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
            "journal": self._entries,
        }

    # ── Aktive Ladesteuerung ──
    @property
    def control_ready(self) -> bool:
        """Zum Regeln braucht es mindestens die Limit-Entität."""
        return bool(self.cfg.get(CONF_LIMIT_ENTITY))

    async def async_set_control(self, *, active: bool | None = None, mode: str | None = None,
                                direct_amps: float | None = None) -> None:
        """Von den Bedien-Entitäten aufgerufen; schreibt eine Zeile ins Logbuch."""
        entries: list[Entry] = []
        if active is not None and active != self.control_active:
            self.control_active = active
            self._act_state = ActState()    # nach dem Einschalten alles frisch senden
            entries.append(Entry(SOURCE_CONTROL, "Ladesteuerung AKTIV: Limit und Start werden gesetzt"
                                 if active else "Ladesteuerung AUS: nur beobachten, es wird nichts mehr gesetzt"))
        if mode is not None and mode != self.mode:
            self.mode = mode
            entries.append(Entry(SOURCE_CONTROL, f"Lademodus: {MODE_NAMES.get(mode, mode)}"))
        if direct_amps is not None:
            self.direct_amps = float(direct_amps)
        await self._async_log(entries)
        await self.async_request_refresh()

    def _switch_state(self, entity_id: str | None) -> tuple[bool | None, bool]:
        """(an?, verfügbar). Nicht konfiguriert: (None, True)."""
        if not entity_id:
            return None, True
        st = self._state(entity_id)
        if st is None or st.state in _BAD:
            return None, False
        return st.state == "on", True

    async def _async_control(self, obs_block: dict[str, Any] | None, sample: Sample) -> list[Entry]:
        """Setzt die Entscheidung des Reglers um, aber nur bei eingeschalteter Ladesteuerung."""
        if not self.control_active:
            return []
        c = self.cfg
        if not self.control_ready:
            if not self._warned_not_ready:
                self._warned_not_ready = True
                return [Entry(SOURCE_CONTROL, "Kann nicht regeln: keine Limit-Entität konfiguriert")]
            return []
        self._warned_not_ready = False
        if not obs_block or not obs_block.get("available"):
            return []        # Messwert fehlt: nichts setzen
        d = obs_block["decision"]
        p_on, p_ok = self._switch_state(c.get(CONF_POWER_SWITCH))
        c_on, c_ok = self._switch_state(c.get(CONF_CHARGE_SWITCH))
        if not (p_ok and c_ok):
            return []        # Schalter nicht erreichbar: nichts raten
        p14a = d.mode == "p14a"
        plan = Plan(amps=d.amps if (d.action == CHARGE or p14a) else 0, wallbox_on=d.wallbox_on,
                    wallbox_off=d.wallbox_off, mode=d.mode, allow_start=not p14a)
        status = (sample.status or "").lower()
        obs = Observed(
            now_s=time.time(), online=bool(status), status=status,
            limit_a=self._number(c.get(CONF_LIMIT_ENTITY)), power_switch_on=p_on, charge_switch_on=c_on,
        )
        cmds, self._act_state = act(self._act_cfg, plan, obs, self._act_state)
        out: list[Entry] = []
        for cmd in cmds:
            try:
                if cmd.kind == "power":
                    await self.hass.services.async_call(
                        "homeassistant", f"turn_{cmd.value}", {"entity_id": c[CONF_POWER_SWITCH]}, blocking=True)
                elif cmd.kind == "limit":
                    eid = c[CONF_LIMIT_ENTITY]
                    await self.hass.services.async_call(
                        eid.split(".")[0], "set_value", {"entity_id": eid, "value": cmd.value}, blocking=True)
                elif cmd.kind == "start":
                    if not c.get(CONF_CHARGE_SWITCH):
                        continue
                    await self.hass.services.async_call(
                        "homeassistant", "turn_on", {"entity_id": c[CONF_CHARGE_SWITCH]}, blocking=True)
            except HomeAssistantError as err:
                self._act_state = replace(self._act_state, last_sent=None)    # nächsten Takt erneut versuchen
                out.append(Entry(SOURCE_CONTROL, f"Befehl fehlgeschlagen ({cmd.note}): {err}"))
                continue
            if cmd.kind != "limit" or "Sollwert geändert" not in cmd.note:
                out.append(Entry(SOURCE_CONTROL, cmd.note))
        return out
