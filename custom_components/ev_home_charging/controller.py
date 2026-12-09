"""Überschussregler (Stufe 3, rein, ohne Home-Assistant-Importe).

Port der Node-RED-Blöcke „③b Solar-Überschuss“ und „④ Zustandsautomat“
(wallbox_flow_v6_ocpp_p14a.json). Der Regler setzt nichts: er liefert pro Takt eine
Entscheidung (`Decision`) und den neuen Zustand. Im Nur-beobachten-Modus wird die
Entscheidung als Sensor gezeigt und mit Node-RED verglichen.

Vorzeichen: grid_w + = Bezug, - = Einspeisung; batt_w + = Entladen, - = Laden.
"""
from __future__ import annotations

from dataclasses import dataclass, replace

CHARGE = "charge"
HOLD = "hold"
STOP = "stop"


@dataclass(frozen=True)
class Config:
    min_a: int = 6
    max_a: int = 20
    dead_band_w: float = 500          # Totband der Regelung
    reserve_soc: float = 80           # darunter hat der Hausakku Ladevorrang
    reserve_ratio: float = 0.20       # Anteil PV als Akku-Reserve
    batt_min_soc: float = 50          # Akku-Schutz sperren
    batt_min_soc_resume: float = 55   # Akku-Schutz freigeben (Hysterese)
    bridge_soc_max: float = 90        # Akku darf bis hierhin „überbrücken“
    bridge_soc_resume: float = 95     # Wiederaufnahme nach Bridge-Pause
    restart_guard_s: float = 300      # Solar-Wiedereinschaltsperre
    on_guard_s: float = 300           # Einschaltsperre nach Wallbox AUS
    delay_off_s: float = 3600         # Verzögerung vor Wallbox AUS
    pv_on_w: float = 1500
    pv_off_w: float = 500
    pv_off_delay_s: float = 3600
    startup_cycles: int = 2
    guard_override_soc: float = 90
    batt_discharge_tolerance_w: float = 200
    p14a_max_a: int = 6


@dataclass(frozen=True)
class Inputs:
    now_s: float
    pv_w: float
    grid_w: float
    batt_w: float
    batt_soc: float
    wallbox_online: bool = True
    car_connected: bool = True
    p14a: bool = False


@dataclass(frozen=True)
class State:
    solar_on: bool = False
    last_a: int = 0
    last_delta: int = 0
    bridge_pause: bool = False
    batt_protect: bool = False
    pv_off_since: float = 0
    restart_at: float = 0
    startup_cycles: int = 0
    # Zustandsautomat ④: off | on | delay_off
    wb_state: str = "off"
    wb_last_off: float = 0
    wb_delay_start: float = 0


@dataclass(frozen=True)
class Decision:
    action: str          # charge | hold
    mode: str            # solar, solar_bridge, batt_protect, solar_wait, ...
    amps: int
    reason: str
    wallbox_on: bool = False    # Ausgang des Zustandsautomaten
    wallbox_off: bool = False   # Wallbox/Shelly jetzt AUS schalten


def surplus_w(cfg: Config, i: Inputs) -> float:
    """Überschuss in W: Einspeisung − Bezug, Akku-Mehrladung über Reserve,
    abzüglich Reservedefizit (Akku < 80 %) und Akku-Entladung über 200 W."""
    batt_charging = max(-i.batt_w, 0)
    batt_discharging = max(i.batt_w, 0)
    feed_in = max(-i.grid_w, 0)
    grid_draw = max(i.grid_w, 0)
    reserve = i.pv_w * cfg.reserve_ratio
    over = max(batt_charging - reserve, 0)
    short = max(reserve - batt_charging, 0) if i.batt_soc < cfg.reserve_soc else 0
    s = (feed_in - grid_draw) + over - short
    if batt_discharging > cfg.batt_discharge_tolerance_w:
        s -= batt_discharging
    return s


def _solar(cfg: Config, i: Inputs, st: State) -> tuple[str, str, int, str, State, bool]:
    """③b. Rückgabe: action, mode, amps, reason, neuer Zustand, reset_solar."""
    # Akku-Schutz mit Hysterese
    if i.batt_soc < cfg.batt_min_soc:
        st = replace(st, batt_protect=True)
    elif i.batt_soc >= cfg.batt_min_soc_resume:
        st = replace(st, batt_protect=False)
    if st.batt_protect:
        return HOLD, "batt_protect", 0, f"Akku {i.batt_soc:.0f}% < {cfg.batt_min_soc:.0f}%", st, \
            st.solar_on or st.bridge_pause

    # Bridge-Pause: warten, bis der Akku wieder voll genug ist
    if st.bridge_pause:
        if i.batt_soc >= cfg.bridge_soc_resume:
            st = replace(st, bridge_pause=False, solar_on=True, last_a=cfg.min_a, last_delta=0,
                         pv_off_since=0, startup_cycles=0, restart_at=0)
            return CHARGE, "solar", cfg.min_a, "Bridge-Pause Ende", st, False
        return HOLD, "solar_batt_wait", 0, "Bridge-Pause", st, False

    # Einschalten
    if not st.solar_on:
        if i.batt_soc >= cfg.guard_override_soc and i.pv_w > cfg.pv_on_w * 1.5 and st.restart_at > 0:
            st = replace(st, restart_at=0)
        if st.restart_at > 0 and i.now_s < st.restart_at:
            return HOLD, "restart_guard", 0, "Einschaltsperre", st, False
        if i.pv_w < cfg.pv_on_w:
            return HOLD, "solar_wait", 0, f"PV {i.pv_w:.0f}W < {cfg.pv_on_w:.0f}W", st, False
        st = replace(st, solar_on=True, last_a=cfg.min_a, last_delta=0, pv_off_since=0,
                     restart_at=0, startup_cycles=0)
        return CHARGE, "solar", cfg.min_a, "Solar EIN", st, False

    # Wallbox fährt hoch: Regelung einfrieren
    if not i.wallbox_online and i.pv_w >= cfg.pv_off_w:
        a = st.last_a or cfg.min_a
        return CHARGE, "solar", a, "Wallbox startet", st, False

    # PV-AUS-Hysterese (während Startup ignorieren)
    if i.pv_w >= cfg.pv_off_w or st.startup_cycles < cfg.startup_cycles:
        if st.pv_off_since:
            st = replace(st, pv_off_since=0)
    else:
        since = st.pv_off_since or i.now_s
        st = replace(st, pv_off_since=since)
        if i.now_s - since >= cfg.pv_off_delay_s:
            return HOLD, "pv_off_timer", 0, "Solar gestoppt", st, True  # reset „guard“
        return HOLD, "pv_off_timer", 0, "Abschalt-Timer läuft", st, False

    # Kein Fahrzeug: nicht regeln
    if i.wallbox_online and not i.car_connected:
        return CHARGE, "solar", cfg.min_a, "Kein Fahrzeug", \
            replace(st, last_a=cfg.min_a, startup_cycles=0, last_delta=0), False

    # Startup-Schutz
    if st.startup_cycles < cfg.startup_cycles:
        return CHARGE, "solar", st.last_a, "Startup", \
            replace(st, startup_cycles=st.startup_cycles + 1, last_delta=0), False

    # Adaptive Regelung
    s = surplus_w(cfg, i)
    delta = 1 if s > cfg.dead_band_w else -1 if s < -cfg.dead_band_w else 0
    confirmed = delta if (delta != 0 and delta == st.last_delta) else 0  # Anti-Flattern
    st = replace(st, last_delta=delta)
    new_a = max(0, min(cfg.max_a, st.last_a + confirmed))

    if new_a < cfg.min_a:
        if i.batt_soc > cfg.bridge_soc_max:  # Akku darf überbrücken
            return CHARGE, "solar_bridge", cfg.min_a, "Bridge aktiv", \
                replace(st, last_a=cfg.min_a), False
        return HOLD, "solar_batt_wait", 0, "Bridge-Pause", \
            replace(st, solar_on=False, last_a=0, last_delta=0, bridge_pause=True), False

    if new_a != st.last_a:
        st = replace(st, last_a=new_a, last_delta=0)
    return CHARGE, "solar", new_a, f"Überschuss {s:.0f}W", st, False


def step(
    cfg: Config, i: Inputs, st: State, forced: tuple[str, str, int, str] | None = None
) -> tuple[Decision, State]:
    """Ein Takt: ③b (Überschuss) + ④ (Zustandsautomat off/on/delay_off).

    forced = (action, mode, amps, reason) ersetzt ③b, z. B. für Direktladen oder
    „Aus“ (③a/③d im Node-RED-Flow). Der Solar-Zustand wird dann weich zurückgesetzt.
    """
    if forced is None:
        action, mode, amps, reason, st, reset = _solar(cfg, i, st)
    else:
        action, mode, amps, reason = forced
        reset = True

    if reset:  # Solar-Zustand zurücksetzen (batt_protect bleibt)
        guard = reset == "guard" or mode == "pv_off_timer"
        st = replace(st, solar_on=False, last_a=0, pv_off_since=0, startup_cycles=0,
                     bridge_pause=False,
                     restart_at=i.now_s + cfg.restart_guard_s if guard else 0)

    if i.p14a:  # §14a-Sperre: nichts einschalten, Limit hart begrenzen
        st = replace(st, wb_state="off", wb_delay_start=0, solar_on=False, last_a=0)
        return Decision(HOLD, "p14a", cfg.p14a_max_a, "§14a-Sperre", False, False), st

    if action == CHARGE:
        if st.wb_state == "off" and i.now_s - st.wb_last_off < cfg.on_guard_s:
            return Decision(HOLD, "restart_guard", 0, "Einschaltsperre nach AUS"), st
        st = replace(st, wb_state="on", wb_delay_start=0)
        return Decision(CHARGE, mode, amps, reason, wallbox_on=True), st

    # hold/stop → delay_off, nach Ablauf Wallbox AUS
    if st.wb_state == "on":
        st = replace(st, wb_state="delay_off", wb_delay_start=i.now_s)
    if st.wb_state == "delay_off":
        if i.now_s - st.wb_delay_start >= cfg.delay_off_s:
            st = replace(st, wb_state="off", wb_last_off=i.now_s, wb_delay_start=0)
            return Decision(HOLD, "off", 0, f"{reason} | AUS", wallbox_off=True), st
        return Decision(HOLD, mode, 0, reason), st
    return Decision(HOLD, mode, 0, reason), st
