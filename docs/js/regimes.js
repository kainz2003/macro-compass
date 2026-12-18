/* Regime history: point-in-time regime reconstruction and macro-strategy backtests by economy.
   Reads docs/research/regime_backtest/<version>/ (python -m compass.regime_backtest). Historical simulation only. */
(() => {
const fmtET = (t, o) => window.MCTime.fmtET(t, o);   // display in America/Toronto; data stays UTC
  const { $, $$, esc, isNum, pct, pctu, badge, table, lineChart, getJSON } = window.MC;
  const f2 = (v, d = 2) => isNum(v) ? v.toFixed(d) : '–';
  const J = {}; const load = u => (J[u] ||= getJSON(u, true).catch(() => null));
  const PH = { expansion: 'var(--pos)', recovery: 'var(--slate)', slowdown: 'var(--warn)', contraction: 'var(--neg)' };
  const STRAT = { phase: 'Phase allocation', phase_policy: 'Phase + policy' }, METH = { fixed: 'Fixed weights', vol_scaled: 'Volatility-scaled' }, REB = { M: 'Monthly', Q: 'Quarterly' };

  function tcdf(t, df) {                                       // Student-t CDF (regularised incomplete beta, continued fraction)
    const x = df / (df + t * t), a = df / 2, b = 0.5;
    const lb = lgam(a + b) - lgam(a) - lgam(b), front = Math.exp(lb + a * Math.log(x) + b * Math.log(1 - x));
    const cf = (a, b, x) => { let c = 1, d = 1 - (a + b) * x / (a + 1); d = 1 / (Math.abs(d) < 1e-30 ? 1e-30 : d); let h = d;
      for (let m = 1; m < 200; m++) { const m2 = 2 * m; for (const aa of [m * (b - m) * x / ((a - 1 + m2) * (a + m2)), -(a + m) * (a + b + m) * x / ((a + m2) * (a + 1 + m2))]) {
        d = 1 + aa * d; d = 1 / (Math.abs(d) < 1e-30 ? 1e-30 : d); c = 1 + aa / c; if (Math.abs(c) < 1e-30) c = 1e-30; h *= d * c; } } return h; };
    const ib = x < (a + 1) / (a + b + 2) ? front * cf(a, b, x) / a : 1 - front * cf(b, a, 1 - x) / b;
    return t > 0 ? 1 - ib / 2 : ib / 2;
  }
  function lgam(z) { const g = [76.18009172947146, -86.50532032941677, 24.01409824083091, -1.231739572450155, 0.1208650973866179e-2, -0.5395239384953e-5];
    let x = z, y = z, t = x + 5.5; t -= (x + 0.5) * Math.log(t); let s = 1.000000000190015; for (const c of g) s += c / ++y; return -t + Math.log(2.5066282746310005 * s / x); }
  function nwT(a, lags = 3) { const n = a.length; if (n < 12) return null; const m = a.reduce((x, y) => x + y, 0) / n, d = a.map(x => x - m);
    let v = d.reduce((s, x) => s + x * x, 0) / n; for (let k = 1; k <= lags; k++) { let c = 0; for (let i = k; i < n; i++) c += d[i] * d[i - k]; v += 2 * (1 - k / (lags + 1)) * c / n; }
    return v > 0 ? m / Math.sqrt(v / n) : null; }
  function stats(r, b, rf) {
    const n = r.length, cum = a => a.reduce((g, x) => g * (1 + x), 1), sd = a => { const m = a.reduce((x, y) => x + y, 0) / a.length; return Math.sqrt(a.reduce((s, x) => s + (x - m) ** 2, 0) / (a.length - 1)); };
    const mdd = a => { let g = 1, pk = 1, dd = 0; a.forEach(x => { g *= 1 + x; pk = Math.max(pk, g); dd = Math.min(dd, g / pk - 1); }); return dd; };
    const ann = cum(r) ** (12 / n) - 1, ex = r.map((x, i) => x - rf[i]), a = r.map((x, i) => x - b[i]), vol = sd(r) * Math.sqrt(12);
    const dn = Math.sqrt(ex.reduce((s, x) => s + Math.min(x, 0) ** 2, 0) / n) * Math.sqrt(12), te = sd(a) * Math.sqrt(12), am = a.reduce((x, y) => x + y, 0) / n;
    const t = nwT(a), dd = mdd(r);
    return { n, ann, bann: cum(b) ** (12 / n) - 1, vol, bvol: sd(b) * Math.sqrt(12), sharpe: ex.reduce((x, y) => x + y, 0) / n * 12 / vol, sortino: dn ? ex.reduce((x, y) => x + y, 0) / n * 12 / dn : null,
      dd, bdd: mdd(b), calmar: dd < 0 ? ann / -dd : null, excess: am * 12, te, ir: te ? am * 12 / te : null, hit: a.filter(x => x > 0).length / n, t, p: t == null ? null : 1 - tcdf(t, n - 1) };
  }

  window.MCViews.regimes = async (arg, params) => {
    const v = $('#view');
    const L = await load('research/regime_backtest/latest.json'), base = L?.path;
    const S = base ? await load(base + 'summary.json') : null;
    if (!S) { v.innerHTML = '<h1>Regime history</h1><div class="note">Historical regime evidence is not present in this published build. It appears after the validated research workflow completes.</div>'; return; }
    const ok = Object.entries(S.economies).filter(([, e]) => e.status === 'ok').map(([k]) => k);
    const st = { iso: params.get('e') || (ok.includes('USA') ? 'USA' : ok[0]), strat: params.get('s') || 'phase', meth: params.get('m') || 'fixed', reb: params.get('r') || 'M',
      bench: params.get('b') || 'local', from: params.get('from') || '', to: params.get('to') || '', month: params.get('mo') || '', global: params.get('view') === 'global' };
    const names = window.MC.names() || {};
    const sel = (id, opts, cur) => `<select id="${id}">${opts.map(([k, l]) => `<option value="${k}" ${k === cur ? 'selected' : ''}>${esc(l)}</option>`).join('')}</select>`;
    v.innerHTML = `<h1>Regime history</h1>
      <p class="sub clamp">What would Macro Compass have concluded at each month-end, using only what was then public — and would allocating on it have beaten a passive local benchmark? Historical simulation (${esc(S.model_version)}); every number below is a backtest.</p>
      <div class="warnbox small"><b>Read with care.</b> OECD leading indicators and IMF data are today's <i>revised</i> histories (no free vintages): a look-ahead risk, flagged on every month. Policy rates and prices are not revised. Instruments are today's US-listed country ETFs (survivorship: closed markets are absent; each series starts at its ETF's launch). Returns are in USD for strategy and benchmark alike. ${S.multiple_testing.tests} variants were tested; ${S.multiple_testing.significant_at_q10.length} survive a 10% false-discovery rate.</div>
      <div class="hform">
        <label>Economy${sel('rg-e', [['_global', 'Global comparison'], ...ok.map(k => [k, `${names[k] || k} (${k})`])], st.global ? '_global' : st.iso)}</label>
        <label>Strategy${sel('rg-s', Object.entries(STRAT), st.strat)}</label><label>Allocation${sel('rg-m', Object.entries(METH), st.meth)}</label>
        <label>Rebalancing${sel('rg-r', Object.entries(REB), st.reb)}</label><label>Benchmark${sel('rg-b', [['local', 'Local equity (buy & hold)'], ['passive', 'Passive 75/25 equity / T-bills']], st.bench)}</label>
        <label>From<input id="rg-from" type="month" value="${esc(st.from)}"></label><label>To<input id="rg-to" type="month" value="${esc(st.to)}"></label>
        <label>Inspect month<input id="rg-mo" type="month" value="${esc(st.month)}"></label></div>
      <div id="rgbody"></div>`;
    const go = extra => { const q = new URLSearchParams({ e: $('#rg-e').value === '_global' ? st.iso : $('#rg-e').value, s: $('#rg-s').value, m: $('#rg-m').value, r: $('#rg-r').value, b: $('#rg-b').value,
      from: $('#rg-from').value, to: $('#rg-to').value, ...($('#rg-mo').value ? { mo: $('#rg-mo').value } : {}), ...($('#rg-e').value === '_global' ? { view: 'global' } : {}), ...(extra || {}) });
      location.hash = '#/regimes?' + q.toString(); };
    $$('#view .hform select, #view .hform input').forEach(x => x.onchange = () => go());
    const key = `${st.strat}|${st.meth}|${st.reb}`;
    if (st.global) return globalView($('#rgbody'), S, key, st, names);
    const E = await load(base + st.iso + '.json');
    if (!E) { $('#rgbody').innerHTML = '<p class="small">No data for this economy.</p>'; return; }
    const V = E.variants[key], M = E.monthly;
    if (!V) { $('#rgbody').innerHTML = '<p class="small">This variant has too little history.</p>'; return; }
    const i0 = M.month.indexOf(V.start), months = M.month.slice(i0, i0 + V.r.length);
    const idx = months.map((m, i) => i).filter(i => (!st.from || months[i] >= st.from) && (!st.to || months[i] <= st.to));
    const pick = a => idx.map(i => a[i]);
    const r = pick(V.r), req = pick(M.r_equity.slice(i0)), rp = pick(M.r_passive.slice(i0)), rf = pick(M.r_cash.slice(i0)), ph = pick(M.phase.slice(i0)), w = pick(V.w), mm = pick(months);
    const b = st.bench === 'local' ? req : rp;
    const body = $('#rgbody');
    if (r.length < 12) { body.innerHTML = '<p class="small">Choose a period of at least 12 months.</p>'; return; }
    const X = stats(r, b, rf), full = st.bench === 'local' ? V.vs_local : V.vs_passive;
    const recs = Object.fromEntries(E.records.map(x => [x.month, x]));
    const month = st.month && recs[st.month] ? st.month : E.records.at(-1).month;
    const verdict = X.t == null ? 'too short to test' : X.t >= 2 ? 'statistically significant outperformance (single test, before multiple-testing adjustment)' : X.t <= -2 ? 'statistically significant underperformance' : 'not distinguishable from zero';
    body.innerHTML = `<h2 class="sect">Monthly regime timeline <span class="small mute">(click a month)</span></h2><div id="rgtl" class="rgtl"></div>
      <p class="small">${Object.entries(PH).map(([k, c]) => `<span style="display:inline-block;width:10px;height:10px;background:${c}"></span> ${k}`).join(' &nbsp; ')} · revision drift: ${E.revision_drift_months} stored months would be classified differently on today's data (stored records are kept unchanged).</p>
      <section class="sect" id="rgmo"></section>
      <div class="grid g21 sect"><div><h2>Strategy vs ${st.bench === 'local' ? 'local equity' : 'passive 75/25'} (${esc(mm[0])} to ${esc(mm.at(-1))})</h2><div class="fig" id="rgc" style="height:280px"></div></div>
        <div><h2>Did it beat the benchmark?</h2><p><b>${pct(X.excess, 1)}</b> a year excess, IR ${f2(X.ir)}, t ${f2(X.t, 1)} (${X.n} months): <b>${verdict}</b>.</p>
          <p class="small">Full sample: ${pct(full.excess_annualised, 1)} a year, 90% interval ${full.excess_ci90 ? `${pct(full.excess_ci90[0], 1)} to ${pct(full.excess_ci90[1], 1)}` : 'n/a'} (block bootstrap), Newey-West t ${f2(full.t_nw, 1)}, false-discovery q ${f2(S.results[st.iso]?.[key]?.[st.bench === 'local' ? 'vs_local' : 'vs_passive']?.q)} across ${S.multiple_testing.tests} tests.</p>
          <table><tbody>${[['Annualised return', pct(X.ann, 1), pct(X.bann, 1)], ['Volatility', pctu(X.vol, 1), pctu(X.bvol, 1)], ['Sharpe', f2(X.sharpe), ''], ['Sortino', f2(X.sortino), ''], ['Max drawdown', pct(X.dd, 1), pct(X.bdd, 1)], ['Calmar', f2(X.calmar), ''],
            ['Tracking error', pctu(X.te, 1), ''], ['Hit rate (months beating)', pctu(X.hit, 0), ''], ['Turnover / costs (full sample, a year)', `${pctu(full.turnover_annual, 0)} / ${pct(full.costs_annual, 2)}`, '']].map(([l, a, c]) => `<tr><td>${l}</td><td class="r">${a}</td><td class="r small">${c ? 'bench ' + c : ''}</td></tr>`).join('')}</tbody></table></div></div>
      <div class="grid g2 sect"><div><h2>Rolling excess return</h2><div class="fig" id="rgroll" style="height:220px"></div><p class="small">Cumulative excess over trailing 12, 36 and 60 months. Latest: ${Object.entries(full.rolling_latest).map(([k, x]) => `${k} ${pct(x, 1)}`).join(' · ')}.</p></div>
        <div><h2>Model deterioration</h2><p class="small">Early half (from ${esc(full.halves.early.from)}): ${pct(full.halves.early.excess, 1)} a year (t ${f2(full.halves.early.t, 1)}) · later half (from ${esc(full.halves.late.from)}): ${pct(full.halves.late.excess, 1)} (t ${f2(full.halves.late.t, 1)}).<br>
          Recent 36-month IR ${f2(full.deterioration.recent_36m_ir)} vs full-sample ${f2(full.deterioration.full_ir)}${full.deterioration.cusum_alarm_month ? `; CUSUM alarm from ${esc(full.deterioration.cusum_alarm_month)}` : ''}. ${full.deterioration.warning ? badge('deterioration warning', 'b-warn') : badge('no deterioration signal', 'b-mute')}</p>
          <h3>Which regime decisions added value</h3><div id="rgreg"></div>
          <p class="small">Attribution vs local equity (a year): allocation timing ${pct(V.vs_local.attribution.allocation_timing, 2)}, costs ${pct(V.vs_local.attribution.costs, 2)}. Currency is inside the USD ETF return; country, sector, duration and credit selection are not part of this strategy (single country equity vs T-bills).</p></div></div>
      <div class="sect"><h2>Was the classification right? <span class="small mute">(separate from investment performance)</span></h2><div id="rgacc"></div></div>
      ${E.variants.first_release_check ? `<div class="sect"><h2>First-release check (US)</h2><p class="small">${esc(E.variants.first_release_check.note)}. Agreement with the revised-CLI regime: ${pctu(E.variants.first_release_check.agreement_with_revised_cli, 0)} of ${E.variants.first_release_check.months} months; excess vs local equity ${pct(E.variants.first_release_check.vs_local.excess_annualised, 1)} a year (t ${f2(E.variants.first_release_check.vs_local.t_nw, 1)}).</p></div>` : ''}
      <details class="sect small"><summary>Method, parameters and disclosures</summary><pre style="white-space:pre-wrap">${esc(S.method)}</pre><p>${E.disclosures.map(esc).join(' · ')}</p></details>`;
    // timeline
    const tl = $('#rgtl'); tl.innerHTML = E.records.map(x => `<span title="${esc(x.month)}: ${esc(x.phase)}" data-m="${esc(x.month)}" style="background:${PH[x.phase]}" class="${x.month === month ? 'on' : ''}"></span>`).join('');
    $$('span', tl).forEach(s => s.onclick = () => go({ mo: s.dataset.m }));
    monthDetail($('#rgmo'), recs[month], E, V, months, st);
    lineChart($('#rgc'), [{ label: STRAT[st.strat], dates: mm.map(m => m + '-28'), values: cumIdx(r), width: 2.2 }, { label: st.bench === 'local' ? 'Local equity' : 'Passive 75/25', dates: mm.map(m => m + '-28'), values: cumIdx(b), width: 1.2 }], { endLabels: true, yfmt: x => x.toFixed(0) });
    const roll = n => mm.map((_, i) => i + 1 >= n ? (r.slice(i + 1 - n, i + 1).reduce((g, x) => g * (1 + x), 1) / b.slice(i + 1 - n, i + 1).reduce((g, x) => g * (1 + x), 1) - 1) * 100 : null);
    lineChart($('#rgroll'), [12, 36, 60].filter(n => mm.length > n).map((n, k) => ({ label: n + 'm', dates: mm.map(m => m + '-28'), values: roll(n), width: k ? 1 : 1.8 })), { endLabels: true, yfmt: x => x.toFixed(0) + '%' });
    table($('#rgreg'), [{ key: 'k', label: 'Regime held' }, { key: 'months', label: 'Months', num: true }, { key: 'equity_weight', label: 'Equity', num: true, fmt: x => pctu(x.equity_weight, 0) },
      { key: 'excess_annualised', label: 'Excess (a year)', num: true, fmt: x => pct(x.excess_annualised, 1) }, { key: 'equity_return_annualised', label: 'Equity return', num: true, fmt: x => pct(x.equity_return_annualised, 1) }],
      Object.entries(full.by_regime).map(([k, x]) => ({ k, ...x })));
    const A = E.accuracy;
    $('#rgacc').innerHTML = A.status ? `<p class="small">${esc(A.status)}</p>` : `<table><thead><tr><th>Phase at the time</th><th class="r">Months</th><th class="r">Next-year GDP growth</th><th class="r">Recession next year</th><th class="r">Unemployment change</th></tr></thead><tbody>
      ${Object.entries(A.by_phase).map(([k, x]) => `<tr><td>${esc(k)}</td><td class="r">${x.months}</td><td class="r">${f2(x.next_year_gdp, 1)}%</td><td class="r">${pctu(x.recession_rate, 0)}</td><td class="r">${f2(x.unemployment_change, 2)}pp</td></tr>`).join('')}
      <tr><td>All months</td><td class="r">${A.months_scored}</td><td class="r">${f2(A.base_next_year_gdp, 1)}%</td><td class="r">${pctu(A.recession.base_rate, 0)}</td><td></td></tr></tbody></table>
      <p class="small">Expansion/recovery months were followed by ${f2(A.growth_separation.calm_minus_warning_gdp, 2)}pp more growth than slowdown/contraction months (t ${f2(A.growth_separation.t, 1)}; ${esc(A.growth_separation.note)}).
      Recession warnings: ${A.recession.warning_months_followed_by_recession} warning months preceded a recession year, ${A.recession.false_positive_months} did not (precision ${pctu(A.recession.precision, 0)} vs base rate ${pctu(A.recession.base_rate, 0)}); ${A.recession.missed_recession_months} calm months preceded one (missed).
      Inflation direction hit rate ${pctu(A.inflation_direction_hit_rate, 0)} (${A.inflation_tests} months). Stability: ${f2(A.stability.changes_per_year, 1)} phase changes a year, average spell ${f2(A.stability.average_spell_months, 1)} months. Outcomes are final revised data by design.</p>`;
  };
  const cumIdx = a => { let g = 100; return a.map(x => (g *= 1 + x)); };

  function monthDetail(el, R, E, V, months, st) {
    if (!R) { el.innerHTML = ''; return; }
    const [y, m] = R.month.split('-').map(Number), nm = `${m === 12 ? y + 1 : y}-${String(m % 12 + 1).padStart(2, '0')}`;   // decided at R.month, earns from the next month
    const i = months.indexOf(nm), i0 = E.monthly.month.indexOf(V.start);
    const next = k => { if (i < 0) return null; const s = V.r.slice(i, i + k), e = E.monthly.r_equity.slice(i0 + i, i0 + i + k);
      return s.length === k ? [s.reduce((g, x) => g * (1 + x), 1) - 1, e.reduce((g, x) => g * (1 + x), 1) - 1] : null; };
    const w = i >= 0 ? V.w[i] : null, est = R.estimates_at_time || {};
    const acc = E.accuracy?.by_phase?.[R.phase];
    el.innerHTML = `<h2>${esc(R.month)}: what did Macro Compass know and do?</h2><div class="grid g2"><div>
      <h3>1. Known at the time</h3><ul class="small">${R.evidence.map(e => `<li>${esc(e.indicator)} ${f2(e.value)}${isNum(e.change_3m) ? ` (3-month change ${f2(e.change_3m)})` : ''}${isNum(e.change_6m) ? ` (6-month change ${f2(e.change_6m)}pp)` : ''} — data for ${esc(fmtET(e.as_of))} · ${esc(e.quality)}</li>`).join('')}
        ${(R.us_first_release?.evidence || []).map(e => `<li>${esc(e.indicator)} ${f2(e.value)}%${isNum(e.trend) ? ` (10-year median ${f2(e.trend)}%)` : ''} — ${esc(fmtET(e.as_of))} · ${esc(e.quality)}</li>`).join('')}</ul>
      <h3>2–3. Regime and why</h3><p><b style="color:${PH[R.phase]}">${esc(R.phase)}</b> (confidence ${pctu(R.confidence, 0)}). ${esc(R.rationale || '')}<br><span class="small">${esc(R.invalidation || '')}.${R.us_first_release ? ` First-release US data said: ${esc(R.us_first_release.phase)}.` : ''}</span></p></div>
      <div><h3>4–5. Recommendation and portfolio</h3><p>${w == null ? 'Outside the simulated period.' : `Hold <b>${pctu(w, 0)}</b> in ${esc(E.instrument.split(':')[1])} (local equity) and <b>${pctu(1 - w, 0)}</b> in US T-bills — ${w >= 0.95 ? 'fully invested' : w <= 0.4 ? 'defensive: avoid equities' : 'reduced equity risk'}.`}
        Expected equity return in this phase at the time: ${pct(est.equity_return_in_phase_annualised, 1)} a year (${est.months_of_evidence} months of earlier evidence; ${esc(est.basis || '')}).</p>
      <h3>6–7. What happened next</h3><p class="small">${[1, 3, 12].map(k => { const x = next(k); return x ? `${k} month${k > 1 ? 's' : ''}: strategy ${pct(x[0], 1)} vs local equity ${pct(x[1], 1)}` : `${k} months: not yet known`; }).join('<br>')}</p>
      <h3>9. Was the classification right?</h3><p class="small">${acc ? `Months classified "${esc(R.phase)}" were followed by ${f2(acc.next_year_gdp, 1)}% GDP growth on average (all months ${f2(E.accuracy.base_next_year_gdp, 1)}%), and a recession ${pctu(acc.recession_rate, 0)} of the time.` : 'Not yet scorable.'}</p>
      <p class="small">8 and 10 — significance and rolling effectiveness: see the panels below.</p></div></div>`;
  }

  function globalView(el, S, key, st, names) {
    const rows = Object.entries(S.results).filter(([, v]) => v[key]).map(([iso, v]) => ({ iso, name: names[iso] || iso, ...v[key].vs_local, pex: v[key].vs_passive.excess_annualised, pt: v[key].vs_passive.t_nw, pq: v[key].vs_passive.q }));
    const pos = rows.filter(r => r.excess_annualised > 0).length;
    el.innerHTML = `<h2 class="sect">Global comparison: ${esc(STRAT[st.strat])}, ${esc(METH[st.meth]).toLowerCase()}, ${esc(REB[st.reb]).toLowerCase()} rebalancing</h2>
      <p class="sub">Ranked by information ratio against each economy's own equity market (risk- and benchmark-adjusted), not by raw return. ${pos} of ${rows.length} economies show positive excess return; ${rows.filter(r => (r.q ?? 1) <= 0.1).length} are significant after the false-discovery adjustment across ${S.multiple_testing.tests} tests. Economies are not independent (common global cycle), so counts overstate the evidence.</p><div id="rgg"></div>`;
    table($('#rgg'), [{ key: 'name', label: 'Economy', fmt: r => `<a href="#/regimes?e=${r.iso}&s=${st.strat}&m=${st.meth}&r=${st.reb}">${esc(r.name)}</a>` }, { key: 'months', label: 'Months', num: true },
      { key: 'excess_annualised', label: 'Excess vs local', num: true, fmt: r => pct(r.excess_annualised, 1) }, { key: 'information_ratio', label: 'IR', num: true, fmt: r => f2(r.information_ratio) },
      { key: 't_nw', label: 't (NW)', num: true, fmt: r => f2(r.t_nw, 1) }, { key: 'q', label: 'q (FDR)', num: true, fmt: r => f2(r.q) },
      { key: 'excess_ci90', label: '90% interval', fmt: r => r.excess_ci90 ? `${pct(r.excess_ci90[0], 1)} to ${pct(r.excess_ci90[1], 1)}` : '–' },
      { key: 'max_drawdown', label: 'Max DD (bench)', num: true, fmt: r => `${pct(r.max_drawdown, 0)} (${pct(r.benchmark_max_drawdown, 0)})` }, { key: 'sharpe', label: 'Sharpe', num: true, fmt: r => f2(r.sharpe) },
      { key: 'pex', label: 'Excess vs 75/25', num: true, fmt: r => pct(r.pex, 1) }, { key: 'pt', label: 't vs 75/25', num: true, fmt: r => f2(r.pt, 1) }], rows, { sort: 'information_ratio' });
  }
  dispatchEvent(new CustomEvent('mc:view-registered', { detail: 'regimes' }));
})();
