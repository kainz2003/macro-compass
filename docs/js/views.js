/* Macro Compass Phase 7 views: Economies (all 30), Markets, Calendar, Earnings, Yahoo panels on company profiles and the
   overview market strip. Uses the shared helpers in window.MC (app.js). Data: economies.json, market/*.json,
   calendar.json, events.json. Yahoo values are labelled as such; prices are end-of-day/delayed, never "live". */
(() => {
const fmtET = (t, o) => window.MCTime.fmtET(t, o);   // display in America/Toronto; data stays UTC
const M = window.MC, { $, $$, esc, isNum, f1, f2, pct, pctu, badge, heat, table, lineChart } = M;
const reg = (name, fn) => { window.MCViews[name] = fn; dispatchEvent(new CustomEvent('mc:view-registered', { detail: name })); };
const cache = {};
const load = (u) => (cache[u] ||= M.getJSON(u, true).catch(() => null));
const num = (v, dp = 1, unit = '') => isNum(v) ? v.toFixed(dp) + unit : '–';
const fresh = iso => { if (!iso) return badge('no data', 'b-warn'); const d = (Date.now() - Date.parse(iso)) / 864e5; return d < 2 ? badge('fresh', 'b-ok') : d < 8 ? badge(Math.round(d) + 'd old', 'b-slate') : badge(Math.round(d) + 'd old', 'b-bad'); };
const src = s => `<span class="src" title="${esc(s || '')}">${esc((s || '').split(' (')[0])}</span>`;
const ST_ABBR = { estimate: 'e', forecast: 'f', 'actual (revised)': '' };
const obs = o => o ? `${num(o.value, 1)}<span class="small" title="${esc((o.period || '') + ' ' + (o.status || ''))}"> ${esc(String(o.period || '').slice(2))}${esc(ST_ABBR[o.status] ?? '')}</span>` : '–';
const sign = v => isNum(v) ? `<span class="${v > 0 ? 'up' : v < 0 ? 'dn' : 'flat'}">${pct(v, 1)}</span>` : '–';

/* ------------------------------------------------------------ Economies: all 30 in one page */
let ECO = { region: 'All', sort: 'score', metric: 'production_model.score' };
reg('economies', async () => {
  const d = await load('economies.json');
  if (!d) return void ($('#view').innerHTML = '<h1>Economies</h1><div class="warnbox">Economy data is not present in this published build; no indicators are inferred.</div>');
  const E = d.economies, regions = ['All', ...new Set(E.map(e => e.region))];
  const get = (e, path) => path.split('.').reduce((o, k) => o == null ? null : o[k], e);
  const vals = e => ({ score: e.production_model.score, gdp: e.gdp_growth?.value, cpi: e.inflation?.value, un: e.unemployment?.value, rate: e.policy_rate?.value,
    fis: e.fiscal_balance?.value, debt: e.government_debt?.value, ca: e.current_account?.value, eq1y: e.equity?.returns?.['1y'], fx1y: e.currency_vs_usd?.returns?.['1y'], cli: e.leading_indicator?.value });
  $('#view').innerHTML = `<h1>All 30 economies</h1>
    <p class="sub">${d.meta.production_scored} of ${d.meta.economies} are scored by the production macro model; the other ${d.meta.economies - d.meta.production_scored} show every available indicator and are labelled. IMF values for the current year are estimates (e) or forecasts (f), as marked. ${fresh(d.meta.generated)}</p>
    <div class="seg" id="ereg">${regions.map(r => `<button aria-pressed="${r === ECO.region}" data-r="${esc(r)}">${esc(r)}</button>`).join('')}</div>
    <div id="etab"></div>
    <div class="grid g2 sect"><div><h2>Growth versus inflation</h2><p class="sub small">IMF current-year growth relative to each economy's 10-year actual average (x) against IMF inflation (y).</p><div class="fig" id="equad" style="height:340px"></div></div>
    <div><h2>Heatmap</h2><p class="sub small">Columns coloured within the 30 economies (green = stronger / higher score; inflation and debt coloured as higher = red).</p><div id="eheat" class="scroll"></div></div></div>
    <div class="sect"><h2>Compare</h2><p class="sub small">Pick up to four economies to compare IMF growth and inflation paths (actuals, estimates and forecasts).</p><div class="seg" id="ecmp"></div><div class="grid g2"><div class="fig" id="ecg" style="height:240px"></div><div class="fig" id="eci" style="height:240px"></div></div></div>
    <p class="small sect">Sources: ${Object.entries(d.meta.sources).map(([k, v]) => `<b>${esc(k)}</b> ${esc(v)}`).join(' · ')}. Not available from free sources and therefore not shown (never estimated): core inflation, wage growth, PMI, industrial production, retail sales, non-US 10-year yields.</p>`;
  const draw = () => {
    const rows = E.filter(e => ECO.region === 'All' || e.region === ECO.region).map(e => ({ e, ...vals(e) }));
    table($('#etab'), [
      { key: 'name', label: 'Economy', fmt: r => `<span class="nw">${r.e.production_model.scored ? `<a href="#/country/${r.e.iso3}">${esc(r.e.name)}</a>` : esc(r.e.name)} <span class="small">${esc(r.e.iso3)}</span></span>`, val: r => r.e.name },
      { key: 'score', label: 'Composite', num: true, fmt: r => r.e.production_model.scored ? `<b>${M.sc(r.score)}</b> <span class="small">#${r.e.production_model.rank}</span>` : '<span class="small" title="' + esc(r.e.production_model.note) + '">not scored</span>' },
      { key: 'phase', label: 'Cycle', fmt: r => esc(r.e.production_model.phase || '–'), val: r => r.e.production_model.phase },
      { key: 'gdp', label: 'GDP %', num: true, fmt: r => obs(r.e.gdp_growth) }, { key: 'cpi', label: 'CPI %', num: true, fmt: r => obs(r.e.inflation) },
      { key: 'un', label: 'Unemp. %', num: true, fmt: r => num(r.un) }, { key: 'rate', label: 'Policy rate', num: true, fmt: r => r.e.policy_rate ? `${num(r.rate, 2)}<span class="small"> ${esc(r.e.policy_rate.period)}</span>` : '–' },
      { key: 'fis', label: 'Fiscal % GDP', num: true, fmt: r => num(r.fis) }, { key: 'debt', label: 'Debt % GDP', num: true, fmt: r => num(r.debt, 0) },
      { key: 'ca', label: 'Curr. acct %', num: true, fmt: r => num(r.ca) }, { key: 'cli', label: 'OECD CLI', num: true, fmt: r => num(r.cli) },
      { key: 'eq1y', label: 'Equity 1y', num: true, fmt: r => sign(r.eq1y), title: 'Country ETF (USD), Yahoo end-of-day' },
      { key: 'fx1y', label: 'FX vs USD 1y', num: true, fmt: r => r.e.currency === 'USD' ? '<span class="small">base</span>' : sign(r.fx1y) },
      { key: 'lat', label: 'Latest obs.', fmt: r => esc(r.e.latest_observation || '–'), val: r => r.e.latest_observation },
      { key: 'nxt', label: 'Next major release', fmt: r => r.e.next_event ? `${esc(r.e.next_event.event)}<br><span class="small">${esc(r.e.next_event.time_utc ? fmtET(r.e.next_event.time_utc) : r.e.next_event.local_time)}</span>` : '–', val: r => r.e.next_event?.time_utc },
    ], rows, { sort: ECO.sort });
  };
  draw();
  $$('#ereg button').forEach(b => b.onclick = () => { ECO.region = b.dataset.r; $$('#ereg button').forEach(x => x.setAttribute('aria-pressed', x === b)); draw(); });
  // heatmap
  const cols = [['gdp', 'GDP', 1], ['cpi', 'CPI', -1], ['un', 'Unemp.', -1], ['fis', 'Fiscal', 1], ['debt', 'Debt', -1], ['ca', 'CA', 1], ['eq1y', 'Equity 1y', 1], ['fx1y', 'FX 1y', 1]];
  const V = E.map(e => ({ e, ...vals(e) }));
  const z = (k, v, s) => { const xs = V.map(r => r[k]).filter(isNum); if (!isNum(v) || xs.length < 3) return null; const m = d3.mean(xs), sd = d3.deviation(xs) || 1; return s * (v - m) / sd; };
  $('#eheat').innerHTML = `<table class="heat"><thead><tr><th>Economy</th>${cols.map(c => `<th class="r">${c[1]}</th>`).join('')}</tr></thead><tbody>${V.map(r => `<tr><td>${esc(r.e.iso3)}</td>${cols.map(([k, , s]) => `<td class="r" style="${heat(z(k, r[k], s), 2)}">${k.endsWith('1y') ? pct(r[k], 0) : num(r[k], k === 'debt' ? 0 : 1)}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
  // quadrant
  const qp = V.filter(r => r.e.quadrant_imf);
  const el = $('#equad'); el.innerHTML = '<svg role="img" aria-label="Growth versus inflation quadrant"></svg>';
  M.watch(el, () => {
    const W = el.clientWidth, H = el.clientHeight; if (!W) return; const C = M.colours();
    const x = d3.scaleLinear().domain(d3.extent([0, ...qp.map(r => r.e.quadrant_imf.growth_vs_trend)])).nice().range([40, W - 10]);
    const y = d3.scaleLinear().domain(d3.extent([0, ...qp.map(r => r.e.quadrant_imf.inflation)])).nice().range([H - 26, 10]);
    const med = d3.median(qp, r => r.e.quadrant_imf.inflation);
    $('svg', el).innerHTML = `<line x1="${x(0)}" x2="${x(0)}" y1="10" y2="${H - 26}" stroke="${C.mute}" stroke-dasharray="3 3"/><line x1="40" x2="${W - 10}" y1="${y(med)}" y2="${y(med)}" stroke="${C.mute}" stroke-dasharray="3 3"/>
      <text x="${W - 12}" y="22" text-anchor="end">above-trend growth, higher inflation</text><text x="44" y="${H - 32}">below-trend growth, lower inflation</text>
      ${x.ticks(5).map(t => `<text x="${x(t)}" y="${H - 8}" text-anchor="middle">${t}</text>`).join('')}${y.ticks(5).map(t => `<text x="34" y="${y(t) + 4}" text-anchor="end">${t}</text>`).join('')}
      ${qp.map(r => `<g><circle cx="${x(r.e.quadrant_imf.growth_vs_trend)}" cy="${y(r.e.quadrant_imf.inflation)}" r="4" fill="${r.e.production_model.scored ? C.slate : C.mute}"><title>${esc(r.e.name)}: growth vs trend ${f1(r.e.quadrant_imf.growth_vs_trend)} pp, inflation ${f1(r.e.quadrant_imf.inflation)}%</title></circle><text x="${x(r.e.quadrant_imf.growth_vs_trend) + 6}" y="${y(r.e.quadrant_imf.inflation) + 4}">${esc(r.e.iso3)}</text></g>`).join('')}`;
  });
  // compare
  let pick = ['USA', 'CAN', 'DEU', 'JPN'];
  const cmp = () => {
    $('#ecmp').innerHTML = E.map(e => `<button aria-pressed="${pick.includes(e.iso3)}" data-i="${e.iso3}">${e.iso3}</button>`).join('');
    $$('#ecmp button').forEach(b => b.onclick = () => { const i = b.dataset.i; pick = pick.includes(i) ? pick.filter(x => x !== i) : [...pick, i].slice(-4); cmp(); });
    const C = M.colours(), cl = [C.slate, C.red, C.ink, C.mute];
    const ser = k => pick.map((i, j) => { const e = E.find(x => x.iso3 === i); const t = e.trend[k]; return { label: i, color: cl[j], dates: t.map(p => p[0] + '-07-01'), values: t.map(p => p[1]) }; });
    lineChart($('#ecg'), ser('gdp_growth'), { endLabels: true, ref: 0, yfmt: v => v + '%' }); lineChart($('#eci'), ser('inflation'), { endLabels: true, yfmt: v => v + '%' });
  };
  cmp();
});

/* ------------------------------------------------------------ Markets */
reg('markets', async () => {
  const d = await load('market/dashboard.json');
  if (!d) return void ($('#view').innerHTML = '<h1>Markets</h1><div class="warnbox">market/dashboard.json is generated by the market-data workflow.</div>');
  const ret = r => r.returns || {};
  const state = r => r.market_state === 'trading (delayed)' ? badge('trading · delayed', 'b-ok') : badge('closed', 'b-mute');
  const cols = (first) => [first, { key: 'last', label: 'Last', num: true, val: r => r.intraday_last ?? r.last,
      fmt: r => isNum(r.intraday_last) ? `${num(r.intraday_last, 2)} <span class="small" title="${esc('5-minute bar ' + r.intraday_time_utc + ', delayed; not real-time')}">${esc(fmtET(r.intraday_time_utc, { timeOnly: true }))}</span>` : num(r.last, 2) },
    { key: 'state', label: 'Status', fmt: state, val: r => r.market_state },
    { key: 'ich', label: 'Today', num: true, fmt: r => sign(r.intraday_change_pct), val: r => r.intraday_change_pct },
    { key: 'chg', label: '1d', num: true, fmt: r => sign(r.change_pct), val: r => r.change_pct, style: r => heat(r.change_pct, 0.03) },
    ...['1w', '1m', '3m', 'ytd', '1y'].map(k => ({ key: k, label: k.toUpperCase(), num: true, fmt: r => pct(ret(r)[k], 1), val: r => ret(r)[k], style: r => heat(ret(r)[k], k === '1w' ? 0.05 : 0.25) })),
    { key: 'bar', label: 'As of', fmt: r => `${esc(r.bar_date || '–')}${r.stale ? ' ' + badge('stale', 'b-warn') : ''}`, val: r => r.bar_date }];
  $('#view').innerHTML = `<h1>Markets</h1><p class="sub">Delayed Yahoo Finance prices, never real-time: "Last" is the latest delayed 5-minute bar where Yahoo has one (time shown), otherwise the last close; status is derived from the bar's age. Returns are close-to-close price returns in each instrument's currency. ${fresh(d.meta.generated)}</p>
    <div class="grid g2"><div><h2>Equity indices</h2><div id="mi"></div></div><div><h2>Benchmarks</h2><p class="sub small">ETF proxies where an index is not directly investable; each is labelled.</p><div id="mb"></div></div></div>
    <div class="grid g2 sect"><div><h2>Rates and volatility</h2><div id="mr"></div><h2 class="sect">Commodities</h2><div id="mc"></div></div><div><h2>Currencies vs USD</h2><div id="mf"></div></div></div>
    <div class="grid g2 sect"><div><h2>Sectors (US SPDR ETFs)</h2><div id="ms"></div></div><div><h2>Countries (30 country ETFs, USD)</h2><div id="mco"></div></div></div>
    <p class="small">Source: ${esc(d.meta.source)}. <button class="btn ghost" id="mkrt">Load latest quotes (real-time where available)</button> <span id="mkrtn" class="small"></span></p><div id="mkrtv"></div>`;
  $('#mkrt').onclick = async () => {
    const syms = [...new Set([...(d.benchmarks || []), ...(d.sectors || [])].map(r => r.symbol || r.etf).filter(s => s && !/[\^=]/.test(s)))];
    $('#mkrtn').textContent = 'Loading…';
    const q = await window.MCViews._liveQuotes?.(syms);
    if (!q) { $('#mkrtn').textContent = 'Quote service unavailable (owner API on the signed-in site only).'; return; }
    $('#mkrtn').textContent = q.note || '';
    $('#mkrtv').innerHTML = `<table class="tbl"><thead><tr><th>Symbol</th><th>Quote</th></tr></thead><tbody>${syms.map(s => `<tr><td>${esc(s)}</td><td>${window.MCViews._fmtQuote(q.quotes[s])}</td></tr>`).join('')}</tbody></table>`;
  };
  table($('#mi'), cols({ key: 'name', label: 'Index', fmt: r => `${esc(r.name)} <span class="small">${esc(r.symbol)}</span>` }), d.indices, { sort: 'chg' });
  table($('#mb'), cols({ key: 'name', label: 'Benchmark', fmt: r => `${esc(r.name)} <span class="small" title="${esc(r.proxy)}">${esc(r.symbol)} proxy</span>` }), d.benchmarks);
  table($('#mr'), cols({ key: 'name', label: 'Series', fmt: r => esc(r.name) }), d.rates);
  table($('#mc'), cols({ key: 'name', label: 'Commodity', fmt: r => esc(r.name) }), d.commodities);
  table($('#mf'), cols({ key: 'pair', label: 'Pair', fmt: r => esc(r.pair) }), d.fx, { sort: 'chg' });
  table($('#ms'), cols({ key: 'code', label: 'Sector', fmt: r => `<a href="#/sector/${r.code}">${esc(r.code)}</a> <span class="small">${esc(r.etf)}</span>` }), d.sectors || []);
  table($('#mco'), cols({ key: 'iso3', label: 'Economy', fmt: r => `${esc(M.names()[r.iso3] || r.iso3)} <span class="small">${esc(r.etf)}</span>` }), d.countries, { sort: '1y' });
});

/* ------------------------------------------------------------ Calendar */
let CAL = { win: 'upcoming', imp: 2, iso: 'All' };
reg('calendar', async () => {
  const d = await load('calendar.json');
  if (!d) return void ($('#view').innerHTML = '<h1>Economic calendar</h1><div class="warnbox">calendar.json is generated by the daily market-data run.</div>');
  const now = new Date().toISOString();
  const isos = ['All', ...new Set(d.events.flatMap(e => e.countries))].sort();
  $('#view').innerHTML = `<h1>Economic calendar</h1><p class="sub">All 30 economies plus the euro area. Facts (actual, consensus, prior) are as reported; the assessment is computed from them; interpretation text is rule-based model output and labelled. ${fresh(d.meta.generated)}${d.meta.fetch_ok ? '' : ' ' + badge('last fetch failed: showing stored events', 'b-warn')}</p>
    <div class="seg" id="cw">${[['upcoming', 'Upcoming'], ['recent', 'Released']].map(([k, l]) => `<button aria-pressed="${CAL.win === k}" data-k="${k}">${l}</button>`).join('')}
      <span class="small" style="margin:0 6px">Importance</span>${[[1, 'All'], [2, 'Medium+'], [3, 'High']].map(([k, l]) => `<button aria-pressed="${CAL.imp === k}" data-i="${k}">${l}</button>`).join('')}
      <select id="ciso" aria-label="Economy">${isos.map(i => `<option ${i === CAL.iso ? 'selected' : ''}>${esc(i)}</option>`).join('')}</select></div>
    <div id="ct"></div><div id="cdet"></div><p class="small">Importance: ${esc(d.meta.importance_basis)}. ${esc(d.meta.sector_mapping_basis)}.</p>`;
  const draw = () => {
    const rows = d.events.filter(e => (CAL.win === 'upcoming' ? e.time_utc >= now && !e.assessment.released : e.assessment.released) && e.importance >= CAL.imp && (CAL.iso === 'All' || e.countries.includes(CAL.iso)));
    if (CAL.win === 'recent') rows.reverse();
    table($('#ct'), [
      { key: 'time_utc', label: 'Time (ET)', fmt: r => `${esc(fmtET(r.time_utc))}${r.local_time ? `<br><span class="small">local ${esc(r.local_time)}</span>` : ''}` },
      { key: 'iso3', label: 'Economy', fmt: r => esc(r.iso3) }, { key: 'event', label: 'Event', fmt: r => `<a href="#/calendar" data-ev="${esc(r.id)}">${esc(r.event)}</a>${r.period ? ` <span class="small">${esc(r.period)}</span>` : ''}` },
      { key: 'importance', label: 'Imp.', num: true, fmt: r => '●'.repeat(r.importance) },
      { key: 'actual', label: 'Actual', num: true, fmt: r => num(r.facts.actual, 2), val: r => r.facts.actual },
      { key: 'consensus', label: 'Consensus', num: true, fmt: r => num(r.facts.consensus, 2), val: r => r.facts.consensus },
      { key: 'prior', label: 'Prior', num: true, fmt: r => num(r.facts.prior, 2), val: r => r.facts.prior },
      { key: 'surprise', label: 'Surprise', num: true, fmt: r => isNum(r.assessment.surprise) ? `${num(r.assessment.surprise, 2)} <span class="small">${esc(r.assessment.vs_consensus || '')}</span>` : '–', val: r => r.assessment.surprise },
      { key: 'src', label: 'Updated', fmt: r => `<span class="small">${esc(fmtET(r.last_updated || ''))}</span>` },
    ], rows, { sort: 'time_utc', dir: 1, limit: 80 });
    $$('#ct a[data-ev]').forEach(a => a.onclick = ev => { ev.preventDefault(); detail(d.events.find(e => e.id === a.dataset.ev)); });
  };
  const detail = e => {
    const a = e.assessment, mr = e.market_reaction;
    $('#cdet').innerHTML = `<div class="panel sect"><h2>${esc(e.event)} <span class="small">${esc(e.iso3)} · ${esc(fmtET(e.time_utc))}${e.local_time ? ` (local ${esc(e.local_time)})` : ''}</span></h2>
      <div class="grid g3"><div><h3>Facts</h3><p>Actual <b>${num(e.facts.actual, 2)}</b> · consensus ${num(e.facts.consensus, 2)} · prior ${num(e.facts.prior, 2)}</p><p class="small">Source: ${src(e.source)}</p></div>
      <div><h3>Assessment (computed)</h3><p>${a.released ? `${esc(a.vs_consensus || 'no consensus')}; ${esc(a.direction || 'no prior')} vs prior${isNum(a.surprise_z) ? `; surprise z = ${a.surprise_z}` : ''}` : 'Not yet released.'}</p>
        ${a.history?.length ? `<p class="small">Previous: ${a.history.slice(-5).map(h => `${esc(h.period || h.time_utc.slice(0, 7))} ${num(h.actual, 2)}`).join(' · ')}</p>` : ''}</div>
      <div><h3>Interpretation ${badge('model', 'b-mute')}</h3><p>${esc(e.interpretation || '–')}</p>${mr ? `<p class="small">Observed: ${esc(mr.etf)} ${pct(mr.return, 2)} on ${esc(mr.date)} (${esc(mr.note)})</p>` : ''}
        <p class="small">Commonly linked sectors: ${esc((e.affected_sectors || []).join(', ').replace('*', 'all') || '–')}</p></div></div></div>`;
  };
  draw();
  $$('#cw button[data-k]').forEach(b => b.onclick = () => { CAL.win = b.dataset.k; window.MCViews.calendar(); });
  $$('#cw button[data-i]').forEach(b => b.onclick = () => { CAL.imp = +b.dataset.i; window.MCViews.calendar(); });
  $('#ciso').onchange = ev => { CAL.iso = ev.target.value; draw(); };
});

/* ------------------------------------------------------------ Earnings */
reg('earnings', async () => {
  const [d0, yc] = await Promise.all([load('events.json'), load('market/earnings_calendar.json')]);
  const d = d0 || { meta: {}, upcoming: [], recent_filings: [], valuation_changes: [] };
  if (!d0 && !yc) return void ($('#view').innerHTML = '<h1>Earnings</h1><div class="warnbox">events.json and market/earnings_calendar.json are generated by the events-earnings and market-data workflows.</div>');
  const up = Array.isArray(d.upcoming_yahoo) ? d.upcoming_yahoo : [], sp = Array.isArray(d.surprises) ? d.surprises : [];
  $('#view').innerHTML = `<h1>Earnings</h1><p class="sub">Upcoming dates, estimates and surprises from Yahoo Finance (unverified); filings and TTM figures from SEC (official). ${fresh(d.meta.generated || yc?.meta?.generated)}</p>
    <div class="grid g2"><div><h2>Upcoming (Yahoo)</h2><div id="eu"></div></div><div><h2>Expected filings (SEC cadence estimate)</h2><div id="es"></div></div></div>
    <div class="sect"><h2>Earnings calendar, next 30 days (Yahoo, universe companies)</h2><div id="ey"></div></div>
    <div class="sect"><h2>Recent results: actual vs estimate</h2><div id="ex"></div></div>
    <div class="sect"><h2>New SEC filings</h2><div id="ef"></div></div>
    <div class="sect"><h2>Valuation changes</h2><div id="ev"></div></div>`;
  table($('#eu'), [{ key: 'date', label: 'Date' }, { key: 'ticker', label: 'Company', fmt: r => `<a href="#/stock/${esc(r.ticker)}">${esc(r.ticker)}</a> <span class="small">${esc(r.name || '')}</span>` },
    { key: 'eps_estimate', label: 'EPS est.', num: true, fmt: r => num(r.eps_estimate, 2) }, { key: 'revenue_estimate', label: 'Revenue est.', num: true, fmt: r => M.money(r.revenue_estimate) }], up, { sort: 'date', dir: 1, limit: 40 });
  table($('#ey'), [{ key: 'date', label: 'Date', fmt: r => esc(fmtET(r.date)) }, { key: 'timing', label: 'Timing', fmt: r => esc(r.timing || '') },
    { key: 'symbol', label: 'Company', fmt: r => `${esc(r.symbol)} <span class="small">${esc(r.company || '')}</span>` }, { key: 'eps_estimate', label: 'EPS est.', num: true, fmt: r => num(r.eps_estimate, 2) },
    { key: 'market_cap', label: 'Market cap', num: true, fmt: r => M.money(r.market_cap) }], yc?.items || [], { sort: 'date', dir: 1, limit: 60 });
  table($('#es'), [{ key: 'expected', label: 'Expected' }, { key: 'ticker', label: 'Company', fmt: r => `${esc(r.ticker)} <span class="small">${esc(r.name || '')}</span>` }], d.upcoming || [], { sort: 'expected', dir: 1, limit: 40 });
  table($('#ex'), [{ key: 'date', label: 'Date' }, { key: 'ticker', label: 'Company', fmt: r => `<a href="#/stock/${esc(r.ticker)}">${esc(r.ticker)}</a>` },
    { key: 'eps_actual', label: 'EPS', num: true, fmt: r => num(r.eps_actual, 2) }, { key: 'eps_estimate', label: 'EPS est.', num: true, fmt: r => num(r.eps_estimate, 2) },
    { key: 'eps_surprise_pct', label: 'EPS surprise', num: true, fmt: r => isNum(r.eps_surprise_pct) ? num(r.eps_surprise_pct, 1, '%') : '–', style: r => heat(isNum(r.eps_surprise_pct) ? r.eps_surprise_pct / 100 : null, 0.2) },
    { key: 'revenue_actual', label: 'Revenue', num: true, fmt: r => M.money(r.revenue_actual) }, { key: 'revenue_surprise_pct', label: 'Rev. surprise', num: true, fmt: r => isNum(r.revenue_surprise_pct) ? num(r.revenue_surprise_pct, 1, '%') : '–' },
    { key: 'reconciliation', label: 'vs SEC', fmt: r => badge(r.reconciliation || 'n/a', r.reconciliation === 'reconciled' ? 'b-ok' : r.reconciliation === 'mismatch' ? 'b-bad' : 'b-mute') }], sp, { sort: 'date', limit: 50 });
  table($('#ef'), [{ key: 'filed', label: 'Filed' }, { key: 'ticker', label: 'Company' }, { key: 'period_end', label: 'Period' },
    { key: 'rev', label: 'TTM revenue', num: true, fmt: r => M.money(r.ttm?.revenue?.value), val: r => r.ttm?.revenue?.value },
    { key: 'chg', label: 'vs prior filing', num: true, fmt: r => pct(r.changes_vs_previous_filing?.revenue, 1), val: r => r.changes_vs_previous_filing?.revenue },
    { key: 'v', label: 'Source', fmt: r => badge('SEC', 'b-ok') }], d.recent_filings || [], { sort: 'filed', limit: 40 });
  table($('#ev'), [{ key: 'ticker', label: 'Company' }, { key: 'prev', label: 'Previous', num: true, fmt: r => num(r.previous?.value_per_share, 2) },
    { key: 'cur', label: 'Current', num: true, fmt: r => num(r.current?.value_per_share, 2) }, { key: 'change', label: 'Change', num: true, fmt: r => sign(r.change) },
    { key: 'm', label: 'Method', fmt: r => esc(r.current?.method || '') + (r.method_changed ? ' ' + badge('method changed', 'b-warn') : '') }], d.valuation_changes || []);
});

/* ------------------------------------------------------------ company profile: Yahoo panel */
const revs = p => { const t = p.analyst?.eps_trend || [], r = p.analyst?.eps_revisions || [];
  if (!t.length && !r.length) return '<p class="small">No estimate history.</p>';
  return t.slice(0, 4).map((x, k) => `<span class="small">${esc(x.period || x.index || '')}: ${num(x.current, 2)} now vs ${num(x['30daysAgo'], 2)} 30d ago (${isNum(x.current) && isNum(x['30daysAgo']) && x['30daysAgo'] ? pct(x.current / x['30daysAgo'] - 1, 1) : '–'})${r[k] ? ` · revisions up ${r[k].upLast30days ?? '–'} / down ${r[k].downLast30days ?? '–'}` : ''}</span>`).join('<br>'); };
const fundBlock = (f, i) => { const sec = f.sector_weightings && !f.sector_weightings.unavailable ? Object.entries(f.sector_weightings).sort((a, b) => (b[1] || 0) - (a[1] || 0)).slice(0, 8) : [];
  const top = Array.isArray(f.top_holdings) ? f.top_holdings.slice(0, 10) : [];
  return `<div class="grid g3 sect"><div><h3>Fund</h3><p class="small">${esc(i.fundFamily || '')} ${esc(i.category || '')}<br>Expense ratio ${pctu(i.netExpenseRatio != null ? i.netExpenseRatio / 100 : i.annualReportExpenseRatio, 2)}
      <br>Returns: YTD ${pct(i.ytdReturn != null ? i.ytdReturn / 100 : null, 1)} · 3y avg ${pct(i.threeYearAverageReturn, 1)} · 5y avg ${pct(i.fiveYearAverageReturn, 1)}</p></div>
    <div><h3>Top holdings</h3>${top.map(h => `<span class="small">${esc(h.Symbol || h.index || '')} ${esc(h.Name || '')} ${pctu(h['Holding Percent'], 2)}</span>`).join('<br>') || '<p class="small">Not published.</p>'}</div>
    <div><h3>Sector allocation</h3>${sec.map(([k, v]) => `<div class="hbar"><span>${esc(k)}</span><i style="width:${(v || 0) * 100}%"></i><b>${pctu(v, 1)}</b></div>`).join('') || '<p class="small">Not published.</p>'}</div></div>`; };
window.MCViews._stockExtras = async (t) => {
  const p = await load(`market/profiles/${encodeURIComponent(t)}.json`);
  const host = document.createElement('section'); host.className = 'sect'; host.id = 'yahoo-panel';
  if (!p) { host.innerHTML = `<h2>Market data (Yahoo Finance)</h2><p class="small">No Yahoo profile for ${esc(t)} yet; profiles refresh daily (stalest first).</p>`; $('#view').append(host); return; }
  const i = p.info || {}, st = p.parts_status || {};
  const v = { ...(p.valuation || {}) };
  const mixed = i.currency && i.financialCurrency && i.currency !== i.financialCurrency && !v.currency_note;
  if (mixed) ['enterprise_value', 'ev_to_ebitda', 'ev_to_revenue', 'price_to_sales', 'price_to_book', 'fcf_yield', 'net_margin'].forEach(k => { v[k] = null; });
  if (v.dividend_yield === 0 && !(p.dividends || []).length) v.dividend_yield = null;      // no dividends found is not the same as zero
  const tgt = p.analyst?.analyst_price_targets, rec = (p.analyst?.recommendations_summary || [])[0] || {};
  const nextE = (p.earnings?.earnings_dates || []).filter(r => r['EPS Estimate'] != null && r['Reported EPS'] == null).map(r => r['Earnings Date'] || r.index).sort()[0];
  const kv = (l, x) => `<div class="kpi"><b>${x}</b><span>${esc(l)}</span></div>`;
  host.innerHTML = `<h2>Market data ${badge('Yahoo Finance · unverified', 'b-mute')}</h2>
    <p class="sub small">Yahoo-reported values, retrieved ${esc(fmtET(p.retrieved_at || ''))}. SEC-verified statements and the model valuation above take precedence; these never overwrite them.${mixed ? ` Statement-based ratios (EV, EV/EBITDA, P/S, P/B, FCF yield) are unavailable: the provider mixed ${esc(i.financialCurrency)} statements with a ${esc(i.currency)} market value.` : v.currency_note ? ' ' + esc(v.currency_note) + '.' : ''}</p>
    <div class="kpis">${kv('Market cap', M.money(v.market_cap))}${kv('Enterprise value', M.money(v.enterprise_value))}${kv('P/E trailing', num(v.pe_trailing, 1))}${kv('P/E forward', num(v.pe_forward, 1))}
      ${kv('PEG', num(v.peg, 2))}${kv('EV/EBITDA', num(v.ev_to_ebitda, 1))}${kv('P/S', num(v.price_to_sales, 2))}${kv('P/B', num(v.price_to_book, 2))}${kv('FCF yield', pctu(v.fcf_yield, 1))}${kv('Dividend yield', pctu(v.dividend_yield, 2))}</div>
    <div class="grid g3"><div><h3>Analysts</h3><p>${esc(i.recommendationKey || '–')} · ${num(i.numberOfAnalystOpinions, 0)} analysts<br>Target mean ${num(i.targetMeanPrice, 2)} (low ${num(i.targetLowPrice, 2)}, high ${num(i.targetHighPrice, 2)})</p>
      <p class="small">${['strongBuy', 'buy', 'hold', 'sell', 'strongSell'].map(k => `${k} ${rec[k] ?? '–'}`).join(' · ')}</p></div>
    <div><h3>Earnings</h3><p>Next: <b>${esc(nextE ? String(nextE).slice(0, 10) : '–')}</b></p>${(p.earnings?.earnings_history || []).slice(-4).map(r => `<span class="small">${esc(String(r.quarter || r.index || '').slice(0, 10))}: EPS ${num(r.epsActual, 2)} vs ${num(r.epsEstimate, 2)}</span>`).join('<br>')}</div>
    <div><h3>Ownership</h3><p class="small">Institutions ${pctu(i.heldPercentInstitutions, 1)} · insiders ${pctu(i.heldPercentInsiders, 1)}</p>${(p.holders?.institutional_holders || []).slice(0, 5).map(h => `<span class="small">${esc(h.Holder)} ${pctu(h.pctHeld, 2)}</span>`).join('<br>')}</div></div>
    <div class="grid g2 sect"><div><h3>Options ${p.options?.nearest ? `<span class="small">nearest expiry ${esc(p.options.nearest)}</span>` : ''}</h3><div id="yopt"></div></div>
      <div><h3>Dividends and corporate actions</h3><p class="small">${(p.dividends || []).slice(-6).map(([d, x]) => `${esc(d)} ${num(x, 3)}`).join(' · ') || 'No dividends in the price history'}
        ${p.dividend_growth ? `<br>Growth: 1y ${pct(p.dividend_growth.growth_1y, 1)} · 5y CAGR ${pct(p.dividend_growth.cagr_5y, 1)} <span title="${esc(p.dividend_growth.basis)}">(calendar years)</span>` : ''}
        ${i.exDividendDate ? `<br>Ex-dividend date: ${esc(new Date(i.exDividendDate * 1000).toISOString().slice(0, 10))}` : ''}
        ${(p.splits || []).length ? '<br>Splits: ' + p.splits.map(([d, x]) => `${esc(d)} ${x}:1`).join(' · ') : ''}
        ${(p.capital_gains || []).length ? '<br>Capital-gains distributions: ' + p.capital_gains.slice(-4).map(([d, x]) => `${esc(d)} ${num(x, 3)}`).join(' · ') : ''}</p></div></div>
    <div class="grid g3 sect"><div><h3>Consensus revisions</h3>${revs(p)}</div><div><h3>Analyst actions</h3>${(p.upgrades?.upgrades_downgrades || []).slice(0, 6).map(u => `<span class="small">${esc(String(u.GradeDate || u.index || '').slice(0, 10))} ${esc(u.Firm || '')}: ${esc(u.Action || '')} ${esc(u.FromGrade || '')}${u.FromGrade ? ' → ' : ''}${esc(u.ToGrade || '')}</span>`).join('<br>') || '<p class="small">None reported.</p>'}</div>
      <div><h3>Insider transactions</h3>${(p.holders?.insider_transactions || []).slice(0, 6).map(t => `<span class="small">${esc(String(t['Start Date'] || '').slice(0, 10))} ${esc(t.Insider || '')}: ${esc(t.Text || t.Transaction || '')}</span>`).join('<br>') || '<p class="small">None reported.</p>'}
        ${(p.holders?.mutualfund_holders || []).length ? `<h3 class="sect">Largest fund holders</h3>${p.holders.mutualfund_holders.slice(0, 4).map(h => `<span class="small">${esc(h.Holder)} ${pctu(h.pctHeld, 2)}${isNum(h.pctChange) ? ' (' + pct(h.pctChange, 1) + ')' : ''}</span>`).join('<br>')}` : ''}</div></div>
    ${p.fund ? fundBlock(p.fund, i) : ''}
    <div class="sect"><h3>News</h3>${(p.news || []).slice(0, 8).map(n => `<p class="small"><a href="${esc(n.url)}" target="_blank" rel="noopener noreferrer">${esc(n.title)}</a> · ${esc(n.publisher || '')} · ${esc(fmtET(n.published || ''))}</p>`).join('') || '<p class="small">No recent news.</p>'}</div>
    <p class="small">Parts: ${Object.entries(st).map(([k, s]) => `${esc(k)} ${s.ok ? (s.stale ? badge('stale', 'b-warn') : badge('ok', 'b-ok')) : badge('unavailable', 'b-mute')}`).join(' ')}</p>`;
  ($('#yhost') || $('#view')).append(host);
  const ch = [...(p.options?.calls || []).map(r => ({ ...r, side: 'call' })), ...(p.options?.puts || []).map(r => ({ ...r, side: 'put' }))];
  if (ch.length) table($('#yopt'), [{ key: 'side', label: 'Type' }, { key: 'strike', label: 'Strike', num: true, fmt: r => num(r.strike, 2) }, { key: 'bid', label: 'Bid', num: true, fmt: r => num(r.bid, 2) },
    { key: 'ask', label: 'Ask', num: true, fmt: r => num(r.ask, 2) }, { key: 'impliedVolatility', label: 'IV', num: true, fmt: r => pctu(r.impliedVolatility, 0) },
    { key: 'openInterest', label: 'OI', num: true, fmt: r => num(r.openInterest, 0) }, { key: 'volume', label: 'Vol.', num: true, fmt: r => num(r.volume, 0) }], ch, { sort: 'openInterest', limit: 12 });
  else $('#yopt').innerHTML = '<p class="small">No listed options.</p>';
};

/* ------------------------------------------------------------ overview: market strip and key events */
window.MCViews._overviewExtras = async () => {
  const [d, c] = await Promise.all([load('market/dashboard.json'), load('calendar.json')]);
  if (!d && !c) return;
  const host = document.createElement('section'); host.className = 'strip';
  const pick = ['^GSPC', '^NDX', '^GSPTSE', '^STOXX', '^N225', '^TNX', 'CL=F', 'GC=F'];
  const all = d ? [...d.indices, ...d.rates, ...d.commodities] : [];
  const now = new Date().toISOString();
  const nextEv = (c?.events || []).filter(e => e.time_utc >= now && e.importance >= 3).slice(0, 4);
  host.innerHTML = `<div class="ticker">${pick.map(s => all.find(x => x.symbol === s)).filter(Boolean).map(x => `<a href="#/markets"><b>${esc(x.name)}</b> ${num(x.last, 2)} ${sign(x.change_pct)}</a>`).join('')}</div>
    ${nextEv.length ? `<div class="small">Next high-importance releases: ${nextEv.map(e => `<a href="#/calendar">${esc(e.iso3)} ${esc(e.event)} <span class="small">${esc(e.time_utc ? fmtET(e.time_utc) : (e.local_time || ''))}</span></a>`).join(' · ')}</div>` : ''}`;
  $('#view').prepend(host);
};
})();
