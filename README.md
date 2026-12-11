# EV Home Charging

**English** · [Deutsch](#deutsch)

Home Assistant integration for a "virtual home fuel station": it evaluates any wallbox (tested design: OCPP via `lbbrhzn/ocpp`) and can optionally control solar surplus charging. No evcc, no sponsor token, no brand-specific entity names.

> **Status:** beta. The pure logic (`calc`, `tracker`, `controller`, `actuator`, `journal`, `entries`) is covered by pytest, and the integration runs in the author's Home Assistant with one wallbox (OCPP). Expect rough edges and report them as issues. **Active control is off by default.**

## Contents
1. [Features](#features)
2. [Installation](#installation)
3. [Configuration](#configuration)
4. [Entities](#entities)
5. [Rules](#rules)
6. [Logbook](#logbook)
7. [Panel](#panel)
8. [Several vehicles](#several-vehicles)
9. [Limits](#limits)
10. [Development](#development)

## Features
- **Measure (read-only):** session energy from the wallbox's total meter, charging power split into grid / battery / PV, mixed price, cost per session, session list, lifetime totals.
- **Control (optional):** surplus controller (port of a proven Node-RED flow) with modes *Off*, *Solar*, *Direct*. Sets the current limit, releases charging, switches an optional power switch. Starts in observe-only mode.
- **Logbook:** readable entries with reasons in the Home Assistant logbook plus an own store.
- **Panel:** own sidebar panel "Wallbox" with live data, mode buttons, sessions and logbook.
- **Languages:** the panel follows the language of the Home Assistant user (35 languages, English fallback); status text and logbook entries follow the system language. The configuration dialog is available in German and English.

## Installation
Manual: copy `custom_components/ev_home_charging` into your Home Assistant `config/custom_components/`, restart Home Assistant, then *Settings → Devices & services → Add integration → EV Home Charging*. Via HACS: add `https://github.com/AlphaLima/ha-ev-home-charging` as a custom repository (category *Integration*) and enable *Show beta versions*; the default HACS catalog does not list it yet.)

## Configuration
Everything is selected from existing entities. Nothing is bound to a brand. The same form is available later under *Configure*.

| Field | Required | Entity type | Meaning |
|---|---|---|---|
| Charger power | yes | sensor | Charging power. W or kW, the unit is read. |
| Charger meter | yes | sensor | Rising total energy counter of the wallbox, kWh or Wh. The session energy is the difference of this counter, **not** the OCPP session value (which spans several timed charges). |
| Connector status | no | sensor | Status text, e.g. OCPP `Charging`, `Finishing`. Ends a session immediately and tells the controller whether a car is plugged in. |
| End states | no | text | Comma list of status values that end a session. Default `available,unavailable,faulted,finishing`. |
| Grid power | yes | sensor | Power at the house connection. Sign selectable: `+ = import` or `+ = export`. |
| Battery power | no | sensor | Home battery power. Sign selectable: `+ = discharging` or `+ = charging`. Without a battery, 0 W is used. |
| PV power | no | sensor | PV production (display and controller). Needed by the controller. |
| Grid price | yes* | sensor or fixed | EUR/kWh (ct/kWh is converted). *Entity or fixed value.* |
| Feed-in price | yes* | sensor or fixed | EUR/kWh. Value of PV energy used for the car (opportunity cost). |
| Battery valuation | no | sensor or fixed | EUR/kWh for battery energy. Default: feed-in price. |
| Battery state of charge | no | sensor | %. **Enables the controller.** |
| Car connected states | no | text | Status values meaning "car plugged in". Default `preparing,charging,suspendedev,suspendedevse,finishing`. |
| §14a lock | no | binary_sensor | `on` = grid operator lock: wallbox off, limit 6 A. |
| Reference limit | no | sensor | Limit set by another system, for the comparison in the logbook. |
| PV forecast | no | sensor | Remaining PV yield today in kWh (e.g. Solcast). Used for the start gate and the status text. |
| Forecast plan | no | switch | On (default): base level / daily target / forecast rules below. Off: classic thresholds (PV ≥ 1500 W, forecast minimum, battery protection 50/55 %). |
| Battery base level | no | number | % (default 35). Below it only the battery charges. |
| Battery daily target | no | number | % (default 95) by the end of solar time. |
| Expected house use until evening | no | number | kWh (default 5). Subtracted from the forecast. |
| Usable battery capacity | no | number | kWh (default 10.24). |
| End of solar time | no | number | Hour of day (default 18). |
| Charge control active | no | switch | Off (default) = observe only. On = the integration sets current and start. Set here, not in the panel. |
| Car image | no | image / upload | Image entity or an uploaded picture (upload wins; resized and stored in `config/ev_home_charging/images`). Shown in the panel. Only shown in the form if Drive Energy Doc has no electric vehicle (otherwise its vehicles, names and images are used).|
| Time window start / end | no | time | Timed charging from the grid when solar delivers nothing (also over midnight). |
| Time window current | no | number | A (default 10). |
| Priority consumers | no | entities | binary_sensor / switch / input_boolean; while one is *on*, the car does not start (hot water, appliances). |
| Forecast minimum | no | number | kWh (default 8). Surplus charging only *starts* if the forecast remaining today is at least this. Unknown forecast never blocks. |
| **Current limit entity** | for control | number | Charging current in A (OCPP: *Maximum current*). Without it the integration never controls. |
| Charge release switch | no | switch | Releases charging (OCPP: *Charge control*). Used for the start command. |
| Wallbox power switch | no | switch | Optional mains switch of the wallbox (e.g. Shelly). Switched on/off on the controller's decision. |
| Car state of charge | no | sensor | % for mode *Direct* up to the target. |
| Target state of charge | no | number | % (default 80). |
| Minimum charging power | no | number | W, counts as "charging" (default 50). |
| Idle timeout | no | number | Minutes below that power until a session ends (default 30). |
| **Advanced: interval** | no | slider | Measurement and control interval in seconds, 2–300 (default 10). The controller's confirmations ("two identical steps in a row", startup cycles) count in ticks, so a longer interval makes it slower. |

## Entities
Device "EV Home Charging". Names and entity IDs follow the language Home Assistant was set to when the entities were created (names shown here are English).

| Entity | Type | Content |
|---|---|---|
| Charging power | sensor, W | Wallbox power |
| Charging power from grid / battery / PV | sensor, W | Live split |
| Mixed price | sensor, EUR/kWh | Price of the current tick |
| Session energy / cost / solar share / average price | sensor | Running session, otherwise the last one |
| Session | sensor, enum | `idle` / `charging`, attribute `session` |
| Sessions | sensor | Count, attribute `sessions` (last 20) |
| Total energy from PV / battery / grid | sensor, kWh | `total_increasing`, for the Energy dashboard |
| Last logbook entry / Logbook entries | sensor | Last text, attribute `entries` (last 30), and count |
| Controller current (observe only) | sensor, A | Decision of the controller, attributes with mode, reason, surplus |
| Controller mode, Calculated surplus, Controller deviation from reference | sensor | Controller details (disabled by default) |
| Status | sensor, text | Plain-language status with current values, e.g. *Charging from surplus with 10 A (PV 5200 W)*, *Waiting for solar surplus (PV 800 W, start from 1500 W)*, *Bridging clouds – battery supplies (battery 84 %)*. Attributes `mode`, `control_active`. |
| **Charge control active** | switch | **Off = observe only (default).** On = the integration sets limit and start. The start value comes from the setting in *Configure* (default off). |
| **Solar / Direct / Schedule** | 3 × switch | Independent switches. *Direct* wins over *Solar*, *Solar* over *Schedule*. All off = no charging. *Schedule* together with *Solar* only tops up from the grid what the sun does not deliver. |
| Direct charging current | number, A | 6–20, used in mode `direct` |

Event: `ev_home_charging_session_finished` after every session (id, start/end as Unix time, energy, shares, cost).

## Rules

### Session
- **Start:** charging power ≥ minimum charging power and the status is not an end state. Start meter = last meter value before the first charging tick.
- **End:** the status switches to an end state, **or** power stays below the minimum for the idle timeout (end time = last charging tick), **or** the meter value drops (reset).
- **Energy = meter difference.** The 10-second integration only provides the shares; shares and cost are scaled to the meter energy.
- Pauses shorter than the idle timeout (cloud, timed charging) do not split a session. Sessions below 0.01 kWh are dropped. Gaps longer than 3× the interval (minimum 60 s) are not integrated. An open session survives a restart.

### Split of the charging power (car as the last consumer)
```
grid    = min(P, import)
battery = min(P − grid, discharge)
PV      = P − grid − battery
```
If the grid or battery value is missing, the whole tick counts as *unknown*, is priced like grid power and reported separately. It never silently counts as PV.

### Price
`price = (grid·grid_price + battery·battery_valuation + PV·feed_in_price) / P`. PV costs the lost feed-in revenue. Negative prices are allowed. If a price entity drops out, the last known price is used.

### Surplus controller (mode *Solar*)
Surplus `S` = feed-in − grid draw + battery charging above the reserve − reserve shortfall − battery discharge above 200 W. Reserve = 20 % of PV power; the shortfall only applies while the battery is below 80 %.

| Rule | Value |
|---|---|
| Current range | 6–20 A, steps of 1 A |
| Dead band | ±500 W |
| Anti-flutter | a step only after two identical directions in a row |
| Start | PV ≥ 1500 W |
| Forecast gate | start only if the PV forecast remaining today ≥ minimum (default 8 kWh); a running charge is never stopped by it |
| Stop | PV < 500 W for 60 min (then a 5 min restart guard; skipped if battery ≥ 90 % and PV > 2250 W) |
| Startup | 2 ticks hold at 6 A before regulating |
| Battery protection | block below 50 %, release at 55 % |
| Bridge | below 6 A the battery may bridge down to 90 %; below that pause until 95 % |
| No car plugged in | no regulation, 6 A reserved |
| Wallbox state machine | `off` → `on` (charging) → `delay_off` (hold, 60 min) → `off`; 5 min guard after switching off |
| §14a lock | wallbox off, limit 6 A, never starts |

**Forecast plan** (default; switch *Forecast plan* off for the classic rules above):
- Surplus `S` = feed-in − grid draw + battery charging − battery target power − battery discharge above 1 kW. Battery target power = missing energy to the daily target ÷ remaining solar hours, at least 500 W. Car and battery charge in parallel.
- Minimum charge for the car start = max(base level, daily target − gain ÷ battery capacity); gain = forecast remaining today − expected house use. Without a forecast: 80 %.
- Start: `S` ≥ 2800 W for 5 min and battery ≥ minimum charge. Below the base level the car never starts and a running charge pauses.
- Clouds: if `S` is below 6 A the battery supports at 6 A; pause after 10 min. After a pause the start rule applies again.
- Priority consumers (entities *on*) block the start. Rank: house > battery base > priority consumers > car + battery > feed-in.
- Timed charging: with a time window set and the *Schedule* switch on, *Solar* charges from the grid at the window current when solar delivers nothing (car connected, car target not reached). Solar wins over the window.

### Modes
- **Off:** nothing is charged; goes through `delay_off` (60 min) to switched off.
- **Solar:** surplus controller as above.
- **Direct:** fixed current (*Direct charging current*) until the target state of charge is reached (if a car SoC entity is set). The §14a lock still wins.
- **Timed charging:** see the forecast plan above.

### Actuator (only when *Charge control active* is on)
| Command | Rule |
|---|---|
| Power switch | switched on/off only on an edge, from the real switch state |
| Current limit | sent on connection, on every change, repeated at most once a minute if the wallbox did not accept it, and once more a minute after connecting. 0 A = pause (the session stays open). |
| Start | if the car waits in `preparing` and the release switch is off: 5 attempts a minute apart, then every 10 minutes |
| Stuck profile | if the status stays `suspendedevse` for 60 s although the limit is ≥ 6 A, a logbook warning is written (clearing charging profiles is manufacturer-specific and not done) |
| Safety | measurements missing, switch unavailable, no current limit entity → nothing is set. A failed service call is logged and retried. There is **no** stop command. |

## Logbook
Entries go to the Home Assistant logbook (`logbook.log`, linked to the *Session* entity) and to an own store (last 500). Logged: session start/end with energy, duration, cost and shares; controller mode changes with reason and live values; current changes (at most every 5 min); wallbox off; measurements lost/restored; deviation from the reference system (≥ 2 A for 5 min); control switched on/off, mode changes, every command sent.

## Panel
Tabs: **Overview** (car card, mode tiles, time window and target settings), **Parameters** (plan values), **Charging plan** (battery SoC actual vs. plan with base level, minimum charge for the car start and daily target, estimated car start, forecast figures) and **Actual values** (PV, grid, battery, charging power, SoCs; 6/24/48 h from the recorder history).

The integration registers a sidebar panel **Wallbox** (live power and split, mode buttons, control switch with a confirmation, direct current ±1 A, controller, sessions, logbook). An example standard dashboard is in `dashboards/ev_home_charging.yaml`.

## Several vehicles
Several cars can charge at one wallbox. **Vehicles are maintained in one place only:** if [Drive Energy Doc](https://github.com/AlphaLima/ha-drive-energy-doc) is installed, its electric vehicles (name, level sensor, image, plug and location sensors) are used. Without it (or without an electric vehicle in it), the form shows the car fields and the single car from the form (*Name of the vehicle*, *Car level*, *Car image*) is used.

The charging car is detected automatically, in this order: manual choice (select *Vehicle*), the level that rose since plugging in (at least 1 point and clearly more than the others), exactly one vehicle plugged in (plug sensor), exactly one vehicle at home (tracker). With two or more vehicles and no signal the car is *unknown*; the car level for the target is then not available. The manual choice is reset to automatic when the car is unplugged. If no car could be identified when a session ends (two or more vehicles), the session is held back and assigned as soon as one car's level has risen since plugging in (at most 6 hours, or until the next plug-in); only then the event is sent and Drive Energy Doc books it. The vehicle is stored with every session, shown in the log and sent in the event `ev_home_charging_session_finished` (field `vehicle`).

## Limits
- Not tested in a real Home Assistant yet.
- Grid import is attributed to the car first, even if other loads run at the same time (documented convention).
- The forecast plan implements `docs/REGELN.md` in simplified form: no learned presence, support limited by the 10 min pause (no separate 30 min cap), no `estimate10` handling (use a cautious forecast sensor).
- No manufacturer-specific healing (profile clearing).

## Development
```
python -m pip install pytest
python -m pytest
```
Docs: `docs/KONZEPT.md` (concept), `docs/DED_SCHNITTSTELLE.md` (planned interface to Drive Energy Doc), `docs/REGELN.md` (rule draft).

---

<a id="deutsch"></a>
# EV Home Charging (Deutsch)

[English](#ev-home-charging) · **Deutsch**

Home-Assistant-Integration „virtuelle Heimtankstelle“: wertet jede Wallbox aus (Entwurf für OCPP über `lbbrhzn/ocpp`) und kann optional das Überschussladen regeln. Kein evcc, kein Sponsor-Token, keine markenfesten Entitätsnamen.

> **Stand:** Beta. Die reine Logik (`calc`, `tracker`, `controller`, `actuator`, `journal`, `entries`) ist mit pytest getestet, und die Integration läuft in der Home Assistant des Autors mit einer Wallbox (OCPP). Ecken und Kanten sind zu erwarten, bitte als Issue melden. **Die aktive Steuerung ist standardmäßig aus.**

## Funktionen
- **Messen (nur lesend):** Sitzungsenergie aus dem Wallbox-Zähler, Aufteilung der Ladeleistung in Netz / Akku / PV, Mischpreis, Kosten je Sitzung, Sitzungsliste, Summen.
- **Steuern (optional):** Überschussregler (Port eines bewährten Node-RED-Flows) mit den Modi *Aus*, *Solar*, *Direkt*. Setzt Ladestrom, gibt das Laden frei, schaltet einen optionalen Netzschalter. Startet im Nur-beobachten-Modus.
- **Logbuch:** lesbare Einträge mit Begründung im HA-Logbuch plus eigener Speicher.
- **Panel:** eigenes Seitenleisten-Panel „Wallbox“ mit Live-Daten, Modus-Tasten, Sitzungen und Logbuch.
- **Sprachen:** Das Panel folgt der Sprache des Home-Assistant-Benutzers (35 Sprachen, Rückfall Englisch); Statustext und Logbucheinträge folgen der Systemsprache. Der Konfigurationsdialog gibt es auf Deutsch und Englisch.

## Installation
Manuell: Ordner `custom_components/ev_home_charging` nach `config/custom_components/` kopieren, Home Assistant neu starten, dann *Einstellungen → Geräte & Dienste → Integration hinzufügen → EV Home Charging*. (Über HACS: `https://github.com/AlphaLima/ha-ev-home-charging` als benutzerdefiniertes Repository (Kategorie *Integration*) hinzufügen und *Beta-Versionen anzeigen* aktivieren; im HACS-Standardkatalog ist sie noch nicht.)

## Konfiguration
Alles wird aus vorhandenen Entitäten gewählt, nichts ist an eine Marke gebunden. Dasselbe Formular gibt es später unter *Konfigurieren*.

| Feld | Pflicht | Entitätstyp | Bedeutung |
|---|---|---|---|
| Ladeleistung | ja | sensor | Ladeleistung, W oder kW (Einheit wird gelesen). |
| Gesamtzähler | ja | sensor | Steigender Energiezähler der Wallbox, kWh oder Wh. Die Sitzungsenergie ist die Differenz dieses Zählers, **nicht** die OCPP-Sitzungsgröße (die mehrere Zeitladungen zusammenfasst). |
| Anschluss-Status | nein | sensor | Statustext, z. B. OCPP `Charging`, `Finishing`. Beendet Sitzungen sofort und sagt dem Regler, ob ein Auto steckt. |
| Status-Endwerte | nein | Text | Komma-Liste der Werte, die eine Sitzung beenden. Vorgabe `available,unavailable,faulted,finishing`. |
| Netzleistung | ja | sensor | Leistung am Hausanschluss. Vorzeichen wählbar: `+ = Bezug` oder `+ = Einspeisung`. |
| Akku-Leistung | nein | sensor | Leistung des Hausakkus. Vorzeichen wählbar: `+ = entlädt` oder `+ = lädt`. Ohne Akku gilt 0 W. |
| PV-Leistung | nein | sensor | PV-Erzeugung (Anzeige und Regler). Der Regler braucht sie. |
| Netzpreis | ja* | sensor oder fest | EUR/kWh (ct/kWh wird umgerechnet). *Entität oder fester Wert.* |
| Einspeisepreis | ja* | sensor oder fest | EUR/kWh. Wert der PV-Energie fürs Auto (entgangene Einspeisung). |
| Akku-Bewertung | nein | sensor oder fest | EUR/kWh für Akku-Energie. Vorgabe: Einspeisepreis. |
| Akku-Ladestand | nein | sensor | %. **Schaltet den Regler ein.** |
| Status „Auto angesteckt“ | nein | Text | Status-Werte, die „Auto steckt“ bedeuten. Vorgabe `preparing,charging,suspendedev,suspendedevse,finishing`. |
| §14a-Sperre | nein | binary_sensor | `on` = Sperre des Netzbetreibers: Wallbox aus, Limit 6 A. |
| Referenz-Limit | nein | sensor | Limit eines anderen Systems, für den Vergleich im Logbuch. |
| PV-Prognose | nein | sensor | Restertrag heute in kWh (z. B. Solcast). Dient der Startsperre und dem Status-Text. |
| Prognose-Plan | nein | Schalter | An (Vorgabe): Regeln mit Sockel / Tagesziel / Prognose (unten). Aus: klassische Schwellen (PV ≥ 1500 W, Prognose-Minimum, Akku-Schutz 50/55 %). |
| Akku-Sockel | nein | Zahl | % (Vorgabe 35). Darunter lädt nur der Akku. |
| Akku-Tagesziel | nein | Zahl | % (Vorgabe 95) bis Ende der Solarzeit. |
| Erwarteter Hausverbrauch bis Abend | nein | Zahl | kWh (Vorgabe 5). Wird von der Prognose abgezogen. Nur Rückfall: Mit dem Schalter *Werte automatisch ermitteln* (Vorgabe an) lernt die Integration den Verbrauch des Hauses ohne Auto je Stunde (Werktag/Wochenende, gleitendes Mittel) und nutzt den gelernten Wert, sobald jede Stunde bis zum Abend mindestens 2 Tage gesehen wurde. |
| Nutzbare Akku-Kapazität | nein | Zahl | kWh (Vorgabe 10,24). |
| Ende der Solarzeit | nein | Zahl | Uhrzeit, volle Stunde (Vorgabe 18). Rückfall: Mit *Werte automatisch ermitteln* gilt Sonnenuntergang (`sun.sun`) minus 1 h. |
| Ladesteuerung aktiv | nein | Schalter | Aus (Vorgabe) = nur beobachten. An = die Integration setzt Ladestrom und Start. Wird hier eingestellt, nicht im Panel. |
| Fahrzeugbild | nein | Bild / Upload | Bild-Entität oder hochgeladenes Bild (Upload hat Vorrang; wird verkleinert unter `config/ev_home_charging/images` gespeichert). Erscheint im Panel. Nur im Formular, wenn Drive Energy Doc kein Elektrofahrzeug hat (sonst gelten dessen Fahrzeuge und Bilder). |
| Zeitfenster Beginn / Ende | nein | Zeit | Zeitladen aus dem Netz, wenn Solar nichts liefert (auch über Mitternacht). |
| Ladestrom im Zeitfenster | nein | Zahl | A (Vorgabe 10). |
| Verbraucher mit Vorrang | nein | Entitäten | binary_sensor / switch / input_boolean; solange einer *an* ist, startet das Auto nicht (Warmwasser, Geräte). |
| Prognose-Minimum | nein | Zahl | kWh (Vorgabe 8). Das Überschussladen *startet* nur, wenn die Prognose für den Rest des Tages mindestens so viel meldet. Unbekannte Prognose sperrt nie. |
| **Ladestrom-Entität** | für Steuerung | number | Ladestrom in A (OCPP: *Maximum current*). Ohne sie steuert die Integration nie. |
| Freigabe-Schalter | nein | switch | Gibt das Laden frei (OCPP: *Charge control*). Dient dem Startbefehl. |
| Netzschalter der Wallbox | nein | switch | Optionaler Netzschalter (z. B. Shelly). Wird nach Entscheidung des Reglers ein- und ausgeschaltet. |
| Ladestand des Autos | nein | sensor | % für den Modus *Direkt* bis Ziel. Wie Name und Bild nur im Formular, wenn Drive Energy Doc kein Elektrofahrzeug hat (sonst gelten dessen Fahrzeuge). |
| Ziel-Ladestand | nein | Zahl | % (Vorgabe 80). |
| Mindest-Ladeleistung | nein | Zahl | W, ab hier gilt „lädt“ (Vorgabe 50). |
| Leerlauf-Timeout | nein | Zahl | Minuten unter dieser Leistung bis zum Sitzungsende (Vorgabe 30). |
| **Erweitert: Takt** | nein | Schieberegler | Takt von Messung und Regelung in Sekunden, 2–300 (Vorgabe 10). Die Bestätigungen des Reglers („zweimal gleiche Richtung“, Startup-Takte) zählen in Takten, ein längerer Takt macht ihn also langsamer. |

## Entitäten
Gerät „EV Home Charging“. Entity-IDs hängen von der Sprache ab.

| Entität | Typ | Inhalt |
|---|---|---|
| Ladeleistung | sensor, W | Wallbox-Leistung |
| Ladeleistung aus Netz / Akku / PV | sensor, W | Live-Aufteilung |
| Mischpreis | sensor, EUR/kWh | Preis des aktuellen Takts |
| Sitzung Energie / Kosten / Sonnenanteil / Ø-Preis | sensor | laufende Sitzung, sonst die letzte |
| Sitzung | sensor, enum | `idle` / `charging`, Attribut `session` |
| Sitzungen | sensor | Anzahl, Attribut `sessions` (letzte 20) |
| Energie aus PV / Akku / Netz gesamt | sensor, kWh | `total_increasing`, fürs Energie-Dashboard |
| Letzter Logbuch-Eintrag / Logbuch-Einträge | sensor | letzter Text, Attribut `entries` (letzte 30), und Anzahl |
| Regler-Strom (nur beobachten) | sensor, A | Entscheidung des Reglers, Attribute mit Modus, Begründung, Überschuss |
| Regler-Modus, Berechneter Überschuss, Regler-Abweichung | sensor | Reglerdetails (standardmäßig deaktiviert) |
| Status | sensor, Text | Verständlicher Status mit aktuellen Werten, z. B. *Lädt aus Überschuss mit 10 A (PV 5200 W)*, *Wartet auf Solarüberschuss (PV 800 W, Start ab 1500 W)*, *Überbrückt Wolken – Akku speist (Akku 84 %)*. Attribute `mode`, `control_active`. |
| **Ladesteuerung aktiv** | switch | **Aus = nur beobachten (Vorgabe).** Ein = die Integration setzt Limit und Start. Der Startwert kommt aus der Einstellung unter *Konfigurieren* (Vorgabe aus). |
| **Solar / Direkt / Zeitplan** | 3 × Schalter | Unabhängig schaltbar. *Direkt* hat Vorrang vor *Solar*, *Solar* vor *Zeitplan*. Alles aus = es wird nicht geladen. *Zeitplan* zusammen mit *Solar* lädt nur nach, was die Sonne nicht schafft. |
| Direkt-Ladestrom | number, A | 6–20, gilt im Modus `direct` |

Ereignis: `ev_home_charging_session_finished` nach jeder Sitzung (id, Start/Ende als Unixzeit, Energie, Anteile, Kosten).

## Regeln

### Sitzung
- **Start:** Ladeleistung ≥ Mindest-Ladeleistung und Status kein Endwert. Start-Zähler = letzter Zählerstand vor dem ersten Ladetakt.
- **Ende:** Status wechselt auf einen Endwert, **oder** die Leistung bleibt für das Leerlauf-Timeout unter dem Minimum (Endzeit = letzter Ladetakt), **oder** der Zählerstand fällt (Reset).
- **Energie = Zählerdifferenz.** Die Integration über die Takte liefert nur die Anteile; Anteile und Kosten werden auf die Zählerenergie skaliert.
- Pausen kürzer als das Leerlauf-Timeout (Wolke, Zeitladung) teilen die Sitzung nicht. Sitzungen unter 0,01 kWh werden verworfen. Lücken über dem Dreifachen des Takts (mindestens 60 s) werden nicht integriert. Eine offene Sitzung übersteht einen Neustart.

### Aufteilung der Ladeleistung (Auto als letzter Verbraucher)
```
Netz  = min(P, Bezug)
Akku  = min(P − Netz, Entladung)
PV    = P − Netz − Akku
```
Fehlt der Netz- oder Akku-Wert, gilt der ganze Takt als *unbekannt*, wird wie Netz bepreist und getrennt ausgewiesen. Er zählt nie still als PV.

### Preis
`Preis = (Netz·Netzpreis + Akku·Akku-Bewertung + PV·Einspeisepreis) / P`. PV kostet die entgangene Einspeisevergütung. Negative Preise sind erlaubt. Fällt eine Preis-Entität aus, gilt der letzte bekannte Preis.

### Überschussregler (Modus *Solar*)
Überschuss `S` = Einspeisung − Netzbezug + Akku-Mehrladung über der Reserve − Reservedefizit − Akku-Entladung über 200 W. Reserve = 20 % der PV-Leistung; das Defizit zählt nur, solange der Akku unter 80 % liegt.

| Regel | Wert |
|---|---|
| Strombereich | 6–20 A, Schritte von 1 A |
| Totband | ±500 W |
| Anti-Flattern | ein Schritt erst nach zweimal gleicher Richtung hintereinander |
| Start | PV ≥ 1500 W |
| Prognose-Sperre | Start nur, wenn die PV-Prognose für den Rest des Tages ≥ Minimum (Vorgabe 8 kWh); ein laufendes Laden stoppt sie nie |
| Stopp | PV < 500 W für 60 min (danach 5 min Wiedereinschaltsperre; entfällt bei Akku ≥ 90 % und PV > 2250 W) |
| Startup | 2 Takte bei 6 A halten, dann regeln |
| Akku-Schutz | sperren unter 50 %, freigeben ab 55 % |
| Bridge | unter 6 A darf der Akku bis 90 % überbrücken; darunter Pause bis 95 % |
| Kein Auto angesteckt | keine Regelung, 6 A vorgemerkt |
| Zustandsautomat Wallbox | `off` → `on` (lädt) → `delay_off` (halten, 60 min) → `off`; 5 min Sperre nach dem Ausschalten |
| §14a-Sperre | Wallbox aus, Limit 6 A, startet nie |

**Prognose-Plan** (Vorgabe; Schalter *Prognose-Plan* aus = klassische Regeln oben):
- Überschuss `S` = Einspeisung − Netzbezug + Akku-Ladung − Akku-Sollleistung − Akku-Entladung über 1 kW. Akku-Sollleistung = fehlende Energie bis Tagesziel ÷ verbleibende Solarstunden, mindestens 500 W. Auto und Akku laden parallel.
- Mindestladung für den Autostart = max(Sockel, Tagesziel − Zuwachs ÷ Akku-Kapazität); Zuwachs = Prognose Rest heute − erwarteter Hausverbrauch. Ohne Prognose: 80 %.
- Start: `S` ≥ 2800 W für 5 min und Akku ≥ Mindestladung. Unter dem Sockel startet das Auto nie, ein laufendes Laden pausiert.
- Wolken: liegt `S` unter 6 A, stützt der Akku mit 6 A; nach 10 min Pause. Nach einer Pause gilt wieder die Startregel.
- Verbraucher mit Vorrang (Entität *an*) sperren den Start. Rangfolge: Haus > Akku-Sockel > Vorrang-Verbraucher > Auto + Akku > Einspeisung.
- Zeitladen: mit gesetztem Zeitfenster lädt der Modus *Solar* aus dem Netz mit dem Fensterstrom, wenn Solar nichts liefert (Auto angesteckt, Auto-Ziel nicht erreicht). Solar geht vor dem Fenster.

### Modi
- **Aus:** es wird nicht geladen; geht über `delay_off` (60 min) auf ausgeschaltet.
- **Solar:** Überschussregler wie oben.
- **Direkt:** fester Strom (*Direkt-Ladestrom*) bis zum Ziel-Ladestand (wenn eine Auto-SoC-Entität gesetzt ist). Die §14a-Sperre geht vor.
- **Zeitladen:** siehe Prognose-Plan oben.

### Stellglied (nur bei eingeschalteter *Ladesteuerung aktiv*)
| Befehl | Regel |
|---|---|
| Netzschalter | nur bei Flanke ein/aus, aus dem echten Schalterzustand |
| Ladestrom | beim Verbinden, bei jeder Änderung, höchstens 1×/min wiederholt, wenn die Wallbox ihn nicht übernommen hat, und einmal eine Minute nach dem Verbinden. 0 A = pausieren (Sitzung bleibt offen). |
| Start | wartet das Auto in `preparing` und ist der Freigabe-Schalter aus: 5 Versuche im Minutentakt, danach alle 10 min |
| Hängendes Profil | bleibt der Status 60 s in `suspendedevse`, obwohl das Limit ≥ 6 A ist, steht eine Warnung im Logbuch (Ladeprofile löschen ist herstellerspezifisch und wird nicht gemacht) |
| Sicherheit | fehlende Messwerte, nicht erreichbarer Schalter, keine Ladestrom-Entität → es wird nichts gesetzt. Ein fehlgeschlagener Dienstaufruf wird protokolliert und neu versucht. Es gibt **keinen** Stopbefehl. |

## Logbuch
Einträge gehen ins HA-Logbuch (`logbook.log`, verknüpft mit der Entität „Sitzung“) und in einen eigenen Speicher (letzte 500). Protokolliert werden: Sitzungsstart/-ende mit Energie, Dauer, Kosten und Anteilen; Moduswechsel des Reglers mit Begründung und Messwerten; Stromänderungen (höchstens alle 5 min); Wallbox aus; Messwerte weg/wieder da; Abweichung zum Referenzsystem (≥ 2 A über 5 min); Steuerung ein/aus, Moduswechsel und jeder gesendete Befehl.

## Panel
Reiter: **Übersicht** (Auto-Karte, Modus-Kacheln, Zeitfenster und Ziel einstellbar), **Parameter** (Plan-Werte), **Ladeplanung** (Akku-Ladestand Ist gegen Plan mit Sockel, Mindestladung für den Autostart und Tagesziel, geschätzter Autostart, Prognosewerte) und **Ist-Werte** (PV, Netz, Akku, Ladeleistung, Ladestände; 6/24/48 h aus der Historie).

Die Integration registriert ein Seitenleisten-Panel **Wallbox** (Live-Leistung und Aufteilung, Modus-Tasten, Steuer-Schalter mit Rückfrage, Direktstrom ±1 A, Regler, Sitzungen, Logbuch). Ein Beispiel mit Standardkarten liegt in `dashboards/ev_home_charging.yaml`.

## Mehrere Fahrzeuge
An einer Wallbox können mehrere Autos laden. **Die Fahrzeuge pflegst du nur an einer Stelle:** Ist [Drive Energy Doc](https://github.com/AlphaLima/ha-drive-energy-doc) installiert, werden dessen Elektrofahrzeuge verwendet (Name, Ladestand, Bild, Stecker- und Standort-Sensor). Ohne dieses (oder ohne Elektrofahrzeug darin) zeigt das Formular die Auto-Felder, und es gilt das eine Auto aus dem Formular (*Name des Fahrzeugs*, *Ladestand des Autos*, *Fahrzeugbild*).

Das ladende Auto wird automatisch erkannt, in dieser Reihenfolge: Handauswahl (Auswahl *Fahrzeug*), der seit dem Anstecken gestiegene Ladestand (mindestens 1 Punkt und deutlich mehr als bei den anderen), genau ein Fahrzeug angesteckt (Stecker-Sensor), genau ein Fahrzeug zuhause (Tracker). Bei zwei oder mehr Fahrzeugen ohne Signal ist das Auto *unbekannt*, dann fehlt der Ladestand für das Ziel. Die Handauswahl springt beim Abstecken auf Automatisch zurück. Ist beim Ende einer Sitzung kein Auto erkannt (zwei oder mehr Fahrzeuge), wird die Sitzung zurückgehalten und zugeordnet, sobald der Ladestand eines Autos seit dem Anstecken gestiegen ist (höchstens 6 Stunden oder bis zum nächsten Anstecken); erst dann wird das Ereignis gesendet und Drive Energy Doc bucht. Das Fahrzeug wird bei jeder Sitzung gespeichert, im Logbuch gezeigt und im Ereignis `ev_home_charging_session_finished` (Feld `vehicle`) mitgeschickt.

## Grenzen
- Noch nicht in einer echten Home Assistant getestet.
- Netzbezug wird zuerst dem Auto zugerechnet, auch wenn gleichzeitig andere Verbraucher laufen (dokumentierte Konvention).
- Der Prognose-Plan setzt `docs/REGELN.md` vereinfacht um: keine gelernte Anwesenheit, Stützung nur über die 10-min-Pause begrenzt (keine eigene 30-min-Grenze), kein `estimate10` (nimm einen vorsichtigen Prognose-Sensor).
- Keine herstellerspezifische Selbstheilung (Profile löschen).

## Entwicklung
```
python -m pip install pytest
python -m pytest
```
Doku: `docs/KONZEPT.md` (Konzept), `docs/DED_SCHNITTSTELLE.md` (geplante Schnittstelle zu Drive Energy Doc), `docs/REGELN.md` (Regelwerk-Entwurf).
