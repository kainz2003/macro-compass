/* Personal portfolio manager (private site only). Portfolios and transactions live in D1 behind the private API
   (/api, Cloudflare Access); prices, FX, dividends, splits, profiles, calendar and news come from the market-data files.
   All accounting and analytics are pf-core.mjs (the same code the API uses for validation and the tests verify). */
import * as P from './pf-core.mjs';

const M = window.MC;
const { $, $$, esc, isNum, pct, pctu, badge, heat, table, lineChart } = M;
const SUBS = [['overview', 'Overview'], ['holdings', 'Holdings'], ['performance', 'Performance'], ['risk', 'Risk'], ['monitor', 'Risk monitor'], ['exposures', 'Exposures & attribution'], ['optimise', 'Optimise & what-if'], ['correlation', 'Correlation'],
  ['concentration', 'Concentration'], ['earnings', 'Earnings'], ['events', 'Economic events'], ['news', 'News'], ['transactions', 'Transactions']];
const SECTOR = { Technology: 'TECH', 'Communication Services': 'COMM', 'Consumer Cyclical': 'DISC', 'Consumer Defensive': 'STAP', Healthcare: 'HLTH',
  'Financial Services': 'FINL', Industrials: 'INDU', 'Basic Materials': 'MATL', Energy: 'ENRG', Utilities: 'UTIL', 'Real Estate': 'REIT' };
const COUNTRY = { 'United States': 'USA', Canada: 'CAN', Mexico: 'MEX', Brazil: 'BRA', Chile: 'CHL', 'United Kingdom': 'GBR', Germany: 'DEU', France: 'FRA',
  Italy: 'ITA', Spain: 'ESP', Netherlands: 'NLD', Belgium: 'BEL', Switzerland: 'CHE', Sweden: 'SWE', Denmark: 'DNK', Norway: 'NOR', Poland: 'POL', Turkey: 'TUR',
  Israel: 'ISR', 'Saudi Arabia': 'SAU', 'South Africa': 'ZAF', Japan: 'JPN', China: 'CHN', India: 'IND', 'South Korea': 'KOR', Taiwan: 'TWN', Australia: 'AUS',
  Indonesia: 'IDN', Singapore: 'SGP', Thailand: 'THA', Ireland: 'IRL', 'Hong Kong': 'CHN' };
const safe = s => s.replace(/[^A-Za-z0-9._-]/g, '_');
const ST = { pid: null, sub: 'overview', period: 'all', editing: null, confirm: null, timer: null };
const fmtET = (t, o) => window.MCTime.fmtET(t, o);   // display in America/Toronto; data stays UTC
const QUOTE_REFRESH_MS = 300e3;      // delayed quotes refresh every 5 minutes while the portfolio is open (server caches 5 minutes)
const fmt = (v, dp = 2) => isNum(v) ? v.toLocaleString(undefined, { minimumFractionDigits: dp, maximumFractionDigits: dp }) : '–';
const signed = (v, dp = 2) => isNum(v) ? `<span class="${v > 0 ? 'up' : v < 0 ? 'dn' : 'flat'}">${v > 0 ? '+' : ''}${fmt(v, dp)}</span>` : '–';
const sp = (v, dp = 1) => isNum(v) ? `<span class="${v > 0 ? 'up' : v < 0 ? 'dn' : 'flat'}">${pct(v, dp)}</span>` : '–';

async function api(path, opt = {}) {
  if (opt.method && opt.method !== 'GET' && /\/portfolios\/-1(\/|$)/.test(path)) throw new Error('The IBKR account is read-only here: changes go through the Decision Centre approval desk.');
  const r = await fetch('/api' + path, { credentials: 'same-origin', ...opt, headers: { 'content-type': 'application/json', ...(opt.headers || {}) } });
  const ct = r.headers.get('content-type') || '';
  const body = ct.includes('json') ? await r.json() : await r.text();
  if (!r.ok) { const e = new Error((body && body.error) || ('HTTP ' + r.status)); e.details = body && body.details; e.status = r.status; throw e; }
  return body;
}
const jcache = {};
const getJ = u => (jcache[u] ||= M.getJSON(u, true).catch(() => null));

/* ------------------------------------------------------------ data assembly */
async function assemble(portfolio, txns, snap = null) {
  const syms = snap ? Object.keys(snap.positions || {}) : [...new Set(txns.map(t => t.symbol).filter(Boolean))];
  const bench = portfolio.benchmark || 'SPY';
  const [quotes, data] = [await getJ('market/quotes.json'), M.data()];
  const q = quotes?.quotes || {};
  const profiles = Object.fromEntries(await Promise.all(syms.map(async s => [s, await getJ(`market/profiles/${safe(s)}.json`)])));
  const prod = Object.fromEntries((data?.stocks || []).map(s => [s.ticker, s]));
  const ccyOf = s => (snap && snap.positions[s]?.currency) || profiles[s]?.info?.currency || q[s]?.currency || 'USD';
  const pxFiles = Object.fromEntries(await Promise.all([...syms, bench].map(async s => [s, await getJ(`market/prices/${safe(s)}.json`)])));
  const ccys = new Set([portfolio.base_currency, ...syms.map(ccyOf), ...txns.filter(t => t.currency).map(t => t.currency), ...txns.filter(t => t.to_currency).map(t => t.to_currency)].map(c => P.unitOf(c)[0]));
  const fx = {};
  await Promise.all([...ccys].filter(c => c !== 'USD').map(async c => { const f = await getJ(`market/prices/${c}USD_X.json`); if (f) fx[c] = f.bars.map(b => [b[0], b[4]]); }));
  const prices = {}, splits = {}, dividends = {}, capgains = {}, priceSource = {};
  for (const s of syms) { const f = pxFiles[s]; if (f) { prices[s] = f.bars.map(b => [b[0], b[4]]); splits[s] = f.splits || []; dividends[s] = f.dividends || []; capgains[s] = f.capital_gains || []; priceSource[s] = 'end-of-day (Yahoo)'; } }
  const inst = Object.fromEntries(((await api('/instruments').catch(() => ({ instruments: [] }))).instruments || []).map(i => [i.symbol, i]));
  for (const s of syms) if (!prices[s] && inst[s]?.manual_price) { prices[s] = [[inst[s].manual_price_date, inst[s].manual_price]]; priceSource[s] = `manual price as of ${inst[s].manual_price_date}`; }
  const meta = s => { const p = profiles[s]?.info || {}, d = prod[s] || {}, u = inst[s] || {};
    return { name: u.name || p.longName || p.shortName || d.name || s, exchange: u.exchange || p.fullExchangeName || p.exchange || null, security_type: u.security_type || p.quoteType || null, notes: u.notes || null, sector: d.sector || SECTOR[p.sector] || (p.quoteType === 'ETF' ? 'ETF' : p.sector || 'unknown'),
             industry: p.industry || d.industry || null, country: COUNTRY[p.country] || d.country || (p.quoteType === 'ETF' ? 'fund' : 'unknown'),
             assetClass: p.quoteType === 'ETF' ? 'ETF' : p.quoteType === 'MUTUALFUND' ? 'Fund' : 'Equity', currency: ccyOf(s) }; };
  const base = portfolio.base_currency;
  if (snap) {                                    // broker account: read-only, one adapter for holdings, FX, cost and hypothetical history
    const history = Object.fromEntries(syms.filter(x => pxFiles[x]).map(x => [x, pxFiles[x].bars.map(b => [b[0], b[5] ?? b[4]])]));
    const X = P.accountFromSnapshot(snap, { prices, history, fx, base });
    const holdings = X.holdings.map(h => ({ ...h, ...meta(h.symbol), currency: h.currency }));
    const bpx0 = pxFiles[bench] ? pxFiles[bench].bars.map(b => [b[0], b[5] ?? b[4]]) : null, bfx0 = P.unitOf(ccyOf(bench) || 'USD')[0];
    const bb = bpx0 ? bpx0.map(([d, v]) => { const r = P.fxToBase(fx, bfx0, base, d); return [d, r == null ? null : v * r]; }).filter(x => x[1] != null) : null;
    return { portfolio, txns: [], syms, profiles, prices, splits, dividends, capgains, fx, L: { positions: {}, cash: {}, flows: [], errors: [] }, holdings, open: holdings,
             cash: {}, cashBase: X.cashBase ?? 0, total: X.total, vs: X.vs, dr: X.dr, br: bb ? P.returnsFromPrices(bb) : null, bench, base, meta, today: new Date().toISOString().slice(0, 10),
             inst: {}, quotes: {}, limits: P.limitsFromDesk(portfolio.desk_limits), missingPrices: holdings.filter(h => h.price == null).map(h => h.symbol), account: X, hypothetical: true };
  }
  const L = P.ledger(txns, { splits, base, fx, ccyOf });
  const today = new Date().toISOString().slice(0, 10);
  // quotes (real-time Tiingo for US listings when configured, else delayed Yahoo; server-cached) override the last daily close only when they are newer; FX pairs too
  const live = Object.values(L.positions).filter(p => p.qty > 0).map(p => p.symbol);
  const fxPairs = [...ccys].filter(c => c !== 'USD').map(c => `${c}USD=X`);
  const Q = live.length ? ((await api(`/quotes?symbols=${encodeURIComponent([...live, ...fxPairs].slice(0, 60).join(','))}`).catch(() => null))?.quotes || {}) : {};
  for (const c of [...ccys].filter(c => c !== 'USD')) { const q = Q[`${c}USD=X`]; if (q?.price && q.market_time && fx[c]?.length && q.market_time.slice(0, 10) >= fx[c].at(-1)[0]) fx[c] = [...fx[c].filter(([d]) => d < q.market_time.slice(0, 10)), [q.market_time.slice(0, 10), q.price]]; }
  const holdings = Object.values(L.positions).map(p => {
    let px = P.seriesAt(prices[p.symbol], today), prev = prices[p.symbol]?.length > 1 ? prices[p.symbol][prices[p.symbol].length - 2][1] : null;
    let src = priceSource[p.symbol] || 'no price', asof = prices[p.symbol]?.at(-1)?.[0] || null;
    const q = Q[p.symbol];
    if (q?.price && q.market_time && (!asof || q.market_time.slice(0, 10) >= asof)) {
      if (q.market_time.slice(0, 10) > (asof || '')) prev = px ? px[0] : q.previous_close;      // the last daily close becomes the previous close
      else prev = q.previous_close ?? prev;
      px = [q.price, Math.round((Date.parse(today) - Date.parse(q.market_time.slice(0, 10))) / 864e5)];
      src = q.status === 'stale' ? `stale quote (last fetched ${fmtET(q.fetched_at)})`
        : q.data_type === 'real-time' ? `real-time (Tiingo) · bid ${q.bid ?? '–'} / ask ${q.ask ?? '–'}` : `delayed quote · ${q.session || 'Yahoo'}`;
      asof = q.market_time;
    }
    const r = P.fxToBase(fx, p.currency, base, today);
    const mv = px && r != null ? p.qty * px[0] * r : null;
    const unit = P.unitOf(p.currency)[1];
    const cs = px && r != null ? P.currencySplit(p, px[0], r) : null;
    return { ...p, ...meta(p.symbol), price: px ? px[0] : null, price_age: px ? px[1] : null, value: mv, fx: r, price_source: src, price_asof: asof,
             fx_usd: P.fxToBase(fx, p.currency, 'USD', today), local_pnl: cs ? cs.local : null, ccy_pnl: cs ? cs.currency : null,
             avg: p.qty ? p.cost / p.qty : null, avg_display: p.qty ? p.cost / p.qty / unit : null, price_display: px ? px[0] * unit : null,
             unrealised: mv != null && p.qty ? mv - p.costBase : null, daily: px && prev && r != null ? p.qty * (px[0] - prev) * r : null };
  });
  const open = holdings.filter(h => h.qty > 0);
  const cashBase = Object.entries(L.cash).reduce((s, [c, v]) => { const r = P.fxToBase(fx, c, base, today); return r == null ? NaN : s + v * r; }, 0);
  const total = open.reduce((s, h) => s + (h.value || 0), 0) + (isNum(cashBase) ? cashBase : 0);
  open.forEach(h => { h.weight = total ? (h.value || 0) / total : null; });
  const vs = P.valueSeries(txns, { prices, splits, fx, base, ccyOf, perPosition: true });
  const dr = P.twrDaily(vs);
  const bpx = pxFiles[bench] ? pxFiles[bench].bars.map(b => [b[0], b[5] ?? b[4]]) : null;      // benchmark: adjusted close (total return)
  const bfx = P.unitOf(ccyOf(bench) || 'USD')[0];
  const benchBase = bpx ? bpx.map(([d, v]) => { const r = P.fxToBase(fx, bfx, base, d); return [d, r == null ? null : v * r]; }).filter(x => x[1] != null) : null;
  const br = benchBase ? P.returnsFromPrices(benchBase) : null;
  let limits = {}; try { limits = JSON.parse(portfolio.constraints_json || '{}') || {}; } catch { limits = {}; }
  return { portfolio, txns, syms, profiles, prices, splits, dividends, capgains, fx, L, holdings, open, cash: L.cash, cashBase, total, vs, dr, br, bench, base, meta, today,
           inst, quotes: Q, limits: { ...P.DEFAULT_LIMITS, ...limits }, missingPrices: syms.filter(s => !prices[s]) };
}

/* ------------------------------------------------------------ rendering */
/* The IBKR paper account appears as a read-only portfolio so every analytic here (risk, exposures, correlation, stress,
   concentration, protection) runs on the actual account with the same code as manual portfolios. Source: the desk's last
   broker snapshot (/api/desk/state). History is HYPOTHETICAL: today's holdings applied to past prices (constant holdings),
   used for ex-ante risk only; realised account performance lives in Performance & Learning. */
const IBKR_ID = -1, IBKR_SUBS = ['overview', 'holdings', 'risk', 'monitor', 'exposures', 'optimise', 'correlation', 'concentration', 'earnings', 'events', 'news'];
async function ibkrPortfolio() {                // shared, cached desk-state accessor (contract {state: {broker, limits, ...}})
  const R = await M.deskState(), D = R.state, snap = D?.broker;
  if (!snap) return { unavailable: R.ok ? 'no broker snapshot yet (the desk agent has not synced)' : `the desk state is not reachable here (${R.error})` };
  const a = snap.account || {};
  return { id: IBKR_ID, name: `IBKR Paper account ${snap.account_id_masked || ''} (read-only, synced ${fmtET(String(snap.at || ''))})`.replace('  ', ' '),
           base_currency: a.currency || 'USD', benchmark: 'SPY', risk_free: 0.03, virtual: true, snap, desk_limits: D.limits || null };
}

async function render(arg, params) {
  const view = $('#view');
  let list;
  let ibNote = '';
  try { list = (await api('/portfolios')).portfolios; const ib = await ibkrPortfolio(); if (ib.unavailable) ibNote = `IBKR Paper account not shown: ${ib.unavailable}.`; else list = [ib, ...list]; }
  catch (e) {
    view.innerHTML = `<h1>Portfolio</h1><div class="warnbox">${e.status === 403 ? 'Not authorised.' : 'The portfolio manager needs the private deployment (Cloudflare Pages with Cloudflare Access and the D1 database).'} <span class="small">${esc(e.message)}</span></div>
      <p class="small">Portfolio data are stored only in the private database behind Cloudflare Access; they are never written to the repository or to public files. See ARCHITECTURE.md, Setup.</p>`;
    return;
  }
  if (params?.get('p')) ST.pid = +params.get('p');
  if (params?.get('s') && SUBS.some(([k]) => k === params.get('s'))) ST.sub = params.get('s');
  ST.scn = params?.get('scn') || null;                                   // factor shocks from the scenario lab
  if (!list.find(p => p.id === ST.pid)) ST.pid = list[0]?.id ?? null;
  const p = list.find(x => x.id === ST.pid);
  const subs = p?.virtual ? SUBS.filter(([k]) => IBKR_SUBS.includes(k)) : SUBS;
  if (p?.virtual && !IBKR_SUBS.includes(ST.sub)) ST.sub = 'overview';
  view.innerHTML = `<div class="pfbar"><h1>Portfolio</h1>
      <select id="pfsel" aria-label="Portfolio">${list.map(x => `<option value="${x.id}" ${x.id === ST.pid ? 'selected' : ''}>${esc(x.name)} (${esc(x.base_currency)})</option>`).join('')}</select>
      <button class="btn ghost" id="pfnew">New portfolio</button>${p && !p.virtual ? '<button class="btn ghost" id="pfset">Settings</button>' : ''}${p ? '<button class="btn ghost" id="pfref" title="Request a market-data refresh">Refresh prices</button>' : ''}</div>
    <div id="pfform"></div>
    ${ibNote ? `<p class="small">${esc(ibNote)}</p>` : ''}
    ${p ? `<nav class="subnav inner" aria-label="Portfolio sections">${subs.map(([k, l]) => `<a href="#/portfolio?p=${p.id}&s=${k}" ${k === ST.sub ? 'aria-current="page"' : ''}>${l}</a>`).join('')}</nav><div id="pfbody"><p id="loading">Calculating…</p></div>`
        : '<div class="note">Create your first portfolio to start. You can import existing holdings from a CSV (opening positions) in Transactions.</div>'}`;
  $('#pfsel') && ($('#pfsel').onchange = e => { location.hash = `#/portfolio?p=${e.target.value}&s=${ST.sub}`; });
  $('#pfnew').onclick = () => settingsForm(null);
  if (!p) return;
  if (!p.virtual) $('#pfset').onclick = () => settingsForm(p);
  $('#pfref').onclick = async () => { try { const r = await api('/refresh', { method: 'POST' }); flash(r.note, 'note'); } catch (e) { flash(e.message, 'warnbox'); } };
  const txns = p.virtual ? [] : (await api(`/portfolios/${p.id}/transactions`)).transactions;
  const A = await assemble(p, txns, p.virtual ? p.snap : null);
  const body = $('#pfbody');
  body.innerHTML = '';
  if (A.account) {
    const X = A.account, sy = X.sync;
    body.insertAdjacentHTML('beforeend', `<div class="${sy.stale ? 'warnbox' : 'note'}"><b>IBKR Paper account, read-only cached snapshot</b> (not live): last successful sync ${esc(sy.at ? fmtET(sy.at) : 'unknown')}${isNum(sy.age_hours) ? `, ${sy.age_hours < 48 ? sy.age_hours.toFixed(1) + ' hours' : (sy.age_hours / 24).toFixed(1) + ' days'} ago` : ''}${sy.stale ? ' · <b>stale</b>: the desk agent has not synced recently, so positions may have changed' : ''}.
      Changes go through the Decision Centre approval desk only. Values in ${esc(A.base)}; ${X.holdings.length} positions (${X.holdings.filter(h => h.side === 'short').length} short), gross exposure ${pctu(X.gross_exposure, 0)}, net ${pct(X.net_exposure, 0)} of value.
      ${X.reconciliation ? `Computed value ${fmt(X.total, 0)} vs IBKR net liquidation ${fmt(X.reconciliation.broker_net_liquidation, 0)} (${pct(X.reconciliation.difference_pct, 2)}).` : ''}
      <br><span class="small">Risk figures use today's quantities on past prices and FX (hypothetical history covering ${pctu(X.coverage, 0)} of gross exposure); they are not the account's realised performance, which is under Performance &amp; Learning. Cost basis uses IBKR average cost at today's FX.</span></div>
      ${X.issues.length ? `<div class="warnbox"><b>Data issues (${X.issues.length}):</b> ${X.issues.map(i => `${esc(i.symbol)}: ${esc(i.issue)}`).join(' · ')}</div>` : ''}`);
  }
  if (A.missingPrices.length) body.insertAdjacentHTML('beforeend', `<div class="warnbox">No price history yet for ${A.missingPrices.map(esc).join(', ')}: these holdings are excluded from values and performance until the next market-data run (or use Refresh prices).</div>`);
  if (A.L.errors.length) body.insertAdjacentHTML('beforeend', `<div class="warnbox">${A.L.errors.map(e => esc(e.error)).join('<br>')}</div>`);
  body.insertAdjacentHTML('beforeend', '<p id="loading" class="small">Calculating…</p>');
  await ({ overview, holdings, performance, risk: riskView, monitor, exposures, optimise, correlation, concentration: concView, earnings, events, news, transactions }[ST.sub])(body, A);
  $('#loading')?.remove();
  clearInterval(ST.timer);
  ST.timer = setInterval(() => {      // refresh delayed quotes while this portfolio is on screen and no form is being edited
    if (!location.hash.startsWith('#/portfolio') || document.hidden) return;
    if (document.activeElement && /INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName)) return;
    window.MCViews.portfolio();
  }, QUOTE_REFRESH_MS);
}
const quoteNote = A => { const qs = Object.values(A.quotes || {}).filter(q => q.market_time);
  if (!qs.length) return 'Prices: end-of-day closes from the market-data files (no delayed quote available).';
  const t = qs.map(q => q.market_time).sort().at(-1), stale = qs.filter(q => q.status === 'stale').length;
  const rt = qs.filter(q => q.data_type === 'real-time').length, dl = qs.length - rt - stale;
  return `Prices: ${rt ? `${rt} real-time (Tiingo consolidated, refreshed every minute; personal use)` : ''}${rt && dl ? ', ' : ''}${dl ? `${dl} delayed (Yahoo, typically 15–20 min; not real-time)` : ''}, latest ${esc(fmtET(t))}.${stale ? ` ${stale} quote(s) are stale (last successful fetch shown).` : ''}${qs.some(q => q.fallback_reason) ? ' Some US quotes fell back to delayed Yahoo (Tiingo budget or availability).' : ''}`; };
function flash(msg, cls) { const f = $('#pfform'); f.innerHTML = `<div class="${cls}">${esc(msg)}</div>`; setTimeout(() => { if (f.firstChild?.textContent === msg) f.innerHTML = ''; }, 6000); }

function settingsForm(p) {
  const f = $('#pfform');
  f.innerHTML = `<form class="panel form" id="psf"><h3>${p ? 'Portfolio settings' : 'New portfolio'}</h3>
    <label>Name <input name="name" required maxlength="80" value="${esc(p?.name || '')}"></label>
    <label>Base currency <input name="base_currency" required pattern="[A-Za-z]{3}" maxlength="3" value="${esc(p?.base_currency || 'CAD')}"></label>
    <label>Benchmark <select name="benchmark">${['SPY', '^GSPC', 'QQQ', '^NDX', 'URTH', 'XIC.TO', '^GSPTSE', 'EXSA.DE', 'ACWI', 'EFA', 'EEM', 'VGK'].map(b => `<option ${b === (p?.benchmark || 'SPY') ? 'selected' : ''}>${b}</option>`).join('')}<option value="custom">other…</option></select></label>
    <label>Risk-free rate (annual, %) <input name="risk_free" type="number" step="0.01" value="${((p?.risk_free ?? 0.03) * 100).toFixed(2)}"></label>
    <label class="wide">Investment objective <input name="objective" maxlength="500" placeholder="e.g. long-term growth, moderate risk, 10-year horizon" value="${esc(p?.objective || '')}"></label>
    ${(() => { let c = {}; try { c = JSON.parse(p?.constraints_json || '{}') || {}; } catch { c = {}; }
      return [['max_position', 'Max position (%)'], ['max_sector', 'Max sector (%)'], ['max_country', 'Max country (%)'], ['max_foreign_currency', 'Max foreign currency (%)'], ['max_corr_cluster', 'Max correlated cluster (%)'], ['drawdown_alert', 'Drawdown alert (%)']]
        .map(([k, l]) => `<label>${l} <input name="c_${k}" type="number" step="0.5" placeholder="${(P.DEFAULT_LIMITS[k] * 100).toFixed(0)} (default)" value="${c[k] != null ? (c[k] * 100).toFixed(1) : ''}"></label>`).join(''); })()}
    <div class="row"><button class="btn">${p ? 'Save' : 'Create'}</button><button type="button" class="btn ghost" id="pfx">Cancel</button>${p ? `<button type="button" class="btn ghost danger" id="pfdel">${ST.confirm === 'p' + p.id ? 'Confirm delete' : 'Delete portfolio'}</button>` : ''}</div><div id="pserr"></div></form>`;
  $('#pfx').onclick = () => { f.innerHTML = ''; };
  const fm = $('#psf');
  fm.benchmark.onchange = e => { if (e.target.value === 'custom') { const o = document.createElement('input'); o.name = 'benchmark_custom'; o.placeholder = 'Yahoo symbol, e.g. ^GSPTSE'; e.target.after(o); } };
  fm.onsubmit = async ev => {
    ev.preventDefault();
    const d = Object.fromEntries(new FormData(fm));
    const constraints = Object.fromEntries(Object.entries(d).filter(([k, v]) => k.startsWith('c_') && v !== '').map(([k, v]) => [k.slice(2), Number(v) / 100]));
    const b = { name: d.name, base_currency: d.base_currency.toUpperCase(), benchmark: d.benchmark === 'custom' ? (d.benchmark_custom || 'SPY') : d.benchmark, risk_free: Number(d.risk_free) / 100,
                objective: d.objective || null, constraints };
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
  el.insertAdjacentHTML('beforeend', `<div class="kpis">${kpi('Total value', money(A, A.total))}${kpi('Daily P&L', signed(daily, 0))}${A.hypothetical ? kpi('Unrealised P&L', signed(A.open.reduce((s, h) => s + (h.unrealised || 0), 0), 0), 'vs IBKR average cost') : kpi('Total return (TWR)', sp(pr.inception))}
    ${A.account ? kpi('Gross exposure', pctu(A.account.gross_exposure, 0), 'Σ|positions| / value') + kpi('Net exposure', pct(A.account.net_exposure, 0), 'longs − shorts') + kpi('IBKR net liquidation', A.account.reconciliation ? money(A, A.account.reconciliation.broker_net_liquidation) : 'n/a', A.account.reconciliation ? 'computed ' + pct(A.account.reconciliation.difference_pct, 2) + ' vs IBKR' : 'not in snapshot') : ''}${A.hypothetical ? '' : kpi('Annualised', pr.annualised == null ? '<span title="shown after one year of history">n/a</span>' : sp(pr.annualised))}${A.hypothetical ? '' : kpi('vs ' + A.bench, isNum(pr.inception) && isNum(bpr.inception) ? sp(pr.inception - bpr.inception) : '–', 'since inception')}
    ${kpi(A.hypothetical ? 'Volatility (hypothetical)' : 'Volatility', ins || pctu(R.volatility, 1))}${kpi('Sharpe', ins || fmt(R.sharpe))}${kpi('Sortino', ins || fmt(R.sortino))}${kpi('Information ratio', ins || fmt(R.information_ratio))}
    ${kpi('Max drawdown', ins || pct(R.max_drawdown, 1))}${kpi('Cash', money(A, A.cashBase), A.total ? pctu(A.cashBase / A.total, 1) : '')}</div>
    <div class="grid g21"><div><h2>${A.hypothetical ? 'Today\'s holdings on past prices (hypothetical)' : 'Value and benchmark'}</h2><div class="fig" id="ovc" style="height:260px"></div></div><div><h2>Largest holdings</h2><div id="ovh"></div></div></div>
    <div class="grid g3 sect"><div><h2>Sectors</h2><div id="ovs"></div></div><div><h2>Countries</h2><div id="ovg"></div></div><div><h2>Correlation</h2><div id="ovr"></div></div></div>
    <div class="grid g3 sect"><div><h2>Upcoming earnings</h2><div id="ove"></div></div><div><h2>Macro events</h2><div id="ovm"></div></div><div><h2>News</h2><div id="ovn"></div></div></div>`);
  const warn = warningsFor(A, R);
  if (warn.length) $('#ovc').closest('.grid').insertAdjacentHTML('beforebegin', `<div class="warnbox"><b>Risk monitor:</b> ${warn.slice(0, 3).map(w => esc(w.message)).join(' · ')}${warn.length > 3 ? ` · <a href="#/portfolio?p=${A.portfolio.id}&s=monitor">${warn.length - 3} more</a>` : ''}</div>`);
  growth($('#ovc'), A);
  table($('#ovh'), [{ key: 'symbol', label: 'Holding', fmt: h => `<a href="#/stock/${esc(h.symbol)}">${esc(h.symbol)}</a>` }, { key: 'weight', label: 'Weight', num: true, fmt: h => pctu(h.weight, 1) }, { key: 'unrealised', label: 'Unrealised', num: true, fmt: h => signed(h.unrealised, 0) }], A.open, { sort: 'weight', limit: 8 });
  const C = P.concentration(A.open.map(h => ({ ...h, value: h.value ?? null })));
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
  el.insertAdjacentHTML('beforeend', `<h2>Holdings</h2><div id="hh"></div><p class="small">Average cost includes purchase fees (adjusted cost base). Values in ${esc(A.base)}. ${quoteNote(A)} Hover a price for its source and time. Realised P&L and dividends include closed positions.</p>
    <div class="sect"><h3>Position history</h3><div class="row"><select id="phsel" aria-label="Holding">${A.open.map(h => `<option>${esc(h.symbol)}</option>`).join('')}</select></div><div class="fig" id="phc" style="height:220px"></div></div>
    ${sugg.length ? `<div class="sect"><h3>Distributions paid on your holdings but not recorded</h3><p class="small">Dividends and fund capital-gains distributions from Yahoo's history × shares held on the ex-date (gross, before withholding tax). Record them to include them in cash and returns.</p><div id="hds"></div></div>` : ''}`);
  table($('#hh'), [
    { key: 'symbol', label: 'Ticker', fmt: h => `<a href="#/stock/${esc(h.symbol)}">${esc(h.symbol)}</a>` }, { key: 'name', label: 'Name' },
    { key: 'qty', label: 'Quantity', num: true, fmt: h => fmt(h.qty, h.qty % 1 ? 4 : 0) }, { key: 'avg_display', label: 'Avg cost', num: true, fmt: h => fmt(h.avg_display) },
    { key: 'price_display', label: 'Price', num: true, fmt: h => `<span title="${esc(h.price_source)}${h.price_asof ? ' · ' + esc(h.price_asof) : ''}">${fmt(h.price_display)}</span>${h.price_age > 5 ? ' ' + badge(h.price_age + 'd old', 'b-warn') : /stale|manual/.test(h.price_source) ? ' ' + badge(/manual/.test(h.price_source) ? 'manual' : 'stale', 'b-warn') : ''}` },
    { key: 'value', label: 'Market value', num: true, fmt: h => h.valuation_status && h.valuation_status !== 'valued' ? badge('unavailable', 'b-warn') + `<br><span class="small">${esc(h.valuation_status.replace('valuation unavailable: ', ''))}</span>` : fmt(h.value, 0) + (h.side === 'short' ? ' ' + badge('short', 'b-slate') : '') + (h.fx_age_days > 5 ? ' ' + badge(`FX ${h.fx_age_days}d old`, 'b-warn') : '') }, { key: 'costBase', label: 'Cost basis', num: true, fmt: h => fmt(h.costBase, 0) },
    { key: 'unrealised', label: 'Unrealised', num: true, fmt: h => signed(h.unrealised, 0) },
    { key: 'ccy_pnl', label: 'of which FX', num: true, fmt: h => signed(h.ccy_pnl, 0), title: 'currency P&L on the cost (cost × today\'s rate − cost at historical rates); the rest is local price P&L' },
    { key: 'pct', label: 'Unrealised %', num: true, val: h => h.costBase ? h.unrealised / Math.abs(h.costBase) : null, fmt: h => h.costBase && isNum(h.unrealised) ? sp(h.unrealised / Math.abs(h.costBase)) : '–' },
    { key: 'realisedBase', label: 'Realised', num: true, fmt: h => signed(h.realisedBase, 0) },
    { key: 'daily', label: 'Daily P&L', num: true, fmt: h => signed(h.daily, 0) },
    { key: 'tr', label: 'Total return', num: true, val: h => h.costBase && isNum(h.value) ? (h.value + h.realisedBase + h.dividendsBase - h.costBase) / Math.abs(h.costBase) : null,
      fmt: h => h.costBase && isNum(h.value) ? sp((h.value + h.realisedBase + h.dividendsBase - h.costBase) / Math.abs(h.costBase)) : '–', title: 'on remaining cost; includes realised P&L and dividends' },
    { key: 'weight', label: 'Weight', num: true, fmt: h => pctu(h.weight, 1) }, { key: 'dividendsBase', label: 'Dividends', num: true, fmt: h => fmt(h.dividendsBase, 0) },
    { key: 'currency', label: 'Ccy' }], A.holdings.filter(h => h.qty !== 0 || h.realised || h.dividends), { sort: 'value' });
  const ph = () => { const s = $('#phsel')?.value, ser = A.vs.positions?.[s]; if (!ser) { $('#phc').innerHTML = '<p class="small">No priced history for this holding.</p>'; return; }
    const d = Object.keys(ser).sort(); lineChart($('#phc'), [{ label: s + ' value (' + A.base + ')', dates: d, values: d.map(x => ser[x].value), width: 2 }], { endLabels: true, yfmt: v => fmt(v, 0) }); };
  if ($('#phsel')) { $('#phsel').onchange = ph; ph(); }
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
    <p class="small">Time-weighted return chains daily returns with deposits, withdrawals and transfers treated as end-of-day flows, so cash flows do not count as performance. Money-weighted return is the annualised IRR of your actual flows. Periods longer than the portfolio's history show –. Benchmark: ${esc(A.bench)} adjusted close (dividends reinvested), converted to ${esc(A.base)}. ${/^\^/.test(A.bench) ? 'This benchmark is a price index (no dividends): relative returns overstate the portfolio by roughly the index dividend yield.' : ''}</p>
    <div class="sect"><h3>Calendar returns</h3><div class="seg" id="calk">${[['monthly', 'Monthly'], ['quarterly', 'Quarterly'], ['annual', 'Annual']].map(([k, l]) => `<button aria-pressed="${(ST.cal || 'annual') === k}" data-c="${k}">${l}</button>`).join('')}</div><div id="calt"></div></div>`);
  const CR = P.calendarReturns(A.dr, A.br);
  table($('#calt'), [{ key: 'period', label: 'Period', fmt: r => esc(r.period) + (r.partial ? ' <span class="small">(to date)</span>' : '') }, { key: 'return', label: 'Portfolio', num: true, fmt: r => sp(r.return) },
    { key: 'benchmark', label: A.bench, num: true, fmt: r => sp(r.benchmark) }, { key: 'x', label: 'Excess', num: true, val: r => r.benchmark == null ? null : r.return - r.benchmark, fmt: r => r.benchmark == null ? '–' : sp(r.return - r.benchmark) }],
    [...CR[ST.cal || 'annual']].reverse(), { limit: 36 });
  $$('#calk [data-c]').forEach(b => b.onclick = () => { ST.cal = b.dataset.c; window.MCViews.portfolio(); });
  const from = fromOf(A, ST.period);
  growth($('#pc'), A, from);
  const roll = (s) => { const d = [], v = []; for (let i = 63; i <= s.returns.length; i++) { d.push(s.dates[i - 1]); v.push(P.compound(s.returns.slice(i - 63, i))); } return { dates: d, values: v }; };
  const rp = roll(cut(A.dr, from)), rb = A.br ? roll(cut(A.br, from || A.dr.dates[0])) : null;
  lineChart($('#prr'), [{ label: 'Portfolio', ...rp }, ...(rb ? [{ label: A.bench, ...rb, color: M.colours().mute, dash: true }] : [])], { endLabels: true, ref: 0, yfmt: v => (v * 100).toFixed(0) + '%' });
  $$('#pp button').forEach(x => x.onclick = () => { ST.period = x.dataset.p; window.MCViews.portfolio(); });
}

const SECTOR_ETF = { TECH: 'XLK', COMM: 'XLC', DISC: 'XLY', STAP: 'XLP', HLTH: 'XLV', FINL: 'XLF', INDU: 'XLI', MATL: 'XLB', ENRG: 'XLE', UTIL: 'XLU', REIT: 'XLRE' };
async function protection(el, A, R) {
  el.insertAdjacentHTML('beforeend', `<h2>Protection <span class="small">(shadow advice · estimates)</span></h2><div id="prot"><p class="small">Calculating…</p></div>`);
  const box = $('#prot');
  if (A.bench !== 'SPY') { box.innerHTML = '<p class="small">Protection is compared against SPY: set the benchmark to SPY in Settings to use it.</p>'; return; }
  const [spy, vix, ...div] = await Promise.all(['SPY', '_VIX', 'IEF', 'TLT', 'GLD'].map(s => getJ(`market/prices/${s}.json`)));
  const close = f => f?.bars?.map(b => [b[0], b[5] ?? b[4]]) || [];
  const mk = P.returnsFromPrices(close(spy)), dB = {};
  ['IEF', 'TLT', 'GLD'].forEach((b, i) => { const r = P.returnsFromPrices(close(div[i])); const { x, y } = P.align(mk, r); if (x.length > 250) dB[b] = P.downMarketBeta(x.slice(-504), y.slice(-504)); });
  const bySec = {}; A.open.forEach(h => { if (SECTOR_ETF[h.sector]) bySec[h.sector] = (bySec[h.sector] || 0) + (h.weight || 0); });
  const top = Object.entries(bySec).sort((a, b) => b[1] - a[1])[0];
  let sector = null;
  if (top && top[1] > 0.25) { const f = await getJ(`market/prices/${SECTOR_ETF[top[0]]}.json`); sector = { name: top[0], etf: SECTOR_ETF[top[0]], weight: top[1], price: f?.bars?.at(-1)?.[4] }; }
  const spyW = A.open.filter(h => h.symbol === 'SPY').reduce((s, h) => s + (h.weight || 0), 0);
  const X = P.hedgeCandidates({ beta: R.beta, cashWeight: A.total ? (A.cashBase || 0) / A.total : 0, spot: spy?.bars?.at(-1)?.[4], vix: vix?.bars?.at(-1)?.[4], heldSpyWeight: spyW, nav: A.total, sector, downBetas: dB, maxLoss: A.limits.max_stress_loss ?? 0.15 });
  if (X.insufficient) { box.innerHTML = `<p class="small">${esc(X.insufficient)}.</p>`; return; }
  const SN = P.hedgeSensitivity({ beta: R.beta, cashWeight: A.total ? (A.cashBase || 0) / A.total : 0, spot: spy?.bars?.at(-1)?.[4], vix: vix?.bars?.at(-1)?.[4], heldSpyWeight: spyW, nav: A.total, sector, downBetas: dB, maxLoss: A.limits.max_stress_loss ?? 0.15 });
  const sens = SN.rows ? `<h3>Sensitivity to execution and volatility (${SN.scenarios} scenarios: half-spread ${SN.grid.half_spread.map(x => x * 100 + '%').join('/')}, volatility ${SN.grid.vol_shift.map(x => (x > 0 ? '+' : '') + x * 100).join('/')} pts, commission $${SN.grid.commission.join('/$')})</h3>
    <div class="scroll"><table><thead><tr><th>Candidate</th><th class="r">Net loss if −20% (range)</th><th class="r">Expected cost (range)</th><th>Meets limit</th></tr></thead><tbody>${SN.rows.map(r => `<tr><td>${esc(r.name)}</td><td class="r">${pctu(r.loss_min, 1)} – ${pctu(r.loss_max, 1)}</td><td class="r">${pct(r.cost_min, 2)} – ${pct(r.cost_max, 2)}</td><td>${r.robust ? badge('in all scenarios', 'b-ok') : r.meets_in ? badge(`${r.meets_in} of ${SN.scenarios}`, 'b-warn') : 'no'}</td></tr>`).join('')}</tbody></table></div>` : '';
  box.innerHTML = `<p><b>${esc(X.recommendation)}</b></p>
    <p class="small">Market falls through beta ${fmt(R.beta)} (linear approximation): ${Object.entries(X.shock_loss).map(([k, v]) => `${Math.round(k * 100)}% → ${pct(v, 1)}`).join(' · ')}.</p>
    <div class="scroll"><table><thead><tr><th>Candidate</th><th>Price basis</th><th class="r">Paid now (% value)</th><th class="r">Expected cost incl. forgone return</th><th class="r">Net loss if market −20%</th><th>Meets limit</th><th>Maximum loss</th><th>Assignment risk</th></tr></thead><tbody>
    ${X.hedges.map(h => `<tr><td>${esc(h.name)}${h.note ? `<br><span class="small">${esc(h.note)}</span>` : ''}</td><td class="small">${badge(h.kind === 'option' ? 'estimate' : 'assumption', 'b-mute')} ${esc(h.price_basis)}</td><td class="r">${h.paid < 0 ? 'credit ' + pctu(-h.paid, 2) : pctu(h.paid, 2)}</td><td class="r">${pct(h.expected_cost, 2)}</td><td class="r">${pct(h.residual[-0.2], 1)}</td><td>${h.meets_limit ? badge('yes', 'b-ok') : 'no'}</td><td class="small">${esc(h.max_loss)}</td><td class="small">${esc(h.assignment)}</td></tr>`).join('')}</tbody></table></div>
    <p class="small">Net losses include everything paid: premium, an estimated half bid-ask spread (${X.assumptions.option_half_spread_pct * 100}% of premium, at least $${X.assumptions.option_half_spread_min}/share) and $${X.assumptions.option_commission} per contract, or ${X.assumptions.cost_bp} bp per ETF trade. Option prices are Black-Scholes estimates from VIX ${fmt(vix?.bars?.at(-1)?.[4], 1)} plus a skew assumption (${esc(JSON.stringify(X.assumptions.skew))}); cash and diversifier costs are forgone expected return (${X.assumptions.erp * 100}% equity premium a year, assumption). Price any option from live IBKR quotes. No option orders are placed by the platform; any trade goes through the Decision Centre with your approval.</p>${sens}`;
}

function riskView(el, A) {
  const from = fromOf(A, ST.period), pr = cut(A.dr, from), R = P.risk(pr, A.br, { rf: A.portfolio.risk_free });
  const row = (l, v, m) => `<tr><td>${esc(l)}</td><td class="r">${v}</td><td class="small">${esc(m)}</td></tr>`;
  el.insertAdjacentHTML('beforeend', `<h2>Risk${A.hypothetical ? ' <span class="small">(ex-ante: today\'s holdings on past prices, hypothetical)</span>' : ''}</h2>${periodSeg('rp')}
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
        row('Information ratio', fmt(R.information_ratio), 'mean daily active return / sd × √252') + row('Treynor ratio', fmt(R.treynor), 'annualised excess return / beta') + row('Active return', pct(R.active_return, 2), 'mean daily (portfolio − benchmark) × 252') +
        (R.upside_capture != null || R.downside_capture != null ? row('Upside capture', fmt(R.upside_capture), `monthly; ${R.up_months} up-months of ${R.capture_months}`) + row('Downside capture', fmt(R.downside_capture), `monthly; ${R.down_months} down-months (below 1 = falls less than the benchmark)`)
          : row('Capture ratios', 'n/a', R.capture_insufficient || ''))
        : row('Benchmark metrics', 'n/a', R.benchmark_insufficient || 'no benchmark prices')}</tbody></table></div>
      <div class="grid g2 sect"><div><h3>Drawdown</h3><div class="fig" id="rdd" style="height:220px"></div></div><div><h3>Rolling 63-day Sharpe, Sortino and beta</h3><div class="fig" id="rro" style="height:220px"></div></div></div>`}`);
  $$('#rp button').forEach(x => x.onclick = () => { ST.period = x.dataset.p; window.MCViews.portfolio(); });
  if (R.insufficient) return;
  let g = 1, peak = 1; const dd = pr.returns.map(x => { g *= 1 + x; peak = Math.max(peak, g); return g / peak - 1; });
  lineChart($('#rdd'), [{ label: 'Drawdown', dates: pr.dates, values: dd, color: M.colours().neg }], { yfmt: v => (v * 100).toFixed(0) + '%', ref: 0 });
  protection(el, A, R);
  const ro = P.rolling(pr, A.br, 63, { rf: A.portfolio.risk_free }), C = M.colours();
  lineChart($('#rro'), [{ label: 'Sharpe', dates: ro.map(r => r.date), values: ro.map(r => r.sharpe) }, { label: 'Sortino', dates: ro.map(r => r.date), values: ro.map(r => r.sortino), color: C.red },
    { label: 'Beta', dates: ro.map(r => r.date), values: ro.map(r => r.beta), color: C.ink, dash: true }], { endLabels: true, ref: 0 });
}


/* ------------------------------------------------------------ risk monitor, exposures, attribution, scenarios */
function holdingReturns(A, from) {
  const rets = {};
  for (const h of A.open) { const ser = A.prices[h.symbol]; if (!ser) continue;
    const r = P.fxToBase(A.fx, h.currency, A.base, A.today) != null ? ser.map(([d, v]) => { const x = P.fxToBase(A.fx, h.currency, A.base, d); return [d, x == null ? null : v * x]; }).filter(x => x[1] != null) : ser;
    rets[h.symbol] = P.returnsFromPrices(r.filter(([d]) => !from || d >= from)); }
  return rets;
}
function volOver(dr, n) { const r = dr.returns.slice(-n); if (r.length < Math.min(n, 15)) return null; const m = r.reduce((a, b) => a + b, 0) / r.length;
  return Math.sqrt(r.reduce((s, x) => s + (x - m) ** 2, 0) / (r.length - 1) * 252); }
function warningsFor(A, R) {
  const conc = P.concentration(A.open.map(h => ({ ...h, value: h.value ?? null })));
  const total = A.open.reduce((s, h) => s + Math.max(0, h.value || 0), 0) || 1;
  const w = Object.fromEntries(A.open.map(h => [h.symbol, Math.max(0, h.value || 0) / total]));
  const cm = P.correlationMatrix(holdingReturns(A, fromOf(A, '1y')), { minObs: 60 });
  const fundamentals = A.open.flatMap(h => P.fundamentalSignals(A.profiles[h.symbol]).map(sig => ({ symbol: h.symbol, weight: w[h.symbol], signal: sig })));
  return P.riskWarnings({ conc, base: A.base, risk: R, corrInsights: P.correlationInsights(cm, w), recentVol: volOver(A.dr, 21), longVol: volOver(A.dr, 252), fundamentals }, A.limits);
}
function monitor(el, A) {
  const R = P.risk(A.dr, A.br, { rf: A.portfolio.risk_free });
  const W = warningsFor(A, R), L = A.limits;
  el.insertAdjacentHTML('beforeend', `<h2>Risk monitor</h2>
    <p class="small">${A.portfolio.objective ? 'Objective: ' + esc(A.portfolio.objective) + ' · ' : ''}Limits (portfolio settings override the defaults): position ${pctu(L.max_position, 0)}, sector ${pctu(L.max_sector, 0)}, country ${pctu(L.max_country, 0)}, foreign currency ${pctu(L.max_foreign_currency, 0)}, correlated cluster ${pctu(L.max_corr_cluster, 0)}, drawdown alert ${pct(L.drawdown_alert, 0)}, volatility spike ${L.vol_spike}× (1-month vs 1-year).</p>
    ${W.length ? `<div class="scroll"><table><thead><tr><th>Severity</th><th>Type</th><th>Finding</th></tr></thead><tbody>${W.map(x => `<tr><td>${badge(x.severity, x.severity === 'high' ? 'b-bad' : x.severity === 'medium' ? 'b-warn' : 'b-mute')}</td><td>${esc(x.kind)}</td><td>${esc(x.message)}</td></tr>`).join('')}</tbody></table></div>`
      : '<div class="note">No limit is breached and no deterioration signal is present on the available data.</div>'}
    <p class="small sect">Fundamental signals use Yahoo analyst data (unverified): next-year EPS consensus cuts, net downward revisions and negative earnings surprises. Volatility and drawdown need daily history; correlation needs 60 common days.</p>`);
}
async function factorData(A) {
  const legs = [...new Set(Object.values(P.FACTORS).flatMap(f => f.legs))];
  const files = Object.fromEntries(await Promise.all(legs.map(async s => [s, await getJ(`market/prices/${safe(s)}.json`)])));
  return P.factorReturns(Object.fromEntries(Object.entries(files).filter(([, f]) => f).map(([s, f]) => [s, f.bars.map(b => [b[0], b[5] ?? b[4]])])));
}
async function exposures(el, A) {
  const C = P.characteristics(A.open, A.profiles, A.prices, A.today);
  const from = fromOf(A, ST.period === 'all' ? 'all' : ST.period);
  const F = await factorData(A);
  const FE = P.factorExposures(A.dr, F, { from: fromOf(A, '1y') });
  const total = A.open.reduce((s, h) => s + Math.max(0, h.value || 0), 0) + (isNum(A.cashBase) ? A.cashBase : 0);
  const RC = P.riskContribution(Object.fromEntries(A.open.map(h => [h.symbol, total ? Math.max(0, h.value || 0) / total : 0])), holdingReturns(A), { from: fromOf(A, '1y') });
  const AT = P.attribution(A.vs, { from });
  const sc = (await getJ('scenarios.json'))?.scenarios || [];
  const cov = k => C.coverage[k] != null ? ` <span class="small">(${pctu(C.coverage[k], 0)} covered)</span>` : '';
  const bars = o => Object.entries(o || {}).sort((a, b) => b[1] - a[1]).map(([k, v]) => `<div class="hbar"><span>${esc(k)}</span><i style="width:${v * 100}%"></i><b>${pctu(v, 1)}</b></div>`).join('');
  el.insertAdjacentHTML('beforeend', `<h2>Exposures and attribution</h2>
    <div class="kpis">${kpi('P/E (trailing)', fmt(C.pe, 1) + cov('earnings_yield'))}${kpi('Forward P/E', fmt(C.forward_pe, 1))}${kpi('P/B', fmt(C.pb, 1) + cov('book_yield'))}${kpi('Dividend yield', pctu(C.dividend_yield, 2))}
      ${kpi('ROE (quality)', pctu(C.roe, 1) + cov('roe'))}${kpi('Operating margin', pctu(C.operating_margin, 1))}${kpi('Debt / equity', fmt(C.debt_to_equity, 2))}${kpi('Revenue growth', sp(C.revenue_growth))}${kpi('12-1 momentum', sp(C.momentum_12_1) + cov('momentum_12_1'))}${kpi('Beta (Yahoo)', fmt(C.beta))}</div>
    <p class="small">${esc(C.source)}. Multiples are averaged as yields (weighted earnings/book yield, inverted). Momentum is the return from 12 to 1 month ago.</p>
    <div class="grid g2 sect"><div><h3>Market capitalisation</h3>${bars(C.by_market_cap)}</div><div><h3>Cyclical / sensitive / defensive (Morningstar super-sectors)</h3>${bars(C.cyclical_defensive)}</div></div>
    <div class="sect"><h3>Factor exposures (last year, daily)</h3><div id="xfe"></div></div>
    <div class="sect"><h3>Contribution to risk (last year)</h3><div id="xrc"></div></div>
    <div class="sect"><h3>Contribution to return</h3>${periodSeg('xp')}<div id="xat"></div></div>
    <div class="sect"><h3>Macro sensitivity</h3><div id="xms"></div></div>
    <div class="sect"><h3>Scenario stress test (hypothetical)</h3><div id="xsc"></div></div>
    <div class="sect"><h3>Build your own scenario</h3><form class="panel form" id="xcf"></form><div id="xcr"></div></div>`);
  $('#xfe').innerHTML = FE.insufficient ? `<p class="small">${esc(FE.insufficient)}</p>`
    : `<div class="scroll"><table><thead><tr><th>Factor</th><th class="r">Beta</th><th class="r">t-stat</th><th>Reading</th></tr></thead><tbody>${FE.exposures.map(e => `<tr><td>${esc(e.label)}</td><td class="r">${fmt(e.beta)}</td><td class="r">${fmt(e.t, 1)}</td><td class="small">${Math.abs(e.t) < 2 ? 'not significant' : e.beta > 0 ? 'positive exposure' : 'negative exposure'}</td></tr>`).join('')}</tbody></table></div>
       <p class="small">${FE.observations} days ${esc(FE.period.join(' to '))} · R² ${fmt(FE.r_squared)} · ${esc(FE.method)}. Returns are in ${esc(A.base)}, so currency moves are part of the exposures. Interest-rate sensitivity: a +1 rates beta gains about the 7-10y Treasury ETF's return (≈ +7–8% per 1pp fall in yields).</p>`;
  $('#xrc').innerHTML = RC.insufficient ? `<p class="small">${esc(RC.insufficient)}</p>` : '';
  if (!RC.insufficient) { table($('#xrc'), [{ key: 'symbol', label: 'Holding' }, { key: 'weight', label: 'Weight', num: true, fmt: r => pctu(r.weight, 1) }, { key: 'standalone_vol', label: 'Own vol', num: true, fmt: r => pctu(r.standalone_vol, 1) },
      { key: 'component', label: 'Vol contribution', num: true, fmt: r => pctu(r.component, 2) }, { key: 'share', label: 'Share of risk', num: true, fmt: r => pctu(r.share, 1) }, { key: 'component_var95', label: '1-day VaR contribution', num: true, fmt: r => pctu(r.component_var95, 2) }], RC.rows, { sort: 'share' });
    $('#xrc').insertAdjacentHTML('beforeend', `<p class="small">Holdings volatility ${pctu(RC.portfolio_vol, 1)} (risky holdings only, ${pctu(RC.risky_weight, 0)} of value) · diversification ratio ${fmt(RC.diversification_ratio)} · ${RC.observations} common days · ${esc(RC.method)}.</p>`); }
  table($('#xat'), [{ key: 'symbol', label: 'Holding' }, { key: 'contribution', label: 'Contribution', num: true, fmt: r => sp(r.contribution, 2) }, { key: 'local', label: 'Local price', num: true, fmt: r => sp(r.local, 2) },
    { key: 'currency', label: 'Currency', num: true, fmt: r => sp(r.currency, 2) }], AT.rows, { sort: 'contribution' });
  $('#xat').insertAdjacentHTML('beforeend', `<p class="small">Sum ${pct(AT.total, 2)} · ${esc(AT.method)}.</p>`);
  $$('#xp [data-p]').forEach(b => b.onclick = () => { ST.period = b.dataset.p; window.MCViews.portfolio(); });
  if (FE.insufficient) $('#xsc').innerHTML = '<p class="small">Stress tests use the factor exposures above and appear once they can be estimated.</p>';
  else {
    const rows = sc.map(x => P.stressTest(FE.exposures, x, FE.cov)).map((r, i) => ({ ...r, mech: sc[i].mechanism, money: isNum(r.impact) ? r.impact * total : null }));
    table($('#xsc'), [{ key: 'label', label: 'Scenario' }, { key: 'impact', label: 'Portfolio impact', num: true, fmt: r => sp(r.impact, 1) },
      { key: 'band90', label: '± (90%, estimation)', num: true, fmt: r => isNum(r.band90) ? pctu(r.band90, 1) : '–' }, { key: 'money', label: A.base, num: true, fmt: r => signed(r.money, 0) },
      { key: 'mech', label: 'Transmission (model assumption)', fmt: r => `<span class="small">${esc(r.mech)}</span>` }], rows, { sort: 'impact' });
    $('#xsc').insertAdjacentHTML('beforeend', '<p class="small">Impact = Σ factor beta × scenario factor shock (docs/scenarios.json). The ± band covers only the statistical uncertainty of the betas (90%), not model error: real outcomes can fall far outside it. Hypothetical and linear: ignores non-linear moves, correlation breakdowns and company-specific news. Not a forecast; no probabilities.</p>');
    const MS = P.macroSensitivity(FE);
    table($('#xms'), [{ key: 'move', label: 'If…' }, { key: 'impact', label: 'Portfolio return', num: true, fmt: r => `${sp(r.impact, 2)}${isNum(r.band90) ? ` ± ${pctu(r.band90, 2)}` : ''}` },
      { key: 'significant', label: 'Evidence', fmt: r => r.significant ? 'statistically significant' : '<span class="small">not significant (|t| < 2)</span>' }], MS, {});
    $('#xms').insertAdjacentHTML('beforeend', '<p class="small">Each line holds the other factors constant (multiple regression on daily returns over the last year). Recession sensitivity: see the US recession scenario below; sector-rotation exposure: the growth factor and the cyclical/defensive split above.</p>');
    const fl = FE.exposures.map(e => e.factor), f = $('#xcf');
    f.innerHTML = fl.map(k => `<label>${esc(P.FACTORS[k]?.label || k)} (%) <input name="${k}" type="number" step="1" value="0"></label>`).join('') + '<div class="row"><button class="btn">Estimate impact</button><span class="small">Shocks are total returns of each factor proxy over your horizon.</span></div>';
    f.onsubmit = ev => { ev.preventDefault(); const d = Object.fromEntries(new FormData(f)); const shocks = Object.fromEntries(Object.entries(d).map(([k, v]) => [k, Number(v) / 100]).filter(([, v]) => v));
      const r = P.stressTest(FE.exposures, { id: 'custom', label: 'custom', shocks }, FE.cov);
      $('#xcr').innerHTML = r.impact == null ? '<p class="small">Enter at least one non-zero shock.</p>' : `<p><b>${sp(r.impact, 1)}</b> (${signed(r.impact * total, 0)} ${esc(A.base)}) ± ${pctu(r.band90, 1)} from beta uncertainty. ${r.parts.map(x => `${esc(x.factor)} ${sp(x.impact, 1)}`).join(' · ')}</p>`; };
    if (ST.scn) { try { const sc = JSON.parse(ST.scn); for (const [k, v] of Object.entries(sc)) if (f[k]) f[k].value = (v * 100).toFixed(2); f.requestSubmit(); $('#xcf').scrollIntoView(); } catch { /* ignore malformed */ } ST.scn = null; }
  }
}


async function optimise(el, A) {
  if (A.open.some(h => h.qty < 0)) el.insertAdjacentHTML('beforeend', `<div class="warnbox">This account holds short positions (${A.open.filter(h => h.qty < 0).map(h => esc(h.symbol)).join(', ')}). The optimisers here are long-only: their alternatives exclude the shorts and are not comparable to the current mix. Use them for the long book only.</div>`);
  const from = fromOf(A, '1y'), R = holdingReturns(A, from);
  const syms = A.open.map(h => h.symbol).filter(s => R[s]?.returns?.length > 60);
  const total = A.open.reduce((s, h) => s + Math.max(0, h.value || 0), 0) + (isNum(A.cashBase) ? A.cashBase : 0);
  const idx = (await getJ('companies/index.json'))?.companies || {};
  const eqf = await getJ('equity_forecasts.json');
  const mu = syms.map(s => idx[s]?.expected_base ?? null);
  el.insertAdjacentHTML('beforeend', `<h2>Optimise and what-if</h2>
    <p class="small">Constructions on the last year of daily returns, long-only, capped at your position limit (${pctu(A.limits.max_position, 0)}). Estimates are in-sample and noisy: optimised weights are <b>not</b> automatically better than simple allocations, and they ignore taxes. Expected returns come from the valuation model (company theses), labelled as model estimates; when any holding lacks one, max-Sharpe is not computed.</p>
    <div id="opt"></div><div class="sect"><h3>Proposed transaction impact</h3><form class="panel form" id="wif"><label>Symbol <input name="symbol" required list="wisyms"></label><datalist id="wisyms">${A.open.map(h => `<option>${esc(h.symbol)}</option>`).join('')}</datalist>
      <label>Amount (${esc(A.base)}, negative = sell) <input name="value" type="number" step="any" required></label><label>Cost (bp) <input name="cost" type="number" value="10"></label><div class="row"><button class="btn">Show impact</button></div></form><div id="wir"></div></div>
    <div class="sect grid g2"><div><h3>Currency risk and hedging</h3><div id="hed"></div></div><div><h3>Resilience by US growth phase</h3><div id="res"></div></div></div>`);
  if (syms.length < 2) $('#opt').innerHTML = '<p class="small">Needs at least two holdings with 60 days of common price history.</p>';
  else {
    const cv = P.covariance(R, syms, { from });
    if (cv.n < 60) $('#opt').innerHTML = `<p class="small">Only ${cv.n} common days of returns; at least 60 are needed.</p>`;
    else {
      const cap = Math.max(A.limits.max_position, 1 / syms.length + 1e-6);
      const cur = (() => { const v = syms.map(s => Math.max(0, A.open.find(h => h.symbol === s).value || 0)), t = v.reduce((a, b) => a + b, 0); return v.map(x => x / t); })();
      const muOk = mu.every(isNum);
      const full = P.alignedMatrix(R, syms), bt = P.estimatorBacktest(full.X, { cap });
      const lw = P.ledoitWolf(P.alignedMatrix(R, syms, from).X);
      const C = bt.estimator === 'ledoit_wolf' ? lw.cov : cv.cov;
      const sets = [['Current (holdings only)', cur], ['Equal weight', P.optimise(C, { method: 'equal_weight', cap })], ['Minimum variance', P.optimise(C, { method: 'min_variance', cap })],
        ['Risk parity', P.optimise(C, { method: 'risk_parity', cap })], ['Hierarchical risk parity', P.capSimplex(P.hrp(C), cap)],
        ...(muOk ? [['Max Sharpe (model returns)', P.optimise(C, { method: 'max_sharpe', cap, mu, rf: A.portfolio.risk_free })]] : [])];
      const st = sets.map(([n, w]) => ({ n, w, ...P.portfolioStats(w, muOk ? mu : null, C), tail: P.tailRisk(w, full.X.slice(-756)) }));
      $('#opt').innerHTML = `<div class="scroll"><table><thead><tr><th>Allocation</th>${syms.map(s => `<th class="r">${esc(s)}</th>`).join('')}<th class="r">Vol</th><th class="r">Exp. return</th><th class="r">Max weight</th><th class="r">HHI</th><th class="r">1-day ES 97.5%</th></tr></thead><tbody>
        ${st.map(r => `<tr><td>${esc(r.n)}</td>${r.w.map(x => `<td class="r">${pctu(x, 0)}</td>`).join('')}<td class="r">${pctu(r.vol, 1)}</td><td class="r">${r.expected == null ? '–' : pct(r.expected, 1)}</td><td class="r">${pctu(r.max_weight, 0)}</td><td class="r">${fmt(r.hhi, 2)}</td><td class="r">${pctu(r.tail.es, 2)}</td></tr>`).join('')}</tbody></table></div>
        <h3>Tail risk of the current allocation</h3><p class="small">Historical expected shortfall over the last ${st[0].tail.observations} common days: the average loss on the worst ${st[0].tail.tail_days} days. Contributions sum to the total and show which holdings drive losses in the tail, which can differ from volatility contributions.</p>
        <table><thead><tr><th>Holding</th><th class="r">Weight</th><th class="r">Contribution to ES</th><th class="r">Share of ES</th></tr></thead><tbody>${syms.map((s2, i) => `<tr><td>${esc(s2)}</td><td class="r">${pctu(cur[i], 0)}</td><td class="r">${pctu(st[0].tail.contributions[i], 2)}</td><td class="r">${pctu(st[0].tail.contributions[i] / st[0].tail.es, 0)}</td></tr>`).join('')}</tbody></table>
        <h3>Which covariance estimate? (walk-forward test)</h3>${bt.insufficient ? `<p class="small">${esc(bt.insufficient)}; the sample covariance is used.</p>` : `<table><thead><tr><th>Construction</th><th class="r">Realised vol</th><th class="r">Turnover / yr</th></tr></thead><tbody>${Object.entries(bt.results).map(([k, v]) => `<tr><td>${esc(k.replace(/_/g, ' '))}</td><td class="r">${pctu(v.realised_vol, 1)}</td><td class="r">${pctu(v.annual_turnover, 0)}</td></tr>`).join('')}</tbody></table>
        <p class="small">${bt.rebalances} monthly rebalances, ${bt.window}-day estimation window. In use: <b>${bt.estimator === 'ledoit_wolf' ? `Ledoit-Wolf shrinkage (intensity ${fmt(lw.shrinkage, 2)})` : 'sample covariance'}</b>. ${esc(bt.note)}</p>`}
        <p class="small">${cv.n} common days (${esc(cv.from)} to ${esc(cv.to)}). Risk-budget view: each row's risk contributions are on the Exposures tab for the current portfolio; risk parity equalises them. Simple benchmark: 60/40 SPY/IEF and your benchmark appear on the Performance tab.</p>`;
    }
  }
  const f = $('#wif');
  f.onsubmit = ev => { ev.preventDefault(); const d = Object.fromEntries(new FormData(f));
    const wNow = Object.fromEntries(A.open.map(h => [h.symbol, Math.max(0, h.value || 0) / total]));
    const Rw = { ...R }; const sym = d.symbol.toUpperCase();
    const res = P.whatIf(wNow, [{ symbol: sym, value: Number(d.value) }], Rw, { total, costBps: Number(d.cost), expected: Object.fromEntries(Object.keys({ ...wNow, [sym]: 1 }).map(s => [s, idx[s]?.expected_base ?? null]).filter(([, v]) => isNum(v))) });
    if (res.error) { $('#wir').innerHTML = `<div class="warnbox">${esc(res.error)}</div>`; return; }
    const row = (k, l, f2) => `<tr><td>${l}</td><td class="r">${f2(res.before[k])}</td><td class="r">${f2(res.after[k])}</td></tr>`;
    $('#wir').innerHTML = `<div class="scroll"><table><thead><tr><th></th><th class="r">Before</th><th class="r">After</th></tr></thead><tbody>${row('vol', 'Volatility (annual)', x => pctu(x, 1))}${row('max_drawdown', 'Max drawdown (1y history)', x => pct(x, 1))}
      ${row('max_weight', 'Largest weight', x => pctu(x, 1))}${row('hhi', 'Concentration (HHI of invested)', x => fmt(x, 3))}${row('expected', 'Expected return contribution (model)', x => x == null ? '–' : pct(x, 2))}${row('cash', 'Cash weight', x => pctu(x, 1))}</tbody></table></div>
      <p class="small">Transaction cost ≈ ${signed(-res.transaction_cost, 0)} ${esc(A.base)} (${pctu(res.cost_pct, 2)}). ${res.after.missing?.length ? `No price history for ${res.after.missing.map(esc).join(', ')} (excluded from risk). ` : ''}Factor and macro exposure changes: apply the trade and see Exposures. ${esc(res.note)}.</p>`; };
  const foreign = A.open.filter(h => P.unitOf(h.currency)[0] !== P.unitOf(A.base)[0]).reduce((s, h) => s + Math.max(0, h.value || 0), 0) / (total || 1);
  const ca = await getJ('cross_asset.json');
  const carry = (ca?.fx || []).find(x => x.currency === A.base)?.carry_vs_usd;
  const H = P.hedgeAnalysis(A.vs, { foreignWeight: foreign, carryCost: isNum(carry) ? Math.abs(carry) / 100 : null });
  $('#hed').innerHTML = H.insufficient ? `<p class="small">${esc(H.insufficient)}</p>` : `<dl class="kv"><dt>Foreign-currency weight</dt><dd>${pctu(foreign, 0)}</dd><dt>Volatility unhedged</dt><dd>${pctu(H.vol_unhedged, 1)}</dd><dt>Volatility fully hedged</dt><dd>${pctu(H.vol_hedged, 1)}</dd>
    <dt>Hedge cost (approx.)</dt><dd>${H.hedge_cost_annual == null ? 'n/a (rate differential unavailable)' : pctu(H.hedge_cost_annual, 2) + ' a year'}</dd></dl><p class="small">${esc(H.note)}.</p>`;
  const cli = eqf ? null : null, fcj = await getJ('forecasts.json');
  const hist = fcj?.economies?.USA?.monthly?.CLI?.history || [];
  const ph = {}; for (let i = 3; i < hist.length; i++) { const lv = hist[i][1], d3 = lv - hist[i - 3][1]; const [y, m] = hist[i][0].split('-').map(Number); const k = new Date(Date.UTC(y, m - 1 + 2, 1)).toISOString().slice(0, 7);
    ph[k] = lv >= 100 ? (d3 >= 0 ? 'expansion' : 'slowdown') : (d3 >= 0 ? 'recovery' : 'contraction'); }
  const RR = P.regimeResilience(A.dr, d => ph[d.slice(0, 7)]);
  $('#res').innerHTML = Object.keys(RR).length ? `<dl class="kv">${Object.entries(RR).map(([k, v]) => `<dt>${esc(k)}</dt><dd>${pct(v.annual_return, 1)} (vol ${pctu(v.annual_vol, 0)}, ${v.days} days)</dd>`).join('')}</dl><p class="small">Phase known on each day (OECD CLI, 2-month lag; last 3 years). Short histories make this descriptive only.</p>` : '<p class="small">Not enough overlap between your history and the recorded phases.</p>';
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
  const C = P.concentration(A.open.map(h => ({ ...h, value: h.value ?? null, region: regionOf(h.country) })), lt);
  if (C && (C.short_share || C.unvalued.length)) el.insertAdjacentHTML('beforeend', `<p class="small">Weights are signed shares of gross exposure (${fmt(C.gross, 0)} ${esc(A.base)}): long ${pctu(C.long_share, 1)}, short ${pctu(C.short_share, 1)}; sector, country and currency buckets are net. ${C.unvalued.length ? `Not included (no valuation): ${C.unvalued.map(esc).join(', ')}.` : ''}</p>`);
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
  // the central news intelligence feed (docs/news.json) first: deduplicated, entity-linked and classified; raw Yahoo news as fallback
  const ni = await getJ('news.json');
  for (const n of ni?.items || []) { const k = n.url; if (k && !seen.has(k)) { seen.add(k); items.push({ ...n, related: [...new Set([...(n.companies || []), ...(n.related || [])])] }); } }
  if (!ni) { const mk = await getJ('market/news.json'); for (const n of mk?.items || []) { const k = n.id || n.url; if (k && !seen.has(k)) { seen.add(k); items.push(n); } } }
  return P.rankNews(items, Object.fromEntries(A.open.map(h => [h.symbol, h.weight || 0])), new Date().toISOString());
}
async function news(el, A) {
  const n = await rankedNews(A);
  el.insertAdjacentHTML('beforeend', `<h2>Portfolio news</h2><p class="small">Ranked by the portfolio weight of the companies a story mentions, decaying with age (3-day half-life scale). Source: Yahoo Finance news; links open the original article.</p>
    ${n.slice(0, 60).map(x => `<article class="newsitem"><a href="${esc(x.url)}" target="_blank" rel="noopener noreferrer"><b>${esc(x.title)}</b></a><div class="small">${esc(x.publisher || '')} · ${esc(fmtET(x.published || ''))} · ${esc((x.related || []).filter(s => A.syms.includes(s)).join(', '))} · ${esc([...new Set((x.related || []).map(s => A.syms.includes(s) ? A.meta(s).sector : null).filter(Boolean))].join(', '))}</div></article>`).join('') || '<p class="small">No news for your holdings yet.</p>'}`);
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
      <label>Split ratio <input name="ratio" type="number" step="any" min="0" placeholder="2 = 2-for-1, 0.1 = 1-for-10" value="${t?.ratio ?? ''}" title="split / reverse split only"></label>
      <label>To currency <input name="to_currency" maxlength="3" placeholder="fx only" value="${esc(t?.to_currency || '')}"></label>
      <label>To amount <input name="to_amount" type="number" step="any" min="0" placeholder="fx only" value="${t?.to_amount ?? ''}"></label>
      <label class="wide">Note <input name="note" maxlength="500" value="${esc(t?.note || '')}"></label>
      <div class="row"><button class="btn">${t ? 'Save changes' : 'Add'}</button>${t ? '<button type="button" class="btn ghost" id="txc">Cancel edit</button>' : ''}</div><div id="txerr" class="wide"></div></form>
    <div class="row sect"><label class="btn ghost">Import CSV<input type="file" id="csvf" accept=".csv,text/csv" hidden></label><a class="btn ghost" href="/api/portfolios/${p.id}/export" download>Export CSV</a>
      <span class="small">CSV columns: date, type, symbol, quantity, price, amount, fee, currency, fx_rate, ratio, to_currency, to_amount, note. Use type <b>opening</b> to import existing holdings at their cost; <b>split</b> needs ratio; <b>fx</b> needs currency, amount, to_currency, to_amount.</span></div>
    <details class="sect"><summary>Instrument details (name, exchange, type, notes, manual price for unlisted or delisted securities)</summary>
      <form class="panel form" id="inf"><label>Symbol <input name="symbol" required list="insyms"></label><datalist id="insyms">${A.syms.map(x => `<option>${esc(x)}</option>`).join('')}</datalist>
        <label>Name <input name="name" maxlength="120"></label><label>Exchange <input name="exchange" maxlength="40"></label><label>Security type <input name="security_type" maxlength="30" placeholder="equity, ETF, bond, fund"></label>
        <label>Currency <input name="currency" maxlength="3"></label><label>Manual price <input name="manual_price" type="number" step="any" min="0" title="used only when Yahoo has no price; always labelled manual"></label>
        <label>Price date <input name="manual_price_date" type="date"></label><label class="wide">Notes <input name="notes" maxlength="1000"></label>
        <div class="row"><button class="btn">Save details</button></div><div id="inerr" class="wide"></div></form>
      <div id="intab"></div></details>
    <div id="txt" class="sect"></div><p class="small">Every change is checked against the whole ledger (no sale larger than the position at that date) and kept in an audit log.</p>`);
  const f = $('#txf');
  f.onsubmit = async ev => {
    ev.preventDefault();
    const d = Object.fromEntries([...new FormData(f)].filter(([, v]) => v !== ''));
    for (const k of ['quantity', 'price', 'amount', 'fee', 'fx_rate', 'ratio', 'to_amount']) if (d[k] != null) d[k] = Number(d[k]);
    const errs = P.validateTxn({ ...d, symbol: d.symbol?.toUpperCase() });
    if (errs.length) { $('#txerr').innerHTML = `<div class="warnbox">${errs.map(esc).join('<br>')}</div>`; return; }
    try { await api(t ? `/transactions/${t.id}` : `/portfolios/${p.id}/transactions`, { method: t ? 'PATCH' : 'POST', body: JSON.stringify(d) }); ST.editing = null; window.MCViews.portfolio(); }
    catch (e) { $('#txerr').innerHTML = `<div class="warnbox">${esc(e.message)}${e.details ? '<br>' + [].concat(e.details).map(esc).join('<br>') : ''}</div>`; }
  };
  if (t) $('#txc').onclick = () => { ST.editing = null; window.MCViews.portfolio(); };
  const inf = $('#inf');
  inf.symbol.onchange = () => { const u = A.inst[inf.symbol.value.toUpperCase()] || {}; for (const k of ['name', 'exchange', 'security_type', 'currency', 'manual_price', 'manual_price_date', 'notes']) inf[k].value = u[k] ?? ''; };
  inf.onsubmit = async ev => { ev.preventDefault(); const d = Object.fromEntries(new FormData(inf));
    try { await api(`/instruments/${encodeURIComponent(d.symbol.toUpperCase())}`, { method: 'PUT', body: JSON.stringify(d) }); window.MCViews.portfolio(); }
    catch (e) { $('#inerr').innerHTML = `<div class="warnbox">${esc(e.message)}</div>`; } };
  const il = Object.values(A.inst);
  if (il.length) table($('#intab'), [{ key: 'symbol', label: 'Symbol' }, { key: 'name', label: 'Name' }, { key: 'exchange', label: 'Exchange' }, { key: 'security_type', label: 'Type' },
    { key: 'manual_price', label: 'Manual price', num: true, fmt: r => r.manual_price ? `${fmt(r.manual_price)} (${esc(r.manual_price_date)})` : '–' }, { key: 'notes', label: 'Notes', fmt: r => `<span class="small">${esc(r.notes || '')}</span>` }], il, { sort: 'symbol' });
  $('#csvf').onchange = async e => { const file = e.target.files[0]; if (!file) return;
    try { const r = await api(`/portfolios/${p.id}/import`, { method: 'POST', body: await file.text(), headers: { 'content-type': 'text/csv' } }); flash(`Imported ${r.transactions.length} transactions.`, 'note'); window.MCViews.portfolio(); }
    catch (er) { flash(er.message + (er.details ? ': ' + [].concat(er.details).slice(0, 5).join('; ') : ''), 'warnbox'); } };
  table($('#txt'), [{ key: 'date', label: 'Date' }, { key: 'type', label: 'Type' }, { key: 'symbol', label: 'Symbol', fmt: r => esc(r.symbol || '') },
    { key: 'quantity', label: 'Qty', num: true, fmt: r => fmt(r.quantity, 4) }, { key: 'price', label: 'Price', num: true, fmt: r => fmt(r.price) }, { key: 'amount', label: 'Amount', num: true, fmt: r => fmt(r.amount) },
    { key: 'fee', label: 'Fee', num: true, fmt: r => fmt(r.fee) }, { key: 'currency', label: 'Ccy', fmt: r => esc(r.currency || '') + (r.type === 'fx' ? ` → ${fmt(r.to_amount)} ${esc(r.to_currency || '')}` : r.type === 'split' ? ` ratio ${r.ratio}` : '') }, { key: 'note', label: 'Note', fmt: r => `<span class="small">${esc(r.note || '')}</span>` },
    { key: 'act', label: '', fmt: r => `<button class="chip" data-ed="${r.id}">Edit</button> <button class="chip danger" data-del="${r.id}">${ST.confirm === 't' + r.id ? 'Confirm' : 'Delete'}</button>` }],
    A.txns, { sort: 'date' });
  $$('#txt [data-ed]').forEach(b => b.onclick = () => { ST.editing = +b.dataset.ed; window.MCViews.portfolio(); });
  $$('#txt [data-del]').forEach(b => b.onclick = async () => { const id = +b.dataset.del;
    if (ST.confirm !== 't' + id) { ST.confirm = 't' + id; b.textContent = 'Confirm'; return; }
    try { await api(`/transactions/${id}`, { method: 'DELETE' }); ST.confirm = null; window.MCViews.portfolio(); } catch (e) { flash(e.message + (e.details ? ': ' + [].concat(e.details).join('; ') : ''), 'warnbox'); } });
}

window.MCViews.portfolio = (arg, params) => render(arg, params || new URLSearchParams(location.hash.split('?')[1] || ''));
dispatchEvent(new CustomEvent('mc:view-registered', { detail: 'portfolio' }));
