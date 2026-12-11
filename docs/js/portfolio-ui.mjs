/* Personal portfolio manager (private site only). Portfolios and transactions live in D1 behind the private API
   (/api, Cloudflare Access); prices, FX, dividends, splits, profiles, calendar and news come from the market-data files.
   All accounting and analytics are pf-core.mjs (the same code the API uses for validation and the tests verify). */
import * as P from './pf-core.mjs';

const M = window.MC;
const { $, $$, esc, isNum, pct, pctu, badge, heat, table, lineChart } = M;
const SUBS = [['overview', 'Overview'], ['holdings', 'Holdings'], ['performance', 'Performance'], ['risk', 'Risk'], ['correlation', 'Correlation'],
  ['concentration', 'Concentration'], ['earnings', 'Earnings'], ['events', 'Economic events'], ['news', 'News'], ['transactions', 'Transactions']];
const SECTOR = { Technology: 'TECH', 'Communication Services': 'COMM', 'Consumer Cyclical': 'DISC', 'Consumer Defensive': 'STAP', Healthcare: 'HLTH',
  'Financial Services': 'FINL', Industrials: 'INDU', 'Basic Materials': 'MATL', Energy: 'ENRG', Utilities: 'UTIL', 'Real Estate': 'REIT' };
const COUNTRY = { 'United States': 'USA', Canada: 'CAN', Mexico: 'MEX', Brazil: 'BRA', Chile: 'CHL', 'United Kingdom': 'GBR', Germany: 'DEU', France: 'FRA',
  Italy: 'ITA', Spain: 'ESP', Netherlands: 'NLD', Belgium: 'BEL', Switzerland: 'CHE', Sweden: 'SWE', Denmark: 'DNK', Norway: 'NOR', Poland: 'POL', Turkey: 'TUR',
  Israel: 'ISR', 'Saudi Arabia': 'SAU', 'South Africa': 'ZAF', Japan: 'JPN', China: 'CHN', India: 'IND', 'South Korea': 'KOR', Taiwan: 'TWN', Australia: 'AUS',
  Indonesia: 'IDN', Singapore: 'SGP', Thailand: 'THA', Ireland: 'IRL', 'Hong Kong': 'CHN' };
const safe = s => s.replace(/[^A-Za-z0-9._-]/g, '_');
const ST = { pid: null, sub: 'overview', period: 'all', editing: null, confirm: null };
const fmt = (v, dp = 2) => isNum(v) ? v.toLocaleString(undefined, { minimumFractionDigits: dp, maximumFractionDigits: dp }) : '–';
const signed = (v, dp = 2) => isNum(v) ? `<span class="${v > 0 ? 'up' : v < 0 ? 'dn' : 'flat'}">${v > 0 ? '+' : ''}${fmt(v, dp)}</span>` : '–';
const sp = (v, dp = 1) => isNum(v) ? `<span class="${v > 0 ? 'up' : v < 0 ? 'dn' : 'flat'}">${pct(v, dp)}</span>` : '–';

async function api(path, opt = {}) {
  const r = await fetch('/api' + path, { credentials: 'same-origin', ...opt, headers: { 'content-type': 'application/json', ...(opt.headers || {}) } });
  const ct = r.headers.get('content-type') || '';
  const body = ct.includes('json') ? await r.json() : await r.text();
  if (!r.ok) { const e = new Error((body && body.error) || ('HTTP ' + r.status)); e.details = body && body.details; e.status = r.status; throw e; }
  return body;
}
const jcache = {};
const getJ = u => (jcache[u] ||= M.getJSON(u, true).catch(() => null));

/* ------------------------------------------------------------ data assembly */
async function assemble(portfolio, txns) {
  const syms = [...new Set(txns.map(t => t.symbol).filter(Boolean))];
  const bench = portfolio.benchmark || 'SPY';
  const [quotes, data] = [await getJ('market/quotes.json'), M.data()];
  const q = quotes?.quotes || {};
  const profiles = Object.fromEntries(await Promise.all(syms.map(async s => [s, await getJ(`market/profiles/${safe(s)}.json`)])));
  const prod = Object.fromEntries((data?.stocks || []).map(s => [s.ticker, s]));
  const ccyOf = s => profiles[s]?.info?.currency || q[s]?.currency || 'USD';
  const pxFiles = Object.fromEntries(await Promise.all([...syms, bench].map(async s => [s, await getJ(`market/prices/${safe(s)}.json`)])));
  const ccys = new Set([portfolio.base_currency, ...syms.map(ccyOf), ...txns.filter(t => t.currency).map(t => t.currency)].map(c => P.unitOf(c)[0]));
  const fx = {};
  await Promise.all([...ccys].filter(c => c !== 'USD').map(async c => { const f = await getJ(`market/prices/${c}USD_X.json`); if (f) fx[c] = f.bars.map(b => [b[0], b[4]]); }));
  const prices = {}, splits = {}, dividends = {}, capgains = {};
  for (const s of syms) { const f = pxFiles[s]; if (f) { prices[s] = f.bars.map(b => [b[0], b[4]]); splits[s] = f.splits || []; dividends[s] = f.dividends || []; capgains[s] = f.capital_gains || []; } }
  const meta = s => { const p = profiles[s]?.info || {}, d = prod[s] || {};
    return { name: p.longName || p.shortName || d.name || s, sector: d.sector || SECTOR[p.sector] || (p.quoteType === 'ETF' ? 'ETF' : p.sector || 'unknown'),
             industry: p.industry || d.industry || null, country: COUNTRY[p.country] || d.country || (p.quoteType === 'ETF' ? 'fund' : 'unknown'),
             assetClass: p.quoteType === 'ETF' ? 'ETF' : p.quoteType === 'MUTUALFUND' ? 'Fund' : 'Equity', currency: ccyOf(s) }; };
  const base = portfolio.base_currency;
  const L = P.ledger(txns, { splits, base, fx, ccyOf });
  const today = new Date().toISOString().slice(0, 10);
  const holdings = Object.values(L.positions).map(p => {
    const px = P.seriesAt(prices[p.symbol], today), prev = prices[p.symbol]?.length > 1 ? prices[p.symbol][prices[p.symbol].length - 2][1] : null;
    const r = P.fxToBase(fx, p.currency, base, today);
    const mv = px && r != null ? p.qty * px[0] * r : null;
    const unit = P.unitOf(p.currency)[1];
    return { ...p, ...meta(p.symbol), price: px ? px[0] : null, price_age: px ? px[1] : null, value: mv, fx: r,
             avg: p.qty ? p.cost / p.qty : null, avg_display: p.qty ? p.cost / p.qty / unit : null, price_display: px ? px[0] * unit : null,
             unrealised: mv != null && p.qty ? mv - p.costBase : null, daily: px && prev && r != null ? p.qty * (px[0] - prev) * r : null };
  });
  const open = holdings.filter(h => h.qty > 0);
  const cashBase = Object.entries(L.cash).reduce((s, [c, v]) => { const r = P.fxToBase(fx, c, base, today); return r == null ? NaN : s + v * r; }, 0);
  const total = open.reduce((s, h) => s + (h.value || 0), 0) + (isNum(cashBase) ? cashBase : 0);
  open.forEach(h => { h.weight = total ? (h.value || 0) / total : null; });
  const vs = P.valueSeries(txns, { prices, splits, fx, base, ccyOf });
  const dr = P.twrDaily(vs);
  const bpx = pxFiles[bench] ? pxFiles[bench].bars.map(b => [b[0], b[5] ?? b[4]]) : null;      // benchmark: adjusted close (total return)
  const bfx = P.unitOf(ccyOf(bench) || 'USD')[0];
  const benchBase = bpx ? bpx.map(([d, v]) => { const r = P.fxToBase(fx, bfx, base, d); return [d, r == null ? null : v * r]; }).filter(x => x[1] != null) : null;
  const br = benchBase ? P.returnsFromPrices(benchBase) : null;
  return { portfolio, txns, syms, profiles, prices, splits, dividends, capgains, fx, L, holdings, open, cash: L.cash, cashBase, total, vs, dr, br, bench, base, meta, today, missingPrices: syms.filter(s => !prices[s]) };
}

/* ------------------------------------------------------------ rendering */
async function render(arg, params) {
  const view = $('#view');
  let list;
  try { list = (await api('/portfolios')).portfolios; }
  catch (e) {
    view.innerHTML = `<h1>Portfolio</h1><div class="warnbox">${e.status === 403 ? 'Not authorised.' : 'The portfolio manager needs the private deployment (Cloudflare Pages with Cloudflare Access and the D1 database).'} <span class="small">${esc(e.message)}</span></div>
      <p class="small">Portfolio data are stored only in the private database behind Cloudflare Access; they are never written to the repository or to public files. See ARCHITECTURE.md, Setup.</p>`;
    return;
  }
  if (params?.get('p')) ST.pid = +params.get('p');
  if (params?.get('s') && SUBS.some(([k]) => k === params.get('s'))) ST.sub = params.get('s');
  if (!list.find(p => p.id === ST.pid)) ST.pid = list[0]?.id ?? null;
  const p = list.find(x => x.id === ST.pid);
  view.innerHTML = `<div class="pfbar"><h1>Portfolio</h1>
      <select id="pfsel" aria-label="Portfolio">${list.map(x => `<option value="${x.id}" ${x.id === ST.pid ? 'selected' : ''}>${esc(x.name)} (${esc(x.base_currency)})</option>`).join('')}</select>
      <button class="btn ghost" id="pfnew">New portfolio</button>${p ? '<button class="btn ghost" id="pfset">Settings</button><button class="btn ghost" id="pfref" title="Request a market-data refresh">Refresh prices</button>' : ''}</div>
    <div id="pfform"></div>
    ${p ? `<nav class="subnav inner" aria-label="Portfolio sections">${SUBS.map(([k, l]) => `<a href="#/portfolio?p=${p.id}&s=${k}" ${k === ST.sub ? 'aria-current="page"' : ''}>${l}</a>`).join('')}</nav><div id="pfbody"><p id="loading">Calculating…</p></div>`
        : '<div class="note">Create your first portfolio to start. You can import existing holdings from a CSV (opening positions) in Transactions.</div>'}`;
  $('#pfsel') && ($('#pfsel').onchange = e => { location.hash = `#/portfolio?p=${e.target.value}&s=${ST.sub}`; });
  $('#pfnew').onclick = () => settingsForm(null);
  if (!p) return;
  $('#pfset').onclick = () => settingsForm(p);
  $('#pfref').onclick = async () => { try { const r = await api('/refresh', { method: 'POST' }); flash(r.note, 'note'); } catch (e) { flash(e.message, 'warnbox'); } };
  const txns = (await api(`/portfolios/${p.id}/transactions`)).transactions;
  const A = await assemble(p, txns);
  const body = $('#pfbody');
  body.innerHTML = '';
  if (A.missingPrices.length) body.insertAdjacentHTML('beforeend', `<div class="warnbox">No price history yet for ${A.missingPrices.map(esc).join(', ')}: these holdings are excluded from values and performance until the next market-data run (or use Refresh prices).</div>`);
  if (A.L.errors.length) body.insertAdjacentHTML('beforeend', `<div class="warnbox">${A.L.errors.map(e => esc(e.error)).join('<br>')}</div>`);
  await ({ overview, holdings, performance, risk: riskView, correlation, concentration: concView, earnings, events, news, transactions }[ST.sub])(body, A);
}
function flash(msg, cls) { const f = $('#pfform'); f.innerHTML = `<div class="${cls}">${esc(msg)}</div>`; setTimeout(() => { if (f.firstChild?.textContent === msg) f.innerHTML = ''; }, 6000); }

function settingsForm(p) {
  const f = $('#pfform');
  f.innerHTML = `<form class="panel form" id="psf"><h3>${p ? 'Portfolio settings' : 'New portfolio'}</h3>
    <label>Name <input name="name" required maxlength="80" value="${esc(p?.name || '')}"></label>
    <label>Base currency <input name="base_currency" required pattern="[A-Za-z]{3}" maxlength="3" value="${esc(p?.base_currency || 'CAD')}"></label>
    <label>Benchmark <select name="benchmark">${['SPY', 'QQQ', 'URTH', 'EXSA.DE', 'XIC.TO', 'ACWI', 'EFA', 'EEM', 'VGK'].map(b => `<option ${b === (p?.benchmark || 'SPY') ? 'selected' : ''}>${b}</option>`).join('')}<option value="custom">other…</option></select></label>
    <label>Risk-free rate (annual, %) <input name="risk_free" type="number" step="0.01" value="${((p?.risk_free ?? 0.03) * 100).toFixed(2)}"></label>
    <div class="row"><button class="btn">${p ? 'Save' : 'Create'}</button><button type="button" class="btn ghost" id="pfx">Cancel</button>${p ? `<button type="button" class="btn ghost danger" id="pfdel">${ST.confirm === 'p' + p.id ? 'Confirm delete' : 'Delete portfolio'}</button>` : ''}</div><div id="pserr"></div></form>`;
  $('#pfx').onclick = () => { f.innerHTML = ''; };
  const fm = $('#psf');
  fm.benchmark.onchange = e => { if (e.target.value === 'custom') { const o = document.createElement('input'); o.name = 'benchmark_custom'; o.placeholder = 'Yahoo symbol, e.g. ^GSPTSE'; e.target.after(o); } };
  fm.onsubmit = async ev => {
    ev.preventDefault();
    const d = Object.fromEntries(new FormData(fm));
    const b = { name: d.name, base_currency: d.base_currency.toUpperCase(), benchmark: d.benchmark === 'custom' ? (d.benchmark_custom || 'SPY') : d.benchmark, risk_free: Number(d.risk_free) / 100 };
    try { const r = p ? await api(`/portfolios/${p.id}`, { method: 'PATCH', body: JSON.stringify(b) }) : await api('/portfolios', { method: 'POST', body: JSON.stringify(b) });
          location.hash = `#/portfolio?p=${r.portfolio.id}&s=${ST.sub}`; window.MCViews.portfolio(null, new URLSearchParams(`p=${r.portfolio.id}`)); }
    catch (e) { $('#pserr').innerHTML = `<div class="warnbox">${esc(e.message)}</div>`; }
  };
  if (p) $('#pfdel').onclick = async () => {
    if (ST.confirm !== 'p' + p.id) { ST.confirm = 'p' + p.id; $('#pfdel').textContent = 'Confirm delete'; return; }
    await api(`/portfolios/${p.id}`, { method: 'DELETE' }); ST.confirm = null; ST.pid = null; window.MCViews.portfolio();
  };
}

const kpi = (label, val, note = '') => `<div class="kpi"><b>${val}</b><span>${esc(label)}${note ? ' <span class="small">' + note + '</span>' : ''}</span></div>`;
const money = (A, v) => isNum(v) ? fmt(v, 0) + ' ' + esc(A.base) : '–';

async function overview(el, A) {
  const pr = P.periodReturns(A.dr), R = P.risk(A.dr, A.br, { rf: A.portfolio.risk_free });
  const bpr = A.br ? P.periodReturns({ dates: A.br.dates.filter(d => d >= (A.dr.dates[0] || '9999')), returns: A.br.returns.filter((_, i) => A.br.dates[i] >= (A.dr.dates[0] || '9999')) }) : {};
  const daily = A.open.reduce((s, h) => s + (h.daily || 0), 0);
  const ins = R.insufficient ? `<span title="${esc(R.insufficient)}">n/a</span>` : null;
  el.insertAdjacentHTML('beforeend', `<div class="kpis">${kpi('Total value', money(A, A.total))}${kpi('Daily P&L', signed(daily, 0))}${kpi('Total return (TWR)', sp(pr.inception))}
    ${kpi('Annualised', pr.annualised == null ? '<span title="shown after one year of history">n/a</span>' : sp(pr.annualised))}${kpi('vs ' + A.bench, isNum(pr.inception) && isNum(bpr.inception) ? sp(pr.inception - bpr.inception) : '–', 'since inception')}
    ${kpi('Volatility', ins || pctu(R.volatility, 1))}${kpi('Sharpe', ins || fmt(R.sharpe))}${kpi('Sortino', ins || fmt(R.sortino))}${kpi('Information ratio', ins || fmt(R.information_ratio))}
    ${kpi('Max drawdown', ins || pct(R.max_drawdown, 1))}${kpi('Cash', money(A, A.cashBase), A.total ? pctu(A.cashBase / A.total, 1) : '')}</div>
    <div class="grid g21"><div><h2>Value and benchmark</h2><div class="fig" id="ovc" style="height:260px"></div></div><div><h2>Largest holdings</h2><div id="ovh"></div></div></div>
    <div class="grid g3 sect"><div><h2>Sectors</h2><div id="ovs"></div></div><div><h2>Countries</h2><div id="ovg"></div></div><div><h2>Correlation</h2><div id="ovr"></div></div></div>
    <div class="grid g3 sect"><div><h2>Upcoming earnings</h2><div id="ove"></div></div><div><h2>Macro events</h2><div id="ovm"></div></div><div><h2>News</h2><div id="ovn"></div></div></div>`);
  growth($('#ovc'), A);
  table($('#ovh'), [{ key: 'symbol', label: 'Holding', fmt: h => `<a href="#/stock/${esc(h.symbol)}">${esc(h.symbol)}</a>` }, { key: 'weight', label: 'Weight', num: true, fmt: h => pctu(h.weight, 1) }, { key: 'unrealised', label: 'Unrealised', num: true, fmt: h => signed(h.unrealised, 0) }], A.open, { sort: 'weight', limit: 8 });
  const C = P.concentration(A.open.map(h => ({ ...h, value: h.value || 0 })));
  const bars = (o) => Object.entries(o || {}).sort((a, b) => b[1] - a[1]).slice(0, 8).map(([k, v]) => `<div class="hbar"><span>${esc(k)}</span><i style="width:${v * 100}%"></i><b>${pctu(v, 1)}</b></div>`).join('');
  if (C) { $('#ovs').innerHTML = bars(C.by_sector); $('#ovg').innerHTML = bars(C.by_country); }
  miniCorr($('#ovr'), A);
  const E = earningsRows(A, 30);
  $('#ove').innerHTML = E.rows.length ? E.rows.slice(0, 6).map(r => `<p class="small"><b>${esc(r.symbol)}</b> ${esc(r.date)} · ${r.days} days · ${pctu(r.weight, 1)} of value</p>`).join('') + `<p class="small">${pctu(E.exposed_weight, 0)} of the portfolio reports within 30 days.</p>` : '<p class="small">No holdings report within 30 days.</p>';
  const ev = await relevantEvents(A);
  $('#ovm').innerHTML = ev.slice(0, 5).map(e => `<p class="small"><b>${esc(e.iso3)}</b> ${esc(e.event)} · ${esc(e.local_time || '')} · exposure ${pctu(e.exposure, 0)}</p>`).join('') || '<p class="small">No upcoming events linked to your exposures.</p>';
  const nw = await rankedNews(A);
  $('#ovn').innerHTML = nw.slice(0, 5).map(n => `<p class="small"><a href="${esc(n.url)}" target="_blank" rel="noopener noreferrer">${esc(n.title)}</a> · ${esc(n.publisher || '')}</p>`).join('') || '<p class="small">No recent news for your holdings.</p>';
}

function growth(el, A, from) {
  const d = A.dr.dates, r = A.dr.returns;
  const idx = []; let g = 100; d.forEach((x, i) => { g *= 1 + r[i]; idx.push(g); });
  const keep = i => !from || d[i] >= from;
  const ser = [{ label: 'Portfolio', dates: d.filter((_, i) => keep(i)), values: idx.filter((_, i) => keep(i)), width: 2 }];
  if (A.br) {
    const m = new Map(A.br.dates.map((x, i) => [x, A.br.returns[i]])); let b = 100; const bv = d.map(x => (b *= 1 + (m.get(x) || 0)));
    ser.push({ label: A.bench, dates: d.filter((_, i) => keep(i)), values: bv.filter((_, i) => keep(i)), color: M.colours().mute, dash: true });
  }
  if (!d.length) { el.innerHTML = '<p class="small">Performance appears once the portfolio has at least two priced days.</p>'; return; }
  lineChart(el, ser, { endLabels: true, ref: 100, yfmt: v => v.toFixed(0) });
}

function holdings(el, A) {
  const sugg = dividendSuggestions(A);
  el.insertAdjacentHTML('beforeend', `<h2>Holdings</h2><div id="hh"></div><p class="small">Average cost includes purchase fees (adjusted cost base). Values in ${esc(A.base)}; prices are end-of-day or delayed. Realised P&L and dividends include closed positions.</p>
    ${sugg.length ? `<div class="sect"><h3>Distributions paid on your holdings but not recorded</h3><p class="small">Dividends and fund capital-gains distributions from Yahoo's history × shares held on the ex-date (gross, before withholding tax). Record them to include them in cash and returns.</p><div id="hds"></div></div>` : ''}`);
  table($('#hh'), [
    { key: 'symbol', label: 'Ticker', fmt: h => `<a href="#/stock/${esc(h.symbol)}">${esc(h.symbol)}</a>` }, { key: 'name', label: 'Name' },
    { key: 'qty', label: 'Quantity', num: true, fmt: h => fmt(h.qty, h.qty % 1 ? 4 : 0) }, { key: 'avg_display', label: 'Avg cost', num: true, fmt: h => fmt(h.avg_display) },
    { key: 'price_display', label: 'Price', num: true, fmt: h => `${fmt(h.price_display)}${h.price_age > 5 ? ' ' + badge(h.price_age + 'd old', 'b-warn') : ''}` },
    { key: 'value', label: 'Market value', num: true, fmt: h => fmt(h.value, 0) }, { key: 'costBase', label: 'Cost basis', num: true, fmt: h => fmt(h.costBase, 0) },
    { key: 'unrealised', label: 'Unrealised', num: true, fmt: h => signed(h.unrealised, 0) }, { key: 'realisedBase', label: 'Realised', num: true, fmt: h => signed(h.realisedBase, 0) },
    { key: 'daily', label: 'Daily P&L', num: true, fmt: h => signed(h.daily, 0) },
    { key: 'tr', label: 'Total return', num: true, val: h => h.costBase ? ((h.value || 0) + h.realisedBase + h.dividendsBase - h.costBase) / h.costBase : null,
      fmt: h => h.costBase ? sp(((h.value || 0) + h.realisedBase + h.dividendsBase - h.costBase) / h.costBase) : '–', title: 'on remaining cost; includes realised P&L and dividends' },
    { key: 'weight', label: 'Weight', num: true, fmt: h => pctu(h.weight, 1) }, { key: 'dividendsBase', label: 'Dividends', num: true, fmt: h => fmt(h.dividendsBase, 0) },
    { key: 'currency', label: 'Ccy' }], A.holdings.filter(h => h.qty > 0 || h.realised || h.dividends), { sort: 'value' });
  if (sugg.length) {
    table($('#hds'), [{ key: 'symbol', label: 'Ticker' }, { key: 'kind', label: 'Distribution' }, { key: 'date', label: 'Ex-date' }, { key: 'per', label: 'Per share', num: true, fmt: r => fmt(r.per, 4) },
      { key: 'shares', label: 'Shares', num: true, fmt: r => fmt(r.shares, 2) }, { key: 'amount', label: 'Amount', num: true, fmt: r => `${fmt(r.amount)} ${esc(r.currency)}` },
      { key: 'rec', label: '', fmt: (r, i) => `<button class="chip" data-dv="${i}">Record</button>` }], sugg, { sort: 'date' });
    $$('#hds [data-dv]').forEach(b => b.onclick = async () => { const r = sugg[+b.dataset.dv];
      try { await api(`/portfolios/${A.portfolio.id}/transactions`, { method: 'POST', body: JSON.stringify({ date: r.date, type: 'dividend', symbol: r.symbol, amount: +r.amount.toFixed(4), currency: r.currency, note: `recorded from Yahoo ${r.kind} history` }) });
            window.MCViews.portfolio(); } catch (e) { flash(e.message, 'warnbox'); } });
  }
}
function dividendSuggestions(A) {
  const rec = new Set(A.txns.filter(t => t.type === 'dividend').map(t => t.symbol + '|' + t.date));
  const out = [];
  const dist = s => [...(A.dividends[s] || []).map(x => [...x, 'dividend']), ...(A.capgains[s] || []).map(x => [...x, 'capital gains distribution'])];
  for (const s of A.syms) for (const [d, per, kind] of dist(s)) {
    const L = P.ledger(A.txns.filter(t => t.date < d), { splits: A.splits }); const p = L.positions[s];
    if (!p || p.qty <= 0 || [...rec].some(k => k.startsWith(s + '|') && Math.abs(Date.parse(k.split('|')[1]) - Date.parse(d)) < 45 * 864e5)) continue;
    const shares = p.qty / P.splitFactor(A.splits[s], d);                   // dividend history is per share at the time
    const unit = P.unitOf(A.meta(s).currency);
    out.push({ symbol: s, date: d, kind, per: per * unit[1], shares, amount: per * shares * unit[1], currency: unit[0] });   // minor units (GBp) converted to major
  }
  return out.slice(-40);
}

function periodSeg(id) {
  return `<div class="seg" id="${id}">${[['1y', '1Y'], ['3y', '3Y'], ['5y', '5Y'], ['all', 'All']].map(([k, l]) => `<button aria-pressed="${ST.period === k}" data-p="${k}">${l}</button>`).join('')}</div>`;
}
const fromOf = (A, k) => k === 'all' ? null : new Date(Date.parse(A.today) - { '1y': 365, '3y': 1095, '5y': 1826 }[k] * 864e5).toISOString().slice(0, 10);
const cut = (s, from) => !from ? s : { dates: s.dates.filter(d => d >= from), returns: s.returns.filter((_, i) => s.dates[i] >= from) };

function performance(el, A) {
  const pr = P.periodReturns(A.dr), mw = P.mwr(A.vs);
  const b = A.br ? P.periodReturns(cut(A.br, A.dr.dates[0])) : {};
  const realised = A.holdings.reduce((s, h) => s + (h.realisedBase || 0), 0), unreal = A.open.reduce((s, h) => s + (h.unrealised || 0), 0), divs = A.holdings.reduce((s, h) => s + (h.dividendsBase || 0), 0);
  el.insertAdjacentHTML('beforeend', `<h2>Performance</h2>${periodSeg('pp')}
    <div class="kpis">${kpi('Time-weighted (since inception)', sp(pr.inception))}${kpi('Money-weighted (IRR, annualised)', mw?.annualisable ? sp(mw.irr) : `<span title="shown after one year (${mw ? mw.days : 0} days so far)">n/a</span>`)}
      ${kpi('Realised P&L', signed(realised, 0))}${kpi('Unrealised P&L', signed(unreal, 0))}${kpi('Dividend income', fmt(divs, 0))}</div>
    <div class="scroll"><table><thead><tr><th>Period</th>${['1d', '1w', '1m', '3m', 'ytd', '1y', '3y', '5y', 'inception', 'annualised'].map(k => `<th class="r">${k.toUpperCase()}</th>`).join('')}</tr></thead>
    <tbody><tr><td>Portfolio (TWR)</td>${['1d', '1w', '1m', '3m', 'ytd', '1y', '3y', '5y', 'inception', 'annualised'].map(k => `<td class="r">${pr[k] == null ? '–' : sp(pr[k])}</td>`).join('')}</tr>
    <tr><td>${esc(A.bench)} (total return, ${esc(A.base)})</td>${['1d', '1w', '1m', '3m', 'ytd', '1y', '3y', '5y', 'inception', 'annualised'].map(k => `<td class="r">${b[k] == null ? '–' : sp(b[k])}</td>`).join('')}</tr>
    <tr><td>Excess</td>${['1d', '1w', '1m', '3m', 'ytd', '1y', '3y', '5y', 'inception', 'annualised'].map(k => `<td class="r">${pr[k] == null || b[k] == null ? '–' : sp(pr[k] - b[k])}</td>`).join('')}</tr></tbody></table></div>
    <div class="grid g2 sect"><div><h3>Cumulative vs ${esc(A.bench)}</h3><div class="fig" id="pc" style="height:260px"></div></div><div><h3>Rolling 3-month return vs benchmark</h3><div class="fig" id="prr" style="height:260px"></div></div></div>
    <p class="small">Time-weighted return chains daily returns with deposits, withdrawals and transfers treated as end-of-day flows, so cash flows do not count as performance. Money-weighted return is the annualised IRR of your actual flows. Periods longer than the portfolio's history show –. Benchmark: ${esc(A.bench)} adjusted close (dividends reinvested), converted to ${esc(A.base)}.</p>`);
  const from = fromOf(A, ST.period);
  growth($('#pc'), A, from);
  const roll = (s) => { const d = [], v = []; for (let i = 63; i <= s.returns.length; i++) { d.push(s.dates[i - 1]); v.push(P.compound(s.returns.slice(i - 63, i))); } return { dates: d, values: v }; };
  const rp = roll(cut(A.dr, from)), rb = A.br ? roll(cut(A.br, from || A.dr.dates[0])) : null;
  lineChart($('#prr'), [{ label: 'Portfolio', ...rp }, ...(rb ? [{ label: A.bench, ...rb, color: M.colours().mute, dash: true }] : [])], { endLabels: true, ref: 0, yfmt: v => (v * 100).toFixed(0) + '%' });
  $$('#pp button').forEach(x => x.onclick = () => { ST.period = x.dataset.p; window.MCViews.portfolio(); });
}

function riskView(el, A) {
  const from = fromOf(A, ST.period), pr = cut(A.dr, from), R = P.risk(pr, A.br, { rf: A.portfolio.risk_free });
  const row = (l, v, m) => `<tr><td>${esc(l)}</td><td class="r">${v}</td><td class="small">${esc(m)}</td></tr>`;
  el.insertAdjacentHTML('beforeend', `<h2>Risk</h2>${periodSeg('rp')}
    ${R.insufficient ? `<div class="warnbox">Ratios are not shown: ${esc(R.insufficient)}. Short histories produce misleading ratios.</div>` : ''}
    <p class="small">Observation period ${esc(R.period ? R.period.join(' to ') : '–')} · ${R.observations} daily returns · risk-free ${pctu(R.risk_free_annual, 2)} a year (portfolio setting) · benchmark ${esc(A.bench)} (${R.benchmark_observations || 0} overlapping days). ${esc(R.method)}.</p>
    ${R.insufficient ? '' : `<div class="scroll"><table><thead><tr><th>Metric</th><th class="r">Value</th><th>Definition</th></tr></thead><tbody>
      ${row('Annualised return', pct(R.annualised_return, 1), 'compound daily TWR, annualised over the observation period')}
      ${row('Volatility', pctu(R.volatility, 1), 'standard deviation of daily returns × √252')}${row('Downside deviation', pctu(R.downside_deviation, 1), 'root-mean-square of returns below the risk-free rate × √252')}
      ${row('Sharpe ratio', fmt(R.sharpe), '(mean daily excess return / sd) × √252')}${row('Sortino ratio', fmt(R.sortino), 'mean daily excess return / downside deviation × √252')}
      ${row('Calmar ratio', fmt(R.calmar), 'annualised return / |maximum drawdown|')}${row('Maximum drawdown', pct(R.max_drawdown, 1), 'largest peak-to-trough fall of the TWR index')}
      ${row('Current drawdown', pct(R.current_drawdown, 1), `${R.current_drawdown_days} trading days below the peak`)}${row('Longest drawdown', (R.longest_drawdown_days ?? '–') + ' days', 'trading days from a peak to recovery')}
      ${row('Recovery period', R.recovery_days == null ? 'not recovered' : R.recovery_days + ' days', 'trading days from the maximum-drawdown trough back to the prior peak')}
      ${row('VaR 95% (1 day)', pctu(R.var_95, 2), 'historical: 5th-percentile daily loss')}${row('CVaR / expected shortfall 95%', pctu(R.cvar_95, 2), 'average of the worst 5% daily returns')}
      ${R.beta != null ? row('Beta', fmt(R.beta), 'cov(portfolio, benchmark) / var(benchmark)') + row('Alpha (Jensen, annualised)', pct(R.alpha, 2), 'mean excess return − beta × benchmark excess return, × 252') +
        row('R-squared', fmt(R.r_squared), 'squared correlation with the benchmark') + row('Tracking error', pctu(R.tracking_error, 1), 'sd of daily active return × √252') +
        row('Information ratio', fmt(R.information_ratio), 'mean daily active return / sd × √252') + row('Treynor ratio', fmt(R.treynor), 'annualised excess return / beta') + row('Active return', pct(R.active_return, 2), 'mean daily (portfolio − benchmark) × 252')
        : row('Benchmark metrics', 'n/a', R.benchmark_insufficient || 'no benchmark prices')}</tbody></table></div>
      <div class="grid g2 sect"><div><h3>Drawdown</h3><div class="fig" id="rdd" style="height:220px"></div></div><div><h3>Rolling 63-day Sharpe, Sortino and beta</h3><div class="fig" id="rro" style="height:220px"></div></div></div>`}`);
  $$('#rp button').forEach(x => x.onclick = () => { ST.period = x.dataset.p; window.MCViews.portfolio(); });
  if (R.insufficient) return;
  let g = 1, peak = 1; const dd = pr.returns.map(x => { g *= 1 + x; peak = Math.max(peak, g); return g / peak - 1; });
  lineChart($('#rdd'), [{ label: 'Drawdown', dates: pr.dates, values: dd, color: M.colours().neg }], { yfmt: v => (v * 100).toFixed(0) + '%', ref: 0 });
  const ro = P.rolling(pr, A.br, 63, { rf: A.portfolio.risk_free }), C = M.colours();
  lineChart($('#rro'), [{ label: 'Sharpe', dates: ro.map(r => r.date), values: ro.map(r => r.sharpe) }, { label: 'Sortino', dates: ro.map(r => r.date), values: ro.map(r => r.sortino), color: C.red },
    { label: 'Beta', dates: ro.map(r => r.date), values: ro.map(r => r.beta), color: C.ink, dash: true }], { endLabels: true, ref: 0 });
}

function corrData(A, from) {
  const rets = {};
  for (const h of A.open) if (A.prices[h.symbol]) rets[h.symbol] = cut(P.returnsFromPrices(A.prices[h.symbol]), from);
  return rets;
}
function heatmap(el, cm) {
  const n = cm.symbols.length;
  if (n < 2) { el.innerHTML = '<p class="small">Correlations need at least two priced holdings.</p>'; return; }
  el.innerHTML = `<div class="scroll"><table class="heat corr"><thead><tr><th></th>${cm.symbols.map(s => `<th class="r">${esc(s)}</th>`).join('')}</tr></thead><tbody>${cm.symbols.map((a, i) => `<tr><th>${esc(a)}</th>${cm.matrix[i].map((v, j) => `<td class="r" style="${i === j ? '' : heat(v, 1)}" title="${esc(a)} / ${esc(cm.symbols[j])}">${v == null ? '–' : v.toFixed(2)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
}
function miniCorr(el, A) { heatmap(el, P.correlationMatrix(corrData(A, fromOf(A, '1y')))); }

function correlation(el, A) {
  const from = fromOf(A, ST.period), rets = corrData(A, from), cm = P.correlationMatrix(rets);
  const w = Object.fromEntries(A.open.map(h => [h.symbol, h.weight || 0]));
  const toPf = {}, toB = {};
  for (const s of Object.keys(rets)) { const a = P.align(rets[s], cut(A.dr, from)); toPf[s] = a.x.length >= 20 ? P.pearson(a.x, a.y) : null;
    if (A.br) { const b = P.align(rets[s], cut(A.br, from)); toB[s] = b.x.length >= 20 ? P.pearson(b.x, b.y) : null; } }
  const ins = P.correlationInsights(cm, w, toPf);
  // sector and country correlation: correlate value-weighted group return series
  const group = key => { const g = {}; for (const h of A.open) { const r = rets[h.symbol]; if (!r) continue; const k = h[key] || 'unknown';
      (g[k] ||= {}); r.dates.forEach((d, i) => { const o = (g[k][d] ||= [0, 0]); o[0] += (h.weight || 0) * r.returns[i]; o[1] += h.weight || 0; }); }
    return Object.fromEntries(Object.entries(g).map(([k, m]) => { const ds = Object.keys(m).sort(); return [k, { dates: ds, returns: ds.map(d => m[d][1] ? m[d][0] / m[d][1] : 0) }]; })); };
  const stress = A.br ? (() => { const b = cut(A.br, from), worst = b.dates.filter((_, i) => b.returns[i] < -0.015); return worst.length >= 20 ? worst[0] : null; })() : null;
  el.insertAdjacentHTML('beforeend', `<h2>Correlation</h2>${periodSeg('cp')}<p class="small">Pearson correlation of daily returns over ${ST.period === 'all' ? 'the full history' : 'the last ' + ST.period.toUpperCase()}; pairs need 20 overlapping days.</p>
    <div class="grid g21"><div><div id="cm"></div></div><div><h3>Highly correlated (≥ 0.8)</h3><div id="chi"></div><h3 class="sect">Diversifiers (correlation to portfolio &lt; 0.3)</h3><div id="cdv"></div>
    <p class="small">Correlated cluster weight: <b>${pctu(ins.correlated_cluster_weight, 0)}</b> of the portfolio sits in holdings that move together (hidden concentration).</p></div></div>
    <div class="grid g2 sect"><div><h3>Correlation to portfolio and to ${esc(A.bench)}</h3><div id="cpb"></div></div><div><h3>Rolling 63-day correlation</h3><div class="seg" id="crs"></div><div class="fig" id="crc" style="height:220px"></div></div></div>
    <div class="grid g2 sect"><div><h3>Sector correlation</h3><div id="csec"></div></div><div><h3>Country correlation</h3><div id="ccty"></div></div></div>
    ${stress ? `<div class="sect"><h3>Stress days (${esc(A.bench)} down more than 1.5%)</h3><div id="cst"></div></div>` : '<p class="small sect">Stress-period correlation appears once the window has at least 20 benchmark down-days of more than 1.5%.</p>'}`);
  heatmap($('#cm'), cm);
  $('#chi').innerHTML = ins.highly_correlated.slice(0, 8).map(p => `<p class="small">${esc(p.a)} / ${esc(p.b)}: <b>${p.corr.toFixed(2)}</b> · combined ${pctu(p.combined_weight, 1)}</p>`).join('') || '<p class="small">None.</p>';
  $('#cdv').innerHTML = ins.diversifiers.map(d => `<p class="small">${esc(d.symbol)}: ${d.corr_to_portfolio.toFixed(2)}</p>`).join('') || '<p class="small">None.</p>';
  table($('#cpb'), [{ key: 's', label: 'Holding' }, { key: 'p', label: 'To portfolio', num: true, fmt: r => r.p == null ? '–' : r.p.toFixed(2) }, { key: 'b', label: 'To benchmark', num: true, fmt: r => r.b == null ? '–' : r.b.toFixed(2) }],
    Object.keys(rets).map(s => ({ s, p: toPf[s], b: toB[s] })), { sort: 'p' });
  heatmap($('#csec'), P.correlationMatrix(group('sector'))); heatmap($('#ccty'), P.correlationMatrix(group('country')));
  if (stress) { const bd = new Set(cut(A.br, from).dates.filter((_, i) => cut(A.br, from).returns[i] < -0.015));
    heatmap($('#cst'), P.correlationMatrix(Object.fromEntries(Object.entries(rets).map(([s, r]) => [s, { dates: r.dates.filter(d => bd.has(d)), returns: r.returns.filter((_, i) => bd.has(r.dates[i])) }])), { minObs: 15 })); }
  const syms = Object.keys(rets); let pair = syms.slice(0, 2);
  const drawRoll = () => { $('#crs').innerHTML = syms.map(s => `<button aria-pressed="${pair.includes(s)}" data-s="${esc(s)}">${esc(s)}</button>`).join('');
    $$('#crs button').forEach(b => b.onclick = () => { pair = [...pair.filter(x => x !== b.dataset.s), b.dataset.s].slice(-2); drawRoll(); });
    if (pair.length < 2) return; const a = P.align(rets[pair[0]], rets[pair[1]]); const d = [], v = [];
    for (let i = 63; i <= a.x.length; i++) { d.push(a.dates[i - 1]); v.push(P.pearson(a.x.slice(i - 63, i), a.y.slice(i - 63, i))); }
    lineChart($('#crc'), [{ label: pair.join(' / '), dates: d, values: v }], { y: [-1, 1], ref: 0, yfmt: x => x.toFixed(1) }); };
  drawRoll();
  $$('#cp button').forEach(x => x.onclick = () => { ST.period = x.dataset.p; window.MCViews.portfolio(); });
}

function concView(el, A) {
  const lt = {};
  for (const h of A.open) { const f = A.profiles[h.symbol]?.fund; const th = Array.isArray(f?.top_holdings) ? f.top_holdings : null;
    if (th) lt[h.symbol] = { holdings: th.map(r => ({ symbol: r.Symbol || r.symbol || r.index, weight: r['Holding Percent'] ?? r.holdingPercent ?? r.weight })).filter(r => r.symbol && isNum(r.weight)) }; }
  const C = P.concentration(A.open.map(h => ({ ...h, value: h.value || 0, region: regionOf(h.country) })), lt);
  if (!C) { el.insertAdjacentHTML('beforeend', '<p class="small">Concentration needs priced holdings.</p>'); return; }
  const bars = o => Object.entries(o).sort((a, b) => b[1] - a[1]).map(([k, v]) => `<div class="hbar"><span>${esc(k)}</span><i style="width:${Math.min(100, v * 100)}%"></i><b>${pctu(v, 1)}</b></div>`).join('');
  el.insertAdjacentHTML('beforeend', `<h2>Concentration</h2>${C.flags.length ? `<div class="warnbox">${C.flags.map(esc).join('<br>')}</div>` : ''}
    <div class="kpis">${kpi('Largest position', pctu(C.largest, 1))}${kpi('Top 5', pctu(C.top5, 1))}${kpi('Top 10', pctu(C.top10, 1))}${kpi('HHI', C.hhi.toFixed(3))}${kpi('Effective holdings', C.effective_n.toFixed(1))}
      ${Object.keys(lt).length ? kpi('Look-through HHI', C.look_through_hhi.toFixed(3), 'ETFs expanded') : ''}</div>
    <div class="grid g3"><div><h3>Sector</h3>${bars(C.by_sector)}</div><div><h3>Country</h3>${bars(C.by_country)}</div><div><h3>Region</h3>${bars(C.by_region)}</div>
    <div><h3>Currency</h3>${bars(C.by_currency)}</div><div><h3>Asset class</h3>${bars(C.by_asset_class)}</div><div><h3>Industry</h3>${bars(C.by_industry)}</div></div>
    <div class="sect"><h3>Look-through exposure ${Object.keys(lt).length ? '' : '<span class="small">(no ETF holdings data yet)</span>'}</h3><p class="small">ETFs are replaced by their published top holdings plus an "other holdings" remainder and merged with direct positions by symbol, so a stock held directly and through an ETF is counted once, at its combined weight.</p>${bars(Object.fromEntries(C.look_through))}</div>
    <div class="sect"><h3>Macro exposure</h3><p class="small">Portfolio weight by economy, with each economy's production-model regime (where scored).</p><div id="cme"></div></div>`);
  const eco = M.data()?.countries || [];
  table($('#cme'), [{ key: 'k', label: 'Economy', fmt: r => `${esc(M.names()[r.k] || r.k)}` }, { key: 'w', label: 'Weight', num: true, fmt: r => pctu(r.w, 1) },
    { key: 'ph', label: 'Cycle phase', fmt: r => esc(eco.find(c => c.iso3 === r.k)?.phase || '–') }, { key: 'sc', label: 'Composite', num: true, fmt: r => M.sc(eco.find(c => c.iso3 === r.k)?.score) }],
    Object.entries(C.by_country).map(([k, w]) => ({ k, w })), { sort: 'w' });
}
const REG = { USA: 'North America', CAN: 'North America', MEX: 'Latin America', BRA: 'Latin America', CHL: 'Latin America', JPN: 'Asia-Pacific', CHN: 'Asia-Pacific', IND: 'Asia-Pacific', KOR: 'Asia-Pacific',
  TWN: 'Asia-Pacific', AUS: 'Asia-Pacific', IDN: 'Asia-Pacific', SGP: 'Asia-Pacific', THA: 'Asia-Pacific', SAU: 'Middle East & Africa', ISR: 'Middle East & Africa', ZAF: 'Middle East & Africa', TUR: 'Europe' };
const regionOf = c => REG[c] || (['GBR', 'DEU', 'FRA', 'ITA', 'ESP', 'NLD', 'BEL', 'CHE', 'SWE', 'DNK', 'NOR', 'POL', 'IRL'].includes(c) ? 'Europe' : c === 'fund' ? 'Funds' : 'Other');

function nextEarnings(A) {
  const out = {};
  for (const s of A.syms) { const e = A.profiles[s]?.earnings?.earnings_dates || [];
    const up = e.map(r => ({ d: String(r['Earnings Date'] || r.index || '').slice(0, 10), est: r['EPS Estimate'], rep: r['Reported EPS'] })).filter(r => r.d >= A.today && r.rep == null).sort((a, b) => a.d < b.d ? -1 : 1)[0];
    const rev = (A.profiles[s]?.analyst?.revenue_estimate || [])[0];
    if (up) out[s] = { date: up.d, eps_estimate: up.est, revenue_estimate: rev?.avg ?? null, confidence: 'Yahoo calendar (confirmed or estimated by Yahoo)' }; }
  return out;
}
const earningsRows = (A, win) => P.earningsExposure(A.open.map(h => ({ symbol: h.symbol, value: h.value || 0 })), nextEarnings(A), A.today, win);

let EWIN = 30, EHOLD = 'All';
function earnings(el, A) {
  const E = earningsRows(A, EWIN), rows = E.rows.filter(r => EHOLD === 'All' || r.symbol === EHOLD);
  const hist = s => (A.profiles[s]?.earnings?.earnings_history || []).slice(-4).map(r => isNum(r.surprisePercent) ? (r.surprisePercent * (Math.abs(r.surprisePercent) < 1 ? 100 : 1)).toFixed(1) + '%' : '–').join(' · ');
  const rev = s => { const t = A.profiles[s]?.analyst?.eps_trend?.[0]; return t && isNum(t.current) && isNum(t['30daysAgo']) ? sp(t.current / t['30daysAgo'] - 1) : '–'; };
  el.insertAdjacentHTML('beforeend', `<h2>Portfolio earnings calendar</h2>
    <div class="seg" id="ew">${[7, 30, 90].map(k => `<button aria-pressed="${EWIN === k}" data-w="${k}">Next ${k} days</button>`).join('')}<select id="eh" aria-label="Holding"><option>All</option>${A.open.map(h => `<option ${h.symbol === EHOLD ? 'selected' : ''}>${esc(h.symbol)}</option>`).join('')}</select></div>
    <div class="kpis">${kpi('Portfolio value reporting', pctu(E.exposed_weight, 1), `within ${EWIN} days`)}${kpi('Companies reporting', E.rows.length)}</div>
    ${E.clusters.length ? `<div class="warnbox">${E.clusters.map(c => `Several large holdings report together around ${esc(c.around)}: ${c.symbols.map(esc).join(', ')} (${pctu(c.combined_weight, 0)} of the portfolio).`).join('<br>')}</div>` : ''}
    <div id="et"></div><p class="small">Dates, estimates, surprises and revisions from Yahoo Finance (unverified). Revision = change in the current-quarter EPS consensus over 30 days.</p>`);
  table($('#et'), [{ key: 'symbol', label: 'Company', fmt: r => `<a href="#/stock/${esc(r.symbol)}">${esc(r.symbol)}</a> <span class="small">${esc(A.meta(r.symbol).name)}</span>` },
    { key: 'date', label: 'Expected date' }, { key: 'days', label: 'Days', num: true }, { key: 'weight', label: 'Weight', num: true, fmt: r => pctu(r.weight, 1) },
    { key: 'eps_estimate', label: 'EPS est.', num: true, fmt: r => fmt(r.eps_estimate) }, { key: 'revenue_estimate', label: 'Revenue est.', num: true, fmt: r => M.money(r.revenue_estimate) },
    { key: 'h', label: 'Last 4 surprises', fmt: r => hist(r.symbol) }, { key: 'rv', label: 'EPS revision 30d', fmt: r => rev(r.symbol) },
    { key: 'confidence', label: 'Date basis', fmt: r => `<span class="small">${esc(r.confidence)}</span>` }], rows, { sort: 'days', dir: 1 });
  $$('#ew button').forEach(b => b.onclick = () => { EWIN = +b.dataset.w; window.MCViews.portfolio(); });
  $('#eh').onchange = e => { EHOLD = e.target.value; window.MCViews.portfolio(); };
}

async function relevantEvents(A) {
  const c = await getJ('calendar.json'); if (!c) return [];
  const now = new Date().toISOString();
  const H = A.open.map(h => ({ symbol: h.symbol, value: h.value || 0, country: h.country, sector: h.sector }));
  return P.eventRelevance(c.events.filter(e => e.time_utc >= now || e.assessment.released && e.time_utc >= new Date(Date.now() - 7 * 864e5).toISOString()), H).filter(e => e.exposure > 0 || e.global_spillover_holdings.length);
}
async function events(el, A) {
  const ev = await relevantEvents(A);
  el.insertAdjacentHTML('beforeend', `<h2>Economic events relevant to this portfolio</h2><p class="small">Events in the economies where you hold companies; "exposure" is the share of portfolio value in that economy (and, for sector-specific events, sector). High-importance US releases are also flagged for other holdings as possible global spillovers. Relevance is a ranking aid, not a causal estimate.</p><div id="evt"></div><div id="evd"></div>`);
  table($('#evt'), [{ key: 'time_utc', label: 'Local time', fmt: e => esc(e.local_time || e.time_utc) }, { key: 'iso3', label: 'Economy' }, { key: 'event', label: 'Event', fmt: e => `${esc(e.event)} ${'●'.repeat(e.importance)}` },
    { key: 'prev', label: 'Previous', num: true, fmt: e => fmt(e.facts.prior) }, { key: 'cons', label: 'Consensus', num: true, fmt: e => fmt(e.facts.consensus) },
    { key: 'act', label: 'Actual', num: true, fmt: e => fmt(e.facts.actual) }, { key: 'surp', label: 'Surprise', num: true, fmt: e => isNum(e.assessment.surprise) ? `${fmt(e.assessment.surprise)} <span class="small">${esc(e.assessment.vs_consensus || '')}</span>` : '–' },
    { key: 'exposure', label: 'Exposure', num: true, fmt: e => pctu(e.exposure, 0) }, { key: 'h', label: 'Holdings', fmt: e => esc(e.relevant_holdings.join(', ') || (e.global_spillover_holdings.length ? 'global spillover' : '')) },
    { key: 'mr', label: 'Observed reaction', fmt: e => e.market_reaction ? `${esc(e.market_reaction.etf)} ${pct(e.market_reaction.return, 2)}` : '–' }], ev, { sort: 'relevance' });
}

async function rankedNews(A) {
  const items = []; const seen = new Set();
  for (const s of A.syms) for (const n of A.profiles[s]?.news || []) { const k = n.id || n.url; if (k && !seen.has(k)) { seen.add(k); items.push({ ...n, related: [...new Set([...(n.related || []), s])] }); } }
  const mk = await getJ('market/news.json'); for (const n of mk?.items || []) { const k = n.id || n.url; if (k && !seen.has(k)) { seen.add(k); items.push(n); } }
  return P.rankNews(items, Object.fromEntries(A.open.map(h => [h.symbol, h.weight || 0])), new Date().toISOString());
}
async function news(el, A) {
  const n = await rankedNews(A);
  el.insertAdjacentHTML('beforeend', `<h2>Portfolio news</h2><p class="small">Ranked by the portfolio weight of the companies a story mentions, decaying with age (3-day half-life scale). Source: Yahoo Finance news; links open the original article.</p>
    ${n.slice(0, 60).map(x => `<article class="newsitem"><a href="${esc(x.url)}" target="_blank" rel="noopener noreferrer"><b>${esc(x.title)}</b></a><div class="small">${esc(x.publisher || '')} · ${esc((x.published || '').slice(0, 16).replace('T', ' '))} · ${esc((x.related || []).filter(s => A.syms.includes(s)).join(', '))} · ${esc([...new Set((x.related || []).map(s => A.syms.includes(s) ? A.meta(s).sector : null).filter(Boolean))].join(', '))}</div></article>`).join('') || '<p class="small">No news for your holdings yet.</p>'}`);
}

function transactions(el, A) {
  const p = A.portfolio, t = ST.editing ? A.txns.find(x => x.id === ST.editing) : null;
  el.insertAdjacentHTML('beforeend', `<h2>Transactions</h2>
    <form class="panel form" id="txf"><h3>${t ? 'Edit transaction #' + t.id : 'Add transaction'}</h3>
      <label>Type <select name="type">${P.TYPES.map(x => `<option value="${x}" ${x === (t?.type || 'buy') ? 'selected' : ''}>${x === 'transfer_in' ? 'opening position / transfer in' : x}</option>`).join('')}</select></label>
      <label>Date <input name="date" type="date" required value="${esc(t?.date || A.today)}"></label>
      <label>Symbol <input name="symbol" placeholder="AAPL, SHOP.TO, 7203.T" value="${esc(t?.symbol || '')}"></label>
      <label>Quantity <input name="quantity" type="number" step="any" min="0" value="${t?.quantity ?? ''}"></label>
      <label>Price <input name="price" type="number" step="any" min="0" value="${t?.price ?? ''}"></label>
      <label>Amount <input name="amount" type="number" step="any" min="0" value="${t?.amount ?? ''}" title="dividends, deposits, withdrawals, fees, interest"></label>
      <label>Fee <input name="fee" type="number" step="any" min="0" value="${t?.fee ?? ''}"></label>
      <label>Currency <input name="currency" maxlength="3" placeholder="instrument currency" value="${esc(t?.currency || '')}"></label>
      <label>FX rate to ${esc(p.base_currency)} <input name="fx_rate" type="number" step="any" min="0" placeholder="optional" value="${t?.fx_rate ?? ''}"></label>
      <label class="wide">Note <input name="note" maxlength="500" value="${esc(t?.note || '')}"></label>
      <div class="row"><button class="btn">${t ? 'Save changes' : 'Add'}</button>${t ? '<button type="button" class="btn ghost" id="txc">Cancel edit</button>' : ''}</div><div id="txerr" class="wide"></div></form>
    <div class="row sect"><label class="btn ghost">Import CSV<input type="file" id="csvf" accept=".csv,text/csv" hidden></label><a class="btn ghost" href="/api/portfolios/${p.id}/export" download>Export CSV</a>
      <span class="small">CSV columns: date, type, symbol, quantity, price, amount, fee, currency, fx_rate, note. Use type <b>opening</b> to import existing holdings at their cost.</span></div>
    <div id="txt" class="sect"></div><p class="small">Every change is checked against the whole ledger (no sale larger than the position at that date) and kept in an audit log.</p>`);
  const f = $('#txf');
  f.onsubmit = async ev => {
    ev.preventDefault();
    const d = Object.fromEntries([...new FormData(f)].filter(([, v]) => v !== ''));
    for (const k of ['quantity', 'price', 'amount', 'fee', 'fx_rate']) if (d[k] != null) d[k] = Number(d[k]);
    const errs = P.validateTxn({ ...d, symbol: d.symbol?.toUpperCase() });
    if (errs.length) { $('#txerr').innerHTML = `<div class="warnbox">${errs.map(esc).join('<br>')}</div>`; return; }
    try { await api(t ? `/transactions/${t.id}` : `/portfolios/${p.id}/transactions`, { method: t ? 'PATCH' : 'POST', body: JSON.stringify(d) }); ST.editing = null; window.MCViews.portfolio(); }
    catch (e) { $('#txerr').innerHTML = `<div class="warnbox">${esc(e.message)}${e.details ? '<br>' + [].concat(e.details).map(esc).join('<br>') : ''}</div>`; }
  };
  if (t) $('#txc').onclick = () => { ST.editing = null; window.MCViews.portfolio(); };
  $('#csvf').onchange = async e => { const file = e.target.files[0]; if (!file) return;
    try { const r = await api(`/portfolios/${p.id}/import`, { method: 'POST', body: await file.text(), headers: { 'content-type': 'text/csv' } }); flash(`Imported ${r.transactions.length} transactions.`, 'note'); window.MCViews.portfolio(); }
    catch (er) { flash(er.message + (er.details ? ': ' + [].concat(er.details).slice(0, 5).join('; ') : ''), 'warnbox'); } };
  table($('#txt'), [{ key: 'date', label: 'Date' }, { key: 'type', label: 'Type' }, { key: 'symbol', label: 'Symbol', fmt: r => esc(r.symbol || '') },
    { key: 'quantity', label: 'Qty', num: true, fmt: r => fmt(r.quantity, 4) }, { key: 'price', label: 'Price', num: true, fmt: r => fmt(r.price) }, { key: 'amount', label: 'Amount', num: true, fmt: r => fmt(r.amount) },
    { key: 'fee', label: 'Fee', num: true, fmt: r => fmt(r.fee) }, { key: 'currency', label: 'Ccy', fmt: r => esc(r.currency || '') }, { key: 'note', label: 'Note', fmt: r => `<span class="small">${esc(r.note || '')}</span>` },
    { key: 'act', label: '', fmt: r => `<button class="chip" data-ed="${r.id}">Edit</button> <button class="chip danger" data-del="${r.id}">${ST.confirm === 't' + r.id ? 'Confirm' : 'Delete'}</button>` }],
    A.txns, { sort: 'date' });
  $$('#txt [data-ed]').forEach(b => b.onclick = () => { ST.editing = +b.dataset.ed; window.MCViews.portfolio(); });
  $$('#txt [data-del]').forEach(b => b.onclick = async () => { const id = +b.dataset.del;
    if (ST.confirm !== 't' + id) { ST.confirm = 't' + id; b.textContent = 'Confirm'; return; }
    try { await api(`/transactions/${id}`, { method: 'DELETE' }); ST.confirm = null; window.MCViews.portfolio(); } catch (e) { flash(e.message + (e.details ? ': ' + [].concat(e.details).join('; ') : ''), 'warnbox'); } });
}

window.MCViews.portfolio = (arg, params) => render(arg, params || new URLSearchParams(location.hash.split('?')[1] || ''));
dispatchEvent(new CustomEvent('mc:view-registered', { detail: 'portfolio' }));
