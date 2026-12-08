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
  function drawdown(nav) { let peak = -Infinity; return nav.map(v => { if (v == null) return null; peak = Math.max(peak, v); return v / peak - 1; }); }

  return { windowIdx, btMetrics, drawdown, unpack, latestOnOrBefore, filingAsOf, mapMember, exposure, phaseExposure, priceAsOf, weeklyReturn,
           cliAsOf, phaseFromCli, globalTilts, rankOf, interpret, classifyScore, addDays, FAVOURABLE, PUB_LAG_DAYS };
});
