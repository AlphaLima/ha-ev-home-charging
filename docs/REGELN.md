# Überschussladen: Regelwerk (Entwurf 08.12.2026, umgesetzt als „Prognose-Plan“ am 09.12.2026)

Ziel: Auto so früh wie möglich mit Sonne laden, ohne den Hausakku zu belasten.
Akku: BYD HVS 10.2 (1 % ≈ 100 Wh). Auto lädt 2-phasig: 6 A ≈ 2,8 kW, 20 A ≈ 9 kW.

## Bleibt wie bisher (Flow v6)
- Priorität der Modi: Direkt > Solar > Zeitfenster > aus.
- §14a-Sperre: Wallbox aus, Limit 6 A.
- Nichts zu laden: 0 A, nach 60 min Wallbox aus; 5 min Einschaltsperre.
- Ohne Fahrzeug wird nicht geregelt. Solar liefert 0 A im Zeitfenster: Zeitladen.

## Neu (ersetzt 50/55 % Schutz, Bridge 90/95 %, 20 % Reserve, PV-Schwelle 1500 W)

1. **Sockel** (Brücke für Waschmaschine, Spülmaschine, Warmwasser): 35 %. Darunter lädt nur der Akku.
2. **Tagesziel Akku**: 95 % bis Ende der Solarzeit.
3. **Erwarteter Zuwachs** = Prognose Rest des Tages (vorsichtiger Wert `estimate10`) − erwarteter Hausverbrauch bis Abend.
4. **Mindestladung für den Autostart** = max(Sockel, Tagesziel − Zuwachs / 10,24 kWh). Viel Prognose: früher Start beim Sockel. Wenig Prognose: erst Akku füllen.
5. **Atmen**: Akku-Sollleistung = fehlende Energie bis Tagesziel / verbleibende Solarstunden, mindestens 500 W.
   Auto = PV − Haus − Akku-Sollleistung. Beide laden parallel.
6. **Puffer**: Wolken und kurze Verbraucher fängt der Akku ab (bis 1 kW Stützung, höchstens 30 min am Stück), solange er höchstens 5 % unter der Sollkurve und über dem Sockel liegt.
7. **Start**: 5 min lang verfügbare Leistung ≥ 2,8 kW (Stützung eingerechnet) und SoC ≥ Mindestladung.
8. **Pause**: 10 min unter 2,8 kW trotz Stützung, oder SoC unter Sockel.
9. **Stromstärke**: Schritte von 1 A, Totband 500 W.
10. **Keine Prognose verfügbar**: Mindestladung 80 %.

Rangfolge bei Überschuss: Haus > Akku-Sockel > Haushaltsgeräte/Warmwasser > Auto + Akku parallel > Einspeisung.

## Anwesenheit (gelernt)
Sensor `sensor.ev_auto_angesteckt` (100/0 %) schreibt seit 08.12.2026 mit: Wallbox-Status, bei ausgeschalteter Wallbox der Steckerstatus von Audi.
Je Wochentag und Stunde ergibt sich aus 12 Wochen eine Wahrscheinlichkeit. Sie wird in der Simulation angezeigt, steuert aber noch nichts.

## Offen
- Sockel, Tagesziel und Stützleistung sind Startwerte.
- Wärmepumpen-PV-Automationen konkurrieren um denselben Überschuss.
