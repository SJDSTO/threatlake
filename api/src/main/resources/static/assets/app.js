/* ThreatLake Weboberfläche. Reines JavaScript ohne Abhängigkeiten; spricht nur die eigene API an. */
(() => {
  'use strict';

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
  const HELP = window.HELP || {};

  // Alles, was aus der API kommt, ist fremder Text (Indikatoren sind feindliche Daten): immer escapen.
  const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const nf = new Intl.NumberFormat('de-DE');
  const num = (v) => (v == null ? '–' : nf.format(v));
  const pct = (v, digits = 1) => {
    if (v == null) return '–';
    const n = Number(v) * 100;
    if (digits > 0 && n > 99.9 && n < 100) return '> 99,9 %';  // sonst rundet 0,99999 auf „100 %“
    return `${n.toLocaleString('de-DE', { maximumFractionDigits: digits })} %`;
  };
  const date = (v) => (v ? new Date(v).toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric' }) : '–');
  const dateTime = (v) => (v ? new Date(v).toLocaleString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '–');
  const monthLabel = (v) => {
    const d = new Date(`${String(v).slice(0, 10)}T00:00:00Z`);
    return d.toLocaleDateString('de-DE', { month: 'short', year: '2-digit', timeZone: 'UTC' });
  };
  // Achsenbeschriftung: Monat kurz, darunter das Jahr beim ersten Balken und bei jedem Januar
  const axisLabel = (key, first) => {
    const d = new Date(`${key}-01T00:00:00Z`);
    const m = d.toLocaleDateString('de-DE', { month: 'short', timeZone: 'UTC' }).replace('.', '');
    return `${esc(m)}${first || d.getUTCMonth() === 0 ? `<b>${d.getUTCFullYear()}</b>` : ''}`;
  };
  const isoDay = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  const daysAgo = (n) => { const d = new Date(); d.setDate(d.getDate() - n); return isoDay(d); };
  const monthsAgo = (n) => { const d = new Date(); d.setDate(1); d.setMonth(d.getMonth() - n); return isoDay(d); };
  const help = (key) => `<button type="button" class="help" data-help="${key}" aria-label="Erklärung: ${esc(HELP[key]?.t || key)}" aria-expanded="false">?</button>`;

  /* ---------------- API ---------------- */
  class ApiError extends Error {
    constructor(status, title, detail) { super(detail || title); this.status = status; this.title = title; }
  }

  async function api(path, params = {}) {
    const url = new URL(path, window.location.href);
    Object.entries(params).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== '') url.searchParams.set(k, v); });
    let res;
    try {
      res = await fetch(url, { headers: { Accept: 'application/json' } });
    } catch (e) {
      throw new ApiError(0, 'API nicht erreichbar', 'Läuft ThreatLake? Starte Docker Desktop und führe im Repo-Ordner „make up“ aus.');
    }
    if (!res.ok) {
      let body = {};
      try { body = await res.json(); } catch (e) { /* kein JSON */ }
      throw new ApiError(res.status, body.title || `Fehler ${res.status}`, body.detail || '');
    }
    return res.json();
  }

  function errorBox(err, colspan) {
    const hint = err.status === 503
      ? ' Dieser Teil braucht einen Hintergrunddienst, der gerade nicht läuft. Prüfe mit „make ps“, ob alles gestartet ist.'
      : '';
    const html = `<div class="error-box"><strong>${esc(err.title || 'Fehler')}</strong>${esc(err.message || '')}${hint}</div>`;
    return colspan ? `<tr><td colspan="${colspan}" style="padding:16px">${html}</td></tr>` : html;
  }
  const loadingRow = (colspan) => `<tr><td colspan="${colspan}" class="loading"><span class="spinner"></span>Lade …</td></tr>`;
  const loadingBox = '<div class="loading"><span class="spinner"></span>Lade …</div>';

  function toast(msg) {
    const t = $('#toast');
    t.textContent = msg;
    t.hidden = false;
    clearTimeout(toast.timer);
    toast.timer = setTimeout(() => { t.hidden = true; }, 2200);
  }

  /* ---------------- Badges ---------------- */
  const sevBadge = (sev) => (sev
    ? `<span class="badge sev-${esc(sev)}">${esc(sev)}</span>`
    : '<span class="badge sev-UNRATED" title="Noch nicht von der NVD bewertet">offen</span>');
  const epssColor = (v) => (v >= 0.5 ? 'var(--red)' : v >= 0.1 ? 'var(--orange)' : v >= 0.01 ? 'var(--amber)' : 'var(--green)');
  function epssCell(v) {
    if (v == null) return '<span class="c-muted">–</span>';
    const w = Math.max(2, Math.round(Number(v) * 100));
    return `<div class="epss"><div class="epss-bar"><i style="width:${w}%;background:${epssColor(v)}"></i></div><span class="epss-val" style="color:${epssColor(v)}">${pct(v)}</span></div>`;
  }
  const kevBadges = (kev, ransomware) => [
    kev ? '<span class="badge b-kev">KEV</span>' : '',
    ransomware === 'Known' ? '<span class="badge b-ransom">Ransomware</span>' : ''
  ].join(' ') || '<span class="c-muted">–</span>';

  /* ---------------- Erklär-Popover ---------------- */
  const pop = $('#popover');
  let popAnchor = null;

  function decorateHelp(root = document) {
    $$('.help', root).forEach((b) => {
      const entry = HELP[b.dataset.help];
      if (!b.hasAttribute('aria-label')) b.setAttribute('aria-label', `Erklärung: ${entry ? entry.t : b.dataset.help}`);
      b.setAttribute('aria-expanded', 'false');
      b.type = 'button';
    });
  }

  function helpHtml(entry) {
    return entry.b + (entry.ex ? `<div class="popover-ex"><b>Beispiel:</b> ${entry.ex}</div>` : '');
  }

  function openHelp(btn) {
    const entry = HELP[btn.dataset.help];
    if (!entry) return;
    if (popAnchor === btn) { closeHelp(); return; }
    closeHelp();
    popAnchor = btn;
    btn.setAttribute('aria-expanded', 'true');
    $('#popover-title').textContent = entry.t;
    $('#popover-body').innerHTML = helpHtml(entry)
      + `<div class="popover-more"><a href="#glossary" data-gloss="${esc(btn.dataset.help)}">Im Glossar ansehen →</a></div>`;
    pop.hidden = false;
    placePopover();
    $('#popover-close').focus({ preventScroll: true });
  }

  function placePopover() {
    if (!popAnchor || pop.hidden) return;
    const r = popAnchor.getBoundingClientRect();
    const pw = pop.offsetWidth;
    const ph = pop.offsetHeight;
    let left = Math.min(Math.max(12, r.left + r.width / 2 - pw / 2), window.innerWidth - pw - 12);
    let top = r.bottom + 8;
    if (top + ph > window.innerHeight - 12) top = Math.max(12, r.top - ph - 8);
    pop.style.left = `${left}px`;
    pop.style.top = `${top}px`;
  }

  function closeHelp(returnFocus = false) {
    if (!popAnchor) return;
    const a = popAnchor;
    a.setAttribute('aria-expanded', 'false');
    popAnchor = null;
    pop.hidden = true;
    if (returnFocus) a.focus();
  }

  document.addEventListener('click', (e) => {
    const helpBtn = e.target.closest('.help');
    if (helpBtn) {
      e.preventDefault();
      e.stopPropagation();
      openHelp(helpBtn);
      return;
    }
    const glossLink = e.target.closest('[data-gloss]');
    if (glossLink) {
      e.preventDefault();
      closeHelp();
      showTab('glossary');
      const item = document.getElementById(`gloss-${glossLink.dataset.gloss}`);
      if (item) {
        item.scrollIntoView({ block: 'center' });
        item.style.borderColor = 'var(--cyan)';
        setTimeout(() => { item.style.borderColor = ''; }, 1600);
      }
      return;
    }
    if (popAnchor && !pop.contains(e.target)) closeHelp();
  });
  $('#popover-close').addEventListener('click', () => closeHelp(true));
  window.addEventListener('resize', placePopover);
  window.addEventListener('scroll', placePopover, true);

  /* ---------------- Navigation ---------------- */
  const loaded = {};
  function showTab(name) {
    const panel = document.getElementById(`tab-${name}`);
    if (!panel) return;
    $$('.panel').forEach((p) => p.classList.toggle('active', p === panel));
    $$('.nav-btn').forEach((b) => b.classList.toggle('active', b.dataset.tab === name));
    $('#topbar-title').textContent = panel.dataset.title;
    document.body.classList.remove('menu-open');
    if (window.location.hash !== `#${name}`) history.replaceState(null, '', `#${name}`);
    window.scrollTo(0, 0);
    if (!loaded[name] && loaders[name]) { loaded[name] = true; loaders[name](); }
  }
  $$('.nav-btn').forEach((b) => b.addEventListener('click', () => showTab(b.dataset.tab)));
  $$('[data-goto]').forEach((b) => b.addEventListener('click', () => showTab(b.dataset.goto)));
  $('#menu-btn').addEventListener('click', () => document.body.classList.toggle('menu-open'));
  window.addEventListener('hashchange', () => showTab(window.location.hash.slice(1) || 'overview'));
  $('#reload-btn').addEventListener('click', () => {
    const active = $('.panel.active').id.replace('tab-', '');
    Object.keys(loaded).forEach((k) => delete loaded[k]);
    checkHealth();
    if (active === 'cves' && cveState.ran) runCves();
    else if (active === 'iocs' && iocState.last) runIoc(iocState.last);
    else { loaded[active] = true; loaders[active]?.(); }
    toast('Daten neu geladen');
  });

  /* ---------------- Health ---------------- */
  async function checkHealth() {
    const el = $('#health-status');
    try {
      const h = await api('actuator/health');
      const up = h.status === 'UP';
      el.innerHTML = `<span class="dot ${up ? 'c-green pulse' : 'c-amber'}"></span>API ${up ? 'läuft' : esc(h.status)}`;
    } catch (e) {
      el.innerHTML = '<span class="dot c-red"></span>API nicht erreichbar';
    }
  }

  /* ---------------- Diagramme ---------------- */
  function barChart(el, rows, opts = {}) {
    // rows: [{label, now, then?}]
    if (!rows.length) { el.innerHTML = '<div class="empty" style="width:100%">Keine Daten für diesen Zeitraum.</div>'; return; }
    const max = Math.max(1, ...rows.map((r) => Math.max(r.now || 0, r.then || 0)));
    const every = rows.length > 18 ? 3 : rows.length > 13 ? 2 : 1;
    el.innerHTML = rows.map((r, i) => {
      const hNow = Math.round(((r.now || 0) / max) * 100);
      const hThen = r.then == null ? null : Math.round((r.then / max) * 100);
      const tip = hThen == null
        ? `${r.label}: ${num(r.now)}`
        : `${r.label}: heute ${num(r.now)} · damals ${num(r.then)}`;
      return `<div class="bar-col" title="${esc(tip)}">
          <div class="bar-tip">${esc(tip)}</div>
          <div class="bar-stack">
            ${hThen == null ? '' : `<div class="bar then" style="height:${hThen}%"></div>`}
            <div class="bar now" style="height:${hNow}%"></div>
          </div>
          <div class="bar-label">${i % every === 0 || i === rows.length - 1 ? axisLabel(r.key, i === 0) : '&nbsp;'}</div>
        </div>`;
    }).join('');
    if (opts.caption) opts.caption.textContent = opts.captionText || '';
  }

  function hbars(el, rows, opts) {
    if (!rows.length) { el.innerHTML = `<div class="empty">${opts.empty}</div>`; return; }
    const max = Math.max(1, ...rows.map((r) => r.total));
    el.innerHTML = rows.map((r) => {
      const wPart = (r.part || 0) / max * 100;
      const wRest = (r.total - (r.part || 0)) / max * 100;
      return `<div class="hbar-row ${opts.onClick ? 'clickable' : ''}" data-key="${esc(r.name)}" ${opts.onClick ? 'role="button" tabindex="0"' : ''}>
          <span class="hbar-name" title="${esc(r.name)}">${esc(r.name)}</span>
          <span class="hbar-track">${r.part != null ? `<i style="width:${wPart}%;background:var(--red)"></i>` : ''}<i style="width:${wRest}%;background:${opts.color}"></i></span>
          <span class="hbar-num">${num(r.total)}</span>
        </div>`;
    }).join('');
    if (opts.onClick) {
      $$('.hbar-row', el).forEach((row) => {
        const go = () => opts.onClick(row.dataset.key);
        row.addEventListener('click', go);
        row.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(); } });
      });
    }
  }

  /* ---------------- 1. Überblick ---------------- */
  const SOURCE_INFO = {
    nvd: ['NVD', 'CVEs, CVSS, Produkte', 'nvd'],
    kev: ['CISA KEV', 'Aktiv ausgenutzte Lücken', 'kev'],
    epss: ['FIRST EPSS', 'Angriffswahrscheinlichkeit', 'epss'],
    threatfox: ['ThreatFox', 'Indikatoren & Malware', 'threatfox']
  };

  async function loadOverview() {
    try {
      const o = await api('api/v1/overview');
      const t = o.totals;
      $('#kpi-cves').textContent = num(t.cves);
      $('#kpi-cves-sub').innerHTML = `davon <span class="c-red">${num(t.criticalCves)}</span> kritisch ${help('severity')}`;
      $('#kpi-kev').textContent = num(t.kev);
      $('#kpi-kev-sub').innerHTML = `${num(t.kevRansomware)} mit Ransomware-Bezug ${help('ransomware')}`;
      $('#kpi-iocs').textContent = num(t.iocs);
      $('#kpi-iocs-sub').innerHTML = `aus ${num(t.malwareFamilies)} Malware-Familien ${help('malware-family')}`;

      const runs = o.sources.filter((s) => s.lastRun).sort((a, b) => new Date(b.lastRun) - new Date(a.lastRun));
      if (runs.length) {
        const ago = Math.round((Date.now() - new Date(runs[0].lastRun)) / 3.6e6);
        $('#kpi-last').textContent = dateTime(runs[0].lastRun);
        $('#kpi-last-sub').innerHTML = ago >= 48
          ? `<span class="c-amber">Vor ${Math.round(ago / 24)} Tagen – Zeit für <code>make ingest</code></span>`
          : `Vor ${ago < 1 ? 'weniger als einer' : ago} Stunde${ago === 1 || ago < 1 ? '' : 'n'}`;
      } else {
        $('#kpi-last').textContent = 'noch nie';
        $('#kpi-last-sub').innerHTML = 'Führe <code>make ingest</code> aus';
      }

      const bySource = Object.fromEntries(o.sources.map((s) => [s.source, s]));
      $('#ov-sources').innerHTML = Object.entries(SOURCE_INFO).map(([key, [name, what, hk]]) => {
        const s = bySource[key];
        return `<tr><td class="nowrap"><b>${name}</b> ${help(hk)}<div class="hint">${what}</div></td>
          <td class="nowrap mono">${s ? dateTime(s.lastRun) : '–'}</td><td class="mono">${s ? num(s.records) : '–'}</td>
          <td>${s ? `<span class="badge b-${esc(s.status)}">${esc(s.status)}</span>` : '<span class="badge b-neutral">nie</span>'}</td></tr>`;
      }).join('');

      hbars($('#ov-vendors'), o.topKevVendors.map((v) => ({ name: v.vendor, total: v.kev, part: v.ransomware })), {
        color: 'var(--amber)', empty: 'Noch keine KEV-Daten geladen.',
        onClick: (vendor) => { showTab('cves'); setCveMode('exploited'); $('#cve-vendor').value = vendor; runCves(); }
      });
      hbars($('#ov-families'), o.topMalwareFamilies.map((f) => ({ name: f.family, total: f.iocs })), {
        color: 'var(--violet)', empty: 'Noch keine Indikatoren geladen.',
        onClick: (fam) => { showTab('iocs'); setIocMode('search'); $('#ioc-input').value = fam; runIoc(fam); }
      });
      const dl = $('#vendor-list');
      dl.innerHTML = o.topKevVendors.map((v) => `<option value="${esc(v.vendor)}">`).join('');
    } catch (err) {
      ['#kpi-cves', '#kpi-kev', '#kpi-iocs', '#kpi-last'].forEach((s) => { $(s).textContent = '–'; });
      $('#ov-sources').innerHTML = errorBox(err, 4);
      $('#ov-vendors').innerHTML = errorBox(err);
      $('#ov-families').innerHTML = '';
    }

    const chart = $('#ov-month-chart');
    try {
      const rows = await api('api/v1/stats/cves-per-month', { severity: 'CRITICAL', from: monthsAgo(11) });
      barChart(chart, rows.map((r) => ({ key: String(r.month).slice(0, 7), label: monthLabel(r.month), now: r.cves })));
    } catch (err) {
      chart.innerHTML = `<div style="width:100%;align-self:center">${errorBox(err)}</div>`;
    }
  }

  /* ---------------- 2. Schwachstellen ---------------- */
  const CVE_MODES = {
    exploited: {
      q: 'Welche aktiv ausgenutzten Schwachstellen betreffen Hersteller X, sortiert nach Ausnutzungswahrscheinlichkeit?',
      sub: 'Zeigt nur Lücken, die laut CISA wirklich angegriffen werden. Die gefährlichste steht oben.'
    },
    filter: {
      q: 'Alle Schwachstellen nach Hersteller, Schweregrad und Angriffsrisiko filtern',
      sub: 'Alle Felder sind optional. Ohne Filter siehst du die gesamte Datenbank.'
    },
    text: {
      q: 'Schwachstellen über ihre Beschreibung finden',
      sub: 'Volltextsuche mit OpenSearch über Beschreibung, Hersteller und Produkt.'
    }
  };
  const cveState = { mode: 'exploited', page: 0, size: 25, ran: false };

  function setCveMode(mode) {
    cveState.mode = mode;
    $$('#cve-mode button').forEach((b) => b.classList.toggle('active', b.dataset.mode === mode));
    $$('#cve-form [data-modes]').forEach((el) => { el.hidden = !el.dataset.modes.split(' ').includes(mode); });
    $('#cve-mode-q').textContent = CVE_MODES[mode].q;
    $('#cve-mode-sub').textContent = CVE_MODES[mode].sub;
  }
  $$('#cve-mode button').forEach((b) => b.addEventListener('click', () => {
    setCveMode(b.dataset.mode);
    $('#cve-body').innerHTML = `<tr><td colspan="6" class="empty">${b.dataset.mode === 'text' ? 'Gib einen Suchbegriff ein.' : b.dataset.mode === 'filter' ? 'Wähle Filter und klick auf „Suchen“.' : 'Gib einen Hersteller ein oder klick auf ein Beispiel.'}</td></tr>`;
    $('#cve-foot').hidden = true;
  }));
  $('#cve-epss').addEventListener('input', (e) => { $('#cve-epss-val').textContent = pct(e.target.value, 0); });
  $('#cve-form').addEventListener('submit', (e) => { e.preventDefault(); cveState.page = 0; runCves(); });
  $$('#cve-form [data-vendor]').forEach((c) => c.addEventListener('click', () => { $('#cve-vendor').value = c.dataset.vendor; cveState.page = 0; runCves(); }));
  $$('#cve-form [data-q]').forEach((c) => c.addEventListener('click', () => { $('#cve-q').value = c.dataset.q; runCves(); }));
  $('#cve-prev').addEventListener('click', () => { if (cveState.page > 0) { cveState.page -= 1; runCves(); } });
  $('#cve-next').addEventListener('click', () => { cveState.page += 1; runCves(); });

  async function runCves() {
    const body = $('#cve-body');
    const foot = $('#cve-foot');
    const vendor = $('#cve-vendor').value.trim();
    cveState.ran = true;

    if (cveState.mode === 'exploited' && vendor.length < 2) {
      body.innerHTML = '<tr><td colspan="6" class="empty">Bitte einen Hersteller mit mindestens 2 Zeichen eingeben.</td></tr>';
      foot.hidden = true;
      return;
    }
    if (cveState.mode === 'text' && !$('#cve-q').value.trim()) {
      body.innerHTML = '<tr><td colspan="6" class="empty">Bitte einen Suchbegriff eingeben.</td></tr>';
      foot.hidden = true;
      return;
    }
    body.innerHTML = loadingRow(6);
    try {
      if (cveState.mode === 'text') {
        const hits = await api('api/v1/cves/search', { q: $('#cve-q').value.trim(), kev: $('#cve-kev').checked, size: 50 });
        renderCveRows(hits.map((h) => ({ ...h, published: h.published })));
        foot.hidden = !hits.length;
        $('#cve-count').textContent = `${num(hits.length)} Treffer, beste zuerst`;
        $('#cve-prev').hidden = true;
        $('#cve-next').hidden = true;
        return;
      }
      const params = { page: cveState.page, size: cveState.size };
      let res;
      if (cveState.mode === 'exploited') {
        res = await api(`api/v1/vendors/${encodeURIComponent(vendor)}/exploited`, params);
      } else {
        const minEpss = Number($('#cve-epss').value);
        res = await api('api/v1/cves', {
          ...params, vendor, severity: $('#cve-sev').value, kev: $('#cve-kev').checked,
          minEpss: minEpss > 0 ? minEpss : '', sort: $('#cve-sort').value
        });
      }
      if (!res.content.length) {
        body.innerHTML = `<tr><td colspan="6" class="empty">Keine Treffer${vendor ? ` für „${esc(vendor)}“` : ''}. Prüfe die Schreibweise oder versuche einen kürzeren Namen.</td></tr>`;
        foot.hidden = true;
        return;
      }
      renderCveRows(res.content);
      const p = res.page;
      foot.hidden = false;
      $('#cve-prev').hidden = false;
      $('#cve-next').hidden = false;
      $('#cve-count').textContent = `${num(p.number * p.size + 1)}–${num(p.number * p.size + res.content.length)} von ${num(p.totalElements)}`;
      $('#cve-prev').disabled = p.number === 0;
      $('#cve-next').disabled = p.number + 1 >= p.totalPages;
    } catch (err) {
      body.innerHTML = errorBox(err, 6);
      foot.hidden = true;
    }
  }

  function renderCveRows(rows) {
    $('#cve-body').innerHTML = rows.map((c) => `
      <tr class="clickable" data-cve="${esc(c.cveId)}" tabindex="0">
        <td><div class="mono c-cyan nowrap">${esc(c.cveId)}</div>
            ${c.kevVendor ? `<div class="hint">${esc(c.kevVendor)} · ${esc(c.kevProduct || '')}</div>` : ''}
            <div class="desc">${esc(c.description || 'Noch keine Beschreibung von der NVD.')}</div></td>
        <td>${sevBadge(c.severity)}</td>
        <td class="mono">${c.cvssScore ?? '–'}</td>
        <td>${epssCell(c.epss)}</td>
        <td>${kevBadges(c.kev, c.ransomwareUse)}</td>
        <td class="mono nowrap">${date(c.published)}</td>
      </tr>`).join('');
    $$('#cve-body tr[data-cve]').forEach((tr) => {
      tr.addEventListener('click', () => openCve(tr.dataset.cve));
      tr.addEventListener('keydown', (e) => { if (e.key === 'Enter') openCve(tr.dataset.cve); });
    });
  }

  /* CVE-Detail */
  let drawerReturn = null;
  async function openCve(id) {
    drawerReturn = document.activeElement;
    $('#drawer-title').textContent = id;
    $('#drawer-body').innerHTML = loadingBox;
    $('#backdrop').hidden = false;
    $('#drawer').hidden = false;
    $('#drawer-close').focus();
    try {
      const [c, hist] = await Promise.all([
        api(`api/v1/cves/${encodeURIComponent(id)}`),
        api(`api/v1/cves/${encodeURIComponent(id)}/epss-history`).catch(() => [])
      ]);
      const k = c.kev;
      const e = c.epss;
      $('#drawer-body').innerHTML = `
        <div style="display:flex;gap:8px;flex-wrap:wrap">${sevBadge(c.severity)} ${kevBadges(!!k, k?.ransomwareUse)}</div>
        <p>${esc(c.description || 'Noch keine Beschreibung von der NVD.')}</p>

        <div class="card">
          <h3 style="margin-bottom:12px">Bewertung</h3>
          <dl class="dl">
            <dt>CVSS-Wert ${help('cvss')}</dt><dd class="mono">${c.cvssScore ?? '–'} ${c.severity ? `(${esc(c.severity)})` : ''}</dd>
            <dt>CVSS-Vektor ${help('cvss-vector')}</dt><dd class="mono" style="font-size:12px">${esc(c.cvssVector || '–')}</dd>
            <dt>EPSS ${help('epss')}</dt><dd>${e ? epssCell(e.score) : '–'}</dd>
            <dt>EPSS-Perzentil ${help('epss-percentile')}</dt><dd class="mono">${e ? pct(e.percentile) : '–'}</dd>
            <dt>Veröffentlicht ${help('published')}</dt><dd class="mono">${date(c.published)}</dd>
            <dt>NVD-Status ${help('cve-status')}</dt><dd>${esc(c.status || '–')}</dd>
          </dl>
          ${hist.length > 1 ? `<h3 style="margin:16px 0 6px">EPSS-Verlauf</h3>${sparkline(hist)}` : ''}
        </div>

        <div class="card" ${k ? 'style="border-color:rgba(245,158,11,.35)"' : ''}>
          <h3 style="margin-bottom:12px;display:flex;gap:6px;align-items:center">CISA KEV ${help('kev')}</h3>
          ${k ? `<dl class="dl">
            <dt>Hersteller ${help('vendor')}</dt><dd>${esc(k.vendor)}</dd>
            <dt>Produkt</dt><dd>${esc(k.product)}</dd>
            <dt>Bezeichnung</dt><dd>${esc(k.vulnerabilityName || '–')}</dd>
            <dt>In KEV seit</dt><dd class="mono">${date(k.dateAdded)}</dd>
            <dt>Frist ${help('kev-due')}</dt><dd class="mono">${date(k.dueDate)}</dd>
            <dt>Ransomware ${help('ransomware')}</dt><dd>${k.ransomwareUse === 'Known' ? '<span class="badge b-ransom">Known</span>' : esc(k.ransomwareUse || '–')}</dd>
          </dl>` : '<p class="c-muted">Nicht im KEV-Katalog. Es gibt also keinen belegten Angriff, was aber nicht heißt, dass die Lücke harmlos ist.</p>'}
        </div>

        <div class="card flush">
          <div style="padding:16px 20px 0"><h3 style="display:flex;gap:6px;align-items:center">Betroffene Produkte ${help('product')}</h3></div>
          ${c.products.length ? `<div class="table-wrap"><table><thead><tr><th>Hersteller</th><th>Produkt</th><th>CPE</th></tr></thead><tbody>
            ${c.products.slice(0, 50).map((p) => `<tr><td>${esc(p.vendor)}</td><td>${esc(p.product)}</td><td class="mono" style="font-size:11px;word-break:break-all">${esc(p.cpe)}</td></tr>`).join('')}
          </tbody></table></div>${c.products.length > 50 ? `<p class="hint" style="padding:10px 20px">… und ${num(c.products.length - 50)} weitere</p>` : ''}`
          : '<p class="c-muted" style="padding:12px 20px 18px">Keine Produktangaben in der NVD.</p>'}
        </div>

        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <a class="btn btn-sm" href="https://nvd.nist.gov/vuln/detail/${encodeURIComponent(c.cveId)}" target="_blank" rel="noopener noreferrer">In der NVD öffnen ↗</a>
          <a class="btn btn-sm" href="api/v1/cves/${encodeURIComponent(c.cveId)}" target="_blank" rel="noopener">Rohdaten (JSON)</a>
        </div>`;
    } catch (err) {
      $('#drawer-body').innerHTML = errorBox(err);
    }
  }

  function sparkline(points) {
    const w = 500; const h = 80; const pad = 4;
    const max = Math.max(0.01, ...points.map((p) => Number(p.score)));
    const xy = points.map((p, i) => [pad + (i / (points.length - 1)) * (w - 2 * pad), h - pad - (Number(p.score) / max) * (h - 2 * pad)]);
    const line = xy.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(' ');
    const last = points[points.length - 1];
    return `<svg class="spark" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" role="img" aria-label="EPSS-Verlauf">
        <polygon points="${pad},${h - pad} ${line} ${w - pad},${h - pad}" fill="rgba(56,189,248,.12)"/>
        <polyline points="${line}" fill="none" stroke="var(--cyan)" stroke-width="2" vector-effect="non-scaling-stroke"/>
      </svg><div class="hint" style="display:flex;justify-content:space-between"><span>${date(points[0].date)}: ${pct(points[0].score)}</span><span>${date(last.date)}: ${pct(last.score)}</span></div>`;
  }

  function closeDrawer() {
    $('#drawer').hidden = true;
    $('#backdrop').hidden = true;
    if (drawerReturn) drawerReturn.focus();
  }
  $('#drawer-close').addEventListener('click', closeDrawer);
  $('#backdrop').addEventListener('click', closeDrawer);
  document.addEventListener('keydown', (e) => {
    if (e.key !== 'Escape') return;
    if (popAnchor) closeHelp(true);
    else if (!$('#drawer').hidden) closeDrawer();
  });

  /* ---------------- 3. Indikator prüfen ---------------- */
  const IOC_MODES = {
    lookup: {
      q: 'Ist diese IP, Domain oder dieser Datei-Hash als Indikator bekannt, und zu welcher Malware-Familie gehört er?',
      sub: 'Exakter Abgleich. Eine IP findet auch Einträge mit Port, eine Domain auch URLs auf dieser Domain.',
      label: 'Wert', button: 'Prüfen', placeholder: 'IP, Domain, URL oder Hash – z. B. 8.211.189.199',
      chips: ['8.211.189.199', 'avrasyakirtasiye.com.tr', 'google.com']
    },
    search: {
      q: 'Indikatoren und Malware-Familien unscharf durchsuchen',
      sub: 'Findet auch Teilwörter und verträgt Tippfehler. Gut zum Stöbern.',
      label: 'Suchbegriff', button: 'Suchen', placeholder: 'z. B. lokbit, AsyncRAT, paypal',
      chips: ['AsyncRAT', 'lokbit', 'paypal']
    }
  };
  const iocState = { mode: 'lookup', last: '' };

  function setIocMode(mode) {
    iocState.mode = mode;
    const m = IOC_MODES[mode];
    $$('#ioc-mode button').forEach((b) => b.classList.toggle('active', b.dataset.mode === mode));
    $('#ioc-mode-q').textContent = m.q;
    $('#ioc-mode-sub').innerHTML = `${esc(m.sub)} ${help('lookup-vs-search')}`;
    $('#ioc-input-label').textContent = m.label;
    $('#ioc-input').placeholder = m.placeholder;
    $('#ioc-form button[type=submit]').textContent = m.button;
    $('#ioc-chips').innerHTML = m.chips.map((c) => `<button type="button" class="chip" data-ioc="${esc(c)}">${esc(c)}</button>`).join(' ');
    $$('#ioc-chips [data-ioc]').forEach((c) => c.addEventListener('click', () => { $('#ioc-input').value = c.dataset.ioc; runIoc(c.dataset.ioc); }));
  }
  $$('#ioc-mode button').forEach((b) => b.addEventListener('click', () => {
    setIocMode(b.dataset.mode);
    $('#ioc-result').innerHTML = '<div class="card empty">Gib einen Wert ein oder klick auf ein Beispiel.</div>';
  }));
  $('#ioc-form').addEventListener('submit', (e) => { e.preventDefault(); runIoc($('#ioc-input').value.trim()); });

  const iocTableHead = `<thead><tr>
      <th><span class="th-inner">Indikator ${help('defang')}</span></th>
      <th><span class="th-inner">Typ ${help('ioc-types')}</span></th>
      <th><span class="th-inner">Bedrohung ${help('threat-type')}</span></th>
      <th><span class="th-inner">Malware ${help('malware-family')}</span></th>
      <th><span class="th-inner">Vertrauen ${help('confidence')}</span></th>
      <th><span class="th-inner">Gesehen ${help('first-seen')}</span></th>
      <th><span class="th-inner">Tags ${help('tags')}</span></th></tr></thead>`;
  const THREAT_DE = { botnet_cc: 'Steuerserver', payload_delivery: 'Verteilt Malware', payload: 'Schaddatei' };
  const iocRow = (m) => `<tr>
      <td class="ioc-value">${esc(m.value)}</td>
      <td class="mono nowrap">${esc(m.type)}</td>
      <td class="nowrap">${esc(THREAT_DE[m.threatType] || m.threatType || '–')}${m.threatType ? `<div class="hint mono">${esc(m.threatType)}</div>` : ''}</td>
      <td>${m.malwareFamily ? `<span class="badge b-family">${esc(m.malwareFamily)}</span>` : '–'}</td>
      <td class="mono">${m.confidence == null ? '–' : `${m.confidence} %`}</td>
      <td class="mono nowrap" style="font-size:12px">${date(m.firstSeen)}${m.lastSeen ? `<div class="hint">zuletzt ${date(m.lastSeen)}</div>` : ''}</td>
      <td>${(m.tags || []).slice(0, 4).map((t) => `<span class="badge b-neutral">${esc(t)}</span>`).join(' ')}</td>
    </tr>`;

  async function runIoc(value) {
    const out = $('#ioc-result');
    if (!value || (iocState.mode === 'search' && value.length < 2)) {
      out.innerHTML = '<div class="card empty">Bitte einen Wert eingeben (mindestens 2 Zeichen).</div>';
      return;
    }
    iocState.last = value;
    out.innerHTML = `<div class="card">${loadingBox}</div>`;
    try {
      if (iocState.mode === 'search') {
        const hits = await api('api/v1/iocs/search', { q: value, size: 50 });
        out.innerHTML = hits.length
          ? `<div class="card flush"><div class="table-wrap"><table>${iocTableHead}<tbody>${hits.map(iocRow).join('')}</tbody></table></div>
             <div class="table-foot"><span>${num(hits.length)} Treffer, beste zuerst</span></div></div>`
          : `<div class="card empty">Nichts gefunden für „${esc(value)}“.</div>`;
        decorateHelp(out);
        return;
      }
      const r = await api('api/v1/iocs/lookup', { value });
      const fams = r.malwareFamilies.map((f) => `<span class="badge b-family">${esc(f)}</span>`).join(' ');
      out.innerHTML = r.known
        ? `<div class="verdict bad">
             <div class="verdict-icon"><svg width="22" height="22" fill="none" stroke="currentColor" stroke-width="2.4" viewBox="0 0 24 24"><path stroke-linecap="round" d="M12 8v5m0 3.5h.01"/><circle cx="12" cy="12" r="9"/></svg></div>
             <div><div class="verdict-title">Bekannter Indikator – ${num(r.matches.length)} Treffer</div>
             <div class="verdict-sub"><span class="ioc-value">${esc(r.query)}</span> gehört zu ${fams || 'einer unbekannten Malware-Familie'} ${help('malware-family')}</div></div>
           </div>
           <div class="card flush"><div class="table-wrap"><table>${iocTableHead}<tbody>${r.matches.map(iocRow).join('')}</tbody></table></div></div>
           <div class="note"><span>⚠︎</span><span>Taucht dieser Wert in deinen Logs, im Mailverkehr oder in der Firewall auf, solltest du das betroffene Gerät prüfen.</span></div>`
        : `<div class="verdict good">
             <div class="verdict-icon"><svg width="22" height="22" fill="none" stroke="currentColor" stroke-width="2.4" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7"/></svg></div>
             <div><div class="verdict-title">Nicht bekannt ${help('unknown-ioc')}</div>
             <div class="verdict-sub"><span class="ioc-value">${esc(r.query)}</span> steht nicht in den geladenen ThreatFox-Daten. Das heißt nicht automatisch, dass er harmlos ist.</div></div>
           </div>`;
      decorateHelp(out);
    } catch (err) {
      out.innerHTML = errorBox(err);
    }
  }

  /* ---------------- 4. Entwicklung & Zeitreise ---------------- */
  function sumByMonth(rows) {
    const m = new Map();
    rows.forEach((r) => { const k = String(r.month).slice(0, 7); m.set(k, (m.get(k) || 0) + r.cves); });
    return m;
  }

  async function loadTrend() {
    const sev = $('#trend-sev').value;
    const from = $('#trend-from').value;
    const to = $('#trend-to').value;
    const asOf = $('#trend-asof').value;
    const chart = $('#trend-chart');
    chart.innerHTML = `<div style="width:100%;align-self:center">${loadingBox}</div>`;
    $('#trend-body').innerHTML = loadingRow(4);
    const params = { severity: sev, from, to };
    try {
      const [now, then] = await Promise.all([
        api('api/v1/stats/cves-per-month', params),
        asOf ? api('api/v1/stats/cves-per-month', { ...params, asOf }) : Promise.resolve(null)
      ]);
      const nowM = sumByMonth(now);
      const thenM = then ? sumByMonth(then) : null;
      const months = [...new Set([...nowM.keys(), ...(thenM ? thenM.keys() : [])])].sort();
      const rows = months.map((k) => ({ key: k, label: monthLabel(`${k}-01`), now: nowM.get(k) || 0, then: thenM ? (thenM.get(k) || 0) : null }));
      barChart(chart, rows);
      const total = rows.reduce((a, r) => a + r.now, 0);
      $('#trend-caption').textContent = `${sev || 'Alle Schweregrade'} · ${num(total)} CVEs in ${rows.length} Monaten${asOf ? ` · verglichen mit dem Stand vom ${date(asOf)}` : ''}`;
      $('#trend-legend-then').hidden = !asOf;
      $('#trend-th-then').textContent = asOf ? `Stand ${date(asOf)}` : 'Früher';
      $('#trend-body').innerHTML = rows.slice().reverse().map((r) => {
        const d = r.then == null ? null : r.now - r.then;
        return `<tr><td class="mono">${esc(r.label)}</td><td class="mono">${num(r.now)}</td>
          <td class="mono c-muted">${r.then == null ? '–' : num(r.then)}</td>
          <td class="mono ${d > 0 ? 'c-red' : d < 0 ? 'c-green' : 'c-muted'}">${d == null ? '–' : (d > 0 ? '+' : '') + num(d)}</td></tr>`;
      }).join('') || '<tr><td colspan="4" class="empty">Keine Daten.</td></tr>';
    } catch (err) {
      chart.innerHTML = `<div style="width:100%;align-self:center">${errorBox(err)}</div>`;
      $('#trend-body').innerHTML = errorBox(err, 4);
    }
  }

  async function loadSnapshots() {
    const body = $('#snap-body');
    try {
      const snaps = await api('api/v1/stats/lake-snapshots');
      body.innerHTML = snaps.length
        ? snaps.slice(0, 30).map((s) => `<tr class="clickable" data-day="${isoDay(new Date(s.committedAt))}" tabindex="0">
            <td class="mono nowrap">${dateTime(s.committedAt)}</td><td><span class="badge b-neutral">${esc(s.operation)}</span></td>
            <td class="mono c-muted" style="font-size:11px">${esc(s.snapshotId)}</td></tr>`).join('')
        : '<tr><td colspan="3" class="empty">Noch keine Datenstände. Führe <code>make ingest</code> aus.</td></tr>';
      $$('#snap-body tr[data-day]').forEach((tr) => {
        const pick = () => { $('#trend-asof').value = tr.dataset.day; loadTrend(); toast(`Vergleich mit Stand vom ${date(tr.dataset.day)}`); };
        tr.addEventListener('click', pick);
        tr.addEventListener('keydown', (e) => { if (e.key === 'Enter') pick(); });
      });
    } catch (err) {
      body.innerHTML = errorBox(err, 3);
    }
  }

  $('#trend-from').value = monthsAgo(23);
  $('#trend-to').value = isoDay(new Date());
  $('#trend-form').addEventListener('submit', (e) => { e.preventDefault(); loadTrend(); });
  $$('#trend-form [data-asof-days]').forEach((c) => c.addEventListener('click', () => {
    const n = Number(c.dataset.asofDays);
    $('#trend-asof').value = n ? daysAgo(n) : '';
    loadTrend();
  }));

  /* ---------------- 5./6. Glossar & API ---------------- */
  function renderGlossary(filter = '') {
    const f = filter.trim().toLowerCase();
    const cats = {};
    Object.entries(HELP).forEach(([key, e]) => {
      if (f && !(`${e.t} ${e.b}`.toLowerCase().includes(f))) return;
      (cats[e.cat] = cats[e.cat] || []).push([key, e]);
    });
    const order = ['Schwachstellen', 'Indikatoren', 'Data Lake', 'Datenquellen', 'Betrieb', 'Technik', 'Bedienung'];
    const html = order.filter((c) => cats[c]).map((c) => `<div class="gloss-cat">${c}</div>`
      + cats[c].sort((a, b) => a[1].t.localeCompare(b[1].t, 'de')).map(([key, e]) => `
        <div class="gloss-item" id="gloss-${esc(key)}"><h3>${esc(e.t)}</h3><div class="popover-body">${helpHtml(e)}</div></div>`).join('')).join('');
    $('#glossary').innerHTML = html || '<div class="empty" style="grid-column:1/-1">Kein Begriff gefunden.</div>';
  }
  $('#gloss-filter').addEventListener('input', (e) => renderGlossary(e.target.value));

  const ENDPOINTS = [
    ['/api/v1/vendors/{vendor}/exploited', 'Frage 1: aktiv ausgenutzte Lücken eines Herstellers, nach EPSS sortiert', 'api/v1/vendors/Microsoft/exploited'],
    ['/api/v1/cves', 'CVEs filtern: vendor, severity, kev, minEpss, sort, page, size', 'api/v1/cves?severity=CRITICAL&kev=true&sort=EPSS'],
    ['/api/v1/cves/{id}', 'Eine CVE mit KEV, EPSS und Produkten', 'api/v1/cves/CVE-2019-0708'],
    ['/api/v1/cves/{id}/epss-history', 'EPSS-Verlauf einer CVE', 'api/v1/cves/CVE-2019-0708/epss-history'],
    ['/api/v1/cves/search', 'Volltextsuche über Beschreibungen (OpenSearch)', 'api/v1/cves/search?q=outlook'],
    ['/api/v1/iocs/lookup', 'Frage 2: ist dieser Wert ein bekannter Indikator?', 'api/v1/iocs/lookup?value=8.211.189.199'],
    ['/api/v1/iocs/search', 'Unscharfe Suche über Indikatoren und Malware-Familien', 'api/v1/iocs/search?q=lokbit'],
    ['/api/v1/stats/cves-per-month', 'Frage 3: CVEs pro Monat, mit asOf für einen früheren Stand', 'api/v1/stats/cves-per-month?severity=CRITICAL'],
    ['/api/v1/stats/lake-snapshots', 'Gespeicherte Datenstände im Lake', 'api/v1/stats/lake-snapshots'],
    ['/api/v1/overview', 'Kennzahlen für die Startseite dieser Oberfläche', 'api/v1/overview']
  ];
  function renderApi() {
    $('#api-list').innerHTML = ENDPOINTS.map(([path, desc, ex]) => `
      <div class="endpoint"><span class="method">GET</span><span class="endpoint-path">${esc(path)}</span>
        <span style="margin-left:auto;display:flex;gap:6px">
          <a class="btn btn-sm" href="${esc(ex)}" target="_blank" rel="noopener">Beispiel öffnen</a>
          <button class="btn btn-sm" data-copy="${esc(ex)}">curl kopieren</button>
        </span>
        <span class="endpoint-desc">${esc(desc)}</span></div>`).join('');
    $$('#api-list [data-copy]').forEach((b) => b.addEventListener('click', async () => {
      const url = new URL(b.dataset.copy, window.location.href).href;
      try { await navigator.clipboard.writeText(`curl -s '${url}'`); toast('curl-Befehl kopiert'); } catch (e) { toast(url); }
    }));
  }

  /* ---------------- Start ---------------- */
  const loaders = {
    overview: loadOverview,
    trend: () => { loadTrend(); loadSnapshots(); },
    glossary: () => renderGlossary($('#gloss-filter').value),
    api: renderApi
  };

  decorateHelp();
  setCveMode('exploited');
  setIocMode('lookup');
  checkHealth();
  // Die Startseite liefert auch die Herstellerliste für die Eingabehilfe
  if (!window.location.hash || window.location.hash === '#overview') {
    showTab('overview');
  } else {
    loaded.overview = true;
    loadOverview();
    showTab(window.location.hash.slice(1));
  }
})();
