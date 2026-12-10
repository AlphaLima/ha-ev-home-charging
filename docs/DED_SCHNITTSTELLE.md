# Schnittstelle EV Home Charging → Drive Energy Doc

**Umgesetzt (DED ≥ nächste Version, Stand 10.12.2026):** kein Dienst, sondern DED hört auf das Ereignis `ev_home_charging_session_finished` und bucht die Heimladung beim erkannten Fahrzeug (Feld `vehicle`; bei nur einem Elektrofahrzeug ohne Namen). Doppelte Sitzungen erkennt DED an `id`, eine schon per Ladestand erkannte Ladung wird zusammengeführt. Der Entwurf mit dem Dienst `add_station_receipt` unten ist überholt.

Stufe 2. Nur ein Vorschlag, DED hat diesen Dienst noch nicht. EV Home Charging kennt kein Fahrzeug, DED kennt die Wallbox nicht.

## Dienst auf der DED-Seite

`drive_energy_doc.add_station_receipt`

| Feld | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| `station` | Text | ja | Name der Station, bei EV Home Charging immer `Zuhause` |
| `source` | Text | ja | `ev_home_charging` (damit DED Herkunft und Duplikate erkennt) |
| `external_id` | Text | ja | Sitzungs-ID von EV Home Charging (Startzeit in s). DED ignoriert denselben Wert ein zweites Mal |
| `start` | Datum/Zeit (ISO, mit Zeitzone) | ja | Beginn der Sitzung |
| `end` | Datum/Zeit (ISO, mit Zeitzone) | ja | Ende der Sitzung (bei Leerlauf rückdatiert auf den letzten Ladetakt) |
| `energy_kwh` | Zahl | ja | Zählerdifferenz der Wallbox |
| `cost_eur` | Zahl | ja | Gesamtkosten nach Mischpreis |
| `sun_share` | Zahl 0..1 | nein | Anteil direkte PV |
| `pv_kwh`, `battery_kwh`, `grid_kwh` | Zahl | nein | Aufteilung in kWh |
| `currency` | Text | nein | Vorgabe `EUR` |

EV Home Charging liefert diese Felder schon heute im Event `ev_home_charging_session_finished` (Namen `start`/`end` als Unixzeit, `energy_kwh`, `cost_eur`, `sun_share`, `pv_kwh`, `battery_kwh`, `grid_kwh`, `id`). Der Dienstaufruf ist später eine kleine Umsetzung: Event → ISO-Zeiten → `add_station_receipt`.

## Zuordnung zum Auto (macht DED)

1. DED sucht Ladevorgänge des Autos (z. B. SoC-Anstieg, Ladezustand „lädt“ aus der Fahrzeugintegration) im Fenster `start − 15 min … end + 15 min`.
2. Genau ein Auto passt: Beleg wird diesem Auto zugeordnet.
3. Mehrere oder kein Auto passt: Beleg bleibt „offen“ und wird dem User zur Auswahl angezeigt.
4. Der `device_tracker` des Autos dient nie zur Zuordnung (unzuverlässig).

## Regeln

- Idempotent: gleiche `source` + `external_id` → kein zweiter Beleg, spätere Aufrufe aktualisieren höchstens den vorhandenen.
- Fehlt der Dienst (DED nicht installiert oder zu alt), wirft EV Home Charging keinen Fehler. Es bleibt beim Event, die Option „an DED senden“ ist dann ausgegraut.
- EV Home Charging sendet nur abgeschlossene Sitzungen mit Energie ≥ 0,01 kWh.
- Der Beleg ist die Station-Ebene. Preise je Quelle (Netz, PV, Akku) gehören nicht hinein, nur die Summe.
