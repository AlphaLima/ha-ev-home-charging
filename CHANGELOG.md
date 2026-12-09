# Changelog

All notable changes to EV Home Charging are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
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
- Class names broken by the rename (`class EV Home ChargingCoordinator` and similar) were invalid Python and would have prevented the integration from loading. They are now `EvHomeCharging…`.

## [0.1.0] - 2026-12-05 (not released)

### Added
- Stage 1, read-only: session energy from the wallbox's total meter, charging power split per tick into grid / battery / PV (grid first, then battery discharge, rest is PV), mixed price per kWh, cost per session, session list.
- Freely selectable entities for charger power, meter, status, grid, battery, PV and prices; configurable sign conventions; kW/Wh/ct conversion.
- Sensors: charging power and split, mixed price, session energy/cost/sun share/average price, session state and list, lifetime energy from PV/battery/grid.
- Event `ev_home_charging_session_finished` after each session (basis for handing receipts to Drive Energy Doc).
- Stage 3 groundwork: surplus controller ported from the Node-RED flow, observe-only, never switches anything.
- Icon, concept document, Drive Energy Doc interface draft, controller rules draft, tests for split, price, tracker and controller.
