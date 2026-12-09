from hl.entries import EntryLog


def test_newest_first_and_limit():
    log = EntryLog(3)
    for i in range(5):
        log.add(i, "Quelle", f"m{i}")
    assert [e.message for e in log.latest(10)] == ["m4", "m3", "m2"]
    assert len(log) == 3


def test_empty_message_dropped_and_default_name():
    log = EntryLog()
    assert log.add(1, "x", "   ") is None
    assert log.add(1, "x", None) is None
    e = log.add(1, "", "Hallo")
    assert e.name == "EV Home Charging" and len(log) == 1


def test_long_text_is_cut():
    e = EntryLog().add(1, "n" * 500, "m" * 5000)
    assert len(e.name) == 80 and len(e.message) == 1000


def test_filter_by_name():
    log = EntryLog()
    log.add(1, "A", "a1"); log.add(2, "B", "b1"); log.add(3, "A", "a2")
    assert [e.message for e in log.latest(10, name="A")] == ["a2", "a1"]


def test_roundtrip_and_corrupt_entries_skipped():
    log = EntryLog()
    log.add(1, "A", "eins", "sensor.x"); log.add(2, "B", "zwei")
    data = log.to_dict()
    data["entries"].append({"ts": "kaputt"})
    data["entries"].append({"name": "ohne ts"})
    log2 = EntryLog()
    log2.load_dict(data)
    assert [e.message for e in log2.latest(10)] == ["zwei", "eins"]
    assert log2.latest(10)[1].entity_id == "sensor.x"


def test_set_max_trims():
    log = EntryLog(10)
    for i in range(10):
        log.add(i, "A", f"m{i}")
    log.set_max(2)
    assert len(log) == 2 and log.latest(1)[0].message == "m9"
