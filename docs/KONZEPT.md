# EV Home Charging – virtuelle Heimtankstelle (Konzept und Entwurf)

Stand 24.11.2026 · Status: Entwurf, Stufe 1 als Gerüst, nichts veröffentlicht, nichts in der Live-HA installiert.

## 1. Ziel und Abgrenzung

Eine Home-Assistant-Integration, die eine Wallbox herstellerneutral auswertet: Wie viel wurde geladen, woher kam die Energie (Netz, Akku, PV) und was hat die Ladung gekostet. Sie braucht weder evcc noch einen Sponsor-Token.

- Eigenständig, unabhängig von Drive Energy Doc (DED). Die Integration kennt kein Fahrzeug.
- Name: **EV Home Charging** (Domain `ev_home_charging`). Der Name ist ein Arbeitstitel.
- Die Wallbox kommt als normale HA-Entitäten herein (z. B. aus lbbrhzn/ocpp). EV Home Charging spricht selbst kein OCPP, solange es nur liest.

| Stufe | Inhalt | Status |
|---|---|---|
| 1 | Messen und Live-Daten (nur lesend) | Gerüst + Tests fertig |
| 2 | Beleg an DED nach jeder Sitzung | Schnittstelle beschrieben, Event kommt schon |
| 3 | Überschussladen regeln | nur Konzept, bewusst später |

## 2. Architektur

```
 HA-Entitäten (frei gewählt)           custom_components/ev_home_charging/
 ┌────────────────────────┐   10 s    ┌──────────────────────────────┐
 │ Wallbox: Leistung,     │──────────▶│ coordinator.py               │
 │ Zähler, Status         │           │  liest, normiert Einheiten   │
 │ Netz-, Akku-, PV-Leistung│          │  und Vorzeichen              │
 │ Preise (Entität/fest)  │           └──────────────┬───────────────┘
 └────────────────────────┘                          │ Sample
                                       ┌─────────────▼───────────────┐
                                       │ tracker.py (rein, getestet) │
                                       │  Sitzungen, Integration     │
                                       │ calc.py   (rein, getestet)  │
                                       │  Aufteilung, Mischpreis     │
                                       └─────────────┬───────────────┘
                          sensor.py ◀── Snapshot ────┤── Store (.storage)
                          Event ev_home_charging_session_finished (→ Stufe 2)
```

Die Rechenlogik (`calc.py`, `tracker.py`) importiert nichts aus Home Assistant und ist mit pytest ohne HA testbar. Alles andere ist dünne HA-Hülle. Abfrage per Takt (10 s) wie der bewährte Node-RED-Tracker, keine Ereignis-Abos: einfacher und gleichmäßige Integration.

## 3. Konfigurationsfluss

Ein Formular bei der Einrichtung, dasselbe als Optionen (Änderung lädt die Integration neu). Nichts ist an Marken gebunden.

| Feld | Pflicht | Hinweis |
|---|---|---|
| Ladeleistung | ja | W oder kW, Einheit wird gelesen |
| Gesamtzähler der Wallbox | ja | steigend, kWh oder Wh |
| Anschluss-Status | nein | z. B. OCPP `Charging`, `Finishing`; beendet Sitzungen sofort |
| Status-Endwerte | nein | Vorgabe `available,unavailable,faulted,finishing` |
| Netzleistung | ja | Vorzeichen wählbar: `+ = Bezug` oder `+ = Einspeisung` |
| Akku-Leistung | nein | Vorzeichen wählbar: `+ = entlädt` oder `+ = lädt`; ohne Akku zählt 0 W |
| PV-Leistung | nein | nur Anzeige |
| Netzpreis | ja | Entität (EUR/kWh oder ct/kWh) **oder** fester Wert |
| Einspeisepreis | ja | wie oben |
| Akku-Bewertung | nein | Entität oder fester Wert; ohne Angabe gleich Einspeisepreis |
| Mindest-Ladeleistung | nein | Vorgabe 50 W |
| Leerlauf-Timeout | nein | Vorgabe 30 min |

Autor-Beispiel (nur zur Orientierung, nirgends fest verdrahtet): Leistung `sensor.vestel_power_active_import`, Zähler `sensor.vestel_energy_active_import_register`, Status `sensor.vestel_status_connector`, Netz `sensor.scb_grid_power` (+ = Bezug), Akku `sensor.scb_battery_power` (+ = Entladen).

## 4. Berechnung

### 4.1 Aufteilung je Takt (Auto als letzter Verbraucher)

Normierung: `Bezug = max(±Netz, 0)`, `Entladung = max(±Akku, 0)`. Mit Ladeleistung `P`:

```
netz = min(P, Bezug)
akku = min(P − netz, Entladung)
pv   = P − netz − akku
```

Das ist die Logik des Node-RED-Session-Trackers (`ev_charging_log_v5_ocpp.json`), nur mit frei wählbaren Quellen. Fehlt Netz- oder Akku-Messwert (Entität ausgefallen), gilt die ganze Leistung des Takts als *unbekannt*, wird wie Netz bepreist und getrennt ausgewiesen. Sie fließt nie still als PV ein. Ohne konfigurierten Akku ist die Entladung 0 W.

Grenze der Methode: Der Netzbezug am Hausanschluss enthält auch andere Verbraucher. Wer gleichzeitig Backofen und Auto betreibt, schreibt den Bezug zuerst dem Auto zu, das ist eine bewusst vereinfachende Konvention (siehe Risiken).

### 4.2 Mischpreis

```
preis = (netz·Netzpreis + akku·AkkuPreis + pv·Einspeisepreis) / P      [EUR/kWh]
```

PV kostet den entgangenen Einspeisepreis (Opportunitätskosten), Netz den Bezugspreis, Akku-Energie die konfigurierte Akku-Bewertung (Vorgabe: Einspeisepreis, da der Akku aus PV gefüllt wurde). Negative Preise bleiben erlaubt. Fällt eine Preis-Entität kurz aus, gilt der letzte bekannte Preis weiter.

### 4.3 Sitzung

- Start: Ladeleistung ≥ Schwelle und Status kein Endzustand. Start-Zähler = letzter Zählerstand vor dem ersten Ladetakt.
- Ende: Status wechselt auf einen Endwert (sofort), oder Leerlauf-Timeout (Ende rückdatiert auf den letzten Ladetakt), oder Zähler fällt (Reset).
- **Sitzungsenergie = Zählerdifferenz** des steigenden Gesamtzählers, nicht die OCPP-Sitzungsgröße. Das umgeht `sensor.vestel_energy_session`, die mehrere Zeitladungen zusammenfasst.
- Die 10-s-Integration liefert nur die Anteile. Anteile und Kosten werden auf die genauere Zählerenergie skaliert.
- Pausen kürzer als das Leerlauf-Timeout (Solarwolke, Zeitladepause) teilen die Sitzung nicht.
- Takte mit Lücken über 60 s (HA hängt) werden höchstens mit 60 s integriert. Nach einem HA-Neustart wird die offene Sitzung aus dem Speicher fortgesetzt.
- Sitzungen unter 0,01 kWh werden verworfen.
- **Sonnenanteil** = PV-Energie / Gesamtenergie. Akku-Anteil steht getrennt (`sun_share_incl_battery` zählt ihn dazu).

## 5. Entitäten (Gerät „EV Home Charging“)

| Entität | Einheit | Inhalt |
|---|---|---|
| Ladeleistung | W | Wallbox-Leistung |
| Ladeleistung aus Netz / Akku / PV | W | Live-Aufteilung |
| Mischpreis | EUR/kWh | Preis des aktuellen Takts |
| Sitzung Energie / Kosten / Sonnenanteil / Ø-Preis | kWh, EUR, %, EUR/kWh | laufende Sitzung, sonst die letzte |
| Sitzung | enum `idle`/`charging` | Attribut `session` mit allen Feldern |
| Sitzungen | Anzahl | Attribut `sessions` mit den letzten 20 |
| Energie aus PV / Akku / Netz gesamt | kWh, total_increasing | für das Energie-Dashboard |

Event `ev_home_charging_session_finished` mit dem Sitzungs-Dictionary nach jedem Sitzungsende. Persistenz über `.storage/ev_home_charging.<entry_id>` (alle 60 s und bei Sitzungsende), höchstens 200 Sitzungen.

## Logbuch

Die Integration führt das Logbuch selbst, ohne Zusatzintegration: Einträge gehen ins HA-Logbuch (Dienst `logbook.log`, verknüpft mit der Entität „Sitzung“, Dashboard-Karte `logbook` mit 72 h im Dashboard-Beispiel) und zusätzlich in einen eigenen Speicher. Texte stehen deutsch und mit Begründung da, nach dem Muster der Steuerungs-Einträge im Haus („WW-Ladung gestartet: … Speicher 32,5 °C …“):

- **Sitzung gestartet:** Leistung, Zählerstand.
- **Sitzung beendet:** kWh, Dauer, Kosten, Ø-Preis, Anteile Sonne/Akku/Netz, Endgrund, Hinweis bei unbekannter Aufteilung.
- **Überschussregler (nur beobachtet):** Modus-Wechsel mit Begründung und Messwerten (PV, Netz, Akku-SoC), Stromänderungen höchstens alle 5 min, Wallbox-AUS, Ausfall und Rückkehr der Messwerte, Abweichung zur Referenz (Node-RED) ab 2 A über 5 min.

Nicht jeder 10-s-Takt wird protokolliert, nur Wechsel. Die Texte erzeugt `journal.py` (rein, getestet); der Koordinator schreibt sie. Der eigene Speicher (letzte 500 Einträge, `entries.py`) lebt unabhängig vom Recorder. Sensoren: „Letzter Logbuch-Eintrag“ (Attribut `entries` mit den letzten 30) und „Logbuch-Einträge“.

## 6. Panel / Dashboard

Gerüst: ein Dashboard aus Standardkarten (`dashboards/ev_home_charging.yaml`) mit Live-Leistung, Aufteilung, Mischpreis, laufender Sitzung und Sitzungsliste. Ein eigenes Panel als Frontend-Modul (Sitzungstabelle mit Sortierung, Balken Netz/Akku/PV) ist der nächste Ausbau von Stufe 1, nach der ersten Live-Beobachtung.

## 7. Stufe 2: Übergabe an DED

Siehe `DED_SCHNITTSTELLE.md`. EV Home Charging schickt nach jeder Sitzung einen Beleg der Station „Zuhause“, DED ordnet ihn dem Auto zu.

## 8. Stufe 3: Überschussladen (später, riskant)

Port des Node-RED-Blocks „③b Solar-Überschuss“ (`wallbox_flow_v6_ocpp.json`), dessen Kern:

- Überschuss = (Einspeisung − Bezug) + Akku-Mehrladung über 20 % PV-Reserve − Reservedefizit (Akku < 80 %) − Akku-Entladung über 200 W
- Totband ±500 W, Schritt ±1 A, nur wenn die Richtung zweimal hintereinander gleich ist, 6–20 A
- Akku-Schutz mit Hysterese (sperren < 50 %, freigeben ≥ 55 %), Bridge-Pause (Akku zwischen 90 % und 95 %), PV-Ein ab 1500 W, PV-Aus-Timer 60 min, Wiedereinschaltsperre 5 min, Startup-Zyklen

Vorgehen: erst ein reiner Berechner `controller.py` (ohne HA, mit Tests aus den Node-RED-Regeln), danach **Nur-beobachten-Modus**: EV Home Charging zeigt als Sensor, welchen Strom es setzen würde, und vergleicht mit dem, was Node-RED tatsächlich sendet. Aktives Setzen (`number`-Entität für das Limit, Start/Stopp per OCPP-Dienst der Integration) erst nach längerer Übereinstimmung und nur auf ausdrücklichen Wunsch. Node-RED bleibt Rückfallebene. Die Vestel-Eigenheiten (Limits nach `clear_profile` ignoriert, SuspendedEVSE bei altem 0-A-Profil, falsche Uhrzeit nach Neustart) gehören in den Controller als Schutzregeln, nicht in die Messung.

## 9. Risiken

| Risiko | Gegenmaßnahme |
|---|---|
| Netzbezug enthält andere Verbraucher, Auto bekommt ihn zuerst zugerechnet | dokumentierte Konvention, wie im bestehenden Tracker; Anteil „unbekannt“ sichtbar |
| Sensor fällt aus, Aufteilung falsch | Takt gilt als „unbekannt“, Preis wie Netz, kein stilles PV |
| 10-s-Takt vs. schnelle Lastwechsel | Fehler mittelt sich über die Sitzung; Energie kommt aus dem Zähler |
| Zähler-Reset, Neuinstallation der Wallbox | Reset-Erkennung beendet die Sitzung |
| Statuswerte je Hersteller verschieden | Endwerte konfigurierbar, Leerlauf-Timeout als Rückfall |
| Zeitladung/Solarpause teilt Sitzungen | Timeout 30 min; wählbar |
| Einspeisepreis als PV-Wert ist eine Wahl, keine Wahrheit | Akku-Bewertung getrennt einstellbar, Preise je Sitzung speichern |
| Stufe 3 steuert echte Hardware | getrennte Stufe, Nur-beobachten zuerst, Node-RED als Rückfall |
| Nicht in einer echten HA getestet | Config-/Sensor-Schicht nur per Syntaxprüfung; erster Test in einer Test-Instanz |

## 10. Offene Entscheidungen für den User

1. Endgültiger Name und GitHub-Repo (Platzhalter-URLs im `manifest.json`).
2. Soll die Akku-Bewertung vorerst gleich dem Einspeisepreis bleiben?
3. Eigenes Frontend-Panel jetzt oder erst nach einigen echten Sitzungen?
