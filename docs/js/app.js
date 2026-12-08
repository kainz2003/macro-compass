/* Macro Compass front end: six hash-routed sections reading docs/data.json and docs/history/*.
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
    const data = col ? [...rows].sort((a, b) => {
      const va = col.val ? col.val(a) : a[col.key], vb = col.val ? col.val(b) : b[col.key];
      if (va == null && vb == null) return 0; if (va == null) return 1; if (vb == null) return -1;
      return (va > vb ? 1 : va < vb ? -1 : 0) * dir;
    }) : rows;
    el.innerHTML = `<div class="scroll"><table><thead><tr>${cols.map(c => `<th class="sort ${c.num ? 'r' : ''}" data-k="${c.key}" ${c.key === key ? `aria-sort="${dir > 0 ? 'ascending' : 'descending'}"` : ''} title="${esc(c.title || 'Sort')}">${esc(c.label)}${c.key === key ? (dir > 0 ? ' ↑' : ' ↓') : ''}</th>`).join('')}</tr></thead>
      <tbody>${data.map((r, i) => `<tr class="${opt.href ? 'click' : ''}" ${opt.href ? `data-h="${esc(opt.href(r))}"` : ''}>${cols.map(c => `<td class="${c.cls ? c.cls(r) : c.num ? 'r' : ''}" ${c.style ? `style="${c.style(r)}"` : ''}>${c.fmt ? c.fmt(r, i) : esc(r[c.key])}</td>`).join('')}</tr>`).join('') || `<tr><td colspan="${cols.length}" class="small">${esc(opt.empty || 'No rows')}</td></tr>`}</tbody></table></div>`;
    $$('th.sort', el).forEach(th => th.onclick = () => { const k = th.dataset.k; dir = k === key ? -dir : (cols.find(c => c.key === k).num ? -1 : 1); key = k; draw(); });
    if (opt.href) $$('tr.click', el).forEach(tr => tr.onclick = () => { location.hash = tr.dataset.h; });
    if (opt.onDraw) opt.onDraw(data);
  };
  draw();
}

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
    const spanY = (x.domain()[1] - x.domain()[0]) / 3.156e10;
    const xt = spanY > 2.2 ? x.ticks(d3.timeYear.every(spanY > 6 ? 2 : 1)) : x.ticks(W < 520 ? 3 : 6), yt = y.ticks(4);
    const xfmt = spanY > 2.2 ? '%Y' : (opt.xfmt === '%Y' ? '%b %y' : opt.xfmt || '%b %y');
    const yf = opt.yfmt || (v => v);
    let h = yt.map(t => `<line x1="${m.l}" x2="${W - m.r}" y1="${y(t)}" y2="${y(t)}" stroke="${C.mute}" stroke-opacity=".18"/><text x="${m.l - 6}" y="${y(t) + 4}" text-anchor="end">${esc(yf(t))}</text>`).join('');
    h += xt.map(t => `<text x="${x(t)}" y="${H - 6}" text-anchor="middle">${esc(d3.timeFormat(xfmt)(t))}</text>`).join('');
    if (opt.ref != null) h += `<line x1="${m.l}" x2="${W - m.r}" y1="${y(opt.ref)}" y2="${y(opt.ref)}" stroke="${C.ink}" stroke-dasharray="3 3" stroke-opacity=".5"/>`;
    if (opt.marker) { const mx = x(new Date(opt.marker)); if (mx >= m.l && mx <= W - m.r) h += `<line x1="${mx}" x2="${mx}" y1="${m.t}" y2="${H - m.b}" stroke="${C.red}" stroke-width="1.5"/><text x="${mx + 4}" y="${m.t + 12}" fill="${C.red}">${esc(opt.markerLabel || '')}</text>`; }
    const labs = [];
    series.forEach((s, i) => { if (!pts[i].length) return; h += `<path d="${line(pts[i])}" fill="none" stroke="${s.color || C.slate}" stroke-width="${s.width || 1.6}"/>`;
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
  const ranges = [['1Y', 52], ['3Y', 156], ['5Y', 9999]];
  let pick = opt.range || '3Y';
  ctl.innerHTML = ranges.map(([l]) => `<button id="r-${l}-${tickers[0]}" aria-pressed="${l === pick}">${l}</button>`).join('') + `<span class="small" style="margin-left:8px">Rebased to 100 · weekly adjusted closes to ${esc(P.asof)}</span>`;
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
  return keys.filter(k => src[k]).map(k => { const s = src[k]; return `${esc(s.label || k)}: ${s.latest_observation ? 'data to ' + esc(s.latest_observation) + ', ' : ''}retrieved ${esc((s.retrieved_at || 'n/a').replace('T', ' ').replace('Z', ' UTC'))}`; }).join(' · ');
}

/* ======================= 1. GLOBAL OVERVIEW ======================= */
let metric = 'score';
const METRICS = [['score', 'Composite'], ['s_growth', 'Growth'], ['s_inflation', 'Inflation'], ['s_labor', 'Labour'], ['s_lead', 'Leading'], ['s_market', 'Market']];
function viewOverview(sel) {
  const d = S.d, cs = [...d.countries].sort((a, b) => (b.score ?? -1) - (a.score ?? -1)), r = d.regime, m = d.meta;
  const top = cs[0], bot = cs[cs.length - 1];
  const pc = r.phase_counts || {};
  $('#view').innerHTML = `
  <h1>${esc(top.name)} has the strongest macro backdrop, ${esc(bot.name)} the weakest</h1>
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
  <section class="sect grid g2">
    <div><h2>Largest reported revenue exposure</h2><p class="sub">Companies reporting ${esc(c.name)} as a separate geographic revenue segment in their latest annual report</p><div id="exp"></div></div>
    <div><h2>Headquartered here</h2><p class="sub">Headquarters only; not a measure of economic exposure</p><div id="hq"></div></div>
  </section>`;
  if (c.cli_hist && c.cli_asof) {
    const [y, mo] = c.cli_asof.split('-').map(Number), n = c.cli_hist.length;
    const dates = c.cli_hist.map((_, i) => { const k = mo - 1 - (n - 1 - i); const dt = new Date(Date.UTC(y, k, 1)); return dt.toISOString().slice(0, 10); });
    lineChart($('#clich'), [{ label: 'CLI', dates, values: c.cli_hist, color: C.slate, width: 2 }], { ref: 100 });
  } else $('#clich').innerHTML = '<p class="small">No OECD leading indicator for this economy.</p>';
  priceChart($('#etfch'), [c.etf, 'SPY'].filter((v, i, a) => a.indexOf(v) === i));
  const sl = [{ key: 'ticker', label: 'Ticker', fmt: r => `<b>${esc(r.ticker)}</b>` }, { key: 'name', label: 'Company' }, { key: 'score', label: 'Score', num: true, fmt: r => sc(r.score) }];
  table($('#exp'), [...sl, { key: 'share', label: 'Revenue share', num: true, fmt: r => pctu(r.share) }], exposed, { sort: 'share', href: r => '#/stock/' + r.ticker, empty: 'No company in the universe reports this country as a separate segment (or geographic data has not been collected yet).' });
  table($('#hq'), sl, hq, { sort: 'score', href: r => '#/stock/' + r.ticker, empty: 'No stocks in the universe are headquartered here.' });
}

/* ======================= 2. SECTOR RANKINGS ======================= */
async function viewSectors() {
  const d = S.d, ss = [...d.sectors].sort((a, b) => b.score - a.score);
  const ts = await hist('timeseries.json');
  $('#view').innerHTML = `<h1>${esc(ss[0].name)} leads the sectors; ${esc(ss[ss.length - 1].name)} lags</h1>
  <p class="sub">Composite = cycle fit 40%, momentum 35% (12-1m 60%, 6m 40%), trend vs 200-day average 25%. Cycle fit weights the US cycle 60% and the other 19 economies 40%. US cycle: <b>${esc(d.regime.us_phase || 'n/a')}</b>.</p>
  <section><h2>Sector heatmap</h2><p class="sub">Scores coloured around 50, returns around zero. Click a sector to drill down.</p><div id="heat"></div></section>
  <section class="sect"><h2>Score history</h2><div id="shist"></div></section>
  <section class="sect"><h2>Industries</h2><p class="sub">24 industry ETF proxies; cycle fit adds an inflation sensitivity. Click to screen the stocks mapped to an industry.</p><div id="ind"></div></section>
  <p class="small sect">${sourcesLine(['prices'])}</p>`;
  table($('#heat'), [
    { key: 'rank', label: '#', num: true, fmt: r => sc(r.rank) }, { key: 'name', label: 'Sector', fmt: r => `<b>${esc(r.name)}</b> <span class="small">${esc(r.etf)}</span>` },
    ...[['score', 'Score'], ['s_regime', 'Cycle fit'], ['s_momentum', 'Momentum'], ['s_trend', 'Trend']].map(([k, l]) => ({ key: k, label: l, num: true, fmt: r => sc(r[k]), cls: () => 'hm', style: r => heat(isNum(r[k]) ? r[k] - 50 : null, 30) })),
    { key: 'tilt', label: 'Tilt', num: true, fmt: r => (r.tilt >= 0 ? '+' : '') + f2(r.tilt), cls: () => 'hm', style: r => heat(r.tilt, 2) },
    ...[['mom_6m', '6m', 0.3], ['mom_12_1', '12-1m', 0.4], ['rel_6m', 'vs SPY 6m', 0.2], ['trend', 'vs 200d', 0.15]].map(([k, l, lim]) => ({ key: k, label: l, num: true, fmt: r => pct(r[k], 1), cls: () => 'hm', style: r => heat(r[k], lim) }))],
    d.sectors, { sort: 'score', href: r => '#/sector/' + r.code });
  if (ts && ts.dates && ts.dates.length > 1) lineChart(Object.assign($('#shist'), { className: 'fig', style: 'height:240px' }), ss.slice(0, 4).concat(ss.slice(-2)).map((s, i) => ({ label: s.code, dates: ts.dates, values: ts.sectors[s.code] || [], color: i < 4 ? [C.pos, C.slate, C.ink, C.mute][i] : C.neg })), { endLabels: true, ref: 50 });
  else $('#shist').innerHTML = `<p class="small">Archived daily scores accumulate in docs/history from the first pipeline run with Phase 3${ts?.dates?.length ? ` (1 snapshot so far: ${esc(ts.dates[0])})` : ''}. Price-based sector history is in each sector's drilldown.</p>`;
  const counts = {}; d.stocks.forEach(s => { if (s.industry_etf) counts[s.industry_etf] = (counts[s.industry_etf] || 0) + 1; });
  table($('#ind'), [
    { key: 'rank', label: '#', num: true, fmt: r => sc(r.rank) }, { key: 'name', label: 'Industry', fmt: r => `<b>${esc(r.name)}</b> <span class="small">${esc(r.etf)}</span>` },
    { key: 'sector', label: 'Sector', fmt: r => esc(SEC[r.sector]) },
    { key: 'score', label: 'Score', num: true, fmt: r => sc(r.score), cls: () => 'hm', style: r => heat(r.score - 50, 30) },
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
function screenerCols() {
  return [
    { key: 'rank', label: '#', num: true, fmt: r => sc(r.rank) },
    { key: 'ticker', label: 'Ticker', fmt: r => `<b>${esc(r.ticker)}</b>` },
    { key: 'name', label: 'Company', fmt: r => `<span class="cell" title="${esc(r.name)}">${esc(r.name)}</span>` },
    { key: 'sector', label: 'Sector', fmt: r => `<span class="cell">${esc(SEC[r.sector] || r.sector)}</span>` },
    { key: 'industry', label: 'Industry', fmt: r => `<span class="cell" title="${esc(r.industry || '')}">${esc(r.industry || '–')}</span>` },
    { key: 'country', label: 'HQ', fmt: r => `<span class="cell">${esc(r.country || '–')}</span>` },
    { key: 'score', label: 'Score', num: true, fmt: r => sc(r.score), cls: () => 'hm', style: r => heat(isNum(r.score) ? r.score - 50 : null, 25) },
    ...['momentum', 'quality', 'value', 'analyst'].map(k => ({ key: 's_' + k, label: k[0].toUpperCase() + k.slice(1, 4) + '.', title: FACT[k], num: true, fmt: r => sc(r['s_' + k]), cls: () => 'hm', style: r => heat(isNum(r['s_' + k]) ? r['s_' + k] - 50 : null, 35) })),
    { key: 'mcap', label: 'Mkt cap', num: true, fmt: r => money(r.mcap) },
    { key: 'tpe', label: 'P/E', num: true, fmt: r => mult(r.tpe) },
    { key: 'fpe', label: 'Fwd P/E', num: true, fmt: r => mult(r.fpe) },
    { key: 'roe', label: 'ROE', num: true, fmt: r => pctu(r.roe) },
    { key: 'op_margin', label: 'Op. margin', num: true, fmt: r => pctu(r.op_margin) },
    { key: 'vstatus', label: 'Verification', val: r => r.verification?.status, fmt: r => stBadge(r.verification?.status) },
    { key: 'prov', label: 'Score', val: r => r.provisional ? 1 : 0, fmt: r => r.provisional ? badge('provisional', 'b-warn') : badge('final', 'b-ok') }];
}
let SF = null;
function viewScreener(params) {
  const d = S.d;
  const fresh = { q: '', sector: '', industry: '', country: '', exposure: '', minScore: '', minMom: '', minQual: '', minVal: '', minAn: '', mcapMin: '', mcapMax: '', peMax: '', fpeMax: '', roeMin: '', omMin: '', vstatus: '', prov: '' };
  if (!SF || params.toString()) SF = { ...fresh };
  for (const [k, v] of params) if (k in SF) SF[k] = v;
  const opts = (vals, cur) => vals.map(([v, l]) => `<option value="${esc(v)}" ${v === cur ? 'selected' : ''}>${esc(l)}</option>`).join('');
  const hqs = [...new Set(d.stocks.map(s => s.country).filter(Boolean))].sort();
  const num = (id, label, ph) => `<label>${label}<input id="f-${id}" inputmode="decimal" value="${esc(SF[id])}" placeholder="${ph}"></label>`;
  $('#view').innerHTML = `<h1>Stock screener</h1><p class="sub">${d.stocks.length} stocks scored. Composite = sector cycle fit 30%, momentum 25%, quality 20%, value 15%, analyst 10%. Quality and value are compared within each sector. Inputs flagged as anomalous are excluded and the score is marked provisional.</p>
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
      return true;
    });
    $('#count').textContent = `${shown.length} of ${d.stocks.length} stocks match. Click a row for the full profile; click a heading to sort.`;
    table($('#stbl'), screenerCols(), shown, { sort: 'score', href: r => '#/stock/' + r.ticker, empty: 'No stocks match these filters.' });
  };
  $$('[id^="f-"]').forEach(el => { if (el.tagName === 'BUTTON') return; el.addEventListener(el.tagName === 'SELECT' ? 'change' : 'input', () => { SF[el.id.slice(2)] = el.value; apply(); }); });
  $('#f-reset').onclick = () => { SF = { ...fresh }; location.hash = '#/screener'; viewScreener(new URLSearchParams()); };
  $('#f-csv').onclick = () => {
    const cols = ['rank', 'ticker', 'name', 'sector', 'industry', 'country', 'score', 's_regime', 's_momentum', 's_quality', 's_value', 's_analyst', 'mcap', 'tpe', 'fpe', 'roe', 'op_margin', 'upside', 'provisional'];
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
  <h1>${esc(s.name)} <span class="small" style="font:600 18px Inter">${esc(s.ticker)}</span></h1>
  <p class="sub">${esc(SEC[s.sector] || s.sector)} · ${esc(s.industry || 'industry n/a')}${ind ? ` (proxy ${esc(ind.etf)})` : ''} · HQ ${esc(s.country || 'n/a')}</p>
  ${s.provisional ? `<div class="warnbox"><b>Provisional score.</b> ${(s.provisional_reasons || []).map(esc).join('; ')}</div>` : ''}
  <div class="kpis"><div class="kpi"><b>${sc(s.score)}</b><span>Composite score</span></div><div class="kpi"><b>#${sc(s.rank)}</b><span>of ${S.d.stocks.length} stocks</span></div>
    <div class="kpi"><b>${money(s.mcap)}</b><span>Market cap</span></div><div class="kpi"><b>${mult(s.fpe)}</b><span>Forward P/E (scored)</span></div>
    <div class="kpi"><b>${pct(s.mom_12_1)}</b><span>12-1m return</span></div><div class="kpi"><b>${stBadge(v.status)}</b><span>Verification</span></div></div>
  <section class="grid g2">
    <div><h2>Why it scores ${sc(s.score)}</h2><p class="sub">Each factor's points above or below 50, weighted by its share of the weight that had data (score ≈ 50 + sum).</p>
      <div class="scroll"><table><thead><tr><th>Factor</th><th class="r">Weight</th><th class="r">Score</th><th style="width:34%">vs average</th><th class="r">Points</th></tr></thead><tbody>
      ${contrib.map(x => `<tr><td>${esc(FACT[x.k])}</td><td class="r">${pctu(x.w)}</td><td class="r">${sc(x.s)}</td><td>${dbar(x.c, 12)}</td><td class="r">${x.c == null ? 'n/a' : (x.c >= 0 ? '+' : '') + x.c.toFixed(1)}</td></tr>`).join('')}
      <tr><td><b>Composite</b></td><td class="r">${pctu(wsum)}</td><td class="r"><b>${sc(s.score)}</b></td><td></td><td class="r">${(contrib.reduce((a, x) => a + (x.c || 0), 0) >= 0 ? '+' : '') + contrib.reduce((a, x) => a + (x.c || 0), 0).toFixed(1)}</td></tr></tbody></table></div>
      <p class="small">${esc(s.why || '')}${wsum < 1 ? ` Factors without data are dropped and the rest re-weighted (${pctu(wsum)} of weight available).` : ''} Sector cycle fit uses ${esc(SEC[s.sector])} (tilt ${f2(sec?.tilt)}, sector #${sc(sec?.rank)}).</p></div>
    <div><h2>Price and relative performance</h2><div id="pch"></div></div>
  </section>
  <section class="sect grid g3">
    <div><h2>Valuation</h2><dl class="kv"><dt>Price</dt><dd>${isNum(raw.price) ? '$' + raw.price.toFixed(2) : '–'}</dd><dt>Market cap</dt><dd>${money(raw.market_cap)}</dd><dt>Trailing P/E</dt><dd>${mult(s.tpe)}</dd><dt>Forward P/E (provider)</dt><dd>${mult(raw.forward_pe)}</dd><dt>Forward P/E (scored)</dt><dd>${mult(s.fpe)}</dd><dt>Forward EPS (estimate)</dt><dd>${isNum(raw.forward_eps) ? raw.forward_eps.toFixed(2) : '–'}</dd></dl></div>
    <div><h2>Quality</h2><dl class="kv"><dt>ROE (scored)</dt><dd>${pctu(s.roe, 1)}</dd><dt>ROE (SEC TTM)</dt><dd>${pctu(rep.roe?.sec, 1)}</dd><dt>Operating margin (scored)</dt><dd>${pctu(s.op_margin, 1)}</dd><dt>Operating margin (SEC TTM)</dt><dd>${pctu(rep.op_margin?.sec, 1)}</dd><dt>Debt / equity</dt><dd>${isNum(raw.debt_to_equity) ? raw.debt_to_equity.toFixed(0) + '%' : '–'}</dd><dt>6-month return</dt><dd>${pct(s.mom_6m)}</dd></dl></div>
    <div><h2>Analyst coverage</h2><dl class="kv"><dt>Analysts</dt><dd>${isNum(at.analyst_count) ? at.analyst_count : '–'}</dd><dt>Mean target</dt><dd>${isNum(at.target) ? '$' + at.target.toFixed(2) : '–'}</dd><dt>Implied upside</dt><dd>${pct(at.upside)}</dd><dt>Recommendation (1 = buy)</dt><dd>${f2(raw.recommendation_mean)}</dd><dt>Target used in score</dt><dd>${at.reliable ? 'yes' : 'no'}</dd><dt>Recommendation used</dt><dd>${at.recommendation_used ? 'yes' : 'no'}</dd></dl><p class="small">${esc(at.note || 'Consensus estimates cannot be verified against filings; used only with 5+ analysts.')}</p></div>
  </section>
  <section class="sect grid g2">
    <div><h2>Geographic revenue exposure</h2><p class="sub">From the latest annual report's geographic segments, mapped to the 20 economies' current macro scores</p>${exposureTable(s.geo)}
      <p class="small"><a href="#/history?t=${esc(s.ticker)}">Analyse ${esc(s.ticker)} on a past date →</a></p></div>
    <div><h2>Fundamental verification</h2><p class="sub">Provider values against recalculation or SEC Company Facts</p>
      <div class="scroll"><table><thead><tr><th>Metric</th><th>Status</th><th class="r">Provider</th><th class="r">Independent</th><th>Detail</th></tr></thead><tbody>
      ${row('Market cap', rep.market_cap, money)}${row('Shares outstanding', rep.shares_outstanding, x => (x / 1e9).toFixed(3) + 'B')}${row('ROE', rep.roe, x => pctu(x, 1))}${row('Operating margin', rep.op_margin, x => pctu(x, 1))}${row('Debt / equity', rep.debt_to_equity, x => x.toFixed(0) + '%')}${row('Forward P/E', est.forward_pe, mult)}${row('Analyst target', { ...at, provider: at.target }, x => '$' + x.toFixed(2))}
      </tbody></table></div>
      ${(v.discrepancies || []).length ? `<p class="small"><b>Discrepancies:</b> ${v.discrepancies.map(x => esc(`${x.metric}: provider ${x.provider ?? '–'} vs ${x.independent ?? '–'} (${x.source || x.note || ''})`)).join('; ')}</p>` : ''}
      ${(v.missing || []).length ? `<p class="small"><b>Missing:</b> ${v.missing.map(esc).join(', ')}</p>` : ''}
      <p class="small">SEC: ${v.sec?.eligible ? `CIK ${esc(v.sec.cik)}, ${esc(v.sec.entity || '')}, latest period ${esc(v.sec.latest_period_end || 'n/a')}${v.sec.stale_filing ? ' (stale)' : ''}` : esc(v.sec?.reason || 'not checked')}. Provider data retrieved ${esc(raw.retrieved_at || 'n/a')}.</p></div>
  </section>`;
  priceChart($('#pch'), [s.ticker, sec?.etf, 'SPY'].filter(Boolean));
}

/* ======================= 5. DATA QUALITY ======================= */
async function viewQuality() {
  const m = S.d.meta, src = m.sources || {}, ver = m.verification || {}, idx = await hist('index.json');
  const cnt = ver.summary?.metric_status_counts || {}, total = S.d.stocks.length;
  const cols = { verified: C.pos, unverified: C.mute, anomalous: C.neg, missing: probe('--warn') };
  const okSrc = Object.values(src).filter(s => s.status === 'ok').length;
  $('#view').innerHTML = `<h1>${okSrc} of ${Object.keys(src).length} sources complete; ${ver.summary?.provisional ?? 0} of ${total} stock scores provisional</h1>
  <p class="sub">Last successful pipeline update <b>${esc((m.generated || '').replace('T', ' ').replace('Z', ' UTC'))}</b>. A run that fails validation never replaces the published dataset.</p>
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
    <dl class="kv"><dt>Coverage</dt><dd>${s.valid}/${s.requested} (${s.coverage_pct ?? '–'}%)</dd><dt>Latest observation</dt><dd>${esc(s.latest_observation || s.vintage || '–')}</dd><dt>Retrieved</dt><dd>${esc((s.retrieved_at || '–').replace('T', ' ').replace('Z', ''))}</dd></dl>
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
  $('#arch').innerHTML = `<dl class="kv"><dt>Stocks with geographic revenue</dt><dd>${g.stocks_with_exposure ?? 'not collected yet'}${g.stocks_with_exposure != null ? ' of ' + total : ''}</dd><dt>Companies in filing cache</dt><dd>${g.companies_cached ?? '–'}</dd><dt>Geography retrieved</dt><dd>${esc(g.retrieved_at || '–')}</dd>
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
  <section class="sect"><h2>Macro trends</h2><div class="grid g2"><div><h3>Archived country composite scores</h3><div id="tsc"></div></div><div><h3>OECD leading indicators (revised history)</h3><div class="seg" id="cli-pick"></div><div class="fig" id="clic" style="height:240px"></div></div></div></section>`;
  const run = () => { const t = $('#h-t').value.trim().toUpperCase(), d = $('#h-d').value; if (!t || !d) return; history.replaceState(null, '', `#/history?t=${encodeURIComponent(t)}&d=${d}`); analyse(t, d, idx); };
  $('#h-go').onclick = run; $('#h-t').onkeydown = e => { if (e.key === 'Enter') run(); };
  if (ts && ts.dates?.length > 1) { const cs = [...S.d.countries].sort((a, b) => b.score - a.score); lineChart(Object.assign($('#tsc'), { className: 'fig', style: 'height:240px' }), [cs[0], cs[1], country('USA'), cs[cs.length - 1]].filter(Boolean).map((c, i) => ({ label: c.iso3, dates: ts.dates, values: ts.countries[c.iso3] || [], color: [C.pos, C.slate, C.ink, C.neg][i] })), { endLabels: true, ref: 50 }); }
  else $('#tsc').innerHTML = `<p class="small">Needs at least two archived snapshots${ts?.dates?.length ? ` (have ${ts.dates.length})` : ''}.</p>`;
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
  return mode === 'arch' ? `<p><span class="mode arch">Archived point-in-time</span> <span class="small">Snapshot published ${esc(snapDate)}: the scores and inputs below are exactly what the pipeline produced that day.</span></p>`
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

function notFound(what) { $('#view').innerHTML = `<h1>Not found</h1><p class="sub">No ${esc(what)} in the current dataset. <a href="#/overview">Back to the overview</a>.</p>`; }

/* ---------------- router ---------------- */
async function route() {
  S.obs.forEach(o => o.disconnect()); S.obs = [];
  const h = location.hash.replace(/^#\/?/, '') || 'overview';
  const [path, qs] = h.split('?'); const [sec, arg] = path.split('/'); const params = new URLSearchParams(qs || '');
  const navKey = { country: 'overview', sector: 'sectors' }[sec] || sec;
  $$('nav.sec a').forEach(a => { if (a.dataset.s === navKey) { a.setAttribute('aria-current', 'page'); a.scrollIntoView({ block: 'nearest', inline: 'nearest' }); } else a.removeAttribute('aria-current'); });
  try {
    if (sec === 'overview') viewOverview(arg);
    else if (sec === 'country') viewCountry(arg);
    else if (sec === 'sectors') await viewSectors();
    else if (sec === 'sector') viewSector(arg);
    else if (sec === 'screener') viewScreener(params);
    else if (sec === 'stock') arg ? viewStock(decodeURIComponent(arg).toUpperCase()) : viewStockIndex();
    else if (sec === 'quality') await viewQuality();
    else if (sec === 'history') await viewHistory(params);
    else notFound('section ' + sec);
  } catch (e) { console.error(e); $('#view').innerHTML = `<div class="warnbox">Could not render this view: ${esc(e.message)}</div>`; }
  if (!params.has('keep')) scrollTo(0, 0);
}

(async () => {
  try {
    colours();
    [S.d, S.world] = await Promise.all([getJSON('data.json'), getJSON('world.json')]);
    S.names = Object.fromEntries(S.d.countries.map(c => [c.iso3, c.name]));
    const m = S.d.meta;
    $('#asof').innerHTML = `${m.demo ? badge('demo data', 'b-warn') + ' ' : ''}Updated ${esc((m.generated || '').replace('T', ' ').replace('Z', ' UTC'))}`;
    addEventListener('hashchange', route);
    const re = () => { colours(); route(); };
    new MutationObserver(re).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
    matchMedia('(prefers-color-scheme: dark)').addEventListener('change', re);
    route();
  } catch (e) { $('#view').innerHTML = `<div class="warnbox">Could not load data: ${esc(e.message)}</div>`; }
})();
}
