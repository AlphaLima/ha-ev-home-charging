"""Koordinator: liest alle 10 s die gewählten Entitäten und füttert den Tracker."""
from __future__ import annotations

from dataclasses import replace
from datetime import time as dt_time, timedelta
import logging
import re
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
    CONF_CONTROL_ACTIVE,
    CONF_BATT_POSITIVE,
    CONF_BATT_POWER,
    CONF_BATT_PRICE_ENTITY,
    CONF_BATT_PRICE_FIXED,
    CONF_BATT_PRICE_OFFSET,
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
    CONF_CAR_RANGE,
    CONF_CAR_SOC,
    SETTING_NUMBERS,
    SETTING_TIMES,
    CONF_PV_FORECAST,
    CONF_CAR_IMAGE,
    CONF_CAR_IMAGE_FILE,
    CONF_CAR_NAME,
    CONF_PLAN, CONF_BATT_KWH, CONF_PRIORITY_ENTITIES,
    DEFAULT_BATT_KWH,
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
from .controller import CHARGE, HOLD, Config as CtlConfig, Inputs as CtlInputs, State as CtlState, step as ctl_step, surplus_w, min_start_soc, batt_target_w
from .entries import EntryLog
from .profile import HouseProfile
from .vehicles import Vehicle, is_plugged, pick
from .journal import SOURCE_CONTROL, SOURCE_SESSION, ControllerJournal, Entry, MODE_NAMES, session_finished, session_started
from .i18n import DE, Translator, load as load_dict
from .status import StatusInput, status_line
from .tracker import Sample, SessionTracker

_LOGGER = logging.getLogger(__name__)
_BAD = ("unknown", "unavailable", "", None)

_POWER_FACTOR = {"w": 1.0, "kw": 1000.0, "mw": 1_000_000.0}
_ENERGY_FACTOR = {"wh": 0.001, "kwh": 1.0, "mwh": 1000.0}


def _hm(v) -> str | None:
    """\"22:00:00\" -> \"22:00\"; leer/ungültig -> None."""
    return str(v)[:5] if v else None


LATE_TIMEOUT_S = 6 * 3600   # so lange wartet eine Sitzung ohne erkanntes Fahrzeug auf den steigenden Ladestand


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
        # zur Laufzeit einstellbare Werte (Entitäten schreiben hierher); Vorgabe aus der Konfiguration
        self.settings: dict[str, Any] = {
            k: float(c.get(conf, default)) for k, (conf, default, *_rest) in SETTING_NUMBERS.items()}
        for k in SETTING_TIMES:
            self.settings[k] = _hm(c.get(k)) or ""
        self._ctl_state = CtlState()
        self._act_cfg = ActConfig()
        self._act_state = ActState()
        # Bedienung (Entitäten schreiben hierher, RestoreEntity stellt den Wert wieder her)
        self.control_active = bool(self.cfg.get(CONF_CONTROL_ACTIVE, False))   # False = nur beobachten
        # Unabhängige Schalter (wie im alten Dashboard): Direkt hat Vorrang vor Solar, Solar vor Zeitplan.
        self.solar_on = True             # nur mit PV-Überschuss laden
        self.direct_on = False           # sofort laden bis zum Ziel
        self.timed_on = True             # im Zeitfenster aus dem Netz laden (auch als Nachladen bei Solar)
        self.direct_amps = float(DEFAULT_DIRECT_AMPS)
        self.auto_values = True          # Hausverbrauch und Solar-Ende selbst ermitteln, wo Daten da sind
        self.profile = HouseProfile()
        # Fahrzeuge: aus Drive Energy Doc (dort gepflegt), sonst das eigene eine Fahrzeug aus der Konfiguration
        self.vehicles: list[Vehicle] = []
        self.vehicle_override: str | None = None     # Name; None = automatisch erkennen
        self.active_id: str | None = None
        self.active_reason = "unbekannt"
        self._start_soc: dict[str, float | None] = {}
        self._was_connected = False
        self._late: list[dict[str, Any]] = []        # beendete Sitzungen ohne erkanntes Fahrzeug, warten auf die Erkennung
        self._learn_ts: float | None = None
        self._warned_not_ready = False
        self.tr: Translator = DE                     # Sprache der selbst erzeugten Texte (Status, Logbuch), siehe async_load
        self._journal = ControllerJournal()
        self._entries = EntryLog(JOURNAL_MAX_ENTRIES)
        self._journal_store: Store = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}.journal")
        self._store: Store = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}")
        self._last_save = 0.0

    async def async_load(self) -> None:
        lang = self.hass.config.language
        self.tr = Translator(lang, await self.hass.async_add_executor_job(load_dict, lang))
        self._journal.tr = self.tr
        jdata = await self._journal_store.async_load()
        if jdata:
            self._entries.load_dict(jdata)
        data = await self._store.async_load()
        if data:
            try:
                self.tracker.load_dict(data)
                self.profile.load_dict(data.get("house") or {})
            except (TypeError, ValueError, KeyError):  # beschädigter Speicher: neu anfangen
                _LOGGER.warning("Gespeicherter EV Home Charging-Stand unlesbar, starte neu")

    async def async_save(self) -> None:
        await self._store.async_save({**self.tracker.to_dict(), "house": self.profile.to_dict()})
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

    def _batt_price(self) -> float | None:
        """Wert einer Akku-kWh: eigene Entität/fester Wert, sonst Einspeisepreis plus Aufschlag (z. B. -0,01 für den Verschleiß)."""
        own = self._price(CONF_BATT_PRICE_ENTITY, CONF_BATT_PRICE_FIXED)
        if own is not None or self.cfg.get(CONF_BATT_PRICE_ENTITY) or self.cfg.get(CONF_BATT_PRICE_FIXED) is not None:
            return own
        feed = self._price(CONF_FEEDIN_PRICE_ENTITY, CONF_FEEDIN_PRICE_FIXED)
        off = float(self.cfg.get(CONF_BATT_PRICE_OFFSET) or 0)
        return None if feed is None else feed + off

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
            batt_price=self._batt_price(),
        )

    async def _async_update_data(self) -> dict[str, Any]:
        sample = self._sample()
        was_open = self.tracker.current is not None
        closed = self.tracker.update(sample)
        entries: list[Entry] = []
        if not was_open and self.tracker.current is not None:
            entries.append(session_started(sample.meter_kwh, sample.power_w, self.tr))
        if closed is not None:
            if not closed.vehicle and len(self.vehicles) >= 2:
                # Fahrzeug noch unbekannt: Ereignis zurückhalten, bis der Ladestand verrät, welches Auto geladen hat
                self._late.append({"session": closed, "start_soc": dict(self._start_soc), "ts": time.time()})
                entries.append(session_finished(closed.summary(), self.tr))
            else:
                summary = closed.summary()
                self.hass.bus.async_fire(EVENT_SESSION_FINISHED, summary)
                entries.append(session_finished(summary, self.tr))
        if closed is not None or time.monotonic() - self._last_save >= SAVE_INTERVAL_S:
            await self.async_save()
        status = (sample.status or "").lower()
        connected = {x.strip().lower() for x in
                     str(self.cfg.get(CONF_CAR_CONNECTED_STATES, DEFAULT_CAR_CONNECTED_STATES)).split(",")}
        new_plug = status in connected and not self._was_connected
        self._update_vehicle(status in connected)
        entries += self._resolve_late(new_plug)
        av = self._active_vehicle()
        if self.tracker.current is not None and av is not None:
            self.tracker.current.vehicle = av.name
        self._learn(sample)
        snap = self._snapshot(sample)
        snap["controller"] = self._observe(sample)
        entries += self._journal.observe(time.time(), snap["controller"])
        entries += await self._async_control(snap["controller"], sample)
        snap["vehicle"] = {"name": av.name if av else None, "reason": self.active_reason,
                           "names": [v.name for v in self.vehicles]}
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
            name, message = self.tr(e.name), self.tr.match(e.message)
            self._entries.add(time.time(), name, message, entity_id)
            data = {"name": name, "message": message, "domain": DOMAIN}
            if entity_id:
                data["entity_id"] = entity_id
            try:
                await self.hass.services.async_call("logbook", "log", data, blocking=False)
            except HomeAssistantError:  # Logbuch-Komponente nicht geladen
                _LOGGER.debug("Logbuch nicht verfügbar: %s", e.message)
        self._journal_store.async_delay_save(self._entries.to_dict, 30)

    @property
    def _ctl_cfg(self) -> CtlConfig:
        c, s = self.cfg, self.settings
        return CtlConfig(
            forecast_min_kwh=s["forecast_min_kwh"],
            plan=bool(c.get(CONF_PLAN, True)),
            base_soc=s["base_soc"],
            day_target_soc=s["day_target_soc"],
            house_kwh=self._house_kwh()[0],
            batt_kwh=float(c.get(CONF_BATT_KWH, DEFAULT_BATT_KWH)),
        )

    def _load_vehicles(self) -> list[Vehicle]:
        """Elektrische Fahrzeuge aus Drive Energy Doc (eine Pflegestelle); ohne dieses das eigene Fahrzeug."""
        out: list[Vehicle] = []
        for e in self.hass.config_entries.async_entries("drive_energy_doc"):
            o = {**e.data, **e.options}
            if o.get("kind") == "settings":
                continue
            lvl_el = o.get("level_entity_electric") if o.get("phev") else None
            if o.get("energy") != "electric" and not lvl_el:
                continue
            soc = lvl_el or o.get("level_entity")
            out.append(Vehicle(
                id=e.entry_id, name=str(o.get("name") or e.title), soc_entity=soc, image_entity=o.get("image_entity"),
                image_file=o.get("image_file"), plug_entity=o.get("plug_entity"), tracker_entity=o.get("tracker_entity"),
                image_prefix="/api/drive_energy_doc/vehicle_image"))
        if out:
            return out
        c = self.cfg
        if not c.get(CONF_CAR_SOC) and not c.get(CONF_CAR_NAME):
            return []
        st = self._state(c.get(CONF_CAR_SOC))
        guess = re.sub(r" (State of charge|Ladestand).*", "", str(st.attributes.get("friendly_name", ""))) if st else ""
        return [Vehicle(id="own", name=str(c.get(CONF_CAR_NAME) or guess or "Fahrzeug"), soc_entity=c.get(CONF_CAR_SOC),
                        image_entity=c.get(CONF_CAR_IMAGE), image_file=c.get(CONF_CAR_IMAGE_FILE))]

    def _vehicle(self, vid: str | None) -> Vehicle | None:
        return next((v for v in self.vehicles if v.id == vid), None)

    def _resolve_late(self, new_plug: bool) -> list[Entry]:
        """Zurückgehaltene Sitzungen zuordnen: das Auto, dessen Ladestand seit dem Anstecken gestiegen ist. Ereignis senden, sobald klar,
        spätestens nach LATE_TIMEOUT_S oder beim nächsten Anstecken (dann ohne Fahrzeug)."""
        out: list[Entry] = []
        if not self._late:
            return out
        soc = {v.id: self._number(v.soc_entity) for v in self.vehicles}
        keep = []
        for item in self._late:
            sess = item["session"]
            vid, _why = pick(self.vehicles, soc, item["start_soc"], {}, {}, None)
            v = self._vehicle(vid) if vid else None
            if v is not None:
                sess.vehicle = v.name
                out.append(Entry(SOURCE_SESSION, f"Fahrzeug nachträglich erkannt: {v.name} (Ladestand gestiegen)"))
            elif not new_plug and time.time() - item["ts"] < LATE_TIMEOUT_S:
                keep.append(item)
                continue
            self.hass.bus.async_fire(EVENT_SESSION_FINISHED, sess.summary())
        self._late = keep
        return out

    def _update_vehicle(self, connected: bool) -> None:
        """Fahrzeugliste auffrischen und erkennen, welches Auto an der Wallbox hängt."""
        self.vehicles = self._load_vehicles()
        soc = {v.id: self._number(v.soc_entity) for v in self.vehicles}
        if connected and not self._was_connected:
            self._start_soc = dict(soc)       # Stand beim Anstecken
            self.active_id = None
        elif not connected:
            self._start_soc = {}
            self.active_id = None
            if self._was_connected:
                self.vehicle_override = None     # Handauswahl gilt nur bis zum Abstecken
        self._was_connected = connected
        if not connected:
            self.active_reason = "nicht angesteckt"
            return
        for v in self.vehicles:
            self._start_soc.setdefault(v.id, soc[v.id])
        plugged = {v.id: is_plugged(s.state if (s := self._state(v.plug_entity)) else None) for v in self.vehicles}
        home = {v.id: (s.state == "home") if (s := self._state(v.tracker_entity)) and s.state not in _BAD else None
                for v in self.vehicles}
        override = next((v.id for v in self.vehicles if v.name == self.vehicle_override), None)
        vid, why = pick(self.vehicles, soc, self._start_soc, plugged, home, override)
        if vid is None and self.active_id and self._vehicle(self.active_id):
            return                              # bisherige Erkennung behalten, bis es etwas Besseres gibt
        self.active_id, self.active_reason = vid, why

    def _shown_vehicle(self) -> Vehicle:
        """Fahrzeug für Bild und Anzeige: erkanntes, sonst erstes, sonst leer."""
        return self._active_vehicle() or (self.vehicles[0] if self.vehicles else Vehicle("", ""))

    def _active_vehicle(self) -> Vehicle | None:
        """Erkanntes Fahrzeug; mit nur einem Fahrzeug immer dieses; sonst None (unbekannt)."""
        v = self._vehicle(self.active_id)
        if v is None and len(self.vehicles) == 1:
            return self.vehicles[0]
        return v

    def _car_soc_entity(self) -> str | None:
        v = self._active_vehicle()
        return v.soc_entity if v else None

    def _learn(self, sample: Sample) -> None:
        """Hausverbrauch (ohne Auto) aus PV, Netz, Akku und Ladeleistung lernen."""
        c = self.cfg
        now = time.time()
        last, self._learn_ts = self._learn_ts, now
        pv = self._number(c.get(CONF_PV_POWER), _POWER_FACTOR)
        grid = self._number(c.get(CONF_GRID_POWER), _POWER_FACTOR)
        batt = self._number(c.get(CONF_BATT_POWER), _POWER_FACTOR) if c.get(CONF_BATT_POWER) else 0.0
        if last is None or pv is None or grid is None or batt is None:
            return
        if c.get(CONF_GRID_POSITIVE, "import") == "export":
            grid = -grid
        if c.get(CONF_BATT_POWER) and c.get(CONF_BATT_POSITIVE, "discharge") == "charge":
            batt = -batt
        house = pv + grid + batt - (sample.power_w or 0.0)
        self.profile.add(dt_util.now(), house, now - last)

    def _house_kwh(self) -> tuple[float, str]:
        """(kWh bis Ende der Solarzeit, Quelle: gelernt | fest)."""
        if self.auto_values:
            learned = self.profile.remaining_kwh(dt_util.now(), self._solar_end()[0])
            if learned is not None:
                return learned, "gelernt"
        return float(self.settings["house_kwh"]), "fest"

    def _solar_end(self) -> tuple[float, str]:
        """(Ende der Solarzeit als Uhrzeit in h, Quelle: Sonne | fest): Sonnenuntergang minus 1 h."""
        if self.auto_values:
            sun = self._state("sun.sun")
            raw = sun.attributes.get("next_setting") if sun is not None else None
            ts = dt_util.parse_datetime(str(raw)) if raw else None
            if ts is not None:
                loc = dt_util.as_local(ts)
                return min(21.0, max(12.0, loc.hour + loc.minute / 60.0 - 1.0)), "Sonne"
        return float(self.settings["solar_end_hour"]), "fest"

    def _target_soc(self) -> float:
        return self.settings["target_soc"]

    async def async_set_setting(self, key: str, value: Any) -> None:
        """Von Einstell-Entitäten (Zahl, Zeit) aufgerufen."""
        self.settings[key] = value
        self.async_update_listeners()       # Entität sofort neu schreiben, nicht erst nach dem Durchlauf
        self.hass.async_create_task(self.async_refresh())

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
        end_h = self._solar_end()[0]
        inp = replace(
            inp,
            hours_left=max(end_h - (now_l.hour + now_l.minute / 60.0), 1.0),
            priority_busy=any((s := self._state(e)) is not None and s.state == "on"
                              for e in (c.get(CONF_PRIORITY_ENTITIES) or [])),
            window_amps=int(self.settings["window_amps"]),
            in_window=self.timed_on and self._in_window(now_l) and not self._car_full(),
        )
        forced = None
        if self.mode == "off":
            forced = (HOLD, "off", 0, "Modus Aus")
        elif self.mode == "direct":
            car = self._number(self._car_soc_entity())
            target = self._target_soc()
            if car is not None and car >= target:
                forced = (HOLD, "off", 0, f"Ziel {target:.0f}% erreicht | Auto: {car:.0f}%")
            else:
                a = int(self.direct_amps)
                forced = (CHARGE, "direkt", a, f"Direkt {a}A")
        elif self.mode == "timed":
            # Zeitplan: nur im Zeitfenster laden, aus dem Netz mit dem Fensterstrom
            if inp.in_window and inp.car_connected and not inp.p14a:
                forced = (CHARGE, "timed", inp.window_amps, f"Zeitfenster {inp.window_amps}A")
            else:
                forced = (HOLD, "timed_wait", 0, "außerhalb des Zeitfensters" if inp.car_connected
                          else "kein Fahrzeug")
        cfg_now = self._ctl_cfg
        decision, self._ctl_state = ctl_step(cfg_now, inp, self._ctl_state, forced)
        ref = self._number(c.get(CONF_REFERENCE_AMPS))
        return {
            "available": True,
            "decision": decision,
            "surplus_w": round(surplus_w(cfg_now, inp)),
            "reference_a": ref,
            "deviation_a": None if ref is None else decision.amps - ref,
            "wb_state": self._ctl_state.wb_state,
            "inputs": {"pv_w": pv, "grid_w": grid, "batt_w": batt, "batt_soc": soc,
                       "forecast_kwh": inp.forecast_kwh},
            "car_connected": inp.car_connected,
            "min_start_soc": min_start_soc(cfg_now, inp.forecast_kwh),
            "plan": self._plan_info(inp, soc, end_h),
            "sources": {
                "pv": c.get(CONF_PV_POWER), "grid": c.get(CONF_GRID_POWER), "batt": c.get(CONF_BATT_POWER),
                "soc": c.get(CONF_BATT_SOC), "car_soc": (self._active_vehicle() or (self.vehicles[0] if self.vehicles else None) or Vehicle("", "")).soc_entity,
                "limit": c.get(CONF_LIMIT_ENTITY), "power_switch": c.get(CONF_POWER_SWITCH),
                "car_image": self._shown_vehicle().image_entity, "car_image_file": self._shown_vehicle().image_file, "car_image_prefix": self._shown_vehicle().image_prefix,
                "vehicle": (self._active_vehicle().name if self._active_vehicle() else None),
                "vehicle_book": (av.id if (av := self._active_vehicle()) and av.id != "own" else None), "vehicles": [v.name for v in self.vehicles],
                "wb_status": c.get(CONF_CHARGER_STATUS),
                "grid_sign": -1 if c.get(CONF_GRID_POSITIVE, "import") == "export" else 1,
                "batt_sign": -1 if c.get(CONF_BATT_POSITIVE, "discharge") == "charge" else 1,
            },
        }

    def _plan_info(self, inp, soc: float, end_h: float) -> dict[str, Any]:
        """Zahlen für das Planungsdiagramm im Panel."""
        cc = self._ctl_cfg
        fc = inp.forecast_kwh
        return {
            "enabled": cc.plan, "soc": soc, "day_target": cc.day_target_soc, "base": cc.base_soc,
            "min_start": min_start_soc(cc, fc), "batt_target_w": round(batt_target_w(cc, inp)),
            "hours_left": round(inp.hours_left, 2), "end_hour": round(end_h, 2), "end_source": self._solar_end()[1],
            "forecast_kwh": fc, "house_kwh": round(cc.house_kwh, 2), "house_source": self._house_kwh()[1],
            "house_days": self.profile.days_known(dt_util.now()),
            "gain_kwh": None if fc is None else max(fc - cc.house_kwh, 0.0),
            "batt_kwh": cc.batt_kwh, "start_avail_w": cc.start_avail_w,
            "window_start": self.settings["window_start"] or None, "window_end": self.settings["window_end"] or None,
            "window_amps": inp.window_amps,
        }

    def _car_full(self) -> bool:
        car = self._number(self._car_soc_entity())
        return car is not None and car >= self._target_soc()

    def _in_window(self, now) -> bool:
        """Zeitfenster (auch über Mitternacht) aktiv? Ohne Start und Ende: nie."""
        try:
            a = dt_time.fromisoformat(self.settings["window_start"] or "")
            b = dt_time.fromisoformat(self.settings["window_end"] or "")
        except ValueError:
            return False
        t = now.time()
        return a <= t < b if a <= b else (t >= a or t < b)

    def _status_text(self, sample: Sample, snap: dict[str, Any]) -> str:
        """Verständlicher Satz zum aktuellen Stand (Sensor „Status“, Panel, Dashboard)."""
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
            car_paused=(sample.status or "").lower() == "suspendedev",
            car_connected=obs.get("car_connected", True) if ok else True,
            target_soc=self._target_soc(),
            car_soc=self._number(self._car_soc_entity()),
            car_range_km=self._number(self.cfg.get(CONF_CAR_RANGE)) if self.cfg.get(CONF_CAR_RANGE) else None,
            forecast_kwh=inp.get("forecast_kwh"),
            forecast_min_kwh=self._ctl_cfg.forecast_min_kwh,
            plan=self._ctl_cfg.plan,
            surplus_w=obs.get("surplus_w") if ok else None,
            start_avail_w=self._ctl_cfg.start_avail_w,
            min_start_soc=obs.get("min_start_soc") if ok else None,
            window_start=self.settings["window_start"] or None,
            window_end=self.settings["window_end"] or None,
        ), self.tr)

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

    @property
    def mode(self) -> str:
        """Wirksamer Modus aus den drei Schaltern: direct > solar > timed > off."""
        if self.direct_on:
            return "direct"
        if self.solar_on:
            return "solar"
        return "timed" if self.timed_on else "off"

    async def async_set_flag(self, name: str, value: bool) -> None:
        """Schalter Solar / Direkt / Zeitplan setzen (name: solar_on, direct_on, timed_on)."""
        if getattr(self, name) == value:
            return
        setattr(self, name, value)
        label = {"solar_on": "Solar", "direct_on": "Direkt", "timed_on": "Zeitplan"}[name]
        await self._async_log([Entry(SOURCE_CONTROL, f"{label}: {'an' if value else 'aus'} (wirkt: {MODE_NAMES.get(self.mode, self.mode)})")])
        self.async_update_listeners()
        await self.async_refresh()

    # ── Aktive Ladesteuerung ──
    @property
    def control_ready(self) -> bool:
        """Zum Regeln braucht es mindestens die Limit-Entität."""
        return bool(self.cfg.get(CONF_LIMIT_ENTITY))

    async def async_set_control(self, *, active: bool | None = None,
                                direct_amps: float | None = None) -> None:
        """Von den Bedien-Entitäten aufgerufen; schreibt eine Zeile ins Logbuch."""
        entries: list[Entry] = []
        if active is not None and active != self.control_active:
            self.control_active = active
            self._act_state = ActState()    # nach dem Einschalten alles frisch senden
            entries.append(Entry(SOURCE_CONTROL, "Ladesteuerung AKTIV: Limit und Start werden gesetzt"
                                 if active else "Ladesteuerung AUS: nur beobachten, es wird nichts mehr gesetzt"))
        if direct_amps is not None:
            self.direct_amps = float(direct_amps)
        self.async_update_listeners()       # Schalter/Zahl sofort aktualisieren
        await self._async_log(entries)
        self.hass.async_create_task(self.async_refresh())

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
        if not p_ok:
            return []        # Netzschalter nicht erreichbar: nichts raten
        if not c_ok:
            # Der Freigabeschalter der Wallbox ist bei ausgeschalteter Wallbox (OCPP offline) nicht
            # verfügbar. Das darf das Einschalten des Netzschalters nicht blockieren, sonst schaltet
            # sich die Wallbox nie von selbst ein. Ohne Istzustand wird kein Startbefehl gesendet.
            c_on = None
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
