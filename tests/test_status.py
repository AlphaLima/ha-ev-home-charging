from hl.status import CHARGE, HOLD, StatusInput, status_line


def s(**k):
    base = dict(control_active=True, mode="solar", available=True, car_connected=True)
    base.update(k)
    return StatusInput(**base)


def test_observe_only_shows_what_controller_would_do():
    assert status_line(s(control_active=False, action=CHARGE, amps=10)) == "Nur beobachten – Regler würde 10 A setzen"
    assert status_line(s(control_active=False)) == "Nur beobachten – Regler würde nicht laden"


def test_missing_measurements():
    assert "Messwerte" in status_line(s(available=False))


def test_off_mode():
    assert status_line(s(mode="off")) == "Aus – es wird nicht geladen"
    assert status_line(s(mode="off", wallbox_off=True)) == "Wallbox ausgeschaltet"


def test_no_car():
    assert status_line(s(car_connected=False, action=CHARGE, amps=6)) == "Kein Fahrzeug angesteckt"


def test_p14a():
    assert "§14a" in status_line(s(dmode="p14a", amps=6))


def test_waiting_for_solar_shows_values():
    t = status_line(s(dmode="solar_wait", pv_w=800))
    assert "Solarüberschuss" in t and "800 W" in t and "1500 W" in t


def test_battery_protection_shows_soc():
    assert "Akku-Schutz (Akku 45 %)" in status_line(s(dmode="batt_protect", batt_soc=45))


def test_bridge_over_clouds():
    t = status_line(s(dmode="solar_bridge", action=CHARGE, amps=6, charge_w=2800, batt_soc=84))
    assert t == "Überbrückt Wolken – Akku speist (Akku 84 %)"


def test_waiting_for_fuller_battery():
    assert "Akku 88 % → 95 %" in status_line(s(dmode="solar_batt_wait", batt_soc=88))


def test_charging_from_surplus():
    t = status_line(s(dmode="solar", action=CHARGE, amps=10, charge_w=6900, pv_w=5200))
    assert t == "Lädt aus Überschuss mit 10 A (PV 5200 W)"


def test_starting_before_car_draws_power():
    t = status_line(s(dmode="solar", action=CHARGE, amps=6, charge_w=0, pv_w=1700))
    assert t.startswith("Startet mit 6 A") and "wartet auf Wallbox" in t


def test_pv_off_timer_and_pause():
    assert "Abschalt-Timer" in status_line(s(dmode="pv_off_timer", pv_w=300))
    assert status_line(s(dmode="solar_wait", action=HOLD, pv_w=300)).startswith("Wartet auf Solarüberschuss")


def test_direct_charging_with_car_values():
    t = status_line(s(mode="direct", dmode="direkt", action=CHARGE, amps=16, charge_w=3600,
                      car_soc=40, target_soc=80))
    assert t == "Lädt direkt mit 16 A, Auto 40 % → Ziel 80 %"


def test_direct_target_reached():
    assert status_line(s(mode="direct", dmode="off", target_soc=80, car_soc=81)) == "Ziel 80 % erreicht – fertig"


def test_direct_waiting_for_wallbox():
    t = status_line(s(mode="direct", dmode="direkt", action=CHARGE, amps=16, charge_w=0, car_soc=None))
    assert t == "Startet direkt mit 16 A – wartet auf Wallbox"


def test_forecast_low_status():
    t = status_line(s(dmode="forecast_low", forecast_kwh=3.2, forecast_min_kwh=8))
    assert t == "Lädt erst, wenn heute genug PV zu erwarten ist (Prognose Rest 3,2 kWh, nötig 8 kWh)"


def test_waiting_for_solar_shows_forecast():
    t = status_line(s(dmode="solar_wait", pv_w=800, forecast_kwh=12.5))
    assert "Prognose Rest 12,5 kWh" in t


def test_timed_status():
    t = status_line(s(dmode="timed", action="charge", amps=10, window_end="06:00"))
    assert t == "Lädt im Zeitfenster mit 10 A aus dem Netz (bis 06:00)"


def test_plan_status_texts():
    t = status_line(s(dmode="plan_soc_wait", batt_soc=60, min_start_soc=85, forecast_kwh=8.0, plan=True))
    assert t == "Wartet auf vollen Akku (Akku 60 % → Start ab 85 %, Prognose Rest 8,0 kWh)"
    t = status_line(s(dmode="solar_wait", plan=True, surplus_w=1200, window_start="22:00", window_end="06:00"))
    assert t == "Wartet auf Überschuss (verfügbar 1200 W, nötig 2800 W für 5 min) · Zeitfenster ab 22:00"
    assert "Vorrang" in status_line(s(dmode="priority_wait", pv_w=3000))

def test_car_pauses_itself():
    t = status_line(s(mode="direct", dmode="direkt", action=CHARGE, amps=16, charge_w=0, car_soc=50, target_soc=62, car_paused=True))
    assert t == "Auto pausiert die Ladung (Ladegrenze im Auto erreicht?), Auto 50 % → Ziel 62 %"
    assert "Lädt direkt" in status_line(s(mode="direct", dmode="direkt", action=CHARGE, amps=16, charge_w=7000, car_paused=True))


def test_car_range_in_status():
    base = dict(control_active=True, mode="direct", available=True, action="charge", amps=16, charge_w=6900.0,
                car_soc=15.0, target_soc=60.0)
    assert status_line(StatusInput(**base, car_range_km=45.0)) == "Lädt direkt mit 16 A, Auto 15 % → Ziel 60 % · Reichweite 45 km"
    assert status_line(StatusInput(**base)) == "Lädt direkt mit 16 A, Auto 15 % → Ziel 60 %"
