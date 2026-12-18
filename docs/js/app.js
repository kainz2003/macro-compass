/* Macro Compass front end: eight hash-routed sections (horizontal tabs + sub-views) reading docs/data.json and docs/history/*.
   No scores are hard-coded; every number comes from the generated datasets. */
{
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const isNum = v => typeof v === 'number' && isFinite(v);
const f1 = v => isNum(v) ? v.toFixed(1) : '–';
const f2 = v => isNum(v) ? v.toFixed(2) : '–';
const sc = v => isNum(v) ? Math.round(v) : '–';
const pct = (v, dp = 0) => isNum(v) ? (v >= 0 ? '+' : '') + (v * 100).toFixed(dp) + '%' : '–';
const pctu = (v, dp = 0) => isNum(v) ? (v * 100).toFixed(dp) + '%' : '–';
const mult = v => isNum(v) ? v.toFixed(1) + 'x' : '–';
const money = v => !isNum(v) ? '–' : v >= 1e12 ? '$' + (v / 1e12).toFixed(2) + 'T' : v >= 1e9 ? '$' + (v / 1e9).toFixed(1) + 'B' : '$' + (v / 1e6).toFixed(0) + 'M';
const SEC = { TECH: 'Technology', COMM: 'Comm. services', DISC: 'Discretionary', STAP: 'Staples', HLTH: 'Health care', FINL: 'Financials', INDU: 'Industrials', MATL: 'Materials', ENRG: 'Energy', UTIL: 'Utilities', REIT: 'Real estate' };
const FACT = { regime: 'Sector cycle fit', momentum: 'Price momentum', quality: 'Quality (vs sector)', value: 'Value (vs sector)', analyst: 'Analyst view' };
const QUAD = { Goldilocks: 'growth up, inflation down', Reflation: 'growth up, inflation up', Stagflation: 'growth down, inflation up', 'Disinflationary slowdown': 'growth down, inflation down' };
const S = { d: null, world: null, H: {}, snaps: {}, names: {}, obs: [] };
const MCA = window.MCA;

async function getJSON(url, optional) {
  const r = await fetch(url, { cache: 'no-cache' });
  if (!r.ok) { if (optional) return null; throw new Error(url + ': HTTP ' + r.status); }
  return r.json();
}
async function hist(name) {
  if (!(name in S.H)) S.H[name] = await getJSON('history/' + name, true).catch(() => null);
  return S.H[name];
}
async function snapshot(date) {
  if (!S.snaps[date]) S.snaps[date] = await getJSON(`history/snapshots/${date.slice(0, 4)}/${date}.json`, true);
  return S.snaps[date];
}
function probe(v) { const s = document.createElement('span'); s.style.color = `var(${v})`; document.body.appendChild(s); const c = getComputedStyle(s).color; s.remove(); return c; }
let C = {};
function colours() { C = { lo: probe('--lo'), mid: probe('--mid'), hi: probe('--hi'), pos: probe('--pos'), neg: probe('--neg'), none: probe('--none'), slate: probe('--slate'), red: probe('--red'), mute: probe('--mute'), ink: probe('--ink') }; }
const scoreCol = v => isNum(v) ? d3.scaleLinear().domain([25, 50, 75]).range([C.lo, C.mid, C.hi]).interpolate(d3.interpolateRgb).clamp(true)(v) : C.none;
function heat(v, lim) {   /* green/red diverging around 0 (returns) or 50 (scores) */
  if (!isNum(v)) return '';
  const c = d3.scaleLinear().domain([-lim, 0, lim]).range([C.neg, C.mid, C.pos]).interpolate(d3.interpolateRgb).clamp(true)(v);
  const t = Math.min(1, Math.abs(v) / lim);
  return `background:${c};color:${t > 0.55 ? '#fff' : 'inherit'}`;
}
const badge = (txt, cls) => `<span class="badge ${cls}">${esc(txt)}</span>`;
const stBadge = s => badge(s || 'n/a', { verified: 'b-ok', partial: 'b-slate', unverified: 'b-mute', anomalous: 'b-bad', missing: 'b-warn', fresh: 'b-ok', stale: 'b-bad', ok: 'b-ok', failed: 'b-bad', skipped: 'b-mute', not_run: 'b-mute', supportive: 'b-ok', neutral: 'b-mute', challenging: 'b-bad', favourable: 'b-ok', unfavourable: 'b-bad' }[s] || 'b-warn');
const effect = e => e > 0 ? '<span class="up">▲ supportive</span>' : e < 0 ? '<span class="dn">▼ challenging</span>' : '<span class="flat">● neutral</span>';

/* ---------------- generic sortable table ---------------- */
function table(el, cols, rows, opt = {}) {
  let key = opt.sort || null, dir = opt.dir || -1;
  const draw = () => {
    const col = cols.find(c => c.key === key);
    let data = col ? [...rows].sort((a, b) => {
      const va = col.val ? col.val(a) : a[col.key], vb = col.val ? col.val(b) : b[col.key];
      if (va == null && vb == null) return 0; if (va == null) return 1; if (vb == null) return -1;
      return (va > vb ? 1 : va < vb ? -1 : 0) * dir;
    }) : rows;
    const full = data.length, shown = opt.limit && !opt._all ? data.slice(0, opt.limit) : data;
    data = shown;
    el.innerHTML = `<div class="scroll"><table><thead><tr>${cols.map(c => `<th class="sort ${c.num ? 'r' : ''}" data-k="${c.key}" ${c.key === key ? `aria-sort="${dir > 0 ? 'ascending' : 'descending'}"` : ''} title="${esc(c.title || 'Sort')}">${esc(c.label)}${c.key === key ? (dir > 0 ? ' ↑' : ' ↓') : ''}</th>`).join('')}</tr></thead>
      <tbody>${data.map((r, i) => `<tr class="${opt.href && opt.href(r) ? 'click' : ''}" ${opt.href && opt.href(r) ? `data-h="${esc(opt.href(r))}"` : ''}>${cols.map(c => `<td class="${c.cls ? c.cls(r) : c.num ? 'r' : ''}" ${c.style ? `style="${c.style(r)}"` : ''}>${c.fmt ? c.fmt(r, i) : esc(r[c.key])}</td>`).join('')}</tr>`).join('') || `<tr><td colspan="${cols.length}" class="small">${esc(opt.empty || 'No rows')}</td></tr>`}</tbody></table></div>${full > data.length ? `<p class="small">Showing ${data.length} of ${full} rows (sorted). <button class="btn ghost tmore">Show all ${full}</button></p>` : ''}`;
    const more = $('.tmore', el); if (more) more.onclick = () => { opt._all = true; draw(); };
    $$('th.sort', el).forEach(th => th.onclick = () => { const k = th.dataset.k; dir = k === key ? -dir : (cols.find(c => c.key === k).num ? -1 : 1); key = k; draw(); });
    if (opt.href) $$('tr.click', el).forEach(tr => tr.onclick = () => { location.hash = tr.dataset.h; });
    if (opt.onDraw) opt.onDraw(data);
  };
  draw();
}

/* wide tables: wrap every table in its own focusable scroll frame with indicators; long tables get a sticky header */
function enhanceTables(root = document) {
  root.querySelectorAll('table').forEach(tb => {
    if (tb.closest('.chart, svg') || tb.dataset.noscroll != null) return;
    let sc = tb.parentElement;
    if (!sc.classList.contains('scroll')) { sc = document.createElement('div'); sc.className = 'scroll'; tb.replaceWith(sc); sc.append(tb); }
    if (sc.dataset.enh) return;
    sc.dataset.enh = '1';
    const fr = document.createElement('div'); fr.className = 'tfr'; sc.replaceWith(fr); fr.append(sc);
    const hint = document.createElement('p'); hint.className = 'thint'; hint.textContent = 'More columns: scroll sideways (trackpad, Shift + wheel, arrow keys)'; fr.append(hint);
    const cols = tb.rows[0]?.cells.length || 0, rows = tb.tBodies[0]?.rows.length || 0;
    if (cols >= 5) sc.classList.add('sticky1');
    if (rows > 30) sc.classList.add('tall');
    sc.tabIndex = 0; sc.setAttribute('role', 'region');
    const h = sc.closest('section, div')?.querySelector('h2, h3');
    sc.setAttribute('aria-label', (h ? h.textContent.trim() + ' — ' : '') + 'table, scrollable');
    const upd = () => { const max = sc.scrollWidth - sc.clientWidth;
      fr.classList.toggle('more-r', max > 2 && sc.scrollLeft < max - 2); fr.classList.toggle('more-l', sc.scrollLeft > 2); };
    sc.addEventListener('scroll', upd, { passive: true });
    new ResizeObserver(upd).observe(sc);
    upd();
  });
}
let _enhPending = false;
new MutationObserver(() => { if (_enhPending) return; _enhPending = true; requestAnimationFrame(() => { _enhPending = false; enhanceTables(document.getElementById('view') || document); }); })
  .observe(document.documentElement, { childList: true, subtree: true });

/* ---------------- charts (drawn at real pixel size) ---------------- */
function watch(el, fn) { const ro = new ResizeObserver(() => fn()); ro.observe(el); S.obs.push(ro); fn(); }
function lineChart(el, series, opt = {}) {
  el.innerHTML = '<svg role="img"></svg>';
  const svg = $('svg', el);
  watch(el, () => {
    const W = el.clientWidth, H = el.clientHeight; if (!W || !H) return;
    const m = { l: 44, r: opt.endLabels ? 70 : 12, t: 10, b: 24 };
    const pts = series.map(s => s.dates.map((d, i) => [new Date(d), s.values[i]]).filter(p => isNum(p[1])));
    const all = pts.flat(); if (!all.length) { svg.innerHTML = `<text x="10" y="20">No data</text>`; return; }
    const x = d3.scaleTime().domain(d3.extent(all, p => p[0])).range([m.l, W - m.r]);
    let [y0, y1] = d3.extent(all, p => p[1]); if (opt.y) [y0, y1] = [Math.min(y0, opt.y[0]), Math.max(y1, opt.y[1])];
    const pad = (y1 - y0) * 0.06 || 1; const y = d3.scaleLinear().domain([y0 - pad, y1 + pad]).nice(5).range([H - m.b, m.t]);
    const line = d3.line().x(p => x(p[0])).y(p => y(p[1]));
    const spanD = (x.domain()[1] - x.domain()[0]) / 864e5, spanY = spanD / 365.25;
    const xfmt = MCA.axisFormat(spanD);
    // ticks: yearly for long spans, otherwise d3's calendar-aware ticks, deduplicated by their printed label
    let xt = spanY > 2.2 ? x.ticks(d3.timeYear.every(spanY > 12 ? 5 : spanY > 6 ? 2 : 1)) : x.ticks(W < 520 ? 3 : 6);
    const seen = new Set(); xt = xt.filter(t => { const l = d3.timeFormat(xfmt)(t); if (seen.has(l)) return false; seen.add(l); return true; });
    if (spanD < 1) xt = [x.domain()[0]];
    const yt = y.ticks(4);
    const yf = opt.yfmt || (v => v);
    let h = yt.map(t => `<line x1="${m.l}" x2="${W - m.r}" y1="${y(t)}" y2="${y(t)}" stroke="${C.mute}" stroke-opacity=".18"/><text x="${m.l - 6}" y="${y(t) + 4}" text-anchor="end">${esc(yf(t))}</text>`).join('');
    h += xt.map(t => `<text x="${x(t)}" y="${H - 6}" text-anchor="middle">${esc(d3.timeFormat(xfmt)(t))}</text>`).join('');
    if (opt.ref != null) h += `<line x1="${m.l}" x2="${W - m.r}" y1="${y(opt.ref)}" y2="${y(opt.ref)}" stroke="${C.ink}" stroke-dasharray="3 3" stroke-opacity=".5"/>`;
    if (opt.marker) { const mx = x(new Date(opt.marker)); if (mx >= m.l && mx <= W - m.r) h += `<line x1="${mx}" x2="${mx}" y1="${m.t}" y2="${H - m.b}" stroke="${C.red}" stroke-width="1.5"/><text x="${mx + 4}" y="${m.t + 12}" fill="${C.red}">${esc(opt.markerLabel || '')}</text>`; }
    const labs = [];
    series.forEach((s, i) => { if (!pts[i].length) return; h += `<path d="${line(pts[i])}" fill="none" stroke="${s.color || C.slate}" stroke-width="${s.width || 1.6}" ${s.dash ? 'stroke-dasharray="5 4"' : ''}/>`;
      if (s.dots || pts[i].length <= 12) h += pts[i].map(p => `<circle cx="${x(p[0])}" cy="${y(p[1])}" r="2.6" fill="${s.color || C.slate}"><title>${esc(s.label)} ${esc(d3.timeFormat('%d %b %Y')(p[0]))}: ${esc(yf(p[1]))}</title></circle>`).join('');
      if (opt.endLabels) { const p = pts[i][pts[i].length - 1]; labs.push({ x: x(p[0]) + 4, y: y(p[1]) + 4, c: s.color || C.slate, t: s.label }); } });
    labs.sort((a, b) => a.y - b.y).forEach((l, i, a) => { if (i && l.y - a[i - 1].y < 13) l.y = a[i - 1].y + 13; });
    h += labs.map(l => `<text x="${l.x}" y="${l.y}" fill="${l.c}" style="font-weight:600">${esc(l.t)}</text>`).join('');
    svg.innerHTML = h;
  });
}
function rebase(dates, values, from) {
  let base = null; return values.map((v, i) => { if (dates[i] < from || !isNum(v)) return null; if (base == null) base = v; return v / base * 100; });
}
async function priceChart(el, tickers, opt = {}) {
  const P = await hist('prices_weekly.json');
  if (!P || !P.dates || !P.dates.length) { el.innerHTML = '<p class="small">Price history appears after the next pipeline run writes docs/history/prices_weekly.json.</p>'; return; }
  const host = document.createElement('div'); host.className = 'fig'; host.style.height = (opt.h || 260) + 'px';
  const ctl = document.createElement('div'); ctl.className = 'seg';
  const ranges = [['1Y', 52], ['3Y', 156], ['5Y', 260], ['10Y', 520], ['Max', 99999]].filter(([, n], k, all) => n < P.dates.length || k === all.findIndex(([, m]) => m >= P.dates.length));
  let pick = opt.range || '3Y';
  if (!ranges.some(r => r[0] === pick)) pick = ranges.at(-1)[0];
  ctl.innerHTML = ranges.map(([l]) => `<button id="r-${l}-${tickers[0]}" aria-pressed="${l === pick}">${l}</button>`).join('') + `<span class="small" style="margin-left:8px">Rebased to 100 · weekly adjusted closes to ${esc(fmtET(P.asof))}</span>`;
  el.innerHTML = ''; el.append(ctl, host);
  const cols = [C.slate, C.red, C.mute, C.ink];
  const draw = () => {
    const n = ranges.find(r => r[0] === pick)[1], from = P.dates[Math.max(0, P.dates.length - n)];
    lineChart(host, tickers.filter(t => P.series[t]).map((t, i) => ({ label: t, dates: P.dates, values: rebase(P.dates, P.series[t], from), color: cols[i], width: i ? 1.2 : 2 })),
      { endLabels: true, ref: 100, marker: opt.marker, markerLabel: opt.markerLabel, xfmt: n > 60 ? '%Y' : '%b %y' });
  };
  $$('button', ctl).forEach(b => b.onclick = () => { pick = b.textContent; $$('button', ctl).forEach(x => x.setAttribute('aria-pressed', x === b)); draw(); });
  draw();
}
const bar = (label, v, mid = true) => `<div class="bar"><span>${esc(label)}</span><span class="t ${mid ? 'mid' : ''}"><b style="width:${isNum(v) ? Math.max(1, Math.min(100, v)) : 0}%"></b></span><em>${sc(v)}</em></div>`;
function dbar(v, lim) { if (!isNum(v)) return '<div class="dbar"></div>'; const w = Math.min(50, Math.abs(v) / lim * 50); return `<div class="dbar"><b style="${v >= 0 ? 'left:50%' : `left:${50 - w}%`};width:${w}%;background:${v >= 0 ? C.pos : C.neg}"></b></div>`; }

/* ---------------- shared lookups ---------------- */
const country = iso => S.d.countries.find(c => c.iso3 === iso);
const stock = t => S.d.stocks.find(s => s.ticker === t);
const industry = e => S.d.industries.find(i => i.etf === e);
const indName = e => (industry(e) || {}).name || e;
function sourcesLine(keys) {
  const src = S.d.meta.sources || {};
  return keys.filter(k => src[k]).map(k => { const s = src[k]; return `${esc(s.label || k)}: ${s.latest_observation ? 'data to ' + esc(s.latest_observation) + ', ' : ''}retrieved ${esc(fmtET(s.retrieved_at || 'n/a'))}`; }).join(' · ');
}

/* ======================= 1. GLOBAL OVERVIEW ======================= */
let metric = 'score';
const METRICS = [['score', 'Composite'], ['s_growth', 'Growth'], ['s_inflation', 'Inflation'], ['s_labor', 'Labour'], ['s_lead', 'Leading'], ['s_market', 'Market']];
function viewOverview(sel) {
  const d = S.d, cs = [...d.countries].sort((a, b) => (b.score ?? -1) - (a.score ?? -1)), r = d.regime, m = d.meta;
  const top = cs[0], bot = cs[cs.length - 1];
  const pc = r.phase_counts || {};
  $('#view').innerHTML = `
  <h1>${esc(top.name)} has the strongest macro backdrop, ${esc(bot.name)} the weakest ${window.MCExplain?.button('macro.composite')}</h1>
  <p class="sub">US cycle: <b>${esc(r.us_phase || 'n/a')}</b>${r.us_quadrant ? ' · ' + esc(r.us_quadrant) + ' (' + esc(QUAD[r.us_quadrant] || '') + ')' : ''}. ${esc(m.imf_vintage || '')}; OECD leading indicators to ${esc((m.sources?.oecd_cli || {}).latest_observation || 'n/a')}; prices to ${esc(m.price_asof || 'n/a')}.</p>
  ${m.demo ? '<div class="note">Synthetic demo data: numbers are generated to test the layout, not real.</div>' : ''}
  <div class="kpis">${['Expansion', 'Recovery', 'Slowdown', 'Contraction'].map(p => `<div class="kpi"><b>${pc[p] || 0}</b><span>${p}</span></div>`).join('')}
    <div class="kpi"><b>${r.global_infl_dir > 0 ? 'Rising' : r.global_infl_dir < 0 ? 'Falling' : 'Stable'}</b><span>Global inflation direction</span></div>
    <div class="kpi"><b>${esc(top.iso3)} ${sc(top.score)}</b><span>Top composite score</span></div></div>
  <section class="grid g21">
    <div><div class="seg" id="metric">${METRICS.map(([k, l]) => `<button id="m-${k}" data-m="${k}" aria-pressed="${k === metric}">${l}</button>`).join('')}</div>
      <div class="fig map" id="mapbox"><svg id="map" role="img" aria-label="World map of country scores"></svg><div class="tip" id="tip"></div></div>
      <div class="legend"><span>Weaker</span><i id="lg"></i><span>Stronger</span><span style="margin-left:auto">Grey: not covered</span></div></div>
    <aside class="panel" id="cpanel"></aside>
  </section>
  <section class="sect"><h2>Country rankings</h2><p class="sub">Composite = growth 25%, inflation 15%, labour 10%, leading 25%, market 25%. Sub-scores are cross-sectional: 50 = the 20-country average. Click a row for the full profile.</p><div id="ctable"></div></section>
  <section class="sect grid g3">
    <div><h2>Strongest environments</h2><div id="best"></div></div>
    <div><h2>Weakest environments</h2><div id="worst"></div></div>
    <div><h2>US market indicators</h2><p class="sub">FRED, latest print and 24-month trace</p><div id="macro"></div></div>
  </section>
  <p class="small sect">${sourcesLine(['imf', 'oecd_cli', 'fred', 'prices'])}</p>`;
  $('#lg').style.background = `linear-gradient(90deg,${scoreCol(25)},${scoreCol(50)},${scoreCol(75)})`;
  const byNum = Object.fromEntries(d.countries.map(c => [c.iso_num, c]));
  let cur = sel || top.iso3;
  const feats = topojson.feature(S.world, S.world.objects.countries).features.filter(f => f.id !== '010');
  const box = $('#mapbox'), svg = $('#map');
  const drawMap = () => {
    const W = box.clientWidth; box.style.height = Math.max(220, Math.round(W * 0.5)) + 'px'; const H = box.clientHeight;
    const path = d3.geoPath(d3.geoNaturalEarth1().fitExtent([[4, 4], [W - 4, H - 4]], { type: 'FeatureCollection', features: feats }));
    svg.innerHTML = feats.map(f => { const c = byNum[f.id]; return c ? `<path class="c${cur === c.iso3 ? ' sel' : ''}" data-iso="${esc(c.iso3)}" d="${path(f)}" fill="${scoreCol(c[metric])}"></path>` : `<path class="na" d="${path(f)}"></path>`; }).join('');
    const s = $('.sel', svg); if (s) svg.appendChild(s);
  };
  const panel = iso => {
    cur = iso; const c = country(iso);
    const t = Object.entries(c.tilts || {}).sort((a, b) => b[1] - a[1]);
    $('#cpanel').innerHTML = `<div style="display:flex;justify-content:space-between;gap:8px"><h2>${esc(c.name)}</h2><span class="small">#${sc(c.rank)} of ${d.countries.length}</span></div>
      <div style="display:flex;align-items:baseline;gap:12px"><span class="big">${sc(c.score)}</span><span class="small">composite · coverage ${pctu(c.coverage)}</span></div>
      <p style="margin:8px 0 2px"><b>${esc(c.phase || 'Phase n/a')}</b>${c.quadrant ? ' · ' + esc(c.quadrant) : ''}</p><p class="small">${esc(m.phase_notes?.[c.phase] || '')}</p>
      ${bar('Growth', c.s_growth)}${bar('Inflation', c.s_inflation)}${bar('Labour', c.s_labor)}${bar('Leading', c.s_lead)}${bar('Market', c.s_market)}
      <p class="small" style="margin-top:8px">Favour: ${t.filter(x => x[1] > 0.5).slice(0, 3).map(x => `<span class="pill up">${esc(SEC[x[0]])}</span>`).join('') || 'none'}<br>Underweight: ${t.filter(x => x[1] < -0.5).slice(-3).map(x => `<span class="pill dn">${esc(SEC[x[0]])}</span>`).join('') || 'none'}</p>
      <a class="btn ghost" href="#/country/${esc(c.iso3)}" style="display:inline-block;text-decoration:none;margin-top:6px">Full country profile →</a>`;
    drawMap();
  };
  $('#metric').onclick = e => { const b = e.target.closest('button'); if (!b) return; metric = b.dataset.m; $$('#metric button').forEach(x => x.setAttribute('aria-pressed', x === b)); drawMap(); };
  svg.onclick = e => { const p = e.target.closest('path.c'); if (p) panel(p.dataset.iso); };
  svg.ondblclick = e => { const p = e.target.closest('path.c'); if (p) location.hash = '#/country/' + p.dataset.iso; };
  const tip = $('#tip');
  svg.onmousemove = e => { const p = e.target.closest('path.c'); if (!p) { tip.style.display = 'none'; return; } const c = country(p.dataset.iso), rb = box.getBoundingClientRect();
    tip.textContent = `${c.name}: ${METRICS.find(x => x[0] === metric)[1]} ${sc(c[metric])} · ${c.phase || ''}`; tip.style.display = 'block'; tip.style.left = Math.min(e.clientX - rb.left + 12, rb.width - tip.offsetWidth - 4) + 'px'; tip.style.top = (e.clientY - rb.top + 12) + 'px'; };
  svg.onmouseleave = () => tip.style.display = 'none';
  watch(box, drawMap); panel(cur);
  const yr = m.year;
  table($('#ctable'), [
    { key: 'rank', label: '#', num: true, fmt: r => sc(r.rank) },
    { key: 'name', label: 'Country', fmt: r => `<b>${esc(r.name)}</b>` },
    { key: 'phase', label: 'Phase' }, { key: 'quadrant', label: 'Regime' },
    { key: 'score', label: 'Score', num: true, fmt: r => sc(r.score), cls: () => 'hm', style: r => heat(isNum(r.score) ? r.score - 50 : null, 25) },
    ...[['s_growth', 'Growth'], ['s_inflation', 'Infl.'], ['s_labor', 'Labour'], ['s_lead', 'Leading'], ['s_market', 'Market']].map(([k, l]) => ({ key: k, label: l, num: true, fmt: r => sc(r[k]), cls: () => 'hm', style: r => heat(isNum(r[k]) ? r[k] - 50 : null, 30) })),
    { key: 'gdp_next', label: `GDP ${yr + 1}`, num: true, fmt: r => f1(r.gdp_next) }, { key: 'cpi_next', label: `CPI ${yr + 1}`, num: true, fmt: r => f1(r.cpi_next) },
    { key: 'unemp_next', label: `Unemp. ${yr + 1}`, num: true, fmt: r => f1(r.unemp_next) }, { key: 'cli', label: 'CLI', num: true, fmt: r => f1(r.cli) },
    { key: 'cli_3m', label: 'CLI 3m', num: true, fmt: r => isNum(r.cli_3m) ? (r.cli_3m >= 0 ? '+' : '') + r.cli_3m.toFixed(2) : '–' },
    { key: 'etf_12_1', label: 'ETF 12-1m', num: true, fmt: r => pct(r.etf_12_1) }], d.countries, { sort: 'score', href: r => '#/country/' + r.iso3 });
  const why = c => { const subs = [['Growth', c.s_growth], ['Inflation', c.s_inflation], ['Labour', c.s_labor], ['Leading', c.s_lead], ['Market', c.s_market]].filter(x => isNum(x[1])).sort((a, b) => b[1] - a[1]); return { hi: subs.slice(0, 2), lo: subs.slice(-2) }; };
  const card = (c, best) => { const w = why(c); return `<div style="padding:8px 0;border-bottom:1px solid var(--rule)"><a href="#/country/${esc(c.iso3)}"><b>${esc(c.name)}</b></a> <span class="small">${sc(c.score)} · ${esc(c.phase || '')}</span><br><span class="small">${best ? 'Strong on ' + w.hi.map(x => `${x[0]} ${sc(x[1])}`).join(', ') : 'Weak on ' + w.lo.map(x => `${x[0]} ${sc(x[1])}`).join(', ')}</span></div>`; };
  $('#best').innerHTML = cs.slice(0, 3).map(c => card(c, true)).join('');
  $('#worst').innerHTML = cs.slice(-3).reverse().map(c => card(c, false)).join('');
  $('#macro').innerHTML = (d.us_macro || []).map(m2 => {
    const s = (m2.spark || []).filter(isNum); let pl = '';
    if (s.length > 1) { const lo = Math.min(...s), hi = Math.max(...s), rg = hi - lo || 1; pl = s.map((v, i) => `${(i / (s.length - 1) * 62 + 1).toFixed(1)},${(20 - (v - lo) / rg * 18).toFixed(1)}`).join(' '); }
    const col = m2.signal > 0 ? C.pos : m2.signal < 0 ? C.neg : C.mute;
    const val = !isNum(m2.value) ? '–' : m2.unit === '$' ? '$' + m2.value.toFixed(0) : m2.unit === 'k' ? m2.value.toFixed(0) + 'k' : m2.value.toFixed(m2.unit === 'pp' ? 2 : 1) + (m2.unit === '%' ? '%' : m2.unit === 'pp' ? 'pp' : '');
    return `<div style="display:grid;grid-template-columns:.7em minmax(0,1fr) 64px 4.2em;gap:8px;align-items:center;padding:4px 0;border-bottom:1px solid var(--rule);font-size:14px"><i style="width:9px;height:9px;border-radius:50%;background:${col}"></i><span>${esc(m2.label)}<br><span class="small">${esc(m2.note)}</span></span><svg viewBox="0 0 64 22" preserveAspectRatio="none" style="width:64px;height:22px"><polyline points="${pl}" fill="none" stroke="${col}" stroke-width="1.5" vector-effect="non-scaling-stroke"/></svg><span class="r mono" style="text-align:right">${esc(val)}</span></div>`;
  }).join('');
}

function viewCountry(iso) {
  const c = country(iso); if (!c) return notFound('country ' + iso);
  const yr = S.d.meta.year, t = Object.entries(c.tilts || {}).sort((a, b) => b[1] - a[1]);
  const exposed = S.d.stocks.map(s => { const r = (s.geo?.regions || []).find(x => x.mapping === 'country' && x.countries[0] === iso); return r ? { ...s, share: r.share } : null; }).filter(Boolean).sort((a, b) => b.share - a.share);
  const hq = S.d.stocks.filter(s => s.country === c.name);
  $('#view').innerHTML = `<p class="small"><a href="#/overview">Global overview</a> › ${esc(c.name)}</p>
  <h1>${esc(c.name)}: ${esc(c.phase || 'phase n/a')}${c.quadrant ? ', ' + esc(c.quadrant.toLowerCase()) : ''}</h1>
  <p class="sub">${esc(S.d.meta.phase_notes?.[c.phase] || '')}</p>
  <div class="kpis"><div class="kpi"><b>${sc(c.score)}</b><span>Composite score</span></div><div class="kpi"><b>#${sc(c.rank)}</b><span>of ${S.d.countries.length} economies</span></div>
    <div class="kpi"><b>${f1(c.gdp_next)}%</b><span>IMF real GDP ${yr + 1}</span></div><div class="kpi"><b>${f1(c.cpi_next)}%</b><span>IMF CPI ${yr + 1}</span></div>
    <div class="kpi"><b>${f1(c.cli)}</b><span>OECD CLI ${esc(c.cli_asof || '')}</span></div><div class="kpi"><b>${pct(c.etf_12_1)}</b><span>${esc(c.etf)} 12-1m return</span></div></div>
  ${narrativeBlock(c)}
  <section class="grid g2">
    <div><h2>Score breakdown</h2>${bar('Growth', c.s_growth)}${bar('Inflation', c.s_inflation)}${bar('Labour', c.s_labor)}${bar('Leading', c.s_lead)}${bar('Market', c.s_market)}
      <table style="margin-top:12px"><thead><tr><th></th><th class="r">${yr}</th><th class="r">${yr + 1}</th></tr></thead><tbody>
      <tr><td>Real GDP growth %</td><td class="r">${f1(c.gdp_cur)}</td><td class="r">${f1(c.gdp_next)}</td></tr>
      <tr><td>CPI inflation %</td><td class="r">${f1(c.cpi_cur)}</td><td class="r">${f1(c.cpi_next)}</td></tr>
      <tr><td>Unemployment %</td><td class="r">${f1(c.unemp_cur)}</td><td class="r">${f1(c.unemp_next)}</td></tr>
      <tr><td>GDP trend (10y median)</td><td class="r" colspan="2">${f1(c.gdp_trend)}</td></tr></tbody></table>
      <p class="small">IMF ${esc(S.d.meta.imf_vintage || 'WEO')} forecasts.</p>
      <p>Favour: ${t.filter(x => x[1] > 0.5).map(x => `<a class="pill up" href="#/sector/${x[0]}">${esc(SEC[x[0]])}</a>`).join('') || 'none'}<br>Underweight: ${t.filter(x => x[1] < -0.5).map(x => `<a class="pill dn" href="#/sector/${x[0]}">${esc(SEC[x[0]])}</a>`).join('') || 'none'}</p></div>
    <div><h2>Leading indicator</h2><p class="sub">OECD CLI, amplitude adjusted (100 = trend), last 24 months</p><div class="fig" id="clich" style="height:200px"></div>
      <h2 style="margin-top:14px">Equity market (${esc(c.etf)} vs SPY)</h2><div id="etfch"></div></div>
  </section>
  <section class="sect"><h2>Composite score history</h2><div id="chist"></div></section>
  ${explainSection(c)}
  <section class="sect grid g2">
    <div><h2>Largest reported revenue exposure</h2><p class="sub">Companies reporting ${esc(c.name)} as a separate geographic revenue segment in their latest annual report</p><div id="exp"></div></div>
    <div><h2>Headquartered here</h2><p class="sub">Headquarters only; not a measure of economic exposure</p><div id="hq"></div></div>
  </section>`;
  if (c.cli_hist && c.cli_asof) {
    const [y, mo] = c.cli_asof.split('-').map(Number), n = c.cli_hist.length;
    const dates = c.cli_hist.map((_, i) => { const k = mo - 1 - (n - 1 - i); const dt = new Date(Date.UTC(y, k, 1)); return dt.toISOString().slice(0, 10); });
    lineChart($('#clich'), [{ label: 'CLI', dates, values: c.cli_hist, color: C.slate, width: 2 }], { ref: 100 });
  } else { const e = $('#clich'); e.style.height = 'auto'; e.style.minHeight = '0'; e.innerHTML = '<p class="small">No OECD leading indicator for this economy, so the leading-indicator factor is not scored and the regime is assigned from IMF forecasts.</p>'; }
  priceChart($('#etfch'), [c.etf, 'SPY'].filter((v, i, a) => a.indexOf(v) === i));
  scoreHistory($('#chist'), { group: 'countries', keys: [iso], options: S.d.countries.map(x => [x.iso3, x.name]), height: 200 });
  const sl = [{ key: 'ticker', label: 'Ticker', fmt: r => `<b>${esc(r.ticker)}</b>` }, { key: 'name', label: 'Company' }, { key: 'score', label: 'Score', num: true, fmt: r => sc(r.score) }];
  table($('#exp'), [...sl, { key: 'share', label: 'Revenue share', num: true, fmt: r => pctu(r.share) }], exposed, { sort: 'share', href: r => '#/stock/' + r.ticker, empty: 'No company in the universe reports this country as a separate segment (or geographic data has not been collected yet).' });
  table($('#hq'), sl, [...hq].sort((a, b) => b.score - a.score).slice(0, 15), { sort: 'score', href: r => '#/stock/' + r.ticker, empty: 'No stocks in the universe are headquartered here.' });
  if (hq.length > 15) $('#hq').insertAdjacentHTML('beforeend', `<p class="small"><a href="#/screener?country=${encodeURIComponent(c.name)}">All ${hq.length} in the screener →</a></p>`);
}


/* ---------------- score history: archived snapshots (solid) + reconstructed month-ends (dashed) ---------------- */
let SHIST;
const PALETTE = () => [C.slate, C.red, '#2a9d8f', '#e9a03b', '#7b5ea7', '#4d908e', '#c8553d', '#577590'];
async function scoreHistory(el, o) {
  const ts = await hist('timeseries.json');
  if (SHIST === undefined) SHIST = await getJSON('score_history.json', true).catch(() => null);
  const A = ts && ts[o.group] ? ts : null, R = SHIST && SHIST[o.group] ? SHIST : null;
  const allD = [...(A?.dates || []), ...(R?.dates || [])].sort(), first = allD[0], last = allD[allD.length - 1];
  const st = el._st = el._st || { range: 'MAX', keys: o.keys.slice(0, 6) };
  const nA = A ? A.dates.length : 0, nR = R ? R.dates.length : 0;
  if (nA < 2 && nR < 2) {
    el.innerHTML = `<p class="small">No score history yet. Archived snapshots: ${nA}${nA ? ` (${esc(A.dates[0])})` : ''}. The daily pipeline archives one snapshot per run, so this chart fills in going forward; the latest score is never copied backwards to fake a history.</p>`; return;
  }
  const name = k => (o.options.find(x => x[0] === k) || [k, k])[1];
  const ranges = ['1Y', '3Y', '5Y', 'MAX'];
  el.innerHTML = `<div class="hbar"><div class="seg sh-r">${ranges.map(r => `<button data-v="${r}" aria-pressed="${st.range === r}" ${MCA.rangeAvailable(first, last, r) ? '' : `disabled title="History starts ${esc(first)}"`}>${r}</button>`).join('')}</div>
    <div class="sh-chips">${st.keys.map((k, i) => `<span class="chip" style="border-color:${PALETTE()[i % 8]}">${esc(name(k))} <button data-x="${esc(k)}" aria-label="Remove ${esc(name(k))}">×</button></span>`).join('')}
    <select class="sh-add"><option value="">Compare…</option>${o.options.filter(x => !st.keys.includes(x[0])).map(x => `<option value="${esc(x[0])}">${esc(x[1])}</option>`).join('')}</select></div></div>
    <div class="fig sh-fig" style="height:${o.height || 220}px"></div>
    <p class="small sh-note"></p>`;
  const from = MCA.rangeFrom(last, st.range), series = [];
  st.keys.forEach((k, i) => {
    const col = PALETTE()[i % 8];
    if (R) { const p = MCA.seriesPoints(R.dates, R[o.group][k], from); if (p.length) series.push({ label: name(k) + ' (recon.)', dates: p.map(x => x[0]), values: p.map(x => x[1]), color: col, dash: true, width: 1.3 }); }
    if (A) { const p = MCA.seriesPoints(A.dates, A[o.group][k], from); if (p.length) series.push({ label: name(k), dates: p.map(x => x[0]), values: p.map(x => x[1]), color: col, width: 2 }); }
  });
  lineChart($('.sh-fig', el), series, { ref: 50, y: [30, 70], endLabels: false });
  const shown = series.flatMap(x => x.dates).sort();
  $('.sh-note', el).innerHTML = `Showing ${esc(shown[0] || '–')} to ${esc(shown[shown.length - 1] || '–')}. <b>Solid</b>: archived published scores (${nA} snapshot${nA === 1 ? '' : 's'}${nA ? ' since ' + esc(A.dates[0]) : ''}, genuine point-in-time). <b>Dashed</b>: ${nR ? `reconstructed month-end scores (${nR} months since ${esc(R.dates[0])}). ${esc(R.note || '')}` : 'no reconstruction available.'}`;
  $$('.sh-r button', el).forEach(b => b.onclick = () => { st.range = b.dataset.v; scoreHistory(el, o); });
  $$('[data-x]', el).forEach(b => b.onclick = () => { st.keys = st.keys.filter(k => k !== b.dataset.x); scoreHistory(el, o); });
  $('.sh-add', el).onchange = e => { if (e.target.value) { st.keys = [...st.keys, e.target.value].slice(-8); scoreHistory(el, o); } };
}

/* ======================= 2. SECTOR RANKINGS ======================= */
async function viewSectors() {
  const d = S.d, ss = [...d.sectors].sort((a, b) => b.score - a.score);
  $('#view').innerHTML = `<h1>${esc(ss[0].name)} leads the sectors; ${esc(ss[ss.length - 1].name)} lags</h1>
  <p class="sub">Composite = cycle fit 40%, momentum 35% (12-1m 60%, 6m 40%), trend vs 200-day average 25%. Cycle fit weights the US cycle 60% and the other 19 economies 40%. US cycle: <b>${esc(d.regime.us_phase || 'n/a')}</b>.</p>
  <section><h2>Sector heatmap</h2><p class="sub">Scores coloured around 50, returns around zero. Click a sector to drill down.</p><div id="heat"></div></section>
  <section class="sect grid g2"><div><h2>Sector score history</h2><div id="shist"></div></div><div><h2>Industry score history</h2><div id="ihist"></div></div></section>
  <section class="sect"><h2>Industries</h2><p class="sub">24 industry ETF proxies; cycle fit adds an inflation sensitivity. <b>Relative</b> is the research model's momentum-and-trend score with no macro input (<a href="#/allocation">macro allocation</a>). Click to screen the stocks mapped to an industry.</p><div id="ind"></div></section>
  <p class="small sect">${sourcesLine(['prices'])}</p>`;
  table($('#heat'), [
    { key: 'rank', label: '#', num: true, fmt: r => sc(r.rank) }, { key: 'name', label: 'Sector', fmt: r => `<b>${esc(r.name)}</b> <span class="small">${esc(r.etf)}</span>` },
    ...[['score', 'Score'], ['s_regime', 'Cycle fit'], ['s_momentum', 'Momentum'], ['s_trend', 'Trend']].map(([k, l]) => ({ key: k, label: l, num: true, fmt: r => sc(r[k]), cls: () => 'hm', style: r => heat(isNum(r[k]) ? r[k] - 50 : null, 30) })),
    { key: 'tilt', label: 'Tilt', num: true, fmt: r => (r.tilt >= 0 ? '+' : '') + f2(r.tilt), cls: () => 'hm', style: r => heat(r.tilt, 2) },
    ...[['mom_6m', '6m', 0.3], ['mom_12_1', '12-1m', 0.4], ['rel_6m', 'vs SPY 6m', 0.2], ['trend', 'vs 200d', 0.15]].map(([k, l, lim]) => ({ key: k, label: l, num: true, fmt: r => pct(r[k], 1), cls: () => 'hm', style: r => heat(r[k], lim) }))],
    d.sectors, { sort: 'score', href: r => '#/sector/' + r.code });
  scoreHistory($('#shist'), { group: 'sectors', keys: ss.slice(0, 3).concat(ss.slice(-2)).map(x => x.code), options: ss.map(x => [x.code, x.name]) });
  scoreHistory($('#ihist'), { group: 'industries', keys: [...d.industries].sort((a, b) => b.score - a.score).slice(0, 4).map(x => x.etf), options: d.industries.map(x => [x.etf, x.name + ' (' + x.etf + ')']) });
  const counts = {}; d.stocks.forEach(s => { if (s.industry_etf) counts[s.industry_etf] = (counts[s.industry_etf] || 0) + 1; });
  const rel = Object.fromEntries(((d.allocation || {}).relative_ranking || []).map(r => [r.etf, r.relative_score]));
  table($('#ind'), [
    { key: 'rank', label: '#', num: true, fmt: r => sc(r.rank) }, { key: 'name', label: 'Industry', fmt: r => `<b>${esc(r.name)}</b> <span class="small">${esc(r.etf)}</span>` },
    { key: 'sector', label: 'Sector', fmt: r => esc(SEC[r.sector]) },
    { key: 'score', label: 'Score', num: true, fmt: r => sc(r.score), cls: () => 'hm', style: r => heat(r.score - 50, 30) },
    { key: 'rel', label: 'Relative', title: 'Research model: momentum and trend only, no macro input (paper mode)', num: true, val: r => rel[r.etf], fmt: r => sc(rel[r.etf]), cls: () => 'hm', style: r => heat(isNum(rel[r.etf]) ? rel[r.etf] - 50 : null, 30) },
    { key: 'tilt', label: 'Tilt', num: true, fmt: r => (r.tilt >= 0 ? '+' : '') + f2(r.tilt), cls: () => 'hm', style: r => heat(r.tilt, 2) },
    ...[['mom_6m', '6m', 0.3], ['mom_12_1', '12-1m', 0.5], ['trend', 'vs 200d', 0.2]].map(([k, l, lim]) => ({ key: k, label: l, num: true, fmt: r => pct(r[k], 1), cls: () => 'hm', style: r => heat(r[k], lim) })),
    { key: 'n', label: 'Stocks', num: true, val: r => counts[r.etf] || 0, fmt: r => counts[r.etf] || 0 }], d.industries, { sort: 'score', href: r => '#/screener?industry=' + r.etf });
}
function viewSector(code) {
  const s = S.d.sectors.find(x => x.code === code); if (!s) return notFound('sector ' + code);
  const inds = S.d.industries.filter(i => i.sector === code), stocks = S.d.stocks.filter(x => x.sector === code);
  $('#view').innerHTML = `<p class="small"><a href="#/sectors">Sector rankings</a> › ${esc(s.name)}</p>
  <h1>${esc(s.name)}: #${sc(s.rank)} of ${S.d.sectors.length}, score ${sc(s.score)}</h1>
  <p class="sub">Proxy ${esc(s.etf)}. Cycle tilt ${(s.tilt >= 0 ? '+' : '') + f2(s.tilt)} under the current regime mix.</p>
  <div class="kpis"><div class="kpi"><b>${sc(s.s_regime)}</b><span>Cycle fit</span></div><div class="kpi"><b>${sc(s.s_momentum)}</b><span>Momentum</span></div><div class="kpi"><b>${sc(s.s_trend)}</b><span>Trend</span></div>
    <div class="kpi"><b>${pct(s.mom_6m, 1)}</b><span>6-month return</span></div><div class="kpi"><b>${pct(s.mom_12_1, 1)}</b><span>12-1m return</span></div><div class="kpi"><b>${pct(s.rel_6m, 1)}</b><span>vs SPY, 6m</span></div></div>
  <section class="grid g2"><div><h2>${esc(s.etf)} vs SPY</h2><div id="sch"></div></div>
    <div><h2>Industries in this sector</h2><div id="sind"></div></div></section>
  <section class="sect"><h2>Top stocks in ${esc(s.name)}</h2><p class="sub"><a href="#/screener?sector=${esc(code)}">Open in the screener →</a></p><div id="sst"></div></section>`;
  priceChart($('#sch'), [s.etf, 'SPY']);
  table($('#sind'), [{ key: 'name', label: 'Industry', fmt: r => `<b>${esc(r.name)}</b> <span class="small">${esc(r.etf)}</span>` }, { key: 'rank', label: 'Rank', num: true, fmt: r => '#' + sc(r.rank) },
    { key: 'score', label: 'Score', num: true, fmt: r => sc(r.score), cls: () => 'hm', style: r => heat(r.score - 50, 30) }, { key: 'mom_12_1', label: '12-1m', num: true, fmt: r => pct(r.mom_12_1, 1) }], inds, { sort: 'score', href: r => '#/screener?industry=' + r.etf, empty: 'No industry ETF proxy in this sector.' });
  table($('#sst'), screenerCols().filter(c => ['rank', 'ticker', 'name', 'industry', 'score', 's_momentum', 's_quality', 's_value', 'fpe', 'roe', 'prov'].includes(c.key)), stocks, { sort: 'score', href: r => '#/stock/' + r.ticker });
}

/* ======================= 3. STOCK SCREENER ======================= */
const ARCH = a => ((S.d.meta.stock_model || {}).research?.archetypes?.[a]?.label) || a || '–';
const V2F = { quality: 'Quality', growth: 'Growth', momentum: 'Momentum', valuation: 'Valuation', balance: 'Balance sheet', operating: 'Industry operating' };
function screenerCols() {
  return [
    { key: 'rank', label: '#', num: true, fmt: r => sc(r.rank) },
    { key: 'ticker', label: 'Ticker', fmt: r => `<b>${esc(r.ticker)}</b>` },
    { key: 'name', label: 'Company', fmt: r => `<span class="cell" title="${esc(r.name)}">${esc(r.name)}</span>` },
    { key: 'sector', label: 'Sector', fmt: r => `<span class="cell">${esc(SEC[r.sector] || r.sector)}</span>` },
    { key: 'industry', label: 'Industry', fmt: r => `<span class="cell" title="${esc(r.industry || '')}">${esc(r.industry || '–')}</span>` },
    { key: 'country', label: 'HQ', fmt: r => `<span class="cell">${esc(r.country || '–')}</span>` },
    { key: 'score', label: 'Score', num: true, fmt: r => sc(r.score), cls: () => 'hm', style: r => heat(isNum(r.score) ? r.score - 50 : null, 25) },
    { key: 'score_v2', label: 'v2', title: 'Industry-aware score (stock-v2, research; not used by recommendations)', num: true, fmt: r => sc(r.score_v2), cls: () => 'hm', style: r => heat(isNum(r.score_v2) ? r.score_v2 - 50 : null, 25) },
    ...['momentum', 'quality', 'value', 'analyst'].map(k => ({ key: 's_' + k, label: k[0].toUpperCase() + k.slice(1, 4) + '.', title: FACT[k], num: true, fmt: r => sc(r['s_' + k]), cls: () => 'hm', style: r => heat(isNum(r['s_' + k]) ? r['s_' + k] - 50 : null, 35) })),
    { key: 'val_upside', label: 'Upside', title: 'Research valuation (valuation-6b): base-case value per share vs price. Not a recommendation input.', num: true, fmt: r => r.val_status === 'not_valued' ? '<span class="small">n/v</span>' : pct(r.val_upside) },
    { key: 'mcap', label: 'Mkt cap', num: true, fmt: r => money(r.mcap) },
    { key: 'tpe', label: 'P/E', num: true, fmt: r => mult(r.tpe) },
    { key: 'fpe', label: 'Fwd P/E', num: true, fmt: r => mult(r.fpe) },
    { key: 'roe', label: 'ROE', num: true, fmt: r => pctu(r.roe) },
    { key: 'op_margin', label: 'Op. margin', num: true, fmt: r => pctu(r.op_margin) },
    { key: 'archetype', label: 'Archetype', fmt: r => `<span class="cell">${esc(ARCH(r.archetype))}</span>` },
    { key: 'lifecycle', label: 'Lifecycle', fmt: r => `<span class="cell">${esc(r.lifecycle || '–')}</span>` },
    { key: 'confidence_v2', label: 'v2 conf.', val: r => ({ high: 3, medium: 2, low: 1 }[r.confidence_v2] || 0), fmt: r => r.confidence_v2 ? badge(r.confidence_v2, { high: 'b-ok', medium: 'b-slate', low: 'b-warn' }[r.confidence_v2]) : '–' },
    { key: 'vstatus', label: 'Verification', val: r => r.verification?.status, fmt: r => stBadge(r.verification?.status) },
    { key: 'prov', label: 'Score', val: r => r.provisional ? 1 : 0, fmt: r => r.provisional ? badge('provisional', 'b-warn') : badge('final', 'b-ok') }];
}
let SF = null;
function viewScreener(params) {
  const d = S.d;
  const fresh = { q: '', sector: '', industry: '', country: '', exposure: '', minScore: '', minMom: '', minQual: '', minVal: '', minAn: '', mcapMin: '', mcapMax: '', peMax: '', fpeMax: '', roeMin: '', omMin: '', vstatus: '', prov: '', minV2: '', arch: '', life: '', conf: '', minV2q: '', minV2v: '' };
  if (!SF || params.toString()) SF = { ...fresh };
  for (const [k, v] of params) if (k in SF) SF[k] = v;
  const opts = (vals, cur) => vals.map(([v, l]) => `<option value="${esc(v)}" ${v === cur ? 'selected' : ''}>${esc(l)}</option>`).join('');
  const hqs = [...new Set(d.stocks.map(s => s.country).filter(Boolean))].sort();
  const num = (id, label, ph) => `<label>${label}<input id="f-${id}" inputmode="decimal" value="${esc(SF[id])}" placeholder="${ph}"></label>`;
  $('#view').innerHTML = `<h1>Stock screener</h1><p class="sub">${d.stocks.length} stocks scored. Composite = sector cycle fit 30%, momentum 25%, quality 20%, value 15%, analyst 10%. Quality and value are compared within each sector. <b>v2</b> is the industry-aware research score (peer-relative, industry-specific metrics); it does not drive recommendations. Inputs flagged as anomalous are excluded and the score is marked provisional.</p>
  <section class="grid" style="grid-template-columns:minmax(0,15em) minmax(0,1fr)" id="scr">
    <details open class="filters" id="fbox"><summary class="small" style="cursor:pointer">Filters</summary><div class="filters" style="margin-top:8px">
      <label>Ticker or company<input id="f-q" value="${esc(SF.q)}" placeholder="e.g. NVDA or bank"></label>
      <label>Sector<select id="f-sector"><option value="">All</option>${opts(Object.entries(SEC), SF.sector)}</select></label>
      <label>Industry proxy<select id="f-industry"><option value="">All</option>${opts(d.industries.map(i => [i.etf, `${i.name} (${i.etf})`]).sort((a, b) => a[1].localeCompare(b[1])), SF.industry)}</select></label>
      <label>Headquarters country<select id="f-country"><option value="">All</option>${opts(hqs.map(h => [h, h]), SF.country)}</select></label>
      <label>Revenue exposure ≥ 10% to<select id="f-exposure"><option value="">Any</option>${opts(d.countries.map(c => [c.iso3, c.name]).sort((a, b) => a[1].localeCompare(b[1])), SF.exposure)}</select></label>
      <div class="range">${num('minScore', 'Min score', '0')}${num('minMom', 'Min momentum', '0')}</div>
      <div class="range">${num('minQual', 'Min quality', '0')}${num('minVal', 'Min value', '0')}</div>
      <div class="range">${num('minAn', 'Min analyst', '0')}${num('roeMin', 'Min ROE %', '')}</div>
      <div class="range">${num('mcapMin', 'Mkt cap ≥ $B', '')}${num('mcapMax', 'Mkt cap ≤ $B', '')}</div>
      <div class="range">${num('peMax', 'P/E ≤', '')}${num('fpeMax', 'Fwd P/E ≤', '')}</div>
      ${num('omMin', 'Min operating margin %', '')}
      <label>Verification<select id="f-vstatus"><option value="">Any</option>${opts([['verified', 'Verified'], ['partial', 'Partially verified'], ['unverified', 'Unverified'], ['anomalous', 'Has anomalies'], ['missing', 'Missing']], SF.vstatus)}</select></label>
      <details ${SF.minV2 || SF.arch || SF.life || SF.conf || SF.minV2q || SF.minV2v ? 'open' : ''}><summary class="small" style="cursor:pointer">Industry-aware score (v2, research)</summary>
      <label>Archetype<select id="f-arch"><option value="">All</option>${opts([...new Set(d.stocks.map(s => s.archetype).filter(Boolean))].map(a => [a, ARCH(a)]).sort((a, b) => a[1].localeCompare(b[1])), SF.arch)}</select></label>
      <label>Lifecycle<select id="f-life"><option value="">All</option>${opts([...new Set(d.stocks.map(s => s.lifecycle).filter(Boolean))].sort().map(x => [x, x]), SF.life)}</select></label>
      <label>v2 confidence<select id="f-conf"><option value="">Any</option>${opts([['high', 'High'], ['medium', 'Medium or better'], ['low', 'Any (incl. low)']], SF.conf)}</select></label>
      <div class="range">${num('minV2', 'Min v2 score', '0')}${num('minV2q', 'Min v2 quality', '0')}</div>${num('minV2v', 'Min v2 valuation', '0')}</details>
      <label>Score status<select id="f-prov"><option value="">Any</option>${opts([['final', 'Final'], ['provisional', 'Provisional']], SF.prov)}</select></label>
      <div style="display:flex;gap:8px"><button class="btn ghost" id="f-reset">Reset</button><button class="btn ghost" id="f-csv">Download CSV</button></div></div></details>
    <div><p class="small" id="count"></p><div id="stbl"></div></div>
  </section>`;
  if (innerWidth < 760) { $('#scr').style.gridTemplateColumns = 'minmax(0,1fr)'; $('#fbox').open = false; }
  let shown = [];
  const n = v => v === '' || v == null ? null : Number(v);
  const apply = () => {
    const f = SF, q = f.q.trim().toLowerCase();
    shown = d.stocks.filter(s => {
      if (q && !(s.ticker.toLowerCase().includes(q) || (s.name || '').toLowerCase().includes(q))) return false;
      if (f.sector && s.sector !== f.sector) return false;
      if (f.industry && s.industry_etf !== f.industry) return false;
      if (f.country && s.country !== f.country) return false;
      if (f.exposure && !(s.geo?.regions || []).some(r => r.mapping === 'country' && r.countries[0] === f.exposure && r.share >= 0.1)) return false;
      const ge = (v, m) => m == null || (isNum(v) && v >= m), le = (v, m) => m == null || (isNum(v) && v <= m);
      if (!ge(s.score, n(f.minScore)) || !ge(s.s_momentum, n(f.minMom)) || !ge(s.s_quality, n(f.minQual)) || !ge(s.s_value, n(f.minVal)) || !ge(s.s_analyst, n(f.minAn))) return false;
      if (!ge(s.mcap, n(f.mcapMin) == null ? null : n(f.mcapMin) * 1e9) || !le(s.mcap, n(f.mcapMax) == null ? null : n(f.mcapMax) * 1e9)) return false;
      if (!le(s.tpe, n(f.peMax)) || !le(s.fpe, n(f.fpeMax))) return false;
      if (!ge(s.roe, n(f.roeMin) == null ? null : n(f.roeMin) / 100) || !ge(s.op_margin, n(f.omMin) == null ? null : n(f.omMin) / 100)) return false;
      if (f.vstatus && s.verification?.status !== f.vstatus) return false;
      if (f.prov && (f.prov === 'provisional') !== !!s.provisional) return false;
      if (f.arch && s.archetype !== f.arch) return false;
      if (f.life && s.lifecycle !== f.life) return false;
      if (f.conf === 'high' && s.confidence_v2 !== 'high') return false;
      if (f.conf === 'medium' && !['high', 'medium'].includes(s.confidence_v2)) return false;
      if (!ge(s.score_v2, n(f.minV2)) || !ge(s.v2_quality, n(f.minV2q)) || !ge(s.v2_valuation, n(f.minV2v))) return false;
      return true;
    });
    $('#count').textContent = `${shown.length} of ${d.stocks.length} stocks match. Click a row for the full profile; click a heading to sort.`;
    table($('#stbl'), screenerCols(), shown, { sort: 'score', href: r => '#/stock/' + r.ticker, empty: 'No stocks match these filters.' });
  };
  $$('[id^="f-"]').forEach(el => { if (el.tagName === 'BUTTON') return; el.addEventListener(el.tagName === 'SELECT' ? 'change' : 'input', () => { SF[el.id.slice(2)] = el.value; apply(); }); });
  $('#f-reset').onclick = () => { SF = { ...fresh }; location.hash = '#/screener'; viewScreener(new URLSearchParams()); };
  $('#f-csv').onclick = () => {
    const cols = ['rank', 'ticker', 'name', 'sector', 'industry', 'country', 'score', 'score_v2', 'archetype', 'lifecycle', 'confidence_v2', 'v2_quality', 'v2_growth', 'v2_momentum', 'v2_valuation', 'v2_balance', 'v2_operating', 's_regime', 's_momentum', 's_quality', 's_value', 's_analyst', 'mcap', 'tpe', 'fpe', 'roe', 'op_margin', 'upside', 'provisional'];
    const csv = [cols.join(',')].concat(shown.map(s => cols.map(c => { const v = s[c]; return typeof v === 'string' ? `"${v.replace(/"/g, '""')}"` : v ?? ''; }).join(','))).join('\n');
    const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv' })); a.download = 'macro-compass-screen.csv'; a.click();
  };
  apply();
}

/* ======================= 4. STOCK PROFILES ======================= */
function viewStockIndex() {
  const ss = [...S.d.stocks].sort((a, b) => a.rank - b.rank);
  $('#view').innerHTML = `<h1>Stock profiles</h1><p class="sub">Pick a company to see why it scores as it does: factor contributions, verified fundamentals, analyst coverage, geographic exposure and price history.</p>
  <div class="hform" style="grid-template-columns:minmax(0,24em) auto"><label>Ticker or company<input id="pick" list="tick" placeholder="e.g. MSFT"></label><button class="btn" id="go">Open profile</button></div>
  <datalist id="tick">${ss.map(s => `<option value="${esc(s.ticker)}">${esc(s.name)}</option>`).join('')}</datalist>
  <section class="sect"><h2>Top ten by composite score</h2><div id="t10"></div></section>`;
  const go = () => { const v = $('#pick').value.trim().toUpperCase(); const s = S.d.stocks.find(x => x.ticker === v) || S.d.stocks.find(x => (x.name || '').toUpperCase().includes(v)); if (s) location.hash = '#/stock/' + s.ticker; };
  $('#go').onclick = go; $('#pick').onkeydown = e => { if (e.key === 'Enter') go(); };
  table($('#t10'), screenerCols().filter(c => ['rank', 'ticker', 'name', 'sector', 'score', 's_momentum', 's_quality', 's_value', 's_analyst', 'prov'].includes(c.key)), ss.slice(0, 10), { sort: 'rank', dir: 1, href: r => '#/stock/' + r.ticker });
}
function exposureTable(g) {
  if (!g || g.status !== 'ok') return `<p class="small">${esc(g?.reason || 'Geographic revenue data has not been collected yet.')} Headquarters location is not used as a substitute.</p>`;
  return `<div class="stack" style="margin:6px 0 10px">${g.regions.map((r, i) => `<i title="${esc(r.label)} ${pctu(r.share)}" style="width:${r.share * 100}%;background:${r.score == null ? C.none : scoreCol(r.score)};border-right:1px solid var(--bg)"></i>`).join('')}</div>
  <div class="scroll"><table><thead><tr><th>Reported segment</th><th>Mapping</th><th class="r">Revenue share</th><th class="r">Macro score</th><th class="r">Contribution</th></tr></thead><tbody>
  ${g.regions.map(r => `<tr><td>${esc(r.label)}<br><span class="small">${esc(r.member)}</span></td><td class="small">${esc({ country: 'country', region: 'standard region (equal-weighted)', inferred: 'inferred from segment name', uncovered: 'outside the 20 economies', unmapped: 'not mapped' }[r.mapping])}${r.countries?.length > 1 ? '<br>' + esc(r.countries.join(', ')) : ''}</td><td class="r">${pctu(r.share, 1)}</td><td class="r">${r.score == null ? '–' : f1(r.score)}</td><td class="r">${r.contribution == null ? '–' : (r.contribution >= 0 ? '+' : '') + f2(r.contribution)}</td></tr>`).join('')}
  </tbody></table></div>
  <p class="small">Exposure-weighted macro score <b>${f1(g.alignment)}</b> (${esc(g.stance)}, ${esc(g.confidence)} confidence). Mapped revenue ${pctu(g.coverage)}; unattributed ${pctu(g.unattributed)}. Source: ${esc(g.form)} filed ${esc(g.filed)} (period ended ${esc(g.period_end)}), accession ${esc(g.accession)}${g.reconciled === false ? '; segments do not reconcile to total revenue' : ''}.</p>`;
}
function viewStock(t) {
  const s = stock(t); if (!s) return notFound('stock ' + t);
  const v = s.verification || {}, raw = v.raw || {}, w = S.d.meta.weights.stock;
  const avail = Object.keys(w).filter(k => isNum(s['s_' + k])), wsum = avail.reduce((a, k) => a + w[k], 0);
  const contrib = Object.keys(w).map(k => ({ k, s: s['s_' + k], w: w[k], c: isNum(s['s_' + k]) ? w[k] * (s['s_' + k] - 50) / wsum : null }));
  const sec = S.d.sectors.find(x => x.code === s.sector), ind = s.industry_etf ? industry(s.industry_etf) : null;
  const est = v.estimates || {}, rep = v.reported || {}, at = est.analyst_target || {};
  const row = (name, m, f = x => x) => `<tr><td>${name}</td><td>${stBadge(m?.status)}</td><td class="r">${m?.provider == null ? '–' : esc(f(m.provider))}</td><td class="r">${m?.sec != null ? esc(f(m.sec)) + ' <span class="small">SEC</span>' : m?.recomputed != null ? esc(f(m.recomputed)) + ' <span class="small">recalc.</span>' : '–'}</td><td class="small">${esc([m?.period_end ? `TTM to ${m.period_end}` : '', m?.filed ? `filed ${m.filed}` : '', m?.note || m?.sec_reason || '', m?.used_in_score === false && m?.status !== 'missing' ? 'excluded from score' : ''].filter(Boolean).join(' · '))}</td></tr>`;
  $('#view').innerHTML = `<p class="small"><a href="#/screener">Screener</a> › <a href="#/sector/${esc(s.sector)}">${esc(SEC[s.sector])}</a> › ${esc(s.ticker)}</p>
  <h1>${esc(s.name)} <span class="small" style="font:600 18px Inter">${esc(s.ticker)}</span> <span id="coexch" class="small mute"></span></h1>
  <p class="sub">${esc(SEC[s.sector] || s.sector)} · ${esc(s.industry || 'industry n/a')}${ind ? ` (proxy ${esc(ind.etf)})` : ''} · headquarters ${esc(s.country || 'n/a')} <span class="small mute" title="Headquarters is the legal domicile; economic exposure follows revenue (see Exposure)">(domicile, not necessarily economic exposure)</span> <span id="coccy" class="small"></span></p>
  ${s.provisional ? `<div class="warnbox"><b>Provisional score.</b> ${(s.provisional_reasons || []).map(esc).join('; ')}</div>` : ''}
  <div class="kpis cohead"><div class="kpi"><b>${sc(s.score)}</b><span>Composite score (production) · #${sc(s.rank)} of ${S.d.stocks.length}</span></div>
    <div class="kpi"><b id="coprice">–</b><span id="cochg">Price</span></div><div class="kpi"><b>${money(s.mcap)}</b><span>Market cap (quote currency)</span></div>
    <div class="kpi"><b id="costance">–</b><span>Research stance</span></div><div class="kpi"><b>${esc(s.confidence_v2 || '–')}</b><span>Data confidence</span></div>
    <div class="kpi"><b>${stBadge(v.status)}</b><span>Verification</span></div><div class="kpi"><b class="small" id="coupd">${esc(fmtET(raw.retrieved_at || S.d.meta.generated || ''))}</b><span>Last updated (ET)</span></div></div>
  <nav class="cotabs" role="tablist" aria-label="Company research sections">${CO_TABS.map(([k, l]) => `<button role="tab" data-t="${k}" aria-selected="false">${l}</button>`).join('')}</nav>
  <div class="tabp" data-tab="overview" role="tabpanel" hidden>
  <section class="sect" id="dqsec"></section>
  <section class="overview" id="ovsec"></section>
  <section class="sect" id="thsec"></section>
  </div>
  <div class="tabp" data-tab="valuation" role="tabpanel" hidden>
  <section class="sect" id="valsec"></section>
  <section class="sect grid g2">    <div><h2>Valuation</h2><dl class="kv"><dt>Price</dt><dd>${isNum(raw.price) ? '$' + raw.price.toFixed(2) : '–'}</dd><dt>Market cap</dt><dd>${money(raw.market_cap)}</dd><dt>Trailing P/E</dt><dd>${mult(s.tpe)}</dd><dt>Forward P/E (provider)</dt><dd>${mult(raw.forward_pe)}</dd><dt>Forward P/E (scored)</dt><dd>${mult(s.fpe)}</dd><dt>Forward EPS (estimate)</dt><dd>${isNum(raw.forward_eps) ? raw.forward_eps.toFixed(2) : '–'}</dd></dl></div><div id="yval"></div></section>
  </div>
  <div class="tabp" data-tab="fundamentals" role="tabpanel" hidden>
  <section class="sect" id="fhsec"><h2>Industry Fundamentals &amp; Financial Health</h2><p class="small">Loading…</p></section>
  <section class="sect" id="eqsec"></section>
  <section class="sect grid g2">    <div><h2>Quality</h2><dl class="kv"><dt>ROE (scored)</dt><dd>${pctu(s.roe, 1)}</dd><dt>ROE (SEC TTM)</dt><dd>${pctu(rep.roe?.sec, 1)}</dd><dt>Operating margin (scored)</dt><dd>${pctu(s.op_margin, 1)}</dd><dt>Operating margin (SEC TTM)</dt><dd>${pctu(rep.op_margin?.sec, 1)}</dd><dt>Debt / equity</dt><dd>${isNum(raw.debt_to_equity) ? raw.debt_to_equity.toFixed(0) + '%' : '–'}</dd><dt>6-month return</dt><dd>${pct(s.mom_6m)}</dd></dl></div></section>
  </div>
  <div class="tabp" data-tab="scores" role="tabpanel" hidden>
  <section class="sect"><div><h2>Why it scores ${sc(s.score)}</h2><p class="sub">Each factor's points above or below 50, weighted by its share of the weight that had data (score ≈ 50 + sum).</p>
      <div class="scroll"><table><thead><tr><th>Factor</th><th class="r">Weight</th><th class="r">Score</th><th style="width:34%">vs average</th><th class="r">Points</th></tr></thead><tbody>
      ${contrib.map(x => `<tr><td>${esc(FACT[x.k])}</td><td class="r">${pctu(x.w)}</td><td class="r">${sc(x.s)}</td><td>${dbar(x.c, 12)}</td><td class="r">${x.c == null ? 'n/a' : (x.c >= 0 ? '+' : '') + x.c.toFixed(1)}</td></tr>`).join('')}
      <tr><td><b>Composite</b></td><td class="r">${pctu(wsum)}</td><td class="r"><b>${sc(s.score)}</b></td><td></td><td class="r">${(contrib.reduce((a, x) => a + (x.c || 0), 0) >= 0 ? '+' : '') + contrib.reduce((a, x) => a + (x.c || 0), 0).toFixed(1)}</td></tr></tbody></table></div>
      <p class="small">${esc(s.why || '')}${wsum < 1 ? ` Factors without data are dropped and the rest re-weighted (${pctu(wsum)} of weight available).` : ''} Sector cycle fit uses ${esc(SEC[s.sector])} (tilt ${f2(sec?.tilt)}, sector #${sc(sec?.rank)}).</p></div></section>
  <section class="sect" id="v2sec"><h2>Industry-aware score (stock-v2, research)</h2><p class="small">Loading…</p></section>
  </div>
  <div class="tabp" data-tab="market" role="tabpanel" hidden>
  <section class="sect">    <div><h2>Price and relative performance</h2><div id="pch"></div></div></section><section class="sect" id="comkt"></section>
  </div>
  <div class="tabp" data-tab="exposure" role="tabpanel" hidden>
  <section class="sect grid g2">    <div><h2>Geographic revenue exposure</h2><p class="sub">From the latest annual report's geographic segments, mapped to the 20 economies' current macro scores</p>${exposureTable(s.geo)}
      <p class="small"><a href="#/history?t=${esc(s.ticker)}">Analyse ${esc(s.ticker)} on a past date →</a></p></div><div id="coexp"></div></section>
  </div>
  <div class="tabp" data-tab="analysts" role="tabpanel" hidden>
  <section class="sect grid g2">    <div><h2>Analyst coverage</h2><dl class="kv"><dt>Analysts</dt><dd>${isNum(at.analyst_count) ? at.analyst_count : '–'}</dd><dt>Mean target</dt><dd>${isNum(at.target) ? '$' + at.target.toFixed(2) : '–'}</dd><dt>Implied upside</dt><dd>${pct(at.upside)}</dd><dt>Recommendation (1 = buy)</dt><dd>${f2(raw.recommendation_mean)}</dd><dt>Target used in score</dt><dd>${at.reliable ? 'yes' : 'no'}</dd><dt>Recommendation used</dt><dd>${at.recommendation_used ? 'yes' : 'no'}</dd></dl><p class="small">${esc(at.note || 'Consensus estimates cannot be verified against filings; used only with 5+ analysts.')}</p></div><div></div></section><div id="yhost"></div>
  </div>
  <div class="tabp" data-tab="evidence" role="tabpanel" hidden>
  <section class="sect">    <div><h2>Fundamental verification</h2><p class="sub">Provider values against recalculation or SEC Company Facts</p>
      <div class="scroll"><table><thead><tr><th>Metric</th><th>Status</th><th class="r">Provider</th><th class="r">Independent</th><th>Detail</th></tr></thead><tbody>
      ${row('Market cap', rep.market_cap, money)}${row('Shares outstanding', rep.shares_outstanding, x => (x / 1e9).toFixed(3) + 'B')}${row('ROE', rep.roe, x => pctu(x, 1))}${row('Operating margin', rep.op_margin, x => pctu(x, 1))}${row('Debt / equity', rep.debt_to_equity, x => x.toFixed(0) + '%')}${row('Forward P/E', est.forward_pe, mult)}${row('Analyst target', { ...at, provider: at.target }, x => '$' + x.toFixed(2))}
      </tbody></table></div>
      ${(v.discrepancies || []).length ? `<p class="small"><b>Discrepancies:</b> ${v.discrepancies.map(x => esc(`${x.metric}: provider ${x.provider ?? '–'} vs ${x.independent ?? '–'} (${x.source || x.note || ''})`)).join('; ')}</p>` : ''}
      ${(v.missing || []).length ? `<p class="small"><b>Missing:</b> ${v.missing.map(esc).join(', ')}</p>` : ''}
      <p class="small">SEC: ${v.sec?.eligible ? `CIK ${esc(v.sec.cik)}, ${esc(v.sec.entity || '')}, latest period ${esc(v.sec.latest_period_end || 'n/a')}${v.sec.stale_filing ? ' (stale)' : ''}` : esc(v.sec?.reason || 'not checked')}. Provider data retrieved ${esc(raw.retrieved_at || 'n/a')}.</p></div></section>
  </div>`;
  coTabs();
  priceChart($('#pch'), [s.ticker, sec?.etf, 'SPY'].filter(Boolean));
  stockV2Section(s);
  coHeader(s);
}
/* company header, data-integrity review, market statistics and exposure notes (async; each part degrades to "unavailable") */
const FLAG_TEXT = {
  quote_and_reporting_currency_differ: ['Quote and reporting currencies differ', 'Price and market value are in the quote currency; statements are in the reporting currency. Ratios mixing them must be converted.'],
  roe_disagrees_with_sec: ['ROE disagrees with SEC filings', 'Provider ROE differs from the value recomputed from filed statements; the filed value takes precedence.'],
  op_margin_disagrees_with_sec: ['Operating margin disagrees with SEC filings', 'Provider margin differs from filed statements; the filed value takes precedence.'],
  shares_disagree_with_sec: ['Shares disagree with the SEC cover page', 'Provider share count differs from the filed cover page (ADR ratios and buybacks are common causes).'],
  stale_sec_filing: ['Stale SEC filing', 'The latest filed period is old; recent quarters are not reflected.'],
  low_analyst_count: ['Few analysts', 'Consensus estimates rest on too few analysts to be reliable.'],
  price_disagrees_with_last_close: ['Price disagrees with the last close', 'The provider price and the stored daily close differ.'],
};
async function coHeader(s) {
  const t = s.ticker, raw = s.verification?.raw || {};
  const [c, p, q, W] = await Promise.all([companyFile(t), getJSON(`market/profiles/${encodeURIComponent(t)}.json`, true).catch(() => null),
    getJSON('market/quotes.json', true).catch(() => null), hist('prices_weekly.json')]);
  const i = p?.info || {}, qc = raw.currency || i.currency, fc = raw.financial_currency || i.financialCurrency;
  const fx = qc && fc && qc !== fc ? q?.quotes?.[`${fc}USD=X`] : null, fxRate = fx?.last && qc === 'USD' ? fx.last : null;
  const set = (id, h) => { const e = $('#' + id); if (e) e.innerHTML = h; };
  set('coexch', esc([i.fullExchangeName || i.exchange, qc].filter(Boolean).join(' · ')));
  set('coccy', qc && fc && qc !== fc ? badge(`quote ${qc} · statements ${fc}`, 'b-warn') : qc ? `· ${esc(qc)}` : '');
  const px = raw.price ?? raw.last_close, ser = W?.series?.[t];
  const lastTwo = ser ? ser.filter(isNum).slice(-2) : [];
  set('coprice', isNum(px) ? px.toFixed(2) + ' ' + esc(qc || '') : '–');
  set('cochg', lastTwo.length === 2 ? `Price · ${pct(lastTwo[1] / lastTwo[0] - 1, 1)} last week (weekly closes; delayed)` : 'Price (delayed)');
  set('costance', esc(c?.overview?.stance || c?.thesis?.stance || '–'));
  // ---- data integrity review: every anomaly is reconciled, explained or marked unavailable
  const it = [];
  const add = (sev, what, why, res) => it.push({ sev, what, why, res });
  (s.verification?.flags || []).forEach(f => { const x = FLAG_TEXT[f] || [f.replace(/_/g, ' '), '']; add(f.includes('disagree') ? 'bad' : 'warn', x[0], x[1], f === 'quote_and_reporting_currency_differ' ? (fxRate ? `Converted at ${fc}/USD ${fxRate.toPrecision(4)} (${esc(fx.bar_date || '')}, Yahoo FX close).` : 'No stored FX rate: mixed-currency ratios are shown as unavailable.') : 'Filed values take precedence where they exist.'); });
  const pv = p?.valuation || {};
  if (qc && fc && qc !== fc && !pv.currency_note) {
    if (isNum(pv.fcf_yield)) add('bad', `Provider FCF yield ${pctu(pv.fcf_yield, 1)}`, `Free cash flow (${fc}) divided by market value (${qc}).`, fxRate ? `Reconciled: ${pctu(pv.fcf_yield * fxRate, 1)} after converting ${fc}→${qc}. The provider figure is not used.` : 'Unavailable until an FX rate is stored.');
    if (isNum(pv.enterprise_value) && pv.enterprise_value < 0) add('bad', 'Negative enterprise value', `The provider adds ${fc} debt and subtracts ${fc} cash from a ${qc} market value.`, 'Not used: EV, EV/EBITDA and EV/revenue are shown as unavailable until recomputed in one currency (next data run).');
  }
  const sv = c?.stock_v2;
  const fy = (sv?.metrics || []).find(m => m.id === 'fcf_yield');
  if (fy && isNum(fy.value) && fy.value > 0.25) add('bad', `Scored FCF yield ${pctu(fy.value, 1)} is implausible`, 'Above 25% usually means mixed currencies or a stale market value.', fxRate && qc !== fc ? `Reconciled: about ${pctu(fy.value * fxRate, 1)} in ${qc}; the next pipeline run converts it before scoring.` : 'Treated as unreliable.');
  const V = c?.valuation;
  if (V && V.status === 'not_valued') add('warn', 'No intrinsic valuation', V.reason || 'missing inputs', (V.missing_inputs || []).length ? 'Missing: ' + V.missing_inputs.map(esc).join(', ') + '.' : 'See the valuation tab.');
  const ds = c?.fundamentals?.data_state;
  if (ds && ds.state !== 'filings') add('warn', 'Historical financial statements', `Data state: ${ds.state.replace(/_/g, ' ')} (${ds.reason || ''}).`, 'Trends and earnings quality need filed statements; metrics fall back to unverified provider values and are labelled.');
  const est = s.verification?.estimates || {};
  if (Object.keys(est).length) add('warn', 'Analyst estimates are unverified', 'Consensus EPS, targets and recommendations come from the provider and cannot be checked against filings.', `Used only where at least the minimum number of analysts contribute; shown with an "unverified" label.${qc !== fc ? ' Per-share figures refer to the listed security (e.g. one ADR).' : ''}`);
  const miss = (sv?.metrics || []).filter(m => m.value == null).map(m => m.label || m.id);
  if (miss.length) add('mute', `${miss.length} scoring metrics unavailable`, miss.map(esc).join(', '), 'Shown as missing (never as zero); the score re-weights the factors that have data and its confidence falls.');
  set('dqsec', `<h2>Data integrity review</h2><p class="sub">Questionable figures are reconciled, explained or marked unavailable — never silently hidden.</p>
    ${it.length ? `<div class="scroll"><table><thead><tr><th>Issue</th><th>Explanation</th><th>Resolution</th></tr></thead><tbody>${it.map(x => `<tr><td>${badge(x.sev === 'bad' ? 'anomaly' : x.sev === 'warn' ? 'caution' : 'gap', x.sev === 'bad' ? 'b-bad' : x.sev === 'warn' ? 'b-warn' : 'b-mute')} ${esc(x.what)}</td><td class="small">${esc(x.why)}</td><td class="small">${x.res}</td></tr>`).join('')}</tbody></table></div>` : '<p class="small">No anomalies detected.</p>'}`);
  // ---- market statistics from weekly closes
  if (ser) {
    const d = W.dates, ok = ser.map((x, k) => [d[k], x]).filter(([, x]) => isNum(x));
    const stats = n => { const xs = ok.slice(-n - 1).map(([, x]) => x); if (xs.length < 10) return null;
      const r = xs.slice(1).map((x, k) => x / xs[k] - 1), m = r.reduce((a, b) => a + b, 0) / r.length;
      let pk = xs[0], dd = 0; xs.forEach(x => { pk = Math.max(pk, x); dd = Math.min(dd, x / pk - 1); });
      return { ret: xs.at(-1) / xs[0] - 1, vol: Math.sqrt(r.reduce((a, b) => a + (b - m) ** 2, 0) / (r.length - 1) * 52), dd, n: xs.length }; };
    const rows = [['1Y', 52], ['3Y', 156], ['5Y', 260], ['10Y', 520]].map(([l, n]) => [l, ok.length > n ? stats(n) : null]);
    set('comkt', `<h2>Return, volatility and drawdown</h2><table><thead><tr><th>Window</th><th class="r">Return</th><th class="r">Volatility</th><th class="r">Max drawdown</th></tr></thead><tbody>
      ${rows.map(([l, x]) => `<tr><td>${l}</td>${x ? `<td class="r">${pct(x.ret, 1)}</td><td class="r">${pctu(x.vol, 1)}</td><td class="r">${pct(x.dd, 1)}</td>` : '<td colspan="3" class="small">insufficient history</td>'}</tr>`).join('')}</tbody></table>
      <p class="small">From weekly closes (price return, dividends excluded). Trading volume, valuation history and daily data are not archived for this security${(p?.dividends || []).length ? '' : '; no dividends appear in the stored price history (not shown as zero)'}.</p>`);
  }
  // ---- exposure notes
  const ms = c?.thesis?.macro_sensitivity || [];
  set('coexp', `<h3>Macro, currency and commodity exposure</h3><p class="small"><b>Geography above is reported</b> (segments in the latest annual filing); regions the filing does not attribute, or that map to no scored economy, are shown as unattributed rather than inferred.
    ${qc && fc && qc !== fc ? `<br><b>Currency:</b> statements in ${esc(fc)}, listing in ${esc(qc)} — the holder bears ${esc(fc)}/${esc(qc)} exchange-rate risk on top of business exposure.` : ''}
    <br><b>Macro sensitivity (scenario map, directional):</b> ${ms.length ? ms.map(esc).join('; ') : 'none mapped for this sector'}.
    <br><b>Interest-rate and commodity sensitivity:</b> not estimated for individual companies (no validated model); see the sector view and Scenario Lab.</p>`);
}
const CO_TABS = [['overview', 'Overview'], ['valuation', 'Valuation'], ['fundamentals', 'Fundamentals'], ['scores', 'Scores'], ['market', 'Market'],
  ['exposure', 'Exposure'], ['analysts', 'Analysts &amp; market data'], ['evidence', 'Evidence &amp; audit']];
function coTabs() {
  const pick = k => {
    $$('.cotabs button').forEach(b => b.setAttribute('aria-selected', String(b.dataset.t === k)));
    $$('.tabp').forEach(p => { p.hidden = p.dataset.tab !== k; });
    const base = location.hash.split('?')[0];
    history.replaceState(null, '', `${base}?tab=${k}`);                 // shareable, without re-rendering the page
  };
  $$('.cotabs button').forEach(b => {
    b.onclick = () => pick(b.dataset.t);
    b.onkeydown = e => { if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return; const bs = $$('.cotabs button'), i = bs.indexOf(b);
      const n = bs[(i + (e.key === 'ArrowRight' ? 1 : bs.length - 1)) % bs.length]; n.focus(); pick(n.dataset.t); };
  });
  const want = new URLSearchParams(location.hash.split('?')[1] || '').get('tab');
  pick(CO_TABS.some(([k]) => k === want) ? want : 'overview');
}
const CO = {}; let COIDX;
async function companyFile(t) { if (!(t in CO)) CO[t] = await getJSON(`companies/${t}.json`, true).catch(() => null); return CO[t]; }
async function stockV2Section(s) {
  const c = await companyFile(s.ticker);
  if (COIDX === undefined) COIDX = await getJSON('companies/index.json', true).catch(() => null);
  const SV2 = { stocks: Object.fromEntries(Object.entries(COIDX?.companies || {}).map(([k, v]) => [k, { score: v.score_v2 }])), model: { id: 'stock-v2', version: (S.d.meta.stock_model?.research?.version) || '' } };
  overviewSection(c); fundamentalsSection(s, c); earningsQualitySection(c); valuationSection(s, c); thesisSection(s, c).then(() => portfolioFit(s)).catch(() => {});
  const el = $('#v2sec'); if (!el) return;
  const r = c?.stock_v2;
  if (!r) { el.innerHTML = `<h2>Industry-aware score (stock-v2, research)</h2><p class="small">Not available for ${esc(s.ticker)} in this build (docs/companies/${esc(s.ticker)}.json appears after the next pipeline run).</p>`; return; }
  const F = r.factors || {}, C = r.contributions || {}, fk = Object.keys(F);
  const fmtv = m => { const v = m.value; if (!isNum(v)) return m.note && m.note.includes('ranked worst') ? 'n.m.' : '–'; return m.unit === 'x' ? v.toFixed(1) + 'x' : m.unit === 'years' ? v.toFixed(1) + 'y' : (v * 100).toFixed(1) + '%'; };
  const st = m => badge(m.status || 'missing', { verified: 'b-ok', reported: 'b-ok', approximate: 'b-slate', unverified: 'b-mute', estimate: 'b-mute', anomalous: 'b-bad', missing: 'b-warn', not_point_in_time: 'b-warn' }[m.status] || 'b-mute');
  const sum = fk.reduce((a, k) => a + (C[k] || 0), 0);
  el.innerHTML = `<h2>Industry-aware score (stock-v2, research): ${sc(r.score)}</h2>
    <p class="sub clamp">${badge('research', 'b-warn')} Scored against its ${esc(r.archetype_label.toLowerCase())} peers with industry-specific metrics and weights. Shown beside the production score (${sc(s.score)}), which still drives recommendations and portfolios.</p>
    <div class="kpis"><div class="kpi"><b>${sc(r.score)}</b><span>v2 score · #${r.rank || '–'} (${pctu((r.universe_pct || 0) / 100)} of universe below)</span></div><div class="kpi"><b>${esc(r.archetype_label)}</b><span>Archetype (${esc(r.archetype_confidence)} confidence)</span></div>
      <div class="kpi"><b>${esc(r.lifecycle.label)}</b><span>Lifecycle (${esc(r.lifecycle.confidence)})</span></div><div class="kpi"><b>${badge(r.confidence.label, { high: 'b-ok', medium: 'b-slate', low: 'b-warn' }[r.confidence.label])}</b><span>Scoring confidence ${f2(r.confidence.score)}</span></div></div>
    <p>${esc(r.why)}</p>
    <div class="grid g2"><div><h3>Factors</h3><div class="scroll"><table><thead><tr><th>Factor</th><th class="r">Weight</th><th class="r">Peer</th><th class="r">Absolute</th><th class="r">Score</th><th style="width:30%">Points vs 50</th></tr></thead><tbody>
      ${fk.map(k => `<tr><td>${esc(V2F[k])}<br><span class="small">${esc(F[k].basis)}</span></td><td class="r">${pctu(F[k].weight)}</td><td class="r">${sc(F[k].relative)}</td><td class="r">${sc(F[k].absolute)}</td><td class="r"><b>${sc(F[k].score)}</b></td><td>${dbar(C[k], 12)} <span class="small">${(C[k] >= 0 ? '+' : '') + f1(C[k])}</span></td></tr>`).join('')}
      <tr><td><b>Total</b></td><td class="r">${pctu(r.coverage)}</td><td></td><td></td><td class="r"><b>${sc(r.score)}</b></td><td class="small">50 ${(sum >= 0 ? '+ ' : '− ') + Math.abs(sum).toFixed(1)}</td></tr></tbody></table></div>
      <p class="small"><b>Why these weights:</b> ${esc(r.weights_rationale)}</p><p class="small"><b>Lifecycle:</b> ${esc(r.lifecycle.reason)}</p><p class="small"><b>Archetype:</b> ${esc(r.archetype_reason)}</p></div>
    <div><h3>Peers: ${esc(r.peer_group)}</h3><p>${(r.peers || []).map(p => stock(p) ? `<a class="pill" href="#/stock/${esc(p)}">${esc(p)} ${sc(SV2.stocks[p]?.score)}</a>` : `<span class="pill">${esc(p)}</span>`).join('') || '<span class="small">No same-industry peers in the universe; metrics fall back to the archetype or sector.</span>'}</p>
      <h3>Confidence</h3><dl class="kv"><dt>Factor weight with data</dt><dd>${pctu(r.confidence.components.factor_coverage)}</dd><dt>Metrics from filings or prices</dt><dd>${pctu(r.confidence.components.from_filings)}</dd><dt>Peer-group adequacy</dt><dd>${f2(r.confidence.components.peer_adequacy)}</dd><dt>Classification</dt><dd>${f2(r.confidence.components.classification)}</dd></dl>
      ${(r.unavailable_metrics || []).length ? `<p class="small"><b>Not available (no reliable free source, not proxied):</b> ${r.unavailable_metrics.map(esc).join('; ')}.</p>` : ''}</div></div>
    <h3>Metrics</h3><div class="scroll"><table><thead><tr><th>Metric</th><th>Factor</th><th class="r">Value</th><th class="r">Peer median</th><th class="r">Peer pct.</th><th>Peers</th><th class="r">Peer</th><th class="r">Abs.</th><th>Status</th><th>Period / filed</th></tr></thead><tbody>
      ${(r.metrics || []).map(m => `<tr><td>${esc(m.label)}${m.note ? `<br><span class="small">${esc(m.note)}</span>` : ''}</td><td class="small">${esc(V2F[m.factor] || 'info')}</td><td class="r">${fmtv(m)}</td><td class="r">${isNum(m.peer_median) ? fmtv({ ...m, value: m.peer_median }) : '–'}</td><td class="r">${isNum(m.peer_pct) ? m.peer_pct.toFixed(0) : '–'}</td><td class="small">${m.peer_level ? esc(m.peer_level) + ' · ' + m.peer_n : '–'}${m.shrinkage ? '<br>' + esc(m.shrinkage) : ''}</td><td class="r">${sc(m.relative)}</td><td class="r">${sc(m.absolute)}</td><td>${st(m)}<br><span class="small">${esc(m.source || '')}</span></td><td class="small">${esc(m.basis || '')}${m.period_end ? ' to ' + esc(m.period_end) : ''}${m.filed ? '<br>filed ' + esc(m.filed) : ''}</td></tr>`).join('')}</tbody></table></div>
    <p class="small">Peer = robust z within the narrowest group with ${esc(String((S.d.meta.stock_model?.research?.settings || {}).min_peers || 5))}+ comparable companies (industry, then archetype, sector, universe, never beyond the metric's scope), mapped 50 + 20z. Absolute = value against fixed anchors. Model ${esc(SV2.model?.id)} v${esc(SV2.model?.version)}.</p>`;
}

/* ======================= 5. DATA QUALITY ======================= */
async function viewQuality() {
  const m = S.d.meta, src = m.sources || {}, ver = m.verification || {}, idx = await hist('index.json');
  const cnt = ver.summary?.metric_status_counts || {}, total = S.d.stocks.length;
  const cols = { verified: C.pos, unverified: C.mute, anomalous: C.neg, missing: probe('--warn') };
  const okSrc = Object.values(src).filter(s => s.status === 'ok').length;
  $('#view').innerHTML = `<h1>${okSrc} of ${Object.keys(src).length} sources complete; ${ver.summary?.provisional ?? 0} of ${total} stock scores provisional</h1>
  <p class="sub">Last successful pipeline update <b>${esc(fmtET(m.generated || ''))}</b>. A run that fails validation never replaces the published dataset.</p>
  <section class="grid g3" id="cards"></section>
  <section class="sect grid g2">
    <div><h2>Metric verification</h2><p class="sub">Verified · unverified · anomalous · missing, across ${total} stocks</p><div id="mcount"></div></div>
    <div><h2>SEC Company Facts</h2><div id="secq"></div></div></section>
  <section class="sect grid g2">
    <div><h2>FRED series freshness</h2><div id="fredq"></div></div>
    <div><h2>OECD leading indicator by country</h2><div id="oecdq"></div></div></section>
  <section class="sect grid g2">
    <div><h2>IMF indicator coverage</h2><div id="imfq"></div></div>
    <div><h2>Geography and history archive</h2><div id="arch"></div></div></section>
  <section class="sect"><h2>Provisional stock scores</h2><div id="provq"></div></section>`;
  $('#cards').innerHTML = Object.entries(src).map(([k, s]) => `<div class="panel"><div style="display:flex;justify-content:space-between;gap:8px"><h3>${esc(s.label || k)}</h3><span>${stBadge(s.status)} ${stBadge(s.freshness?.status)}</span></div>
    <div class="stack" style="margin:6px 0"><i style="width:${s.coverage_pct || 0}%;background:${C.slate}"></i></div>
    <dl class="kv"><dt>Coverage</dt><dd>${s.valid}/${s.requested} (${s.coverage_pct ?? '–'}%)</dd><dt>Latest observation</dt><dd>${esc(s.latest_observation || s.vintage || '–')}</dd><dt>Retrieved</dt><dd>${esc(fmtET(s.retrieved_at || '–'))}</dd></dl>
    ${s.missing?.length ? `<p class="small">Missing: ${s.missing.slice(0, 12).map(esc).join(', ')}${s.missing.length > 12 ? ` +${s.missing.length - 12} more` : ''}</p>` : ''}${s.not_eligible ? `<p class="small">Not eligible: ${s.not_eligible.map(esc).join(', ')}</p>` : ''}</div>`).join('');
  $('#mcount').innerHTML = Object.entries(cnt).map(([k, c]) => `<div style="display:grid;grid-template-columns:9em minmax(0,1fr);gap:8px;align-items:center;margin:5px 0;font-size:14px"><span>${esc(k.replace(/_/g, ' '))}</span><div class="stack" title="${esc(JSON.stringify(c))}">${['verified', 'unverified', 'anomalous', 'missing'].map(s => `<i style="width:${(c[s] || 0) / total * 100}%;background:${cols[s]}"></i>`).join('')}</div></div>`).join('') +
    `<p class="small">${['verified', 'unverified', 'anomalous', 'missing'].map(s => `<span style="color:${cols[s]}">■</span> ${s}`).join(' &nbsp; ')} · by stock: ${Object.entries(ver.summary?.by_status || {}).map(([k, v]) => `${esc(k)} ${v}`).join(', ')}</p>`;
  const sq = ver.sec_source || {};
  $('#secq').innerHTML = `<dl class="kv"><dt>Status</dt><dd>${stBadge(sq.status)}</dd><dt>Eligible SEC filers (us-gaap)</dt><dd>${sq.eligible ?? '–'} of ${sq.requested ?? '–'}</dd><dt>Verified (ROE or margin computed)</dt><dd>${sq.valid ?? '–'} (${sq.coverage_pct ?? '–'}%)</dd><dt>Latest filing used</dt><dd>${esc(sq.latest_filing || '–')}</dd><dt>Stale periods</dt><dd>${(sq.freshness?.stale || []).length}</dd></dl>
    <details><summary class="small">Not eligible (${Object.keys(sq.not_eligible || {}).length})</summary><p class="small">${Object.entries(sq.not_eligible || {}).map(([t, r]) => `${esc(t)}: ${esc(r)}`).join('<br>')}</p></details>`;
  const fb = src.fred?.freshness?.by_series || {};
  table($('#fredq'), [{ key: 'id', label: 'Series' }, { key: 'frequency', label: 'Freq.' }, { key: 'obs', label: 'Latest obs.', fmt: r => esc(r.obs || '–') }, { key: 'age_days', label: 'Age (d)', num: true, fmt: r => r.age_days ?? '–' }, { key: 'max_age_days', label: 'Limit', num: true }, { key: 'status', label: 'Status', fmt: r => stBadge(r.status) }],
    Object.entries(fb).map(([id, b]) => ({ id, obs: src.fred.observations?.[id], ...b })), { sort: 'age_days' });
  const ob = src.oecd_cli?.freshness?.by_country || {};
  table($('#oecdq'), [{ key: 'iso', label: 'Country', fmt: r => esc(S.names[r.iso] || r.iso) }, { key: 'obs', label: 'Latest month', fmt: r => esc(r.obs || 'missing') }, { key: 'endpoint', label: 'Endpoint', fmt: r => esc(r.endpoint || '–') }, { key: 'age_days', label: 'Age (d)', num: true, fmt: r => r.age_days ?? '–' }, { key: 'status', label: 'Status', fmt: r => stBadge(r.status) }],
    Object.entries(ob).map(([iso, b]) => ({ iso, obs: src.oecd_cli.observations?.[iso], endpoint: src.oecd_cli.endpoint?.[iso], ...b })), { sort: 'status', dir: 1 });
  table($('#imfq'), [{ key: 'ind', label: 'Indicator' }, { key: 'valid', label: 'Countries with both years', num: true }, { key: 'coverage_pct', label: 'Coverage %', num: true }, { key: 'missing', label: 'Missing', fmt: r => esc((r.missing || []).join(', ') || '–') }],
    Object.entries(src.imf?.indicators || {}).map(([ind, b]) => ({ ind, ...b })), {});
  const g = m.geography || {};
  $('#arch').innerHTML = `<dl class="kv"><dt>Stocks with geographic revenue</dt><dd>${g.stocks_with_exposure ?? 'not collected yet'}${g.stocks_with_exposure != null ? ' of ' + total : ''}</dd><dt>Companies in filing cache</dt><dd>${g.companies_cached ?? '–'}</dd><dt>Geography retrieved</dt><dd>${esc(fmtET(g.retrieved_at))}</dd>
    <dt>History snapshots</dt><dd>${idx ? `${idx.count} (${esc(idx.first)} to ${esc(idx.last)})` : 'none yet'}</dd></dl><p class="small">${esc(idx?.note || 'The archive starts with the first pipeline run after Phase 3 is deployed.')}</p>`;
  const prov = S.d.stocks.filter(s => s.provisional);
  table($('#provq'), [{ key: 'ticker', label: 'Ticker', fmt: r => `<b>${esc(r.ticker)}</b>` }, { key: 'name', label: 'Company' }, { key: 'score', label: 'Score', num: true, fmt: r => sc(r.score) }, { key: 'reasons', label: 'Why provisional', fmt: r => esc((r.provisional_reasons || []).join('; ')) }], prov, { sort: 'score', href: r => '#/stock/' + r.ticker, empty: 'No provisional scores.' });
}

/* ======================= 6. REGIME HISTORY ======================= */
async function viewHistory(params) {
  const [idx, ts, macro] = await Promise.all([hist('index.json'), hist('timeseries.json'), hist('macro_series.json')]);
  const today = new Date().toISOString().slice(0, 10);
  const t0 = (params.get('t') || '').toUpperCase(), d0 = params.get('d') || (idx?.last || today);
  $('#view').innerHTML = `<h1>What would Macro Compass have said?</h1>
  <p class="sub clamp">Pick a stock and a date. Archived dates show the scores and inputs exactly as published that day. Earlier dates are reconstructed only partially, from information dated before the selected day, and are labelled as such.</p>
  <div class="hform"><label>Ticker<input id="h-t" list="h-tick" value="${esc(t0)}" placeholder="e.g. AAPL"></label><label>Date<input id="h-d" type="date" value="${esc(d0)}" max="${today}"></label><button class="btn" id="h-go">Analyse</button></div>
  <datalist id="h-tick">${S.d.stocks.map(s => `<option value="${esc(s.ticker)}">${esc(s.name)}</option>`).join('')}</datalist>
  <p class="small">${idx ? `Archive: ${idx.count} daily snapshot${idx.count > 1 ? 's' : ''}, ${esc(idx.first)} to ${esc(idx.last)}.` : 'No archived snapshots yet: every date is a partial reconstruction until the first Phase 3 pipeline run.'}</p>
  <div id="hres"></div>
  <section class="sect"><h2>Macro trends</h2><div class="grid g2"><div><h3>Country composite scores</h3><div id="tsc"></div></div><div><h3>OECD leading indicators (revised history)</h3><div class="seg" id="cli-pick"></div><div class="fig" id="clic" style="height:240px"></div></div></div></section>`;
  const run = () => { const t = $('#h-t').value.trim().toUpperCase(), d = $('#h-d').value; if (!t || !d) return; history.replaceState(null, '', `#/history?t=${encodeURIComponent(t)}&d=${d}`); analyse(t, d, idx); };
  $('#h-go').onclick = run; $('#h-t').onkeydown = e => { if (e.key === 'Enter') run(); };
  { const cs = [...S.d.countries].sort((a, b) => b.score - a.score); scoreHistory($('#tsc'), { group: 'countries', keys: [cs[0], cs[1], country('USA'), cs[cs.length - 1]].filter(Boolean).map(c => c.iso3), options: S.d.countries.map(c => [c.iso3, c.name]), height: 240 }); }
  if (macro?.cli) {
    const pick = new Set(['USA', 'CHN', 'DEU', 'JPN'].filter(k => macro.cli[k]));
    const isoDates = sr => { const [y, m] = sr.start.split('-').map(Number); return sr.values.map((_, i) => new Date(Date.UTC(y, m - 1 + i, 1)).toISOString().slice(0, 10)); };
    const draw = () => lineChart($('#clic'), [...pick].map((k, i) => ({ label: k, dates: isoDates(macro.cli[k]), values: macro.cli[k].values, color: [C.slate, C.red, C.ink, C.mute, C.pos][i % 5] })), { endLabels: true, ref: 100, xfmt: '%Y' });
    $('#cli-pick').innerHTML = Object.keys(macro.cli).sort().map(k => `<button aria-pressed="${pick.has(k)}" data-k="${k}">${k}</button>`).join('');
    $('#cli-pick').onclick = e => { const b = e.target.closest('button'); if (!b) return; pick.has(b.dataset.k) ? pick.delete(b.dataset.k) : pick.add(b.dataset.k); b.setAttribute('aria-pressed', pick.has(b.dataset.k)); draw(); };
    draw();
  } else $('#clic').innerHTML = '<p class="small">Appears after the next pipeline run writes docs/history/macro_series.json.</p>';
  if (t0) analyse(t0, d0, idx);
}

async function analyse(t, d, idx) {
  const out = $('#hres');
  const cur = stock(t);
  if (!cur) { out.innerHTML = `<div class="warnbox">${esc(t)} is not in the current universe.</div>`; return; }
  out.innerHTML = '<p class="small">Loading…</p>';
  const meth = S.d.meta.methodology || null;
  const [geoAll, P, macro] = await Promise.all([hist('geo.json'), hist('prices_weekly.json'), hist('macro_series.json')]);
  const filings = geoAll?.companies?.[t]?.filings || [];
  const snapDate = idx ? MCA.latestOnOrBefore(idx.dates, d) : null;
  const snap = snapDate ? await snapshot(snapDate) : null;
  const lim = [];
  let A = '', B = '', Cc = '', interp;
  const names = S.names;
  if (snap) {
    /* ---------- archived: genuine point-in-time ---------- */
    const stocks = MCA.unpack(snap.stocks), cs = MCA.unpack(snap.countries), secs = MCA.unpack(snap.sectors), inds = MCA.unpack(snap.industries);
    const s = stocks.find(x => x.ticker === t);
    const gap = (new Date(d) - new Date(snapDate)) / 864e5;
    if (gap > 7) lim.push(`Nearest archived snapshot is ${Math.round(gap)} days before the selected date.`);
    if (!s) { out.innerHTML = `<div class="warnbox">${esc(t)} was not in the snapshot of ${esc(snapDate)}.</div>`; return; }
    const scores = Object.fromEntries(cs.map(c => [c.iso3, c.score])), phases = Object.fromEntries(cs.map(c => [c.iso3, c.phase]));
    const sec = secs.find(x => x.code === s.sector), ind = s.industry_etf ? inds.find(x => x.etf === s.industry_etf) : null;
    const filing = s.geo_accession ? filings.find(f => f.accession === s.geo_accession) : MCA.filingAsOf(filings, snapDate);
    const ex = meth ? MCA.exposure(filing, scores, meth, names) : { status: 'unavailable', reason: 'This dataset predates Phase 3, so geographic data has not been collected yet.' };
    if (isNum(s.geo_alignment) && ex.status === 'ok' && Math.abs(ex.alignment - s.geo_alignment) > 0.05) lim.push(`Archived alignment ${s.geo_alignment} differs from the recomputed ${ex.alignment}; the archived value is shown as the headline.`);
    if (ex.status === 'ok' && isNum(s.geo_alignment)) ex.alignment = s.geo_alignment;
    interp = MCA.interpret({ exposure: ex, sector: { tilt: sec?.tilt, rank: sec ? { rank: sec.rank, of: secs.length } : null }, industry: ind ? { rank: { rank: ind.rank, of: inds.length } } : null });
    A = `<div class="kpis"><div class="kpi"><b>${sc(s.score)}</b><span>Composite score</span></div><div class="kpi"><b>#${sc(s.rank)}</b><span>of ${stocks.length}</span></div>
      ${['regime', 'momentum', 'quality', 'value', 'analyst'].map(k => `<div class="kpi"><b>${sc(s['s_' + k])}</b><span>${FACT[k]}</span></div>`).join('')}</div>
      ${s.provisional ? `<div class="warnbox">Score was provisional on that date${(s.excluded || []).length ? ': excluded ' + s.excluded.map(esc).join(', ') : ''}.</div>` : ''}
      <dl class="kv" style="max-width:40em"><dt>Verification status</dt><dd>${stBadge(s.vstatus)}</dd><dt>Market cap</dt><dd>${money(s.mcap)}</dd><dt>Trailing / forward P/E (scored)</dt><dd>${mult(s.tpe)} / ${mult(s.fpe)}</dd><dt>Forward P/E as reported</dt><dd>${mult(s.raw_fpe)}</dd>
      <dt>ROE / operating margin (scored)</dt><dd>${pctu(s.roe, 1)} / ${pctu(s.op_margin, 1)}</dd><dt>Consensus upside (analysts)</dt><dd>${pct(s.upside)} (${s.n_analysts ?? '–'})</dd><dt>12-1m / 6m return</dt><dd>${pct(s.mom_12_1)} / ${pct(s.mom_6m)}</dd>
      <dt>Sector ${esc(SEC[s.sector])}</dt><dd>#${sc(sec?.rank)} of ${secs.length}, score ${sc(sec?.score)}</dd><dt>Industry ${esc(ind ? indName(ind.etf) : 'n/a')}</dt><dd>${ind ? `#${sc(ind.rank)} of ${inds.length}, score ${sc(ind.score)}` : 'no industry proxy'}</dd>
      <dt>Fundamentals retrieved</dt><dd>${esc(s.fund_retrieved_at || '–')}</dd><dt>SEC period / filed</dt><dd>${esc(s.sec_period_end || '–')} / ${esc(s.sec_filed || '–')}</dd></dl>`;
    B = exposureTable(ex);
    Cc = `<p class="small">US cycle ${esc(snap.regime?.us_phase || 'n/a')} · ${esc(snap.regime?.us_quadrant || '')}. Sector tilt for ${esc(SEC[s.sector])}: ${f2(sec?.tilt)}. Sources: IMF ${esc(snap.sources?.imf?.vintage || 'n/a')}, CLI to ${esc(snap.sources?.oecd_cli?.latest_observation || 'n/a')}, prices to ${esc(snap.price_asof || 'n/a')}.</p>` +
      countryTable(ex, cs.reduce((o, c) => (o[c.iso3] = c, o), {}), 'archived');
    out.innerHTML = header('arch', snapDate) + panels(A, B, Cc, interp, lim, cur, d);
  } else {
    /* ---------- reconstruction: partial, prices + revised CLI + filings dated before d ---------- */
    lim.push('No archived snapshot on or before this date: composite scores, fundamentals, valuation, analyst estimates and verification status are not available and are not estimated.');
    lim.push('IMF forecasts are not reconstructed (no point-in-time vintages are stored); growth, inflation and labour scores are therefore unavailable.');
    const phases = {};
    if (macro?.cli) { for (const [iso, sr] of Object.entries(macro.cli)) phases[iso] = MCA.phaseFromCli(MCA.cliAsOf(sr, d)); lim.push(`Cycle phases use OECD CLI months published by ${d} (45-day lag assumed), but from today's revised vintage, not the figures available at the time.`); }
    else lim.push('No CLI history available, so cycle phases cannot be reconstructed.');
    const mom = {};
    if (P?.dates?.length) for (const [k, v] of Object.entries(P.series)) mom[k] = MCA.weeklyReturn(P.dates, v, d, 52, 4);
    else lim.push('No price history available yet (docs/history/prices_weekly.json).');
    const stockMom = Object.fromEntries(S.d.stocks.map(s => [s.ticker, mom[s.ticker]]));
    const secMom = Object.fromEntries(S.d.sectors.map(s => [s.code, mom[s.etf]])), indMom = Object.fromEntries(S.d.industries.map(i => [i.etf, mom[i.etf]]));
    const tilts = meth && Object.values(phases).some(Boolean) ? MCA.globalTilts(phases, meth) : null;
    const filing = MCA.filingAsOf(filings, d);
    const pex = meth ? MCA.phaseExposure(filing, phases, meth, names) : { status: 'unavailable', reason: 'This dataset predates Phase 3, so geographic data has not been collected yet.' };
    if (filings.length && !filing) lim.push(`The earliest cached annual report was filed ${filings[filings.length - 1].filed}, after the selected date.`);
    const secR = MCA.rankOf(secMom, cur.sector), indR = cur.industry_etf ? MCA.rankOf(indMom, cur.industry_etf) : null, stR = MCA.rankOf(stockMom, t);
    interp = MCA.interpret({ exposure: pex, sector: { tilt: tilts ? tilts[cur.sector] : null, tiltBasis: 'phase tilts from reconstructed CLI phases (no inflation overlay)', rank: secR, rankLabel: 'Sector momentum ranking (12-1m)', rankBasis: 'price momentum only' }, industry: indR ? { rank: indR, rankLabel: 'Industry momentum ranking (12-1m)', rankBasis: 'price momentum only' } : null });
    const pm = P?.series?.[t] ? MCA.weeklyReturn(P.dates, P.series[t], d, 26, 0) : null;
    A = `<div class="kpis"><div class="kpi"><b>–</b><span>Composite score (not archived)</span></div><div class="kpi"><b>${pct(stockMom[t])}</b><span>12-1m return</span></div><div class="kpi"><b>${pct(pm)}</b><span>6m return</span></div>
      <div class="kpi"><b>${stR ? '#' + stR.rank : '–'}</b><span>Momentum rank of ${stR?.of ?? '–'}</span></div><div class="kpi"><b>${secR ? '#' + secR.rank : '–'}</b><span>${esc(SEC[cur.sector])} momentum rank</span></div><div class="kpi"><b>${indR ? '#' + indR.rank : '–'}</b><span>Industry momentum rank</span></div></div>
      <p class="small">Valuation, quality and analyst data from before the archive are not available. Ranks use weekly adjusted closes dated on or before ${esc(d)}; today's universe is used, so later additions or removals are not reflected.</p>`;
    B = filing ? `${pex.status === 'ok' || pex.regions ? `<div class="scroll"><table><thead><tr><th>Reported segment</th><th class="r">Share</th><th>Reconstructed phases</th><th class="r">Favourability</th></tr></thead><tbody>${(pex.regions || []).map(r => `<tr><td>${esc(r.label)}</td><td class="r">${pctu(r.share, 1)}</td><td class="small">${r.phases.map(([c, p]) => `${esc(c)} ${esc(p || 'n/a')}`).join(', ') || '–'}</td><td class="r">${r.favourability == null ? '–' : r.favourability.toFixed(2)}</td></tr>`).join('')}</tbody></table></div>` : ''}
      <p class="small">From the ${esc(filing.form)} filed ${esc(filing.filed)} (period ended ${esc(filing.period_end)}), the latest annual report published by ${esc(d)}. Favourability: Expansion/Recovery +1, Slowdown 0, Contraction −1, revenue-weighted.</p>` : `<p class="small">${esc(pex.reason || 'No geographic revenue data published by this date.')} Headquarters location is not used as a substitute.</p>`;
    Cc = `<div class="scroll"><table><thead><tr><th>Economy</th><th>Reconstructed phase</th><th>Environment</th></tr></thead><tbody>${Object.entries(phases).filter(([, p]) => p).sort().map(([iso, p]) => `<tr><td>${esc(names[iso] || iso)}</td><td>${esc(p)}</td><td>${stBadge(MCA.FAVOURABLE[p] > 0 ? 'favourable' : MCA.FAVOURABLE[p] < 0 ? 'unfavourable' : 'neutral')}</td></tr>`).join('') || '<tr><td colspan="3" class="small">No phases could be reconstructed for this date.</td></tr>'}</tbody></table></div>
      ${tilts ? `<p class="small">Reconstructed tilt for ${esc(SEC[cur.sector])}: ${f2(tilts[cur.sector])} (phase tilts only).</p>` : ''}`;
    out.innerHTML = header('recon', null) + panels(A, B, Cc, interp, lim, cur, d);
  }
  const host = $('#hpch'); if (host) priceChart(host, [t, (S.d.sectors.find(x => x.code === cur.sector) || {}).etf].filter(Boolean), { range: '5Y', marker: d, markerLabel: d });
}
function header(mode, snapDate) {
  return mode === 'arch' ? `<p><span class="mode arch">Archived point-in-time</span> ${dqBadge('actual')} <span class="small">Snapshot published ${esc(snapDate)}: the scores and inputs below are exactly what the pipeline produced that day.</span></p>`
    : `<p><span class="mode recon">Partial reconstruction</span> <span class="small">Not an archived result. Built only from information dated on or before the selected day; most score inputs are unavailable.</span></p>`;
}
function countryTable(ex, byIso, mode) {
  const isos = [...new Set((ex.regions || []).flatMap(r => r.countries))];
  if (!isos.length) return '<p class="small">No mapped economies.</p>';
  const cfg = S.d.meta.methodology?.exposure || { supportive: 55, challenging: 45 };
  return `<div class="scroll"><table><thead><tr><th>Economy</th><th>Phase</th><th class="r">Score</th><th class="r">Growth</th><th class="r">Infl.</th><th class="r">Labour</th><th class="r">Lead.</th><th>Environment</th></tr></thead><tbody>
  ${isos.map(i => byIso[i]).filter(Boolean).sort((a, b) => b.score - a.score).map(c => `<tr><td>${esc(S.names[c.iso3] || c.iso3)}</td><td title="${esc(c.quadrant || '')}">${esc(c.phase || '–')}</td><td class="r">${sc(c.score)}</td><td class="r">${sc(c.s_growth)}</td><td class="r">${sc(c.s_inflation)}</td><td class="r">${sc(c.s_labor)}</td><td class="r">${sc(c.s_lead)}</td><td>${stBadge(MCA.classifyScore(c.score, cfg))}</td></tr>`).join('')}</tbody></table></div>
  <p class="small">Favourable ≥ ${cfg.supportive}, unfavourable ≤ ${cfg.challenging} on the cross-sectional composite (50 = average).</p>`;
}
function panels(A, B, Cc, it, lim, cur, d) {
  return `<section class="sect grid g2"><div><h2>A. The stock on that date</h2>${A}<div id="hpch" style="margin-top:10px"></div></div>
    <div><h2>B. Geographic revenue exposure</h2>${B}</div></section>
  <section class="sect grid g2"><div><h2>C. Macro environment of its markets</h2>${Cc}</div>
    <div><h2>D. Interpretation: macro backdrop ${stBadge(it.stance)}</h2>
      <div class="scroll"><table><thead><tr><th>Factor</th><th>Value</th><th>Effect</th></tr></thead><tbody>${it.factors.map(f => `<tr><td>${esc(f.name)}<br><span class="small">${esc(f.basis)}</span></td><td class="mono">${esc(f.value)}</td><td>${effect(f.effect)}</td></tr>`).join('') || '<tr><td colspan="3" class="small">No macro factors available for this date.</td></tr>'}</tbody></table></div>
      <p class="small">${esc(it.rule)}${it.mixed ? ' Signals were mixed.' : ''}</p>
      <p class="small">This describes the macro and sector backdrop only. It is separate from the company's valuation and financial quality (section A), and is not a prediction of the stock's return.</p>
      <h3 style="margin-top:10px">Limitations and missing data</h3><ul class="list small">${lim.map(l => `<li>${esc(l)}</li>`).join('') || '<li>None beyond the model\'s documented assumptions.</li>'}</ul>
      <p class="small"><a href="#/stock/${esc(cur.ticker)}">Current profile of ${esc(cur.ticker)} →</a></p></div></section>`;
}

/* ======================= Phase 4: explanations, recommendations, portfolio, backtest ======================= */
const LVL = { high: 'b-ok', medium: 'b-slate', low: 'b-mute', none: 'b-mute' };
const convBar = (c, lvl) => `<div style="display:grid;grid-template-columns:minmax(0,1fr) auto;gap:6px;align-items:center"><div class="stack" title="conviction ${f2(c)}"><i style="width:${Math.min(100, (c || 0) * 100)}%;background:${lvl === 'high' ? C.pos : lvl === 'medium' ? C.slate : C.mute}"></i></div>${badge(lvl || 'none', LVL[lvl] || 'b-mute')}</div>`;
const dirBadge = d => d == null ? badge('no data', 'b-warn') : badge(d, d === 'improving' ? 'b-ok' : d === 'deteriorating' ? 'b-bad' : 'b-mute');
const lean = v => v > 0 ? '<span class="up">▲ favoured</span>' : v < 0 ? '<span class="dn">▼ avoid</span>' : '<span class="flat">● neutral</span>';

function factorTable(e) {
  const F = e.factors, T = e.narrative?.factor_text || {};
  if (!F) return `<div class="scroll"><table><tbody>${e.contributions.map(r => `<tr><td>${esc(r.label)}</td><td class="r">${sc(r.score)}</td><td class="r">${r.points == null ? 'no data' : (r.points >= 0 ? '+' : '') + r.points.toFixed(1)}</td></tr>`).join('')}</tbody></table></div>`;
  const fv = (v, u) => v == null ? '–' : u === '%' ? v.toFixed(1) + '%' : (v >= 0 ? '+' : '') + v.toFixed(1) + (u === 'pp' ? ' pp' : '');
  return `<div class="ftab">${Object.entries(F).map(([k, f]) => `<details class="fac"><summary><span class="fname">${esc(f.label)}</span><span class="fsc" style="${heat(isNum(f.score) ? f.score - 50 : null, 30)}">${sc(f.score)}</span><span class="fpts">${f.points == null ? 'not scored' : (f.points >= 0 ? '+' : '') + f.points.toFixed(1) + ' pts'}</span><span class="small">${f.effective_weight == null ? '' : pctu(f.effective_weight) + ' eff. weight'}</span></summary>
    <table class="tight"><thead><tr><th>Input</th><th>Status</th><th class="r">Value</th><th class="r">Mean</th><th class="r">z</th><th class="r">Wt</th></tr></thead><tbody>
    ${f.inputs.map(r => `<tr><td>${esc(r.label)}${r.sign < 0 ? ' <span class="small">(lower is better)</span>' : ''}</td><td class="small">${esc(r.value == null ? 'missing' : r.status)}</td><td class="r">${fv(r.value, r.unit)}</td><td class="r">${fv(r.mean, r.unit)}</td><td class="r">${r.z == null ? '–' : (r.z >= 0 ? '+' : '') + r.z.toFixed(2) + (r.capped ? '*' : '')}</td><td class="r">${pctu(r.weight)}</td></tr>`).join('')}</tbody></table>
    <p class="small">${esc(T[k] || '')} Source: ${esc(f.source)}.${f.inputs.some(r => r.capped) ? ' * capped at ±2.5.' : ''}</p></details>`).join('')}</div>`;
}
function narrativeBlock(c) {
  const n = c.explain?.narrative; if (!n) return '';
  return `<section class="overview"><div class="ov-h"><h2>Analytical overview</h2>${badge('confidence: ' + n.confidence, n.confidence === 'high' ? 'b-ok' : n.confidence === 'medium' ? 'b-warn' : 'b-bad')}</div>
    <div class="ov-cols"><div><p><b>Regime.</b> ${esc(n.regime)}</p><p><b>Score.</b> ${esc(n.composite)} ${esc(n.supports)} ${esc(n.drags)}</p></div>
    <div><p><b>Assets.</b> ${esc(n.assets)}</p><p><b>Industries.</b> ${esc(n.industries)}</p><p><b>Risks.</b> ${esc(n.risks)}</p></div></div>
    <p class="small">${esc(n.basis)} Inputs: IMF ${esc(S.d.meta.imf_vintage || 'WEO')}, OECD CLI, Yahoo Finance.</p></section>`;
}
function explainSection(c) {
  const e = c.explain;
  if (!e) return '<p class="small">Explanations appear after the next pipeline run.</p>';
  const v = e.vs_previous, im = e.implications || {};
  return `<section class="sect"><h2>Why ${esc(c.name)} scores ${sc(c.score)}</h2><p class="sub clamp">${esc(e.summary)}</p>
  <div class="grid g2"><div><h3>How each factor is scored</h3><p class="small">Each input is compared with the other economies (z-score, capped at ±2.5), weighted within the factor, and mapped to 50 + 20 × z. Points = effective weight × (score − 50). Click a factor for the full derivation.</p>
    ${factorTable(e)}
    <h3 style="margin-top:12px">Change since the previous archived snapshot</h3>
    ${v?.available ? `<p class="small">vs ${esc(v.date)}: score ${(v.score >= 0 ? '+' : '') + f1(v.score)}, rank ${v.rank == null ? '–' : (v.rank <= 0 ? 'up ' + Math.abs(v.rank) : 'down ' + v.rank)}${v.phase_changed ? `, phase ${esc(v.phase_from)} → ${esc(v.phase_to)}` : ', phase unchanged'}. Factor changes: ${Object.entries(v.factors || {}).filter(([, x]) => x != null).map(([k, x]) => `${esc(k)} ${(x >= 0 ? '+' : '') + x.toFixed(1)}`).join(', ') || 'n/a'}.</p>` : `<p class="small">${esc(v?.note || 'No previous observation.')}</p>`}</div>
  <div><h3>Indicators: improving or deteriorating</h3><div class="scroll"><table><thead><tr><th>Indicator</th><th class="r">Value</th><th class="r">Change</th><th>Direction</th></tr></thead><tbody>
    ${e.indicators.map(r => `<tr><td>${esc(r.indicator)}<br><span class="small">${esc(r.source)}${r.change_basis ? ' · change ' + esc(r.change_basis) : ''}</span></td><td class="r">${r.value == null ? '–' : r.unit === 'ratio-1' ? pct(r.value, 1) : f2(r.value) + (r.unit === '%' ? '%' : r.unit === 'pp' ? 'pp' : '')}</td><td class="r">${r.change == null ? '–' : r.unit === 'ratio-1' ? pct(r.change) : (r.change >= 0 ? '+' : '') + f2(r.change)}</td><td>${['improving', 'deteriorating', 'stable'].includes(r.direction) || r.direction == null ? dirBadge(r.direction) : badge(r.direction, 'b-mute')}</td></tr>`).join('')}</tbody></table></div>
    <p class="small">Coverage ${pctu(e.coverage)} · confidence ${esc(e.confidence)}${e.missing_factors.length ? ' · not scored: ' + e.missing_factors.map(esc).join(', ') : ''}${e.missing_indicators.length ? ' · missing: ' + e.missing_indicators.map(esc).join('; ') : ''}.</p></div></div>
  <div class="grid g2" style="margin-top:12px"><div><h3>Industry implications in ${esc(c.name)}</h3><p class="small">Local fit = sector tilt for this phase + inflation sensitivity × inflation direction.</p>
    <p>${(im.industries_best || []).map(r => `<a class="pill up" href="#/screener?industry=${esc(r.etf)}">${esc(r.name)} ${(r.fit >= 0 ? '+' : '') + f1(r.fit)}</a>`).join('')}</p>
    <p>${(im.industries_worst || []).map(r => `<a class="pill dn" href="#/screener?industry=${esc(r.etf)}">${esc(r.name)} ${(r.fit >= 0 ? '+' : '') + f1(r.fit)}</a>`).join('')}</p></div>
  <div><h3>Asset-class leanings (${esc(c.quadrant || 'regime n/a')})</h3>${im.asset_classes ? `<table><tbody>${Object.entries(im.asset_classes).map(([k, x]) => `<tr><td>${esc(k)}</td><td>${lean(x)}</td></tr>`).join('')}</tbody></table><p class="small">Framework mapping for this growth/inflation quadrant, not a forecast.</p>` : '<p class="small">No regime, so no asset-class mapping.</p>'}</div></div></section>`;
}

function pfWeight(key, proxy) { const pf = S.d.portfolio?.portfolios?.[key]; const p = pf?.positions.find(x => x.proxy === proxy); return p ? p.weight : null; }

function viewRecs() {
  const R = S.d.recommendations;
  if (!R) return void ($('#view').innerHTML = '<h1>Recommendations</h1><p class="sub">Recommendations appear after the next pipeline run.</p>');
  const inds = R.industries.slice(0, 10), opps = R.opportunities.filter(o => o.top10);
  const comp = (v) => `<td class="hm" style="${heat(isNum(v) ? v - 50 : null, 30)}">${sc(v)}</td>`;
  $('#view').innerHTML = `<h1>${esc(inds[0]?.name || '–')} is the top industry; ${esc(opps[0]?.label || '–')} the top country-industry idea</h1>
  <p class="sub clamp">Scores rank how attractive an idea is. Conviction (0 to 1) sizes positions: it is the score's strength, scaled by how many signals agree and how complete the data is. Click a row for the reasons and risks.</p>
  <section><h2>Top 10 industries</h2><div class="scroll"><table id="rt-i"><thead><tr><th class="r">#</th><th>Industry</th><th>Sector</th><th class="r">Score</th><th style="width:16%">Conviction</th><th class="r" title="existing composite">Comp.</th><th class="r">Cycle</th><th class="r">Mom.</th><th class="r">Trend</th><th class="r" title="constituents' revenue macro">Geo</th><th class="r">In portfolio</th></tr></thead><tbody>
  ${inds.map(r => `<tr class="click" data-k="i-${esc(r.etf)}"><td class="r">${r.rank}</td><td><b>${esc(r.name)}</b> <span class="small">${esc(r.etf)}</span></td><td>${esc(SEC[r.sector])}</td><td class="r"><b>${f1(r.score)}</b></td><td>${convBar(r.conviction, r.level)}</td>${comp(r.components.composite)}${comp(r.components.regime)}${comp(r.components.momentum)}${comp(r.components.trend)}${comp(r.components.geo_macro)}<td class="r">${pctu(pfWeight('industry-10-conviction', r.etf), 1)}</td></tr>
    <tr id="d-i-${esc(r.etf)}" hidden><td></td><td colspan="10"><div class="grid g2"><div><b>Why</b><ul class="list small">${r.supports.map(x => `<li>${esc(x)}</li>`).join('') || '<li>No component scores 60 or more.</li>'}</ul></div><div><b>Risks and gaps</b><ul class="list small">${r.risks.map(x => `<li>${esc(x)}</li>`).join('') || '<li>None flagged.</li>'}</ul></div></div>
    <p class="small">Agreement ${pctu(r.agreement)} · reliability ${pctu(r.reliability)} · inflation sensitivity ${r.inputs.inflation_beta > 0 ? 'benefits from rising inflation' : r.inputs.inflation_beta < 0 ? 'hurt by rising inflation' : 'neutral'} · <a href="#/screener?industry=${esc(r.etf)}">stocks</a> · <a href="#/sector/${esc(r.sector)}">sector</a> · <a href="#/backtest?u=industry&focus=${esc(r.etf)}">historical performance</a></p></td></tr>`).join('')}</tbody></table></div></section>
  <section class="sect"><h2>Top 10 country × industry opportunities</h2><p class="sub clamp">Each idea combines the country's macro score, how the industry fits that country's own cycle, the global industry price signal and the price signal of the ETF you would actually hold. One idea per ETF, at most two per country and three per industry. Out of ${R.opportunity_universe} eligible combinations.</p>
  <div class="scroll"><table><thead><tr><th class="r">#</th><th>Opportunity</th><th>Proxy</th><th class="r">Score</th><th style="width:16%">Conviction</th><th class="r">Country</th><th class="r">Local fit</th><th class="r">Theme</th><th class="r">Proxy</th><th class="r">In portfolio</th></tr></thead><tbody>
  ${opps.map((o, i) => `<tr class="click" data-k="o-${i}"><td class="r">${i + 1}</td><td><b>${esc(o.label)}</b></td><td><b>${esc(o.proxy)}</b><br><span class="small">${esc(o.proxy_type)}${o.inputs.materiality != null ? ` · ${pctu(o.inputs.materiality)} sector weight` : ''}</span></td><td class="r"><b>${f1(o.score)}</b></td><td>${convBar(o.conviction, o.level)}</td>${comp(o.components.country_macro)}${comp(o.components.local_fit)}${comp(o.components.theme_price)}${comp(o.components.proxy_price)}<td class="r">${pctu(pfWeight('geo-10-conviction', o.proxy), 1)}</td></tr>
    <tr id="d-o-${i}" hidden><td></td><td colspan="9"><div class="grid g2"><div><b>Why this combination</b><ul class="list small">${(o.why || []).map(x => `<li>${esc(x)}</li>`).join('')}</ul></div><div><b>Risks and gaps</b><ul class="list small">${(o.risks || []).map(x => `<li>${esc(x)}</li>`).join('') || '<li>None flagged.</li>'}</ul></div></div>
    <p class="small">${country(o.iso3) ? `<a href="#/country/${esc(o.iso3)}">${esc(o.country)} profile</a> · ` : ''}<a href="#/screener?industry=${esc(o.etf)}">${esc(o.industry)} stocks</a> · <a href="#/backtest?u=geo&focus=${esc(o.proxy)}">historical performance of ${esc(o.proxy)}</a></p></td></tr>`).join('')}</tbody></table></div></section>
  <details class="sect"><summary><b>Method</b></summary><pre class="small" style="white-space:pre-wrap">${esc(R.method)}</pre></details>`;
  $$('tr.click[data-k]').forEach(tr => tr.onclick = () => { const d = $('#d-' + tr.dataset.k); d.hidden = !d.hidden; });
}

let PF = { u: 'geo', n: 10, m: 'conviction' };
function viewPortfolio(params) {
  const P = S.d.portfolio;
  if (!P) return void ($('#view').innerHTML = '<h1>Model portfolio</h1><p class="sub">The model portfolio appears after the next pipeline run.</p>');
  for (const k of ['u', 'n', 'm']) if (params.get(k)) PF[k] = k === 'n' ? +params.get(k) : params.get(k);
  const seg = (k, opts) => `<div class="seg" data-k="${k}">${opts.map(([v, l]) => `<button aria-pressed="${PF[k] == v}" data-v="${v}">${l}</button>`).join('')}</div>`;
  const pf = P.portfolios[`${PF.u}-${PF.n}-${PF.m}`], eq = P.portfolios[`${PF.u}-${PF.n}-equal`], cv = P.portfolios[`${PF.u}-${PF.n}-conviction`];
  const maxw = Math.max(...pf.positions.map(p => p.weight), 0.01);
  const stack = (obj, names) => `<div class="stack" style="height:16px">${Object.entries(obj).map(([k, w], i) => `<i title="${esc(names(k))} ${pctu(w, 1)}" style="width:${w * 100}%;background:${[C.slate, C.pos, C.red, C.ink, C.mute][i % 5]};border-right:1px solid var(--bg)"></i>`).join('')}<i title="cash" style="width:${pf.cash * 100}%;background:var(--none)"></i></div><p class="small">${Object.entries(obj).map(([k, w]) => `${esc(names(k))} ${pctu(w, 1)}`).join(' · ')}${pf.cash > 0.0005 ? ` · cash ${pctu(pf.cash, 1)}` : ''}</p>`;
  $('#view').innerHTML = `<h1>Model portfolio: ${pf.positions.length} positions, ${pctu(pf.invested)} invested</h1>
  <p class="sub clamp">A hypothetical portfolio built from today's recommendations. The score picks the ideas; conviction sizes them. Weak signals leave part of their slot in cash, and caps limit concentration. Not investment advice.</p>
  <div style="display:flex;flex-wrap:wrap;gap:12px">${seg('u', [['geo', 'Country × industry'], ['industry', 'Industries']])}${seg('n', [[10, 'Top 10'], [5, 'Top 5']])}${seg('m', [['conviction', 'Conviction-weighted'], ['equal', 'Equal-weighted']])}</div>
  <div class="kpis"><div class="kpi"><b>${pf.positions.length}/${pf.n}</b><span>Positions filled</span></div><div class="kpi"><b>${pctu(pf.cash, 1)}</b><span>Cash</span></div>
    <div class="kpi"><b>${pctu(Math.max(...pf.positions.map(p => p.weight), 0), 1)}</b><span>Largest position (cap ${pctu(P.limits.max_position[pf.n])})</span></div><div class="kpi"><b>${pf.capped.length}</b><span>Caps binding</span></div></div>
  <section class="grid g21"><div><h2>Positions</h2><div class="scroll"><table><thead><tr><th>Instrument</th><th>Idea</th><th class="r">Score</th><th>Conviction</th><th style="width:22%">Weight</th><th class="r">Conviction-wtd</th><th class="r">Equal-wtd</th></tr></thead><tbody>
    ${pf.positions.map(p => `<tr><td><b>${esc(p.proxy)}</b></td><td>${esc(p.label)}${p.iso3 ? `<br>${country(p.iso3) ? `<a class="small" href="#/country/${esc(p.iso3)}">${esc(S.names[p.iso3] || p.iso3)}</a>` : `<span class="small">${esc(S.names[p.iso3] || p.iso3)}</span>`}` : ''} <span class="small">${esc(SEC[p.sector] || '')}</span></td><td class="r">${f1(p.score)}</td><td>${badge(p.level || 'none', LVL[p.level] || 'b-mute')}</td>
      <td><div class="stack"><i style="width:${p.weight / maxw * 100}%;background:${C.slate}"></i></div></td><td class="r">${pctu(cv.positions.find(x => x.proxy === p.proxy)?.weight, 1)}</td><td class="r">${pctu(eq.positions.find(x => x.proxy === p.proxy)?.weight, 1)}</td></tr>`).join('') || '<tr><td colspan="7" class="small">No idea clears the minimum score: 100% cash.</td></tr>'}
    <tr><td colspan="5"><b>Cash</b></td><td class="r">${pctu(cv.cash, 1)}</td><td class="r">${pctu(eq.cash, 1)}</td></tr></tbody></table></div>
    ${pf.merged.length ? `<p class="small">Merged (same instrument): ${pf.merged.map(m => esc(m.id + ': ' + m.reason)).join('; ')}</p>` : ''}${pf.capped.length ? `<p class="small">Caps binding: ${pf.capped.map(esc).join(', ')}</p>` : ''}
    <p><a class="btn ghost" style="text-decoration:none;display:inline-block" href="#/backtest?u=${PF.u}&n=${PF.n}&m=${PF.m}">Backtest this portfolio →</a></p></div>
  <div><h2>Exposures</h2><h3>By country</h3>${Object.keys(pf.by_country).length ? stack(pf.by_country, k => S.names[k] || k) : '<p class="small">Industry ETFs (US/global listings): no single-country exposure.</p>'}
    <h3 style="margin-top:10px">By sector</h3>${stack(pf.by_sector, k => SEC[k] || k)}
    <h3 style="margin-top:10px">Limits</h3><dl class="kv"><dt>Max position</dt><dd>${pctu(P.limits.max_position[pf.n])}</dd><dt>Max country / sector</dt><dd>${pctu(P.limits.max_country)} / ${pctu(P.limits.max_sector)}</dd><dt>Min score to invest</dt><dd>${P.min_score}</dd><dt>Full slot at conviction</dt><dd>${P.limits.full_conviction}</dd><dt>Rebalance band</dt><dd>${pctu(P.limits.rebalance_band, 1)}</dd></dl></div></section>
  <details class="sect"><summary><b>Construction and rebalancing rules</b></summary><pre class="small" style="white-space:pre-wrap">${esc(P.rules)}</pre></details>`;
  $$('.seg[data-k]').forEach(g => g.onclick = e => { const b = e.target.closest('button'); if (!b) return; PF[g.dataset.k] = g.dataset.k === 'n' ? +b.dataset.v : b.dataset.v; viewPortfolio(new URLSearchParams()); });
}

let BT = null, BS = { src: 'std', mode: 'recon', u: 'industry', n: 10, m: 'conviction', f: 'monthly', b: 'SPY', ccy: 'USD', from: null, to: null, focus: null, cost: 10, on: null };
let BT0 = null, BTL;
async function viewBacktest(params) {
  if (!BT0) BT0 = BT = await getJSON('backtest.json', true).catch(() => null);
  if (BTL === undefined) BTL = await getJSON('research/backtest_long.json', true).catch(() => null);
  BT = BS.src === 'long' && BTL ? BTL : BT0;
  if (!BT) return void ($('#view').innerHTML = '<h1>Strategy backtester</h1><p class="sub">docs/backtest.json appears after the next pipeline run.</p>');
  for (const k of ['u', 'm', 'f', 'b', 'focus']) if (params.get(k)) BS[k] = params.get(k);
  if (params.get('n')) BS.n = +params.get('n');
  const D = BT.dates, last = D[D.length - 1];
  if (!BS.to) BS.to = last;
  if (!BS.from) { const d = new Date(last); d.setUTCFullYear(d.getUTCFullYear() - 2); BS.from = d.toISOString().slice(0, 10) < D[0] ? D[0] : d.toISOString().slice(0, 10); }
  const benches = Object.keys(BT.benchmarks).filter(k => BT.benchmarks[k]);
  if (!benches.includes(BS.b)) BS.b = benches[0];
  const seg = (k, opts) => `<div class="seg" data-k="${k}">${opts.map(([v, l, dis]) => `<button aria-pressed="${BS[k] == v}" data-v="${v}" ${dis ? 'disabled title="' + esc(dis) + '"' : ''}>${l}</button>`).join('')}</div>`;
  const arc = BT.archived || {};
  $('#view').innerHTML = `<h1 id="bt-h">Strategy backtester</h1><p class="sub clamp" id="bt-sub"></p>
  <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:flex-end">
    ${seg('src', [['std', 'Standard (5-year prices)'], ['long', 'Long reconstruction (research)', BTL ? '' : 'Run factor-research stage audit with --long to create it']])}
    ${seg('mode', [['recon', 'Historical reconstruction'], ['arch', 'Archived point-in-time', arc.periods ? '' : 'No completed archived periods yet']])}
    ${seg('u', [['industry', 'Industries'], ['geo', 'Country × industry']])}${seg('n', [[10, 'Top 10'], [5, 'Top 5']])}${seg('m', [['conviction', 'Conviction'], ['equal', 'Equal']])}${seg('f', [['monthly', 'Monthly'], ['quarterly', 'Quarterly']])}
    ${seg('b', benches.map(b => [b, { SPY: 'S&P 500 (SPY)', ACWI: 'Global (ACWI)', 'EW-INDUSTRIES': 'Equal-weight industries' }[b] || b]))}
    ${seg('ccy', [['USD', 'USD'], ['CAD', 'CAD', BT.fx_cad_per_usd ? '' : 'No CAD/USD series']])}
    <label class="small">From<br><input type="date" id="bt-from" value="${BS.from}" min="${D[0]}" max="${last}" style="border:1px solid var(--rule);padding:5px;background:var(--bg)"></label>
    <label class="small">To<br><input type="date" id="bt-to" value="${BS.to}" min="${D[0]}" max="${last}" style="border:1px solid var(--rule);padding:5px;background:var(--bg)"></label>
    <div><span class="small">Period</span><div class="seg" id="bt-rng">${['1Y', '3Y', '5Y', '10Y', 'S2000', 'MAX'].map(r => `<button data-r="${r}" ${MCA.rangeAvailable(D[0], last, r) ? '' : `disabled title="Price data and reconstructed signals start ${esc(D[0])}; first signal ${esc(BT.meta.first_signal)}. Earlier history would need proxies (see the feasibility report)."`}>${r === 'S2000' ? 'Since 2000' : r}</button>`).join('')}</div></div>
    <div><span class="small">Costs (per unit turnover)</span>${seg('cost', [[0, 'Gross'], [10, '10 bp'], [25, '25 bp'], [50, '50 bp']])}</div></div>
  <div id="bt-mode"></div><div id="bt-sel"></div><div class="kpis" id="bt-k"></div>
  <section class="grid g2"><div><h2>Equity curve</h2><div class="fig" id="bt-eq" style="height:280px"></div></div><div><h2>Drawdown</h2><div class="fig" id="bt-dd" style="height:280px"></div></div></section>
  <section class="sect grid g21"><div><h2>Contribution by position</h2><p class="small">Sum of each position's contribution to period returns over the window (simple sum, net of nothing).</p><div id="bt-pos"></div></div>
    <div><h2>By sector</h2><div id="bt-sec"></div><h2 style="margin-top:12px">By country</h2><div id="bt-cty"></div><h2 style="margin-top:12px">By conviction at entry</h2><div id="bt-conv"></div></div></section>
  <section class="sect"><h2>Portfolio on a date</h2><p class="small">Pick any date in the window: the table shows what the model held that day, from the stored rebalance records (not today's portfolio).</p>
    <div class="insp"><label class="small">Date<br><input type="date" id="bt-on" min="${D[0]}" max="${last}"></label><span id="bt-on-p" class="small"></span></div><div id="bt-hold"></div></section>
  <section class="sect"><h2>Rebalances</h2><div id="bt-per"></div></section>
  <section class="sect grid g2"><div><h2>Assumptions</h2><dl class="kv" id="bt-ass"></dl></div><div><h2>Limitations</h2><ul class="list small" id="bt-lim"></ul></div></section>
  <section class="sect"><h2>Research: macro allocation vs relative selection (1960–2026, US industries)</h2><div id="bt-sep"></div></section>`;
  sepReport().then(R => { const el = $('#bt-sep'); if (el) evidence(el, R, true); });
  getJSON('research/phase6b_audit.json', true).catch(() => null).then(A => { const el = $('#bt-sel'), x = A?.selection_bias; if (!el || !x?.pbo) return;
    el.innerHTML = `<div class="warnbox"><b>Multiple testing.</b> These are ${x.variants} variants tested on the same reconstructed history (${esc(x.from)} to ${esc(x.to)}). The best (${esc(x.best)}, Sharpe ${f2(x.best_sharpe_annual)} vs median ${f2(x.median_sharpe_annual)}) has a deflated Sharpe probability of ${pctu(x.deflated_sharpe?.dsr)}, but the probability of backtest overfitting is ${pctu(x.pbo.pbo)}: in ${pctu(x.pbo.pbo)} of half-sample splits the in-sample winner fell to the bottom half out of sample. Treat differences between variants as noise; do not pick the best-looking one. <span class="small">(${esc(A.generated || 'audit stage')})</span></div>`; });
  $$('.seg[data-k]').forEach(g => g.onclick = e => { const b = e.target.closest('button'); if (!b || b.disabled) return; BS[g.dataset.k] = ['n', 'cost'].includes(g.dataset.k) ? +b.dataset.v : b.dataset.v; $$('button', g).forEach(x => x.setAttribute('aria-pressed', x === b));
    if (g.dataset.k === 'src') { BS.from = BS.to = null; BS.on = null; BS.mode = 'recon'; return viewBacktest(new URLSearchParams()); } drawBT(); });
  $$('#bt-rng button').forEach(b => b.onclick = () => { if (b.disabled) return; const r = b.dataset.r; BS.to = last; BS.from = r === 'MAX' ? D[0] : r === 'S2000' ? D[0] : (MCA.rangeFrom(last, r) < D[0] ? D[0] : MCA.rangeFrom(last, r)); $('#bt-from').value = BS.from; $('#bt-to').value = BS.to; drawBT(); });
  $('#bt-on').onchange = e => { BS.on = e.target.value; drawHold(); };
  $('#bt-from').onchange = e => { BS.from = e.target.value; drawBT(); }; $('#bt-to').onchange = e => { BS.to = e.target.value; drawBT(); };
  $('#bt-ass').innerHTML = Object.entries(BT.meta.assumptions).map(([k, v]) => `<dt>${esc(k.replace(/_/g, ' '))}</dt><dd>${esc(v)}</dd>`).join('');
  $('#bt-lim').innerHTML = BT.meta.limitations.map(l => `<li>${esc(l)}</li>`).join('');
  drawBT();
}
const DQ = { actual: ['actual', 'Actual investable history: prices and decisions as they were'], surv: ['surv', 'Survivorship-limited: universe fixed to today\'s ETF/stock list'],
  recon: ['recon', 'Reconstructed: signals rebuilt after the fact from revised data'], proxy: ['recon', 'Proxy data: a stand-in series, not the instrument'], synth: ['synth', 'Synthetic test data: not history'] };
function dqBadge(k) { const [c, t] = DQ[k]; return `<span class="dq ${c}" title="${esc(t)}">${esc({ actual: 'actual', surv: 'survivorship-limited', recon: 'reconstructed', proxy: 'proxy', synth: 'synthetic' }[k])}</span>`; }
function drawHold() {
  const el = $('#bt-hold'); if (!el || !BS._src) return;
  const P = BS._src.periods || [], d = BS.on || BS.to;
  const H = MCA.holdingsOn(P, d);
  if ($('#bt-on')) $('#bt-on').value = d;
  if (!H) { el.innerHTML = `<p class="small">No portfolio on ${esc(d)}: the first trade was ${esc(P[0]?.start || 'n/a')}.</p>`; $('#bt-on-p').textContent = ''; return; }
  const p = H.period;
  $('#bt-on-p').innerHTML = `Holding period ${esc(p.start)} → ${esc(p.end)}${p.open ? ' (open)' : ''}, from the ${esc(p.signal)} signal. Cash ${pctu(H.cash)}. Turnover at this rebalance ${pctu(p.turnover)}; period return ${pct(p.ret, 1)}.`;
  const px = v => v == null ? '–' : '$' + v.toFixed(2);
  table(el, [{ key: 'ticker', label: 'ETF', fmt: r => `<b>${esc(r.ticker)}</b>` }, { key: 'label', label: 'Idea', fmt: r => `<span class="cell">${esc(r.label)}</span>` },
    { key: 'iso3', label: 'Country', fmt: r => esc(S.names[r.iso3] || r.iso3 || 'US/global') }, { key: 'sector', label: 'Sector', fmt: r => esc(SEC[r.sector] || '–') },
    { key: 'weight', label: 'Weight', num: true, fmt: r => pctu(r.weight, 1) }, { key: 'score', label: 'Signal score', num: true, title: 'Reconstructed score at the signal that set this weight', fmt: r => sc(r.score) },
    { key: 'entry_date', label: 'Entered' }, { key: 'entry_px', label: 'Entry px', num: true, fmt: r => px(r.entry_px) },
    { key: 'exit_date', label: 'Exited', fmt: r => r.exit_date ? esc(r.exit_date) : '<span class="small">still held</span>' }, { key: 'exit_px', label: 'Exit px', num: true, fmt: r => px(r.exit_px ?? (r.still_held ? r.last_px : null)) + (r.still_held && r.last_px != null ? '*' : '') },
    { key: 'spell_contrib', label: 'Contribution (holding)', num: true, fmt: r => pct(r.spell_contrib, 2) },
    { key: 'removal_reason', label: 'Why removed', fmt: r => `<span class="small">${esc(r.removal_reason || (r.still_held ? '–' : ''))}</span>` }], H.rows, { sort: 'weight' });
  el.insertAdjacentHTML('beforeend', '<p class="small">Holdings and weights are the target weights set at the trade (close of the day after the signal), from information dated on or before the signal: prices and the OECD leading indicator lagged 45 days (today\'s revised vintage, so revisions are a residual look-ahead). <b>Exited, exit price, why removed and holding contribution are later outcomes</b>, shown for analysis; they were not known on the selected date. Universe: today\'s ETF list (survivorship-limited). Prices are adjusted closes (dividends reinvested). * last available price for open positions.</p>');
}
function drawBT() {
  const key = `${BS.u}-${BS.n}-${BS.m}-${BS.f}`, arch = BS.mode === 'arch';
  const src = arch ? BT.archived?.runs?.[key] : BT.runs[key];
  const dates = arch ? src?.dates || [] : BT.dates;
  $('#bt-mode').innerHTML = arch ? `<p><span class="mode arch">Archived point-in-time</span> ${dqBadge('actual')} <span class="small">Recommendations the site actually published, replayed with the same execution rules. ${esc(BT.archived?.note || '')}</span></p>`
    : `<p><span class="mode recon">Historical reconstruction</span> ${dqBadge('recon')} ${dqBadge('surv')} <span class="small">Signals rebuilt from prices and revised leading indicators available at each date. These are not recommendations the site published at the time.</span></p>`;
  if (!src || !dates.length) { $('#bt-k').innerHTML = `<div class="kpi"><b>–</b><span>${arch ? `No archived run for these settings yet (archive since ${esc(BT.archived?.first || 'n/a')})` : 'No data'}</span></div>`; ['#bt-eq', '#bt-dd', '#bt-pos', '#bt-sec', '#bt-conv', '#bt-cty', '#bt-per'].forEach(s => $(s).innerHTML = ''); return; }
  BS._src = src;
  const bAll = arch ? null : BT.benchmarks[BS.b];
  const w = MCA.windowIdx(dates, BS.from, BS.to); if (!w) return;
  const [a, b] = w, ds = dates.slice(a, b + 1);
  const fxa = !arch && BS.ccy === 'CAD' && BT.fx_cad_per_usd ? BT.fx_cad_per_usd : null;
  const conv = (arr, i0) => { if (!arr) return null; const first = arr.slice(i0, b + 1).find(v => v != null); return arr.slice(i0, b + 1).map((v, j) => v == null || first == null ? null : (v / first) * (fxa ? fxa[i0 + j] / fxa[i0] : 1)); };
  const baseBps = BT.meta.assumptions.cost_bps_one_way, navC = BS.cost === baseBps ? src.nav : MCA.navAtCost(src.nav, dates, src.periods, BS.cost, baseBps);
  const nav = conv(navC, a), bench = conv(bAll, a), cash = BT.cash_index && !arch ? BT.cash_index.slice(a, b + 1) : null;
  const m = MCA.btMetrics(ds, nav, bench, cash);
  const di = Object.fromEntries(ds.map((d, i) => [d, i]));
  const pers = (src.periods || []).filter(p => !p.open && p.start >= ds[0] && p.end <= ds[ds.length - 1]);
  let beat = 0, nb = 0; pers.forEach(p => { if (bench && di[p.start] != null && di[p.end] != null) { nb++; if (p.ret > bench[di[p.end]] / bench[di[p.start]] - 1) beat++; } });
  const turn = pers.reduce((s, p) => s + p.turnover, 0), cost = pers.reduce((s, p) => s + p.turnover * BS.cost / 1e4, 0), avgCash = pers.length ? pers.reduce((s, p) => s + (p.info?.cash ?? (1 - Object.values(p.weights).reduce((x, y) => x + y, 0))), 0) / pers.length : null;
  const bname = { SPY: 'S&P 500', ACWI: 'global equities', 'EW-INDUSTRIES': 'the equal-weight industry basket' }[BS.b] || BS.b;
  $('#bt-h').textContent = m && m.excess_cagr != null ? `${m.excess_cagr >= 0 ? 'Beat' : 'Lagged'} ${bname} by ${pctu(Math.abs(m.excess_cagr), 1)} a year, ${ds[0]} to ${ds[ds.length - 1]}` : 'Strategy backtester';
  $('#bt-sub').textContent = `${BS.u === 'geo' ? 'Country × industry' : 'Industry'} top ${BS.n}, ${BS.m}-weighted, rebalanced ${BS.f}, in ${fxa ? 'CAD' : 'USD'}. Actual test period ${ds[0]} to ${ds[ds.length - 1]} (${f1(m?.years)} years, ${pers.length} completed rebalances). Data begins ${BT.dates[0]}; first signal ${BT.meta.first_signal}.`;
  const k = (v, l, f = pct) => `<div class="kpi"><b>${f(v)}</b><span>${l}</span></div>`;
  $('#bt-k').innerHTML = !m ? '<div class="kpi"><b>–</b><span>Window too short</span></div>' : k(m.total_return, `Total return (${bname} ${pct(m.bench_total)})`, x => pct(x, 1)) + k(m.cagr, `CAGR (${bname} ${pct(m.bench_cagr, 1)})`, x => pct(x, 1)) + k(m.excess_cagr, 'Excess CAGR', x => pct(x, 1)) + k(m.volatility, 'Volatility', x => pctu(x, 1)) + k(m.sharpe, `Sharpe (rf ${pctu(m.rf, 1)})`, f2) + k(m.max_drawdown, 'Max drawdown', x => pct(x, 1)) + k(m.es95_daily, 'Expected shortfall (95%, daily)', x => pct(x, 1)) + k(m.recovery_days, m.recovery_days == null ? `Max drawdown not yet recovered (trough ${m.trough_date || '–'})` : 'Trading days to recover from max drawdown', x => x == null ? '–' : x) + k(nb ? beat / nb : null, `Periods beating ${BS.b} (${beat}/${nb})`, x => pctu(x)) + k(pers.length ? turn / pers.length : null, `Turnover per rebalance · costs ${pctu(cost, 2)} at ${BS.cost} bp`, x => pctu(x)) + k(avgCash, 'Average cash', x => pctu(x));
  lineChart($('#bt-eq'), [{ label: 'Strategy', dates: ds, values: nav, color: C.slate, width: 2 }].concat(bench ? [{ label: BS.b, dates: ds, values: bench, color: C.mute }] : []), { endLabels: true, ref: 1, yfmt: v => (v * 100 - 100).toFixed(0) + '%' });
  lineChart($('#bt-dd'), [{ label: 'Strategy', dates: ds, values: MCA.drawdown(nav), color: C.red, width: 1.6 }].concat(bench ? [{ label: BS.b, dates: ds, values: MCA.drawdown(bench), color: C.mute }] : []), { endLabels: true, yfmt: v => (v * 100).toFixed(0) + '%' });
  const agg = {}, bySec = {}, byCty = {}, byConv = {};
  pers.forEach(p => Object.entries(p.contrib || {}).forEach(([t, c]) => {
    const inf = p.info?.pos?.[t] || [t, null, null, null, null];
    const a2 = agg[t] = agg[t] || { t, label: inf[0], periods: 0, c: 0 }; a2.c += c; a2.periods++;
    const sk = SEC[inf[2]] || 'n/a', ck = S.names[inf[1]] || (inf[1] ? inf[1] : 'US/global ETF'), cv = inf[4] == null ? 'n/a' : inf[4] >= 0.45 ? 'high' : inf[4] >= 0.2 ? 'medium' : 'low';
    bySec[sk] = (bySec[sk] || 0) + c; byCty[ck] = (byCty[ck] || 0) + c; byConv[cv] = (byConv[cv] || 0) + c; }));
  const rows = o => Object.entries(o).map(([k2, v]) => ({ k: k2, v })).sort((x, y) => y.v - x.v);
  table($('#bt-pos'), [{ key: 't', label: 'ETF', fmt: r => `<b ${r.t === BS.focus ? `style="color:${C.red}"` : ''}>${esc(r.t)}</b>` }, { key: 'label', label: 'Idea', fmt: r => `<span class="cell">${esc(r.label)}</span>` }, { key: 'periods', label: 'Periods', num: true }, { key: 'c', label: 'Contribution', num: true, fmt: r => pct(r.c, 1), cls: () => 'hm', style: r => heat(r.c, 0.1) }], Object.values(agg), { sort: 'c' });
  const small = (el, o) => table(el, [{ key: 'k', label: '' }, { key: 'v', label: 'Contribution', num: true, fmt: r => pct(r.v, 1), cls: () => 'hm', style: r => heat(r.v, 0.15) }], rows(o), { sort: 'v' });
  small($('#bt-sec'), bySec); small($('#bt-cty'), byCty); small($('#bt-conv'), byConv);
  table($('#bt-per'), [{ key: 'signal', label: 'Signal' }, { key: 'start', label: 'Traded' }, { key: 'end', label: 'Until' }, { key: 'ret', label: 'Return', num: true, fmt: r => pct(r.ret, 1) },
    { key: 'xs', label: `vs ${BS.b}`, num: true, val: r => r.xs, fmt: r => pct(r.xs, 1), cls: () => 'hm', style: r => heat(r.xs, 0.05) }, { key: 'turnover', label: 'Turnover', num: true, fmt: r => pctu(r.turnover) },
    { key: 'cash', label: 'Cash', num: true, val: r => r.info?.cash, fmt: r => pctu(r.info?.cash) }, { key: 'h', label: 'Holdings', fmt: r => `<span class="small">${Object.entries(r.weights).sort((x, y) => y[1] - x[1]).slice(0, 5).map(([t, w2]) => `${esc(t)} ${pctu(w2)}`).join(', ')}</span>` }],
    pers.map(p => ({ ...p, xs: bench && di[p.start] != null && di[p.end] != null ? p.ret - (bench[di[p.end]] / bench[di[p.start]] - 1) : null })), { sort: 'signal', dir: -1 });
  drawHold();
}

/* ---------------- macro allocation (stage-6 research model, paper mode) ---------------- */
let RSEP;
async function sepReport() { if (RSEP === undefined) RSEP = await getJSON('research/report_separation_french.json', true).catch(() => null); return RSEP; }
const STRAT = { production: 'Production (composite, top quintile)', momentum_only: 'Momentum only', mom_trend_top_quintile: 'Momentum + trend (top quintile)', selection_only: 'Selection engine only', allocation_only: 'Macro allocation only', combined: 'Combined (allocation + selection)', combined_unconstrained: 'Combined (macro on top-quintile selection)', exposure_only: 'Macro exposure only', tilts_only: 'Macro sector tilts only', selection_exposure: 'Selection + exposure', selection_tilts: 'Selection + tilts', ew_industries: 'Equal-weight industries', ew_sectors: 'Equal-weight sectors (static)', us_market: 'US market' };
function evidence(el, R, compact) {
  if (!R) { el.innerHTML = `<p class="small">The historical evidence appears after the <i>factor-research</i> workflow runs with stage <code>separation</code> (docs/research/report_separation_french.json).</p>`; return; }
  if (R.status !== 'complete') { el.innerHTML = `<p>${esc(R.decision.verdict)}</p><p class="small">${esc(R.reason || '')}</p>`; return; }
  const w = R.windows, P = R.performance, keys = compact ? ['production', 'momentum_only', 'selection_only', 'allocation_only', 'combined', 'ew_industries', 'us_market'] : Object.keys(P);
  const row = (k, win) => { const m = P[k][win] || {}; return `<td class="r">${pct(m.cagr, 1)}</td><td class="r">${pctu(m.vol, 1)}</td><td class="r"><b>${f2(m.sharpe)}</b></td><td class="r">${pct(m.max_drawdown, 0)}</td>`; };
  const cmp = Object.entries(R.comparisons).map(([k, v]) => { const x = v.validation || {}, y = v.previously_examined || {}; const ci = x.sharpe_diff_ci95 || []; return `<tr><td>${esc(k.replace(/_/g, ' '))}</td><td class="r">${isNum(x.sharpe_diff) ? (x.sharpe_diff >= 0 ? '+' : '') + x.sharpe_diff.toFixed(3) : '–'}</td><td class="r small">${isNum(ci[0]) ? ci[0].toFixed(3) + ' to ' + ci[1].toFixed(3) : '–'}</td><td class="r">${pct(x.excess_return_diff_annual, 1)}</td><td class="r">${f2(x.t_hac)}</td><td class="r">${isNum(y.sharpe_diff) ? (y.sharpe_diff >= 0 ? '+' : '') + y.sharpe_diff.toFixed(3) : '–'}</td></tr>`; }).join('');
  const att = Object.entries(R.attribution).map(([k, a]) => `<tr><td>${esc(STRAT[k] || k)}</td>${['cash_and_exposure', 'allocation', 'selection', 'interaction', 'costs', 'active_total'].map(c => `<td class="r">${pct(a.total[c].annual, 2)}</td>`).join('')}</tr>`).join('');
  const PH = ['Recovery', 'Expansion', 'Slowdown', 'Contraction'];
  const reg = Object.entries(R.by_regime).map(([k, v]) => `<tr><td>${esc(STRAT[k] || k)}</td>${PH.map(p => `<td class="r hm" style="${heat(v[p].excess_annual, 0.15)}">${pct(v[p].excess_annual, 1)}</td>`).join('')}</tr>`).join('');
  const ic = Object.entries(R.engine_a.ic).map(([k, v]) => `<tr><td>${esc(k.replace(/_/g, ' + '))}</td>${['1', '3', '6', '12'].map(h => { const x = v[h].validation; return `<td class="r" title="t ${f1(x.t_hac)}">${isNum(x.mean_ic) ? x.mean_ic.toFixed(3) : '–'}${Math.abs(x.t_hac || 0) > 2 ? '' : ' <span class="small">n.s.</span>'}</td>`; }).join('')}<td class="r">${isNum(v['1'].validation.sector_neutral_ic) ? v['1'].validation.sector_neutral_ic.toFixed(3) : '–'}</td><td class="r">${isNum(v['1'].previously_examined.mean_ic) ? v['1'].previously_examined.mean_ic.toFixed(3) : '–'}</td></tr>`).join('');
  const hyp = R.engine_b.hypotheses.map(h => `<tr><td>${esc(h.id)}</td><td>${esc(h.text)}</td><td>${h.supported_horizons.length ? badge(h.supported_horizons.map(x => x + 'm').join(', '), 'b-ok') : badge('not supported', 'b-mute')}</td></tr>`).join('');
  el.innerHTML = `<p><b>${esc(R.decision.verdict)}</b></p>
    <p class="small">Validation ${esc(w.validation[0])} to ${esc(w.validation[1])} (walk-forward; used for every decision). ${w.previously_examined ? `${esc(w.previously_examined[0])} to ${esc(w.previously_examined[1])} was already examined in Phase 5: shown, never optimised on.` : ''} French 49 US industries (reconstructed, not investable), 10 bp costs, USD. US only: says nothing about country allocation.</p>
    <div class="scroll"><table><thead><tr><th>Strategy</th><th class="r" colspan="4">Validation: CAGR · vol · Sharpe · max DD</th><th class="r" colspan="4">Previously examined</th></tr></thead><tbody>
    ${keys.filter(k => P[k]).map(k => `<tr><td>${esc(STRAT[k] || k)}</td>${row(k, 'validation')}${row(k, 'previously_examined')}</tr>`).join('')}</tbody></table></div>
    ${compact ? `<p class="small"><a href="#/allocation">Full evidence: engines, attribution, regimes →</a></p>` : `
    <h3>Decision checks</h3><ul class="list small">${Object.entries(R.decision.checks).map(([k, v]) => `<li>${v ? '✔' : '✘'} ${esc(k)}</li>`).join('')}</ul>
    <h3>Paired comparisons (Sharpe difference, 95% block-bootstrap interval)</h3><div class="scroll"><table><thead><tr><th>Comparison</th><th class="r">Sharpe diff</th><th class="r">95% CI</th><th class="r">Excess ret./yr</th><th class="r">HAC t</th><th class="r">2016–26</th></tr></thead><tbody>${cmp}</tbody></table></div>
    <h3>Where the return comes from (vs equal-weight industries, % a year)</h3><div class="scroll"><table><thead><tr><th>Strategy</th><th class="r">Cash / exposure</th><th class="r">Sector allocation</th><th class="r">Selection</th><th class="r">Interaction</th><th class="r">Costs</th><th class="r">Total</th></tr></thead><tbody>${att}</tbody></table></div>
    <h3>Excess return by cycle phase (% a year)</h3><div class="scroll"><table><thead><tr><th>Strategy</th>${PH.map(p => `<th class="r">${p}</th>`).join('')}</tr></thead><tbody>${reg}</tbody></table></div>
    <h3>Relative selection: information coefficient by horizon</h3><div class="scroll"><table><thead><tr><th>Score</th><th class="r">1m</th><th class="r">3m</th><th class="r">6m</th><th class="r">12m</th><th class="r">Sector-neutral 1m</th><th class="r">2016–26 1m</th></tr></thead><tbody>${ic}</tbody></table></div>
    <h3>Macro hypotheses</h3><p class="small">Supported means HAC |t| above 2 in the expected direction, with the same sign in 1960–87 and 1988–2016.</p><div class="scroll"><table><tbody>${hyp}</tbody></table></div>
    <p class="small">Sensitivity: ${R.sensitivity.n_overlays} overlays; best ${esc(R.sensitivity.best)}, Reality Check p ${f2(R.sensitivity.reality_check_p)}, PBO ${f2(R.sensitivity.pbo)}. Engine check against the backtester: ${R.engine_check.identical ? 'identical' : 'differs'}.</p>`}`;
}
async function viewAllocation() {
  const A = S.d.allocation;
  const R = await sepReport();
  if (!A) { $('#view').innerHTML = '<h1>Macro allocation</h1><p class="sub">The research allocation appears after the next pipeline run.</p><section id="al-ev"></section>'; evidence($('#al-ev'), R); return; }
  const ra = A.risk_appetite, pf = A.portfolio, LV = { high: 'b-ok', medium: 'b-slate', low: 'b-mute', none: 'b-mute' };
  const maxb = Math.max(...A.sectors.map(s => Math.max(s.budget, s.neutral_budget)), 0.01);
  $('#view').innerHTML = `<h1>Macro allocation: ${pctu(ra.equity)} equity, ${pctu(A.tilts.cyclical)} cyclical, ${pctu(A.tilts.defensive)} defensive</h1>
  <p class="sub clamp">${badge('research · paper mode', 'b-warn')} Macro conditions decide how much equity to hold and which sectors get bigger budgets. Momentum and trend, with no macro input, decide which industries fill each budget. Model ${esc(A.model.id)} v${esc(A.model.version)}, rules frozen ${esc(A.model.frozen)}. The production model and its weights are unchanged.</p>
  <div class="kpis"><div class="kpi"><b>${esc(A.regime.us_phase || 'n/a')}</b><span>US phase${A.regime.us_quadrant ? ' · ' + esc(A.regime.us_quadrant) : ''}</span></div><div class="kpi"><b>${pctu(ra.equity)}</b><span>Equity</span></div><div class="kpi"><b>${pctu(ra.cash, 1)}</b><span>Cash</span></div><div class="kpi"><b>${pctu(A.tilts.inflation_sensitive)}</b><span>Energy + materials</span></div></div>
  <p class="small">${esc(ra.reason)}</p>
  <section class="grid g2"><div><h2>Sector budgets</h2><p class="sub">Grey: equal-weight-industry budget. Bar: after the macro tilt (multiplier = 1 + ${A.rules.tilt_scale} × tilt / 2).</p><div class="scroll"><table><thead><tr><th>Sector</th><th class="r">Tilt</th><th style="width:38%">Budget</th><th>Filled with</th></tr></thead><tbody>
    ${A.sectors.map(s => `<tr><td><a href="#/sector/${esc(s.sector)}">${esc(SEC[s.sector])}</a></td><td class="r hm" style="${heat(s.tilt, 2)}">${(s.tilt >= 0 ? '+' : '') + f1(s.tilt)}</td><td><div style="position:relative;height:14px;background:var(--rule)"><i style="position:absolute;left:0;top:0;bottom:0;width:${s.neutral_budget / maxb * 100}%;background:var(--mute);opacity:.35"></i><i style="position:absolute;left:0;top:3px;bottom:3px;width:${s.budget / maxb * 100}%;background:var(--slate)"></i></div><span class="small">${pctu(s.budget, 1)} (neutral ${pctu(s.neutral_budget, 1)})</span></td><td class="small">${s.selected.map(esc).join(', ')} <span class="small">of ${s.industries}</span></td></tr>`).join('')}</tbody></table></div></div>
  <div><h2>Research model portfolio</h2><p class="sub">Click a position for its reasoning and risks.</p><div class="scroll"><table><thead><tr><th>ETF</th><th>Industry</th><th class="r">Weight</th><th class="r">Relative</th><th>Conviction</th></tr></thead><tbody>
    ${pf.positions.map((p, i) => `<tr class="click" data-k="a-${i}"><td><b>${esc(p.proxy)}</b></td><td>${esc(p.name)} <span class="small">${esc(SEC[p.sector])} · #${p.sector_rank}/${p.sector_size}</span></td><td class="r">${pctu(p.weight, 1)}</td><td class="r hm" style="${heat(p.relative_score - 50, 30)}">${sc(p.relative_score)}</td><td>${badge(p.level, LV[p.level] || 'b-mute')}</td></tr>
    <tr id="d-a-${i}" hidden><td></td><td colspan="4" class="small"><b>Why:</b> ${esc(p.why)}<br>12-1m ${pct(p.mom_12_1, 1)} · 6m ${pct(p.mom_6m, 1)} · vs 200d ${pct(p.trend, 1)}<br><b>Risks:</b> ${p.risks.map(esc).join('; ')}</td></tr>`).join('')}
    <tr><td><b>Cash</b></td><td class="small">T-bills</td><td class="r">${pctu(pf.cash, 1)}</td><td></td><td></td></tr></tbody></table></div></div></section>
  <section class="sect grid g2"><div><h2>Industry rankings: relative strength vs production</h2><div id="al-rank"></div></div>
    <div><h2>Geographic context</h2>${A.regional ? `<p class="small">${esc(A.regional.note)}</p><p><b>Strongest</b><br>${A.regional.strongest.map(c => `<a class="pill up" href="#/country/${esc(c.iso3)}">${esc(c.name)} ${sc(c.score)}</a>`).join('')}</p><p><b>Weakest</b><br>${A.regional.weakest.map(c => `<a class="pill dn" href="#/country/${esc(c.iso3)}">${esc(c.name)} ${sc(c.score)}</a>`).join('')}</p><p class="small"><a href="#/recs">Country × industry opportunities →</a></p>` : '<p class="small">No country scores.</p>'}
    <h2 style="margin-top:12px">Caveats</h2><ul class="list small">${A.caveats.map(c => `<li>${esc(c)}</li>`).join('')}</ul></div></section>
  <section class="sect"><h2>Historical evidence</h2><div id="al-ev"></div></section>`;
  table($('#al-rank'), [{ key: 'etf', label: 'ETF', fmt: r => `<b>${esc(r.etf)}</b> <span class="small">${esc(r.name)}</span>` }, { key: 'sector', label: 'Sector', fmt: r => esc(SEC[r.sector]) },
    { key: 'relative_score', label: 'Relative', num: true, fmt: r => sc(r.relative_score), cls: () => 'hm', style: r => heat(r.relative_score - 50, 30) },
    { key: 'production_score', label: 'Production', num: true, fmt: r => sc(r.production_score), cls: () => 'hm', style: r => heat(isNum(r.production_score) ? r.production_score - 50 : null, 30) }], A.relative_ranking, { sort: 'relative_score', href: r => '#/screener?industry=' + r.etf });
  $$('tr.click[data-k]').forEach(tr => tr.onclick = () => { const d = $('#d-' + tr.dataset.k); d.hidden = !d.hidden; });
  evidence($('#al-ev'), R);
}

/* ---------------- Phase 6A stock research: factor tests, recommendation accuracy, monthly top-10 backtester ---------------- */
let SR = { sid: 'v2_equal', ccy: 'USD', from: '', to: '', q: '', view: 'periods' }, SRD;
async function viewStockResearch(params) {
  if (SRD === undefined) SRD = await Promise.all([getJSON('research/stock_backtest.json', true).catch(() => null), getJSON('research/stock_research.json', true).catch(() => null)]);
  const [B, R] = SRD;
  if (B && !B._checked) {   // an archive written mid-month carries a partial final "month": never show it as a completed month
    B._checked = true; const n = MCA.completedMonths(B.months, B.meta?.generated);
    if (n < B.months.length) {
      B._dropped = B.months.slice(n); const cut = a => Array.isArray(a) ? a.slice(0, n) : a;
      Object.values(B.strategies).forEach(st => { ['ret', 'turnover', 'exposure'].forEach(k => st[k] = cut(st[k])); st.holdings = (st.holdings || []).filter(h => h[1] <= B.months[n - 1]); });
      Object.keys(B.benchmarks || {}).forEach(k => B.benchmarks[k] = cut(B.benchmarks[k])); B.rf = cut(B.rf); B.fx_cad_per_usd = cut(B.fx_cad_per_usd); B.months = B.months.slice(0, n);
    }
  }
  for (const k of ['sid', 'ccy', 'from', 'to']) if (params.get(k)) SR[k] = params.get(k);
  if (!B && !R) { $('#view').innerHTML = `<h1>Stock research</h1><p class="sub">${badge('research', 'b-warn')} Outputs appear after the <i>factor-research</i> workflow runs with stage <code>stocks</code> (docs/research/stock_backtest.json and stock_research.json). Nothing here affects production recommendations.</p>`; return; }
  const meta = (B || R).meta || {};
  $('#view').innerHTML = `<h1>Stock research: stock-v2, candidate factors and monthly top-10 backtests</h1>
  <p class="sub clamp">${badge('research · paper', 'b-warn')} ${badge(meta.universe_type || 'current universe', 'b-bad')} ${esc(meta.costs || 'No trading costs assumed.')} Every historical month is re-scored with only information available then; today's ranking is never applied to the past. Production recommendations and the live model portfolio are separate and unchanged.</p>
  <p class="small">${[['sr-bt', 'Portfolio backtest'], ['sr-fac', 'Candidate factors'], ['sr-acc', 'Recommendation accuracy'], ['sr-lim', 'Limitations']].map(([id, l]) => `<a href="javascript:void 0" data-go="${id}">${l}</a>`).join(' · ')}</p>
  <section id="sr-bt"></section><section class="sect" id="sr-fac"></section><section class="sect" id="sr-acc"></section>
  <section class="sect" id="sr-lim"><h2>Data and universe limitations</h2><ul class="list small">${(meta.limitations || []).map(x => `<li>${esc(x)}</li>`).join('')}</ul></section>`;
  $$('[data-go]').forEach(a => a.onclick = () => $('#' + a.dataset.go).scrollIntoView({ behavior: 'smooth' }));
  if (B) srBacktest(B); else $('#sr-bt').innerHTML = '<p class="small">No portfolio backtest in this run.</p>';
  srFactors(R); srAccuracy(R);
}
function srBacktest(B) {
  const months = B.months, ids = Object.keys(B.strategies);
  if (!ids.includes(SR.sid)) SR.sid = ids[0];
  if (!SR.from) SR.from = months[0]; if (!SR.to) SR.to = months[months.length - 1];
  const opts = ids.map(k => `<option value="${esc(k)}" ${k === SR.sid ? 'selected' : ''}>${esc(B.strategies[k].label)}</option>`).join('');
  $('#sr-bt').innerHTML = `<h2>Monthly top-10 portfolio backtest</h2>
    <div class="filters" style="display:flex;flex-wrap:wrap;gap:10px;align-items:flex-end">
      <label style="min-width:22em">Strategy<select id="sr-sid">${opts}</select></label>
      <label>Start<input type="date" id="sr-from" value="${SR.from}" min="${months[0]}" max="${months[months.length - 1]}"></label>
      <label>End<input type="date" id="sr-to" value="${SR.to}" min="${months[0]}" max="${months[months.length - 1]}"></label>
      <label>Currency<select id="sr-ccy"><option value="USD">USD</option><option value="CAD" ${SR.ccy === 'CAD' ? 'selected' : ''} ${B.fx_cad_per_usd ? '' : 'disabled'}>CAD</option></select></label>
      <label>Costs per unit turnover<select id="sr-cost">${[0, 10, 25, 50].map(c => `<option value="${c}" ${+SR.cost === c ? 'selected' : ''}>${c ? c + ' bp' : 'Gross (archive)'}</option>`).join('')}</select></label>
      <div><span class="small">Period</span><div class="seg" id="sr-rng">${['1Y', '3Y', '5Y', '10Y', 'S2000', 'MAX'].map(r => `<button data-r="${r}" ${MCA.rangeAvailable(months[0], months[months.length - 1], r) ? '' : `disabled title="Stock history starts ${esc(months[0])} (SEC XBRL filing data)"`}>${r === 'S2000' ? 'Since 2000' : r}</button>`).join('')}</div></div></div>
    <p class="small">${dqBadge('surv')} ${dqBadge('recon')} Every month is re-scored with filings available then, but the universe is today's ${esc(B.meta?.universe_size || '')} stocks, so companies that failed or were delisted are missing (survivorship bias, not measurable without delisted data).${B._dropped ? ` The archive's final month ${esc(B._dropped.join(', '))} was incomplete when generated and is not shown.` : ''}</p>
    <p class="small" id="sr-range"></p><div class="kpis" id="sr-k"></div>
    <h3>Cumulative total return (rebased to 100)</h3><div class="fig" id="sr-eq" style="height:300px"></div>
    <h3>Portfolio on a date</h3><div class="insp"><label class="small">Date<br><input type="date" id="sr-on" min="${months[0]}" max="${months[months.length - 1]}"></label><span class="small" id="sr-on-p"></span></div><div id="sr-onh"></div>
    <h3>Holdings held in this range</h3><p class="small" id="sr-hsub"></p>
    <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:flex-end"><label class="small">Filter ticker<input id="sr-q" value="${esc(SR.q)}" placeholder="e.g. NVDA" style="border:1px solid var(--rule);padding:4px"></label>
      <label class="small">Rows<select id="sr-view"><option value="periods">Continuous holding periods</option><option value="monthly" ${SR.view === 'monthly' ? 'selected' : ''}>One row per stock per month</option></select></label></div>
    <div id="sr-hold"></div><div id="sr-exits" class="small"></div>
    <div class="grid g2"><div><h3>Drawdown</h3><div class="fig" id="sr-dd" style="height:220px"></div></div><div><h3>Statistics</h3><div id="sr-stats"></div></div></div>
    <div class="grid g2"><div><h3>Annual returns</h3><div id="sr-yr"></div></div><div><h3>Attribution vs equal-weight universe (full history, % a year)</h3><div id="sr-att"></div></div></div>`;
  const go = () => { SR.sid = $('#sr-sid').value; SR.from = $('#sr-from').value; SR.to = $('#sr-to').value; SR.ccy = $('#sr-ccy').value; SR.q = $('#sr-q').value; srDraw(B); srHold(B); };
  ['sr-sid', 'sr-from', 'sr-to', 'sr-ccy', 'sr-view', 'sr-cost'].forEach(id => $('#' + id).onchange = () => { SR.view = $('#sr-view').value; SR.cost = +$('#sr-cost').value; go(); }); $('#sr-q').oninput = go;
  $$('#sr-rng button').forEach(b => b.onclick = () => { const r = b.dataset.r, L = months[months.length - 1]; SR.to = L; SR.from = ['MAX', 'S2000'].includes(r) ? months[0] : MCA.rangeFrom(L, r); $('#sr-from').value = SR.from; $('#sr-to').value = SR.to; go(); });
  $('#sr-on').onchange = e => { SR.on = e.target.value; srHold(B); };
  srDraw(B); srHold(B);
}
function srHold(B) {
  const S = B.strategies[SR.sid], months = B.months, el = $('#sr-onh'); if (!el) return;
  const d = SR.on || SR.to || months[months.length - 1]; $('#sr-on').value = d;
  const H = MCA.stockHoldingsOn(S.holdings, months, d);
  if (!H) { el.innerHTML = `<p class="small">No holdings on ${esc(d)} for this strategy${S.inception ? ` (inception ${esc(S.inception)})` : ''}.</p>`; $('#sr-on-p').textContent = ''; return; }
  $('#sr-on-p').textContent = `Portfolio chosen at the ${H.start} rebalance and held to ${H.end}: ${H.rows.length} stocks.`;
  const px = v => isNum(v) ? '$' + v.toFixed(2) : '–';
  table(el, [{ key: 'rank', label: 'Rank', num: true, fmt: r => r.rank ?? '–' }, { key: 'ticker', label: 'Company', fmt: r => `<b>${esc(r.ticker)}</b> <span class="small">${esc((B.names || {})[r.ticker] || '')}</span>` },
    { key: 'ind', label: 'Industry', val: r => (S2(r.ticker) || {}).industry, fmt: r => `<span class="small">${esc((S2(r.ticker) || {}).industry || '–')}</span>` },
    { key: 'cty', label: 'HQ', val: r => (S2(r.ticker) || {}).country, fmt: r => `<span class="small">${esc((S2(r.ticker) || {}).country || '–')}</span>` },
    { key: 'weight', label: 'Weight', num: true, fmt: r => pctu(r.weight, 1) }, { key: 'score', label: 'Score at selection', num: true, fmt: r => f1(r.score) },
    { key: 'entry_date', label: 'Entered' }, { key: 'entry_px', label: 'Entry px', num: true, fmt: r => px(r.entry_px) },
    { key: 'exit_date', label: 'Exited', fmt: r => r.exit_date ? esc(r.exit_date) : '<span class="small">still held</span>' }, { key: 'exit_px', label: 'Exit px', num: true, fmt: r => px(r.exit_px) },
    { key: 'month_return', label: 'Month return', num: true, fmt: r => pct(r.month_return, 1) }, { key: 'spell_contrib', label: 'Contribution (holding)', num: true, fmt: r => isNum(r.spell_contrib) ? (r.spell_contrib * 100).toFixed(2) + ' pp' : '–' },
    { key: 'removal_reason', label: 'Why removed', fmt: r => `<span class="small">${esc(r.removal_reason || '–')}</span>` }], H.rows, { sort: 'rank', dir: 1, href: r => '#/stock/' + r.ticker });
  el.insertAdjacentHTML('beforeend', '<p class="small">Selection used prices and SEC filings filed before the rebalance date. <b>Exited, exit price, why removed and holding contribution are later outcomes</b>, not known on the selected date. Industry and HQ are today\'s classification, and the universe is today\'s stocks (survivorship-limited). Prices are split-adjusted closes at the rebalance dates.</p>');
}
function S2(t) { return S.d.stocks.find(x => x.ticker === t); }
function srDraw(B) {
  const S = B.strategies[SR.sid], months = B.months;
  const sel = MCA.strategyRange(months, SR.from, SR.to, S.inception && S.inception > months[0] ? S.inception : null);
  if (sel.error) { $('#sr-range').innerHTML = `<span class="warnbox" style="display:inline-block">${esc(sel.error)}</span>`; return; }
  const conv = r => SR.ccy === 'CAD' && B.fx_cad_per_usd ? MCA.toCAD(r, B.fx_cad_per_usd) : r;
  const c = +SR.cost || 0, gross = c ? S.ret.map((r, i) => r == null ? null : r - (S.turnover?.[i] || 0) * c / 1e4) : S.ret;
  const ret = conv(gross), spy = B.benchmarks.SPY ? conv(B.benchmarks.SPY) : null, acwi = B.benchmarks.ACWI ? conv(B.benchmarks.ACWI) : null;
  const rf = SR.ccy === 'USD' ? B.rf : null;
  const dates = months.slice(sel.i0, sel.i1 + 1);
  $('#sr-range').innerHTML = `${sel.inceptionApplied ? `<span class="warnbox" style="display:inline-block">Strategy inception ${esc(S.inception)}: its factors were selected on train + validation data and frozen on ${esc(fmtET(S.frozen_at))}, so it has no holdings or returns before then. The selected range starts earlier; the effective start is the inception date (benchmarks rebased there too).</span><br>` : ''}${S.inception && S.inception > months[0] ? `Strategy inception ${esc(S.inception)} (first return ${esc(S.first_return_month || '–')}). ` : ''}Requested ${esc(SR.from || '–')} to ${esc(SR.to || '–')}; effective <b>${esc(sel.effStart)}</b> (first rebalance) to <b>${esc(sel.effEnd)}</b> (last valuation), ${sel.i1 - sel.i0} months. Available history ${esc(months[0])} to ${esc(months[months.length - 1])}. ${c ? `Net of ${c} bp per unit of turnover (archive returns are gross; cost = monthly turnover × ${c} bp).` : esc(B.meta.costs || '')} ${SR.ccy === 'CAD' ? 'CAD: portfolio and benchmarks converted with the same month-end CAD/USD rate; Sharpe uses no risk-free rate in CAD.' : ''}`;
  const st = MCA.rangeStats(ret, sel.i0, sel.i1, rf, spy), sa = acwi ? MCA.rangeStats(ret, sel.i0, sel.i1, rf, acwi) : {};
  const bs = spy ? MCA.rangeStats(spy, sel.i0, sel.i1, rf) : {}, ba = acwi ? MCA.rangeStats(acwi, sel.i0, sel.i1, rf) : {};
  $('#sr-k').innerHTML = `<div class="kpi"><b>${pct(st.total_return)}</b><span>Total return</span></div><div class="kpi"><b>${pct(st.cagr, 1)}</b><span>CAGR (SPY ${pct(bs.cagr, 1)}, ACWI ${pct(ba.cagr, 1)})</span></div>
    <div class="kpi"><b>${f2(st.sharpe)}</b><span>Sharpe</span></div><div class="kpi"><b>${pct(st.max_drawdown)}</b><span>Max drawdown</span></div><div class="kpi"><b>${pct(st.excess_cagr, 1)}</b><span>Excess CAGR vs SPY</span></div><div class="kpi"><b>${pct(sa.excess_cagr, 1)}</b><span>vs ACWI</span></div>`;
  const nav = MCA.rebased(ret, sel.i0, sel.i1);
  const ser = [{ label: 'Strategy', dates, values: nav, color: C.slate, width: 2 }];
  if (spy) ser.push({ label: 'SPY', dates, values: MCA.rebased(spy, sel.i0, sel.i1), color: C.mute });
  if (acwi) ser.push({ label: 'ACWI', dates, values: MCA.rebased(acwi, sel.i0, sel.i1), color: C.ink, width: 1 });
  lineChart($('#sr-eq'), ser, { endLabels: true, ref: 100, yfmt: v => v.toFixed(0) });
  lineChart($('#sr-dd'), ser.map(x => ({ ...x, values: MCA.drawdown(x.values) })), { endLabels: true, yfmt: v => (v * 100).toFixed(0) + '%' });
  const F = B.fields, ix = Object.fromEntries(F.map((f, i) => [f, i]));
  const rows = MCA.holdingsInRange(S.holdings, sel.effStart, sel.effEnd);
  const ch = MCA.holdingChanges(rows), q = (SR.q || '').trim().toUpperCase();
  const objs = (SR.view === 'monthly' ? rows.map((r, k) => ({ ...Object.fromEntries(F.map((f, i) => [f, r[i]])), status: ch.status[k], months: 1 }))
    : MCA.consolidate(rows).map(r => ({ ...r, status: r.start === sel.effStart ? 'held' : 'entered' }))).filter(r => !q || r.ticker.includes(q));
  $('#sr-hsub').textContent = `${S.conviction_inputs === 'v1' && S.method === 'conviction' ? 'Conviction sizing uses stock-v1 inputs (momentum, v1 quality and value, v1 coverage). ' : ''}${rows.length} position-months between ${sel.effStart} and ${sel.effEnd}${SR.view === 'monthly' ? ' (one row per stock per monthly holding interval)' : ` merged into ${objs.length} continuous holding periods (switch to monthly rows for each rebalance)`}. Returns are total returns in USD; prices are split-adjusted closes. Model: ${S.model_version}.`;
  const nw = v => `<span style="white-space:nowrap">${esc(v)}</span>`;
  table($('#sr-hold'), [{ key: 'start', label: 'Held from', fmt: r => nw(r.start) }, { key: 'end', label: 'Until (exit / next rebalance)', fmt: r => nw(r.end) }, { key: 'ticker', label: 'Ticker', fmt: r => `<b>${esc(r.ticker)}</b> <span class="small">${esc((B.names || {})[r.ticker] || '')}</span>` },
    { key: 'status', label: 'Change', fmt: r => r.status === 'entered' ? badge('entered', 'b-ok') : badge(SR.view === 'monthly' ? 'held' : 'held at start', 'b-mute') },
    { key: 'months', label: 'Months', num: true, fmt: r => r.months },
    { key: 'weight', label: SR.view === 'monthly' ? 'Weight' : 'Avg weight', num: true, fmt: r => pctu(r.weight, 1) }, { key: 'rank', label: 'Rank at entry', num: true, fmt: r => r.rank ?? '–' }, { key: 'score', label: 'Score at entry', num: true, fmt: r => f1(r.score) },
    { key: 'entry_close', label: 'Entry price', num: true, fmt: r => isNum(r.entry_close) ? '$' + r.entry_close.toFixed(2) : '–' }, { key: 'exit_close', label: 'Exit price', num: true, fmt: r => isNum(r.exit_close) ? '$' + r.exit_close.toFixed(2) : '–' },
    { key: 'total_return', label: 'Total return', num: true, fmt: r => pct(r.total_return, 1), cls: () => 'hm', style: r => heat(r.total_return, 0.25) },
    { key: 'contribution', label: 'Contribution', num: true, fmt: r => isNum(r.contribution) ? (r.contribution * 100).toFixed(2) + ' pp' : '–' },
    { key: 'note', label: 'Note', fmt: r => esc(r.note || '') }], objs, { sort: 'start', dir: -1, limit: 60, empty: 'No holdings in this range.' });
  const ex = Object.entries(ch.exits).filter(([, v]) => v.length);
  $('#sr-exits').innerHTML = ex.length ? `<details><summary>Exits at each rebalance (${ex.length} rebalances with exits)</summary>${ex.map(([d, v]) => `<div>${esc(d)}: ${v.map(esc).join(', ')}</div>`).join('')}</details>` : '';
  const row = (l, a, b, c, f) => `<tr><td>${l}</td><td class="r">${f(a)}</td><td class="r">${f(b)}</td><td class="r">${f(c)}</td></tr>`;
  const turn = []; const expo = []; for (let i = sel.i0 + 1; i <= sel.i1; i++) { if (S.turnover[i] != null) turn.push(S.turnover[i]); if (S.exposure[i] != null) expo.push(S.exposure[i]); }
  const avg = a => a.length ? a.reduce((x, y) => x + y, 0) / a.length : null;
  const maxw = {}; for (const r of rows) maxw[r[ix.start]] = Math.max(maxw[r[ix.start]] || 0, r[ix.weight]);
  $('#sr-stats').innerHTML = `<div class="scroll"><table><thead><tr><th></th><th class="r">Strategy</th><th class="r">SPY</th><th class="r">ACWI</th></tr></thead><tbody>
    ${row('Total return', st.total_return, bs.total_return, ba.total_return, x => pct(x, 1))}${row('CAGR', st.cagr, bs.cagr, ba.cagr, x => pct(x, 1))}${row('Volatility', st.vol, bs.vol, ba.vol, x => pctu(x, 1))}
    ${row('Sharpe', st.sharpe, bs.sharpe, ba.sharpe, f2)}${row('Sortino', st.sortino, bs.sortino, ba.sortino, f2)}${row('Max drawdown', st.max_drawdown, bs.max_drawdown, ba.max_drawdown, x => pct(x, 1))}
    ${row('Calmar', st.calmar, bs.calmar, ba.calmar, f2)}${row('Monthly win rate', st.win_rate, bs.win_rate, ba.win_rate, x => pctu(x))}
    <tr><td>Beta / alpha vs SPY</td><td class="r">${isNum(st.beta) ? f2(st.beta) + ' / ' + pct(st.alpha_annual, 1) : '<span class="small">needs 36 months</span>'}</td><td></td><td></td></tr>
    <tr><td>Turnover (one-way, per year)</td><td class="r">${isNum(avg(turn)) ? (avg(turn) * 12 * 100).toFixed(0) + '%' : '–'}</td><td></td><td></td></tr>
    <tr><td>Average equity exposure</td><td class="r">${pctu(avg(expo))}</td><td></td><td></td></tr>
    <tr><td>Average largest position</td><td class="r">${pctu(avg(Object.values(maxw)), 1)}</td><td></td><td></td></tr></tbody></table></div>`;
  const yr = MCA.annualReturns(months, ret, sel.i0, sel.i1), ys = spy ? MCA.annualReturns(months, spy, sel.i0, sel.i1) : {}, ya = acwi ? MCA.annualReturns(months, acwi, sel.i0, sel.i1) : {};
  $('#sr-yr').innerHTML = `<div class="scroll"><table><thead><tr><th>Year</th><th class="r">Strategy</th><th class="r">SPY</th><th class="r">ACWI</th></tr></thead><tbody>${Object.keys(yr).map(y => `<tr><td>${y}</td><td class="r hm" style="${heat(yr[y], 0.3)}">${pct(yr[y], 1)}</td><td class="r">${pct(ys[y], 1)}</td><td class="r">${pct(ya[y], 1)}</td></tr>`).join('')}</tbody></table></div><p class="small">Partial years cover only the selected months.</p>`;
  const A = S.attribution?.total;
  $('#sr-att').innerHTML = A ? `<div class="scroll"><table><tbody>${[['cash_and_exposure', 'Market exposure / cash'], ['allocation', 'Sector allocation'], ['selection', 'Stock selection within sectors'], ['interaction', 'Interaction'], ['active_total', 'Total vs equal-weight universe']].map(([k, l]) => `<tr><td>${l}</td><td class="r">${pct(A[k]?.annual, 2)}</td><td class="r small">t ${f1(A[k]?.t_hac)}</td></tr>`).join('')}</tbody></table></div><p class="small">Full history, not the selected range. Industry and stock selection are not separated (industry classifications are today's).</p>` : '';
}
function srFactors(R) {
  const el = $('#sr-fac'); const F = R?.factor_research;
  if (!F) { el.innerHTML = '<h2>Candidate factors</h2><p class="small">No factor research in this run' + (R?.meta?.reason ? ': ' + esc(R.meta.reason) : '.') + '</p>'; return; }
  const CL = { validated: 'b-ok', promising: 'b-slate', inconclusive: 'b-mute', rejected: 'b-bad' };
  const AQ = F.factors.asset_growth?.acquisition_sensitivity;
  const fz = F.frozen || {}, he = fz.holdout_evaluation || {}, V = he['validation (selection period, in-sample IC only)'], Hh = he['holdout (final, once)'];
  const icx = x => isNum(x?.mean_ic) ? x.mean_ic.toFixed(3) : '–';
  el.innerHTML = `<h2>Candidate factors (not part of stock-v2)</h2><p class="sub clamp">Segments: train ${esc(F.segments.train?.join(' to '))}, validation ${esc(F.segments.validation?.join(' to '))}, untouched holdout ${esc(F.segments.holdout?.join(' to '))}. Factors are scored industry-neutral (within comparable peers). Holm correction across ${F.n_tests} validation tests. Primary horizon 3 months. Nothing is promoted automatically.</p>
    <div class="warnbox" style="background:none"><b>Frozen combination</b>: selected on train + validation only (${esc((fz.selected_using || []).join(' to '))}), frozen ${esc(fmtET(fz.frozen_at))}: ${(fz.factors || []).length ? fz.factors.map(esc).join(', ') + ` at ${pctu(fz.weight_each)} each` : 'no factor selected; stock-v2 unchanged'}.
      ${V && Hh ? `<br>3-month IC, frozen vs stock-v2: validation ${icx(V.ic_3m_frozen)} vs ${icx(V.ic_3m_v2)}; <b>holdout (evaluated once)</b> ${icx(Hh.ic_3m_frozen)} vs ${icx(Hh.ic_3m_v2)}. Holdout results never change the factor set or weights.` : esc(he.result || '')}</div>
    <div class="scroll"><table><thead><tr><th>Factor</th><th>Class</th><th class="r">Coverage</th>${[1, 3, 6, 12].map(h => `<th class="r">Val. IC ${h}m</th>`).join('')}<th class="r">Global IC 3m</th><th class="r">Holdout IC 3m <span class="small">(diagnostic)</span></th><th class="r">FM t (holdout)</th><th class="r">Spread /yr (holdout)</th><th class="r">Top-quintile return</th></tr></thead><tbody>
    ${Object.entries(F.factors).map(([k, v]) => `<tr><td><b>${esc(v.label)}</b><br><span class="small">${esc(v.definition)}</span></td><td>${badge(v.classification.class, CL[v.classification.class])} ${v.selection?.selected ? badge('in frozen set', 'b-ok') : ''}<br><span class="small">${esc(v.classification.reason)}</span></td><td class="r">${pctu(v.coverage)}</td>
      ${[1, 3, 6, 12].map(h => { const x = v.horizons[h]?.validation || {}; return `<td class="r" title="t ${f1(x.t_hac)}, Holm p ${f2(x.p_holm)}">${isNum(x.mean_ic) ? x.mean_ic.toFixed(3) : '–'}<br><span class="small">p ${f2(x.p_holm)}</span></td>`; }).join('')}
      <td class="r">${isNum(v.neutral_vs_global?.[3]?.ic_global) ? v.neutral_vs_global[3].ic_global.toFixed(3) : '–'}${v.neutral_vs_global?.[3]?.material ? '<br><span class="small">material</span>' : ''}</td>
      <td class="r">${isNum(v.horizons[3]?.holdout?.mean_ic) ? v.horizons[3].holdout.mean_ic.toFixed(3) : '–'}</td><td class="r">${f1(v.horizons[3]?.fama_macbeth?.holdout?.t_hac)}</td><td class="r">${pct(v.horizons[3]?.spread_annual?.holdout, 1)}</td><td class="r">${pct(v.portfolio?.annual_return, 1)}</td></tr>`).join('')}</tbody></table></div>
    ${AQ ? `<h3>Asset growth: acquisition sensitivity (diagnostic)</h3><p class="small">${pctu(AQ.flagged_share, 1)} of observations are acquisition-flagged (goodwill up by more than 10% of prior assets). The main factor keeps them; this table shows whether they drive the result. Coverage: all ${pctu(AQ.all_observations.coverage)}, excluding acquisitions ${pctu(AQ.excluding_acquisitions.coverage)}.</p>
      <div class="scroll"><table><thead><tr><th>Horizon</th><th class="r">IC all (t)</th><th class="r">IC excl. acquisitions (t)</th><th class="r">Spread difference /yr</th><th>Material</th></tr></thead><tbody>
      ${Object.entries(AQ.difference).map(([h, d]) => `<tr><td>${h}m</td><td class="r">${isNum(d.ic_all) ? d.ic_all.toFixed(3) : '–'} (${f1(d.t_all)})</td><td class="r">${isNum(d.ic_ex_acquisitions) ? d.ic_ex_acquisitions.toFixed(3) : '–'} (${f1(d.t_ex_acquisitions)})</td><td class="r">${pct(d.spread_difference, 1)}</td><td>${d.material == null ? '–' : d.material ? 'yes' : 'no'}</td></tr>`).join('')}</tbody></table></div>` : ''}`;
}
function srAccuracy(R) {
  const el = $('#sr-acc'); const A = R?.accuracy;
  if (!A) { el.innerHTML = '<h2>Recommendation accuracy</h2><p class="small">Not available in this run.</p>'; return; }
  el.innerHTML = `<h2>Recommendation accuracy (each month's top 10, scored with information available then)</h2><p class="sub clamp">Measures individual recommendations, not a portfolio. Only completed horizons are counted; incomplete months are shown separately.</p>
    ${Object.entries(A).map(([m, a]) => `<h3>${m === 'v2' ? 'stock-v2' : 'stock-v1 (partial reconstruction)'}</h3><div class="scroll"><table><thead><tr><th>Horizon</th><th class="r">Completed months</th><th class="r">Incomplete</th><th class="r">Recs</th><th class="r">Mean</th><th class="r">Median</th><th class="r">Hit rate</th><th class="r">vs SPY (95% CI)</th><th class="r">vs ACWI</th><th class="r">Rank IC (t)</th></tr></thead><tbody>
      ${Object.entries(a.horizons).map(([h, x]) => { const s = x.excess_vs_SPY || {}, c = x.excess_vs_ACWI || {}, ic = a.rank_ic[h] || {}; return `<tr><td>${h}m</td><td class="r">${x.completed_months}</td><td class="r">${x.incomplete_months}</td><td class="r">${x.recommendations}</td><td class="r">${pct(x.mean, 1)}</td><td class="r">${pct(x.median, 1)}</td><td class="r">${pctu(x.hit_rate)}</td><td class="r">${pct(s.mean, 1)}${s.ci95 ? `<br><span class="small">${pct(s.ci95[0], 1)} to ${pct(s.ci95[1], 1)}</span>` : ''}</td><td class="r">${pct(c.mean, 1)}</td><td class="r">${isNum(ic.mean_ic) ? ic.mean_ic.toFixed(3) : '–'} (${f1(ic.t_hac)})</td></tr>`; }).join('')}</tbody></table></div>
      ${a.deciles?.[3] ? `<p class="small">Average 3-month return by score decile (1 = lowest): ${Object.entries(a.deciles[3]).map(([d, v]) => `${d}: ${pct(v, 1)}`).join(' · ')}</p>` : ''}`).join('')}`;
}

/* ---------------- Phase 6B profile sections: fundamentals, earnings quality, valuation ---------------- */
const fmtU = (v, u) => !isNum(v) ? '–' : u === 'x' ? v.toFixed(1) + 'x' : u === 'days' ? v.toFixed(0) + ' d' : u === 'years' ? v.toFixed(1) + ' y' : (v * 100).toFixed(1) + '%';
function sparkSvg(series, w = 120, h = 28) {
  const v = (series || []).map(p => p[1]).filter(isNum); if (v.length < 2) return '';
  const lo = Math.min(...v), hi = Math.max(...v), r = hi - lo || 1;
  const pts = v.map((x, i) => `${(i / (v.length - 1) * (w - 4) + 2).toFixed(1)},${(h - 2 - (x - lo) / r * (h - 4)).toFixed(1)}`).join(' ');
  return `<svg width="${w}" height="${h}" role="img" aria-label="trend"><polyline fill="none" stroke="${C.slate}" stroke-width="1.5" points="${pts}"/></svg>`;
}
const ASM = { strong: 'b-ok', average: 'b-slate', weak: 'b-bad', missing: 'b-warn', context: 'b-mute', 'no comparable peers': 'b-mute' };
const TRS = { improving: 'b-ok', deteriorating: 'b-bad', stable: 'b-mute' };
function overviewSection(c) {
  const el = $('#ovsec'); if (!el) return; const o = c?.overview;
  if (!o) { el.remove(); return; }
  el.innerHTML = `<div class="ov-h"><h2>Company overview</h2>${o.stance ? badge('model stance: ' + o.stance, o.stance === 'attractive' ? 'b-ok' : o.stance === 'unattractive' ? 'b-bad' : 'b-mute') : ''}</div>
    <div class="ov-cols"><div><h3>Company data</h3><ul class="list">${o.facts.map(x => `<li>${esc(x)}</li>`).join('')}</ul></div>
    <div><h3>Model interpretation</h3><ul class="list">${o.model.map(x => `<li>${esc(x)}</li>`).join('') || '<li>No model output for this company.</li>'}</ul><p><b>Risks.</b> ${esc(o.risks)}</p></div></div>
    <p class="small">${esc(o.note)}</p>`;
}
function fundamentalsSection(s, c) {
  const el = $('#fhsec'); if (!el) return; const F = c?.fundamentals;
  if (!F) { el.innerHTML = `<h2>Industry Fundamentals &amp; Financial Health</h2><p class="small">No filings-based fundamentals for ${esc(s.ticker)} in this build.</p>`; return; }
  const k = F.kpis || [], cnt = a => k.filter(x => x.assessment === a).length;
  const ds = F.data_state || {};
  el.innerHTML = `<h2>Industry Fundamentals &amp; Financial Health: ${esc(F.archetype_label)}</h2>
    <p class="sub clamp"><b>What makes a ${esc(F.archetype_label.toLowerCase())} financially strong:</b> ${esc(F.what_matters)} <a href="#/industry/${esc(F.archetype)}">${esc(F.archetype_label)} industry page →</a> Peers: ${esc(F.peer_group)} (narrowest group with at least ${(S.d.meta.stock_model?.research?.settings || {}).min_peers || 5} comparable companies, then broader comparable groups). Data: ${badge(ds.state || 'unknown', ds.state === 'current' ? 'b-ok' : 'b-warn')} <span class="small">${esc(ds.reason || '')}</span></p>
    <div class="kpis"><div class="kpi"><b>${cnt('strong')}</b><span>Strong vs peers</span></div><div class="kpi"><b>${cnt('average')}</b><span>Average</span></div><div class="kpi"><b>${cnt('weak')}</b><span>Weak</span></div><div class="kpi"><b>${cnt('missing')}</b><span>Missing</span></div></div>
    <ul class="list">${(F.interpretation || []).map(x => `<li>${esc(x)}</li>`).join('')}</ul>
    <div class="scroll"><table><thead><tr><th>Metric</th><th class="r">Company</th><th class="r">Industry median</th><th class="r">Percentile</th><th>Peers</th><th>Assessment</th><th>Absolute</th><th>Period / filed</th></tr></thead><tbody>
    ${k.map(x => `<tr><td title="${esc(x.significance || '')}">${esc(x.label)}${x.significance ? `<br><span class="small">${esc(x.significance)}</span>` : ''}</td><td class="r">${fmtU(x.value, x.unit)}</td><td class="r">${fmtU(x.peer_median, x.unit)}</td><td class="r">${isNum(x.peer_pct) ? x.peer_pct.toFixed(0) : '–'}</td><td class="small">${x.peer_level ? esc(x.peer_level) + ' · ' + x.peer_n : '–'}</td><td>${badge(x.assessment, ASM[x.assessment] || 'b-mute')}</td><td class="small">${esc(x.absolute_label || '–')}</td><td class="small">${esc(x.period_end || '')}${x.filed ? '<br>filed ' + esc(x.filed) : ''}${x.status && !['reported', 'verified'].includes(x.status) ? '<br>' + esc(x.status) : ''}</td></tr>`).join('')}</tbody></table></div>
    <h3>Historical trends (fiscal years, SEC filings)</h3><div class="scroll"><table><thead><tr><th>Metric</th><th>Last 10 years</th><th class="r">Latest</th><th>3y</th><th>5y</th><th>10y</th></tr></thead><tbody>
    ${Object.values(F.trends || {}).map(t => { const ser = t.series || []; return `<tr><td>${esc(t.label)}</td><td>${sparkSvg(ser) || '<span class="small">' + esc(t.note || 'insufficient history') + '</span>'}</td><td class="r">${ser.length ? fmtU(ser[ser.length - 1][1], t.unit) : '–'}</td>${['y3', 'y5', 'y10'].map(y => `<td>${t[y] ? badge(t[y].state, TRS[t[y].state]) : '<span class="small">–</span>'}</td>`).join('')}</tr>`; }).join('')}</tbody></table></div>
    ${(F.unavailable || []).length ? `<p class="small"><b>Not available (no reliable free source; not estimated):</b> ${F.unavailable.map(esc).join('; ')}.</p>` : ''}`;
}
function earningsQualitySection(c) {
  const el = $('#eqsec'); if (!el) return; const E = c?.fundamentals?.earnings_quality;
  if (!E) { el.innerHTML = ''; return; }
  const R = E.research, p = E.peer;
  el.innerHTML = `<h2>Earnings quality: accruals ${badge('research indicator', 'b-warn')}</h2>
    <div class="kpis"><div class="kpi"><b>${isNum(E.accruals) ? (E.accruals * 100).toFixed(1) + '%' : '–'}</b><span>Accruals / assets (${esc(E.period_end || E.status)})</span></div><div class="kpi"><b>${p ? (100 - p.pct).toFixed(0) + '%' : '–'}</b><span>Peers with lower accruals${p ? ` (${p.n} ${esc(p.level)})` : ''}</span></div><div class="kpi"><b>${isNum(E.cash_conversion) ? E.cash_conversion.toFixed(2) + 'x' : '–'}</b><span>Operating cash flow / net income</span></div><div class="kpi"><b>${badge(E.confidence, E.confidence === 'high' ? 'b-ok' : E.confidence === 'medium' ? 'b-slate' : 'b-warn')}</b><span>Data confidence</span></div></div>
    <p>${esc(E.summary)}</p><p class="small">${esc(E.explanation)}</p>
    ${E.trend?.series?.length ? `<p class="small">Trend: ${sparkSvg(E.trend.series, 160, 30)} ${E.trend.y5 ? badge(E.trend.y5.state, TRS[E.trend.y5.state]) : ''}</p>` : ''}
    ${R ? `<details><summary>Research evidence (Phase 6A run ${esc(R.run)})</summary><p class="small">12-month industry-neutral IC: validation ${isNum(R.validation_12m.mean_ic) ? R.validation_12m.mean_ic.toFixed(4) : "–"} (HAC t ${f1(R.validation_12m.t_hac)}, Holm p ${isNum(R.validation_12m.p_holm) ? R.validation_12m.p_holm.toExponential(1) : '–'}); holdout ${isNum(R.holdout_12m.mean_ic) ? R.holdout_12m.mean_ic.toFixed(4) : '–'} (t ${f1(R.holdout_12m.t_hac)}, p ${isNum(R.holdout_12m.p) ? R.holdout_12m.p.toExponential(1) : '–'}); incremental Fama-MacBeth t ${f1(R.holdout_fm_t)}; holdout high-minus-low ${pct(R.holdout_spread_annual, 1)} a year; coverage ${pctu(R.coverage)}. Frozen stock-v2 + accruals portfolio CAGR in the holdout ${pct(R.frozen_portfolio_holdout.v2_plus_accruals_cagr, 1)} vs stock-v2 alone ${pct(R.frozen_portfolio_holdout.v2_cagr, 1)}: the factor's statistics did not translate into a better portfolio.</p><ul class="list small">${R.limitations.map(x => `<li>${esc(x)}</li>`).join('')}</ul></details>` : ''}`;
}
function valuationSection(s, c) {
  const el = $('#valsec'); if (!el) return; const V = c?.valuation, R = c?.stock_v2;
  if (!V) { el.innerHTML = ''; return; }
  if (V.status !== 'valued') { el.innerHTML = `<h2>Intrinsic valuation ${badge('research', 'b-warn')}</h2><p><b>${esc(V.reason || 'Not valued')}.</b> ${V.method ? 'Method that would apply: ' + esc(V.method.replace(/_/g, ' ')) + ' (' + esc(V.method_reason || '') + ').' : ''}</p>`; return; }
  const scn = V.scenarios, cf = V.confidence, F = R?.factors || {};
  const attract = (F.quality?.score >= 60 && V.upside >= 0.15) ? 'attractive: quality and valuation both supportive' : (V.upside >= 0.15 ? 'cheap, but quality is not a strength' : (F.quality?.score >= 60 ? 'quality business, not cheap on this valuation' : 'neither cheap nor a quality standout'));
  const q = V.inputs_js ? Object.assign({}, V.inputs_js) : null;
  const ed = q ? ({ dcf: [['g0', 'Initial revenue growth'], ['margin', 'Operating margin'], ['capex_pct', 'Capex / revenue'], ['wacc', 'WACC'], ['g_terminal', 'Terminal growth']], ri: [['roe', 'Sustainable ROE'], ['coe', 'Cost of equity'], ['g', 'Growth']], cap: [['coe', 'Cost of equity'], ['g', 'Growth']] }[q.kind] || []) : [];
  const grid = g => `<table class="small"><thead><tr><th>${esc(g.rows)} \\ ${esc(g.cols)}</th>${g.col_values.map(x => `<th class="r">${fmtU(x, g.cols.includes('FCF') || g.cols.includes('FFO') ? 'num' : 'ratio')}</th>`).join('')}</tr></thead><tbody>${g.grid.map((r, i) => `<tr><td>${g.rows.includes('FCF') || g.rows.includes('FFO') ? (g.row_values[i] / 1e9).toFixed(2) + 'bn' : fmtU(g.row_values[i], 'ratio')}</td>${r.map(v => `<td class="r hm" style="${heat(isNum(v) ? v / V.price - 1 : null, 0.5)}">${isNum(v) ? '$' + v.toFixed(0) : '–'}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
  el.innerHTML = `<h2>Intrinsic valuation: ${'$' + V.value_per_share.toFixed(2)} vs ${'$' + V.price.toFixed(2)} (${pct(V.upside, 0)}) ${badge('research', 'b-warn')}</h2>
    <p class="sub clamp"><b>Method:</b> ${esc(V.method.replace(/_/g, ' '))}: ${esc(V.method_reason)}. Valuation date ${esc(V.valuation_date || '')}, ${esc(V.currency)}. Not used by recommendations.</p>
    <div class="kpis"><div class="kpi"><b>${'$' + (scn.bear ?? 0).toFixed(0)} / ${'$' + scn.base.toFixed(0)} / ${'$' + (scn.bull ?? 0).toFixed(0)}</b><span>Bear / base / bull</span></div><div class="kpi"><b>${pct(V.margin_of_safety, 0)}</b><span>Margin of safety</span></div><div class="kpi"><b>${badge(cf.label, cf.label === 'high' ? 'b-ok' : cf.label === 'medium' ? 'b-slate' : 'b-warn')}</b><span>Confidence ${f2(cf.score)}</span></div><div class="kpi"><b>${esc(attract)}</b><span>Investment attractiveness (separate from quality)</span></div></div>
    <div class="grid g2"><div><h3>Quality is not valuation</h3><dl class="kv"><dt>Business quality</dt><dd>${sc2(F.quality)}</dd><dt>Financial health</dt><dd>${sc2(F.balance)}</dd><dt>Growth</dt><dd>${sc2(F.growth)}</dd><dt>Momentum</dt><dd>${sc2(F.momentum)}</dd><dt>Industry-relative (stock-v2)</dt><dd>${R ? sc(R.score) : '–'}</dd><dt>Intrinsic valuation</dt><dd>${pct(V.upside, 0)} vs price</dd></dl>
      <h3>Enterprise-to-equity bridge</h3><dl class="kv">${Object.entries(V.bridge || {}).map(([k2, v]) => `<dt>${esc(k2.replace(/_/g, ' '))}</dt><dd>${!isNum(v) ? esc(String(v ?? '–')) : k2 === 'diluted_shares' ? (v / 1e9).toFixed(3) + 'bn shares' : k2 === 'value_per_share' ? '$' + v.toFixed(2) : '$' + (v / 1e9).toFixed(2) + 'bn'}</dd>`).join('')}</dl>
      <h3>Cross-checks</h3>${(V.cross_checks || []).length ? `<ul class="list small">${V.cross_checks.map(x => `<li>${esc(x.method)} ${isNum(x.multiple) ? x.multiple.toFixed(1) + 'x' : isNum(x.growth) ? `(DPS $${x.dps.toFixed(2)}, g ${pct(x.growth, 1)})` : ''} → $${x.value_per_share.toFixed(0)}</li>`).join('')}</ul>` : '<p class="small">No peer multiples with enough comparable companies.</p>'}</div>
    <div><h3>Assumptions</h3><div class="scroll"><table class="small"><thead><tr><th>Assumption</th><th class="r">Value</th><th>Kind</th><th>Source</th></tr></thead><tbody>${(V.assumptions || []).map(a => `<tr><td>${esc(a.name)}</td><td class="r">${a.unit === 'money' ? '$' + (a.value / 1e9).toFixed(2) + 'bn' : a.unit === 'x' ? a.value.toFixed(2) : (a.value * 100).toFixed(2) + '%'}</td><td>${badge(a.kind.startsWith('sourced') ? 'sourced' : 'modelled', a.kind.startsWith('sourced') ? 'b-ok' : 'b-slate')}</td><td>${esc(a.source)}</td></tr>`).join('')}</tbody></table></div>
      ${ed.length ? `<h3>Edit assumptions</h3><div id="val-ed" style="display:grid;grid-template-columns:1fr 6em;gap:4px 8px">${ed.map(([key, l]) => `<label class="small" for="ve-${key}">${l} (%)</label><input id="ve-${key}" data-k="${key}" type="number" step="0.1" value="${(q[key] * 100).toFixed(2)}" style="border:1px solid var(--rule);padding:2px">`).join('')}</div><p id="val-out"></p>` : ''}
      <p class="small"><b>Main drivers:</b> ${(V.drivers || []).map(esc).join(', ')}. ${(V.limitations || []).map(esc).join(' ')}</p></div></div>
    <h3>Sensitivity (value per share; colour = vs current price)</h3><div class="grid g2">${(V.sensitivity || []).map(grid).join('')}</div>
    <p class="small">Confidence components: ${Object.entries(cf.components || {}).map(([k2, v]) => `${esc(k2)} ${f2(v)}`).join(' · ')}. Scenario values only; no probabilities are assigned.</p>`;
  const out = $('#val-out');
  if (out) { const go = () => { $$('#val-ed input').forEach(i => { if (i.value !== i.defaultValue) q[i.dataset.k] = Number(i.value) / 100; else q[i.dataset.k] = V.inputs_js[i.dataset.k]; }); const v = MCA.valuePerShare(q); out.innerHTML = isNum(v) ? `Edited value: <b>$${v.toFixed(2)}</b> (${pct(v / V.price - 1, 0)} vs price; base $${V.value_per_share.toFixed(2)})` : '<span class="warnbox" style="display:inline-block">Invalid: the discount rate must exceed growth.</span>'; }; $$('#val-ed input').forEach(i => i.oninput = go); go(); }
}
async function portfolioFit(s) {
  /* private: reads your portfolios through the access-controlled API; nothing leaves the browser */
  const el = $('#pfit'); if (!el) return;
  try {
    const r = await fetch('/api/portfolios', { credentials: 'same-origin' }); if (!r.ok) { el.textContent = 'Portfolio fit: sign-in required.'; return; }
    const P = await import('./pf-core.mjs');
    const out = [];
    for (const p of (await r.json()).portfolios || []) {
      const t = await (await fetch(`/api/portfolios/${p.id}/transactions`, { credentials: 'same-origin' })).json();
      const L = P.ledger(t.transactions || [], { base: p.base_currency });
      const q = L.positions[s.ticker]?.qty || 0;
      const sameSector = Object.keys(L.positions).filter(x => L.positions[x].qty > 0 && (S.d.stocks.find(y => y.ticker === x) || {}).sector === s.sector);
      out.push(`${esc(p.name)}: ${q > 0 ? `holds ${+q.toFixed(4)} shares` : 'not held'}; ${sameSector.length} holding(s) in ${esc(s.sector)}`);
    }
    el.innerHTML = `<b>Portfolio fit:</b> ${out.join(' · ') || 'no portfolios'}. Use Portfolio → Optimise & what-if to see the effect of adding it.`;
  } catch { el.textContent = ''; }
}
let VH;
async function thesisSection(s, c) {
  /* market-implied expectations, scenario expected returns, measured quality, valuation history and the model thesis */
  const el = $('#thsec'); if (!el) return; const V = c?.valuation, Q = c?.quality, T = c?.thesis, RV = c?.thesis_review;
  if (!V && !Q && !T) { el.innerHTML = ''; return; }
  const mi = V?.market_implied, er = V?.expected_returns;
  if (VH === undefined) VH = await getJSON('history/valuation_history.json', true).catch(() => null);
  const hist = VH?.series?.[s.ticker] || [];
  const dims = Object.entries(Q?.dimensions || {});
  el.innerHTML = `<h2>Expectations, quality and thesis ${badge('model output', 'b-warn')}</h2>
    <div class="grid g3">
      <div><h3>Market-implied expectations</h3>${mi?.implied != null ? `<p>The price implies <b>${esc(mi.driver)}</b> of <b>${mi.unit === 'x' ? mi.implied.toFixed(2) + 'x' : pct(mi.implied, 1)}</b>${mi.model != null ? ` vs ${pct(mi.model, 1)} in the model` : ''}.</p><p class="small">${esc(mi.reading || '')} Reverse valuation: every other assumption held fixed.</p>` : `<p class="small">${esc(mi?.note || 'Not available for this method or company.')}</p>`}
        <h3>Expected return by scenario</h3>${er ? `<dl class="kv"><dt>Bear</dt><dd>${pct(er.bear, 1)}</dd><dt>Base</dt><dd>${pct(er.base, 1)}</dd><dt>Bull</dt><dd>${pct(er.bull, 1)}</dd></dl><p class="small">Annualised; ${esc(er.assumption)}.</p>` : '<p class="small">–</p>'}</div>
      <div><h3>Measured quality ${Q?.label ? badge(Q.label, Q.label === 'high' ? 'b-ok' : Q.label === 'low' ? 'b-bad' : 'b-slate') : ''}</h3>${dims.length ? `<dl class="kv">${dims.map(([k, v]) => `<dt title="${esc((Q.evidence[k] || []).map(e => e.metric + ': ' + (isNum(e.value) ? (Math.abs(e.value) < 5 ? e.value.toFixed(3) : e.value.toFixed(1)) : 'n/a') + (e.detail ? ' (' + e.detail + ')' : '')).join('; '))}">${esc(k)}</dt><dd>${isNum(v) ? v.toFixed(2) : '<span class="small">insufficient data</span>'}</dd>`).join('')}</dl>
        <p class="small">Scores 0–1 from SEC-reported financials (hover for the evidence). Not assessed (needs qualitative research): ${Object.keys(Q.not_assessed || {}).map(esc).join(', ')}.</p>` : '<p class="small">No quality assessment in this build.</p>'}</div>
      <div><h3>Valuation history</h3>${hist.length >= 2 ? `${sparkSvg(hist.map(r => [r[0], r[1]]), 220, 40)}<p class="small">${hist.length} estimates from ${esc(hist[0][0])} to ${esc(hist.at(-1)[0])}: $${hist[0][1].toFixed(2)} → $${hist.at(-1)[1].toFixed(2)} (price $${(hist.at(-1)[2] ?? 0).toFixed(2)}).</p>` : `<p class="small">${hist.length ? 'One estimate so far' : 'No history yet'}; the history grows with each pipeline run.</p>`}
        ${RV?.changes?.length ? `<h3>Since the last thesis</h3><ul class="list small">${RV.changes.map(x => `<li>${esc(x)}</li>`).join('')}${(RV.invalidated_by || []).map(x => `<li><b>Invalidation met:</b> ${esc(x)}</li>`).join('')}</ul>` : ''}</div></div>
    ${T ? `<div class="sect"><h3>Investment thesis: ${badge(T.stance, T.stance === 'attractive' ? 'b-ok' : T.stance === 'unattractive' ? 'b-bad' : 'b-mute')}</h3><ul class="list">${T.points.map(x => `<li>${esc(x)}</li>`).join('')}</ul>
      ${T.supporting_evidence ? `<div class="grid g2"><div><h3>Supporting evidence</h3><ul class="list small">${T.supporting_evidence.map(x => `<li>${esc(x)}</li>`).join('') || '<li>none measured</li>'}</ul>
        <h3>Catalysts</h3><ul class="list small">${(T.catalysts || []).map(x => `<li>${esc(x)}</li>`).join('') || '<li>none identified</li>'}</ul></div>
        <div><h3>Counterarguments</h3><ul class="list small">${(T.counterarguments || []).map(x => `<li>${esc(x)}</li>`).join('')}</ul>
        <h3>Main risks</h3><ul class="list small">${(T.risks || []).map(x => `<li>${esc(x)}</li>`).join('') || '<li>none measured (qualitative risks not assessed)</li>'}</ul></div></div>
        <p class="small">Overall confidence: ${badge(T.confidence_assessment?.label || '–', T.confidence_assessment?.label === 'high' ? 'b-ok' : T.confidence_assessment?.label === 'low' ? 'b-bad' : 'b-slate')} (${esc(T.confidence_assessment?.basis || '')}).</p>` : ''}
      ${T.evidence_that_would_change ? `<div class="grid g2"><div><h3>Evidence that would change the assessment</h3><ul class="list small">${T.evidence_that_would_change.map(x => `<li>${esc(x)}</li>`).join('')}</ul></div>
        <div><h3>Macro sensitivity (scenario sector directions)</h3><ul class="list small">${(T.macro_sensitivity || []).map(x => `<li>${esc(x)}</li>`).join('') || '<li>no strong scenario exposure</li>'}</ul><div id="pfit" class="small"></div></div></div>
        <p class="small">Observed: ${esc(T.labels?.observed || '')} · Estimates: ${esc(T.labels?.estimates || '')} · Model: ${esc(T.labels?.model || '')} · Interpretation: ${esc(T.labels?.interpretation || '')}. ${esc(T.basis_note || '')}.</p>` : ''}
      <h3>Thesis invalidation conditions</h3><ul class="list small">${T.invalidation.map(x => `<li>${esc(x.text)}</li>`).join('') || '<li>none</li>'}</ul><p class="small">${esc(T.kind)}. Conditions are re-checked on every run (research memory).</p></div>` : ''}`;
}
const sc2 = f => f ? `${sc(f.score)} <span class="small">(${esc(f.basis || '')})</span>` : '–';

/* ---------------- industry fundamentals & coverage (Phase 6B, lazily loaded) ---------------- */
let INDS, COV;
async function viewIndustry(arch) {
  if (INDS === undefined) INDS = await getJSON('companies/industries.json', true).catch(() => null);
  if (!INDS) return notFound('industry fundamentals file');
  if (!arch) {
    $('#view').innerHTML = `<h1>Industry fundamentals</h1><p class="sub">Company groups by business model (stock-v2 archetypes). Medians are of companies in this build, from SEC filings.</p><div id="ilist"></div>`;
    return table($('#ilist'), [{ key: 'label', label: 'Industry group', fmt: r => `<b>${esc(r.label)}</b>` }, { key: 'n', label: 'Companies', num: true, val: r => r.members.length, fmt: r => r.members.length },
      { key: 'valued', label: 'Valued', num: true }, { key: 'mu', label: 'Median upside', num: true, val: r => r.valuation?.median_upside, fmt: r => pct(r.valuation?.median_upside) }],
      Object.values(INDS), { sort: 'n', href: r => '#/industry/' + r.archetype });
  }
  const g = INDS[arch]; if (!g) return notFound('industry group ' + arch);
  const fmtv = (u, v) => !isNum(v) ? '–' : u === 'ratio' ? (v * 100).toFixed(1) + '%' : u === 'x' ? v.toFixed(2) + 'x' : u === 'days' ? v.toFixed(0) + 'd' : v.toFixed(2);
  $('#view').innerHTML = `<p class="small"><a href="#/industry">Industry fundamentals</a> › ${esc(g.label)}</p><h1>${esc(g.label)}</h1>
    <p class="sub">${esc(g.what_matters || '')}</p>
    <div class="grid2"><section class="sect"><h2>KPI distribution</h2><p class="sub">Median and interquartile range across the ${g.members.length} companies in this build (latest filings; missing values excluded, not zero-filled).</p><div id="ikpi"></div></section>
    <section class="sect"><h2>5-year trends</h2><p class="sub">Number of companies whose fitted 5-year trend is improving / stable / deteriorating.</p><div id="itr"></div></section></div>
    <section class="sect"><h2>Valuation (research)</h2><p>${g.valued} valued, ${g.not_valued} not valued. Median base-case upside ${pct(g.valuation?.median_upside)}; ${pctu(g.valuation?.share_above_value)} trade above estimated value. Valuation is separate from the quality score and is not used by recommendations.</p></section>
    <section class="sect"><h2>Companies</h2><div id="imem"></div></section>`;
  table($('#ikpi'), [{ key: 'label', label: 'KPI' }, { key: 'median', label: 'Median', num: true, fmt: r => fmtv(r.unit, r.median) }, { key: 'p25', label: '25th', num: true, fmt: r => fmtv(r.unit, r.p25) }, { key: 'p75', label: '75th', num: true, fmt: r => fmtv(r.unit, r.p75) }, { key: 'n', label: 'n', num: true }], g.kpis || [], { sort: 'label', dir: 1 });
  table($('#itr'), [{ key: 'label', label: 'Trend' }, { key: 'improving', label: 'Improving', num: true }, { key: 'stable', label: 'Stable', num: true }, { key: 'deteriorating', label: 'Deteriorating', num: true }], g.trends_5y || [], { sort: 'label', dir: 1 });
  table($('#imem'), [{ key: 'ticker', label: 'Ticker', fmt: r => `<b>${esc(r.ticker)}</b>` }, { key: 'name', label: 'Company' }, { key: 'industry', label: 'Industry' }, { key: 'score_v2', label: 'v2', num: true, fmt: r => sc(r.score_v2) },
    { key: 'method', label: 'Method', fmt: r => esc(r.val_status === 'valued' ? (r.method || '').replace(/_/g, ' ') : 'not valued') }, { key: 'upside', label: 'Upside', num: true, fmt: r => pct(r.upside) }], g.members, { sort: 'score_v2', href: r => '#/stock/' + r.ticker });
}
let GMC, GUN;
async function viewCoverage() {
  if (COV === undefined) COV = await getJSON('companies/coverage.json', true).catch(() => null);
  if (GMC === undefined) [GMC, GUN] = await Promise.all([getJSON('research/global/macro_coverage.json', true).catch(() => null), getJSON('research/global/universe.json', true).catch(() => null)]);
  if (!COV) return notFound('coverage report');
  const T = COV.totals;
  const GU = GUN?.coverage;
  const globalEconomies = GMC?.economies?.length ?? 0;
  const productionEconomies = GMC?.economies?.filter(e => e.production).length ?? 0;
  $('#view').innerHTML = `<h1>Coverage</h1><p class="sub">Planned global universe (${T.target} companies, 30 economies) against what this build actually holds, by listing venue. Targets are planning numbers, to be replaced by measured float-adjusted market cap once a licensed global provider is configured.</p>
    <section class="sect">
  <h2>Global research coverage</h2>
  <div class="kpis">
    ${[
      ['Economies covered', globalEconomies],
      ['Production economies', productionEconomies],
      ['Companies identified', GU?.identified],
      ['Valid FIGI identifiers', GU?.valid_identifiers],
      ['Price coverage', GU?.price_coverage],
      ['Backtest-ready', GU?.backtest_ready]
    ].map(([a, b]) => `<div><span class="small">${a}</span><br><b>${b ?? 'Not available'}</b></div>`).join('')}
  </div>
  <p class="small">Global research coverage is separate from the production investment universe. Backtest-ready companies remain subject to survivorship limitations.</p>
</section>
<section class="sect">
  <h2>Production data coverage</h2>
  <div class="kpis">${[['Members', T.members], ['With fundamentals', T.fundamentals], ['With prices', T.prices], ['Valued', T.valued]].map(([a, b]) => `<div><span class="small">${a}</span><br><b>${b} / ${T.target}</b></div>`).join('')}</div>
</section>
    <section class="sect"><h2>Global company universe (research)</h2><div id="guni"></div></section>
    <section class="sect"><h2>Macro data by economy (research, free sources)</h2><div id="gmac"></div></section>
    <section class="sect"><h2>Production build by economy</h2><div id="covt"></div></section>
    <section class="sect"><h2>Data providers</h2><div id="covp"></div><p class="small">${esc(COV.selection_rule || '')}</p></section>`;
  table($('#covt'), [{ key: 'name', label: 'Economy', fmt: r => `<b>${esc(r.name)}</b>` }, { key: 'region', label: 'Region' }, { key: 'target', label: 'Target', num: true }, { key: 'members', label: 'Members', num: true },
    { key: 'fundamentals', label: 'Fundamentals', num: true }, { key: 'valued', label: 'Valued', num: true }, { key: 'coverage_pct', label: 'Coverage', num: true, fmt: r => (r.coverage_pct || 0).toFixed(0) + '%' },
    { key: 'blocker', label: 'Blocker', fmt: r => `<span class="small">${esc(r.blocker || '')}</span>` }], COV.economies, { sort: 'target' });
  if (GUN) {
    const U = GUN.coverage, m = GUN.meta;
    $('#guni').innerHTML = `<p class="small">${dqBadge('surv')} ${esc(m.universe_warning)} Holdings as of ${esc(m.holdings_as_of || 'n/a')}; collected ${esc(fmtET(m.generated))}; OpenFIGI ${m.openfigi_keyed ? 'with key' : 'without key (slower, 10 jobs/request)'}.</p>
      <div class="kpis">${[['Identified', U.identified], ['Valid identifiers (FIGI)', U.valid_identifiers], ['With LEI', U.with_lei], ['Price coverage', U.price_coverage], ['Fundamentals', U.fundamental_coverage], ['Filing dates', U.filing_date_coverage], ['Valuation', U.valuation_coverage], ['Backtest-ready', U.backtest_ready]].map(([a, b]) => `<div class="kpi"><b>${b ?? '–'}</b><span>${a}</span></div>`).join('')}</div>
      <p class="small">${Object.entries(U.notes || {}).map(([k, v]) => `${esc(k.replace(/_/g, ' '))}: ${esc(v)}`).join(' · ')}. Duplicates removed or flagged: ${(GUN.duplicates || []).length}; ADR links to production names: ${(GUN.adr_links || []).length}.</p>`;
  } else $('#guni').innerHTML = '<p class="small">Not collected yet: run Actions → factor-research with stage <code>global</code>. Until then only the production US-listed universe below exists.</p>';
  if (GMC) {
    const D = ['growth', 'inflation', 'labour', 'leading', 'equity', 'monetary'];
    table($('#gmac'), [{ key: 'name', label: 'Economy', fmt: r => `<b>${esc(r.name)}</b>${r.production ? '' : ' <span class="small">new</span>'}` },
      ...D.map(d => ({ key: d, label: d[0].toUpperCase() + d.slice(1), val: r => r.dimensions[d].available ? 1 : 0, fmt: r => { const x = r.dimensions[d]; return x.available ? `<span class="${x.stale ? 'flat' : 'up'}" title="${esc(x.source + ' · ' + x.series)}">✓ ${esc(x.last_actual || '')}${x.proxy ? ' (proxy)' : ''}${x.has_forecast ? ' +F' : ''}</span>` : `<span class="dn" title="${esc(x.reason)}">✗</span>`; } })),
      { key: 'confidence', label: 'Confidence', fmt: r => badge(r.confidence, r.confidence === 'high' ? 'b-ok' : r.confidence === 'medium' ? 'b-warn' : 'b-bad') }], GMC.economies, { sort: 'name', dir: 1 });
    $('#gmac').insertAdjacentHTML('beforeend', '<p class="small">✓ date = last actual observation (grey when older than 6 months for monthly or 2 years for annual data); +F = forecasts available (IMF WEO), kept separate from actuals; proxy = USD country ETF standing in for the local equity market. Hover ✗ for the reason. Revised data are labelled as revised; vintages are archived from the first collection.</p>');
  } else $('#gmac').innerHTML = '<p class="small">Not collected yet (stage <code>global</code>).</p>';
  table($('#covp'), [{ key: 'cap', label: 'Capability' }, { key: 'provider', label: 'Provider', fmt: r => r.provider ? badge(r.provider, 'b-ok') : badge('unavailable', 'b-warn') }, { key: 'missing', label: 'Missing dependency', fmt: r => `<span class="small">${esc((r.missing || []).join('; '))}</span>` }],
    Object.entries(COV.providers || {}).map(([cap, v]) => ({ cap, ...v })), { sort: 'cap', dir: 1 });
}

function notFound(what) { $('#view').innerHTML = `<h1>Not found</h1><p class="sub">No ${esc(what)} in the current dataset. <a href="#/overview">Back to the overview</a>.</p>`; }

/* ---------------- navigation: eight sections, each with sub-views ---------------- */
const TABS = [
  { key: 'home', label: 'Dashboard', subs: [['home', 'Investment dashboard']] },
  { key: 'portfolio', label: 'Portfolio', subs: [['autopilot', 'Paper portfolio'], ['portfolio', 'My portfolios']] },
  { key: 'journal', label: 'Journal', subs: [['journal', 'Investment journal']] },
  { key: 'performance', label: 'Performance', subs: [['performance', 'Performance vs benchmarks'], ['accuracy', 'Forecast accuracy']] },
  { key: 'overview', label: 'Global Macro', subs: [['overview', 'Global overview'], ['macro', 'Macro dashboard'], ['economies', '30 economies'], ['forecasts', 'Forecasts & regimes'], ['calendar', 'Economic calendar'], ['regimes', 'Regime history']], also: ['country'] },
  { key: 'markets', label: 'Research', subs: [['crossasset', 'Cross-asset'], ['markets', 'Market dashboard'], ['equity', 'Expected returns'], ['sectors', 'Sectors'], ['screener', 'Equities'], ['universe', 'Global universe'], ['scanner', 'Opportunities'], ['earnings', 'Earnings'], ['news', 'News'], ['allocation', 'Macro allocation'], ['recs', 'Recommendations'], ['history', 'Point-in-time view'], ['rranking', 'Research ranking']], also: ['sector', 'stock', 'industry', 'security'] },
  { key: 'lab', label: 'Scenarios & Risk', subs: [['lab', 'Macro transmission'], ['scenarios', 'Named scenarios']] },
  { key: 'validation', label: 'Governance', subs: [['validation', 'Model validation'], ['freshness', 'Data freshness'], ['memory', 'Research memory'], ['paper', 'Strategy research'], ['backtest', 'Backtest'], ['coverage', 'Coverage'], ['quality', 'Data quality'], ['stockresearch', 'Stock research'], ['model', 'Model portfolio']] },
];
const tabOf = sec => TABS.find(t => t.subs.some(([k]) => k === sec) || (t.also || []).includes(sec)) || TABS[0];
function renderNav(sec) {
  const tab = tabOf(sec);
  $$('nav.sec a').forEach(a => { const on = a.dataset.s === tab.key; a.toggleAttribute('aria-current', false); if (on) { a.setAttribute('aria-current', 'page'); a.scrollIntoView({ block: 'nearest', inline: 'nearest' }); } });
  const sub = $('#subnav');
  sub.innerHTML = tab.subs.length > 1 ? tab.subs.map(([k, l]) => `<a href="#/${k}" ${k === sec || (k === 'economies' && sec === 'country') || (k === 'sectors' && sec === 'sector') ? 'aria-current="page"' : ''}>${esc(l)}</a>`).join('') : '';
  sub.hidden = tab.subs.length <= 1;
}
window.MCViews = window.MCViews || {};
addEventListener('mc:view-registered', e => { if ((location.hash.replace(/^#\/?/, '').split(/[/?]/)[0]) === e.detail) route(); });

/* ---------------- router ---------------- */
/* Renders are serialised: a slow asynchronous view finishes before the next one starts, so it can never overwrite the
   page the user navigated to afterwards. */
let routing = Promise.resolve();
function route() { routing = routing.then(doRoute, doRoute); return routing; }
async function doRoute() {
  S.obs.forEach(o => o.disconnect()); S.obs = [];
  const h = location.hash.replace(/^#\/?/, '') || 'home';
  const [path, qs] = h.split('?'); const [sec, arg] = path.split('/'); const params = new URLSearchParams(qs || '');
  renderNav(sec);
  try {
    if (window.MCViews[sec]) await window.MCViews[sec](arg, params);
    else if (sec === 'overview') { viewOverview(arg); await window.MCViews._overviewExtras?.(); await window.MCViews._intelOverview?.(); }
    else if (sec === 'country') { await viewCountry(arg); await window.MCViews._countryLinks?.(arg); }
    else if (sec === 'sectors') await viewSectors();
    else if (sec === 'sector') viewSector(arg);
    else if (sec === 'screener') viewScreener(params);
    else if (sec === 'stock') { if (arg) { const t = decodeURIComponent(arg).toUpperCase(); if (!stock(t)) { const ix = (await window.MC.searchIndex()).filter(e => e.k === 'Security'), lt = t.toLowerCase(), sid = (ix.find(e => e.s.split(' ')[1] === lt) || ix.find(e => e.s.split(' ')[0] === lt))?.h; if (sid) { location.replace(sid); return; } } viewStock(t); await window.MCViews._stockExtras?.(t); await window.MCViews._researchPanel?.(t); } else viewStockIndex(); }
    else if (sec === 'security') await window.MCViews._security?.(decodeURIComponent(arg || ''));
    else if (sec === 'quality') await viewQuality();
    else if (sec === 'history') await viewHistory(params);
    else if (sec === 'allocation') await viewAllocation();
    else if (sec === 'recs') viewRecs();
    else if (sec === 'model') viewPortfolio(params);
    else if (sec === 'backtest') await viewBacktest(params);
    else if (sec === 'stockresearch') await viewStockResearch(params);
    else if (sec === 'industry') await viewIndustry(arg);
    else if (sec === 'coverage') { await viewCoverage(); await window.MCViews._coverageFunnel?.(); }
    else if (sec === 'rranking') await window.MCViews.rranking?.();
    else if (['economies', 'markets', 'calendar', 'earnings', 'portfolio', 'forecasts', 'accuracy', 'news', 'scenarios', 'scanner', 'paper', 'equity', 'macro', 'crossasset', 'lab', 'validation', 'memory'].includes(sec)) $('#view').innerHTML = '<p id="loading">Loading…</p>';
    else notFound('section ' + sec);
    if (sec === 'country') await window.MCViews._countryIntel?.(arg);
    await window.MCViews._newsSidebar?.(sec, arg);
  } catch (e) { console.error(e); $('#view').innerHTML = `<div class="warnbox">Could not render this view: ${esc(e.message)}</div>`; }
  if (!params.has('keep')) scrollTo(0, 0);
  document.body.dataset.route = h;            // rendered (used by tests and for styling hooks)
}
/* keyboard: arrow keys move between section tabs */
document.addEventListener('keydown', e => {
  const a = document.activeElement; if (!a || !a.closest || !a.closest('nav.sec')) return;
  const links = $$('nav.sec a'), i = links.indexOf(a);
  if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') { e.preventDefault(); links[(i + (e.key === 'ArrowRight' ? 1 : links.length - 1)) % links.length].focus(); }
});
/* shared helpers for views.js and portfolio-ui.mjs (one component set across the site) */
/* the one accessor for the owner API's desk state (contract: {state, received_at, decisions, note}); cached 60 s so the
   portfolio, decision and learning views share one request. Returns {ok, state, received_at, decisions, error}. */
let deskMemo = null;
function deskState(maxAge = 60e3) {
  if (deskMemo && Date.now() - deskMemo.at < maxAge) return deskMemo.p;
  const p = fetch('/api/desk/state', { credentials: 'same-origin' })
    .then(async r => r.ok ? { ok: true, ...(await r.json()) } : { ok: false, error: `HTTP ${r.status}` })
    .catch(() => ({ ok: false, error: 'owner API not reachable here' }));
  deskMemo = { at: Date.now(), p };
  return p;
}
/* ---------------- global search: securities (security master, keyed by security_id), the 30 economies, sectors,
   market instruments (dashboard: indices, benchmarks, commodities, rates, FX, country and sector ETFs) and pages.
   The index is built once, on first focus; nothing is fetched until then. */
let GIX = null;
async function searchIndex() {
  if (GIX) return GIX;
  const [sm, ec, db] = await Promise.all(['universe/security_master.json', 'economies.json', 'market/dashboard.json'].map(u => getJSON(u, true).catch(() => null)));
  const ix = [];
  for (const r of sm?.securities || []) ix.push({ k: 'Security', l: `${r.yahoo || r.ticker} · ${r.name}`, s: `${r.ticker} ${r.yahoo || ''} ${r.name} ${r.isin || ''}`.toLowerCase(), h: '#/security/' + encodeURIComponent(r.security_id), x: `${r.country_listing || ''} ${r.mic || ''}` });
  for (const e of ec?.economies || []) ix.push({ k: 'Economy', l: e.name, s: `${e.name} ${e.iso3}`.toLowerCase(), h: '#/country/' + e.iso3, x: e.production_model?.scored ? 'scored' : 'indicators only' });
  for (const c of S.d?.sectors || []) ix.push({ k: 'Sector', l: SEC[c.code] || c.name || c.code, s: `${SEC[c.code] || ''} ${c.code} ${c.etf || ''}`.toLowerCase(), h: '#/sector/' + c.code, x: c.etf || '' });
  for (const [grp, lab] of [['indices', 'Index'], ['benchmarks', 'Benchmark'], ['commodities', 'Commodity'], ['rates', 'Rate'], ['fx', 'Currency']])
    for (const q of db?.[grp] || []) ix.push({ k: lab, l: `${q.name || q.pair || q.symbol}`, s: `${q.name || ''} ${q.pair || ''} ${q.symbol || ''}`.toLowerCase(), h: '#/markets', x: q.symbol || '' });
  for (const t of TABS) for (const [r, l] of t.subs) ix.push({ k: 'Page', l: `${t.label} › ${l}`, s: `${t.label} ${l}`.toLowerCase(), h: '#/' + r, x: '' });
  return (GIX = ix);
}
function initSearch() {
  const q = $('#gq'), box = $('#gres'); if (!q) return;
  let hits = [], sel = 0;
  const show = () => { box.hidden = !hits.length; box.innerHTML = hits.map((h, i) => `<a href="${h.h}" role="option" aria-selected="${i === sel}">${esc(h.l)}<span class="k">${esc(h.k)}${h.x ? ' · ' + esc(h.x) : ''}</span></a>`).join(''); };
  q.addEventListener('focus', () => { searchIndex(); });
  q.addEventListener('input', async () => {
    const t = q.value.trim().toLowerCase(); sel = 0;
    if (t.length < 2) { hits = []; return show(); }
    const ix = await searchIndex(), terms = t.split(/\s+/);
    const score = e => { const st = e.s.startsWith(t) || e.l.toLowerCase().startsWith(t) ? 0 : 1; return st * 10 + ['Economy', 'Sector', 'Page', 'Security'].indexOf(e.k); };
    hits = ix.filter(e => terms.every(w => e.s.includes(w))).sort((a, b) => score(a) - score(b)).slice(0, 12);
    show();
  });
  q.addEventListener('keydown', e => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { sel = (sel + (e.key === 'ArrowDown' ? 1 : hits.length - 1)) % Math.max(1, hits.length); show(); e.preventDefault(); }
    else if (e.key === 'Enter' && hits[sel]) { location.hash = hits[sel].h; q.value = ''; hits = []; show(); q.blur(); }
    else if (e.key === 'Escape') { hits = []; show(); q.blur(); }
  });
  box.addEventListener('click', () => { q.value = ''; hits = []; show(); });
  document.addEventListener('click', e => { if (!e.target.closest('.gsearch')) { box.hidden = true; } });
}
const fmtET = (t, o) => window.MCTime.fmtET(t, o);   /* display in America/Toronto (EST/EDT); data stays UTC */
window.MC = { $, $$, esc, isNum, f1, f2, sc, pct, pctu, mult, money, badge, stBadge, heat, table, lineChart, rebase, watch, getJSON, hist,
              colours: () => C, data: () => S.d, names: () => S.names, deskState, searchIndex, fmtET };

(async () => {
  try {
    colours();
    [S.d, S.world] = await Promise.all([getJSON('data.json'), getJSON('world.json')]);
    S.names = { EUR: 'Europe (regional)', ...Object.fromEntries(S.d.countries.map(c => [c.iso3, c.name])) };
    const m = S.d.meta;
    $('#asof').innerHTML = `${m.demo ? badge('demo data', 'b-warn') + ' ' : ''}Updated ${esc(fmtET(m.generated || ''))}`;
    addEventListener('hashchange', route);
    const re = () => { colours(); route(); };
    new MutationObserver(re).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
    matchMedia('(prefers-color-scheme: dark)').addEventListener('change', re);
    initSearch();
    route();
  } catch (e) { $('#view').innerHTML = `<div class="warnbox">Could not load data: ${esc(e.message)}</div>`; }
})();
}
