/* EV Home Charging – Panel (Seitenleiste). Ohne Abhängigkeiten, liest nur Entitäten der Integration. */
const DOMAIN = 'ev_home_charging';
const MODE_TEXT = {
  solar: 'Laden mit Überschuss', solar_bridge: 'Laden, Akku überbrückt', batt_protect: 'Pause: Akku-Schutz',
  solar_wait: 'Warten auf Sonne', solar_batt_wait: 'Pause: Akku füllt sich', restart_guard: 'Einschaltsperre',
  pv_off_timer: 'PV zu schwach', p14a: '§14a-Sperre', off: 'Wallbox aus', direkt: 'Direkt',
  forecast_low: 'Warten: Prognose zu schwach', plan_soc_wait: 'Warten: Akku füllen',
  priority_wait: 'Warten: Verbraucher mit Vorrang', timed: 'Laden im Zeitfenster', timed_wait: 'Zeitplan: wartet auf Zeitfenster',
};

const TABS = [['overview', 'Heute', 'home-outline'], ['plan', 'Plan', 'chart-line'], ['actual', 'Verlauf', 'chart-areaspline'], ['history', 'Protokoll', 'notebook-outline'], ['settings', 'Einstellungen', 'cog-outline']];   // Beschriftung über T(l)
/* Übersetzung: Schlüssel = deutscher Text (Platzhalter {0}, {1} …), Wörterbuch www/i18n/<sprache>.json; Deutsch braucht keines. */
const VER = new URL(import.meta.url).searchParams.get('v') || '';
let LOC = 'de-DE', DICT = {}, TPL = null;
const T = (s, ...a) => { let t = DICT[s] || s; a.forEach((v, i) => { t = t.split(`{${i}}`).join(v); }); return t; };
/** schon zusammengesetzten deutschen Text (Zahlen eingesetzt) über die Vorlagen des Wörterbuchs übersetzen */
const TM = (s) => {
  s = String(s ?? '');
  if (DICT[s]) return DICT[s];
  if (!TPL) {
    TPL = Object.keys(DICT).filter((k) => /\{\d\}/.test(k)).sort((x, y) => y.length - x.length).map((k) => {
      const names = []; const re = k.replace(/[.*+?^$()|[\]\\]/g, '\\$&').replace(/\{(\d)\}/g, (m, d) => { names.push(Number(d)); return '(.+?)'; });
      return { k, names, re: new RegExp(`^${re}$`) };
    });
  }
  for (const t of TPL) { const m = s.match(t.re); if (m) { const a = []; t.names.forEach((n, i) => { a[n] = TM(m[i + 1]); }); return T(t.k, ...a); } }
  return s;
};
const hhmm = (ms) => new Date(ms).toLocaleTimeString(LOC, { hour: '2-digit', minute: '2-digit' });

const fmt = (v, d = 0) => (v == null || v === '' || isNaN(Number(v)) ? '–'
  : Number(v).toLocaleString(LOC, { minimumFractionDigits: d, maximumFractionDigits: d }));
/** bunte Emojis aus Logbuchtexten durch Wörter ersetzen (nur Schwarz-Weiß-Darstellung) */
const mono = (t) => String(t ?? '').replace(/\u2600\ufe0f?/g, 'PV').replace(/\u{1F50B}/gu, T('Akku')).replace(/\u26A1\ufe0f?/g, T('Netz'));
const esc = (t) => String(t ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const when = (ts) => (ts ? new Date(ts * 1000).toLocaleString(LOC, { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) : '–');
const whenIso = (s) => (s ? new Date(s).toLocaleString(LOC, { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) : '');

class EvHomeChargingPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: 'open' });
    this._ids = null;
  }

  async _loadLang() {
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
    if (this.shadowRoot?.activeElement?.matches?.('input')) return;   // nicht mitten in der Eingabe neu zeichnen
    // Diagramm-Tabs nur alle 5 s neu zeichnen (sonst flackert die Anzeige beim Überfahren)
    // Klicks gehen verloren, wenn die Seite zwischen Drücken und Loslassen neu gezeichnet wird: nie währenddessen,
    // und höchstens alle 2 s (Übersicht) bzw. 5 s (Diagramme)
    if (this._down) return;
    const gap = (this._tab || 'overview') === 'overview' ? 2000 : 5000;
    if (Date.now() - (this._lastRender || 0) < gap) return;
    this._render();
  }
  connectedCallback() {
    if (this._wired) return;
    this._wired = true;
    const dn = () => { this._down = true; };
    const up = () => { setTimeout(() => { this._down = false; }, 50); };
    this.shadowRoot.addEventListener('pointerdown', dn);
    window.addEventListener('pointerup', up);
    window.addEventListener('pointercancel', up);
  }
  set narrow(v) { this._narrow = v; }
  set panel(v) { this._panel = v; }

  /** Entitäten der Integration nach translation_key finden (Rückfall: Teil der Entity-ID). */
  _find() {
    const h = this._hass, ids = {};
    for (const [id, e] of Object.entries(h.entities || {})) {
      if (e.platform === DOMAIN && e.translation_key) ids[e.translation_key] = id;
    }
    return ids;
  }
  _s(key) { const id = this._ids[key]; return id ? this._hass.states[id] : undefined; }
  _v(key) {
    const o = this._opt && this._opt[key], s = this._s(key);
    if (o) {   // gerade gesetzter Wert gilt, bis HA ihn bestätigt (höchstens 8 s), damit nichts zurückspringt
      if ((s && Number(s.state) === o.v) || Date.now() - o.t > 8000) delete this._opt[key]; else return String(o.v);
    }
    return s && !['unknown', 'unavailable'].includes(s.state) ? s.state : null;
  }
  _call(domain, service, data) { this._hass.callService(domain, service, data); }
  /** Zahl setzen: sofort anzeigen (vorläufig) und an HA schicken. */
  _setNum(key, v) {
    (this._opt = this._opt || {})[key] = { v, t: Date.now() };
    this._call('number', 'set_value', { entity_id: this._ids[key], value: v });
  }

  /** Fahrzeugbild: hochgeladene Datei (signierter Link, 1 h gültig) oder Bild-Entität. */
  _carImage(src) {
    const f = src.car_image_file;
    if (f) {
      const c = this._imgSig;
      if (c && c.file === f && Date.now() - c.at < 50 * 60000) return c.url;
      if (!c || c.file !== f || !c.busy) {
        this._imgSig = { file: f, at: c ? c.at : 0, url: c && c.file === f ? c.url : null, busy: true };
        this._hass.callWS({ type: 'auth/sign_path', path: `${src.car_image_prefix || '/api/ev_home_charging/car_image'}/${f}`, expires: 3600 })
          .then((r) => { this._imgSig = { file: f, at: Date.now(), url: r.path }; this._render(true); })
          .catch(() => { this._imgSig = { file: f, at: Date.now() - 49 * 60000, url: null }; });
      }
      return this._imgSig.url;
    }
    return src.car_image && this._hass.states[src.car_image]?.attributes?.entity_picture;
  }

  /** Verlauf aus der HA-Historie holen (zwischengespeichert, alle 60 s neu). */
  _history(ids, hours) {
    const key = `${hours}|${ids.join(',')}`;
    const c = (this._hist = this._hist || {});
    const e = c[key];
    if (e && Date.now() - e.at < 60000) return e.data;
    if (!e || !e.busy) {
      c[key] = { ...(e || {}), busy: true, at: e ? e.at : 0 };
      const end = new Date(), start = new Date(end.getTime() - hours * 3600000);
      this._hass.callWS({
        type: 'history/history_during_period', start_time: start.toISOString(), end_time: end.toISOString(),
        entity_ids: ids, include_start_time_state: true, significant_changes_only: false,
        minimal_response: true, no_attributes: true,
      }).then((res) => {
        const out = {};
        for (const id of ids) {
          out[id] = (res[id] || []).map((d) => {
            const t = (d.lu ?? d.lc ?? d.last_updated ?? d.last_changed);
            const ms = typeof t === 'number' ? t * 1000 : Date.parse(t);
            return [Number.isFinite(ms) ? ms : start.getTime(), Number(d.s ?? d.state)];
          }).filter((p) => Number.isFinite(p[1]));
        }
        c[key] = { at: Date.now(), data: out };
        this._render(true);
      }).catch(() => { c[key] = { at: Date.now(), data: {} }; });
    }
    return e ? e.data : null;
  }

  /** Linien-Diagramm als SVG. series: {name,color,axis:'L'|'R',pts:[[ms,v]],dash,fill}; marks: waagrechte Linien. */
  _chart(id, { series, marks = [], t0, t1, now, unitL = 'W', vlines = [] }) {
    const W = 900, H = 320, m = { l: 52, r: 44, t: 12, b: 26 };
    const all = (ax) => series.filter((x) => x.axis === ax).flatMap((x) => x.pts.map((p) => p[1]));
    const lv = all('L');
    let lmin = Math.min(0, ...lv, 0), lmax = Math.max(...lv, 1000);
    lmax = Math.ceil(lmax / 1000) * 1000; lmin = lmin < 0 ? Math.floor(lmin / 1000) * 1000 : 0;
    const X = (t) => m.l + ((t - t0) / (t1 - t0)) * (W - m.l - m.r);
    const YL = (v) => m.t + (1 - (v - lmin) / (lmax - lmin)) * (H - m.t - m.b);
    const YR = (v) => m.t + (1 - v / 100) * (H - m.t - m.b);
    const Y = (ax, v) => (ax === 'R' ? YR(v) : YL(v));
    let g = '';
    for (let i = 0; i <= 4; i++) {
      const y = m.t + (i / 4) * (H - m.t - m.b);
      g += `<line x1="${m.l}" x2="${W - m.r}" y1="${y}" y2="${y}" class="gl"/>`
        + `<text x="${m.l - 6}" y="${y + 4}" class="ax" text-anchor="end">${fmt(lmax - (i / 4) * (lmax - lmin))}</text>`
        + `<text x="${W - m.r + 6}" y="${y + 4}" class="ax">${fmt(100 - i * 25)}%</text>`;
    }
    const step = (t1 - t0) > 30 * 3600000 ? 6 : (t1 - t0) > 12 * 3600000 ? 3 : 1;
    const first = new Date(t0); first.setMinutes(0, 0, 0);
    for (let t = first.getTime(); t <= t1; t += step * 3600000) {
      if (t < t0) continue;
      g += `<line x1="${X(t)}" x2="${X(t)}" y1="${m.t}" y2="${H - m.b}" class="gl v"/><text x="${X(t)}" y="${H - 8}" class="ax" text-anchor="middle">${hhmm(t)}</text>`;
    }
    g += `<text x="${m.l}" y="9" class="ax">${unitL}</text>`;
    for (const k of marks) g += `<line x1="${m.l}" x2="${W - m.r}" y1="${Y(k.axis, k.val)}" y2="${Y(k.axis, k.val)}" stroke="${k.color}" stroke-dasharray="2 4" class="mk"/>`
      + `<text x="${m.l + 4}" y="${Y(k.axis, k.val) - 3}" class="ax" fill="${k.color}">${esc(k.label)}</text>`;
    for (const v of vlines) if (v.t >= t0 && v.t <= t1) g += `<line x1="${X(v.t)}" x2="${X(v.t)}" y1="${m.t}" y2="${H - m.b}" stroke="${v.color}" stroke-dasharray="${v.dash || '5 4'}" class="mk"/>`
      + `<text x="${X(v.t) + 4}" y="${m.t + 10}" class="ax" fill="${v.color}">${esc(v.label)}</text>`;
    for (const sr of series) {
      const pts = sr.pts.filter((p) => p[0] <= t1).map((p) => [Math.max(p[0], t0), p[1]]);
      if (pts.length < 1) continue;
      // Treppenlinie: Wert gilt, bis der nächste kommt
      let d = ''; let prev = null;
      for (const [t, v] of pts) { d += prev === null ? `M${X(t)},${Y(sr.axis, v)}` : `L${X(t)},${Y(sr.axis, prev)}L${X(t)},${Y(sr.axis, v)}`; prev = v; }
      if (!sr.noTail && sr.pts.length && pts[pts.length - 1][0] < Math.min(now, t1)) d += `L${X(Math.min(now, t1))},${Y(sr.axis, prev)}`;
      if (sr.fill) g += `<path d="${d}L${X(Math.min(now, t1))},${Y(sr.axis, 0)}L${X(pts[0][0])},${Y(sr.axis, 0)}Z" fill="${sr.color}" opacity=".18"/>`;
      g += `<path d="${d}" fill="none" stroke="${sr.color}" stroke-width="2" ${sr.dash ? `stroke-dasharray="${sr.dash}"` : ''}/>`;
    }
    if (now >= t0 && now <= t1) g += `<line x1="${X(now)}" x2="${X(now)}" y1="${m.t}" y2="${H - m.b}" class="now"/><text x="${X(now) + 3}" y="${H - m.b - 4}" class="ax">${T('jetzt')}</text>`;
    this._charts = this._charts || {};
    this._charts[id] = { series, t0, t1, W, m };
    const legend = series.map((x) => `<span><i style="background:${x.color}"></i>${esc(x.name)}${x.axis === 'R' ? ' (%)' : ''}</span>`).join('');
    return `<div class="chart" data-chart="${id}"><svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">${g}<line class="cur" y1="${m.t}" y2="${H - m.b}" x1="0" x2="0" style="display:none"/></svg>
      <div class="tip" style="display:none"></div></div><div class="legend2">${legend}</div>`;
  }

  /** Fadenkreuz: beim Überfahren Werte aller Linien zeigen. */
  _hover(sr) {
    sr.querySelectorAll('.chart').forEach((el) => {
      const cfg = (this._charts || {})[el.dataset.chart];
      if (!cfg) return;
      const svg = el.querySelector('svg'), cur = svg.querySelector('.cur'), tip = el.querySelector('.tip');
      const move = (ev) => {
        const r = svg.getBoundingClientRect();
        const px = ((ev.clientX - r.left) / r.width) * cfg.W;
        const t = cfg.t0 + ((px - cfg.m.l) / (cfg.W - cfg.m.l - cfg.m.r)) * (cfg.t1 - cfg.t0);
        if (t < cfg.t0 || t > cfg.t1) { cur.style.display = tip.style.display = 'none'; return; }
        const rows = cfg.series.map((x) => {
          let v = null; for (const p of x.pts) { if (p[0] <= t) v = p[1]; else break; }
          if (v === null) return '';
          return `<div><i style="background:${x.color}"></i>${esc(x.name)}: <b>${fmt(v, x.axis === 'R' ? 0 : 0)}${x.axis === 'R' ? ' %' : ' W'}</b></div>`;
        }).join('');
        cur.setAttribute('x1', px); cur.setAttribute('x2', px); cur.style.display = '';
        tip.innerHTML = `<div class="tt">${hhmm(t)}</div>${rows}`;
        tip.style.display = '';
        tip.style.left = `${Math.min((px / cfg.W) * 100, 70)}%`;
      };
      el.addEventListener('pointermove', move);
      el.addEventListener('pointerdown', move);
      el.addEventListener('pointerleave', () => { cur.style.display = tip.style.display = 'none'; });
    });
  }

  _num(id) { const s = id && this._hass.states[id]; const v = s ? Number(s.state) : NaN; return Number.isFinite(v) ? v : null; }

  _planHtml(ca) {
    const p = ca.plan, src = ca.sources || {};
    if (!p) return `<div class="card">${T('Noch keine Plandaten – der Regler braucht Messwerte (PV, Netz, Akku-Ladestand).')}</div>`;
    const now = Date.now();
    const d0 = new Date(); d0.setHours(6, 0, 0, 0);
    const t0 = d0.getTime(), d1 = new Date(); d1.setHours(p.end_hour, 0, 0, 0);
    const t1 = Math.max(d1.getTime(), now + 3600000);
    const ids = [src.soc, this._ids.charge_power, src.pv].filter(Boolean);
    const hist = this._history(ids, Math.max(1, Math.ceil((now - t0) / 3600000) + 1)) || {};
    const series = [];
    if (src.soc) series.push({ name: T('Akku Ist'), color: '#3aa675', axis: 'R', pts: hist[src.soc] || [] });
    const target = Math.max(p.day_target, p.soc);
    series.push({ name: T('Akku Plan'), color: '#3aa675', axis: 'R', dash: '6 4', noTail: true, pts: [[now, p.soc], [t1, target]] });
    if (src.pv) series.push({ name: T('PV'), color: '#f6b73c', axis: 'L', pts: hist[src.pv] || [], fill: true });
    series.push({ name: T('Ladeleistung Auto'), color: '#5b86c5', axis: 'L', pts: hist[this._ids.charge_power] || [], fill: true });
    const marks = [
      { axis: 'R', val: p.base, color: '#c62828', label: T('Sockel {0} %', fmt(p.base)) },
      { axis: 'R', val: p.min_start, color: '#ef8a17', label: T('Mindestladung Autostart {0} %', fmt(p.min_start)) },
      { axis: 'R', val: p.day_target, color: '#8a8a8a', label: T('Tagesziel {0} %', fmt(p.day_target)) },
    ];
    const vlines = [];
    let startTxt;
    if (p.soc >= p.min_start) startTxt = T('Akku ist über der Mindestladung – das Auto startet, sobald {0} W Überschuss 5 min anliegen.', fmt(p.start_avail_w));
    else if (p.soc < p.day_target) {
      const ts = now + ((p.min_start - p.soc) / (p.day_target - p.soc)) * (t1 - now);
      vlines.push({ t: ts, color: '#ef8a17', label: T('Auto ab ca. {0}', hhmm(ts)) });
      startTxt = T('Auto startet frühestens ca. {0} (wenn der Akku nach Plan die Mindestladung erreicht).', hhmm(ts));
    } else startTxt = T('Akku hat das Tagesziel – das Auto bekommt den Überschuss.');
    if (p.window_start && p.window_end) {
      const [a, b] = [p.window_start, p.window_end].map((x) => { const [h, mi] = x.split(':').map(Number); const d = new Date(); d.setHours(h, mi, 0, 0); return d.getTime(); });
      vlines.push({ t: a, color: '#7b5ea7', label: T('Zeitfenster {0}', p.window_start), dash: '2 3' });
      if (b > a) vlines.push({ t: b, color: '#7b5ea7', label: T('bis {0}', p.window_end), dash: '2 3' });
    }
    return `<div class="card"><div class="k">${T('Ladeplanung heute')} ${p.enabled ? '' : T('(Prognose-Plan aus – klassische Regeln)')}</div>
      ${this._chart('plan', { series, marks, t0, t1, now, vlines })}
      <div class="sub">${esc(startTxt)}</div></div>
      <div class="grid">
        <div class="card"><div class="k">${T('PV-Prognose Rest heute')}</div><div class="big">${fmt(p.forecast_kwh, 1)} <small>kWh</small></div>
          <div class="sub">${T('minus Hausverbrauch {0} kWh = Zuwachs {1} kWh', fmt(p.house_kwh, 1), fmt(p.gain_kwh, 1))}</div></div>
        <div class="card"><div class="k">${T('Mindestladung Autostart')}</div><div class="big">${fmt(p.min_start)} <small>%</small></div>
          <div class="sub">${T('Akku jetzt {0} % · Sockel {1} % · Ziel {2} %', fmt(p.soc), fmt(p.base), fmt(p.day_target))}</div></div>
        <div class="card"><div class="k">${T('Akku-Sollleistung')}</div><div class="big">${fmt(p.batt_target_w)} <small>W</small></div>
          <div class="sub">${T('{0} h bis {1} Uhr · Kapazität {2} kWh', fmt(p.hours_left, 1), fmt(p.end_hour), fmt(p.batt_kwh, 2))}</div></div>
      </div>`;
  }

  _actualHtml(ca) {
    const src = ca.sources || {};
    const range = this._range || 24;
    const now = Date.now(), t0 = now - range * 3600000;
    const sg = src.grid_sign || 1, sb = src.batt_sign || 1;
    const ids = [src.pv, src.grid, src.batt, this._ids.charge_power, src.soc, src.car_soc].filter(Boolean);
    const hist = this._history(ids, range);
    const sc = (pts, f) => (pts || []).map(([t, v]) => [t, v * f]);
    const series = [];
    if (hist) {
      if (src.pv) series.push({ name: T('PV'), color: '#f6b73c', axis: 'L', pts: hist[src.pv], fill: true });
      if (src.grid) series.push({ name: T('Netz (+ Bezug)'), color: '#8b5cf6', axis: 'L', pts: sc(hist[src.grid], sg) });
      if (src.batt) series.push({ name: T('Akku (+ entlädt)'), color: '#3aa675', axis: 'L', pts: sc(hist[src.batt], sb) });
      series.push({ name: T('Ladeleistung Auto'), color: '#5b86c5', axis: 'L', pts: hist[this._ids.charge_power] || [], fill: true });
      if (src.soc) series.push({ name: T('Akku-Ladestand'), color: '#2e7d32', axis: 'R', dash: '5 3', pts: hist[src.soc] });
      if (src.car_soc) series.push({ name: T('Auto-Ladestand'), color: '#c2410c', axis: 'R', dash: '5 3', pts: hist[src.car_soc] });
    }
    const cur = [[T('PV'), src.pv, 1], [T('Netz'), src.grid, sg], [T('Akku'), src.batt, sb]]
      .map(([n, id, f]) => `<div class="card"><div class="k">${T('{0} jetzt', n)}</div><div class="big">${fmt(this._num(id) == null ? null : this._num(id) * f)} <small>W</small></div></div>`).join('')
      + `<div class="card"><div class="k">${T('Ladeleistung jetzt')}</div><div class="big">${fmt(this._v('charge_power'))} <small>W</small></div></div>`;
    return `<div class="row" style="margin-bottom:8px"><div class="k" style="margin:0">${T('Zeitraum')}</div><div>${[6, 24, 48].map((h) => `<button class="${range === h ? 'sel' : ''}" data-range="${h}">${h} h</button>`).join(' ')}</div></div>
      <div class="card"><div class="k">${T('Ist-Werte')}</div>${hist ? this._chart('actual', { series, t0, t1: now, now }) : `<div class="sub">${T('Lade Verlauf …')}</div>`}</div>
      <div class="grid">${cur}</div>`;
  }

  _render(force) {
    if (!this._hass) return;
    this._lastRender = Date.now();
    this._ids = this._find();
    const sr = this.shadowRoot;
    if (!Object.keys(this._ids).length) {
      sr.innerHTML = `<style>${CSS}</style><div class="wrap"><div class="card">${T('Keine Entitäten von EV Home Charging gefunden. Ist die Integration eingerichtet?')}</div></div>`;
      return;
    }
    const ca = this._s('controller_amps')?.attributes || {};
    const tab = this._tab || 'overview';
    let body;
    try {
      body = { overview: () => this._overviewHtml(ca), plan: () => this._planHtml(ca), actual: () => this._actualHtml(ca),
        history: () => this._historyHtml(ca), settings: () => this._settingsHtml(ca) }[tab]();
    } catch (err) {
      console.error('EV Home Charging Panel', err);
      body = `<div class="card"><b>${T('Dieser Reiter konnte nicht gezeichnet werden.')}</b><div class="sub">${esc(String(err && err.message || err))}</div></div>`;
    }
    const html = `<style>${CSS}</style>
    <div class="wrap">
      <header>${this._narrow ? `<button class="menu" data-menu aria-label="${T('Menü')}"><ha-icon icon="mdi:menu"></ha-icon></button>` : ''}<h1>${T('Wallbox')}</h1></header>
      <nav class="tabs">${TABS.map(([k, l, i]) => `<button class="${tab === k ? 'sel' : ''}" data-tab="${k}"><ha-icon icon="mdi:${i}"></ha-icon>${T(l)}</button>`).join('')}</nav>
      ${body}
    </div>`;
    if (html === this._lastHtml) return;   // nichts geändert: DOM nicht anfassen
    this._lastHtml = html;
    sr.innerHTML = html;
    sr.querySelector('[data-menu]')?.addEventListener('click', () =>
      this.dispatchEvent(new CustomEvent('hass-toggle-menu', { bubbles: true, composed: true })));
    sr.querySelectorAll('[data-tab]').forEach((b2) => b2.addEventListener('click', () => { this._tab = b2.dataset.tab; this._render(true); window.scrollTo?.(0, 0); }));
    sr.querySelectorAll('[data-range]').forEach((b2) => b2.addEventListener('click', () => { this._range = Number(b2.dataset.range); this._render(true); }));
    this._hover(sr);
    sr.querySelectorAll('[data-time]').forEach((i) => i.addEventListener('change', () => {
      if (i.value) this._call('time', 'set_value', { entity_id: this._ids[i.dataset.time], time: `${i.value}:00` });
    }));
    sr.querySelectorAll('[data-num]').forEach((i) => i.addEventListener('change', () => {
      if (i.value !== '') this._setNum(i.dataset.num, Number(i.value));
    }));
    const toT = (m) => `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`;
    const bar = () => {
      const r = (k) => sr.querySelector(`[data-wr=${k}]`);
      if (!r('window_start')) return;
      const a = Number(r('window_start').value), b = Number(r('window_end').value);
      const parts = a <= b ? [[a, b]] : [[a, 1440], [0, b]];
      sr.querySelector('[data-fill]').innerHTML = parts.map(([x, y]) => `<i style="left:${x / 14.4}%;width:${(y - x) / 14.4}%"></i>`).join('');
      const len = (b - a + 1440) % 1440;
      sr.querySelector('[data-len]').textContent = `${Math.floor(len / 60)} h${len % 60 ? ' ' + (len % 60) + ' min' : ''}${a > b ? ' ' + T('über Nacht') : ''}`;
    };
    bar();
    sr.querySelectorAll('[data-wr]').forEach((r) => {
      const t = sr.querySelector(`[data-time=${r.dataset.wr}]`);
      r.addEventListener('input', () => { t.value = toT(Number(r.value)); bar(); });
      r.addEventListener('change', () => { this._call('time', 'set_value', { entity_id: this._ids[r.dataset.wr], time: `${t.value}:00` }); r.blur(); });
    });
    sr.querySelectorAll('[data-time]').forEach((t) => t.addEventListener('change', () => {
      const r = sr.querySelector(`[data-wr=${t.dataset.time}]`);
      if (r && t.value) { r.value = t.value.split(':').reduce((h, m) => h * 60 + Number(m)); bar(); }
    }));
    sr.querySelectorAll('[data-slide]').forEach((r) => {
      const o = r.nextElementSibling, u = o.textContent.split(' ').pop();
      r.addEventListener('input', () => { o.textContent = `${r.value} ${u}`; });
      r.addEventListener('change', () => { this._setNum(r.dataset.slide, Number(r.value)); r.blur(); });
    });
    sr.querySelectorAll('[data-select]').forEach((c) => c.addEventListener('change', () =>
      this._call('select', 'select_option', { entity_id: this._ids[c.dataset.select], option: c.value })));
    sr.querySelectorAll('[data-sw]').forEach((c) => c.addEventListener('change', () =>
      this._call('switch', c.checked ? 'turn_on' : 'turn_off', { entity_id: this._ids[c.dataset.sw] })));
    sr.querySelector('[data-book]')?.addEventListener('click', (e) => {
      history.pushState(null, '', `/drive-energy-doc?vehicle=${encodeURIComponent(e.currentTarget.dataset.book)}`);
      window.dispatchEvent(new CustomEvent('location-changed'));
    });
    sr.querySelector('[data-wb]')?.addEventListener('click', () => {
      const id = (ca.sources || {}).power_switch;
      if (id) this._call('homeassistant', 'toggle', { entity_id: id });
    });
    sr.querySelectorAll('[data-flag]').forEach((b2) => b2.addEventListener('click', () => {
      const k = b2.dataset.flag, now = b2.classList.contains('sel');
      b2.classList.toggle('sel', !now); b2.querySelector('small').textContent = now ? T('Aus') : T('An');   // sofort sichtbar
      this._call('switch', now ? 'turn_off' : 'turn_on', { entity_id: this._ids['mode_' + k] });
      this._lastRender = 0; this._lastHtml = null;
    }));
    sr.querySelectorAll('[data-tsoc]').forEach((b2) => b2.addEventListener('click', () => {
      const tv = sr.querySelector('.tv');
      const cur = Number(tv.textContent) || 80;   // immer auf die nächste 5er-Stufe (Auto-Limit hat 5-%-Schritte)
      const v = Math.min(100, Math.max(10, Number(b2.dataset.tsoc) > 0 ? (Math.floor(cur / 5) + 1) * 5 : (Math.ceil(cur / 5) - 1) * 5));
      tv.textContent = v;   // sofort sichtbar
      this._setNum('target_soc', v);
      this._lastRender = 0; this._lastHtml = null;
    }));
    const ring = sr.querySelector('svg.ring');   // Ladeziel am Ring ziehen oder antippen
    if (ring) {
      const pctAt = (e) => {
        const b = ring.getBoundingClientRect();
        const a = Math.atan2(e.clientY - (b.top + b.height / 2), e.clientX - (b.left + b.width / 2)) * 180 / Math.PI + 90;
        return Math.min(100, Math.max(10, Math.round((((a % 360) + 360) % 360) / 18) * 5));   // 5-%-Stufen wie die Tasten und das Auto
      };
      const show = (v) => {
        ring.querySelector('.rg').setAttribute('transform', `rotate(${v * 3.6 - 90} 70 70)`);
        const tv = sr.querySelector('.tv'); if (tv) tv.textContent = v;
        // beim Ziehen den Zielwert groß in der Ringmitte zeigen (statt des Ladestands)
        const rv = ring.querySelector('.rv');
        if (rv) {
          if (!rv.dataset.car) rv.dataset.car = rv.innerHTML;
          rv.innerHTML = `${v}<tspan class="ru">%</tspan>`;
          let lb = ring.querySelector('.rl');
          if (!lb) {
            lb = document.createElementNS('http://www.w3.org/2000/svg', 'text');
            lb.setAttribute('class', 'rl'); lb.setAttribute('x', '70'); lb.setAttribute('y', '50'); lb.setAttribute('text-anchor', 'middle');
            lb.setAttribute('font-size', '13'); lb.setAttribute('fill', 'currentColor'); lb.setAttribute('opacity', '.7');
            lb.textContent = T('Ziel'); ring.appendChild(lb);
          }
        }
      };
      let drag = false, cur = null;
      ring.addEventListener('pointerdown', (e) => {
        if (!e.target.classList.contains('rh') && !e.target.classList.contains('rk')) return;
        drag = true; ring.setPointerCapture(e.pointerId); cur = pctAt(e); show(cur);
      });
      ring.addEventListener('pointermove', (e) => { if (drag) { cur = pctAt(e); show(cur); } });
      const end = () => {
        if (!drag) return;
        drag = false; this._setNum('target_soc', cur);
        this._lastRender = 0; this._lastHtml = null; this._render(true);   // Ladestand wieder in die Mitte
      };
      ring.addEventListener('pointerup', end);
      ring.addEventListener('pointercancel', end);
    }
    sr.querySelectorAll('[data-amps]').forEach((b2) => b2.addEventListener('click', () => {
      const v = Math.min(20, Math.max(6, (Number(this._v('direct_amps')) || 16) + Number(b2.dataset.amps)));
      this._setNum('direct_amps', v);
      this._lastRender = 0; this._lastHtml = null;
    }));
  }

  _tv(key) { const x = this._v(key); return x ? String(x).slice(0, 5) : ''; }

  /** Ring-Anzeige: Ladestand als Bogen, Ziel als Strich. */
  _ring(pct, target, color) {
    const r = 54, c = 2 * Math.PI * r, p = Math.min(100, Math.max(0, pct || 0));
    return `<svg class="ring" viewBox="0 0 140 140"><circle cx="70" cy="70" r="${r}" class="rb"/>
      <circle cx="70" cy="70" r="${r}" class="rf" stroke="${color}" stroke-dasharray="${(p / 100) * c} ${c}" transform="rotate(-90 70 70)"/>
      <g class="rg" transform="rotate(${(target / 100) * 360 - 90} 70 70)"><line x1="${70 + r - 9}" y1="70" x2="${70 + r + 9}" y2="70" class="rt"/><circle cx="${70 + r}" cy="70" r="6" class="rk"/></g>
      <circle cx="70" cy="70" r="${r}" class="rh"><title>${T('Ladeziel')}</title></circle>
      <text x="70" y="78" text-anchor="middle" class="rv">${pct == null ? '–' : Math.round(p)}<tspan class="ru">%</tspan></text></svg>`;
  }

  _overviewHtml(ca) {
    const src = ca.sources || {};
    const active = this._v('control_active') === 'on';
    const on = (k) => this._v('mode_' + k) === 'on';
    const mode = on('direct') ? 'direct' : on('solar') ? 'solar' : on('timed') ? 'timed' : 'off';
    const car = this._num(src.car_soc), target = Number(this._v('target_soc')) || 80;
    const img = this._carImage(src);
    const power = Number(this._v('charge_power')) || 0;
    const col = power > 50 ? '#22a559' : ({ solar: '#f5a300', timed: '#ee7d12', direct: '#22a559' }[mode] || '#8b97a3');
    const pill = power > 50 ? T('Lädt · {0} kW', fmt(power / 1000, 1)) : T({ direct: 'Direkt', solar: 'Solar', timed: 'Zeitplan', off: 'Aus' }[mode] || '–');
    const vs = this._s('vehicle');
    const many = (src.vehicles || []).length > 1;
    const name = src.vehicle || (many ? T('Fahrzeug wird erkannt …') : (src.vehicles || [])[0]) || T('Auto');
    const vwhy = many && vs?.attributes?.reason ? ` · ${T('erkannt: {0}', TM(vs.attributes.reason))}` : '';
    const pvW = Number(this._v('pv_share_power')) || 0, bW = Number(this._v('battery_share_power')) || 0, nW = Number(this._v('grid_share_power')) || 0;
    const tot = pvW + bW + nW;
    const bar = (w, c2, l) => (tot > 0 && w > 0 ? `<span style="width:${(w / tot) * 100}%;background:${c2}" title="${l} ${fmt(w)} W"></span>` : '');
    const wbSw = src.power_switch ? this._hass.states[src.power_switch] : null;
    const limit = this._num(src.limit);
    const win = this._tv('window_start') && this._tv('window_end') ? `${this._tv('window_start')}–${this._tv('window_end')}` : null;
    const amps = fmt(this._v('direct_amps'));
    const parts = [];
    if (on('direct')) parts.push(T('Direkt: lädt sofort mit {0} A bis {1} % – unabhängig von Sonne und Zeitplan.', amps, fmt(target)));
    else {
      if (on('solar')) parts.push(T('Solar: lädt mit PV-Überschuss.'));
      if (on('timed')) parts.push(win ? T('Zeitplan: lädt im Zeitfenster {0} mit {1} A aus dem Netz{2}.', win, fmt(this._v('window_amps')), on('solar') ? T(', wenn die Sonne nicht reicht') : '') : T('Zeitplan: noch kein Zeitfenster eingestellt (Reiter Einstellungen).'));
    }
    if (!parts.length) parts.push(T('Alles aus: es wird nicht geladen.'));
    const desc = parts.join(' ');
    const tile = (k, label, icon, c) => `<button class="tile ${on(k) ? 'sel' : ''}" style="--c:${c}" data-flag="${k}" aria-pressed="${on(k)}"><span class="ti">${icon}</span><b>${T(label)}</b><small>${on(k) ? T('An') : T('Aus')}</small></button>`;
    return `
      <section class="hero" style="--c:${col}">
        <div class="hero-top"><span class="pill">${esc(pill)}</span>${src.vehicle_book ? `<button class="book" data-book="${esc(src.vehicle_book)}"><ha-icon icon="mdi:book-open-variant"></ha-icon> ${T('Ladebuch')}</button>` : ''}${wbSw ? `<button class="mini ${wbSw.state === 'on' ? 'sel' : ''}" data-wb="1"><ha-icon icon="mdi:power-plug-outline"></ha-icon> ${wbSw.state === 'on' ? T('Wallbox an') : T('Wallbox aus')}</button>` : ''}</div>
        <div class="hero-main">${this._ring(car, target, col)}
          <div class="hero-txt"><div class="car-name">${esc(name)}</div><div class="car-sub">${T('Ziel')} <button class="stp" data-tsoc="-5" aria-label="${T('Ladeziel senken')}">−</button><b class="tv">${fmt(target)}</b> %<button class="stp" data-tsoc="5" aria-label="${T('Ladeziel erhöhen')}">+</button>${esc(vwhy)}</div>${img ? `<img src="${esc(img)}" alt="">` : ''}</div></div>
        <div class="statusline">${esc(TM(this._v('status') || '–'))}</div>
      </section>

      <div class="stats">
        <div class="stat"><small>${T('Leistung')}</small><b>${fmt(power / 1000, 1)}<i> kW</i></b></div>
        <div class="stat"><small>${T('Strom')}</small><b>${limit == null ? '–' : fmt(limit)}<i> A</i></b></div>
        <div class="stat"><small>${T('Sitzung')}</small><b>${fmt(this._v('session_energy'), 1)}<i> kWh</i></b></div>
      </div>
      ${tot > 0 ? `<div class="card slim"><div class="bar">${bar(pvW, '#f5a300', T('PV'))}${bar(bW, '#22a559', T('Akku'))}${bar(nW, '#4a7fd4', T('Netz'))}</div>
        <div class="legend"><i style="background:#f5a300"></i>${T('Sonne {0} W', fmt(pvW))} <i style="background:#22a559"></i>${T('Akku {0} W', fmt(bW))} <i style="background:#4a7fd4"></i>${T('Netz {0} W', fmt(nW))}</div></div>` : ''}

      <h2>${T('Laden')}</h2>
      <div class="tiles">${tile('solar', 'Solar', '<ha-icon icon="mdi:white-balance-sunny"></ha-icon>', '#f5a300')}${tile('direct', 'Direkt', '<ha-icon icon="mdi:flash-outline"></ha-icon>', '#22a559')}${tile('timed', 'Zeitplan', '<ha-icon icon="mdi:clock-outline"></ha-icon>', '#ee7d12')}</div>
      <p class="desc">${esc(desc)}</p>
      ${mode === 'direct' ? `<div class="card slim row"><span>${T('Direkt-Ladestrom')}</span><span class="stepper"><button data-amps="-1">−</button><b>${amps} A</b><button data-amps="1">+</button></span></div>` : ''}

      ${active ? '' : `<p class="hint">${T('Nur beobachten: Die Integration verändert nichts an der Wallbox. Einschalten unter Einstellungen → Geräte &amp; Dienste → EV Home Charging → Konfigurieren („Ladesteuerung aktiv“).')}</p>`}`;
  }

  _settingsHtml(ca) {
    const p = ca.plan || {};
    const num = (key, label, hint, unit, step = 1, min, max) => `<label class="prow"><span><b>${label}</b><small>${hint}</small></span>
      <span class="inp"><input type="number" inputmode="decimal" step="${step}" ${min != null ? `min="${min}"` : ''} ${max != null ? `max="${max}"` : ''} data-num="${key}" value="${this._v(key) ?? ''}">${unit}</span></label>`;
    const sld = (key, label, unit, min, max, step = 1) => `<div class="srow"><span>${label}</span>
      <input type="range" data-slide="${key}" min="${min}" max="${max}" step="${step}" value="${this._v(key) ?? min}" aria-label="${label}"><output>${Number(this._v(key) ?? min)} ${unit}</output></div>`;
    const toMin = (t) => { const [h, m] = String(t || '00:00').split(':').map(Number); return h * 60 + (m || 0); };
    const ws = this._tv('window_start') || '22:00', we = this._tv('window_end') || '06:00';
    return `<div class="card"><h3><ha-icon icon="mdi:clock-outline"></ha-icon> ${T('Zeitfenster')}</h3>
        <p class="hint">${T('Der Schalter <b>Zeitplan</b> lädt in diesem Fenster aus dem Netz. Zusammen mit <b>Solar</b> wird nur nachgeladen, was die Sonne nicht schafft.')}</p>
        <div class="head"><span>${T('Lade-Zeitfenster')}</span><span data-len></span></div>
        <div class="win"><div class="track"></div><div class="fill" data-fill></div>
          <input type="range" data-wr="window_start" min="0" max="1425" step="15" value="${toMin(ws)}" aria-label="${T('Lade-Start')}">
          <input type="range" data-wr="window_end" min="0" max="1425" step="15" value="${toMin(we)}" aria-label="${T('Lade-Ende')}"></div>
        <div class="ticks"><span>0</span><span>6</span><span>12</span><span>18</span><span>24</span></div>
        <div class="times"><label>${T('Von')}<input type="time" data-time="window_start" value="${ws}"></label><label>${T('Bis')}<input type="time" data-time="window_end" value="${we}"></label></div>
        ${sld('window_amps', T('Ladestrom'), 'A', 6, 20)}
      </div>
      ${this._ids.vehicle_select && (ca.sources?.vehicles || []).length > 1 ? `<div class="card"><h3><ha-icon icon="mdi:car-multiple"></ha-icon> ${T('Fahrzeug')}</h3>
        <p class="hint">${T('Welches Auto lädt, wird automatisch erkannt (steigender Ladestand, Stecker, Standort). Die Fahrzeuge kommen aus Drive Energy Doc. Hier kannst du es von Hand festlegen.')}</p>
        <label class="prow"><span><b>${T('Fahrzeug')}</b><small>${T('Jetzt: {0}', esc(ca.sources.vehicle || T('noch unbekannt')))}</small></span>
          <span class="inp"><select data-select="vehicle_select">${(this._s('vehicle_select')?.attributes?.options || []).map((o) => `<option value="${esc(o)}" ${this._v('vehicle_select') === o ? 'selected' : ''}>${esc(o === 'auto' ? T('Automatisch') : o)}</option>`).join('')}</select></span></label></div>` : ''}
      <div class="card"><h3><ha-icon icon="mdi:car-electric-outline"></ha-icon> ${T('Auto')}</h3>
        ${sld('target_soc', T('Ladeziel'), '%', 10, 100)}
        <p class="hint">${T('Ab hier wird nicht mehr geladen (Direkt, Zeitfenster).')}</p>
      </div>
      <div class="card"><h3><ha-icon icon="mdi:battery-charging-outline"></ha-icon> ${T('Prognose-Plan')} ${p.enabled === false ? `<small>${T('(Plan ist aus – klassische Regeln)')}</small>` : ''}</h3>
        <p class="hint">${T('Steuert, wann das Auto bei Sonne starten darf, ohne den Hausakku zu vernachlässigen.')}</p>
        ${num('base_soc', T('Akku-Sockel'), T('Darunter lädt nur der Akku, das Auto startet nie.'), '%', 1, 0, 90)}
        ${num('day_target_soc', T('Akku-Tagesziel'), T('Soll der Akku bis zum Ende der Solarzeit erreichen.'), '%', 1, 50, 100)}
        ${this._ids.auto_values ? `<label class="prow"><span><b>${T('Werte automatisch ermitteln')}</b><small>${T('Hausverbrauch aus dem gelernten Verlauf (ohne Auto), Solar-Ende aus dem Sonnenuntergang. Die festen Werte darunter gelten nur als Rückfall.')}</small></span>
          <span class="inp"><input type="checkbox" data-sw="auto_values" ${this._v('auto_values') === 'on' ? 'checked' : ''}></span></label>` : ''}
        ${num('house_kwh', T('Hausverbrauch bis Abend (Rückfall)'), T('Jetzt genutzt: <b>{0} kWh</b> ({1}).', fmt(p.house_kwh, 1), p.house_source === 'gelernt' ? T('gelernt') : T('fester Wert') + (this._v('auto_values') === 'on' ? T(', noch zu wenig Daten – es lernt täglich') : '')), 'kWh', 0.5, 0, 50)}
        ${num('solar_end_hour', T('Ende der Solarzeit (Rückfall)'), T('Jetzt genutzt: <b>{0} Uhr</b> ({1}).', fmt(p.end_hour, 1), p.end_source === 'Sonne' ? T('aus dem Sonnenuntergang') : T('fester Wert')), T('Uhr'), 1, 12, 23)}
        ${num('forecast_min_kwh', T('Prognose-Minimum'), T('Nur klassische Regeln: Start erst ab so viel Rest-Prognose.'), 'kWh', 0.5, 0, 100)}
      </div>
      <p class="hint">${T('Entitäten, Preise, Takt und Vorrang-Verbraucher: Einstellungen → Geräte &amp; Dienste → EV Home Charging → Konfigurieren.')}</p>`;
  }

  _historyHtml(ca) {
    const sess = (this._s('session_count')?.attributes?.sessions || []).slice(0, 15);
    const log = (this._s('last_entry')?.attributes?.entries || []).slice(0, 40);
    const active = this._v('control_active') === 'on';
    return `<div class="card"><h3>${T('Letzte Ladesitzungen')}</h3>
      ${sess.map((x) => `<div class="sess"><div><b>${when(x.start)}</b><small>${x.vehicle ? esc(x.vehicle) + ' · ' : ''}${fmt(x.energy_kwh, 1)} kWh · ${fmt(x.cost_eur, 2)} €</small></div>
        <div class="mix"><span style="flex:${x.pv_kwh || 0};background:#f5a300"></span><span style="flex:${x.battery_kwh || 0};background:#22a559"></span><span style="flex:${x.grid_kwh || 0};background:#4a7fd4"></span></div>
        <small>${T('Sonne {0} · Akku {1} · Netz {2} kWh', fmt(x.pv_kwh, 1), fmt(x.battery_kwh, 1), fmt(x.grid_kwh, 1))}</small></div>`).join('') || `<p class="hint">${T('Noch keine Sitzung.')}</p>`}</div>
      <div class="card"><h3>${T('Logbuch')}</h3>
        ${log.map((e) => `<div class="log"><span class="t">${whenIso(e.time)}</span><b>${esc(TM(e.name))}</b><span>${esc(mono(TM(e.message)))}</span></div>`).join('') || `<p class="hint">${T('Noch keine Einträge.')}</p>`}</div>
      <div class="card"><h3>${T('Technik: Regler')}${active ? '' : ' ' + T('(beobachtet)')}</h3>
        <p class="hint">${esc(T(MODE_TEXT[ca.mode] || ca.mode || '–'))} – ${esc(TM(ca.reason || ''))}<br>${T('Entscheidung {0} A · Überschuss {1} W', fmt(this._v('controller_amps')), fmt(ca.surplus_w))}${ca.reference_a != null ? ` · ${T('Referenz (Node-RED) {0} A', fmt(ca.reference_a))}` : ''} · ${T('Mischpreis {0} €/kWh', fmt(this._v('mix_price'), 3))}</p></div>`;
  }
}

const CSS = `
:host{display:block;background:var(--primary-background-color);color:var(--primary-text-color);font-family:var(--paper-font-body1_-_font-family,Roboto,sans-serif);--ok:#22a559;--sun:#f5a300;--net:#4a7fd4}
*{box-sizing:border-box}
.wrap{max-width:900px;margin:0 auto;padding:12px 14px 40px}
header{display:flex;align-items:center;gap:10px;margin:2px 0 8px}h1{font-size:24px;font-weight:600;margin:0}
.menu{font-size:22px;padding:4px 10px;border-radius:10px;line-height:1}
button{font:inherit;color:inherit;border:1px solid var(--divider-color);background:var(--card-background-color);border-radius:12px;padding:8px 14px;cursor:pointer;-webkit-tap-highlight-color:transparent}
.tabs{display:flex;gap:6px;overflow-x:auto;padding:4px 0 10px;margin:0 -14px 4px;padding-left:14px;padding-right:14px;position:sticky;top:0;z-index:5;background:var(--primary-background-color);scrollbar-width:none}
.tabs::-webkit-scrollbar{display:none}
.tabs button{flex:0 0 auto;display:flex;align-items:center;gap:6px;border-radius:999px;padding:8px 14px;white-space:nowrap;font-size:14px}
.tabs button.sel{background:var(--primary-color);color:var(--text-primary-color,#fff);border-color:var(--primary-color)}
.card{background:var(--card-background-color);border-radius:20px;padding:16px;margin-bottom:12px;box-shadow:var(--ha-card-box-shadow,0 1px 4px rgba(0,0,0,.12))}
.card.slim{padding:12px 16px}
h2{font-size:17px;font-weight:600;margin:20px 2px 10px}h3{font-size:16px;font-weight:600;margin:0 0 8px}h3 small{font-weight:400;color:var(--secondary-text-color)}
.k{font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--secondary-text-color);margin-bottom:6px}
.sub,.hint,.desc{font-size:13px;color:var(--secondary-text-color);line-height:1.4}.hint{margin:0 0 8px}.desc{margin:8px 2px 12px}
.warn{color:var(--error-color,#c62828)}
.row{display:flex;align-items:center;gap:12px;justify-content:space-between;flex-wrap:wrap}

.hero{border-radius:28px;padding:16px 18px 18px;margin-bottom:12px;background:linear-gradient(155deg,color-mix(in srgb,var(--c) 32%,var(--card-background-color)),var(--card-background-color) 75%);box-shadow:var(--ha-card-box-shadow,0 2px 8px rgba(0,0,0,.14))}
.hero-top{display:flex;justify-content:space-between;align-items:center;gap:8px}
.book{display:inline-flex;align-items:center;gap:8px;padding:10px 20px;font-size:15px;font-weight:600;border-radius:999px;border:0;cursor:pointer;color:var(--text-primary-color,#fff);background:linear-gradient(135deg,var(--primary-color),color-mix(in srgb,var(--primary-color) 70%,#000));box-shadow:0 2px 8px rgba(0,0,0,.25);transition:transform .15s,box-shadow .15s}.book:hover{transform:translateY(-1px);box-shadow:0 4px 12px rgba(0,0,0,.3)}.book ha-icon{--mdc-icon-size:22px}
.pill{background:color-mix(in srgb,var(--c) 22%,transparent);color:var(--c);border:1px solid color-mix(in srgb,var(--c) 55%,transparent);padding:6px 14px;border-radius:999px;font-weight:700;font-size:14px}
.mini{padding:6px 12px;font-size:13px;border-radius:999px}.mini.sel{background:var(--primary-color);color:var(--text-primary-color,#fff);border-color:var(--primary-color)}
.hero-main{display:flex;align-items:center;gap:16px;margin:10px 0 6px}
.ring{width:150px;height:150px;flex:0 0 auto}.rb{fill:none;stroke:rgba(127,127,127,.22);stroke-width:12}.rf{fill:none;stroke-width:12;stroke-linecap:round;transition:stroke-dasharray .6s}
.ring{touch-action:none}.rh{fill:none;stroke:transparent;stroke-width:32;pointer-events:stroke;cursor:pointer}.rk{fill:var(--card-background-color,#fff);stroke:var(--primary-text-color);stroke-width:3;cursor:grab}
.rt{stroke:var(--primary-text-color);stroke-width:3;stroke-linecap:round}.rv{font-size:38px;font-weight:700;fill:var(--primary-text-color)}.ru{font-size:18px;opacity:.7}
.stp{width:26px;height:26px;margin:0 6px;border-radius:50%;border:1px solid var(--divider-color);background:var(--card-background-color);color:var(--primary-text-color);font-size:16px;line-height:1;cursor:pointer;padding:0}.tv{display:inline-block;min-width:2ch;text-align:center}
.hero-txt{min-width:0;flex:1}.car-name{font-size:20px;font-weight:600}.car-sub{color:var(--secondary-text-color);font-size:14px;margin-top:2px}
.hero-txt img{max-width:100%;max-height:90px;object-fit:contain;margin-top:8px}
.statusline{font-size:17px;font-weight:500;line-height:1.35;margin-top:6px}

.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-bottom:12px}
.stat{background:var(--card-background-color);border-radius:18px;padding:12px 14px;box-shadow:var(--ha-card-box-shadow,0 1px 4px rgba(0,0,0,.12))}
.stat small{display:block;color:var(--secondary-text-color);font-size:12px;margin-bottom:2px}.stat b{font-size:24px;font-weight:600}.stat i{font-style:normal;font-size:13px;color:var(--secondary-text-color);font-weight:400}
.bar{display:flex;height:12px;border-radius:6px;overflow:hidden;background:var(--divider-color);margin-bottom:8px}.bar span{display:block}
.legend{font-size:12px;color:var(--secondary-text-color)}.legend i{display:inline-block;width:9px;height:9px;border-radius:50%;margin:0 4px 0 10px}.legend i:first-child{margin-left:0}

.tiles{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}
.tile{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:6px;height:92px;border-radius:20px;padding:8px;font-size:15px}
.tile small{font-size:12px;opacity:.7}
.tile .ti{--mdc-icon-size:28px;opacity:.7;display:flex}
h3 ha-icon{--mdc-icon-size:20px;vertical-align:-4px;margin-right:4px}
.tabs ha-icon{--mdc-icon-size:18px}
.mini ha-icon{--mdc-icon-size:16px;vertical-align:-3px}
.tile.sel{background:linear-gradient(160deg,color-mix(in srgb,var(--c) 50%,transparent),color-mix(in srgb,var(--c) 16%,transparent));border:2px solid var(--c)}
.tile.sel .ti{opacity:1}
.stepper{display:flex;align-items:center;gap:14px}.stepper button{width:44px;height:44px;font-size:22px;padding:0;border-radius:50%}.stepper b{font-size:20px;min-width:50px;text-align:center}
.ctrl.on{outline:2px solid #c62828}
button.sw{background:var(--primary-color);color:var(--text-primary-color,#fff);border-color:var(--primary-color);font-weight:600}button.sw.on{background:#c62828;border-color:#c62828}

.srow{display:grid;grid-template-columns:90px 1fr 52px;gap:8px;align-items:center;font-size:14px;min-height:36px;border-top:1px solid var(--divider-color)}
.srow input[type=range],.win input{width:100%;min-width:0;margin:0;accent-color:var(--primary-color)}.srow output{text-align:right;white-space:nowrap}
.head{display:flex;justify-content:space-between;font-size:14px;margin-top:10px}.head span:last-child{color:var(--secondary-text-color);font-size:12px}
.win{position:relative;height:30px;margin-top:6px}
.track,.fill{position:absolute;left:8px;right:8px;top:11px;height:8px;border-radius:4px}
.track{background:var(--divider-color)}.fill i{position:absolute;height:100%;background:var(--primary-color);border-radius:4px}
.win input{position:absolute;left:0;top:0;height:30px;appearance:none;background:none;pointer-events:none}
.win input::-webkit-slider-thumb{appearance:none;pointer-events:auto;width:18px;height:26px;border-radius:6px;background:var(--card-background-color,#fff);border:2px solid var(--primary-color);cursor:ew-resize}
.win input::-moz-range-thumb{pointer-events:auto;width:14px;height:22px;border-radius:6px;background:var(--card-background-color,#fff);border:2px solid var(--primary-color);cursor:ew-resize}
.ticks{display:flex;justify-content:space-between;margin:0 4px;font-size:10px;color:var(--secondary-text-color)}
.times{display:flex;justify-content:space-between;gap:8px;margin:8px 0 4px;font-size:14px}
.times input{font:inherit;color:var(--primary-text-color);background:var(--card-background-color);border:1px solid var(--divider-color);border-radius:8px;padding:6px 8px;margin-left:6px}
.chart{touch-action:pan-y}
select{font:inherit;color:var(--primary-text-color);background:var(--card-background-color);border:1px solid var(--divider-color);border-radius:8px;padding:6px 8px;max-width:60vw}
.prow{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:10px 0;border-top:1px solid var(--divider-color)}.prow small{display:block;color:var(--secondary-text-color);font-size:12px;margin-top:2px}
.inp{display:flex;align-items:center;gap:6px;color:var(--secondary-text-color);white-space:nowrap}
input[type=time],input[type=number]{font:inherit;font-size:16px;padding:8px 10px;border-radius:10px;border:1px solid var(--divider-color);background:var(--secondary-background-color);color:var(--primary-text-color);width:104px}
input[type=number]{width:86px;text-align:right}

.sess{padding:10px 0;border-top:1px solid var(--divider-color)}.sess:first-of-type{border-top:0}.sess b{display:block}.sess small{color:var(--secondary-text-color);font-size:12px}
.mix{display:flex;height:8px;border-radius:4px;overflow:hidden;background:var(--divider-color);margin:6px 0}
.log{display:grid;grid-template-columns:100px 170px 1fr;gap:8px;padding:7px 0;border-top:1px solid var(--divider-color);font-size:13px}.log .t{color:var(--secondary-text-color)}

.chart{position:relative}.chart svg{width:100%;height:300px;display:block}
.gl{stroke:var(--divider-color);stroke-width:1}.gl.v{opacity:.5}.ax{font-size:11px;fill:var(--secondary-text-color)}
.now{stroke:var(--primary-text-color);stroke-width:1;stroke-dasharray:3 3;opacity:.6}.cur{stroke:var(--primary-text-color);stroke-width:1;opacity:.5}.mk{stroke-width:1.5}
.tip{position:absolute;top:8px;background:var(--card-background-color);border:1px solid var(--divider-color);border-radius:8px;padding:6px 10px;font-size:12px;pointer-events:none;box-shadow:0 2px 6px rgba(0,0,0,.2)}
.tip i,.legend2 i{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:5px}.tip .tt{font-weight:600;margin-bottom:2px}
.legend2{display:flex;gap:6px 14px;flex-wrap:wrap;font-size:12px;color:var(--secondary-text-color);margin-top:6px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px}.grid .card{margin:0}
.big{font-size:32px;font-weight:300}.big small{font-size:15px;color:var(--secondary-text-color)}

@media(max-width:600px){
  .wrap{padding:8px 10px 40px}.tabs{margin:0 -10px 4px;padding-left:10px;padding-right:10px}
  .ring{width:124px;height:124px}.statusline{font-size:16px}
  .tile{height:84px;font-size:14px}
  .stat b{font-size:20px}.stat{padding:10px}
  .log{grid-template-columns:1fr;gap:2px}
  .chart svg{height:240px}
  .prow{flex-wrap:wrap}
}
`;

customElements.define('ev-home-charging-panel', EvHomeChargingPanel);
