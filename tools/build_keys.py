"""Schlüsselliste (deutsche Texte) für die Übersetzung: automatisch aus Panel-JS und tr()-Aufrufen, dazu die Texte, die als
Ganzes über match() laufen (Reglergründe, Befehlsnotizen, Fahrzeug-Erkennung, Modusnamen)."""
import ast, glob, json, re, pathlib
root = pathlib.Path(__file__).resolve().parent.parent
base = root / "custom_components" / "ev_home_charging"
keys: list[str] = []
def add(k):
    if k not in keys:
        keys.append(k)
js = (base / "www" / "ev_home_charging_panel.js").read_text(encoding="utf-8")
for m in re.finditer(r"\bT\('((?:[^'\\]|\\.)*)'", js):
    add(m.group(1).replace("\\'", "'"))
for f in sorted(glob.glob(str(base / "*.py"))):
    for n in ast.walk(ast.parse(pathlib.Path(f).read_text(encoding="utf-8"))):
        if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "tr" and n.args and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
            add(n.args[0].value)
MANUAL = [
 # Reiter, Schalter, Modus
 "Heute", "Plan", "Verlauf", "Protokoll", "Einstellungen", "Solar", "Direkt", "Zeitplan", "Solar (Überschuss)", "an", "aus",
 # Modusnamen / Reglerzustände
 "Laden mit Überschuss", "Laden, Akku überbrückt", "Pause: Akku-Schutz", "Warten auf Sonne", "Pause: Akku füllt sich", "Einschaltsperre",
 "PV zu schwach", "PV zu schwach, Abschalt-Timer", "§14a-Sperre", "Wallbox aus", "Warten: Prognose zu schwach", "Warten: Akku füllen",
 "Warten: Verbraucher mit Vorrang", "Laden im Zeitfenster", "Zeitplan: wartet auf Zeitfenster",
 # Sitzungsende
 "Wallbox meldet Ende", "Leerlauf-Timeout", "Zähler zurückgesetzt", "manuell beendet",
 # Quellen im Logbuch
 "Ladesitzung", "Überschussregler (beobachtet)", "Ladesteuerung",
 # Reglergründe (controller.py, coordinator.py)
 "Akku {0}% < {1}%", "Verbraucher mit Vorrang läuft", "Akku {0}% < Start {1}%", "verfügbar {0}W < {1}W", "Startbedingung läuft",
 "PV {0}W < {1}W", "Prognose Rest {0} kWh < {1} kWh", "Solar gestoppt", "Abschalt-Timer läuft", "Akku stützt", "Überschuss zu lange zu klein",
 "Überschuss {0}W", "Ziel {0}% erreicht | Auto: {1}%", "Direkt {0}A", "Zeitfenster {0}A", "außerhalb des Zeitfensters", "kein Fahrzeug",
 # Erkennung des Fahrzeugs (vehicles.py, coordinator.py)
 "unbekannt", "nicht angesteckt", "Handauswahl", "Ladestand steigt", "Stecker", "Standort", "einziges Fahrzeug",
 # Befehle und Hinweise (actuator.py, coordinator.py)
 "Wallbox EIN ({0})", "Wallbox AUS ({0})", "Limit {0} A ({1})", "Verbindung neu", "Sollwert geändert", "Limit nicht übernommen, erneut",
 "Sicherheits-Wiederholung nach Verbindungsaufbau",
 "Wallbox gibt trotz Limit {0} A keinen Strom frei (pausiert): ein altes Ladeprofil hängt vermutlich, bitte Ladeprofile löschen",
 "Fahrzeug nachträglich erkannt: {0} (Ladestand gestiegen)", "{0}: {1} (wirkt: {2})",
 "Ladesteuerung AKTIV: Limit und Start werden gesetzt", "Ladesteuerung AUS: nur beobachten, es wird nichts mehr gesetzt",
 "Kann nicht regeln: keine Limit-Entität konfiguriert", "Befehl fehlgeschlagen ({0}): {1}",
]
for k in MANUAL:
    add(k)
(root / "tools" / "keys.json").write_text(json.dumps(keys, ensure_ascii=False, indent=1), encoding="utf-8")
print(len(keys))
