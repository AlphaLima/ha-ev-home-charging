from hl.actuator import ActConfig, ActState, Observed, Plan, act

CFG = ActConfig()


def obs(now=1000.0, **k):
    base = dict(now_s=now, online=True, status="charging", limit_a=10.0, power_switch_on=True, charge_switch_on=True)
    base.update(k)
    return Observed(**base)


def kinds(cmds):
    return [(c.kind, c.value) for c in cmds]


def test_first_tick_sends_limit_after_connect():
    cmds, st = act(CFG, Plan(amps=10, wallbox_on=True), obs(limit_a=10.0), ActState())
    assert kinds(cmds) == [("limit", 10)]
    assert st.last_sent == 10


def test_unchanged_limit_not_resent():
    _, st = act(CFG, Plan(amps=10), obs(), ActState())
    cmds, _ = act(CFG, Plan(amps=10), obs(now=1010), st)
    assert cmds == []


def test_changed_setpoint_sent_immediately():
    _, st = act(CFG, Plan(amps=10), obs(), ActState())
    cmds, st = act(CFG, Plan(amps=11), obs(now=1010), st)
    assert kinds(cmds) == [("limit", 11)]


def test_limit_not_accepted_is_repeated_once_a_minute():
    _, st = act(CFG, Plan(amps=10), obs(limit_a=6.0), ActState())
    cmds, st = act(CFG, Plan(amps=10), obs(now=1030, limit_a=6.0), st)
    assert cmds == []                                      # zu früh
    cmds, st = act(CFG, Plan(amps=10), obs(now=1070, limit_a=6.0), st)
    assert kinds(cmds) == [("limit", 10)]


def test_pause_is_limit_zero_not_stop():
    _, st = act(CFG, Plan(amps=10), obs(), ActState())
    cmds, _ = act(CFG, Plan(amps=0), obs(now=1010), st)
    assert kinds(cmds) == [("limit", 0)]


def test_power_switch_on_edge_and_no_limit_while_off():
    cmds, st = act(CFG, Plan(amps=8, wallbox_on=True), obs(power_switch_on=False), ActState())
    assert kinds(cmds) == [("power", "on")]                # noch kein Limit: Schalter aus


def test_power_switch_off_only_on_edge():
    cmds, _ = act(CFG, Plan(amps=0, wallbox_off=True), obs(power_switch_on=True), ActState())
    assert kinds(cmds) == [("power", "off")]
    cmds, _ = act(CFG, Plan(amps=0, wallbox_off=True), obs(power_switch_on=False), ActState())
    assert cmds == []


def test_no_power_switch_configured_never_commands_power():
    cmds, _ = act(CFG, Plan(amps=8, wallbox_on=True, wallbox_off=False), obs(power_switch_on=None), ActState())
    assert all(c.kind != "power" for c in cmds)


def test_offline_sends_nothing_and_resets():
    _, st = act(CFG, Plan(amps=10), obs(), ActState())
    cmds, st = act(CFG, Plan(amps=10), obs(now=1010, online=False), st)
    assert cmds == [] and st.last_sent is None
    cmds, _ = act(CFG, Plan(amps=10), obs(now=1020), st)
    assert kinds(cmds) == [("limit", 10)]                  # nach Wiederverbindung neu senden


def test_start_command_retries_then_slows_down():
    st = ActState()
    t = 1000.0
    sent = 0
    for _ in range(20):
        cmds, st = act(CFG, Plan(amps=8), obs(now=t, status="preparing", charge_switch_on=False, limit_a=8.0), st)
        sent += sum(c.kind == "start" for c in cmds)
        t += 60
    assert sent == 6                                        # 5 im Minutentakt, dann 1 nach 10 min


def test_no_start_when_p14a_or_below_min():
    cmds, _ = act(CFG, Plan(amps=6, allow_start=False), obs(status="preparing", charge_switch_on=False), ActState())
    assert all(c.kind != "start" for c in cmds)
    cmds, _ = act(CFG, Plan(amps=0), obs(status="preparing", charge_switch_on=False), ActState())
    assert all(c.kind != "start" for c in cmds)


def test_stuck_suspendedevse_warns_not_spams():
    st = ActState(last_sent=10, last_sent_at=1000, online_since=1000, resend_done=True)
    o = lambda t: obs(now=t, status="suspendedevse", limit_a=10.0)
    cmds, st = act(CFG, Plan(amps=10), o(1000), st)
    assert cmds == []
    cmds, st = act(CFG, Plan(amps=10), o(1070), st)
    assert [c.kind for c in cmds] == ["warn"]
    cmds, st = act(CFG, Plan(amps=10), o(1140), st)
    assert cmds == []
