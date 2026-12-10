from hl.vehicles import Vehicle, is_plugged, pick

A, B = Vehicle("a", "Audi"), Vehicle("b", "BMW")


def test_single_vehicle():
    assert pick([A], {}, {}, {}, {}) == ("a", "einziges Fahrzeug")


def test_no_vehicle():
    assert pick([], {}, {}, {}, {})[0] is None


def test_override_wins():
    assert pick([A, B], {"a": 50, "b": 40}, {"a": 40, "b": 40}, {}, {}, override="b") == ("b", "Handauswahl")


def test_rising_soc_decides():
    assert pick([A, B], {"a": 45, "b": 60}, {"a": 40, "b": 60}, {}, {}) == ("a", "Ladestand steigt")


def test_rise_below_one_point_is_ignored():
    assert pick([A, B], {"a": 40.5, "b": 60}, {"a": 40, "b": 60}, {}, {})[0] is None


def test_both_rising_needs_clear_winner():
    assert pick([A, B], {"a": 44, "b": 61}, {"a": 40, "b": 60}, {}, {})[0] == "a"
    assert pick([A, B], {"a": 41, "b": 61}, {"a": 40, "b": 60}, {}, {})[0] is None


def test_plug_sensor():
    assert pick([A, B], {}, {}, {"a": False, "b": True}, {}) == ("b", "Stecker")
    assert pick([A, B], {}, {}, {"a": True, "b": True}, {})[0] is None


def test_home_presence():
    assert pick([A, B], {}, {}, {}, {"a": False, "b": True}) == ("b", "Standort")


def test_unknown_when_two_and_no_signal():
    assert pick([A, B], {}, {}, {}, {}) == (None, "unbekannt")


def test_is_plugged():
    assert is_plugged("on") is True and is_plugged("off") is False
    assert is_plugged("unavailable") is None and is_plugged(None) is None
