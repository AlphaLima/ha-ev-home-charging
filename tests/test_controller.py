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
