import pytest

from hl.tracker import Sample, SessionTracker

T0 = 1_700_000_000.0
PRICES = dict(grid_price=0.32, feedin_price=0.08)


def run(tracker, ticks, start=T0, step=10.0, meter0=1000.0, **kw):
    """ticks: Liste (Leistung W, Netz W, Akku W). Zähler läuft mit der Leistung mit."""
    meter, ts, closed = meter0, start, []
    for power, grid, batt in ticks:
        meter += power * step / 3600.0 / 1000.0
        s = Sample(ts=ts, power_w=power, meter_kwh=meter, grid_import_w=grid,
                   batt_discharge_w=batt, **{**PRICES, **kw})
        c = tracker.update(s)
        if c:
            closed.append(c)
        ts += step
    return meter, ts, closed


def test_session_energy_from_meter_not_from_integration():
    tr = SessionTracker(idle_timeout_s=60)
    # 5 Takte Leerlauf (Zähler vor Start bekannt), 360 Takte à 10 s mit 7,2 kW = 7,2 kWh
    meter, ts, _ = run(tr, [(0, 0, 0)] * 5)
    meter, ts, _ = run(tr, [(7200, 0, 0)] * 360, start=ts, meter0=meter)
    meter, ts, closed = run(tr, [(0, 0, 0)] * 10, start=ts, meter0=meter)
    assert len(closed) == 1
    s = closed[0]
    assert s.energy_kwh == pytest.approx(7.2, abs=0.01)
    assert s.close_reason == "idle"
    assert s.sun_share == pytest.approx(1.0)
    # reines PV zum Einspeisepreis: 7,2 kWh * 0,08
    assert s.cost_eur == pytest.approx(7.2 * 0.08, abs=0.02)


def test_split_shares_over_session():
    tr = SessionTracker(idle_timeout_s=30)
    # 100 Takte: Hälfte PV, Hälfte Netz
    meter, ts, _ = run(tr, [(0, 0, 0)])
    meter, ts, _ = run(tr, [(3600, 0, 0)] * 50 + [(3600, 5000, 0)] * 50, start=ts, meter0=meter)
    _, _, closed = run(tr, [(0, 0, 0)] * 10, start=ts, meter0=meter)
    s = closed[0]
    assert s.pv_kwh == pytest.approx(s.energy_kwh / 2, rel=0.05)
    assert s.netz_kwh == pytest.approx(s.energy_kwh / 2, rel=0.05)
    assert s.pv_kwh + s.akku_kwh + s.netz_kwh == pytest.approx(s.energy_kwh)
    avg = (0.08 + 0.32) / 2
    assert s.avg_price == pytest.approx(avg, rel=0.06)


def test_pause_shorter_than_timeout_does_not_split_session():
    tr = SessionTracker(idle_timeout_s=600)
    meter, ts, _ = run(tr, [(0, 0, 0)])
    meter, ts, _ = run(tr, [(3600, 0, 0)] * 30, start=ts, meter0=meter)
    meter, ts, c1 = run(tr, [(0, 0, 0)] * 6, start=ts, meter0=meter)      # 60 s Pause (Solarwolke)
    meter, ts, c2 = run(tr, [(3600, 0, 0)] * 30, start=ts, meter0=meter)
    assert not c1 and not c2 and tr.current is not None


def test_status_ends_session_immediately():
    tr = SessionTracker(idle_timeout_s=3600)
    meter, ts, _ = run(tr, [(0, 0, 0)], status="Preparing")
    meter, ts, _ = run(tr, [(3600, 0, 0)] * 30, start=ts, meter0=meter, status="Charging")
    meter, ts, closed = run(tr, [(0, 0, 0)], start=ts, meter0=meter, status="Finishing")
    assert len(closed) == 1 and closed[0].close_reason == "status"
    assert tr.current is None


def test_no_session_start_while_status_is_end_state():
    tr = SessionTracker()
    run(tr, [(5000, 0, 0)] * 3, status="Available")
    assert tr.current is None


def test_meter_reset_closes_session():
    tr = SessionTracker(idle_timeout_s=3600)
    meter, ts, _ = run(tr, [(0, 0, 0)])
    meter, ts, _ = run(tr, [(3600, 0, 0)] * 30, start=ts, meter0=meter)
    _, _, closed = run(tr, [(3600, 0, 0)], start=ts, meter0=5.0)   # Zähler fällt auf 5
    assert closed and closed[0].close_reason == "meter_reset"
    assert closed[0].energy_kwh == pytest.approx(0.3, abs=0.02)


def test_tiny_sessions_are_dropped():
    tr = SessionTracker(idle_timeout_s=20)
    meter, ts, _ = run(tr, [(0, 0, 0)])
    meter, ts, _ = run(tr, [(100, 0, 0)], start=ts, meter0=meter)   # ein Takt
    _, _, closed = run(tr, [(0, 0, 0)] * 6, start=ts, meter0=meter)
    assert closed == [] and tr.sessions == []


def test_missing_grid_counts_as_unknown_priced_as_grid():
    tr = SessionTracker(idle_timeout_s=30)
    meter, ts, _ = run(tr, [(0, 0, 0)])
    meter, ts, _ = run(tr, [(3600, None, 0)] * 60, start=ts, meter0=meter)
    _, _, closed = run(tr, [(0, 0, 0)] * 6, start=ts, meter0=meter)
    s = closed[0]
    assert s.unknown_kwh == pytest.approx(s.energy_kwh)
    assert s.sun_share == 0
    assert s.avg_price == pytest.approx(0.32, rel=0.02)


def test_price_entity_outage_reuses_last_known_price():
    tr = SessionTracker(idle_timeout_s=30)
    meter, ts, _ = run(tr, [(0, 0, 0)])
    meter, ts, _ = run(tr, [(3600, 9000, 0)] * 30, start=ts, meter0=meter)
    meter, ts, _ = run(tr, [(3600, 9000, 0)] * 30, start=ts, meter0=meter, grid_price=None, feedin_price=None)
    _, _, closed = run(tr, [(0, 0, 0)] * 6, start=ts, meter0=meter)
    assert closed[0].avg_price == pytest.approx(0.32, rel=0.02)
    assert closed[0].cost_gap_wh == 0


def test_gap_longer_than_max_dt_is_capped():
    tr = SessionTracker(idle_timeout_s=3600)
    run(tr, [(3600, 0, 0)])
    tr.update(Sample(ts=T0 + 4000, power_w=3600, meter_kwh=1001.0, grid_import_w=0,
                     batt_discharge_w=0, **PRICES))
    assert tr.current.int_wh <= 3600 * 60 / 3600 + 1e-6    # höchstens 60 s integriert


def test_persistence_roundtrip():
    tr = SessionTracker(idle_timeout_s=30)
    meter, ts, _ = run(tr, [(0, 0, 0)])
    meter, ts, _ = run(tr, [(3600, 0, 0)] * 20, start=ts, meter0=meter)
    data = tr.to_dict()
    tr2 = SessionTracker(idle_timeout_s=30)
    tr2.load_dict(data)
    assert tr2.current is not None and tr2.current.int_wh == pytest.approx(tr.current.int_wh)
    _, _, closed = run(tr2, [(0, 0, 0)] * 6, start=ts + 120, meter0=meter)
    assert len(closed) == 1 and closed[0].energy_kwh == pytest.approx(0.2, abs=0.02)
    assert len(tr2.sessions) == 1


def test_totals_accumulate():
    tr = SessionTracker(idle_timeout_s=30)
    meter, ts, _ = run(tr, [(0, 0, 0)])
    run(tr, [(3600, 0, 0)] * 30, start=ts, meter0=meter)
    assert tr.totals_wh["pv"] > 0 and tr.totals_wh["netz"] == 0


def test_max_dt_is_configurable_for_slow_intervals():
    tr = SessionTracker(idle_timeout_s=3600, max_dt_s=180)
    run(tr, [(3600, 0, 0)])
    tr.update(Sample(ts=T0 + 120, power_w=3600, meter_kwh=1001.0, grid_import_w=0,
                     batt_discharge_w=0, **PRICES))
    assert tr.current.int_wh == pytest.approx(3600 * 120 / 3600)    # 120 s voll gewertet, nicht auf 60 s gekappt
