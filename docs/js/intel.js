/* Macro Compass intelligence views: forecasts & regimes, forecast accuracy, news intelligence (page + sidebars),
   scenarios, opportunity scanner and paper trading. Reads generated files only (docs/forecasts.json, docs/news.json,
   docs/scenarios.json, docs/companies/index.json, docs/paper/summary.json); every number keeps its source and kind. */
(() => {
  const M = window.MC;
  const { $, $$, esc, isNum, pct, pctu, badge, table, lineChart, getJSON } = M;
  const J = {};
  const load = u => (J[u] ||= getJSON(u, true).catch(() => null));
  const f2 = (v, d = 2) => isNum(v) ? v.toFixed(d) : '–';
  const name = iso => (M.names() || {})[iso] || iso;
  const kindBadge = k => badge(k, { observed: 'b-ok', consensus: 'b-slate', model: 'b-warn', scenario: 'b-mute', assumption: 'b-mute' }[k] || 'b-mute');
  const missing = (what, how) => `<div class="note">${esc(what)} is not available yet. <span class="small">${esc(how)}</span></div>`;
  const PH = { expansion: 'b-ok', recovery: 'b-slate', slowdown: 'b-warn', contraction: 'b-bad' };
  const VAR = { NGDP_RPCH: 'Real GDP growth', PCPIPCH: 'CPI inflation', LUR: 'Unemployment' };

  /* ---------------- forecasts & regimes ---------------- */
  window.MCViews.forecasts = async (arg) => {
    const F = await load('forecasts.json'), v = $('#view');
    if (!F) { v.innerHTML = '<h1>Forecasts and regimes</h1>' + missing('docs/forecasts.json', 'It is produced by the daily market-data run (python -m compass.forecast).'); return; }
    const E = F.economies, isos = Object.keys(E);
    const iso = arg && E[arg] ? arg : (E.USA ? 'USA' : isos[0]);
    const rows = isos.map(k => { const e = E[k], g = e.regime?.growth, inf = e.regime?.inflation, liq = e.regime?.liquidity, gdp = e.annual?.NGDP_RPCH?.forecasts?.[1], cpi = e.annual?.PCPIPCH?.forecasts?.[1];
      return { iso: k, name: e.name, region: e.region, phase: g?.phase, conf: g?.confidence, infl: inf?.regime, liq: liq?.regime, gdp: gdp?.value, gdp_c: gdp?.consensus_imf, gdp_t: gdp?.target, cpi: cpi?.value, cpi_c: cpi?.consensus_imf }; });
    const phases = rows.reduce((m, r) => { if (r.phase) m[r.phase] = (m[r.phase] || 0) + 1; return m; }, {});
    v.innerHTML = `<h1>Forecasts and regimes</h1>
      <p class="sub clamp">Model forecasts for ${isos.length} economies with rolling-origin backtests against a naive baseline, the IMF consensus alongside, and multi-dimensional regimes. Generated ${esc(F.meta.generated)} from the macro panel of ${esc(F.meta.panel_generated || 'n/a')}. ${kindBadge('observed')} data ${kindBadge('consensus')} IMF ${kindBadge('model')} estimates.</p>
      <div class="kpis">${['expansion', 'slowdown', 'contraction', 'recovery'].map(p => `<div class="kpi"><b>${phases[p] || 0}</b><span>${badge(p, PH[p])} (OECD CLI)</span></div>`).join('')}</div>
      <div class="sect" id="frt"></div>
      <div class="sect"><h2 id="fdh">${esc(name(iso))}</h2><select id="fsel" aria-label="Economy">${isos.map(k => `<option value="${k}" ${k === iso ? 'selected' : ''}>${esc(E[k].name)}</option>`).join('')}</select><div id="fdet"></div></div>
      <p class="small">${esc(F.meta.not_covered)}.</p>`;
    table($('#frt'), [{ key: 'name', label: 'Economy', fmt: r => `<a href="#/forecasts/${r.iso}">${esc(r.name)}</a>` }, { key: 'region', label: 'Region' },
      { key: 'phase', label: 'Growth phase', fmt: r => r.phase ? badge(r.phase, PH[r.phase]) : '<span class="small">no CLI</span>' }, { key: 'conf', label: 'Conf.', num: true, fmt: r => f2(r.conf) },
      { key: 'infl', label: 'Inflation regime', fmt: r => esc(r.infl || '–') }, { key: 'liq', label: 'Policy', fmt: r => `<span class="small">${esc(r.liq || '–')}</span>` },
      { key: 'gdp', label: 'GDP next yr (model)', num: true, fmt: r => r.gdp == null ? '–' : `${f2(r.gdp, 1)}%` }, { key: 'gdp_c', label: 'IMF', num: true, fmt: r => r.gdp_c == null ? '–' : `${f2(r.gdp_c, 1)}%` },
      { key: 'cpi', label: 'CPI next yr (model)', num: true, fmt: r => r.cpi == null ? '–' : `${f2(r.cpi, 1)}%` }, { key: 'cpi_c', label: 'IMF', num: true, fmt: r => r.cpi_c == null ? '–' : `${f2(r.cpi_c, 1)}%` }], rows, { sort: 'name', dir: 1 });
    $('#fsel').onchange = e => { location.hash = '#/forecasts/' + e.target.value; };
    detail($('#fdet'), E[iso], iso);
  };
  function detail(el, e, iso) {
    const R = e.regime || {}, g = R.growth, inf = R.inflation, liq = R.liquidity, cr = R.credit, an = e.analogues;
    const fc = (code, f) => `<div class="sect"><h3>${esc(VAR[code] || code)} <span class="small">(${esc(f.unit)}; last actual ${f.last_actual[0]}: ${f2(f.last_actual[1], 1)})</span></h3>
      <div class="scroll"><table><thead><tr><th>Target</th><th>Primary</th><th class="r">Forecast</th><th class="r">80% interval</th><th class="r">IMF consensus</th><th class="r">Ensemble U</th><th class="r">Dir. acc.</th><th class="r">Coverage</th><th>Other models</th></tr></thead><tbody>
      ${f.forecasts.map(x => { const b = x.backtest[x.primary_model] || {}, en = x.backtest.ensemble || {};
        return `<tr><td>${x.target}</td><td>${esc(x.primary_model)}${x.beats_naive ? '' : ' ' + badge('baseline', 'b-mute')}</td><td class="r"><b>${f2(x.value, 2)}</b></td><td class="r">${x.interval80 ? x.interval80.map(z => f2(z, 1)).join(' to ') : '–'}</td>
          <td class="r">${x.consensus_imf == null ? '–' : f2(x.consensus_imf, 1)}</td><td class="r" title="RMSE / naive RMSE over ${en.n || 0} backtest origins">${f2(en.theil_u)}</td><td class="r">${pctu(b.directional_accuracy, 0)}</td><td class="r" title="share of past outcomes inside the 80% interval (target 80%)">${pctu(x.coverage80, 0)}</td>
          <td class="small">${Object.entries(x.models).filter(([m]) => m !== x.primary_model).map(([m, z]) => `${esc(m)} ${f2(z, 1)}`).join(' · ')}</td></tr>`; }).join('')}</tbody></table></div><div class="fig" id="fch-${code}" style="height:180px"></div></div>`;
    const mf = (key, f) => `<div class="sect"><h3>${key === 'CBPOL' ? 'Policy rate' : 'OECD leading indicator'} <span class="small">(last ${esc(f.last[0])}: ${f2(f.last[1], 2)})</span></h3>
      <div class="scroll"><table><thead><tr><th>Horizon</th><th>Target</th><th>Primary</th><th class="r">Forecast</th><th class="r">80% interval</th><th class="r">Ensemble U</th></tr></thead><tbody>
      ${f.forecasts.map(x => `<tr><td>${x.horizon_months}m</td><td>${esc(x.target)}</td><td>${esc(x.primary_model)}</td><td class="r">${f2(x.value, 2)}</td><td class="r">${x.interval80 ? x.interval80.map(z => f2(z, 2)).join(' to ') : '–'}</td><td class="r">${f2(x.backtest.ensemble?.theil_u)}</td></tr>`).join('')}</tbody></table></div></div>`;
    el.innerHTML = `<div class="grid g3">
        <div><h3>Growth cycle</h3>${g ? `<p>${badge(g.phase, PH[g.phase])} confidence ${f2(g.confidence)}</p><p class="small">CLI ${f2(g.cli, 2)} (${esc(g.as_of)}), 3-month ${g.cli_3m_change >= 0 ? '+' : ''}${f2(g.cli_3m_change, 2)}, 6-month ${g.cli_6m_change >= 0 ? '+' : ''}${f2(g.cli_6m_change, 2)}. <b>Invalidation:</b> ${esc(g.invalidation)}.</p>` : '<p class="small">No OECD leading indicator for this economy.</p>'}</div>
        <div><h3>Inflation and policy</h3>${inf ? `<p>${esc(inf.regime)}</p><p class="small">CPI ${f2(inf.cpi_previous_year, 1)}% → ${f2(inf.cpi_current_year, 1)}% (${esc(inf.basis)}).</p>` : '<p class="small">–</p>'}${liq ? `<p class="small">${esc(liq.regime)}: policy rate ${f2(liq.policy_rate, 2)}% (${liq.change_6m >= 0 ? '+' : ''}${f2(liq.change_6m, 2)}pp in 6 months, ${esc(liq.as_of)}).</p>` : ''}${cr ? `<p class="small">Credit: ${esc(cr.status)}${cr.reason ? ' — ' + esc(cr.reason) : ` (HY − Treasury 3m ${pct(cr.hy_minus_treasury_3m, 1)})`}</p>` : ''}</div>
        <div><h3>Evidence</h3><p class="small"><b>Supporting:</b> ${(R.supporting || []).map(esc).join('; ') || '–'}</p><p class="small"><b>Contradicting:</b> ${(R.contradicting || []).map(esc).join('; ') || '–'}</p></div></div>
      ${an ? `<div class="sect"><h3>Historical analogues</h3><div class="scroll"><table><thead><tr><th>Month</th><th class="r">Distance</th><th class="r">CLI</th><th class="r">CPI</th><th class="r">Policy rate</th><th class="r">CLI next 12m</th><th class="r">Equity next 12m (USD ETF)</th></tr></thead><tbody>${an.analogues.map(a => `<tr><td>${esc(a.month)}</td><td class="r">${f2(a.distance)}</td><td class="r">${f2(a.cli, 1)}</td><td class="r">${f2(a.cpi, 1)}</td><td class="r">${f2(a.policy_rate, 2)}</td><td class="r">${a.next_12m_cli_change >= 0 ? '+' : ''}${f2(a.next_12m_cli_change, 2)}</td><td class="r">${pct(a.next_12m_equity_return_usd, 1)}</td></tr>`).join('')}</tbody></table></div><p class="small">Now: ${esc(an.current.month)} · ${esc(an.limitations)}.</p></div>` : ''}
      ${Object.entries(e.annual || {}).map(([c, f]) => fc(c, f)).join('')}${Object.entries(e.monthly || {}).map(([k, f]) => mf(k, f)).join('')}`;
    for (const [c, f] of Object.entries(e.annual || {})) {
      const h = f.history, fx = f.forecasts;
      lineChart($(`#fch-${c}`), [{ label: 'Actual', dates: h.map(x => `${x[0]}-07-01`), values: h.map(x => x[1]), width: 2 },
        { label: 'Model', dates: [`${f.last_actual[0]}-07-01`, ...fx.map(x => `${x.target}-07-01`)], values: [f.last_actual[1], ...fx.map(x => x.value)], dash: true },
        { label: 'IMF', dates: fx.filter(x => x.consensus_imf != null).map(x => `${x.target}-07-01`), values: fx.filter(x => x.consensus_imf != null).map(x => x.consensus_imf), color: M.colours().mute }], { endLabels: true, yfmt: v => v.toFixed(1) });
    }
  }

  /* ---------------- forecast accuracy ---------------- */
  window.MCViews.accuracy = async () => {
    const F = await load('forecasts.json'), v = $('#view');
    if (!F) { v.innerHTML = '<h1>Forecast accuracy</h1>' + missing('docs/forecasts.json', 'Produced by the daily market-data run.'); return; }
    const rows = [];
    for (const [iso, e] of Object.entries(F.economies)) for (const [code, f] of Object.entries(e.annual || {})) for (const x of f.forecasts)
      for (const [m, b] of Object.entries(x.backtest)) if (b.n) rows.push({ iso, name: e.name, var: VAR[code], h: x.horizon_years, model: m, ...b });
    const agg = {};
    rows.forEach(r => { const k = `${r.var}|${r.h}|${r.model}`; const a = agg[k] ||= { var: r.var, h: r.h, model: r.model, n: 0, u: [], mae: [], dir: [] }; a.n++; if (isNum(r.theil_u)) a.u.push(r.theil_u); a.mae.push(r.mae); if (isNum(r.directional_accuracy)) a.dir.push(r.directional_accuracy); });
    const med = a => { if (!a.length) return null; const s = [...a].sort((x, y) => x - y); return s[Math.floor(s.length / 2)]; };
    const A = Object.values(agg).map(a => ({ ...a, u: med(a.u), mae: med(a.mae), dir: med(a.dir), beat: rows.filter(r => r.var === a.var && r.h === a.h && r.model === a.model && r.theil_u < 1).length }));
    const live = Object.entries(F.live_accuracy || {}).map(([k, s]) => ({ key: k, ...s }));
    v.innerHTML = `<h1>Forecast accuracy</h1>
      <p class="sub clamp">Pseudo-out-of-sample backtests: at every origin each model is refitted on data available up to that year only and scored on the following years. Theil's U below 1 means the model beats the naive (no-change) baseline. Revised data are used for every model alike, which flatters all of them; live accuracy from stored vintages removes that bias as actuals arrive.</p>
      <h2>Backtest summary (median across economies)</h2><div id="acs"></div>
      <h2 class="sect">Live accuracy (stored vintages vs later actuals)</h2>${live.length ? '<div id="acl"></div>' : '<p class="small">No vintage has reached its target period yet. Vintages are stored on each run that changes the forecasts (docs/history/forecast_vintages.json); the first annual targets resolve when the IMF publishes the next actuals.</p>'}
      <p class="small sect">${esc(F.meta.method.split('VALIDATION')[1]?.split('VINTAGES')[0] || '')}</p>`;
    table($('#acs'), [{ key: 'var', label: 'Variable' }, { key: 'h', label: 'Horizon (years)', num: true }, { key: 'model', label: 'Model' }, { key: 'n', label: 'Economies', num: true },
      { key: 'u', label: "Median Theil's U", num: true, fmt: r => isNum(r.u) ? `<span class="${r.u < 1 ? 'up' : 'dn'}">${f2(r.u)}</span>` : '–' }, { key: 'beat', label: 'Beat naive', num: true, fmt: r => `${r.beat} / ${r.n}` },
      { key: 'mae', label: 'Median MAE (pp)', num: true, fmt: r => f2(r.mae) }, { key: 'dir', label: 'Direction right', num: true, fmt: r => pctu(r.dir, 0) }], A.filter(a => a.model !== 'naive'), { sort: 'u', dir: 1 });
    if (live.length) table($('#acl'), [{ key: 'key', label: 'Variable | model' }, { key: 'n', label: 'Resolved', num: true }, { key: 'mae', label: 'MAE', num: true, fmt: r => f2(r.mae) }, { key: 'rmse', label: 'RMSE', num: true, fmt: r => f2(r.rmse) }], live, { sort: 'n' });
  };

  /* ---------------- news intelligence ---------------- */
  const IMP = { 3: 'high', 2: 'medium', 1: 'low' };
  const newsItem = n => `<div class="newsitem"><a href="${esc(n.url)}" target="_blank" rel="noopener noreferrer">${esc(n.title)}</a>
    <div class="small">${esc(n.publisher || '')} · ${esc((n.published || '').slice(0, 16).replace('T', ' '))} UTC · ${badge(IMP[n.importance] || 'low', n.importance === 3 ? 'b-bad' : n.importance === 2 ? 'b-warn' : 'b-mute')} ${n.categories.map(esc).join(', ')}
    ${n.impact?.direction !== 'uncertain' ? ` · ${badge(n.impact.direction, n.impact.direction === 'positive' ? 'b-ok' : n.impact.direction === 'negative' ? 'b-bad' : 'b-slate')} <span title="${esc(n.impact.rationale + '; ' + n.impact.note)}">(${esc(n.impact.confidence)} confidence)</span>` : ''}
    ${n.companies.length ? ' · ' + n.companies.slice(0, 6).map(c => `<a href="#/stock/${esc(c)}">${esc(c)}</a>`).join(' ') : ''}${n.economies.length ? ' · ' + n.economies.slice(0, 5).map(esc).join(' ') : ''}${(n.syndications || []).length ? ` · +${n.syndications.length} syndicated` : ''}</div>
    ${n.themes.map(t => `<details class="small"><summary>${esc(t.label)}: transmission</summary><dl class="kv">${[['Beneficiaries', t.beneficiaries], ['Potential losers', t.losers], ['Supply chain', t.supply_chain], ['Commodities', t.commodity], ['Currencies', t.currency], ['Rates', t.rates], ['Immediate', t.horizons?.immediate], ['Medium term', t.horizons?.medium], ['Longer term', t.horizons?.long]].filter(([, x]) => x).map(([k, x]) => `<dt>${k}</dt><dd>${esc(x)}</dd>`).join('')}</dl><p>Model template (rule-based), not a forecast.</p></details>`).join('')}</div>`;
  window.MCViews.news = async (arg, params) => {
    const N = await load('news.json'), v = $('#view');
    if (!N) { v.innerHTML = '<h1>News intelligence</h1>' + missing('docs/news.json', 'Produced by the daily market-data run (python -m compass.news).'); return; }
    const all = N.items, uniq = k => [...new Set(all.flatMap(n => n[k] || []))].sort();
    const p = params || new URLSearchParams();
    v.innerHTML = `<h1>News intelligence</h1>
      <p class="sub clamp">${all.length} stories from the last ${N.meta.window_days} days, deduplicated across publishers, linked to companies, sectors and economies, classified and rated by rules. Sources: ${Object.entries(N.meta.sources).map(([k, s]) => `${esc(k)} ${s.ok ? s.items : badge('failed', 'b-warn')}`).join(' · ')}. Generated ${esc(N.meta.generated)}.</p>
      ${Object.keys(N.themes || {}).length ? `<p>${Object.entries(N.themes).map(([id, t]) => `<button class="chip" data-th="${esc(id)}">${esc(t.label)} (${t.count})</button>`).join(' ')}</p>` : ''}
      <form class="row form" id="nf"><input name="q" placeholder="Search headlines" value="${esc(p.get('q') || '')}">
        <select name="cat"><option value="">All categories</option>${uniq('categories').map(c => `<option ${c === p.get('cat') ? 'selected' : ''}>${esc(c)}</option>`).join('')}</select>
        <select name="eco"><option value="">All economies</option>${uniq('economies').map(c => `<option value="${c}" ${c === p.get('eco') ? 'selected' : ''}>${esc(name(c))}</option>`).join('')}</select>
        <select name="sec"><option value="">All sectors</option>${uniq('sectors').map(c => `<option ${c === p.get('sec') ? 'selected' : ''}>${esc(c)}</option>`).join('')}</select>
        <input name="co" placeholder="Ticker" size="8" value="${esc(p.get('co') || '')}">
        <select name="imp"><option value="1">Any importance</option><option value="2" ${p.get('imp') === '2' ? 'selected' : ''}>Medium+</option><option value="3" ${p.get('imp') === '3' ? 'selected' : ''}>High</option></select>
        <select name="days"><option value="14">14 days</option><option value="3" ${p.get('days') === '3' ? 'selected' : ''}>3 days</option><option value="1" ${p.get('days') === '1' ? 'selected' : ''}>24 hours</option></select></form>
      <div id="nl" class="sect"></div>
      <p class="small">Impact labels describe the reported development for the linked entities using keyword rules; they are not price forecasts. Sentiment does not reliably translate into price direction, and the paper-trading engine never trades on news alone.</p>`;
    const f = $('#nf');
    const draw = () => {
      const d = Object.fromEntries(new FormData(f)), q = (d.q || '').toLowerCase(), since = new Date(Date.now() - (+d.days || 14) * 864e5).toISOString();
      const th = f.dataset.th;
      const L = all.filter(n => (!q || n.title.toLowerCase().includes(q)) && (!d.cat || n.categories.includes(d.cat)) && (!d.eco || n.economies.includes(d.eco)) && (!d.sec || n.sectors.includes(d.sec))
        && (!d.co || n.companies.includes(d.co.toUpperCase())) && n.importance >= +d.imp && (n.published || '') >= since && (!th || n.themes.some(t => t.id === th)));
      $('#nl').innerHTML = L.slice(0, 150).map(newsItem).join('') || '<p class="small">No stories match these filters.</p>';
    };
    f.oninput = draw; f.onsubmit = e => { e.preventDefault(); draw(); };
    $$('[data-th]').forEach(b => b.onclick = () => { f.dataset.th = f.dataset.th === b.dataset.th ? '' : b.dataset.th; $$('[data-th]').forEach(x => x.setAttribute('aria-pressed', x.dataset.th === f.dataset.th)); draw(); });
    draw();
  };
  /* news sidebar for company, sector, country and market pages (called by the router after the page renders) */
  window.MCViews._newsSidebar = async (sec, arg) => {
    if (!['stock', 'sector', 'country', 'markets'].includes(sec) || (sec !== 'markets' && !arg)) return;
    const N = await load('news.json'); const v = $('#view');
    if (!N || !v || $('#newsside', v)) return;
    const a = decodeURIComponent(arg || '').toUpperCase();
    const L = N.items.filter(n => sec === 'stock' ? n.companies.includes(a) || n.indirect_companies?.includes(a) : sec === 'sector' ? n.sectors.includes(a) : sec === 'country' ? n.economies.includes(a) : n.importance >= 2).slice(0, 8);
    v.insertAdjacentHTML('beforeend', `<section class="sect" id="newsside"><h2>Related news</h2>${L.map(newsItem).join('') || '<p class="small">No linked stories in the last 14 days.</p>'}<p class="small"><a href="#/news?${sec === 'stock' ? 'co=' + esc(a) : sec === 'sector' ? 'sec=' + esc(a) : sec === 'country' ? 'eco=' + esc(a) : 'imp=2'}">All news →</a></p></section>`);
  };


  /* ---------------- overview: regime, early warning, catalysts, opportunities, headlines ---------------- */
  window.MCViews._intelOverview = async () => {
    const [F, N, I, D] = await Promise.all([load('forecasts.json'), load('news.json'), load('companies/index.json'), load('market/dashboard.json')]);
    const v = $('#view'); if (!v || (!F && !N && !I)) return;
    const E = F?.economies || {}, ph = Object.values(E).map(e => e.regime?.growth?.phase).filter(Boolean);
    const cnt = k => ph.filter(p => p === k).length, us = E.USA?.regime;
    const q = s => [...(D?.rates || []), ...(D?.indices || []), ...(D?.commodities || [])].find(x => x.symbol === s);
    const vix = q('^VIX')?.last, tnx = q('^TNX')?.last, irx = q('^IRX')?.last;
    const curve = isNum(tnx) && isNum(irx) ? tnx - irx : null;
    const recentBad = (N?.items || []).filter(n => n.importance >= 3 && n.impact?.direction === 'negative' && (n.published || '') >= new Date(Date.now() - 72 * 36e5).toISOString()).length;
    const W = [
      ['Credit (US high yield vs Treasuries)', us?.credit?.status === 'stress' ? 'bad' : us?.credit?.status === 'watch' ? 'warn' : us?.credit?.status === 'calm' ? 'ok' : null, us?.credit?.status ? `${us.credit.status}${isNum(us.credit.hy_minus_treasury_3m) ? ` (${pct(us.credit.hy_minus_treasury_3m, 1)} 3m)` : ''}` : 'not available yet'],
      ['Equity volatility (VIX)', isNum(vix) ? (vix > 30 ? 'bad' : vix > 20 ? 'warn' : 'ok') : null, isNum(vix) ? vix.toFixed(1) : 'n/a'],
      ['US curve (10y − 13w)', isNum(curve) ? (curve < 0 ? 'warn' : 'ok') : null, isNum(curve) ? `${curve >= 0 ? '+' : ''}${curve.toFixed(2)}pp${curve < 0 ? ' (inverted)' : ''}` : 'n/a'],
      ['Economies in contraction (OECD CLI)', ph.length ? (cnt('contraction') / ph.length > 0.4 ? 'bad' : cnt('contraction') / ph.length > 0.25 ? 'warn' : 'ok') : null, ph.length ? `${cnt('contraction')} of ${ph.length}` : 'n/a'],
      ['High-importance negative news (72h)', recentBad >= 5 ? 'warn' : 'ok', String(recentBad)]];
    const opp = Object.entries(I?.companies || {}).filter(([, c]) => c.stance === 'attractive' && c.confidence !== 'low').sort((a, b) => (b[1].expected_base ?? 0) - (a[1].expected_base ?? 0)).slice(0, 6);
    const top = (N?.items || []).filter(n => n.importance >= 3).slice(0, 5);
    const host = document.createElement('section');
    host.className = 'sect'; host.id = 'intelov';
    host.innerHTML = `<div class="grid g3">
      <div><h2>Global regime</h2>${ph.length ? `<p>${['expansion', 'slowdown', 'contraction', 'recovery'].map(k => `${badge(k, PH[k])} ${cnt(k)}`).join(' ')}</p>` : ''}
        ${us ? `<p class="small"><b>United States:</b> ${esc(us.growth?.phase || '–')} (confidence ${f2(us.growth?.confidence)}), ${esc(us.inflation?.regime || '–')}, ${esc(us.liquidity?.regime || '–')}. <a href="#/forecasts/USA">Forecasts →</a></p>` : '<p class="small">Forecasts appear after the next daily run.</p>'}</div>
      <div><h2>Early warning</h2><dl class="kv">${W.map(([k, st, x]) => `<dt>${esc(k)}</dt><dd>${st ? badge(x, st === 'bad' ? 'b-bad' : st === 'warn' ? 'b-warn' : 'b-ok') : `<span class="small">${esc(x)}</span>`}</dd>`).join('')}</dl><p class="small">Thresholds are rules of thumb (VIX > 20 / 30; HY − Treasury 3m < −1% / −3%); indicators, not predictions.</p></div>
      <div><h2>Opportunities (model)</h2>${opp.length ? `<ul class="list small">${opp.map(([t, c]) => `<li><a href="#/stock/${esc(t)}">${esc(t)}</a> base ${pct(c.expected_base, 1)}/yr · quality ${esc(c.quality || '–')} · ${esc(c.confidence || '')} confidence</li>`).join('')}</ul><p class="small"><a href="#/scanner">Scanner →</a> Screen output, not recommendations.</p>` : '<p class="small">No attractive theses in this build (or company data not built yet).</p>'}</div></div>
      ${top.length ? `<div class="sect"><h2>Major news</h2>${top.map(newsItem).join('')}<p class="small"><a href="#/news">All news →</a></p></div>` : ''}`;
    v.append(host);
  };

  /* ---------------- scenarios ---------------- */
  window.MCViews.scenarios = async () => {
    const S = await load('scenarios.json'), v = $('#view');
    if (!S) { v.innerHTML = '<h1>Scenarios</h1>' + missing('docs/scenarios.json', ''); return; }
    const sect = M.data()?.sectors || [];
    v.innerHTML = `<h1>Scenario analysis ${badge('assumptions', 'b-mute')}</h1><p class="sub clamp">${esc(S.meta.description)} ${esc(S.meta.calibration)}. Your portfolio's exposure to each scenario is on Portfolio → Exposures & attribution; the paper-trading engine uses the same definitions.</p>
      ${S.scenarios.map(s => `<div class="panel sect"><h2>${esc(s.label)} <span class="small">(reference: ${s.reference_episodes.map(esc).join(', ')})</span></h2><p>${esc(s.mechanism)}</p>
        <div class="grid g3"><div><h3>Macro</h3><dl class="kv">${Object.entries(s.macro).map(([k, x]) => `<dt>${esc(k)}</dt><dd>${esc(x)}</dd>`).join('')}</dl></div>
        <div><h3>Sectors</h3>${Object.entries(s.sectors).sort((a, b) => b[1] - a[1]).map(([k, d]) => `<div class="hbar"><span>${esc((sect.find(x => x.code === k) || {}).name || k)}</span><b class="${d > 0 ? 'up' : d < 0 ? 'dn' : ''}">${d > 0 ? '+'.repeat(d) : d < 0 ? '−'.repeat(-d) : '0'}</b></div>`).join('')}</div>
        <div><h3>Economies</h3>${Object.entries(s.economies).sort((a, b) => a[1] - b[1]).map(([k, d]) => `<span class="chip">${esc(name(k))} ${d > 0 ? '+' : ''}${d}</span>`).join(' ')}<h3>Factor shocks</h3><p class="small">${Object.entries(s.shocks).map(([k, x]) => `${esc(k)} ${pct(x, 0)}`).join(' · ')}</p></div></div></div>`).join('')}`;
  };

  /* ---------------- opportunity scanner ---------------- */
  window.MCViews.scanner = async (arg, params) => {
    const I = await load('companies/index.json'), v = $('#view'), D = M.data();
    if (!I) { v.innerHTML = '<h1>Opportunity scanner</h1>' + missing('docs/companies/index.json', 'Produced by the daily update-data run.'); return; }
    const st = Object.fromEntries((D?.stocks || []).map(s => [s.ticker, s]));
    const rows = Object.entries(I.companies).map(([t, c]) => ({ t, ...c, name: st[t]?.name || t, sector: st[t]?.sector, industry: st[t]?.industry, country: st[t]?.country || 'USA' }));
    const p = params || new URLSearchParams();
    v.innerHTML = `<h1>Opportunity scanner ${badge('research', 'b-warn')}</h1>
      <p class="sub clamp">Companies combining an attractive model valuation, measured quality, a favourable thesis stance and supportive industry score. Model output from SEC-reported fundamentals and the valuation engine; a screen, not a recommendation, and not a prediction of returns.</p>
      <form class="row form" id="scf"><label>Min upside % <input name="up" type="number" value="${esc(p.get('up') || '15')}" size="4"></label><label>Min stock-v2 score <input name="sc" type="number" value="${esc(p.get('sc') || '50')}" size="4"></label>
        <label>Quality <select name="q"><option value="">any</option><option value="high">high</option><option value="moderate">moderate+</option></select></label>
        <label>Sector <select name="sec"><option value="">all</option>${[...new Set(rows.map(r => r.sector).filter(Boolean))].sort().map(s => `<option>${esc(s)}</option>`).join('')}</select></label>
        <label>Confidence <select name="cf"><option value="">any</option><option value="medium">medium+</option><option value="high">high</option></select></label></form><div id="sct" class="sect"></div>`;
    const f = $('#scf');
    const draw = () => { const d = Object.fromEntries(new FormData(f));
      const ok = r => r.val_status === 'valued' && (r.upside ?? -9) * 100 >= +d.up && (r.score_v2 ?? 0) >= +d.sc && (!d.sec || r.sector === d.sec)
        && (!d.q || (d.q === 'high' ? r.quality === 'high' : ['high', 'moderate'].includes(r.quality))) && (!d.cf || (d.cf === 'high' ? r.confidence === 'high' : ['high', 'medium'].includes(r.confidence)));
      table($('#sct'), [{ key: 't', label: 'Ticker', fmt: r => `<a href="#/stock/${esc(r.t)}">${esc(r.t)}</a>` }, { key: 'name', label: 'Name' }, { key: 'sector', label: 'Sector' },
        { key: 'upside', label: 'Model upside', num: true, fmt: r => pct(r.upside, 0) }, { key: 'expected_base', label: 'Base exp. return', num: true, fmt: r => pct(r.expected_base, 1) },
        { key: 'score_v2', label: 'Stock-v2', num: true, fmt: r => f2(r.score_v2, 0) }, { key: 'quality', label: 'Quality', fmt: r => esc(r.quality || '–') }, { key: 'confidence', label: 'Val. conf.', fmt: r => esc(r.confidence || '–') },
        { key: 'stance', label: 'Thesis', fmt: r => r.stance ? badge(r.stance, r.stance === 'attractive' ? 'b-ok' : r.stance === 'unattractive' ? 'b-bad' : 'b-mute') : '–' }, { key: 'method', label: 'Method', fmt: r => `<span class="small">${esc((r.method || '').replace(/_/g, ' '))}</span>` }],
        rows.filter(ok), { sort: 'expected_base', limit: 60, empty: 'No company passes all filters.' }); };
    f.oninput = draw; draw();
  };

  /* ---------------- paper trading ---------------- */
  window.MCViews.paper = async () => {
    const P = await load('paper/summary.json'), v = $('#view');
    const intro = `<p class="sub clamp">Systematic paper trading on the shared intelligence layer (valuation, quality, theses, regimes, scenarios, news as context only). Paper accounts only: the engine refuses live accounts. It runs on your own computer (it needs a running broker gateway); GitHub Actions cannot hold a broker connection. Results here are <b>paper</b> results, kept separate from backtests and from any live performance.</p>`;
    if (!P) { v.innerHTML = `<h1>Paper trading ${badge('paper only', 'b-warn')}</h1>${intro}${missing('No published paper-trading summary', 'Run the engine locally (python -m compass.trading.run --broker sim, or --broker ibkr with IB Gateway in paper mode) and publish a summary with --publish. See TRADING.md.')}`; return; }
    v.innerHTML = `<h1>Paper trading ${badge('paper only', 'b-warn')}</h1>${intro}
      <div class="kpis"><div class="kpi"><b>${M.money ? M.money(P.equity) : f2(P.equity, 0)}</b><span>Equity (${esc(P.broker)}, ${esc(P.mode)})</span></div><div class="kpi"><b>${pct(P.metrics?.total_return, 1)}</b><span>Total return</span></div>
        <div class="kpi"><b>${f2(P.metrics?.sharpe)}</b><span>Sharpe</span></div><div class="kpi"><b>${pct(P.metrics?.max_drawdown, 1)}</b><span>Max drawdown</span></div><div class="kpi"><b>${P.metrics?.trades ?? 0}</b><span>Trades</span></div>
        <div class="kpi"><b>${pctu(P.metrics?.win_rate, 0)}</b><span>Win rate</span></div><div class="kpi"><b>${esc(P.state?.kill_switch ? 'ON' : 'off')}</b><span>Kill switch</span></div></div>
      ${P.equity_curve?.length > 1 ? '<div class="fig" id="pqc" style="height:220px"></div>' : ''}
      <h2 class="sect">Latest decisions</h2><div id="pqd"></div><p class="small">Generated ${esc(P.generated)} · ${esc(P.note || '')}</p>`;
    if (P.equity_curve?.length > 1) lineChart($('#pqc'), [{ label: 'Paper equity', dates: P.equity_curve.map(x => x[0]), values: P.equity_curve.map(x => x[1]), width: 2 }], { endLabels: true, yfmt: x => x.toFixed(0) });
    table($('#pqd'), [{ key: 'ts', label: 'Time', fmt: r => esc((r.ts || '').slice(0, 16)) }, { key: 'symbol', label: 'Symbol' }, { key: 'action', label: 'Decision' }, { key: 'confidence', label: 'Conf.', num: true, fmt: r => f2(r.confidence) },
      { key: 'expected_return', label: 'Exp. return', num: true, fmt: r => pct(r.expected_return, 1) }, { key: 'reason', label: 'Explanation', fmt: r => `<span class="small">${esc(r.reason || '')}</span>` }], P.decisions || [], { sort: 'ts' });
  };
})();
