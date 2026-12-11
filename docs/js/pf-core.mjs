/* Macro Compass portfolio core: transaction accounting and analytics. One implementation, used by the browser
   (portfolio UI), the server API (validation) and the test suite. Pure functions; no I/O.

   Accounting: average cost (adjusted cost base): a sale realises proceeds - fees - qty * average cost; the average
   cost of the remaining shares is unchanged. Splits come from the price data: Yahoo closes are split-adjusted, so every
   transaction quantity is multiplied by the product of split ratios dated after it (cost is unchanged).
   Currencies: an instrument's quote currency (GBp/ZAc/ILA are minor units) is converted to the portfolio's base
   currency with XXXUSD daily rates. Missing prices are carried forward and flagged; never zero.
   Manual 'split' transactions (ratio > 1 split, ratio < 1 reverse split) are merged with the price-data splits; one
   within 5 days of a split already in the price data with the same ratio is treated as the same event (never applied twice).
   'transfer_out' removes shares at average cost (no realised gain: the shares leave the portfolio, an external flow at
   the stated market price). 'fx' converts cash: amount of currency into to_amount of to_currency (fee in currency). */

export const TYPES = ['buy', 'sell', 'dividend', 'deposit', 'withdrawal', 'fee', 'transfer_in', 'transfer_out', 'interest', 'split', 'fx'];
const MINOR = { GBp: ['GBP', 0.01], GBX: ['GBP', 0.01], ZAc: ['ZAR', 0.01], ILA: ['ILS', 0.01] };
export const unitOf = c => MINOR[c] || [c || 'USD', 1];
const isNum = v => typeof v === 'number' && Number.isFinite(v);
const DAY = 864e5;

/* ------------------------------------------------------------------ validation */
export function validateTxn(t) {
  const e = [];
  if (!TYPES.includes(t.type)) e.push('type must be one of ' + TYPES.join(', '));
  if (!/^\d{4}-\d{2}-\d{2}$/.test(t.date || '') || isNaN(Date.parse(t.date))) e.push('date must be YYYY-MM-DD');
  const needsSym = ['buy', 'sell', 'dividend', 'transfer_in', 'transfer_out', 'split'].includes(t.type);
  if (needsSym && !/^[A-Za-z0-9.^=_-]{1,20}$/.test(t.symbol || '')) e.push('symbol required (Yahoo symbol, e.g. AAPL, SHOP.TO, 7203.T)');
  if (['buy', 'sell', 'transfer_in', 'transfer_out'].includes(t.type)) {
    if (!(isNum(t.quantity) && t.quantity > 0)) e.push('quantity must be > 0');
    if (!(isNum(t.price) && t.price >= 0)) e.push('price must be >= 0');
  } else if (t.type === 'split') {
    if (!(isNum(t.ratio) && t.ratio > 0 && t.ratio !== 1 && t.ratio <= 1000)) e.push('ratio must be > 0 and not 1 (2 = 2-for-1 split, 0.1 = 1-for-10 reverse split)');
  } else if (t.type === 'fx') {
    if (!(isNum(t.amount) && t.amount > 0)) e.push('amount (sold currency) must be > 0');
    if (!(isNum(t.to_amount) && t.to_amount > 0)) e.push('to_amount (bought currency) must be > 0');
    if (!/^[A-Za-z]{3}$/.test(t.currency || '') || !/^[A-Za-z]{3}$/.test(t.to_currency || '')) e.push('currency and to_currency (3-letter codes) required');
    else if (t.currency.toUpperCase() === t.to_currency.toUpperCase()) e.push('currency and to_currency must differ');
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
export function mergeSplits(txns, splits = {}) {    // price-data splits plus manual split transactions, deduplicated
  const out = Object.fromEntries(Object.entries(splits).map(([k, v]) => [k, [...(v || [])]]));
  for (const t of txns) {
    if (t.type !== 'split' || !t.symbol || !isNum(t.ratio)) continue;
    const ex = out[t.symbol] ||= [];
    const dup = ex.some(([d, r]) => Math.abs(Date.parse(d) - Date.parse(t.date)) <= 5 * DAY && Math.abs(r / t.ratio - 1) < 0.01);
    if (!dup) ex.push([t.date, t.ratio]);
  }
  for (const k of Object.keys(out)) out[k].sort((a, b) => a[0] < b[0] ? -1 : 1);
  return out;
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
  const { base = 'USD', fx = {}, ccyOf = () => base } = ctx;
  const splits = mergeSplits(txns, ctx.splits || {});
  const pos = {}, cash = {}, flows = [], errors = [];
  const sorted = [...txns].sort((a, b) => a.date < b.date ? -1 : a.date > b.date ? 1 : (a.id || 0) - (b.id || 0));
  const addCash = (c, v) => { cash[c] = (cash[c] || 0) + v; };
  for (const t of sorted) {
    const c = t.currency || (t.symbol ? ccyOf(t.symbol) : base);
    const fee = t.fee || 0;
    const rate = t.fx_rate || fxToBase(fx, c, base, t.date);
    if (t.type === 'split') continue;                 // applied through the merged split factors
    if (t.type === 'fx') {
      const from = (t.currency || base).toUpperCase(), to = t.to_currency.toUpperCase();
      addCash(from, -(t.amount + fee)); addCash(to, t.to_amount); continue;
    }
    const p = t.symbol ? (pos[t.symbol] ||= { symbol: t.symbol, currency: c, qty: 0, cost: 0, costBase: 0, realised: 0, realisedBase: 0, dividends: 0, dividendsBase: 0, fees: 0, opened: t.date }) : null;
    const f = t.symbol ? splitFactor(splits[t.symbol], t.date) : 1;
    if (t.type === 'buy' || t.type === 'transfer_in') {
      const q = t.quantity * f, cost = t.quantity * t.price + fee;
      p.qty += q; p.cost += cost; p.costBase += rate ? cost * rate : NaN; p.fees += fee;
      if (t.type === 'buy') addCash(c, -cost); else flows.push({ date: t.date, amount: rate ? (t.quantity * t.price) * rate : null, kind: 'transfer_in' });
    } else if (t.type === 'transfer_out') {
      const q = t.quantity * f;
      if (q > p.qty + 1e-9) { errors.push({ id: t.id, error: `transfer out of ${t.quantity} ${t.symbol} on ${t.date} exceeds the ${+(p.qty / f).toFixed(6)} held` }); continue; }
      const share = p.qty ? q / p.qty : 0;
      p.cost -= p.cost * share; p.costBase -= p.costBase * share; p.qty -= q; p.fees += fee;
      if (p.qty < 1e-9) { p.qty = 0; p.cost = 0; p.costBase = 0; }
      if (fee) addCash(c, -fee);
      flows.push({ date: t.date, amount: rate ? -(t.quantity * t.price) * rate : null, kind: 'transfer_out' });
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
  const { prices = {}, fx = {}, base = 'USD', ccyOf = () => base, end, perPosition = false } = ctx;
  const splits = mergeSplits(txns, ctx.splits || {});
  if (!txns.length) return { dates: [], values: [], flows: [], gaps: [], positions: perPosition ? {} : undefined };
  const start = [...txns].map(t => t.date).sort()[0];
  const cal = new Set();
  Object.values(prices).forEach(s => s.forEach(([d]) => { if (d >= start && (!end || d <= end)) cal.add(d); }));
  txns.forEach(t => cal.add(t.date));
  const dates = [...cal].sort();
  const byDate = {}; txns.forEach(t => (byDate[t.date] ||= []).push(t));
  const values = [], flows = [], gaps = [], posv = {};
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
      if (perPosition) (posv[p.symbol] ||= {})[d] = { value: p.qty * px[0] * r, qty: p.qty, price: px[0], fx: r };
    }
    for (const [c, amt] of Object.entries(L.cash)) { const r = fxToBase(fx, c, base, d); if (r == null) missing.push('cash ' + c); else v += amt * r; }
    values.push(missing.length ? null : v);
    if (missing.length) gaps.push({ date: d, missing });
    flows.push((byDate[d] || []).reduce((s, t) => {
      if (!['deposit', 'withdrawal', 'transfer_in', 'transfer_out'].includes(t.type)) return s;
      const c = t.currency || (t.symbol ? ccyOf(t.symbol) : base), r = t.fx_rate || fxToBase(fx, c, base, d);
      const a = t.type === 'transfer_in' ? t.quantity * t.price : t.type === 'transfer_out' ? -t.quantity * t.price : t.type === 'deposit' ? t.amount : -t.amount;
      return s + (r == null ? NaN : a * r);
    }, 0));
  }
  return { dates, values, flows, gaps, positions: perPosition ? posv : undefined };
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
export function calendarReturns(dr, br) {
  /* compounded returns per calendar month, quarter and year (the current period is partial and flagged) */
  const agg = (r, key) => { const m = new Map(); r.dates.forEach((d, i) => { const k = key(d); m.set(k, (m.get(k) ?? 1) * (1 + r.returns[i])); }); return m; };
  const keys = { monthly: d => d.slice(0, 7), quarterly: d => d.slice(0, 4) + '-Q' + (Math.floor((+d.slice(5, 7) - 1) / 3) + 1), annual: d => d.slice(0, 4) };
  const last = dr.dates[dr.dates.length - 1];
  const out = {};
  for (const [k, f] of Object.entries(keys)) {
    const a = agg(dr, f), b = br ? agg({ dates: br.dates.filter(d => d >= (dr.dates[0] || '9999')), returns: br.returns.filter((_, i) => br.dates[i] >= (dr.dates[0] || '9999')) }, f) : new Map();
    out[k] = [...a.entries()].map(([p, g]) => ({ period: p, return: g - 1, benchmark: b.has(p) ? b.get(p) - 1 : null, partial: last ? f(last) === p : false }));
  }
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
        treynor: beta ? (mean(x) - rf) * P / beta : null, correlation: corr, ...captureRatios(pr, br) });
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


/* ------------------------------------------------------------------ capture, risk contribution, attribution, factors */
export function monthlyReturns(dr) {               // compound daily returns into calendar months (the last month may be partial)
  const m = new Map();
  dr.dates.forEach((d, i) => { const k = d.slice(0, 7); m.set(k, (m.get(k) ?? 1) * (1 + dr.returns[i])); });
  return { dates: [...m.keys()], returns: [...m.values()].map(g => g - 1) };
}
export function captureRatios(pr, br, minMonths = 12) {
  /* Up/down capture on monthly returns: annualised geometric mean of the portfolio in months the benchmark rose (fell)
     divided by the benchmark's own geometric mean in those months (Morningstar convention). */
  const { x, y } = align(monthlyReturns(pr), monthlyReturns(br));
  if (x.length < minMonths) return { capture_insufficient: `needs ${minMonths} overlapping months (has ${x.length})` };
  const g = a => a.length ? Math.pow(a.reduce((p, v) => p * (1 + v), 1), 12 / a.length) - 1 : null;
  const up = y.map((v, i) => v > 0 ? i : -1).filter(i => i >= 0), dn = y.map((v, i) => v < 0 ? i : -1).filter(i => i >= 0);
  const ratio = idx => { const b = g(idx.map(i => y[i])); return idx.length >= 3 && b ? g(idx.map(i => x[i])) / b : null; };
  return { capture_months: x.length, upside_capture: ratio(up), downside_capture: ratio(dn), up_months: up.length, down_months: dn.length };
}
export function covariance(rets, syms, opts = {}) {
  /* sample covariance of daily returns on the dates all symbols share (optionally from opts.from) */
  const from = opts.from || '0000';
  const maps = syms.map(s => new Map(rets[s].dates.map((d, i) => [d, rets[s].returns[i]])));
  const dates = rets[syms[0]].dates.filter(d => d >= from && maps.every(m => m.has(d)));
  const X = syms.map((_, k) => dates.map(d => maps[k].get(d)));
  const mu = X.map(mean), n = dates.length;
  const C = syms.map((_, a) => syms.map((_, b) => n > 1 ? X[a].reduce((s, v, i) => s + (v - mu[a]) * (X[b][i] - mu[b]), 0) / (n - 1) : NaN));
  return { cov: C, n, from: dates[0] || null, to: dates[n - 1] || null };
}
export function riskContribution(weights, rets, opts = {}) {
  /* Euler decomposition of portfolio volatility: component_i = w_i (Σw)_i / σ_p; shares sum to 100%. Weights are of the
     risky holdings (cash has no return series and is excluded; its weight is reported). Parametric 95% one-day VaR shares
     the same decomposition. */
  const syms = Object.keys(weights).filter(s => rets[s] && rets[s].returns.length);
  const min = opts.minObs ?? MIN_OBS, P = opts.periods || 252;
  if (syms.length < 1) return { insufficient: 'no holdings with return history' };
  const { cov, n, from, to } = covariance(rets, syms, opts);
  if (n < min) return { insufficient: `needs ${min} common daily returns across holdings (has ${n})`, observations: n };
  const w = syms.map(s => weights[s]);
  const Sw = cov.map(row => row.reduce((s, c, j) => s + c * w[j], 0));
  const varp = w.reduce((s, wi, i) => s + wi * Sw[i], 0), sig = Math.sqrt(varp);
  const rows = syms.map((s, i) => ({ symbol: s, weight: w[i], marginal: sig ? Sw[i] / sig * Math.sqrt(P) : null,
    component: sig ? w[i] * Sw[i] / sig * Math.sqrt(P) : null, share: varp ? w[i] * Sw[i] / varp : null,
    standalone_vol: Math.sqrt(cov[i][i] * P), component_var95: sig ? 1.645 * w[i] * Sw[i] / sig : null }));
  rows.sort((a, b) => (b.share ?? 0) - (a.share ?? 0));
  const wsum = w.reduce((a, b) => a + b, 0);
  return { observations: n, period: [from, to], portfolio_vol: sig * Math.sqrt(P), parametric_var95: 1.645 * sig, risky_weight: wsum, rows,
           diversification_ratio: sig ? rows.reduce((s, r) => s + r.weight * r.standalone_vol, 0) / (sig * Math.sqrt(P)) : null,
           method: 'Euler decomposition on the sample covariance of daily returns (common dates); annualised ×√252; parametric VaR = 1.645σ (normal approximation)' };
}
export function currencySplit(pos, price, rate) {
  /* unrealised P&L in base = local P&L at today's rate + currency P&L on the cost; exact decomposition */
  if (!pos.qty || price == null || rate == null) return null;
  const local = (pos.qty * price - pos.cost) * rate, currency = pos.cost * rate - pos.costBase;
  return { local, currency, total: local + currency };
}
export function attribution(vs, opts = {}) {
  /* Contribution to return per holding, from per-position base values (valueSeries with perPosition): sum over days of
     the holding's start-of-day weight × its base-currency price return, split into local price and currency parts
     ((1+r_base) = (1+r_local)(1+r_fx); the cross term goes to currency). Dividends and cash are not attributed (residual). */
  const from = opts.from || '0000', pos = vs.positions || {};
  const out = {};
  for (let i = 1; i < vs.dates.length; i++) {
    const d = vs.dates[i], dp = vs.dates[i - 1], V = vs.values[i - 1];
    if (d <= from || !(V > 0)) continue;
    for (const [s, ser] of Object.entries(pos)) {
      const a = ser[dp], b = ser[d];
      if (!a || !b || !(a.price > 0) || !(a.fx > 0)) continue;
      const w = a.value / V, rl = b.price / a.price - 1, rf = b.fx / a.fx - 1, rb = (1 + rl) * (1 + rf) - 1;
      const o = out[s] ||= { symbol: s, contribution: 0, local: 0, currency: 0, days: 0 };
      o.contribution += w * rb; o.local += w * rl; o.currency += w * (rb - rl); o.days++;
    }
  }
  const rows = Object.values(out).sort((a, b) => b.contribution - a.contribution);
  return { rows, total: rows.reduce((s, r) => s + r.contribution, 0),
           method: 'Σ (start-of-day weight × daily base-currency price return); arithmetic, so it differs from the compounded TWR by cash, dividends, flows and compounding' };
}
export function ols(y, X) {
  /* least squares with intercept; X: array of columns. Returns coefficients (intercept first), standard errors, R². */
  const n = y.length, k = X.length + 1;
  if (n <= k + 2) return null;
  const row = i => [1, ...X.map(c => c[i])];
  const A = Array.from({ length: k }, () => Array(k).fill(0)), b = Array(k).fill(0);
  for (let i = 0; i < n; i++) { const r = row(i); for (let a = 0; a < k; a++) { b[a] += r[a] * y[i]; for (let c = 0; c < k; c++) A[a][c] += r[a] * r[c]; } }
  const inv = invert(A);
  if (!inv) return null;
  const beta = inv.map(r => r.reduce((s, v, j) => s + v * b[j], 0));
  let sse = 0; const my = mean(y); let sst = 0;
  for (let i = 0; i < n; i++) { const r = row(i); const f = r.reduce((s, v, j) => s + v * beta[j], 0); sse += (y[i] - f) ** 2; sst += (y[i] - my) ** 2; }
  const s2 = sse / (n - k);
  return { beta, se: inv.map((r, i) => Math.sqrt(Math.max(0, r[i] * s2))), cov: inv.map(r => r.map(v => v * s2)), r2: sst ? 1 - sse / sst : null, n };
}
function invert(M) {
  const n = M.length, A = M.map((r, i) => [...r, ...Array.from({ length: n }, (_, j) => +(i === j))]);
  for (let c = 0; c < n; c++) {
    let p = c; for (let r = c + 1; r < n; r++) if (Math.abs(A[r][c]) > Math.abs(A[p][c])) p = r;
    if (Math.abs(A[p][c]) < 1e-14) return null;
    [A[c], A[p]] = [A[p], A[c]];
    const d = A[c][c]; for (let j = 0; j < 2 * n; j++) A[c][j] /= d;
    for (let r = 0; r < n; r++) if (r !== c) { const f = A[r][c]; if (f) for (let j = 0; j < 2 * n; j++) A[r][j] -= f * A[c][j]; }
  }
  return A.map(r => r.slice(n));
}
export const FACTORS = {               // ETF proxies (daily, Yahoo). Long-short spreads isolate a style from the market.
  market: { label: 'Equity market', legs: ['SPY'] }, rates: { label: 'Rates (7-10y Treasuries; +β gains when yields fall)', legs: ['IEF'] },
  commodities: { label: 'Broad commodities', legs: ['DBC'] }, usd: { label: 'US dollar', legs: ['UUP'] },
  size: { label: 'Size (small minus large)', legs: ['IWM', 'SPY'] }, value: { label: 'Value minus growth', legs: ['IWD', 'IWF'] },
  momentum: { label: 'Momentum minus market', legs: ['MTUM', 'SPY'] }, quality: { label: 'Quality minus market', legs: ['QUAL', 'SPY'] },
  inflation: { label: 'Inflation expectations (TIPS minus Treasuries)', legs: ['TIP', 'IEF'] }, credit: { label: 'Credit spreads (high yield minus Treasuries; +β gains when spreads tighten)', legs: ['HYG', 'IEF'] },
  growth: { label: 'Growth / cyclicality (discretionary minus staples)', legs: ['XLY', 'XLP'] }, oil: { label: 'Crude oil (WTI front month)', legs: ['CL=F'] } };
export function factorReturns(priceSeries) {      // {SYM: [[d, adjclose]]} -> {factor: {dates, returns}}
  const r = Object.fromEntries(Object.entries(priceSeries).map(([k, v]) => [k, returnsFromPrices(v)]));
  const out = {};
  for (const [f, def] of Object.entries(FACTORS)) {
    if (!def.legs.every(l => r[l])) continue;
    if (def.legs.length === 1) { out[f] = r[def.legs[0]]; continue; }
    const { x, y, dates } = align(r[def.legs[0]], r[def.legs[1]]);
    out[f] = { dates, returns: x.map((v, i) => v - y[i]) };
  }
  return out;
}
export function factorExposures(pr, factors, opts = {}) {
  /* multi-factor OLS of daily returns on the factor proxies over the common dates (from opts.from) */
  const min = opts.minObs ?? 126, from = opts.from || '0000';
  const names = Object.keys(factors).filter(f => factors[f]?.returns?.length);
  if (!names.length) return { insufficient: 'factor proxy prices not available yet (next daily market-data run)' };
  const maps = names.map(f => new Map(factors[f].dates.map((d, i) => [d, factors[f].returns[i]])));
  const idx = pr.dates.map((d, i) => d >= from && maps.every(m => m.has(d)) ? i : -1).filter(i => i >= 0);
  if (idx.length < min) return { insufficient: `needs ${min} days with all factor returns (has ${idx.length})`, observations: idx.length };
  const y = idx.map(i => pr.returns[i]), X = names.map((_, k) => idx.map(i => maps[k].get(pr.dates[i])));
  const fit = ols(y, X);
  if (!fit) return { insufficient: 'factor regression is singular (collinear proxies)' };
  return { observations: fit.n, period: [pr.dates[idx[0]], pr.dates[idx[idx.length - 1]]], r_squared: fit.r2, alpha_annual: fit.beta[0] * 252,
           exposures: names.map((f, k) => ({ factor: f, label: FACTORS[f]?.label || f, beta: fit.beta[k + 1], se: fit.se[k + 1], t: fit.se[k + 1] ? fit.beta[k + 1] / fit.se[k + 1] : null })),
           cov: names.map((_, a) => names.map((_, b) => fit.cov[a + 1][b + 1])),
           method: 'OLS of daily returns on ETF factor proxies with intercept; |t| < 2 means the exposure is not statistically distinguishable from zero' };
}

/* ------------------------------------------------------------------ characteristics, warnings, scenarios */
export const SUPER_SECTOR = { 'Basic Materials': 'Cyclical', 'Consumer Cyclical': 'Cyclical', 'Financial Services': 'Cyclical', 'Real Estate': 'Cyclical',
  'Communication Services': 'Sensitive', Energy: 'Sensitive', Industrials: 'Sensitive', Technology: 'Sensitive',
  'Consumer Defensive': 'Defensive', Healthcare: 'Defensive', Utilities: 'Defensive' };
export function capBucket(mcapUsd) {
  if (!isNum(mcapUsd)) return 'unknown';
  return mcapUsd >= 200e9 ? 'Mega (≥200bn)' : mcapUsd >= 10e9 ? 'Large (10–200bn)' : mcapUsd >= 2e9 ? 'Mid (2–10bn)' : mcapUsd >= 3e8 ? 'Small (0.3–2bn)' : 'Micro (<0.3bn)';
}
export function characteristics(holdings, profiles, prices, today) {
  /* value-weighted portfolio characteristics from Yahoo profile fields (unverified) with coverage (weight that has data).
     P/E and P/B are aggregated as weighted earnings / book yields and inverted (the correct way to average multiples). */
  const tot = holdings.reduce((s, h) => s + Math.max(0, h.value || 0), 0) || 1;
  const acc = {};
  const add = (k, w, v) => { if (!isNum(v)) return; const a = acc[k] ||= { s: 0, w: 0 }; a.s += w * v; a.w += w; };
  const buckets = { cap: {}, style: {} };
  for (const h of holdings) {
    const w = Math.max(0, h.value || 0) / tot, i = profiles[h.symbol]?.info || {};
    const pe = i.trailingPE, pb = i.priceToBook;
    add('earnings_yield', w, isNum(pe) && pe > 0 ? 1 / pe : null); add('book_yield', w, isNum(pb) && pb > 0 ? 1 / pb : null);
    add('forward_earnings_yield', w, isNum(i.forwardPE) && i.forwardPE > 0 ? 1 / i.forwardPE : null);
    add('dividend_yield', w, isNum(i.dividendYield) ? (i.dividendYield > 1 ? i.dividendYield / 100 : i.dividendYield) : null);
    add('roe', w, i.returnOnEquity); add('operating_margin', w, i.operatingMargins); add('revenue_growth', w, i.revenueGrowth);
    add('earnings_growth', w, i.earningsGrowth); add('debt_to_equity', w, isNum(i.debtToEquity) ? i.debtToEquity / 100 : null); add('beta', w, i.beta);
    const px = prices?.[h.symbol];
    if (px && px.length > 260) {           // 12-1 momentum: return from ~12 to ~1 month ago
      const a = seriesAt(px, new Date(Date.parse(today) - 365 * DAY).toISOString().slice(0, 10)), b = seriesAt(px, new Date(Date.parse(today) - 30 * DAY).toISOString().slice(0, 10));
      if (a && b && a[0] > 0 && a[1] < 10 && b[1] < 10) add('momentum_12_1', w, b[0] / a[0] - 1);
    }
    const cap = capBucket(isNum(i.marketCap) && h.fx_usd ? i.marketCap * h.fx_usd : (i.currency === 'USD' ? i.marketCap : null));
    buckets.cap[cap] = (buckets.cap[cap] || 0) + w;
    const st = SUPER_SECTOR[i.sector] || (i.quoteType === 'ETF' ? 'Fund (not classified)' : 'unknown');
    buckets.style[st] = (buckets.style[st] || 0) + w;
  }
  const v = k => acc[k] && acc[k].w > 0 ? acc[k].s / acc[k].w : null, cov = k => acc[k]?.w || 0;
  const out = { coverage: {}, by_market_cap: buckets.cap, cyclical_defensive: buckets.style, source: 'Yahoo Finance profile fields (unverified); value-weighted over holdings with data' };
  for (const k of Object.keys(acc)) out.coverage[k] = cov(k);
  Object.assign(out, { pe: v('earnings_yield') ? 1 / v('earnings_yield') : null, pb: v('book_yield') ? 1 / v('book_yield') : null,
    forward_pe: v('forward_earnings_yield') ? 1 / v('forward_earnings_yield') : null, dividend_yield: v('dividend_yield'), roe: v('roe'),
    operating_margin: v('operating_margin'), revenue_growth: v('revenue_growth'), earnings_growth: v('earnings_growth'),
    debt_to_equity: v('debt_to_equity'), beta: v('beta'), momentum_12_1: v('momentum_12_1') });
  return out;
}
export const DEFAULT_LIMITS = { max_position: 0.15, max_sector: 0.35, max_country: 0.6, max_foreign_currency: 0.6, max_corr_cluster: 0.35, drawdown_alert: -0.15, vol_spike: 1.5 };
export function riskWarnings(x, limits = {}) {
  /* x: {conc, risk, corrInsights, recentVol, longVol, base, fundamentals: [{symbol, weight, signal}] }. Each warning
     cites the measured value and the limit (portfolio constraints override the defaults). */
  const L = { ...DEFAULT_LIMITS, ...limits }, W = [];
  const add = (severity, kind, msg, value, limit) => W.push({ severity, kind, message: msg, value, limit });
  const c = x.conc;
  if (c) {
    c.weights.filter(h => h.weight > L.max_position).forEach(h => add(h.weight > 1.5 * L.max_position ? 'high' : 'medium', 'concentration', `${h.symbol} is ${(h.weight * 100).toFixed(1)}% of the portfolio`, h.weight, L.max_position));
    Object.entries(c.by_sector || {}).filter(([k, w]) => w > L.max_sector && k !== 'unknown').forEach(([k, w]) => add('medium', 'sector', `${k} is ${(w * 100).toFixed(1)}% of the portfolio`, w, L.max_sector));
    Object.entries(c.by_country || {}).filter(([k, w]) => w > L.max_country && !['unknown', 'fund'].includes(k)).forEach(([k, w]) => add('low', 'country', `${k} is ${(w * 100).toFixed(1)}% of the portfolio`, w, L.max_country));
    const foreign = Object.entries(c.by_currency || {}).filter(([k]) => unitOf(k)[0] !== unitOf(x.base)[0]).reduce((s, [, w]) => s + w, 0);
    if (foreign > L.max_foreign_currency) add('medium', 'currency', `${(foreign * 100).toFixed(0)}% of holdings are priced in currencies other than ${x.base} (unhedged currency risk)`, foreign, L.max_foreign_currency);
  }
  const ci = x.corrInsights;
  if (ci && ci.correlated_cluster_weight > L.max_corr_cluster) add('medium', 'correlation', `${(ci.correlated_cluster_weight * 100).toFixed(0)}% of the portfolio sits in holdings with pairwise correlation ≥ 0.8 (${ci.highly_correlated.slice(0, 3).map(p => p.a + '/' + p.b).join(', ')})`, ci.correlated_cluster_weight, L.max_corr_cluster);
  const R = x.risk;
  if (R && isNum(R.current_drawdown) && R.current_drawdown < L.drawdown_alert) add('high', 'drawdown', `current drawdown ${(R.current_drawdown * 100).toFixed(1)}% from the peak (${R.current_drawdown_days} trading days)`, R.current_drawdown, L.drawdown_alert);
  if (isNum(x.recentVol) && isNum(x.longVol) && x.longVol > 0 && x.recentVol / x.longVol > L.vol_spike) add('medium', 'volatility', `1-month volatility ${(x.recentVol * 100).toFixed(1)}% is ${(x.recentVol / x.longVol).toFixed(1)}× the 1-year level`, x.recentVol / x.longVol, L.vol_spike);
  (x.fundamentals || []).forEach(f => add(f.weight > 0.05 ? 'medium' : 'low', 'fundamentals', `${f.symbol} (${(f.weight * 100).toFixed(1)}%): ${f.signal}`, f.weight, null));
  const rank = { high: 0, medium: 1, low: 2 };
  return W.sort((a, b) => rank[a.severity] - rank[b.severity]);
}
export function fundamentalSignals(profile) {
  /* deterioration signals from Yahoo analyst data (unverified): next-year EPS consensus cut > 3% in 30 days, more downward
     than upward revisions, or a negative earnings surprise in the latest reported quarter */
  const out = [], a = profile?.analyst || {};
  const t = (a.eps_trend || []).find(x => /\+1y/.test(x.period || x.index || '')) || (a.eps_trend || [])[2];
  if (t && isNum(t.current) && isNum(t['30daysAgo']) && t['30daysAgo'] > 0 && t.current / t['30daysAgo'] - 1 < -0.03)
    out.push(`next-year EPS consensus cut ${((1 - t.current / t['30daysAgo']) * 100).toFixed(1)}% in 30 days`);
  const r = (a.eps_revisions || [])[0];
  if (r && isNum(r.downLast30days) && r.downLast30days > (r.upLast30days || 0) + 1) out.push(`${r.downLast30days} downward vs ${r.upLast30days || 0} upward EPS revisions in 30 days (current quarter)`);
  const e = (profile?.earnings?.earnings_dates || []).find(x => isNum(x['Surprise(%)']));
  if (e && e['Surprise(%)'] < -5) out.push(`latest EPS ${e['Surprise(%)'].toFixed(1)}% below consensus`);
  return out;
}
export function stressTest(exposures, scenario, cov) {
  /* linear factor approximation: impact = Σ β_f × shock_f (shocks are factor-proxy returns). Hypothetical; ignores
     non-linearity, correlation breakdowns and idiosyncratic moves. exposures: [{factor, beta}]. With the beta
     covariance matrix (factorExposures().cov, same factor order) the 90% band reflects estimation uncertainty only:
     sqrt(sᵀ Σ_β s) × 1.645, where s is the shock vector. */
  let total = 0; const parts = [];
  for (const e of exposures || []) { const sh = scenario.shocks[e.factor]; if (!isNum(sh)) continue; parts.push({ factor: e.factor, beta: e.beta, shock: sh, impact: e.beta * sh }); total += e.beta * sh; }
  let band = null;
  if (cov && parts.length) {
    const sv = (exposures || []).map(e => isNum(scenario.shocks[e.factor]) ? scenario.shocks[e.factor] : 0);
    const v = sv.reduce((q, a, i) => q + sv.reduce((r, b, j) => r + a * b * (cov[i]?.[j] ?? 0), 0), 0);
    band = 1.645 * Math.sqrt(Math.max(0, v));
  }
  return { scenario: scenario.id, label: scenario.label, impact: parts.length ? total : null, band90: band, parts };
}
export function macroSensitivity(fe) {
  /* plain-language sensitivities from factor betas: portfolio return per unit move of each macro proxy */
  if (!fe || fe.insufficient) return [];
  const say = { rates: 'a 10% gain in 7-10y Treasuries (≈ 1.3pp fall in yields)', inflation: 'a 5% outperformance of TIPS over Treasuries (rising inflation expectations)',
    credit: 'a 5% gain of high yield over Treasuries (spreads tightening)', commodities: 'a 10% rise in broad commodities', oil: 'a 10% rise in crude oil',
    usd: 'a 5% rise in the US dollar', growth: 'a 10% outperformance of discretionary over staples (growth optimism)', market: 'a 10% equity-market rise' };
  const size = { rates: 0.10, inflation: 0.05, credit: 0.05, commodities: 0.10, oil: 0.10, usd: 0.05, growth: 0.10, market: 0.10 };
  return fe.exposures.filter(e => say[e.factor]).map(e => ({ factor: e.factor, move: say[e.factor], impact: e.beta * size[e.factor], band90: isNum(e.se) ? 1.645 * e.se * size[e.factor] : null, significant: isNum(e.t) && Math.abs(e.t) >= 2 }));
}


/* ------------------------------------------------------------------ portfolio construction and decision support */
export function capSimplex(v, cap = 1, total = 1) {
  /* Euclidean projection onto {w : 0 <= w_i <= cap, Σw = total} (bisection on the shift) */
  const n = v.length;
  if (cap * n < total - 1e-12) throw new Error(`cap ${cap} too small for ${n} assets`);
  let lo = Math.min(...v) - cap - 1, hi = Math.max(...v) + 1;
  const f = t => v.reduce((s, x) => s + Math.min(cap, Math.max(0, x - t)), 0) - total;
  for (let i = 0; i < 100; i++) { const m = (lo + hi) / 2; if (f(m) > 0) lo = m; else hi = m; }
  return v.map(x => Math.min(cap, Math.max(0, x - (lo + hi) / 2)));
}
export function portfolioStats(w, mu, C, periods = 252) {
  const Sw = C.map(r => r.reduce((s, c, j) => s + c * w[j], 0));
  const v = w.reduce((s, x, i) => s + x * Sw[i], 0);
  return { expected: mu ? w.reduce((s, x, i) => s + x * (mu[i] ?? 0), 0) : null, vol: Math.sqrt(Math.max(0, v) * periods),
           hhi: w.reduce((s, x) => s + x * x, 0), max_weight: Math.max(...w), contributions: w.map((x, i) => v > 0 ? x * Sw[i] / v : null) };
}
export function optimise(C, opts = {}) {
  /* C: daily covariance (from covariance()), mu: annual expected returns (optional), method: min_variance |
     risk_parity | max_sharpe | equal_weight. Long-only, Σw = 1, w_i <= cap. Projected gradient (variance objectives) or
     fixed-point iteration (risk parity). In-sample estimates: optimised weights are not automatically better. */
  const n = C.length, cap = opts.cap ?? 1, method = opts.method || 'min_variance', mu = opts.mu, rf = opts.rf ?? 0;
  let w = capSimplex(Array(n).fill(1 / n), cap);
  if (method === 'equal_weight' || n === 1) return w;
  const ann = C.map(r => r.map(c => c * 252));
  if (method === 'risk_parity') {
    for (let it = 0; it < 500; it++) {
      const Sw = ann.map(r => r.reduce((s, c, j) => s + c * w[j], 0));
      const nw = w.map((x, i) => Math.sqrt(x / Math.max(1e-12, Sw[i])));
      const next = capSimplex(nw.map(x => x / nw.reduce((a, b) => a + b, 0)), cap);
      if (next.every((x, i) => Math.abs(x - w[i]) < 1e-10)) { w = next; break; }
      w = next;
    }
    return w;
  }
  if (method === 'max_sharpe' && !mu) throw new Error('max_sharpe needs expected returns');
  const L = Math.max(...ann.map(r => r.reduce((s, c) => s + Math.abs(c), 0))) || 1;
  const step = 0.5 / L;
  for (let it = 0; it < 3000; it++) {
    const Sw = ann.map(r => r.reduce((s, c, j) => s + c * w[j], 0));
    let g;
    if (method === 'min_variance') g = Sw.map(x => 2 * x);
    else {                                  // maximise (w·mu - rf) / sqrt(wΣw): gradient of the negative Sharpe
      const v = w.reduce((s, x, i) => s + x * Sw[i], 0), sd = Math.sqrt(v), ex = w.reduce((s, x, i) => s + x * mu[i], 0) - rf;
      g = Sw.map((x, i) => -(mu[i] * sd - ex * x / sd) / v);
    }
    const next = capSimplex(w.map((x, i) => x - step * g[i] * (method === 'max_sharpe' ? 0.05 : 1)), cap);
    if (next.every((x, i) => Math.abs(x - w[i]) < 1e-12)) break;
    w = next;
  }
  return w;
}
export function alignedMatrix(rets, syms, from = '0000') {
  /* rows = common dates (optionally from `from`), columns = syms */
  const maps = syms.map(s => new Map(rets[s].dates.map((d, i) => [d, rets[s].returns[i]])));
  const dates = rets[syms[0]].dates.filter(d => d >= from && maps.every(m => m.has(d)));
  return { dates, X: dates.map(d => maps.map(m => m.get(d))) };
}
export function ledoitWolf(X) {
  /* Ledoit-Wolf (2004) shrinkage of the sample covariance towards a scaled identity; X: T x N daily returns.
     Returns {cov, shrinkage, sample}: shrinkage 0 = sample covariance, 1 = all target. */
  const T = X.length, N = X[0].length, mu = Array.from({ length: N }, (_, j) => X.reduce((s, r) => s + r[j], 0) / T);
  const Z = X.map(r => r.map((x, j) => x - mu[j]));
  const S = Array.from({ length: N }, (_, a) => Array.from({ length: N }, (_, b) => Z.reduce((s, r) => s + r[a] * r[b], 0) / T));
  const m = S.reduce((s, r, i) => s + r[i], 0) / N;
  let d2 = 0; for (let a = 0; a < N; a++) for (let b = 0; b < N; b++) d2 += (S[a][b] - (a === b ? m : 0)) ** 2;
  d2 /= N;
  let b2 = 0;
  for (const r of Z) { let t = 0; for (let a = 0; a < N; a++) for (let b = 0; b < N; b++) t += (r[a] * r[b] - S[a][b]) ** 2; b2 += t / N; }
  b2 = Math.min(b2 / (T * T), d2);
  const delta = d2 > 0 ? b2 / d2 : 1;
  return { cov: S.map((r, a) => r.map((c, b) => delta * (a === b ? m : 0) + (1 - delta) * c)), shrinkage: delta, sample: S };
}
export function hrp(C) {
  /* Hierarchical risk parity (Lopez de Prado, 2016): single-linkage clustering on sqrt((1 - rho) / 2), quasi-
     diagonal ordering, recursive bisection with inverse-variance cluster weights. No matrix inversion. */
  const n = C.length, sd = C.map((r, i) => Math.sqrt(r[i]));
  if (n === 1) return [1];
  const D = C.map((r, i) => r.map((c, j) => Math.sqrt(Math.max(0, (1 - c / (sd[i] * sd[j] || 1)) / 2))));
  let clusters = C.map((_, i) => ({ items: [i] }));
  while (clusters.length > 1) {
    let best = [0, 1, Infinity];
    for (let a = 0; a < clusters.length; a++) for (let b = a + 1; b < clusters.length; b++) {
      const d = Math.min(...clusters[a].items.flatMap(i => clusters[b].items.map(j => D[i][j])));
      if (d < best[2]) best = [a, b, d];
    }
    const [a, b] = best, merged = { items: [...clusters[a].items, ...clusters[b].items] };
    clusters = clusters.filter((_, k) => k !== a && k !== b).concat([merged]);
  }
  const order = clusters[0].items, w = Array(n).fill(1);
  const cvar = idx => { const iv = idx.map(i => 1 / C[i][i]), t = iv.reduce((x, y) => x + y, 0), u = iv.map(x => x / t);
    return idx.reduce((s, i, a) => s + idx.reduce((s2, j, b) => s2 + u[a] * u[b] * C[i][j], 0), 0); };
  const split = idx => { if (idx.length < 2) return; const h = Math.floor(idx.length / 2), L = idx.slice(0, h), R = idx.slice(h);
    const vl = cvar(L), vr = cvar(R), al = 1 - vl / (vl + vr); L.forEach(i => { w[i] *= al; }); R.forEach(i => { w[i] *= 1 - al; }); split(L); split(R); };
  split(order);
  return w;
}
export function tailRisk(w, X, alpha = 0.975) {
  /* historical VaR and expected shortfall (one day) and each holding's contribution to ES (they sum to ES) */
  const p = X.map(r => r.reduce((s, x, i) => s + x * w[i], 0)), T = p.length;
  const k = Math.max(1, Math.floor((1 - alpha) * T)), ord = p.map((x, i) => [x, i]).sort((a, b) => a[0] - b[0]).slice(0, k);
  const es = -ord.reduce((s, [x]) => s + x, 0) / k;
  return { observations: T, level: alpha, var: -ord[k - 1][0], es, tail_days: k,
           contributions: w.map((wi, i) => -wi * ord.reduce((s, [, t]) => s + X[t][i], 0) / k) };
}
export function estimatorBacktest(X, opts = {}) {
  /* walk-forward: estimate on `window` days, hold for `hold` days, re-estimate. Compares realised volatility of
     minimum-variance (sample vs Ledoit-Wolf covariance), HRP and equal weight. Decides which estimator the
     optimiser uses: shrinkage only if it delivered lower realised volatility out of sample. */
  const window = opts.window || 252, hold = opts.hold || 21, cap = opts.cap ?? 1, N = X[0]?.length || 0;
  if (X.length < window + 4 * hold || N < 2) return { insufficient: `needs ${window + 4 * hold} common days (has ${X.length})` };
  const names = ['min_var_sample', 'min_var_shrunk', 'hrp', 'equal_weight'], R = Object.fromEntries(names.map(k => [k, []])), turn = Object.fromEntries(names.map(k => [k, 0]));
  const prev = {};
  for (let t = window; t + hold <= X.length; t += hold) {
    const est = X.slice(t - window, t), lw = ledoitWolf(est);
    const W = { min_var_sample: optimise(lw.sample, { method: 'min_variance', cap }), min_var_shrunk: optimise(lw.cov, { method: 'min_variance', cap }),
                hrp: capSimplex(hrp(lw.sample), cap), equal_weight: capSimplex(Array(N).fill(1 / N), cap) };
    for (const k of names) {
      if (prev[k]) turn[k] += W[k].reduce((s, x, i) => s + Math.abs(x - prev[k][i]), 0) / 2;
      prev[k] = W[k];
      for (const r of X.slice(t, t + hold)) R[k].push(r.reduce((s, x, i) => s + x * W[k][i], 0));
    }
  }
  const vol = a => { const m = mean(a); return Math.sqrt(a.reduce((s, x) => s + (x - m) ** 2, 0) / (a.length - 1) * 252); };
  const rebal = Math.floor((X.length - window) / hold);
  const res = Object.fromEntries(names.map(k => [k, { realised_vol: vol(R[k]), annual_turnover: turn[k] / Math.max(1, rebal - 1) * (252 / hold), days: R[k].length }]));
  const useShrink = res.min_var_shrunk.realised_vol < res.min_var_sample.realised_vol;
  return { results: res, rebalances: rebal, window, hold, estimator: useShrink ? 'ledoit_wolf' : 'sample',
           note: 'Out-of-sample realised volatility; the estimator with the lower value is used for the optimiser. Past out-of-sample results are evidence, not a guarantee.' };
}
export function simulateWeights(w, syms, rets) {
  /* historical daily returns of a constant-weight portfolio on the symbols' common dates */
  const maps = syms.map(s => new Map(rets[s].dates.map((d, i) => [d, rets[s].returns[i]])));
  const dates = rets[syms[0]].dates.filter(d => maps.every(m => m.has(d)));
  return { dates, returns: dates.map(d => w.reduce((s, x, i) => s + x * maps[i].get(d), 0)) };
}
export function whatIf(weightsNow, trades, rets, opts = {}) {
  /* weightsNow: {sym: weight of the total}; trades: [{symbol, value}] (value in base currency, + buy / - sell, funded
     from or returned to cash); opts: total (portfolio value), expected {sym: annual}, costBps (default 10 + IBKR-style). */
  const total = opts.total || 1, cost = opts.costBps ?? 10;
  const after = { ...weightsNow };
  let tc = 0;
  for (const t of trades) { after[t.symbol] = (after[t.symbol] || 0) + t.value / total; tc += Math.abs(t.value) * cost / 1e4 + (t.value ? 1 : 0); }
  const neg = Object.entries(after).filter(([, x]) => x < -1e-9);
  if (neg.length) return { error: `sale exceeds the holding: ${neg.map(([s]) => s).join(', ')}` };
  const side = w => {
    const syms = Object.keys(w).filter(s => w[s] > 1e-9 && rets[s]?.returns?.length);
    const missing = Object.keys(w).filter(s => w[s] > 1e-9 && !rets[s]?.returns?.length);
    if (!syms.length) return { missing };
    const sim = simulateWeights(syms.map(s => w[s]), syms, rets);
    const R = risk(sim, null, { minObs: 20 });
    const vals = Object.values(w).filter(x => x > 1e-9), inv = vals.reduce((a, b) => a + b, 0);
    return { invested: inv, cash: 1 - inv, vol: R.volatility, max_drawdown: R.max_drawdown, hhi: vals.reduce((s, x) => s + (x / inv) ** 2, 0) || null,
             max_weight: Math.max(...vals), expected: opts.expected ? syms.reduce((s, x) => s + w[x] * (opts.expected[x] ?? 0), 0) : null, observations: sim.dates.length, missing };
  };
  return { before: side(weightsNow), after: side(after), transaction_cost: tc, cost_pct: tc / total, weights_after: after,
           note: 'risk from the constant-weight history of the holdings (no rebalancing, cash at 0%); expected returns are model/baseline estimates' };
}
export function regimeResilience(dr, phaseOf) {
  /* annualised return and volatility of daily returns grouped by the growth phase known on each day (phaseOf(date)) */
  const g = {};
  dr.dates.forEach((d, i) => { const p = phaseOf(d); if (p) (g[p] ||= []).push(dr.returns[i]); });
  return Object.fromEntries(Object.entries(g).filter(([, r]) => r.length >= 20).map(([p, r]) => {
    const m = mean(r), sd = Math.sqrt(r.reduce((s, x) => s + (x - m) ** 2, 0) / (r.length - 1));
    return [p, { annual_return: m * 252, annual_vol: sd * Math.sqrt(252), days: r.length }];
  }));
}
export function hedgeAnalysis(vs, opts = {}) {
  /* currency risk: volatility of base-currency returns vs the same holdings with currency moves removed (local returns,
     i.e. a full hedge before costs); hedge cost ≈ the short-rate differential (opts.carry {CCY: annual}) on foreign weight */
  const pos = vs.positions || {}, hed = [], unh = [];
  for (let i = 1; i < vs.dates.length; i++) {
    const d = vs.dates[i], dp = vs.dates[i - 1], V = vs.values[i - 1];
    if (!(V > 0)) continue;
    let rl = 0, rb = 0;
    for (const ser of Object.values(pos)) { const a = ser[dp], b = ser[d]; if (!a || !b || !(a.price > 0) || !(a.fx > 0)) continue;
      const w = a.value / V; rl += w * (b.price / a.price - 1); rb += w * ((b.price * b.fx) / (a.price * a.fx) - 1); }
    hed.push(rl); unh.push(rb);
  }
  if (hed.length < 40) return { insufficient: `needs 40 days of priced holdings (has ${hed.length})` };
  const sd = a => { const m = mean(a); return Math.sqrt(a.reduce((s, x) => s + (x - m) ** 2, 0) / (a.length - 1) * 252); };
  const foreign = opts.foreignWeight ?? null, carry = opts.carryCost ?? null;
  return { vol_unhedged: sd(unh), vol_hedged: sd(hed), fx_vol_effect: sd(unh) - sd(hed), days: hed.length,
           hedge_cost_annual: foreign != null && carry != null ? foreign * carry : null,
           note: 'hedged = local-currency returns of the same holdings (perfect hedge, before costs); currency can raise or lower total risk' };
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
const CSV_COLS = ['date', 'type', 'symbol', 'quantity', 'price', 'amount', 'fee', 'currency', 'fx_rate', 'ratio', 'to_currency', 'to_amount', 'note'];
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
      t[h] = ['quantity', 'price', 'amount', 'fee', 'fx_rate', 'ratio', 'to_amount'].includes(h) ? Number(x) : h === 'type' ? x.toLowerCase() : h === 'symbol' ? x.toUpperCase() : (h === 'currency' || h === 'to_currency') ? x.toUpperCase() : x; });
    if (t.type === 'opening') t.type = 'transfer_in';
    const e = validateTxn(t);
    if (e.length) errors.push(`line ${i + 2}: ${e.join('; ')}`); else rows.push(t);
  });
  return { rows, errors };
}
