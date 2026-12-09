/* EV Home Charging – Panel (Seitenleiste). Ohne Abhängigkeiten, liest nur Entitäten der Integration. */
const DOMAIN = 'ev_home_charging';
const MODES = [['off', 'Aus'], ['solar', 'Solar'], ['direct', 'Direkt']];
const MODE_TEXT = {
  solar: 'Laden mit Überschuss', solar_bridge: 'Laden, Akku überbrückt', batt_protect: 'Pause: Akku-Schutz',
  solar_wait: 'Warten auf Sonne', solar_batt_wait: 'Pause: Akku füllt sich', restart_guard: 'Einschaltsperre',
  pv_off_timer: 'PV zu schwach', p14a: '§14a-Sperre', off: 'Wallbox aus', direkt: 'Direkt',
  forecast_low: 'Warten: Prognose zu schwach', plan_soc_wait: 'Warten: Akku füllen',
  priority_wait: 'Warten: Verbraucher mit Vorrang', timed: 'Laden im Zeitfenster',
};

const fmt = (v, d = 0) => (v == null || v === '' || isNaN(Number(v)) ? '–'
  : Number(v).toLocaleString('de-DE', { minimumFractionDigits: d, maximumFractionDigits: d }));
const esc = (t) => String(t ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const when = (ts) => (ts ? new Date(ts * 1000).toLocaleString('de-DE', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) : '–');
const whenIso = (s) => (s ? new Date(s).toLocaleString('de-DE', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) : '');

class EvHomeChargingPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: 'open' });
    this._ids = null;
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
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
  _v(key) { const s = this._s(key); return s && !['unknown', 'unavailable'].includes(s.state) ? s.state : null; }
  _call(domain, service, data) { this._hass.callService(domain, service, data); }

  _render() {
    if (!this._hass) return;
    this._ids = this._find();
    const sr = this.shadowRoot;
    if (!Object.keys(this._ids).length) {
      sr.innerHTML = `<style>${CSS}</style><div class="wrap"><div class="card">Keine Entitäten von EV Home Charging gefunden. Ist die Integration eingerichtet?</div></div>`;
      return;
    }
    const active = this._v('control_active') === 'on';
    const mode = this._v('charge_mode');
    const state = this._v('session_state');
    const ctl = this._s('controller_amps');
    const ca = ctl?.attributes || {};
    const pvW = Number(this._v('pv_share_power')) || 0, bW = Number(this._v('battery_share_power')) || 0, nW = Number(this._v('grid_share_power')) || 0;
    const tot = pvW + bW + nW;
    const bar = (w, c, l) => (tot > 0 && w > 0 ? `<span style="width:${(w / tot) * 100}%;background:${c}" title="${l} ${fmt(w)} W"></span>` : '');
    const sess = (this._s('session_count')?.attributes?.sessions || []).slice(0, 10);
    const log = (this._s('last_entry')?.attributes?.entries || []).slice(0, 25);
    const ready = this._s('control_active')?.attributes?.ready;

    sr.innerHTML = `<style>${CSS}</style>
    <div class="wrap">
      <h1>Wallbox</h1>
      <div class="status">${esc(this._v('status') || '–')}</div>
      <div class="card ctrl ${active ? 'on' : ''}">
        <div class="row">
          <div><b>Ladesteuerung</b><div class="sub">${active
            ? 'AKTIV – die Integration setzt Ladestrom und Start.'
            : 'Nur beobachten – es wird nichts gesetzt.'}${ready === false ? ' <span class="warn">Keine Limit-Entität konfiguriert.</span>' : ''}</div></div>
          <button class="sw ${active ? 'on' : ''}" data-act="toggle">${active ? 'AKTIV' : 'AUS'}</button>
        </div>
        <div class="row modes">${MODES.map(([k, l]) => `<button class="${mode === k ? 'sel' : ''}" data-mode="${k}">${l}</button>`).join('')}
          <span class="grow"></span>
          <label class="amps ${mode === 'direct' ? '' : 'dim'}">Direkt
            <button data-amps="-1">−</button><b>${fmt(this._v('direct_amps'))} A</b><button data-amps="1">+</button></label>
        </div>
      </div>

      <div class="grid">
        <div class="card"><div class="k">Ladeleistung</div><div class="big">${fmt(this._v('charge_power'))} <small>W</small></div>
          <div class="bar">${bar(pvW, '#f6b73c', 'PV')}${bar(bW, '#3aa675', 'Akku')}${bar(nW, '#5b86c5', 'Netz')}</div>
          <div class="legend"><i style="background:#f6b73c"></i>PV ${fmt(pvW)} W <i style="background:#3aa675"></i>Akku ${fmt(bW)} W <i style="background:#5b86c5"></i>Netz ${fmt(nW)} W</div>
          <div class="sub">Mischpreis ${fmt(this._v('mix_price'), 3)} €/kWh</div></div>
        <div class="card"><div class="k">Sitzung ${state === 'charging' ? '(läuft)' : '(letzte)'}</div>
          <div class="big">${fmt(this._v('session_energy'), 2)} <small>kWh</small></div>
          <div class="sub">${fmt(this._v('session_cost'), 2)} € · Ø ${fmt(this._v('session_avg_price'), 3)} €/kWh · Sonne ${fmt(this._v('session_sun_share'))} %</div></div>
        <div class="card"><div class="k">Regler${active ? '' : ' (beobachtet)'}</div>
          <div class="big">${fmt(this._v('controller_amps'))} <small>A</small></div>
          <div class="sub">${esc(MODE_TEXT[ca.mode] || ca.mode || '–')} – ${esc(ca.reason || '')}</div>
          <div class="sub">Überschuss ${fmt(ca.surplus_w)} W${ca.reference_a != null ? ` · Referenz ${fmt(ca.reference_a)} A` : ''}</div></div>
      </div>

      <div class="card"><div class="k">Sitzungen</div>
        <table><tr><th>Start</th><th>kWh</th><th>Sonne</th><th>Akku</th><th>Netz</th><th>Kosten</th></tr>
        ${sess.map((s) => `<tr><td>${when(s.start)}</td><td>${fmt(s.energy_kwh, 1)}</td><td>${fmt(s.pv_kwh, 1)}</td><td>${fmt(s.battery_kwh, 1)}</td><td>${fmt(s.grid_kwh, 1)}</td><td>${fmt(s.cost_eur, 2)} €</td></tr>`).join('')
          || '<tr><td colspan="6" class="sub">Noch keine Sitzung.</td></tr>'}</table></div>

      <div class="card"><div class="k">Logbuch</div>
        ${log.map((e) => `<div class="log"><span class="t">${whenIso(e.time)}</span><b>${esc(e.name)}</b><span>${esc(e.message)}</span></div>`).join('')
          || '<div class="sub">Noch keine Einträge.</div>'}</div>
    </div>`;

    sr.querySelector('[data-act=toggle]')?.addEventListener('click', () => {
      if (!active && !confirm('Ladesteuerung einschalten? Die Integration setzt dann Ladestrom und Startbefehl. Läuft noch ein anderes System (z. B. Node-RED), regeln beide gegeneinander.')) return;
      this._call('switch', active ? 'turn_off' : 'turn_on', { entity_id: this._ids.control_active });
    });
    sr.querySelectorAll('[data-mode]').forEach((b) => b.addEventListener('click', () =>
      this._call('select', 'select_option', { entity_id: this._ids.charge_mode, option: b.dataset.mode })));
    sr.querySelectorAll('[data-amps]').forEach((b) => b.addEventListener('click', () => {
      const v = Math.min(20, Math.max(6, (Number(this._v('direct_amps')) || 16) + Number(b.dataset.amps)));
      this._call('number', 'set_value', { entity_id: this._ids.direct_amps, value: v });
    }));
  }
}

const CSS = `
:host{display:block;background:var(--primary-background-color);color:var(--primary-text-color);font-family:var(--paper-font-body1_-_font-family,Roboto,sans-serif)}
.wrap{max-width:1100px;margin:0 auto;padding:16px}h1{font-size:22px;font-weight:500;margin:4px 0 14px}
.card{background:var(--card-background-color);border-radius:12px;padding:14px 16px;margin-bottom:12px;box-shadow:var(--ha-card-box-shadow,0 1px 3px rgba(0,0,0,.15))}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:12px}.grid .card{margin:0}
.row{display:flex;align-items:center;gap:10px;flex-wrap:wrap;justify-content:space-between}.modes{margin-top:12px;justify-content:flex-start}.grow{flex:1}
.k{font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--secondary-text-color);margin-bottom:6px}
.big{font-size:34px;font-weight:300}.big small{font-size:16px;color:var(--secondary-text-color)}
.sub{font-size:13px;color:var(--secondary-text-color);margin-top:4px}.warn{color:var(--error-color,#c62828)}
button{font:inherit;border:1px solid var(--divider-color);background:var(--secondary-background-color);color:inherit;border-radius:8px;padding:6px 14px;cursor:pointer}
button.sel{background:var(--primary-color);color:var(--text-primary-color,#fff);border-color:var(--primary-color)}
button.sw{min-width:84px;font-weight:600}button.sw.on{background:#c62828;color:#fff;border-color:#c62828}
.status{font-size:18px;font-weight:500;padding:12px 16px;margin-bottom:12px;border-radius:12px;background:var(--card-background-color);box-shadow:var(--ha-card-box-shadow,0 1px 3px rgba(0,0,0,.15))}
.ctrl.on{outline:2px solid #c62828}.amps{display:flex;align-items:center;gap:8px}.amps.dim{opacity:.4}.amps button{padding:2px 10px}
.bar{display:flex;height:12px;border-radius:6px;overflow:hidden;background:var(--divider-color);margin:10px 0 6px}.bar span{display:block}
.legend{font-size:12px;color:var(--secondary-text-color)}.legend i{display:inline-block;width:9px;height:9px;border-radius:50%;margin:0 4px 0 8px}.legend i:first-child{margin-left:0}
table{width:100%;border-collapse:collapse;font-size:14px}th{text-align:left;font-weight:500;color:var(--secondary-text-color);padding:4px 6px}td{padding:5px 6px;border-top:1px solid var(--divider-color)}
.log{display:grid;grid-template-columns:105px 190px 1fr;gap:8px;padding:6px 0;border-top:1px solid var(--divider-color);font-size:13px}.log .t{color:var(--secondary-text-color)}
@media(max-width:700px){.log{grid-template-columns:1fr}}
`;

customElements.define('ev-home-charging-panel', EvHomeChargingPanel);
