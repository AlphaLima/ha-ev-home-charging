"""Übersetzer (i18n.py): Schlüssel = deutscher Text, Platzhalter, match() für zusammengesetzte Texte, Status/Logbuch auf Englisch."""
import json
from pathlib import Path

from hl.i18n import DE, Translator, base_lang, load
from hl.journal import ControllerJournal, session_finished, session_started
from hl.status import CHARGE, StatusInput, status_line

D = {"Lädt aus Überschuss mit {0} A (PV {1} W)": "Charging from surplus at {0} A (PV {1} W)",
     "Limit {0} A ({1})": "Limit {0} A ({1})", "Verbindung neu": "new connection", "Zeitplan": "Schedule"}


def test_call_and_fallback():
    t = Translator("en", D)
    assert t("Lädt aus Überschuss mit {0} A (PV {1} W)", 10, 5200) == "Charging from surplus at 10 A (PV 5200 W)"
    assert t("unbekannter Text {0}", 1) == "unbekannter Text 1"       # fehlt: deutscher Text bleibt
    assert DE("Hallo {0}", "x") == "Hallo x"


def test_match_translates_parts():
    t = Translator("en", D)
    assert t.match("Limit 10 A (Verbindung neu)") == "Limit 10 A (new connection)"
    assert t.match("Zeitplan") == "Schedule"
    assert t.match("etwas ganz anderes") == "etwas ganz anderes"
    assert DE.match("Limit 10 A (Verbindung neu)") == "Limit 10 A (Verbindung neu)"


def test_decimal_and_lang():
    assert Translator("en").num(1.5, 1) == "1.5" and Translator("de").num(1.5, 1) == "1,5"
    assert base_lang("nb-NO") == "nb" and base_lang("no") == "nb" and base_lang(None) == "de"


def test_files_are_complete_and_valid():
    keys = json.loads((Path(__file__).parents[1] / "tools" / "keys.json").read_text(encoding="utf-8"))
    d = load("en")
    assert all(k in d and d[k] for k in keys)
    assert load("de") == {}
    assert load("xx") == d   # unbekannte Sprache: Englisch


def test_status_and_journal_in_english():
    t = Translator("en", load("en"))
    i = StatusInput(control_active=True, mode="solar", available=True, action=CHARGE, amps=10, pv_w=5200, charge_w=2300)
    assert status_line(i, t) == "Charging from surplus at 10 A (PV 5200 W)"
    assert status_line(i) == "Lädt aus Überschuss mit 10 A (PV 5200 W)"
    e = session_started(12.5, 7400, t)
    assert e.message == "Charging started | 7.4 kW | Meter reading 12.5 kWh"
    s = {"energy_kwh": 10.0, "start": 100, "end": 3700, "sun_share": 0.5, "sun_share_incl_battery": 0.7, "cost_eur": 2.5,
         "avg_price_eur_kwh": 0.25, "close_reason": "status", "vehicle": "Audi"}
    assert session_finished(s, t).message.startswith("Charging finished (Audi): 10.00 kWh in 1 h 0 min, 2.50 €")
    assert "Reason: Wallbox reports end" in session_finished(s, t).message


def test_controller_journal_translated():
    from types import SimpleNamespace as N
    t = Translator("en", load("en"))
    j = ControllerJournal(t)
    d = N(mode="solar", action="charge", amps=10, reason="Überschuss 3000W", wallbox_off=False, wallbox_on=False)
    out = j.observe(0, {"available": True, "decision": d, "inputs": {"pv_w": 5000, "grid_w": 100, "batt_soc": 80}})
    assert out[0].message == "State at start: Charging with surplus 10 A – Surplus 3000W | PV 5000 W, Grid 100 W, Battery 80 %"
