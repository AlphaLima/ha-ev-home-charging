import re,sys
p='custom_components/ev_home_charging/www/ev_home_charging_panel.js'
s=open(p,encoding='utf-8',newline='').read()
nl='\r\n' if '\r\n' in s else '\n'
s=s.replace('\r\n','\n')
R=[]
def r(a,b,count=1):
    R.append((a,b,count))

# --- Kopf: Übersetzer
r("""const hhmm = (ms) => new Date(ms).toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' });
""","""/* Übersetzung: Schlüssel = deutscher Text (Platzhalter {0}, {1} …), Wörterbuch www/i18n/<sprache>.json; Deutsch braucht keines. */
const VER = new URL(import.meta.url).searchParams.get('v') || '';
let LOC = 'de-DE', DICT = {}, TPL = null;
const T = (s, ...a) => { let t = DICT[s] || s; a.forEach((v, i) => { t = t.split(`{${i}}`).join(v); }); return t; };
/** schon zusammengesetzten deutschen Text (Zahlen eingesetzt) über die Vorlagen des Wörterbuchs übersetzen */
const TM = (s) => {
  s = String(s ?? '');
  if (DICT[s]) return DICT[s];
  if (!TPL) {
    TPL = Object.keys(DICT).filter((k) => /\\{\\d\\}/.test(k)).sort((x, y) => y.length - x.length).map((k) => {
      const names = []; const re = k.replace(/[.*+?^$()|[\\]\\\\]/g, '\\\\$&').replace(/\\{(\\d)\\}/g, (m, d) => { names.push(Number(d)); return '(.+?)'; });
      return { k, names, re: new RegExp(`^${re}$`) };
    });
  }
  for (const t of TPL) { const m = s.match(t.re); if (m) { const a = []; t.names.forEach((n, i) => { a[n] = m[i + 1]; }); return T(t.k, ...a); } }
  return s;
};
const hhmm = (ms) => new Date(ms).toLocaleTimeString(LOC, { hour: '2-digit', minute: '2-digit' });
""")
r("Number(v).toLocaleString('de-DE',","Number(v).toLocaleString(LOC,")
r("new Date(ts * 1000).toLocaleString('de-DE',","new Date(ts * 1000).toLocaleString(LOC,")
r("new Date(s).toLocaleString('de-DE',","new Date(s).toLocaleString(LOC,")
# TABS
r("""const TABS = [['overview', 'Heute', 'home-outline'], ['plan', 'Plan', 'chart-line'], ['actual', 'Verlauf', 'chart-areaspline'], ['history', 'Protokoll', 'notebook-outline'], ['settings', 'Einstellungen', 'cog-outline']];""",
"""const TABS = [['overview', 'Heute', 'home-outline'], ['plan', 'Plan', 'chart-line'], ['actual', 'Verlauf', 'chart-areaspline'], ['history', 'Protokoll', 'notebook-outline'], ['settings', 'Einstellungen', 'cog-outline']];   // Beschriftung über T(l)""")
r("""mono = (t) => String(t ?? '').replace(/\\u2600\\ufe0f?/g, 'PV').replace(/\\u{1F50B}/gu, 'Akku').replace(/\\u26A1\\ufe0f?/g, 'Netz');""",
"""mono = (t) => String(t ?? '').replace(/\\u2600\\ufe0f?/g, 'PV').replace(/\\u{1F50B}/gu, T('Akku')).replace(/\\u26A1\\ufe0f?/g, T('Netz'));""")
# hass setter: Sprache laden
r("""  set hass(hass) {
    this._hass = hass;
""","""  async _loadLang() {
    this._langBusy = true;
    const l = String((this._hass.locale && this._hass.locale.language) || this._hass.language || 'de');
    const base = ({ no: 'nb', nn: 'nb', sh: 'hr' })[l.toLowerCase().split('-')[0]] || l.toLowerCase().split('-')[0];
    LOC = l; DICT = {}; TPL = null;
    if (base !== 'de') {
      const get = async (c) => { try { const x = await fetch(`/ev_home_charging_static/i18n/${c}.json?v=${VER}`); return x.ok ? await x.json() : null; } catch (e) { return null; } };
      DICT = (await get(base)) || (await get('en')) || {};
    }
    this._lang = l; this._langBusy = false; this._lastHtml = null;
    this._render(true);
  }

  set hass(hass) {
    this._hass = hass;
    const lg = String((hass.locale && hass.locale.language) || hass.language || 'de');
    if (this._lang !== lg) { if (!this._langBusy) this._loadLang(); return; }
""")

# ---- Diagramme
r("""class="ax">jetzt</text>`;""","""class="ax">${T('jetzt')}</text>`;""")
r("""'<div class="card">Noch keine Plandaten – der Regler braucht Messwerte (PV, Netz, Akku-Ladestand).</div>'""","""`<div class="card">${T('Noch keine Plandaten – der Regler braucht Messwerte (PV, Netz, Akku-Ladestand).')}</div>`""")
r("name: 'Akku Ist',","name: T('Akku Ist'),")
r("name: 'Akku Plan',","name: T('Akku Plan'),")
r("series.push({ name: 'PV', color: '#f6b73c', axis: 'L', pts: hist[src.pv] || [], fill: true });","series.push({ name: T('PV'), color: '#f6b73c', axis: 'L', pts: hist[src.pv] || [], fill: true });")
r("series.push({ name: 'Ladeleistung Auto', color: '#5b86c5', axis: 'L', pts: hist[this._ids.charge_power] || [], fill: true });\n    const marks","series.push({ name: T('Ladeleistung Auto'), color: '#5b86c5', axis: 'L', pts: hist[this._ids.charge_power] || [], fill: true });\n    const marks")
r("label: `Sockel ${fmt(p.base)} %` }","label: T('Sockel {0} %', fmt(p.base)) }")
r("label: `Mindestladung Autostart ${fmt(p.min_start)} %` }","label: T('Mindestladung Autostart {0} %', fmt(p.min_start)) }")
r("label: `Tagesziel ${fmt(p.day_target)} %` }","label: T('Tagesziel {0} %', fmt(p.day_target)) }")
r("startTxt = `Akku ist über der Mindestladung – das Auto startet, sobald ${fmt(p.start_avail_w)} W Überschuss 5 min anliegen.`;","startTxt = T('Akku ist über der Mindestladung – das Auto startet, sobald {0} W Überschuss 5 min anliegen.', fmt(p.start_avail_w));")
r("label: `Auto ab ca. ${hhmm(ts)}` });","label: T('Auto ab ca. {0}', hhmm(ts)) });")
r("startTxt = `Auto startet frühestens ca. ${hhmm(ts)} (wenn der Akku nach Plan die Mindestladung erreicht).`;","startTxt = T('Auto startet frühestens ca. {0} (wenn der Akku nach Plan die Mindestladung erreicht).', hhmm(ts));")
r("startTxt = 'Akku hat das Tagesziel – das Auto bekommt den Überschuss.';","startTxt = T('Akku hat das Tagesziel – das Auto bekommt den Überschuss.');")
r("label: `Zeitfenster ${p.window_start}`, dash","label: T('Zeitfenster {0}', p.window_start), dash")
r("label: `bis ${p.window_end}`, dash","label: T('bis {0}', p.window_end), dash")
r("""<div class="k">Ladeplanung heute ${p.enabled ? '' : '(Prognose-Plan aus – klassische Regeln)'}</div>""","""<div class="k">${T('Ladeplanung heute')} ${p.enabled ? '' : T('(Prognose-Plan aus – klassische Regeln)')}</div>""")
r("""<div class="k">PV-Prognose Rest heute</div>""","""<div class="k">${T('PV-Prognose Rest heute')}</div>""")
r("""<div class="sub">minus Hausverbrauch ${fmt(p.house_kwh, 1)} kWh = Zuwachs ${fmt(p.gain_kwh, 1)} kWh</div>""","""<div class="sub">${T('minus Hausverbrauch {0} kWh = Zuwachs {1} kWh', fmt(p.house_kwh, 1), fmt(p.gain_kwh, 1))}</div>""")
r("""<div class="k">Mindestladung Autostart</div>""","""<div class="k">${T('Mindestladung Autostart')}</div>""")
r("""<div class="sub">Akku jetzt ${fmt(p.soc)} % · Sockel ${fmt(p.base)} % · Ziel ${fmt(p.day_target)} %</div>""","""<div class="sub">${T('Akku jetzt {0} % · Sockel {1} % · Ziel {2} %', fmt(p.soc), fmt(p.base), fmt(p.day_target))}</div>""")
r("""<div class="k">Akku-Sollleistung</div>""","""<div class="k">${T('Akku-Sollleistung')}</div>""")
r("""<div class="sub">${fmt(p.hours_left, 1)} h bis ${fmt(p.end_hour)} Uhr · Kapazität ${fmt(p.batt_kwh, 2)} kWh</div>""","""<div class="sub">${T('{0} h bis {1} Uhr · Kapazität {2} kWh', fmt(p.hours_left, 1), fmt(p.end_hour), fmt(p.batt_kwh, 2))}</div>""")
# ---- Verlauf
r("name: 'Netz (+ Bezug)',","name: T('Netz (+ Bezug)'),")
r("name: 'Akku (+ entlädt)',","name: T('Akku (+ entlädt)'),")
r("series.push({ name: 'PV', color: '#f6b73c', axis: 'L', pts: hist[src.pv], fill: true });","series.push({ name: T('PV'), color: '#f6b73c', axis: 'L', pts: hist[src.pv], fill: true });")
r("series.push({ name: 'Ladeleistung Auto', color: '#5b86c5', axis: 'L', pts: hist[this._ids.charge_power] || [], fill: true });\n      if (src.soc)","series.push({ name: T('Ladeleistung Auto'), color: '#5b86c5', axis: 'L', pts: hist[this._ids.charge_power] || [], fill: true });\n      if (src.soc)")
r("name: 'Akku-Ladestand',","name: T('Akku-Ladestand'),")
r("name: 'Auto-Ladestand',","name: T('Auto-Ladestand'),")
r("""const cur = [['PV', src.pv, 1], ['Netz', src.grid, sg], ['Akku', src.batt, sb]]""","""const cur = [[T('PV'), src.pv, 1], [T('Netz'), src.grid, sg], [T('Akku'), src.batt, sb]]""")
r("""<div class="k">${n} jetzt</div>""","""<div class="k">${T('{0} jetzt', n)}</div>""")
r("""<div class="k">Ladeleistung jetzt</div>""","""<div class="k">${T('Ladeleistung jetzt')}</div>""")
r("""<div class="k" style="margin:0">Zeitraum</div>""","""<div class="k" style="margin:0">${T('Zeitraum')}</div>""")
r("""<div class="k">Ist-Werte</div>${hist ? this._chart('actual', { series, t0, t1: now, now }) : '<div class="sub">Lade Verlauf …</div>'}""","""<div class="k">${T('Ist-Werte')}</div>${hist ? this._chart('actual', { series, t0, t1: now, now }) : `<div class="sub">${T('Lade Verlauf …')}</div>`}""")
# ---- Rahmen
r("""<div class="card">Keine Entitäten von EV Home Charging gefunden. Ist die Integration eingerichtet?</div>""","""<div class="card">${T('Keine Entitäten von EV Home Charging gefunden. Ist die Integration eingerichtet?')}</div>""")
r("""<b>Dieser Reiter konnte nicht gezeichnet werden.</b>""","""<b>${T('Dieser Reiter konnte nicht gezeichnet werden.')}</b>""")
r("""aria-label="Menü">""","""aria-label="${T('Menü')}">""")
r("""<h1>Wallbox</h1>""","""<h1>${T('Wallbox')}</h1>""")
r("""<ha-icon icon="mdi:${i}"></ha-icon>${l}</button>`""","""<ha-icon icon="mdi:${i}"></ha-icon>${T(l)}</button>`""")
r("""? ' über Nacht' : ''}`;""","""? ' ' + T('über Nacht') : ''}`;""")
r("b2.querySelector('small').textContent = now ? 'Aus' : 'An';","b2.querySelector('small').textContent = now ? T('Aus') : T('An');")
# ---- Heute
r("""`Lädt · ${fmt(power / 1000, 1)} kW` : ({ direct: 'Direkt', solar: 'Solar', timed: 'Zeitplan', off: 'Aus' }[mode] || '–')""","""T('Lädt · {0} kW', fmt(power / 1000, 1)) : T({ direct: 'Direkt', solar: 'Solar', timed: 'Zeitplan', off: 'Aus' }[mode] || '–')""")
r("""(many ? 'Fahrzeug wird erkannt …' : (src.vehicles || [])[0]) || 'Auto';""","""(many ? T('Fahrzeug wird erkannt …') : (src.vehicles || [])[0]) || T('Auto');""")
r("""` · erkannt: ${vs.attributes.reason}`""","""` · ${T('erkannt: {0}', TM(vs.attributes.reason))}`""")
r("""title="${l} ${fmt(w)} W\"""","""title="${l} ${fmt(w)} W\"""")
r("""parts.push(`Direkt: lädt sofort mit ${amps} A bis ${fmt(target)} % – unabhängig von Sonne und Zeitplan.`);""","""parts.push(T('Direkt: lädt sofort mit {0} A bis {1} % – unabhängig von Sonne und Zeitplan.', amps, fmt(target)));""")
r("""parts.push('Solar: lädt mit PV-Überschuss.');""","""parts.push(T('Solar: lädt mit PV-Überschuss.'));""")
r("""parts.push(win ? `Zeitplan: lädt im Zeitfenster ${win} mit ${fmt(this._v('window_amps'))} A aus dem Netz${on('solar') ? ', wenn die Sonne nicht reicht' : ''}.` : 'Zeitplan: noch kein Zeitfenster eingestellt (Reiter Einstellungen).');""","""parts.push(win ? T('Zeitplan: lädt im Zeitfenster {0} mit {1} A aus dem Netz{2}.', win, fmt(this._v('window_amps')), on('solar') ? T(', wenn die Sonne nicht reicht') : '') : T('Zeitplan: noch kein Zeitfenster eingestellt (Reiter Einstellungen).'));""")
r("""parts.push('Alles aus: es wird nicht geladen.');""","""parts.push(T('Alles aus: es wird nicht geladen.'));""")
r("""<b>${label}</b><small>${on(k) ? 'An' : 'Aus'}</small>""","""<b>${T(label)}</b><small>${on(k) ? T('An') : T('Aus')}</small>""")
r("""<ha-icon icon="mdi:book-open-variant"></ha-icon> Ladebuch</button>""","""<ha-icon icon="mdi:book-open-variant"></ha-icon> ${T('Ladebuch')}</button>""")
r("""</ha-icon> Wallbox ${wbSw.state === 'on' ? 'an' : 'aus'}</button>""","""</ha-icon> ${wbSw.state === 'on' ? T('Wallbox an') : T('Wallbox aus')}</button>""")
r("""<div class="car-sub">Ziel <button class="stp" data-tsoc="-5" aria-label="Ladeziel senken">−</button><b class="tv">${fmt(target)}</b> %<button class="stp" data-tsoc="5" aria-label="Ladeziel erhöhen">+</button>""","""<div class="car-sub">${T('Ziel')} <button class="stp" data-tsoc="-5" aria-label="${T('Ladeziel senken')}">−</button><b class="tv">${fmt(target)}</b> %<button class="stp" data-tsoc="5" aria-label="${T('Ladeziel erhöhen')}">+</button>""")
r("""<div class="statusline">${esc(this._v('status') || '–')}</div>""","""<div class="statusline">${esc(TM(this._v('status') || '–'))}</div>""")
r("""<div class="stat"><small>Leistung</small>""","""<div class="stat"><small>${T('Leistung')}</small>""")
r("""<div class="stat"><small>Strom</small>""","""<div class="stat"><small>${T('Strom')}</small>""")
r("""<div class="stat"><small>Sitzung</small>""","""<div class="stat"><small>${T('Sitzung')}</small>""")
r("""${bar(pvW, '#f5a300', 'PV')}${bar(bW, '#22a559', 'Akku')}${bar(nW, '#4a7fd4', 'Netz')}""","""${bar(pvW, '#f5a300', T('PV'))}${bar(bW, '#22a559', T('Akku'))}${bar(nW, '#4a7fd4', T('Netz'))}""")
r("""<i style="background:#f5a300"></i>Sonne ${fmt(pvW)} W <i style="background:#22a559"></i>Akku ${fmt(bW)} W <i style="background:#4a7fd4"></i>Netz ${fmt(nW)} W""","""<i style="background:#f5a300"></i>${T('Sonne {0} W', fmt(pvW))} <i style="background:#22a559"></i>${T('Akku {0} W', fmt(bW))} <i style="background:#4a7fd4"></i>${T('Netz {0} W', fmt(nW))}""")
r("""<h2>Laden</h2>""","""<h2>${T('Laden')}</h2>""")
r("""<span>Direkt-Ladestrom</span><span class="stepper">""","""<span>${T('Direkt-Ladestrom')}</span><span class="stepper">""")
r("""${active ? '' : '<p class="hint">Nur beobachten: Die Integration verändert nichts an der Wallbox. Einschalten unter Einstellungen → Geräte &amp; Dienste → EV Home Charging → Konfigurieren („Ladesteuerung aktiv“).</p>'}`;""","""${active ? '' : `<p class="hint">${T('Nur beobachten: Die Integration verändert nichts an der Wallbox. Einschalten unter Einstellungen → Geräte &amp; Dienste → EV Home Charging → Konfigurieren („Ladesteuerung aktiv“).')}</p>`}`;""")
# ---- Einstellungen
r("""<h3><ha-icon icon="mdi:clock-outline"></ha-icon> Zeitfenster</h3>""","""<h3><ha-icon icon="mdi:clock-outline"></ha-icon> ${T('Zeitfenster')}</h3>""")
r("""<p class="hint">Der Schalter <b>Zeitplan</b> lädt in diesem Fenster aus dem Netz. Zusammen mit <b>Solar</b> wird nur nachgeladen, was die Sonne nicht schafft.</p>""","""<p class="hint">${T('Der Schalter <b>Zeitplan</b> lädt in diesem Fenster aus dem Netz. Zusammen mit <b>Solar</b> wird nur nachgeladen, was die Sonne nicht schafft.')}</p>""")
r("""<span>Lade-Zeitfenster</span>""","""<span>${T('Lade-Zeitfenster')}</span>""")
r("""aria-label="Lade-Start">""","""aria-label="${T('Lade-Start')}">""")
r("""aria-label="Lade-Ende">""","""aria-label="${T('Lade-Ende')}">""")
r("""<label>Von<input""","""<label>${T('Von')}<input""")
r("""<label>Bis<input""","""<label>${T('Bis')}<input""")
r("""${sld('window_amps', 'Ladestrom', 'A', 6, 20)}""","""${sld('window_amps', T('Ladestrom'), 'A', 6, 20)}""")
r("""<h3><ha-icon icon="mdi:car-multiple"></ha-icon> Fahrzeug</h3>""","""<h3><ha-icon icon="mdi:car-multiple"></ha-icon> ${T('Fahrzeug')}</h3>""")
r("""<p class="hint">Welches Auto lädt, wird automatisch erkannt (steigender Ladestand, Stecker, Standort). Die Fahrzeuge kommen aus Drive Energy Doc. Hier kannst du es von Hand festlegen.</p>""","""<p class="hint">${T('Welches Auto lädt, wird automatisch erkannt (steigender Ladestand, Stecker, Standort). Die Fahrzeuge kommen aus Drive Energy Doc. Hier kannst du es von Hand festlegen.')}</p>""")
r("""<span><b>Fahrzeug</b><small>Jetzt: ${esc(ca.sources.vehicle || 'noch unbekannt')}</small></span>""","""<span><b>${T('Fahrzeug')}</b><small>${T('Jetzt: {0}', esc(ca.sources.vehicle || T('noch unbekannt')))}</small></span>""")
r("""${esc(o === 'auto' ? 'Automatisch' : o)}""","""${esc(o === 'auto' ? T('Automatisch') : o)}""")
r("""<h3><ha-icon icon="mdi:car-electric-outline"></ha-icon> Auto</h3>""","""<h3><ha-icon icon="mdi:car-electric-outline"></ha-icon> ${T('Auto')}</h3>""")
r("""${sld('target_soc', 'Ladeziel', '%', 10, 100)}""","""${sld('target_soc', T('Ladeziel'), '%', 10, 100)}""")
r("""<p class="hint">Ab hier wird nicht mehr geladen (Direkt, Zeitfenster).</p>""","""<p class="hint">${T('Ab hier wird nicht mehr geladen (Direkt, Zeitfenster).')}</p>""")
r("""</ha-icon> Prognose-Plan ${p.enabled === false ? '<small>(Plan ist aus – klassische Regeln)</small>' : ''}</h3>""","""</ha-icon> ${T('Prognose-Plan')} ${p.enabled === false ? `<small>${T('(Plan ist aus – klassische Regeln)')}</small>` : ''}</h3>""")
r("""<p class="hint">Steuert, wann das Auto bei Sonne starten darf, ohne den Hausakku zu vernachlässigen.</p>""","""<p class="hint">${T('Steuert, wann das Auto bei Sonne starten darf, ohne den Hausakku zu vernachlässigen.')}</p>""")
r("""${num('base_soc', 'Akku-Sockel', 'Darunter lädt nur der Akku, das Auto startet nie.', '%', 1, 0, 90)}""","""${num('base_soc', T('Akku-Sockel'), T('Darunter lädt nur der Akku, das Auto startet nie.'), '%', 1, 0, 90)}""")
r("""${num('day_target_soc', 'Akku-Tagesziel', 'Soll der Akku bis zum Ende der Solarzeit erreichen.', '%', 1, 50, 100)}""","""${num('day_target_soc', T('Akku-Tagesziel'), T('Soll der Akku bis zum Ende der Solarzeit erreichen.'), '%', 1, 50, 100)}""")
r("""<span><b>Werte automatisch ermitteln</b><small>Hausverbrauch aus dem gelernten Verlauf (ohne Auto), Solar-Ende aus dem Sonnenuntergang. Die festen Werte darunter gelten nur als Rückfall.</small></span>""","""<span><b>${T('Werte automatisch ermitteln')}</b><small>${T('Hausverbrauch aus dem gelernten Verlauf (ohne Auto), Solar-Ende aus dem Sonnenuntergang. Die festen Werte darunter gelten nur als Rückfall.')}</small></span>""")
r("""${num('house_kwh', 'Hausverbrauch bis Abend (Rückfall)', `Jetzt genutzt: <b>${fmt(p.house_kwh, 1)} kWh</b> (${p.house_source === 'gelernt' ? 'gelernt' : 'fester Wert' + (this._v('auto_values') === 'on' ? ', noch zu wenig Daten – es lernt täglich' : '')}).`, 'kWh', 0.5, 0, 50)}""","""${num('house_kwh', T('Hausverbrauch bis Abend (Rückfall)'), T('Jetzt genutzt: <b>{0} kWh</b> ({1}).', fmt(p.house_kwh, 1), p.house_source === 'gelernt' ? T('gelernt') : T('fester Wert') + (this._v('auto_values') === 'on' ? T(', noch zu wenig Daten – es lernt täglich') : '')), 'kWh', 0.5, 0, 50)}""")
r("""${num('solar_end_hour', 'Ende der Solarzeit (Rückfall)', `Jetzt genutzt: <b>${fmt(p.end_hour, 1)} Uhr</b> (${p.end_source === 'Sonne' ? 'aus dem Sonnenuntergang' : 'fester Wert'}).`, 'Uhr', 1, 12, 23)}""","""${num('solar_end_hour', T('Ende der Solarzeit (Rückfall)'), T('Jetzt genutzt: <b>{0} Uhr</b> ({1}).', fmt(p.end_hour, 1), p.end_source === 'Sonne' ? T('aus dem Sonnenuntergang') : T('fester Wert')), T('Uhr'), 1, 12, 23)}""")
r("""${num('forecast_min_kwh', 'Prognose-Minimum', 'Nur klassische Regeln: Start erst ab so viel Rest-Prognose.', 'kWh', 0.5, 0, 100)}""","""${num('forecast_min_kwh', T('Prognose-Minimum'), T('Nur klassische Regeln: Start erst ab so viel Rest-Prognose.'), 'kWh', 0.5, 0, 100)}""")
r("""<p class="hint">Entitäten, Preise, Takt und Vorrang-Verbraucher: Einstellungen → Geräte &amp; Dienste → EV Home Charging → Konfigurieren.</p>`;""","""<p class="hint">${T('Entitäten, Preise, Takt und Vorrang-Verbraucher: Einstellungen → Geräte &amp; Dienste → EV Home Charging → Konfigurieren.')}</p>`;""")
# ---- Protokoll
r("""<h3>Letzte Ladesitzungen</h3>""","""<h3>${T('Letzte Ladesitzungen')}</h3>""")
r("""<small>Sonne ${fmt(x.pv_kwh, 1)} · Akku ${fmt(x.battery_kwh, 1)} · Netz ${fmt(x.grid_kwh, 1)} kWh</small></div>`).join('') || '<p class="hint">Noch keine Sitzung.</p>'}""","""<small>${T('Sonne {0} · Akku {1} · Netz {2} kWh', fmt(x.pv_kwh, 1), fmt(x.battery_kwh, 1), fmt(x.grid_kwh, 1))}</small></div>`).join('') || `<p class="hint">${T('Noch keine Sitzung.')}</p>`}""")
r("""<h3>Logbuch</h3>""","""<h3>${T('Logbuch')}</h3>""")
r("""<b>${esc(e.name)}</b><span>${esc(mono(e.message))}</span></div>`).join('') || '<p class="hint">Noch keine Einträge.</p>'}""","""<b>${esc(TM(e.name))}</b><span>${esc(mono(TM(e.message)))}</span></div>`).join('') || `<p class="hint">${T('Noch keine Einträge.')}</p>`}""")
r("""<h3>Technik: Regler${active ? '' : ' (beobachtet)'}</h3>""","""<h3>${T('Technik: Regler')}${active ? '' : ' ' + T('(beobachtet)')}</h3>""")
r("""<p class="hint">${esc(MODE_TEXT[ca.mode] || ca.mode || '–')} – ${esc(ca.reason || '')}<br>Entscheidung ${fmt(this._v('controller_amps'))} A · Überschuss ${fmt(ca.surplus_w)} W${ca.reference_a != null ? ` · Referenz (Node-RED) ${fmt(ca.reference_a)} A` : ''} · Mischpreis ${fmt(this._v('mix_price'), 3)} €/kWh</p></div>`;""","""<p class="hint">${esc(T(MODE_TEXT[ca.mode] || ca.mode || '–'))} – ${esc(TM(ca.reason || ''))}<br>${T('Entscheidung {0} A · Überschuss {1} W', fmt(this._v('controller_amps')), fmt(ca.surplus_w))}${ca.reference_a != null ? ` · ${T('Referenz (Node-RED) {0} A', fmt(ca.reference_a))}` : ''} · ${T('Mischpreis {0} €/kWh', fmt(this._v('mix_price'), 3))}</p></div>`;""")

bad=0
for a,b,c in R:
    n=s.count(a)
    if n!=c:
        print('FEHLT' if n==0 else 'MEHRFACH',n,a[:90].replace('\n','|')); bad+=1; continue
    s=s.replace(a,b)
if bad:
    print(bad,'Fehler, nichts geschrieben'); sys.exit(1)
open(p,'w',encoding='utf-8',newline='').write(s.replace('\n',nl))
print('ok',len(R))
