"""Stellglied (Stufe 3, rein, ohne Home-Assistant-Importe).

Setzt die Entscheidung des Reglers in Befehle um (Port des Node-RED-Blocks
„⑤ Ausgabe (OCPP)“). Es führt nichts aus, es liefert nur eine Befehlsliste:

- ``power``  Netzschalter der Wallbox (z. B. Shelly) ein/aus, nur bei Flanke
- ``limit``  Ladestrom in A setzen (0 = pausieren, Ladevorgang bleibt offen)
- ``start``  Ladevorgang freigeben (Fahrzeug wartet im Status „preparing“)
- ``warn``   Hinweis fürs Logbuch (z. B. Wallbox hängt in „suspendedevse“)

Es gibt bewusst keinen Stopbefehl: Pausieren geht über das Limit 0 A.
"""
from __future__ import annotations

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class ActConfig:
    min_a: int = 6
    resend_s: float = 60.0          # Limit höchstens 1×/min wiederholen
    start_retry_s: float = 60.0     # Startbefehl: erste 5 Versuche im Minutentakt
    start_retry_slow_s: float = 600.0
    stuck_after_s: float = 60.0     # „suspendedevse“ trotz Limit ≥ Minimum
    warn_every_s: float = 300.0


@dataclass(frozen=True)
class Plan:
    amps: int                 # gewünschter Strom, 0 = pausieren
    wallbox_on: bool = False  # Netzschalter einschalten
    wallbox_off: bool = False  # Netzschalter ausschalten
    mode: str = ""
    allow_start: bool = True  # False z. B. bei §14a-Sperre


@dataclass(frozen=True)
class Observed:
    now_s: float
    online: bool                           # Wallbox meldet einen gültigen Status
    status: str = ""                       # klein geschrieben, z. B. "preparing"
    limit_a: float | None = None           # gemeldetes Limit
    power_switch_on: bool | None = None    # None = kein Netzschalter konfiguriert
    charge_switch_on: bool | None = None   # None = kein Freigabeschalter konfiguriert


@dataclass(frozen=True)
class ActState:
    last_sent: int | None = None
    last_sent_at: float = 0.0
    online_since: float = 0.0
    resend_done: bool = False
    last_start_at: float = 0.0
    start_tries: int = 0
    stuck_since: float = 0.0
    last_warn_at: float = 0.0


@dataclass(frozen=True)
class Command:
    kind: str          # power | limit | start | warn
    value: object = None
    note: str = ""


def act(cfg: ActConfig, plan: Plan, obs: Observed, st: ActState) -> tuple[list[Command], ActState]:
    cmds: list[Command] = []
    now = obs.now_s

    # Netzschalter nur bei Flanke (Istzustand aus der Entität)
    if obs.power_switch_on is False and plan.wallbox_on:
        cmds.append(Command("power", "on", f"Wallbox EIN ({plan.mode})"))
    if obs.power_switch_on is True and plan.wallbox_off:
        cmds.append(Command("power", "off", f"Wallbox AUS ({plan.mode})"))

    can_send = obs.online and obs.power_switch_on is not False and not plan.wallbox_off

    # Verbindungszustand
    if obs.online and not st.online_since:
        st = replace(st, online_since=now, resend_done=False)
    if not obs.online and st.online_since:
        st = replace(st, online_since=0.0, last_sent=None)

    # Ladelimit
    if can_send:
        why = ""
        if st.last_sent is None:
            why = "Verbindung neu"
        elif plan.amps != st.last_sent:
            why = "Sollwert geändert"
        elif (obs.limit_a is not None and plan.amps != round(obs.limit_a)
              and now - st.last_sent_at >= cfg.resend_s):
            why = "Limit nicht übernommen, erneut"
        elif not st.resend_done and now - st.online_since >= cfg.resend_s:
            why = "Sicherheits-Wiederholung nach Verbindungsaufbau"
            st = replace(st, resend_done=True)
        if why:
            cmds.append(Command("limit", plan.amps, f"Limit {plan.amps} A ({why})"))
            st = replace(st, last_sent=plan.amps, last_sent_at=now)

    # Hängendes Ladeprofil: nur melden (Profile löschen ist herstellerspezifisch)
    if (can_send and plan.amps >= cfg.min_a and obs.status == "suspendedevse"
            and obs.limit_a is not None and obs.limit_a >= cfg.min_a):
        if not st.stuck_since:
            st = replace(st, stuck_since=now)
        if now - st.stuck_since >= cfg.stuck_after_s and now - st.last_warn_at >= cfg.warn_every_s:
            cmds.append(Command(
                "warn", None,
                f"Wallbox gibt trotz Limit {plan.amps} A keinen Strom frei (pausiert): "
                "ein altes Ladeprofil hängt vermutlich, bitte Ladeprofile löschen"))
            st = replace(st, last_warn_at=now)
    elif st.stuck_since:
        st = replace(st, stuck_since=0.0)

    # Startbefehl
    if (can_send and plan.allow_start and plan.amps >= cfg.min_a and obs.status == "preparing"
            and obs.charge_switch_on is False):
        wait = cfg.start_retry_s if st.start_tries < 5 else cfg.start_retry_slow_s
        if now - st.last_start_at >= wait:
            cmds.append(Command("start", None, f"Startbefehl, Versuch {st.start_tries + 1} ({plan.mode} {plan.amps} A)"))
            st = replace(st, last_start_at=now, start_tries=st.start_tries + 1)
    elif obs.status != "preparing" and st.start_tries:
        st = replace(st, start_tries=0)

    return cmds, st
