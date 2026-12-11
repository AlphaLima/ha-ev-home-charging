# Übersetzungsauftrag (EV Home Charging)

Ausgangstext: `tools/keys_numbered.txt` (Zeilen `Nummer|deutscher Text`, 224 Zeilen). Englische Referenz: `tools/i18n_src/en.txt` (gleiche Nummern).
Schreibe je Zielsprache `tools/i18n_src/<code>.txt` mit GENAU den Zeilen `Nummer|Übersetzung` (alle 224 Nummern, eine Zeile je Nummer, UTF-8, ohne Kommentare, ohne Leerzeilen-Pflicht).

Regeln
- Es sind kurze UI-Texte, Status- und Logbuchmeldungen einer Home-Assistant-Integration für das Laden eines Elektroautos an einer Wallbox mit PV-Überschuss und Hausakku (Panel + Logbuch).
- Platzhalter `{0}`, `{1}`, `{2}`, `{3}` unverändert und vollständig übernehmen (Reihenfolge im Satz darf sich ändern). HTML-Tags (`<b>…</b>`) und `&amp;` unverändert lassen. Zahlen, Einheiten (W, kW, kWh, A, %, €/kWh) und `§14a` unverändert lassen.
- Texte, die mit einem Komma, einem Leerzeichen oder `·` beginnen (z. B. `, wenn die Sonne nicht reicht`, ` · Zeitfenster ab {0}`) sind Satzfragmente, die an andere Texte angehängt werden: ebenso als Fragment übersetzen. Texte mit Doppelpunkt am Ende (`Stand beim Start: `) behalten den Doppelpunkt.
- Eigennamen NICHT übersetzen: EV Home Charging, Drive Energy Doc, Node-RED, Wallbox (so wie im Deutschen; wenn die Zielsprache ein gängiges eigenes Wort hat und die Referenz-Übersetzungen von Drive Energy Doc es verwenden, dieses nehmen), SoC, PV.
- „Ladebuch“ (Nr. 51) ist der Name des Fahrtenbuchs für Ladungen in Drive Energy Doc: sinngemäß „Ladelogbuch“ übersetzen.
- Einheitliche, übliche Fachbegriffe der Sprache (Akku = Hausbatterie/Speicher, Überschuss = PV-Überschuss, Ladeziel, Zeitfenster …). Kurz halten: Tab-Namen (Nr. 154–158), Schalter (159–164) und Modusnamen sind knappe Wörter.
- Die Übersetzungen von Drive Energy Doc für dieselbe Sprache liegen in `../ha-drive-energy-doc/custom_components/drive_energy_doc/frontend/i18n/<code>.json` (Schlüssel = deutscher Text): dort Begriffe wie Akku, Wallbox, Ladestand, Leistung nachsehen und konsistent verwenden (nur lesen, nichts ändern).
- Nachher `python tools/build_i18n.py <code>` ausführen (aus dem Ordner ha-heimladen, PYTHONIOENCODING=utf-8): meldet fehlende Nummern und nicht passende Platzhalter; beheben, bis „0 Probleme“.
- Nichts anderes ändern. Keine Dateien außer `tools/i18n_src/<code>.txt` und die dabei von build_i18n.py erzeugte `custom_components/ev_home_charging/www/i18n/<code>.json` anlegen.
