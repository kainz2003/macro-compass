/* Macro Compass portfolio core: transaction accounting and analytics. One implementation, used by the browser
   (portfolio UI), the server API (validation) and the test suite. Pure functions; no I/O.

   Accounting: average cost (adjusted cost base): a sale realises proceeds - fees - qty * average cost; the average
   cost of the remaining shares is unchanged. Splits come from the price data: Yahoo closes are split-adjusted, so every
   transaction quantity is multiplied by the product of split ratios dated after it (cost is unchanged).
   Currencies: an instrument's quote currency (GBp/ZAc/ILA are minor units) is converted to the portfolio's base
   currency with XXXUSD daily rates. Missing prices are carried forward and flagged; never zero. */

export const TYPES = ['buy', 'sell', 'dividend', 'deposit', 'withdrawal', 'fee', 'transfer_in', 'interest'];
const MINOR = { GBp: ['GBP', 0.01], GBX: ['GBP', 0.01], ZAc: ['ZAR', 0.01], ILA: ['ILS', 0.01] };
export const unitOf = c => MINOR[c] || [c || 'USD', 1];
const isNum = v => typeof v === 'number' && Number.isFinite(v);
const DAY = 864e5;

/* ------------------------------------------------------------------ validation */
export function validateTxn(t) {
  const e = [];
  if (!TYPES.includes(t.type)) e.push('type must be one of ' + TYPES.join(', '));
  if (!/^\d{4}-\d{2}-\d{2}$/.test(t.date || '') || isNaN(Date.parse(t.date))) e.push('date must be YYYY-MM-DD');
  const needsSym = ['buy', 'sell', 'dividend', 'transfer_in'].includes(t.type);
  if (needsSym && !/^[A-Za-z0-9.^=_-]{1,20}$/.test(t.symbol || '')) e.push('symbol required (Yahoo symbol, e.g. AAPL, SHOP.TO, 7203.T)');
  if (['buy', 'sell', 'transfer_in'].includes(t.type)) {
    if (!(isNum(t.quantity) && t.quantity > 0)) e.push('quantity must be > 0');
    if (!(isNum(t.price) && t.price >= 0)) e.push('price must be >= 0');
  } else if (!(isNum(t.amount) && t.amount > 0) && t.type !== 'fee') e.push('amount must be > 0');
  if (t.type === 'fee' && !(isNum(t.amount) && t.amount > 0) && !(isNum(t.fee) && t.fee > 0)) e.push('fee amount must be > 0');
  if (t.fee != null && !(isNum(t.fee) && t.fee >= 0)) e.push('fee must be >= 0');
  if (t.fx_rate != null && !(isNum(t.fx_rate) && t.fx_rate > 0)) e.push('fx_rate must be > 0');
  if (t.currency != null && !/^[A-Za-z]{3}$/.test(t.currency)) e.push('currency must be a 3-letter code');
  return e;
}

/* ------------------------------------------------------------------ series helpers */
export function seriesAt(series, date) {          // last observation on or before date: [value, age_days] or null
  if (!series || !series.length) return null;
  let lo = 0, hi = series.length - 1, k = -1;
  while (lo <= hi) { const m = (lo + hi) >> 1; if (series[m][0] <= date) { k = m; lo = m + 1; } else hi = m - 1; }
  if (k < 0) return null;
  return [series[k][1], Math.round((Date.parse(date) - Date.parse(series[k][0])) / DAY)];
}
export function splitFactor(splits, afterDate) {
  return (splits || []).filter(([d]) => d > afterDate).reduce((f, [, r]) => f * r, 1);
}
export function fxToBase(fx, ccy, base, date) {     // multiplier: 1 unit of ccy -> base
  const [c, m] = unitOf(ccy); const [b] = unitOf(base);
  if (c === b) return m;
  const toUsd = k => k === 'USD' ? [1, 0] : seriesAt(fx[k], date);
  const a = toUsd(c), z = toUsd(b);
  if (!a || !z || !a[0] || !z[0]) return null;
  return m * a[0] / z[0];
}

/* ------------------------------------------------------------------ ledger */
export function ledger(txns, ctx = {}) {
  const { splits = {}, base = 'USD', fx = {}, ccyOf = () => base } = ctx;
  const pos = {}, cash = {}, flows = [], errors = [];
  const sorted = [...txns].sort((a, b) => a.date < b.date ? -1 : a.date > b.date ? 1 : (a.id || 0) - (b.id || 0));
  const addCash = (c, v) => { cash[c] = (cash[c] || 0) + v; };
  for (const t of sorted) {
    const c = t.currency || (t.symbol ? ccyOf(t.symbol) : base);
    const fee = t.fee || 0;
    const rate = t.fx_rate || fxToBase(fx, c, base, t.date);
    const p = t.symbol ? (pos[t.symbol] ||= { symbol: t.symbol, currency: c, qty: 0, cost: 0, costBase: 0, realised: 0, realisedBase: 0, dividends: 0, dividendsBase: 0, fees: 0, opened: t.date }) : null;
    const f = t.symbol ? splitFactor(splits[t.symbol], t.date) : 1;
    if (t.type === 'buy' || t.type === 'transfer_in') {
      const q = t.quantity * f, cost = t.quantity * t.price + fee;
      p.qty += q; p.cost += cost; p.costBase += rate ? cost * rate : NaN; p.fees += fee;
      if (t.type === 'buy') addCash(c, -cost); else flows.push({ date: t.date, amount: rate ? (t.quantity * t.price) * rate : null, kind: 'transfer_in' });
    } else if (t.type === 'sell') {
      const q = t.quantity * f;
      if (q > p.qty + 1e-9) { errors.push({ id: t.id, error: `sell of ${t.quantity} ${t.symbol} on ${t.date} exceeds the ${+(p.qty / f).toFixed(6)} held` }); continue; }
      const avg = p.cost / p.qty, avgB = p.costBase / p.qty, proceeds = t.quantity * t.price - fee;
      p.realised += proceeds - q * avg; p.realisedBase += rate ? proceeds * rate - q * avgB : NaN;
      p.cost -= q * avg; p.costBase -= q * avgB; p.qty -= q; p.fees += fee;
      if (p.qty < 1e-9) { p.qty = 0; p.cost = 0; p.costBase = 0; }
      addCash(c, proceeds);
    } else if (t.type === 'dividend') {
      p.dividends += t.amount - fee; p.dividendsBase += rate ? (t.amount - fee) * rate : NaN; addCash(c, t.amount - fee);
    } else if (t.type === 'interest') addCash(c, t.amount);
    else if (t.type === 'deposit') { addCash(c, t.amount); flows.push({ date: t.date, amount: rate ? t.amount * rate : null, kind: 'deposit' }); }
    else if (t.type === 'withdrawal') { addCash(c, -t.amount); flows.push({ date: t.date, amount: rate ? -t.amount * rate : null, kind: 'withdrawal' }); }
    else if (t.type === 'fee') addCash(c, -(t.amount || fee));
  }
  return { positions: pos, cash, flows, errors };
}

/* ------------------------------------------------------------------ valuation through time */
export function valueSeries(txns, ctx) {
  const { prices = {}, splits = {}, fx = {}, base = 'USD', ccyOf = () => base, end } = ctx;
  if (!txns.length) return { dates: [], values: [], flows: [], gaps: [] };
  const start = [...txns].map(t => t.date).sort()[0];
  const cal = new Set();
  Object.values(prices).forEach(s => s.forEach(([d]) => { if (d >= start && (!end || d <= end)) cal.add(d); }));
  txns.forEach(t => cal.add(t.date));
  const dates = [...cal].sort();
  const byDate = {}; txns.forEach(t => (byDate[t.date] ||= []).push(t));
  const values = [], flows = [], gaps = [];
  let applied = [];
  for (const d of dates) {
    applied = applied.concat(byDate[d] || []);
    const L = ledger(applied, { splits, base, fx, ccyOf });
    let v = 0, missing = [];
    for (const p of Object.values(L.positions)) {
      if (p.qty <= 0) continue;
      const px = seriesAt(prices[p.symbol], d), r = fxToBase(fx, p.currency, base, d);
      if (!px || r == null) { missing.push(p.symbol); continue; }
      if (px[1] > 5) gaps.push({ date: d, symbol: p.symbol, stale_days: px[1] });
      v += p.qty * px[0] * r;
    }
    for (const [c, amt] of Object.entries(L.cash)) { const r = fxToBase(fx, c, base, d); if (r == null) missing.push('cash ' + c); else v += amt * r; }
    values.push(missing.length ? null : v);
    if (missing.length) gaps.push({ date: d, missing });
    flows.push((byDate[d] || []).reduce((s, t) => {
      if (!['deposit', 'withdrawal', 'transfer_in'].includes(t.type)) return s;
      const c = t.currency || (t.symbol ? ccyOf(t.symbol) : base), r = t.fx_rate || fxToBase(fx, c, base, d);
      const a = t.type === 'transfer_in' ? t.quantity * t.price : t.type === 'deposit' ? t.amount : -t.amount;
      return s + (r == null ? NaN : a * r);
    }, 0));
  }
  return { dates, values, flows, gaps };
}

/* ------------------------------------------------------------------ returns */
export function twrDaily(vs) {                      // daily returns, flows treated as end-of-day
  const r = [], d = [];
  for (let i = 1; i < vs.values.length; i++) {
    const a = vs.values[i - 1], b = vs.values[i], f = vs.flows[i];
    if (a == null || b == null || !isNum(f) || a <= 0) continue;
    r.push((b - f) / a - 1); d.push(vs.dates[i]);
  }
  return { dates: d, returns: r };
}
export const compound = rs => rs.reduce((g, x) => g * (1 + x), 1) - 1;
export function periodReturns(dr, asOf) {
  const end = asOf || dr.dates[dr.dates.length - 1];
  if (!end) return {};
  const back = (days) => new Date(Date.parse(end) - days * DAY).toISOString().slice(0, 10);
  const win = { '1d': null, '1w': back(7), '1m': back(30), '3m': back(91), ytd: end.slice(0, 4) + '-01-01', '1y': back(365), '3y': back(1095), '5y': back(1826) };
  const out = {};
  for (const [k, from] of Object.entries(win)) {
    if (k === '1d') { out[k] = dr.returns.length ? dr.returns[dr.returns.length - 1] : null; continue; }
    if (!dr.dates.length || dr.dates[0] > from) { out[k] = null; continue; }      // history shorter than the window
    out[k] = compound(dr.returns.filter((_, i) => dr.dates[i] > from));
  }
  out.inception = compound(dr.returns);
  const yrs = dr.dates.length ? (Date.parse(end) - Date.parse(dr.dates[0])) / (365.25 * DAY) : 0;
  out.annualised = yrs >= 1 ? Math.pow(1 + out.inception, 1 / yrs) - 1 : null;     // not annualised under one year
  return out;
}
export function xirr(cfs) {                        // [{date, amount}] investor perspective: contributions negative
  const c = cfs.filter(x => isNum(x.amount) && x.amount !== 0);
  if (!c.some(x => x.amount < 0) || !c.some(x => x.amount > 0)) return null;
  const t0 = Date.parse(c[0].date);
  // solve in log space g = ln(1 + r) so very short spans (huge annualised rates) still bracket
  const npv = g => c.reduce((s, x) => s + x.amount * Math.exp(-g * (Date.parse(x.date) - t0) / (365.25 * DAY)), 0);
  let lo = -20, hi = 200;
  if (npv(lo) * npv(hi) > 0) return null;
  for (let i = 0; i < 200; i++) { const m = (lo + hi) / 2; if (npv(lo) * npv(m) <= 0) hi = m; else lo = m; }
  return Math.expm1((lo + hi) / 2);
}
export function mwr(vs) {
  const last = vs.values.length - 1;
  if (last < 0 || vs.values[last] == null) return null;
  const cfs = vs.dates.map((d, i) => ({ date: d, amount: -(vs.flows[i] || 0) })).filter(x => x.amount);
  cfs.push({ date: vs.dates[last], amount: vs.values[last] });
  const days = Math.round((Date.parse(vs.dates[last]) - Date.parse(vs.dates[0])) / DAY);
  // annualised IRR; the UI shows it only for spans of at least a year (shorter spans annualise to misleading numbers)
  return { irr: xirr(cfs), days, annualisable: days >= 365 };
}

/* ------------------------------------------------------------------ risk */
const mean = a => a.reduce((s, x) => s + x, 0) / a.length;
const sd = a => { const m = mean(a); return Math.sqrt(a.reduce((s, x) => s + (x - m) ** 2, 0) / (a.length - 1)); };
export function align(a, b) {                      // {dates, returns} pairs -> overlapping arrays
  const mb = new Map(b.dates.map((d, i) => [d, b.returns[i]]));
  const x = [], y = [], d = [];
  a.dates.forEach((dt, i) => { if (mb.has(dt)) { x.push(a.returns[i]); y.push(mb.get(dt)); d.push(dt); } });
  return { x, y, dates: d };
}
export function returnsFromPrices(series) {
  const d = [], r = [];
  for (let i = 1; i < (series || []).length; i++) if (series[i - 1][1] > 0 && isNum(series[i][1])) { d.push(series[i][0]); r.push(series[i][1] / series[i - 1][1] - 1); }
  return { dates: d, returns: r };
}
export function drawdowns(rs, dates) {
  let peak = 1, g = 1, mdd = 0, ddStart = null, longest = 0, curStart = null, recovery = null, troughAt = null, mddPeakAt = null;
  rs.forEach((x, i) => {
    g *= 1 + x;
    if (g >= peak) {
      if (curStart != null) { longest = Math.max(longest, i - curStart); if (troughAt != null && mddPeakAt === curStart && recovery == null) recovery = i - troughAt; }
      peak = g; curStart = null;
    } else {
      if (curStart == null) curStart = i;
      const dd = g / peak - 1;
      if (dd < mdd) { mdd = dd; troughAt = i; mddPeakAt = curStart; recovery = null; ddStart = dates ? dates[curStart] : curStart; }
    }
  });
  const current = g / peak - 1;
  return { max_drawdown: mdd, current_drawdown: current, max_drawdown_start: ddStart, longest_drawdown_days: Math.max(longest, curStart != null ? rs.length - curStart : 0),
           recovery_days: recovery, current_drawdown_days: curStart != null ? rs.length - curStart : 0 };
}
export const MIN_OBS = 63;                          // ~3 months of daily returns before ratios are shown
export function risk(pr, br, opts = {}) {
  const P = opts.periods || 252, rfA = opts.rf ?? 0.0, rf = Math.pow(1 + rfA, 1 / P) - 1, min = opts.minObs ?? MIN_OBS;
  const r = pr.returns, n = r.length;
  const out = { observations: n, period: n ? [pr.dates[0], pr.dates[n - 1]] : null, annualisation: P, risk_free_annual: rfA,
                method: 'daily returns; volatility = sd * sqrt(252); Sharpe = (mean - rf) / sd * sqrt(252); Sortino uses downside deviation below rf; VaR/CVaR historical 95% one-day' };
  if (n < min) return { ...out, insufficient: `needs at least ${min} daily returns (has ${n})` };
  const ex = r.map(x => x - rf), dn = ex.map(x => Math.min(0, x));
  const vol = sd(r), dd = Math.sqrt(dn.reduce((s, x) => s + x * x, 0) / n);
  const annRet = Math.pow(1 + compound(r), P / n) - 1;
  const D = drawdowns(r, pr.dates);
  const sorted = [...r].sort((a, b) => a - b), k = Math.max(1, Math.floor(0.05 * n));
  Object.assign(out, { annualised_return: annRet, volatility: vol * Math.sqrt(P), downside_deviation: dd * Math.sqrt(P),
    sharpe: vol ? mean(ex) / vol * Math.sqrt(P) : null, sortino: dd ? mean(ex) / dd * Math.sqrt(P) : null,
    calmar: D.max_drawdown < 0 ? annRet / -D.max_drawdown : null, ...D, var_95: -sorted[k - 1], cvar_95: -mean(sorted.slice(0, k)) });
  if (br) {
    const { x, y } = align(pr, br);
    if (x.length >= min) {
      const mx = mean(x), my = mean(y);
      const cov = x.reduce((s, v, i) => s + (v - mx) * (y[i] - my), 0) / (x.length - 1), vy = sd(y) ** 2;
      const beta = cov / vy, active = x.map((v, i) => v - y[i]), te = sd(active);
      const corr = cov / (sd(x) * sd(y));
      Object.assign(out, { benchmark_observations: x.length, beta, alpha: (mean(x) - rf - beta * (my - rf)) * P, r_squared: corr * corr,
        tracking_error: te * Math.sqrt(P), information_ratio: te ? mean(active) / te * Math.sqrt(P) : null, active_return: mean(active) * P,
        treynor: beta ? (mean(x) - rf) * P / beta : null, correlation: corr });
    } else out.benchmark_insufficient = `needs ${min} overlapping daily returns with the benchmark (has ${x.length})`;
  }
  return out;
}
export function rolling(pr, br, win = 63, opts = {}) {
  const out = [];
  for (let i = win; i <= pr.returns.length; i++) {
    const sl = { dates: pr.dates.slice(i - win, i), returns: pr.returns.slice(i - win, i) };
    const m = risk(sl, br, { ...opts, minObs: Math.min(win, 20) });
    out.push({ date: sl.dates[win - 1], sharpe: m.sharpe ?? null, sortino: m.sortino ?? null, beta: m.beta ?? null, volatility: m.volatility ?? null });
  }
  return out;
}

/* ------------------------------------------------------------------ correlation */
export function pearson(x, y) {
  if (x.length < 3) return null;
  const mx = mean(x), my = mean(y);
  let a = 0, b = 0, c = 0;
  for (let i = 0; i < x.length; i++) { a += (x[i] - mx) * (y[i] - my); b += (x[i] - mx) ** 2; c += (y[i] - my) ** 2; }
  return b && c ? a / Math.sqrt(b * c) : null;
}
export function correlationMatrix(rets, opts = {}) {    // rets: {sym: {dates, returns}}
  const syms = Object.keys(rets), from = opts.from || '0000', min = opts.minObs ?? 20;
  const cut = s => ({ dates: s.dates.filter(d => d >= from), returns: s.returns.filter((_, i) => s.dates[i] >= from) });
  const C = syms.map(a => syms.map(b => {
    if (a === b) return 1;
    const { x, y } = align(cut(rets[a]), cut(rets[b]));
    return x.length >= min ? pearson(x, y) : null;
  }));
  return { symbols: syms, matrix: C };
}
export function correlationInsights(cm, weights, toPortfolio = {}, hi = 0.8, div = 0.3) {
  const pairs = [];
  cm.symbols.forEach((a, i) => cm.symbols.forEach((b, j) => { if (j > i && cm.matrix[i][j] != null) pairs.push({ a, b, corr: cm.matrix[i][j], combined_weight: (weights[a] || 0) + (weights[b] || 0) }); }));
  const high = pairs.filter(p => p.corr >= hi).sort((p, q) => q.combined_weight - p.combined_weight);
  const diversifiers = Object.entries(toPortfolio).filter(([, c]) => c != null && c < div).map(([s, c]) => ({ symbol: s, corr_to_portfolio: c }));
  // hidden concentration: weight of holdings that move together (union of highly correlated pairs)
  const linked = new Set(high.flatMap(p => [p.a, p.b]));
  return { highly_correlated: high, diversifiers, correlated_cluster_weight: [...linked].reduce((s, x) => s + (weights[x] || 0), 0) };
}

/* ------------------------------------------------------------------ concentration */
export function concentration(holdings, lookThrough = {}) {
  /* holdings: [{symbol, value, sector, country, currency, assetClass}]; lookThrough: {ETF: {holdings: [{symbol, weight, sector, country}], other_weight}}
     ETF look-through replaces an ETF's value by its constituents (top holdings) plus an "other (ETF residual)" bucket, and
     merges constituents with direct holdings by symbol, so nothing is counted twice. */
  const tot = holdings.reduce((s, h) => s + (h.value > 0 ? h.value : 0), 0);
  if (!tot) return null;
  const w = holdings.map(h => ({ ...h, weight: h.value / tot })).sort((a, b) => b.weight - a.weight);
  const by = key => w.reduce((m, h) => { const k = h[key] || 'unknown'; m[k] = (m[k] || 0) + h.weight; return m; }, {});
  const hhi = w.reduce((s, h) => s + h.weight ** 2, 0);
  const lt = {};
  for (const h of w) {
    const L = lookThrough[h.symbol];
    if (!L || !L.holdings?.length) { lt[h.symbol] = (lt[h.symbol] || 0) + h.weight; continue; }
    let covered = 0;
    for (const c of L.holdings) { lt[c.symbol] = (lt[c.symbol] || 0) + h.weight * c.weight; covered += c.weight; }
    lt[`${h.symbol} (other holdings)`] = (lt[`${h.symbol} (other holdings)`] || 0) + h.weight * Math.max(0, 1 - covered);
  }
  const ltSorted = Object.entries(lt).sort((a, b) => b[1] - a[1]);
  return { total: tot, weights: w.map(h => ({ symbol: h.symbol, weight: h.weight })), largest: w[0].weight,
           top5: w.slice(0, 5).reduce((s, h) => s + h.weight, 0), top10: w.slice(0, 10).reduce((s, h) => s + h.weight, 0),
           hhi, effective_n: 1 / hhi, by_sector: by('sector'), by_industry: by('industry'), by_country: by('country'), by_region: by('region'),
           by_currency: by('currency'), by_asset_class: by('assetClass'), look_through: ltSorted.slice(0, 25),
           look_through_hhi: ltSorted.filter(([k]) => !k.endsWith('(other holdings)')).reduce((s, [, x]) => s + x * x, 0),
           flags: [w[0].weight > 0.2 && `largest position ${(w[0].weight * 100).toFixed(1)}% of the portfolio`,
                   1 / hhi < 8 && `effective number of holdings ${(1 / hhi).toFixed(1)}`].filter(Boolean) };
}

/* ------------------------------------------------------------------ earnings, events, news relevance */
export function earningsExposure(holdings, nextEarnings, today, windowDays = 30) {
  const tot = holdings.reduce((s, h) => s + Math.max(0, h.value), 0) || 1;
  const t0 = Date.parse(today), rows = [];
  for (const h of holdings) {
    const e = nextEarnings[h.symbol];
    if (!e?.date) continue;
    const days = Math.round((Date.parse(e.date) - t0) / DAY);
    if (days < 0 || days > windowDays) continue;
    rows.push({ symbol: h.symbol, date: e.date, days, weight: Math.max(0, h.value) / tot, eps_estimate: e.eps_estimate ?? null,
                revenue_estimate: e.revenue_estimate ?? null, confidence: e.confidence || 'reported by Yahoo (company-confirmed or estimated)' });
  }
  rows.sort((a, b) => a.days - b.days);
  const clusters = [];
  rows.forEach((r, i) => {
    const group = rows.filter(x => Math.abs(x.days - r.days) <= 3);
    const wsum = group.reduce((s, x) => s + x.weight, 0);
    if (group.length >= 2 && wsum >= 0.15 && !clusters.some(c => c.symbols.join() === group.map(g => g.symbol).join()))
      clusters.push({ around: r.date, symbols: group.map(g => g.symbol), combined_weight: wsum });
  });
  return { rows, exposed_weight: rows.reduce((s, r) => s + r.weight, 0), clusters };
}
export function eventRelevance(events, holdings) {
  const tot = holdings.reduce((s, h) => s + Math.max(0, h.value), 0) || 1;
  return events.map(e => {
    const hit = holdings.filter(h => (e.countries || []).includes(h.country) || (e.affected_sectors || []).includes('*') && (e.countries || []).includes(h.country)
      || ((e.affected_sectors || []).includes(h.sector) && (e.countries || []).includes(h.country)));
    const glob = (e.countries || []).includes('USA') && e.importance >= 3 ? holdings.filter(h => !hit.includes(h)) : [];
    const exp = hit.reduce((s, h) => s + Math.max(0, h.value), 0) / tot;
    return { ...e, relevant_holdings: hit.map(h => h.symbol), exposure: exp,
             global_spillover_holdings: glob.map(h => h.symbol), relevance: exp * (e.importance || 1) + (glob.length ? 0.05 : 0) };
  }).sort((a, b) => b.relevance - a.relevance);
}
export function rankNews(items, weights, now) {
  const t = Date.parse(now);
  return items.map(n => {
    const w = (n.related || []).reduce((s, x) => s + (weights[x] || 0), 0);
    const ageH = n.published ? Math.max(0, (t - Date.parse(n.published)) / 36e5) : 999;
    return { ...n, holding_weight: w, relevance: w * Math.exp(-ageH / 72) + (w ? 0.001 : 0) };
  }).filter(n => n.holding_weight > 0).sort((a, b) => b.relevance - a.relevance);
}

/* ------------------------------------------------------------------ CSV */
const CSV_COLS = ['date', 'type', 'symbol', 'quantity', 'price', 'amount', 'fee', 'currency', 'fx_rate', 'note'];
export function toCSV(txns) {
  const q = v => v == null ? '' : /[",\n]/.test(String(v)) ? '"' + String(v).replace(/"/g, '""') + '"' : String(v);
  return [CSV_COLS.join(','), ...txns.map(t => CSV_COLS.map(c => q(t[c])).join(','))].join('\n');
}
export function parseCSV(text) {
  const rows = [], errors = [];
  const lines = text.replace(/\r/g, '').split('\n').filter(l => l.trim());
  if (!lines.length) return { rows, errors: ['empty file'] };
  const split = l => { const o = []; let cur = '', q = false; for (let i = 0; i < l.length; i++) { const ch = l[i];
    if (q) { if (ch === '"' && l[i + 1] === '"') { cur += '"'; i++; } else if (ch === '"') q = false; else cur += ch; }
    else if (ch === '"') q = true; else if (ch === ',') { o.push(cur); cur = ''; } else cur += ch; } o.push(cur); return o; };
  const head = split(lines[0]).map(h => h.trim().toLowerCase());
  if (!head.includes('date') || !head.includes('type')) return { rows, errors: ['header must include date and type (columns: ' + CSV_COLS.join(', ') + ')'] };
  lines.slice(1).forEach((l, i) => {
    const v = split(l), t = {};
    head.forEach((h, j) => { const x = (v[j] ?? '').trim(); if (x === '') return;
      t[h] = ['quantity', 'price', 'amount', 'fee', 'fx_rate'].includes(h) ? Number(x) : h === 'type' ? x.toLowerCase() : h === 'symbol' ? x.toUpperCase() : h === 'currency' ? x.toUpperCase() : x; });
    if (t.type === 'opening') t.type = 'transfer_in';
    const e = validateTxn(t);
    if (e.length) errors.push(`line ${i + 2}: ${e.join('; ')}`); else rows.push(t);
  });
  return { rows, errors };
}
