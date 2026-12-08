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
    const out = { total_return: tot, cagr, volatility: vol, sharpe: cagr != null && vol ? (cagr - rf) / vol : null, max_drawdown: mdd, years, rf };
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
  function drawdown(nav) { let peak = -Infinity; return nav.map(v => { if (v == null) return null; peak = Math.max(peak, v); return v / peak - 1; }); }

  return { rangeSelect, strategyRange, toCAD, rebased, rangeStats, annualReturns, holdingsInRange, holdingChanges, consolidate, windowIdx, btMetrics, drawdown, unpack, latestOnOrBefore, filingAsOf, mapMember, exposure, phaseExposure, priceAsOf, weeklyReturn,
           cliAsOf, phaseFromCli, globalTilts, rankOf, interpret, classifyScore, addDays, FAVOURABLE, PUB_LAG_DAYS };
});
