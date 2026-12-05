# EV Home Charging (Arbeitstitel)

Home-Assistant-Integration „virtuelle Heimtankstelle“: wertet eine Wallbox herstellerneutral aus (Sitzungsenergie aus dem Gesamtzähler, Aufteilung Netz/Akku/PV, Mischpreis, Kosten je Sitzung). Kein evcc, kein Sponsor-Token.

- Konzept: [docs/KONZEPT.md](docs/KONZEPT.md)
- Schnittstelle zu Drive Energy Doc: [docs/DED_SCHNITTSTELLE.md](docs/DED_SCHNITTSTELLE.md)
- Dashboard-Beispiel: [dashboards/ev_home_charging.yaml](dashboards/ev_home_charging.yaml)

## Stand

Stufe 1 (nur lesend) als Gerüst. Die Rechenlogik (`calc.py`, `tracker.py`) ist mit pytest getestet, die HA-Schicht (Config-Flow, Koordinator, Sensoren) ist noch in keiner Home Assistant gelaufen.

```powershell
python -m pip install pytest
python -m pytest
```

Nicht veröffentlicht, nicht getaggt, nicht in der Live-HA installiert.
