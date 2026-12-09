from hl.controller import CHARGE, HOLD, Decision
from hl.journal import ControllerJournal, session_finished, session_started

CTX = dict(pv_w=5200, grid_w=-300, batt_soc=72)


def obs(mode="solar", amps=8, action=CHARGE, reason="Überschuss 1800W", ref=None, off=False, available=True):
    if not available:
        return {"available": False}
    return {"available": True, "decision": Decision(action, mode, amps, reason, wallbox_off=off),
            "surplus_w": 1800, "reference_a": ref,
            "deviation_a": None if ref is None else amps - ref, "inputs": CTX}


def test_first_observation_logs_start_state():
    j = ControllerJournal()
    e = j.observe(0, obs())
    assert len(e) == 1
    assert "Stand beim Start" in e[0].message and "8 A" in e[0].message and "PV 5200 W" in e[0].message


def test_no_entry_when_nothing_changes():
    j = ControllerJournal()
    j.observe(0, obs())
    assert j.observe(10, obs()) == []
    assert j.observe(20, obs()) == []


def test_mode_change_is_logged_with_reason():
    j = ControllerJournal()
    j.observe(0, obs())
    e = j.observe(10, obs("batt_protect", 0, HOLD, "Akku 45% < 50%"))
    assert len(e) == 1
    assert e[0].message.startswith("Pause: Akku-Schutz") and "Akku 45% < 50%" in e[0].message


def test_amp_changes_rate_limited():
    j = ControllerJournal()
    j.observe(0, obs(amps=8))
    assert j.observe(60, obs(amps=9)) == []             # zu früh
    e = j.observe(400, obs(amps=10))
    assert len(e) == 1 and "8 → 10 A" in e[0].message and "↑" in e[0].message


def test_wallbox_off_mentioned():
    j = ControllerJournal()
    j.observe(0, obs("solar_wait", 0, HOLD))
    e = j.observe(10, obs("off", 0, HOLD, "kein Überschuss | AUS", off=True))
    assert "Wallbox aus" in e[0].message


def test_availability_flow():
    j = ControllerJournal()
    j.observe(0, obs())
    e = j.observe(10, obs(available=False))
    assert "pausiert" in e[0].message
    assert j.observe(20, obs(available=False)) == []
    e = j.observe(30, obs())
    assert "wieder da" in e[0].message and "Wiederaufnahme" not in e[0].message


def test_deviation_reported_after_delay_and_cleared():
    j = ControllerJournal()
    j.observe(0, obs(amps=12, ref=8))
    assert j.observe(100, obs(amps=12, ref=8)) == []
    e = j.observe(310, obs(amps=12, ref=8))
    assert len(e) == 1 and "Abweichung zur Referenz" in e[0].message and "+4" in e[0].message
    assert j.observe(320, obs(amps=12, ref=8)) == []     # nur einmal
    e = j.observe(330, obs(amps=12, ref=12))
    assert "beendet" in e[0].message


def test_session_texts():
    assert "Zählerstand 1234,5 kWh" in session_started(1234.5, 7200).message
    s = {"energy_kwh": 12.34, "start": 1000.0, "end": 1000.0 + 6300, "sun_share": 0.8,
         "sun_share_incl_battery": 0.85, "cost_eur": 1.84, "avg_price_eur_kwh": 0.149,
         "unknown_kwh": 0, "close_reason": "status"}
    m = session_finished(s).message
    assert "12,34 kWh in 1 h 45 min" in m and "1,84 €" in m
    assert "☀ 80 %" in m and "🔋 5 %" in m and "⚡ 15 %" in m
    assert "Wallbox meldet Ende" in m


def test_session_unknown_share_is_mentioned():
    s = {"energy_kwh": 5, "start": 0, "end": 3600, "sun_share": 0.5, "sun_share_incl_battery": 0.5,
         "cost_eur": 1, "avg_price_eur_kwh": 0.2, "unknown_kwh": 1.2, "close_reason": "idle"}
    assert "unbekannt" in session_finished(s).message
