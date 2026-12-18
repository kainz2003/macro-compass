/* RESEARCH LAYER pages: the restored v4 readiness ladder and research ranking, its point-in-time validation against
   the production ranking, research opportunities and the shadow forecast contract. Nothing here is actionable:
   no button, link or value on these pages reaches the Command centre, the desk or a proposal. Production scores
   (stock-v1, docs/data.json) are shown beside research scores only for comparison, each with its layer badge. */
(() => {
  const M = window.MC, W = window.MCViews, { $, esc, badge, getJSON } = M;
  const J = u => getJSON(u, true).catch(() => null);
  const RES = () => badge('RESEARCH LAYER', 'b-warn'), PROD = () => badge('PRODUCTION', 'b-ok');
  const n2 = v => typeof v === 'number' && Number.isFinite(v) ? v.toFixed(2) : '–';
  const n3 = v => typeof v === 'number' && Number.isFinite(v) ? v.toFixed(3) : '–';
  const pc = (v, d = 0) => typeof v === 'number' && Number.isFinite(v) ? `${(v * 100).toFixed(d).replace(/^-(0\.?0*)$/, '$1')}%` : '–';
  const notBuilt = what => `<div class="warnbox">${esc(what)} has not been built in this deployment. It is produced by <code>python -m compass.company_ranking</code>,
    <code>python -m compass.company_ranking_validation</code> and <code>python -m compass.forecast_contract</code> (research layer; not part of the scheduled workflows).</div>`;
  const drivers = r => Object.entries(r.components || {}).map(([k, v]) => [k, v, (v - 0.5) * ((window.__rkW || {})[k] || 0)])
    .sort((a, b) => Math.abs(b[2]) - Math.abs(a[2])).slice(0, 3).map(([k, v]) => `${k} ${n2(v)}`).join(' · ');

  W.rranking = async () => {
    $('#view').innerHTML = '<h1>Research ranking</h1><p class="sub">Loading…</p>';
    const [R, V, F] = await Promise.all([J('research/research_ranking.json'), J('research/research_ranking_validation.json'), J('research/security_forecasts.json')]);
    if (!R) { $('#view').innerHTML = `<h1>Research ranking ${RES()}</h1>${notBuilt('The research ranking')}`; return; }
    window.__rkW = R.weights || {};
    const el = (R.rows || []).filter(r => r.rank).sort((a, b) => a.rank - b.rank);
    const lc = R.ladder_counts || {};
    const v = V || {}, ic = v.ic || {}, sp = v.top10_minus_eligible_1m || {}, ag = v.agreement || {}, fi = v.replay_fidelity || {};
    const icRow = (m, lab) => `<tr><td>${lab}</td>${['1m', '3m', '6m'].map(h => { const s = (ic[m] || {})[h] || {}; return `<td class="r">${n3(s.mean_ic)}</td><td class="r">${n2(s.nw_t)}</td><td class="r">${n3(s.p_two_sided)}</td>`; }).join('')}
      <td class="r">${pc((sp[m] || {}).annualised, 1)}</td></tr>`;
    const gate = F?.signal_gate;
    $('#view').innerHTML = `<h1>Research ranking ${RES()}</h1>
      <p class="sub">${esc(R.disclaimer || '')} Model ${esc(R.version || '')} · market data ${esc(R.market_date || '–')}.</p>
      <div class="warnbox">Not actionable. This ranking cannot authorise a trade or change a production proposal; the Command centre uses only the production ranking.</div>
      <h2 class="sect">Readiness ladder</h2>
      <div class="scroll"><table class="tbl" id="rk-ladder"><thead><tr>${(R.ladder || []).map((k, i) => `<th class="r">${i + 1}. ${esc(k)}</th>`).join('')}</tr></thead>
        <tbody><tr>${(R.ladder || []).map(k => `<td class="r">${lc[k] ?? 0}</td>`).join('')}</tr></tbody></table></div>
      <p class="small">${R.companies} companies, each at the highest level it reaches; the reason it stops is recorded. As coded in v4 (kept unchanged), a company at level 5 or above that passes every eligibility gate is promoted to level 7.</p>
      <h2 class="sect">Point-in-time validation against production</h2>
      ${V ? `<p class="small">${esc(v.window?.first_evaluated_month || '–')} to ${esc(v.window?.last_month_end || '–')}, ${v.universe} companies (${esc(v.universe_type || '')}), costs: ${esc(v.costs || '')}.
        Mean monthly Spearman rank IC on the research-eligible set, Newey-West t, two-sided p; top 10 minus the eligible equal-weight average (1 month, annualised).</p>
        <div class="scroll"><table class="tbl" id="rk-valid"><thead><tr><th>Model</th><th class="r">IC 1m</th><th class="r">t</th><th class="r">p</th><th class="r">IC 3m</th><th class="r">t</th><th class="r">p</th><th class="r">IC 6m</th><th class="r">t</th><th class="r">p</th><th class="r">Top 10 − eligible</th></tr></thead>
        <tbody>${icRow('research', `Research ranking ${RES()}`)}${icRow('v1_partial', `Production stock-v1 (partial) ${PROD()}`)}${icRow('v2', 'stock-v2 (research model)')}</tbody></table></div>
        <p class="small">Agreement with production: mean rank correlation ${n3(ag.mean_rank_corr_research_vs_v1_partial)}, mean top-10 overlap ${n2(ag.mean_top10_overlap)} of 10.
        Replay fidelity: ${esc(fi.replay_date || '–')} replay vs live ranking Spearman ${n3(fi.spearman)} (${fi.both_eligible ?? '–'} names; top-10 overlap ${fi.top10_overlap ?? '–'}).
        ${esc(v.comparators?.v1_partial || '')}. Survivorship-biased (today's companies), short sample, zero costs: not evidence of future returns.</p>` : notBuilt('The point-in-time validation')}
      <h2 class="sect">Shadow forecast contract</h2>
      ${F ? `<p class="small">${F.summary?.securities ?? 0} securities, ${F.summary?.with_signal ?? 0} with a research signal. Signal gate: ${gate?.passed ? badge('PASSED', 'b-ok') : badge('NOT PASSED', 'b-bad')} ${esc(gate?.reason || '')}.
        ${gate?.passed ? '' : 'Expected excess returns are 0: the contract is a risk forecast only (volatility, intervals, downside).'}</p>` : notBuilt('The shadow forecast contract')}
      <h2 class="sect">Research opportunities ${RES()}</h2>
      <p class="small">Top of the research ranking with the components that move each score most. Convergence upside assumes the price moves to the production model's base value over 3 years; it is a model assumption, not a forecast. ${esc(R.calibration_note || '')}</p>
      <div class="scroll"><table class="tbl" id="rk-opps"><thead><tr><th class="r">Research rank</th><th>Company</th><th class="r">Research score</th><th>Main drivers</th><th class="r">Convergence upside</th><th class="r">Bear-case return / yr</th><th class="r">Production score ${PROD()}</th><th class="r">Production rank</th></tr></thead>
        <tbody>${el.slice(0, 25).map(r => `<tr><td class="r">${r.rank}</td><td><a href="#/stock/${encodeURIComponent(r.ticker)}">${esc(r.ticker)}</a> <span class="small">${esc(r.name || '')}</span></td>
          <td class="r">${n3(r.score)}</td><td class="small">${esc(drivers(r))}</td><td class="r">${pc(r.upside)}</td><td class="r">${pc(r.er_bear, 1)}</td>
          <td class="r">${r.production ? n2(r.production.score) : '–'}</td><td class="r">${r.production?.rank ?? '–'}</td></tr>`).join('')}</tbody></table></div>
      ${(R.changes || []).length ? `<h2 class="sect">Changes since the previous build</h2><ul class="small">${R.changes.slice(0, 15).map(c => `<li>${esc(c.ticker)}: ${esc(c.change)}${c.why ? ` (${esc(c.why)})` : ''}</li>`).join('')}</ul>` : ''}
      <details class="small"><summary>Method</summary><pre class="small" style="white-space:pre-wrap">${esc(R.method || '')}</pre>${V ? `<pre class="small" style="white-space:pre-wrap">${esc(v.method || '')}</pre>` : ''}</details>`;
  };

  /* security and stock pages: the research view of one company, clearly separated from production */
  W._researchPanel = async sym => {
    const [R, F] = await Promise.all([J('research/research_ranking.json'), J('research/security_forecasts.json')]);
    if (!R) return;
    window.__rkW = R.weights || {};
    const r = (R.rows || []).find(x => x.ticker === sym);
    const f = (F?.securities || []).find(x => x.ticker === sym);
    const sec = document.createElement('section'); sec.className = 'sect'; sec.id = 'research-panel';
    if (!r) { sec.innerHTML = `<h2>Research view ${RES()}</h2><p class="small">Not in the research ranking (${esc(R.market_date || '')}).</p>`; $('#view').append(sec); return; }
    const h12 = f?.horizons?.['12'];
    sec.innerHTML = `<h2>Research view ${RES()}</h2>
      <p class="small">Not actionable; the production score drives recommendations. <a href="#/rranking">Research ranking and its validation</a>.</p>
      <table class="tbl"><tbody>
        <tr><td>Readiness level</td><td>${r.level} of 7 · ${esc((R.ladder || [])[r.level - 1] || '')}${r.stops_at ? ` <span class="small">(${esc(r.stops_at)})</span>` : ''}</td></tr>
        <tr><td>Research rank / score</td><td>${r.rank ? `${r.rank} of ${R.eligible} · ${n3(r.score)}` : 'not ranked'}</td></tr>
        ${r.components ? `<tr><td>Components (percentiles)</td><td class="small">${Object.entries(r.components).map(([k, v]) => `${esc(k)} ${n2(v)}`).join(' · ')}${(r.missing_components || []).length ? ` · missing: ${esc(r.missing_components.join(', '))}` : ''}</td></tr>` : ''}
        ${r.value != null ? `<tr><td>Convergence (3 years)</td><td>base value ${n2(r.value)} vs price ${n2(r.price)} (${pc(r.upside)}); bear-case ${pc(r.er_bear, 1)} / yr <span class="small">model assumption, not a forecast</span></td></tr>` : ''}
        <tr><td>Production score ${PROD()}</td><td>${r.production ? `${n2(r.production.score)} · rank ${r.production.rank ?? '–'} (stock-v1)` : 'not scored by production'}</td></tr>
        ${h12 ? `<tr><td>Shadow forecast, 12 months</td><td>expected ${pc(h12.expected_return, 1)} (excess ${pc(h12.expected_excess, 1)}) · 90% excess interval ${pc(h12.excess_interval_90?.[0], 0)} to ${pc(h12.excess_interval_90?.[1], 0)} · 5th percentile ${pc(h12.p05_return, 0)}
          <span class="small">${F.signal_gate?.passed ? '' : 'signal gate not passed: risk forecast only'}</span></td></tr>` : ''}
      </tbody></table>`;
    $('#view').append(sec);
  };

  /* Governance › Coverage: one funnel from membership to research forecasts; counts are what the files contain */
  W._coverageFunnel = async () => {
    const [mc, cv, rk, F] = await Promise.all(['research/global/macro_coverage.json', 'universe/coverage.json', 'research/research_ranking.json', 'research/security_forecasts.json'].map(J));
    const eco = mc?.economies || [], dims = eco.length ? Object.keys(eco[0].dimensions || {}) : [];
    const have = e => dims.filter(k => e.dimensions?.[k]?.available && !e.dimensions?.[k]?.stale).length;
    const T = cv?.tiers || {};
    const sec = document.createElement('section'); sec.className = 'sect'; sec.id = 'cov-funnel';
    sec.innerHTML = `<h2>Coverage funnel</h2><div class="grid g2">
      <div><h3>Economies: ${eco.length}</h3><table class="tbl"><tbody>
        <tr><td>Scored by the production country model</td><td class="r">${eco.filter(e => e.production).length}</td></tr>
        <tr><td>All ${dims.length} dimensions available and current</td><td class="r">${eco.filter(e => have(e) === dims.length).length}</td></tr>
        <tr><td>Partial</td><td class="r">${eco.filter(e => have(e) > 0 && have(e) < dims.length).length}</td></tr></tbody></table>
        <p class="small">Dimensions: ${esc(dims.join(', '))} (research/global/macro_coverage.json, ${esc(String(mc?.meta?.generated || 'unknown').slice(0, 10))}).</p></div>
      <div><h3>Investment universe</h3><table class="tbl"><tbody>
        <tr><td>Securities in the security master</td><td class="r">${cv?.total_securities ?? T.discovered ?? '–'}</td></tr>
        <tr><td>Identifiers validated</td><td class="r">${T.identifier_validated ?? '–'}</td></tr>
        <tr><td>With price history</td><td class="r">${T.price ?? '–'}</td></tr>
        <tr><td>Research-ready</td><td class="r">${T.research_ready ?? '–'}</td></tr>
        <tr><td>Research ranking: on the ladder (all gates passed) ${RES()}</td><td class="r">${rk ? `${rk.companies} (${rk.eligible})` : 'not built'}</td></tr>
        <tr><td>Shadow forecasts ${RES()}</td><td class="r">${F ? F.summary?.securities ?? '–' : 'not built'}</td></tr></tbody></table></div></div>`;
    const h = $('#view h1'); if (h) h.after(sec); else $('#view').prepend(sec);
  };
})();
