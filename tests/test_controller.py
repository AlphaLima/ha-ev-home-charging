from hl.controller import CHARGE, HOLD, Config, Inputs, State, step, surplus_w

C = Config()


def inp(**k):
    base = dict(now_s=1000.0, pv_w=4000, grid_w=0, batt_w=0, batt_soc=85)
    base.update(k)
    return Inputs(**base)


def running(**k):
    base = dict(solar_on=True, last_a=10, startup_cycles=2, wb_state="on")
    base.update(k)
    return State(**base)


def test_surplus_feed_in_and_reserve():
    # 3000 W Einspeisung, Akku lädt 1000 W bei PV 4000 W (Reserve 800 W) -> +200 Bonus
    assert surplus_w(C, inp(grid_w=-3000, batt_w=-1000)) == 3200
    # Akku < 80 % und lädt nur 400 W: Reservedefizit 400 W
    assert surplus_w(C, inp(grid_w=-1000, batt_w=-400, batt_soc=70)) == 600
    # Entladung über 200 W wird abgezogen
    assert surplus_w(C, inp(grid_w=0, batt_w=500)) == -500


def test_start_below_pv_on_waits():
    d, st = step(C, inp(pv_w=1000), State())
    assert (d.action, d.mode) == (HOLD, "solar_wait")


def test_start_at_pv_on_charges_min():
    d, st = step(C, inp(pv_w=1600), State())
    assert (d.action, d.amps, d.wallbox_on) == (CHARGE, 6, True)
    assert st.solar_on and st.wb_state == "on"


def test_deadband_holds_current():
    d, _ = step(C, inp(grid_w=-300), running())
    assert d.amps == 10


def test_needs_two_equal_directions():
    d1, st = step(C, inp(grid_w=-2000), running())
    assert d1.amps == 10          # erste Richtung nur vorgemerkt
    d2, st = step(C, inp(grid_w=-2000), st)
    assert d2.amps == 11


def test_capped_at_max():
    st = running(last_a=20, last_delta=1)
    d, _ = step(C, inp(grid_w=-5000), st)
    assert d.amps == 20


def test_battery_protect_hysteresis():
    d, st = step(C, inp(batt_soc=45), running())
    assert (d.action, d.mode) == (HOLD, "batt_protect")
    d, st = step(C, inp(batt_soc=52), st)   # noch gesperrt
    assert d.mode == "batt_protect"
    d, st = step(C, inp(batt_soc=55, now_s=1010), State(batt_protect=True))
    assert d.mode != "batt_protect"


def test_bridge_keeps_min_when_battery_high():
    st = running(last_a=6, last_delta=-1)
    d, _ = step(C, inp(grid_w=2000, batt_soc=92), st)
    assert (d.mode, d.amps) == ("solar_bridge", 6)


def test_bridge_pause_and_resume():
    st = running(last_a=6, last_delta=-1)
    d, st = step(C, inp(grid_w=2000, batt_soc=85), st)
    assert d.mode == "solar_batt_wait" and st.bridge_pause
    d, st = step(C, inp(batt_soc=94, now_s=1010), st)
    assert d.mode == "solar_batt_wait"
    d, st = step(C, inp(batt_soc=95, now_s=1020), st)
    assert (d.action, d.amps) == (CHARGE, 6)


def test_no_car_does_not_regulate():
    d, st = step(C, inp(car_connected=False, grid_w=2000), running())
    assert (d.amps, d.mode) == (6, "solar")
    assert st.last_a == 6


def test_pv_off_timer_then_wallbox_off_after_delay():
    t0 = 10000.0   # 0 gilt als „nicht gesetzt“, wie im Flow
    st = running(startup_cycles=2)
    d, st = step(C, inp(pv_w=300, now_s=t0), st)
    assert d.mode == "pv_off_timer" and not d.wallbox_off
    assert st.wb_state == "delay_off"          # hold startet sofort delay_off
    d, st = step(C, inp(pv_w=300, now_s=t0 + 3600), st)   # PV-Timer + Delay abgelaufen
    assert d.wallbox_off and st.wb_state == "off"
    assert st.restart_at == t0 + 3600 + C.restart_guard_s


def test_restart_guard_after_off():
    st = State(wb_state="off", wb_last_off=1000)
    d, _ = step(C, inp(pv_w=4000, now_s=1100), st)
    assert d.mode == "restart_guard"


def test_charge_cancels_delay_off():
    st = State(wb_state="delay_off", wb_delay_start=900, solar_on=False)
    d, st = step(C, inp(pv_w=4000), st)
    assert d.wallbox_on and st.wb_state == "on"


def test_p14a_blocks_everything():
    d, st = step(C, inp(p14a=True), running())
    assert (d.mode, d.amps, d.wallbox_on) == ("p14a", 6, False)
    assert st.wb_state == "off"


def test_forced_direct_charges_with_given_amps():
    d, st = step(C, inp(pv_w=0), State(), forced=(CHARGE, "direkt", 16, "Direkt 16A"))
    assert (d.action, d.mode, d.amps, d.wallbox_on) == (CHARGE, "direkt", 16, True)
    assert st.wb_state == "on" and not st.solar_on


def test_forced_stop_goes_through_delay_off():
    d, st = step(C, inp(now_s=1000), running(), forced=(HOLD, "off", 0, "Kein Modus"))
    assert d.action == HOLD and st.wb_state == "delay_off"
    d, st = step(C, inp(now_s=1000 + C.delay_off_s), st, forced=(HOLD, "off", 0, "Kein Modus"))
    assert d.wallbox_off and st.wb_state == "off"


def test_p14a_beats_forced_direct():
    d, _ = step(C, inp(p14a=True), State(), forced=(CHARGE, "direkt", 16, "Direkt"))
    assert d.mode == "p14a" and d.amps == C.p14a_max_a and not d.wallbox_on


def test_low_forecast_blocks_start_even_with_sun():
    d, st = step(C, inp(pv_w=3000, forecast_kwh=3.0), State())
    assert (d.action, d.mode) == (HOLD, "forecast_low") and not st.solar_on


def test_enough_forecast_starts():
    d, _ = step(C, inp(pv_w=3000, forecast_kwh=12.0), State())
    assert (d.action, d.mode) == (CHARGE, "solar")


def test_unknown_forecast_does_not_block():
    d, _ = step(C, inp(pv_w=3000, forecast_kwh=None), State())
    assert d.action == CHARGE


def test_forecast_does_not_stop_a_running_charge():
    d, _ = step(C, inp(pv_w=4000, grid_w=-3000, forecast_kwh=1.0), running())
    assert d.action == CHARGE


# ── Prognose-Plan ──
from hl.controller import batt_target_w, min_start_soc

P = Config(plan=True)


def test_min_start_soc_depends_on_forecast():
    assert min_start_soc(P, None) == 80                  # keine Prognose
    assert min_start_soc(P, 30.0) == 35                  # viel Sonne: Sockel
    assert min_start_soc(P, 5.0) == 95                   # nichts übrig nach Hausverbrauch
    assert round(min_start_soc(P, 5.12 + 5.0), 3) == 45            # 5,12 kWh Zuwachs = 50 %


def test_batt_target_breathes_with_missing_energy():
    i = inp(batt_soc=45, hours_left=5)                   # 50 % von 10,24 kWh = 5120 Wh / 5 h
    assert round(batt_target_w(P, i)) == 1024
    assert batt_target_w(P, inp(batt_soc=94, hours_left=10)) == 500   # Minimum
    assert batt_target_w(P, inp(batt_soc=96)) == 0


def test_plan_start_needs_soc_and_five_minutes():
    i = dict(pv_w=6000, grid_w=-4000, batt_w=-1000, batt_soc=60, forecast_kwh=30.0, hours_left=5)
    d, st = step(P, inp(now_s=1000, **i), State())
    assert d.mode == "solar_wait" and st.avail_since == 1000        # Timer läuft
    d, st = step(P, inp(now_s=1200, **i), st)
    assert d.action == HOLD
    d, st = step(P, inp(now_s=1301, **i), st)
    assert (d.action, d.amps) == (CHARGE, 6)


def test_plan_soc_below_minimum_waits_for_battery():
    d, _ = step(P, inp(pv_w=6000, grid_w=-4000, batt_soc=60, forecast_kwh=4.0), State())
    assert d.mode == "plan_soc_wait"


def test_plan_support_then_pause_after_ten_minutes():
    st = running(last_a=6)
    kw = dict(pv_w=1500, grid_w=2000, batt_w=0, batt_soc=70, forecast_kwh=20.0)
    st = replace_state(st, last_delta=-1)
    d, st = step(P, inp(now_s=1000, **kw), st)
    assert d.mode == "solar_bridge" and d.amps == 6
    d, st = step(P, inp(now_s=1300, **kw), st)
    assert d.mode == "solar_bridge"
    d, st = step(P, inp(now_s=1700, **kw), st)
    assert d.mode == "solar_wait" and not st.solar_on


def test_plan_sockel_pauses_immediately():
    d, _ = step(P, inp(batt_soc=30), running())
    assert d.mode == "batt_protect"


def test_priority_consumer_blocks_start():
    d, _ = step(C, inp(pv_w=3000, priority_busy=True), State())
    assert d.mode == "priority_wait"


def test_timed_window_charges_when_solar_waits():
    d, st = step(C, inp(pv_w=0, in_window=True, window_amps=12), State())
    assert (d.action, d.mode, d.amps, d.wallbox_on) == (CHARGE, "timed", 12, True)


def test_timed_window_not_used_without_car_or_for_off_mode():
    d, _ = step(C, inp(pv_w=0, in_window=True, car_connected=False), State())
    assert d.action == HOLD
    d, _ = step(C, inp(pv_w=0, in_window=True), State(), forced=(HOLD, "off", 0, "Aus"))
    assert d.action == HOLD


def test_solar_beats_window():
    d, _ = step(C, inp(pv_w=3000, in_window=True), State())
    assert d.mode == "solar"


def replace_state(st, **k):
    from dataclasses import replace
    return replace(st, **k)
