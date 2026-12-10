from datetime import datetime

from hl.profile import HouseProfile


def feed_day(p, day, watts, hours=range(24)):
    for h in hours:
        for m in range(60):
            p.add(datetime(2026, 12, day, h, m), watts(h), 60.0)


def test_unknown_until_learned():
    p = HouseProfile()
    assert p.remaining_kwh(datetime(2026, 12, 9, 10, 0), 17) is None


def test_learns_constant_load():
    p = HouseProfile()
    for d in (7, 8, 9):                      # Mo-Mi
        feed_day(p, d, lambda h: 500.0)
    p.add(datetime(2026, 12, 10, 0, 0), 0, 0)  # schließt Stunde 23 vom 9.
    r = p.remaining_kwh(datetime(2026, 12, 10, 10, 0), 17)
    assert r is not None and abs(r - 3.5) < 0.05     # 7 h * 0,5 kW


def test_partial_hour_counts_fractionally():
    p = HouseProfile()
    for d in (7, 8, 9):
        feed_day(p, d, lambda h: 1000.0)
    p.add(datetime(2026, 12, 10, 0, 0), 0, 0)
    r = p.remaining_kwh(datetime(2026, 12, 10, 12, 30), 14)
    assert abs(r - 1.5) < 0.05


def test_after_end_hour_is_zero():
    p = HouseProfile()
    assert p.remaining_kwh(datetime(2026, 12, 9, 18, 0), 17) == 0.0


def test_incomplete_hours_are_ignored():
    p = HouseProfile()
    for d in (7, 8, 9):
        feed_day(p, d, lambda h: 800.0, hours=[10])  # nur 10 Uhr
        p.add(datetime(2026, 12, d, 11, 0), 0, 0)
    assert p.remaining_kwh(datetime(2026, 12, 10, 10, 0), 12) is None  # Stunde 11 fehlt


def test_weekend_separate():
    p = HouseProfile()
    for d in (7, 8, 9):
        feed_day(p, d, lambda h: 500.0)
    p.add(datetime(2026, 12, 10, 0, 0), 0, 0)
    assert p.remaining_kwh(datetime(2026, 12, 12, 10, 0), 17) is None  # Samstag: noch nichts gelernt


def test_roundtrip():
    p = HouseProfile()
    for d in (7, 8):
        feed_day(p, d, lambda h: 300.0)
    p.add(datetime(2026, 12, 9, 0, 0), 0, 0)
    q = HouseProfile()
    q.load_dict(p.to_dict())
    assert q.avg == p.avg and q.n == p.n
