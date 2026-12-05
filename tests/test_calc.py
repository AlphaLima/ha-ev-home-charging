import math

import pytest

from hl.calc import (
    PowerSplit,
    battery_discharge_w,
    grid_import_w,
    mixed_price,
    split_power,
)


# ── Vorzeichen ──
def test_grid_sign_import_positive():
    assert grid_import_w(500, "import") == 500
    assert grid_import_w(-800, "import") == 0          # Einspeisung ist kein Bezug


def test_grid_sign_export_positive():
    assert grid_import_w(-500, "export") == 500
    assert grid_import_w(800, "export") == 0


def test_battery_signs():
    assert battery_discharge_w(300, "discharge") == 300
    assert battery_discharge_w(-300, "discharge") == 0
    assert battery_discharge_w(-300, "charge") == 300
    assert battery_discharge_w(300, "charge") == 0


def test_missing_values_are_none():
    assert grid_import_w(None) is None
    assert grid_import_w(float("nan")) is None
    assert battery_discharge_w(None) is None


# ── Aufteilung ──
def test_pure_pv():
    s = split_power(4000, grid_import=0, batt_discharge=0)
    assert (s.netz_w, s.akku_w, s.pv_w) == (0, 0, 4000)


def test_pure_grid():
    s = split_power(4000, grid_import=6000, batt_discharge=0)
    assert (s.netz_w, s.akku_w, s.pv_w) == (4000, 0, 0)   # Netz zählt zuerst, gedeckelt auf Ladeleistung


def test_grid_first_then_battery_then_pv():
    s = split_power(5000, grid_import=1000, batt_discharge=2000)
    assert (s.netz_w, s.akku_w, s.pv_w) == (1000, 2000, 2000)


def test_battery_capped_by_remaining():
    s = split_power(3000, grid_import=500, batt_discharge=9000)
    assert (s.netz_w, s.akku_w, s.pv_w) == (500, 2500, 0)


def test_parts_sum_to_charge_power():
    for p, g, b in [(11000, 300, 4000), (1400, 0, 0), (7000, 9000, 9000), (60, 10, 10)]:
        s = split_power(p, g, b)
        assert math.isclose(s.total_w, p)
        assert min(s.netz_w, s.akku_w, s.pv_w) >= 0


def test_no_charging_gives_empty_split():
    assert split_power(0, 100, 100) == PowerSplit()
    assert split_power(None, 100, 100) == PowerSplit()
    assert split_power(-5, 100, 100) == PowerSplit()


def test_missing_grid_or_battery_is_unknown_not_pv():
    # Fällt der Netzsensor aus, darf die Leistung nicht stillschweigend als PV gelten
    s = split_power(4000, None, 0)
    assert s.unknown_w == 4000 and s.pv_w == 0
    s = split_power(4000, 0, None)
    assert s.unknown_w == 4000 and s.pv_w == 0


# ── Mischpreis ──
def test_price_pure_pv_is_feedin():
    assert mixed_price(PowerSplit(pv_w=4000), 0.32, 0.08) == pytest.approx(0.08)


def test_price_pure_grid_is_grid_price():
    assert mixed_price(PowerSplit(netz_w=4000), 0.32, 0.08) == pytest.approx(0.32)


def test_price_mix_weighted_by_power():
    # 1 kW Netz, 1 kW Akku (bewertet 0,12), 2 kW PV
    s = PowerSplit(netz_w=1000, akku_w=1000, pv_w=2000)
    expected = (1000 * 0.32 + 1000 * 0.12 + 2000 * 0.08) / 4000
    assert mixed_price(s, 0.32, 0.08, 0.12) == pytest.approx(expected)


def test_battery_defaults_to_feedin_price():
    s = PowerSplit(akku_w=1000)
    assert mixed_price(s, 0.32, 0.08) == pytest.approx(0.08)


def test_unknown_priced_like_grid():
    assert mixed_price(PowerSplit(unknown_w=1000), 0.32, 0.08) == pytest.approx(0.32)


def test_price_none_without_power():
    assert mixed_price(PowerSplit(), 0.32, 0.08) is None


def test_negative_feedin_price_allowed():
    # dynamischer Tarif: negative Preise dürfen den Mischpreis senken
    assert mixed_price(PowerSplit(pv_w=1000), 0.3, -0.05) == pytest.approx(-0.05)
