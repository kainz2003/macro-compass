/* Macro Compass analysis core: pure functions shared by the browser app and the Node tests.
   The exposure model mirrors compass/geo.py exactly (tests/test_phase3.py checks parity). */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.MCA = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';
  const PUB_LAG_DAYS = 45;          // CLI month treated as known only 45 days after month end
  const FAVOURABLE = { Expansion: 1, Recovery: 1, Slowdown: 0, Contraction: -1 };

  function round(x, n) { if (x == null || !isFinite(x)) return null; const p = Math.pow(10, n); return Math.round(x * p) / p; }
  function addDays(iso, d) { const t = new Date(iso + 'T00:00:00Z'); t.setUTCDate(t.getUTCDate() + d); return t.toISOString().slice(0, 10); }

  /* columnar {fields, rows} -> array of objects */
  function unpack(t) { if (!t) return []; return t.rows.map(r => Object.fromEntries(t.fields.map((f, i) => [f, r[i]]))); }

  /* latest item with date <= on (ISO strings compare lexically) */
  function latestOnOrBefore(dates, on) { let best = null; for (const d of dates || []) if (d <= on && (best === null || d > best)) best = d; return best; }
  function filingAsOf(filings, on) {
    let best = null;
    for (const f of filings || []) if (f.filed && f.filed <= on && (!best || f.filed > best.filed)) best = f;
    return best;
  }

  /* ---------------- geographic exposure (mirror of compass/geo.py) ---------------- */
  function mapMember(member, meth, names) {
    const i = member.indexOf(':');
    const prefix = i >= 0 ? member.slice(0, i) : '';
    const local = i >= 0 ? member.slice(i + 1) : member;
    if (prefix === 'country') {
      const iso3 = (meth.geo_iso2 || {})[local.toUpperCase()];
      return iso3 ? { label: (names && names[iso3]) || iso3, countries: [iso3], mapping: 'country' }
                  : { label: 'Other country (' + local.toUpperCase() + ')', countries: [], mapping: 'uncovered' };
    }
    const reg = (meth.geo_regions || {})[local];
    if (['srt', 'us-gaap', 'ifrs-full'].includes(prefix) && reg) return { label: reg[0], countries: reg[1].slice(), mapping: 'region' };
    const key = local.toLowerCase().replace(/member/g, '').replace(/[^a-z]/g, '');
    for (const [kw, label, cs] of meth.geo_keywords || []) if (key.includes(kw)) return { label, countries: cs.slice(), mapping: 'inferred' };
    return { label: local.replace('Member', ''), countries: [], mapping: 'unmapped' };
  }

  function exposure(filing, scores, meth, names) {
    const cfg = meth.exposure;
    if (!filing || filing.status !== 'ok' || !(filing.segments || []).length)
      return { status: 'unavailable', reason: !filing ? 'no annual report with geographic revenue segments published by this date' : (filing.reason || filing.status) };
    const regions = []; let cov = 0, acc = 0, broad = 0;
    for (const s of filing.segments) {
      const m = mapMember(s.member, meth, names);
      const sc = m.countries.map(c => scores[c]).filter(x => x != null);
      const score = sc.length ? sc.reduce((a, b) => a + b, 0) / sc.length : null;
      const share = s.share || 0;
      if (score != null) { cov += share; acc += share * score; if (m.mapping === 'region' || m.mapping === 'inferred') broad += share; }
      regions.push({ member: s.member, label: m.label, mapping: m.mapping, countries: m.countries, share: round(share, 4),
                     score: score == null ? null : round(score, 2), countries_scored: sc.length });
    }
    if (cov <= 0) return { status: 'unavailable', reason: 'no reported segment maps to a covered economy', regions };
    const align = acc / cov;
    regions.forEach(r => { r.contribution = r.score == null ? null : round(r.share * (r.score - 50) / cov, 2); });
    const stance = align >= cfg.supportive ? 'supportive' : align <= cfg.challenging ? 'challenging' : 'neutral';
    const confidence = cov >= cfg.high_coverage && broad <= cfg.max_broad_share_high ? 'high' : cov >= cfg.medium_coverage ? 'medium' : 'low';
    return { status: 'ok', alignment: round(align, 2), stance, coverage: round(cov, 4), unattributed: round(Math.max(0, 1 - cov), 4),
             broad_share: round(broad, 4), confidence, regions, accession: filing.accession, form: filing.form,
             filed: filing.filed, accepted: filing.accepted, period_end: filing.period_end, reconciled: filing.reconciled };
  }

  /* Phase-based view of exposure, for reconstructed dates where no archived country scores exist. */
  function phaseExposure(filing, phases, meth, names) {
    if (!filing || filing.status !== 'ok') return { status: 'unavailable', reason: !filing ? 'no annual report with geographic revenue segments published by this date' : filing.status };
    const regions = []; let cov = 0, acc = 0;
    for (const s of filing.segments) {
      const m = mapMember(s.member, meth, names);
      const vals = m.countries.map(c => FAVOURABLE[phases[c]]).filter(v => v != null);
      const v = vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : null;
      if (v != null) { cov += s.share || 0; acc += (s.share || 0) * v; }
      regions.push({ label: m.label, mapping: m.mapping, share: round(s.share || 0, 4), countries: m.countries,
                     phases: m.countries.map(c => [c, phases[c] || null]), favourability: round(v, 2) });
    }
    if (cov <= 0) return { status: 'unavailable', reason: 'no reported segment maps to an economy with a reconstructed phase', regions };
    return { status: 'ok', favourability: round(acc / cov, 3), coverage: round(cov, 4), regions };
  }

  /* ---------------- reconstruction helpers (pre-archive dates) ---------------- */
  function priceAsOf(dates, values, on, weeksBack) {
    let i = -1;
    for (let k = 0; k < dates.length; k++) if (dates[k] <= on) i = k; else break;
    const j = i - (weeksBack || 0);
    if (i < 0 || j < 0) return null;
    for (let k = j; k >= Math.max(0, j - 2); k--) if (values[k] != null) return { date: dates[k], value: values[k] };
    return null;
  }
  function weeklyReturn(dates, values, on, weeksBack, skipWeeks) {
    const end = priceAsOf(dates, values, on, skipWeeks || 0), start = priceAsOf(dates, values, on, weeksBack);
    if (!end || !start || !start.value) return null;
    return end.value / start.value - 1;
  }
  function cliAsOf(series, on) {
    /* CLI values whose month had been published (month end + lag) by `on`. */
    if (!series) return [];
    const [y0, m0] = series.start.split('-').map(Number);
    const out = [];
    series.values.forEach((v, i) => {
      const y = y0 + Math.floor((m0 - 1 + i) / 12), m = ((m0 - 1 + i) % 12) + 1;
      const end = new Date(Date.UTC(y, m, 0)).toISOString().slice(0, 10);
      if (addDays(end, PUB_LAG_DAYS) <= on) out.push({ month: `${y}-${String(m).padStart(2, '0')}`, value: v });
    });
    return out;
  }
  function phaseFromCli(points) {
    if (points.length < 4) return null;
    const last = points[points.length - 1].value, chg = last - points[points.length - 4].value;
    return last < 100 ? (chg > 0 ? 'Recovery' : 'Contraction') : (chg > 0 ? 'Expansion' : 'Slowdown');
  }
  function globalTilts(phases, meth) {
    /* 60% US / 40% mean of the others, phase tilts only (no inflation overlay: no point-in-time inflation data). */
    const codes = Object.keys(meth.inflation_tilt);
    const others = Object.entries(phases).filter(([k, p]) => k !== 'USA' && p);
    const out = {};
    for (const c of codes) {
      const us = phases.USA ? (meth.phase_tilts[phases.USA][c] || 0) : 0;
      const o = others.length ? others.reduce((a, [, p]) => a + (meth.phase_tilts[p][c] || 0), 0) / others.length : 0;
      out[c] = round(0.6 * us + 0.4 * o, 4);
    }
    return out;
  }
  function rankOf(map, key) {
    const arr = Object.entries(map).filter(([, v]) => v != null).sort((a, b) => b[1] - a[1]);
    const i = arr.findIndex(([k]) => k === key);
    return i < 0 ? null : { rank: i + 1, of: arr.length };
  }

  /* ---------------- interpretation ---------------- */
  function interpret(x) {
    const factors = [];
    const add = (name, value, effect, basis) => factors.push({ name, value, effect, basis });
    if (x.exposure && x.exposure.status === 'ok') {
      if (x.exposure.alignment != null) {
        const e = x.exposure.stance === 'supportive' ? 1 : x.exposure.stance === 'challenging' ? -1 : 0;
        add('Exposure-weighted country macro score', x.exposure.alignment.toFixed(1) + ' (50 = average)', e,
            `${Math.round(x.exposure.coverage * 100)}% of revenue mapped, ${x.exposure.confidence} confidence`);
      } else if (x.exposure.favourability != null) {
        const f = x.exposure.favourability, e = f >= 0.25 ? 1 : f <= -0.25 ? -1 : 0;
        add('Revenue-weighted cycle phase (reconstructed)', f.toFixed(2) + ' on a -1 to +1 scale', e,
            `${Math.round(x.exposure.coverage * 100)}% of revenue mapped; phases from revised CLI data`);
      }
    }
    if (x.sector && x.sector.tilt != null) {
      const t = x.sector.tilt, e = t >= 0.5 ? 1 : t <= -0.5 ? -1 : 0;
      add('Sector fit with the business cycle', (t >= 0 ? '+' : '') + t.toFixed(2) + ' tilt', e, x.sector.tiltBasis || 'cycle-phase sector tilts');
    }
    if (x.sector && x.sector.rank) {
      const r = x.sector.rank, e = r.rank <= 3 ? 1 : r.rank > r.of - 3 ? -1 : 0;
      add(x.sector.rankLabel || 'Sector ranking', `#${r.rank} of ${r.of}`, e, x.sector.rankBasis || 'composite sector score');
    }
    if (x.industry && x.industry.rank) {
      const r = x.industry.rank, third = r.of / 3, e = r.rank <= third ? 1 : r.rank > r.of - third ? -1 : 0;
      add(x.industry.rankLabel || 'Industry ranking', `#${r.rank} of ${r.of}`, e, x.industry.rankBasis || 'composite industry score');
    }
    const n = factors.length, sum = factors.reduce((a, f) => a + f.effect, 0);
    let stance = 'insufficient data';
    if (n >= 2) stance = sum >= 2 ? 'supportive' : sum <= -2 ? 'challenging' : 'neutral';
    const mixed = factors.some(f => f.effect > 0) && factors.some(f => f.effect < 0);
    return { stance, score: sum, factors, mixed, rule: 'Each factor counts +1 / 0 / -1. Net +2 or more = supportive, -2 or less = challenging, otherwise neutral; fewer than two available factors = insufficient data.' };
  }

  function classifyScore(s, cfg) { if (s == null) return 'unknown'; return s >= cfg.supportive ? 'favourable' : s <= cfg.challenging ? 'unfavourable' : 'neutral'; }

  /* ---------------- backtest window metrics (mirror compass/backtest.metrics) ---------------- */
  function windowIdx(dates, from, to) {
    let a = -1, b = -1;
    for (let i = 0; i < dates.length; i++) { if (a < 0 && dates[i] >= from) a = i; if (dates[i] <= to) b = i; }
    return a < 0 || b < a ? null : [a, b];
  }
  function btMetrics(dates, nav, bench, cashIdx) {
    const pts = []; for (let i = 0; i < nav.length; i++) if (nav[i] != null) pts.push(i);
    if (pts.length < 2) return null;
    const i0 = pts[0], i1 = pts[pts.length - 1];
    const years = (new Date(dates[i1]) - new Date(dates[i0])) / (365.25 * 864e5);
    const tot = nav[i1] / nav[i0] - 1, cagr = years > 0 ? Math.pow(1 + tot, 1 / years) - 1 : null;
    const r = []; for (let k = 1; k < pts.length; k++) r.push(nav[pts[k]] / nav[pts[k - 1]] - 1);
    const mean = r.reduce((a, b) => a + b, 0) / r.length;
    const vol = r.length > 2 ? Math.sqrt(r.reduce((a, b) => a + (b - mean) ** 2, 0) / (r.length - 1)) * Math.sqrt(252) : null;
    let peak = -Infinity, mdd = 0; for (const i of pts) { peak = Math.max(peak, nav[i]); mdd = Math.min(mdd, nav[i] / peak - 1); }
    let rf = 0; if (cashIdx && cashIdx[i0] && cashIdx[i1] && years > 0) rf = Math.pow(cashIdx[i1] / cashIdx[i0], 1 / years) - 1;
    const srt = [...r].sort((a, b) => a - b), nt = Math.max(1, Math.floor(0.05 * srt.length)), es95 = srt.slice(0, nt).reduce((a, b) => a + b, 0) / nt;
    let pk = -Infinity, pkI = i0, under = 0, longest = 0, troughV = Infinity, troughI = null, recDays = null;
    for (const i of pts) { if (nav[i] >= pk) { pk = nav[i]; pkI = i; under = 0; } else { under++; longest = Math.max(longest, under); } }
    // time to recover from the maximum drawdown (trading days from trough back to the prior peak), null if not yet recovered
    { let p2 = -Infinity, pI = i0, best = 0, bPk = null, bTr = null; for (const i of pts) { if (nav[i] > p2) { p2 = nav[i]; pI = i; } const dd = nav[i] / p2 - 1; if (dd < best) { best = dd; bPk = pI; bTr = i; } }
      if (bTr != null) { const lvl = nav[bPk]; const j = pts.find(i => i > bTr && nav[i] >= lvl); recDays = j == null ? null : pts.indexOf(j) - pts.indexOf(bTr); troughI = bTr; } }
    const out = { total_return: tot, cagr, volatility: vol, sharpe: cagr != null && vol ? (cagr - rf) / vol : null, max_drawdown: mdd, years, rf,
      es95_daily: es95, longest_underwater_days: longest, recovery_days: recDays, trough_date: troughI == null ? null : dates[troughI], hit_rate_daily: r.filter(x => x > 0).length / r.length };
    if (bench && bench[i0] != null && bench[i1] != null) {
      const bt = bench[i1] / bench[i0] - 1, bc = years > 0 ? Math.pow(1 + bt, 1 / years) - 1 : null;
      out.bench_total = bt; out.bench_cagr = bc; out.excess_cagr = cagr != null && bc != null ? cagr - bc : null;
    }
    return out;
  }

  /* ---------------- Phase 6A monthly stock backtests: date ranges and statistics (mirror stockresearch.perf_stats) ---------------- */
  /* months[i] = month-end date; ret[i] = return earned over month i by the holdings chosen at months[i-1]. A range starts at the
     first rebalance on or after `start` (NAV 100 there) and ends at the last valuation on or before `end`. */
  function rangeSelect(months, start, end) {
    if (!months || !months.length) return { error: 'No backtest history available.' };
    if (start && end && start > end) return { error: 'The start date must be before the end date.' };
    const first = months[0], last = months[months.length - 1];
    if (end && end < first) return { error: `No history before ${first}.` };
    if (start && start > last) return { error: `No history after ${last}.` };
    let i0 = months.findIndex(m => m >= (start || first)); let i1 = -1;
    for (let i = 0; i < months.length; i++) if (months[i] <= (end || last)) i1 = i;
    if (i0 < 0 || i1 <= i0) return { error: 'The range must contain at least one full month after the first rebalance.' };
    return { i0, i1, effStart: months[i0], effEnd: months[i1], requested: [start || null, end || null],
             clipped: (start && start < first) || (end && end > last) || false };
  }
  function strategyRange(months, start, end, inception) {
    /* a strategy with an inception date (frozen combination) cannot start before it: the effective start moves to inception */
    const late = inception && (!start || start < inception);
    const sel = rangeSelect(months, late ? inception : start, end);
    if (!sel.error) { sel.inceptionApplied = !!late; sel.inception = inception || null; }
    else if (late && end && end < inception) sel.error = `This strategy starts on ${inception} (its factors were frozen then); choose an end date after it.`;
    return sel;
  }
  function toCAD(ret, fx) {   /* fx = CAD per USD at each month end; same conversion for portfolio and benchmarks */
    return ret.map((r, i) => (r == null || i === 0 || fx == null || fx[i] == null || fx[i - 1] == null) ? (i === 0 ? r : null) : (1 + r) * fx[i] / fx[i - 1] - 1);
  }
  function rebased(ret, i0, i1) {
    const out = [100]; let v = 100;
    for (let i = i0 + 1; i <= i1; i++) { v = ret[i] == null ? v : v * (1 + ret[i]); out.push(v); }
    return out;
  }
  function rangeStats(ret, i0, i1, rf, bench) {
    const r = [], f = [], b = [];
    for (let i = i0 + 1; i <= i1; i++) if (ret[i] != null) { r.push(ret[i]); f.push(rf && rf[i] != null ? rf[i] : 0); b.push(bench ? bench[i] : null); }
    const n = r.length; if (n < 2) return { months: n };
    const mean = a => a.reduce((x, y) => x + y, 0) / a.length;
    const sd = a => { const m = mean(a); return Math.sqrt(a.reduce((x, y) => x + (y - m) ** 2, 0) / (a.length - 1)); };
    let nav = 1, peak = 1, mdd = 0; for (const x of r) { nav *= 1 + x; peak = Math.max(peak, nav); mdd = Math.min(mdd, nav / peak - 1); }
    const ex = r.map((x, i) => x - f[i]), yrs = n / 12, cagr = Math.pow(nav, 1 / yrs) - 1;
    const dn = ex.filter(x => x < 0), dd = Math.sqrt(dn.reduce((a, x) => a + x * x, 0) / ex.length) * Math.sqrt(12);
    const out = { months: n, total_return: nav - 1, cagr, vol: sd(r) * Math.sqrt(12), sharpe: sd(ex) > 0 ? mean(ex) / sd(ex) * Math.sqrt(12) : null,
                  sortino: dn.length ? mean(ex) * 12 / dd : null, max_drawdown: mdd, calmar: mdd < 0 ? cagr / -mdd : null, win_rate: r.filter(x => x > 0).length / n };
    const pairs = b.map((x, i) => x == null ? null : i).filter(i => i != null);
    if (pairs.length) {
      let bn = 1; for (const i of pairs) bn *= 1 + b[i];
      out.bench_total = bn - 1; out.excess_cagr = cagr - (Math.pow(bn, 12 / pairs.length) - 1);
      if (pairs.length >= 36) {
        const e = pairs.map(i => ex[i]), be = pairs.map(i => b[i] - f[i]), me = mean(e), mb = mean(be);
        const cov = e.reduce((a, x, k) => a + (x - me) * (be[k] - mb), 0) / (e.length - 1), vb = sd(be) ** 2;
        out.beta = cov / vb; out.alpha_annual = (me - out.beta * mb) * 12;
      }
    }
    return out;
  }
  function annualReturns(months, ret, i0, i1) {
    const y = {}; for (let i = i0 + 1; i <= i1; i++) if (ret[i] != null) { const k = months[i].slice(0, 4); y[k] = (y[k] == null ? 1 : y[k]) * (1 + ret[i]); }
    return Object.fromEntries(Object.entries(y).map(([k, v]) => [k, v - 1]));
  }
  function holdingsInRange(rows, effStart, effEnd) {   /* rows: [start, end, ticker, ...]; intervals fully inside the range */
    return rows.filter(r => r[0] >= effStart && r[1] <= effEnd);
  }
  function consolidate(rows) {   /* merge continuous monthly intervals of the same stock; monthly rows stay available */
    const by = {}; for (const r of rows) (by[r[2]] = by[r[2]] || []).push(r);
    const out = [];
    for (const [t, rs] of Object.entries(by)) {
      rs.sort((a, b) => a[0] < b[0] ? -1 : 1);
      let cur = null;
      for (const r of rs) {
        if (cur && cur.end === r[0]) { cur.end = r[1]; cur.w.push(r[3]); cur.exit = r[7]; cur.g = cur.g == null || r[8] == null ? null : cur.g * (1 + r[8]); cur.c += r[9] || 0; cur.n += 1; if (r[10]) cur.note = r[10]; }
        else { if (cur) out.push(cur); cur = { start: r[0], end: r[1], ticker: t, w: [r[3]], rank: r[4], score: r[5], entry: r[6], exit: r[7], g: r[8] == null ? null : 1 + r[8], c: r[9] || 0, n: 1, note: r[10] }; }
      }
      if (cur) out.push(cur);
    }
    return out.map(c => ({ start: c.start, end: c.end, ticker: c.ticker, weight: c.w.reduce((a, b) => a + b, 0) / c.w.length, rank: c.rank, score: c.score,
                           entry_close: c.entry, exit_close: c.exit, total_return: c.g == null ? null : c.g - 1, contribution: c.c, months: c.n, note: c.note }));
  }
  function holdingChanges(rows) {   /* status per row: 'entered' | 'held'; exits per rebalance date */
    const byStart = {}; for (const r of rows) (byStart[r[0]] = byStart[r[0]] || new Set()).add(r[2]);
    const dates = Object.keys(byStart).sort(), exits = {};
    const status = rows.map(r => { const k = dates.indexOf(r[0]); return k > 0 && byStart[dates[k - 1]].has(r[2]) ? 'held' : 'entered'; });
    dates.forEach((d, k) => { if (k > 0) exits[d] = [...byStart[dates[k - 1]]].filter(t => !byStart[d].has(t)); });
    return { status, exits };
  }
  /* ---------------- Phase 6B valuation (mirror of compass/valuation.py core formulas; edited assumptions recompute here) ---------------- */
  function dcfFcff(p) {
    const n = p.years || 10; let rev = p.revenue0, pv = 0;
    for (let t = 1; t <= n; t++) {
      const g = p.g0 + (p.g_terminal - p.g0) * (t - 1) / Math.max(1, n - 1), nw = rev * (1 + g), ebit = nw * p.margin;
      const fcff = ebit * (1 - p.tax) + nw * p.da_pct - nw * p.capex_pct - (nw - rev) * p.nwc_pct;
      pv += fcff * Math.pow(1 + p.wacc, -t); rev = nw;
    }
    const tv = rev * (1 + p.g_terminal) * p.margin * (1 - p.tax) * (1 - p.g_terminal / p.ronic) / (p.wacc - p.g_terminal);
    return { ev: pv + tv * Math.pow(1 + p.wacc, -n), pv_explicit: pv, pv_terminal: tv * Math.pow(1 + p.wacc, -n) };
  }
  function valuePerShare(q) {   /* q = inputs_js from the valuation report, possibly edited */
    if (!q) return null;
    if (q.kind === 'ri') return q.coe > q.g ? q.book * (q.roe - q.g) / (q.coe - q.g) / q.shares : null;
    if (q.kind === 'cap') return q.coe > q.g ? q.cf * (1 + q.g) / (q.coe - q.g) / q.shares : null;
    if (q.wacc <= q.g_terminal) return null;
    const r = Object.assign({}, q, { ronic: q.roic_base == null ? q.wacc : Math.max(q.wacc, Math.min(q.roic_base, q.wacc + 0.10)) });
    return (dcfFcff(r).ev - q.debt + q.cash - q.minority) / q.shares;
  }

  /* ---------------- Phase 6B revision: dates, score history, costs, constituents ---------------- */
  const DAY = 864e5;
  function axisFormat(spanDays) { return spanDays <= 120 ? '%d %b' : spanDays <= 800 ? '%b %y' : '%Y'; }
  function rangeFrom(last, code) {   /* ISO start of a 1Y/3Y/5Y/10Y window ending at `last`; MAX/ALL -> null */
    const n = { '1Y': 1, '3Y': 3, '5Y': 5, '10Y': 10 }[code]; if (!n) return null;
    const d = new Date(last + 'T00:00:00Z'); d.setUTCFullYear(d.getUTCFullYear() - n); return d.toISOString().slice(0, 10);
  }
  function rangeAvailable(first, last, code) {   /* a range is offered only if the data cover at least 90% of it */
    if (code === 'MAX' || code === 'ALL') return !!first;
    if (code === 'S2000') return !!first && first <= '2000-01-31';
    const from = rangeFrom(last, code); return !!first && (new Date(last) - new Date(first)) >= 0.9 * (new Date(last) - new Date(from));
  }
  function seriesPoints(dates, values, from, to) {   /* observed points only: nulls stay gaps, nothing is carried forward */
    const out = []; (dates || []).forEach((d, i) => { const v = values ? values[i] : null; if (v != null && isFinite(v) && (!from || d >= from) && (!to || d <= to)) out.push([d, v]); });
    return out;
  }
  function completedMonths(months, generated) {   /* months whose month-end is on or before the generation date */
    const g = (generated || '').slice(0, 10); if (!g) return months.length;
    let n = months.length; while (n > 0 && months[n - 1] > g) n--; return n;
  }
  function navAtCost(nav, dates, periods, bps, baseBps) {
    /* costs are charged multiplicatively at each trade: NAV *= 1 - turnover x rate. Re-price every trade at `bps`. */
    if (!nav) return null; const f = new Array(nav.length).fill(1), di = {}; dates.forEach((d, i) => di[d] = i);
    let k = 1; const evs = (periods || []).map(p => [di[p.start], (1 - p.turnover * bps / 1e4) / (1 - p.turnover * baseBps / 1e4)]).filter(e => e[0] != null).sort((a, b) => a[0] - b[0]);
    let j = 0; for (let i = 0; i < nav.length; i++) { while (j < evs.length && evs[j][0] <= i) { k *= evs[j][1]; j++; } f[i] = k; }
    return nav.map((v, i) => v == null ? null : v * f[i]);
  }
  function periodOn(periods, date) { return (periods || []).find(p => p.start <= date && date < p.end) || (periods || []).find(p => p.start <= date && date <= p.end) || null; }
  function holdingsOn(periods, date) {
    /* ETF backtest: what the portfolio held on `date`, with each position's holding spell, entry/exit prices, contribution
       over the spell, score at entry and the reason it was later removed. */
    const P = periods || [], i = P.findIndex(p => p.start <= date && (date < p.end || (p.open && date <= p.end)));
    if (i < 0) return null;
    const p = P[i], rows = [];
    for (const t of Object.keys(p.weights)) {
      let a = i; while (a > 0 && P[a - 1].weights[t] != null) a--;
      let b = i; while (b < P.length - 1 && P[b + 1].weights[t] != null) b++;
      const contrib = P.slice(a, b + 1).reduce((s, q) => s + (q.contrib?.[t] || 0), 0);
      const pos = (P[a].info?.pos || {})[t] || [], cur = (p.info?.pos || {})[t] || [];
      const nx = P[b + 1], open = !nx;
      let reason = null;
      if (nx) { const r = (nx.info?.ranks || {})[t], n = nx.info?.n;
        reason = r ? `ranked #${r[0]} (score ${r[1] == null ? 'n/a' : r[1].toFixed(0)}) at the ${nx.signal} signal; top ${n || '?'} held` : `ranked below #${2 * (n || 5)} at the ${nx.signal} signal`; }
      rows.push({ ticker: t, label: cur[0] || pos[0] || t, iso3: cur[1] ?? null, sector: cur[2] ?? null, weight: p.weights[t],
        score: cur[3] ?? null, conviction: cur[4] ?? null, entry_score: pos[3] ?? null, entry_date: P[a].start, exit_date: open ? null : nx.start,
        entry_px: (P[a].px?.[t] || [])[0] ?? null, exit_px: open ? null : ((P[b].px?.[t] || [])[1] ?? null), last_px: (P[b].px?.[t] || [])[1] ?? null,
        spell_contrib: contrib, period_contrib: p.contrib?.[t] ?? null, still_held: open, removal_reason: reason });
    }
    rows.sort((x, y) => y.weight - x.weight);
    return { period: p, rows, cash: p.info?.cash ?? Math.max(0, 1 - Object.values(p.weights).reduce((x, y) => x + y, 0)) };
  }
  function stockHoldingsOn(holdings, months, date) {
    /* stock research: rows [start, end, ticker, weight, rank, score, entry, exit, ret, contrib, note] for the month containing date */
    const H = holdings || [], row = H.find(h => h[0] <= date && date < h[1]) || H.find(h => h[0] < date && date <= h[1]); if (!row) return null;
    const s0 = row[0], live = H.filter(h => h[0] === s0), byT = {};
    H.forEach(h => (byT[h[2]] = byT[h[2]] || []).push(h));
    const nextStart = months[months.indexOf(s0) + 1];
    return { start: s0, end: row[1], rows: live.map(h => {
      const sp = byT[h[2]].sort((a, b) => a[0] < b[0] ? -1 : 1); let a = sp.indexOf(h), b = a;
      while (a > 0 && sp[a - 1][1] === sp[a][0]) a--; while (b < sp.length - 1 && sp[b + 1][0] === sp[b][1]) b++;
      const contrib = sp.slice(a, b + 1).reduce((s, x) => s + (x[9] || 0), 0);
      const exitD = b < sp.length - 1 || sp[b][1] !== months[months.length - 1] ? sp[b][1] : null;
      return { ticker: h[2], weight: h[3], rank: h[4], score: h[5], entry_date: sp[a][0], entry_px: sp[a][6], exit_date: exitD, exit_px: exitD ? sp[b][7] : null,
        month_return: h[8], month_contrib: h[9], spell_contrib: contrib, note: h[10] || null,
        removal_reason: exitD ? (sp[b][10] || `not in the top 10 at the ${exitD} rebalance`) : null };
    }).sort((x, y) => (x.rank || 99) - (y.rank || 99)), next: nextStart || null };
  }

  function drawdown(nav) { let peak = -Infinity; return nav.map(v => { if (v == null) return null; peak = Math.max(peak, v); return v / peak - 1; }); }

  return { axisFormat, rangeFrom, rangeAvailable, seriesPoints, completedMonths, navAtCost, periodOn, holdingsOn, stockHoldingsOn, dcfFcff, valuePerShare, rangeSelect, strategyRange, toCAD, rebased, rangeStats, annualReturns, holdingsInRange, holdingChanges, consolidate, windowIdx, btMetrics, drawdown, unpack, latestOnOrBefore, filingAsOf, mapMember, exposure, phaseExposure, priceAsOf, weeklyReturn,
           cliAsOf, phaseFromCli, globalTilts, rankOf, interpret, classifyScore, addDays, FAVOURABLE, PUB_LAG_DAYS };
});
