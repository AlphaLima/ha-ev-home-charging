# Changelog

All notable changes to EV Home Charging are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## Unreleased

### Added
- Optional setting *Car range (km)*: the status line shows the range after the state of charge, e.g. "Auto 43 % → Ziel 50 % · Reichweite 124 km".
- Status says "Auto pausiert die Ladung" when the wallbox reports `SuspendedEV` (the car ended charging itself).
- Live value in the ring centre while dragging the target.

### Changed
- Target level moves in steps of 5 % (ring, +/- buttons and the number entity), matching the car's own limit.
- Changing a setting or mode refreshes the status line immediately (no 10 s debounce).

### Fixed
- The wallbox switch was never turned on when the charge-enable switch was unavailable while the wallbox was off (OCPP offline), so charging never started by itself.

## 0.1.0 (2026-12-11)

First stable release: everything from 0.1.0b1 (below) plus the following.

### Added
- Panel in 35 languages (same mechanism as Drive Energy Doc: `www/i18n/<language>.json`, key = German text). Status text and logbook entries follow the Home Assistant system language.
- Price option *Battery valuation: offset to the feed-in price* (`battery_price_offset`, default 0): without a battery price entity or fixed value, battery energy is valued at feed-in price plus offset (e.g. −0.01 €/kWh for wear).
- The target level can be set on the ring in the panel (drag or tap).

### Fixed
- Changing the target level, current or switches felt slow: the entity now writes its state immediately instead of after the next controller cycle, and the panel keeps a just-set value until Home Assistant confirms it.

## 0.1.0b1 (2026-12-11)

First beta. The pure logic is covered by tests and the integration runs in the author's Home Assistant (one OCPP wallbox).

### Changed
- The charge mode select is replaced by three independent switches *Solar*, *Direct*, *Schedule* (Direct > Solar > Schedule). Schedule with Solar tops up in the time window. The panel renders only when something changed and no longer loses clicks.

### Added
- Several vehicles at one wallbox: vehicles come from Drive Energy Doc (single place to maintain them); the charging car is detected from the rising level, plug sensor or location, or chosen by hand (select *Vehicle*). The vehicle is stored with each session and the finished-session event. The manual choice resets on unplugging; sessions without a detected car wait up to 6 h for a rising level before the event is sent.
- Car image can be uploaded in the configuration (like in Drive Energy Doc); an uploaded picture wins over the image entity.
- Switch *Determine values automatically*: the expected house consumption until evening is learned per hour (weekday/weekend, without the car) from PV, grid, battery and charge power; the end of the solar time follows sunset minus 1 h. The fixed values stay as fallback.
- Panel redesigned and mobile friendly: ring gauge, one plain-language status sentence, large mode tiles, menu button on phones; tabs *Today*, *Plan*, *History* (charts), *Log* (sessions, logbook, controller details) and *Settings*.
- Forecast plan (default on, `docs/REGELN.md`): battery base level, daily target, forecast-based minimum charge for the car start, battery target power (car and battery charge in parallel), 5 min start and 10 min pause timers, battery support during clouds.
- Timed charging: optional time window (also over midnight) and current; mode *Solar* charges from the grid when solar delivers nothing.
- Priority consumers: while one of the chosen entities is on, the car does not start.
- Release workflow, HACS and hassfest validation; `hacs.json` uses a zip release, so HACS shows the install counter once a release exists.
- PV forecast: new config fields *PV forecast* (remaining yield today, kWh) and *Forecast minimum* (default 8 kWh). Surplus charging only starts when enough PV is expected today; the status shows e.g. *Lädt erst, wenn heute genug PV zu erwarten ist (Prognose Rest 3,2 kWh, nötig 8 kWh)*. An unknown forecast never blocks, a running charge is never stopped by it.
- Plain-language status sensor *Status* with current values (PV, battery %, amps), shown as a banner in the panel and in the example dashboard. Covers observe-only, off, no car, §14a lock, waiting for surplus, charging from surplus, bridging clouds, waiting for a fuller battery, direct charging and target reached.
- **Active charging control (optional, off by default):** switch *Charge control active*, select *Charge mode* (Off / Solar / Direct), number *Direct charging current*. New `actuator.py` (port of the Node-RED output block): sets the current limit, start command, optional power switch; warns about a stuck charging profile; never sends a stop command. Nothing is set when measurements or switches are unavailable or no current-limit entity is configured. Control always starts off after a Home Assistant restart.
- New config fields: current limit entity, charge release switch, wallbox power switch, car state of charge, target state of charge.
- **Advanced option:** measurement/control interval (slider, 2–300 s, default 10).
- **Own sidebar panel "Wallbox"** registered by the integration (live power and split, mode buttons, control switch with confirmation, sessions, logbook).
- Bilingual README (English/German) documenting all rules, entities and configuration.
- Built-in logbook, German entries with reasons. Entries go to the Home Assistant logbook (`logbook.log`, linked to the *Session* entity) and to a separate store (last 500 entries) that outlives the recorder purge.
  - Charging session started / finished (energy, duration, cost, average price, sun/battery/grid shares, end reason, note when the split was unknown).
  - Surplus controller (observe-only): mode changes with reason and live values, current changes (at most every 5 minutes), wallbox off, measurements lost/restored, deviation from the reference system (2 A or more for 5 minutes).
- Sensors *Last logbook entry* (attribute `entries` with the latest 30) and *Logbook entries* (count).
- `journal.py`: pure, tested logic that decides what is logged.
- "Logbook (72 h)" tab in the example dashboard.

### Fixed
- Direct mode did not run without a battery state-of-charge entity; it now works without it (only the surplus mode needs it).
- Class names broken by the rename (`class EV Home ChargingCoordinator` and similar) were invalid Python and would have prevented the integration from loading. They are now `EvHomeCharging…`.

## [0.1.0] - 2026-12-05 (not released)

### Added
- Stage 1, read-only: session energy from the wallbox's total meter, charging power split per tick into grid / battery / PV (grid first, then battery discharge, rest is PV), mixed price per kWh, cost per session, session list.
- Freely selectable entities for charger power, meter, status, grid, battery, PV and prices; configurable sign conventions; kW/Wh/ct conversion.
- Sensors: charging power and split, mixed price, session energy/cost/sun share/average price, session state and list, lifetime energy from PV/battery/grid.
- Event `ev_home_charging_session_finished` after each session (basis for handing receipts to Drive Energy Doc).
- Stage 3 groundwork: surplus controller ported from the Node-RED flow, observe-only, never switches anything.
- Icon, concept document, Drive Energy Doc interface draft, controller rules draft, tests for split, price, tracker and controller.
