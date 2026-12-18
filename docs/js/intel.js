/* Macro Compass intelligence views: forecasts & regimes, forecast accuracy, news intelligence (page + sidebars),
   scenarios, opportunity scanner and paper trading. Reads generated files only (docs/forecasts.json, docs/news.json,
   docs/scenarios.json, docs/companies/index.json, docs/paper/summary.json); every number keeps its source and kind. */
(() => {
const fmtET = (t, o) => window.MCTime.fmtET(t, o);   // display in America/Toronto; data stays UTC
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
      <p class="sub clamp">Model forecasts for ${isos.length} economies with rolling-origin backtests against a naive baseline, the IMF consensus alongside, and multi-dimensional regimes. Generated ${esc(fmtET(F.meta.generated))} from the macro panel of ${esc(F.meta.panel_generated || 'n/a')}. ${kindBadge('observed')} data ${kindBadge('consensus')} IMF ${kindBadge('model')} estimates.</p>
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
        <div><h3>Growth cycle</h3>${g ? `<p>${badge(g.phase, PH[g.phase])} confidence ${f2(g.confidence)}</p><p class="small">CLI ${f2(g.cli, 2)} (${esc(fmtET(g.as_of))}), 3-month ${g.cli_3m_change >= 0 ? '+' : ''}${f2(g.cli_3m_change, 2)}, 6-month ${g.cli_6m_change >= 0 ? '+' : ''}${f2(g.cli_6m_change, 2)}. <b>Invalidation:</b> ${esc(g.invalidation)}.</p>` : '<p class="small">No OECD leading indicator for this economy.</p>'}</div>
        <div><h3>Inflation and policy</h3>${inf ? `<p>${esc(inf.regime)}</p><p class="small">CPI ${f2(inf.cpi_previous_year, 1)}% → ${f2(inf.cpi_current_year, 1)}% (${esc(inf.basis)}).</p>` : '<p class="small">–</p>'}${liq ? `<p class="small">${esc(liq.regime)}: policy rate ${f2(liq.policy_rate, 2)}% (${liq.change_6m >= 0 ? '+' : ''}${f2(liq.change_6m, 2)}pp in 6 months, ${esc(fmtET(liq.as_of))}).</p>` : ''}${cr ? `<p class="small">Credit: ${esc(cr.status)}${cr.reason ? ' — ' + esc(cr.reason) : ` (HY − Treasury 3m ${pct(cr.hy_minus_treasury_3m, 1)})`}</p>` : ''}</div>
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
    <div class="small">${esc(n.publisher || '')} · ${esc(fmtET(n.published || ''))} · ${badge(IMP[n.importance] || 'low', n.importance === 3 ? 'b-bad' : n.importance === 2 ? 'b-warn' : 'b-mute')} ${n.categories.map(esc).join(', ')}
    ${n.impact?.direction !== 'uncertain' ? ` · ${badge(n.impact.direction, n.impact.direction === 'positive' ? 'b-ok' : n.impact.direction === 'negative' ? 'b-bad' : 'b-slate')} <span title="${esc(n.impact.rationale + '; ' + n.impact.note)}">(${esc(n.impact.confidence)} confidence)</span>` : ''}
    ${n.companies.length ? ' · ' + n.companies.slice(0, 6).map(c => `<a href="#/stock/${esc(c)}">${esc(c)}</a>`).join(' ') : ''}${n.economies.length ? ' · ' + n.economies.slice(0, 5).map(esc).join(' ') : ''}${(n.syndications || []).length ? ` · +${n.syndications.length} syndicated` : ''}</div>
    ${n.themes.map(t => `<details class="small"><summary>${esc(t.label)}: transmission</summary><dl class="kv">${[['Beneficiaries', t.beneficiaries], ['Potential losers', t.losers], ['Supply chain', t.supply_chain], ['Commodities', t.commodity], ['Currencies', t.currency], ['Rates', t.rates], ['Immediate', t.horizons?.immediate], ['Medium term', t.horizons?.medium], ['Longer term', t.horizons?.long]].filter(([, x]) => x).map(([k, x]) => `<dt>${k}</dt><dd>${esc(x)}</dd>`).join('')}</dl><p>Model template (rule-based), not a forecast.</p></details>`).join('')}</div>`;
  window.MCViews.news = async (arg, params) => {
    const N = await load('news.json'), v = $('#view');
    if (!N) { v.innerHTML = '<h1>News intelligence</h1>' + missing('docs/news.json', 'Produced by the daily market-data run (python -m compass.news).'); return; }
    const all = N.items, uniq = k => [...new Set(all.flatMap(n => n[k] || []))].sort();
    const p = params || new URLSearchParams();
    v.innerHTML = `<h1>News intelligence</h1>
      <p class="sub clamp">${all.length} stories from the last ${N.meta.window_days} days, deduplicated across publishers, linked to companies, sectors and economies, classified and rated by rules. Sources: ${Object.entries(N.meta.sources).map(([k, s]) => `${esc(k)} ${s.ok ? s.items : badge('failed', 'b-warn')}`).join(' · ')}. Generated ${esc(fmtET(N.meta.generated))}.</p>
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


  /* ---------------- equity-market and sector expected returns ---------------- */
  window.MCViews.equity = async () => {
    const E = await load('equity_forecasts.json'), v = $('#view');
    if (!E) { v.innerHTML = '<h1>Expected returns</h1>' + missing('docs/equity_forecasts.json', 'Produced by the daily market-data run (markets) and the research workflow, stage equity (sectors).'); return; }
    const bt = b => !b || b.insufficient ? `<p class="small">${esc(b?.insufficient || 'No backtest.')}</p>` : `<dl class="kv">
      <dt>Period</dt><dd>${esc(b.period.join(' to '))} (${b.annual_samples} non-overlapping years)</dd><dt>Out-of-sample R² vs baseline</dt><dd class="${b.oos_r2_vs_baseline > 0 ? 'up' : 'dn'}">${pct(b.oos_r2_vs_baseline, 1)}</dd>
      <dt>Mean rank IC (t, annual)</dt><dd>${f2(b.mean_rank_ic)} (${f2(b.ic_t_annual, 1)})</dd><dt>Momentum-only IC (t)</dt><dd>${f2(b.momentum_only_ic)} (${f2(b.momentum_only_ic_t_annual, 1)})</dd>
      <dt>Top − bottom tercile, 12m</dt><dd>${pct(b.tercile_spread_12m, 1)}</dd><dt>Hit rate vs baseline</dt><dd>${pctu(b.hit_rate_vs_baseline, 0)}</dd>
      <dt>Model used for published numbers</dt><dd>${b.model_used ? badge('yes', 'b-ok') : badge('no: baseline shown', 'b-warn')}</dd></dl>`;
    const cols = [{ key: 'name', label: 'Market' }, { key: 'expected_12m', label: 'Baseline 12m (historical)', num: true, fmt: r => `<b>${pct(r.expected_12m, 1)}</b>` },
      { key: 'model_12m', label: 'Model (shown)', num: true, fmt: r => pct(r.model_12m, 1) }, { key: 'vol_ewma', label: 'Volatility', num: true, fmt: r => pctu(r.vol_ewma, 1) },
      { key: 'cvar5_12m', label: '12m CVaR 5%', num: true, fmt: r => pct(r.cvar5_12m, 0) }, { key: 'max_drawdown_10y', label: 'Max DD 10y', num: true, fmt: r => pct(r.max_drawdown_10y, 0) },
      { key: 'momentum_12_1', label: 'Momentum 12-1', num: true, fmt: r => pct(r.momentum_12_1, 0) },
      { key: 'ms', label: 'Macro sensitivity (t)', fmt: r => `<span class="small">${(r.macro_sensitivity || []).map(s => `${esc(s.driver)} ${f2(s.beta, 3)} (${f2(s.t, 1)})`).join(' · ') || '–'}</span>` }];
    const M = Object.entries(E.markets?.assets || {}).map(([k, r]) => ({ k, ...r })), S = Object.entries(E.sectors?.assets || {}).map(([k, r]) => ({ k, ...r }));
    const erp = E.us_equity_risk_premium;
    v.innerHTML = `<h1>Expected returns</h1><section id="fwdx"></section><h2 class="sect">Historical baseline and signal model (research) ${badge('historical, not forward-looking', 'b-warn')}</h2>
      <p class="sub clamp">12-month expected returns for equity markets and sectors, with risk and macro sensitivity. A forecasting model is used only if it beat the historical-mean baseline out of sample; otherwise the baseline is published and the model is shown for reference. Generated ${esc(fmtET(E.meta.generated))}.</p>
      <div class="grid g2"><div><h2>Markets: walk-forward test</h2>${bt(E.markets?.backtest)}</div><div><h2>Sectors: walk-forward test</h2>${bt(E.sectors?.backtest)}${E.sectors?.carried_from ? `<p class="small">Sector model from the research run of ${esc(E.sectors.carried_from)}; fundamentals refreshed daily.</p>` : ''}</div></div>
      <h2 class="sect">Equity markets (USD, country and index ETFs)</h2><div id="eqm"></div>
      <h2 class="sect">US sectors</h2><div id="eqs"></div>
      <p class="small sect">US equity risk premium: ${erp?.available ? `${pct(erp.erp, 1)} (forward earnings yield ${pct(erp.forward_earnings_yield, 1)} − 10y real yield ${pct(erp.real_10y, 1)}; ${esc(erp.method)})` : esc(erp?.reason || 'not available')}. Country P/E histories and consensus earnings are licensed data, so no country ERP or revision signal is used. Returns are in USD and include currency moves.</p>`;
    const CA = await load('cross_asset.json'), FX = CA?.forward_expected;
    $('#fwdx').innerHTML = `<h2>Forward-looking expected returns ${badge('primary', 'b-ok')}</h2><p class="sub clamp">About 10 years, annualised, nominal USD, built from today's yields, spreads and inflation expectations plus stated assumptions — not from historical averages. Historical and regime-conditioned returns are kept separate below and on the Cross-Asset page.</p>
      ${FX?.available ? `<div class="scroll"><table><thead><tr><th>Asset</th><th class="r">Expected (a year)</th><th>Basis</th><th>Building blocks</th></tr></thead><tbody>${FX.rows.map(r => `<tr><td>${esc(r.asset)}</td><td class="r"><b>${pct(r.expected, 1)}</b></td><td>${badge(r.kind, r.kind.startsWith('observed') ? 'b-ok' : r.kind === 'unavailable' ? 'b-bad' : 'b-mute')}</td><td class="small">${Object.entries(r.components || {}).map(([k, x]) => `${esc(k)} ${pct(x, 2)}`).join(' + ')}${r.note ? ` — ${esc(r.note)}` : ''}</td></tr>`).join('')}</tbody></table></div><p class="small">As of ${esc(fmtET(FX.as_of))}. No valuation mean-reversion term is included; equity growth and credit-loss inputs are assumptions, stated in each row.</p>` : `<p class="small">${esc(FX?.reason || 'Built by the daily market-data run (cross_asset.json).')}</p>`}`;
    table($('#eqm'), cols, M, { sort: 'expected_12m' });
    if (S.length) table($('#eqs'), [cols[0], ...cols.slice(1, 5), { key: 'rev', label: 'EPS revisions 30d', num: true, val: r => r.fundamentals?.eps_revision_30d, fmt: r => pct(r.fundamentals?.eps_revision_30d, 1) },
      { key: 'eg', label: 'Exp. EPS growth', num: true, val: r => r.fundamentals?.expected_eps_growth_next_year, fmt: r => pct(r.fundamentals?.expected_eps_growth_next_year, 1) },
      { key: 'br', label: 'Breadth (6m > 0)', num: true, val: r => r.fundamentals?.breadth_positive_6m, fmt: r => pctu(r.fundamentals?.breadth_positive_6m, 0) }, cols[7]], S, { sort: 'expected_12m' });
    else $('#eqs').innerHTML = '<p class="small">The sector model runs in the research workflow (stage equity), which downloads the Kenneth French industry history.</p>';
  };


  /* ---------------- macro transmission and scenario lab ---------------- */
  const propagate = (L, shocks) => { const o = {}; for (const [v, size] of Object.entries(shocks)) for (const [f, l] of Object.entries(L[v] || {})) {
    const p = l.beta * size, a = l.range[0] * size, b = l.range[1] * size, x = o[f] ||= [0, 0, 0]; x[0] += p; x[1] += Math.min(a, b); x[2] += Math.max(a, b); } return o; };
  window.MCViews._propagate = propagate;
  window.MCViews.lab = async (arg, params) => {
    const [T, F] = await Promise.all([load('transmission.json'), load('forecasts.json')]), v = $('#view');
    if (!T) { v.innerHTML = '<h1>Scenario lab</h1>' + missing('docs/transmission.json', 'Produced by the daily market-data run (python -m compass.transmission).'); return; }
    const vars = Object.entries(T.macro);
    v.innerHTML = `<h1>Macro transmission and scenario lab ${badge('scenario analysis', 'b-mute')}</h1>
      <p class="sub clamp">Set macro shocks; the engine maps them to factor proxies (historical slopes where significant, documented assumptions otherwise), then to asset classes, sectors, companies and your portfolio. Conditional, associational estimates with ranges: not forecasts and not causal claims.</p>
      <p>${Object.keys(T.presets).map(k => `<button class="chip" data-pre="${k}">${esc(k.replace(/_/g, ' '))}</button>`).join(' ')}</p>
      <form class="panel form" id="lf">${vars.map(([k, m]) => `<label>${esc(m.label)} (${esc(m.unit)}) <input name="${k}" type="number" step="any" value="0"></label>`).join('')}<div class="row"><button class="btn">Run</button></div></form>
      <div id="lr" class="sect"></div>`;
    const f = $('#lf');
    const run = () => {
      const sh = Object.fromEntries(Object.entries(Object.fromEntries(new FormData(f))).map(([k, x]) => [k, Number(x)]).filter(([, x]) => x));
      if (!Object.keys(sh).length) { $('#lr').innerHTML = '<p class="small">Choose a preset or enter a shock.</p>'; return; }
      const fs = propagate(T.links, sh);
      const src = Object.keys(sh).flatMap(k => Object.entries(T.links[k] || {}).map(([fct, l]) => `${k}→${fct}: ${l.source}${l.t ? ` (t ${f2(l.t, 1)}, ${l.months}m)` : ''}`));
      const assets = Object.entries(T.asset_loadings).map(([a, L]) => { let p = 0, lo = 0, hi = 0; for (const [fct, w] of Object.entries(L)) { const x = fs[fct]; if (x) { p += w * x[0]; lo += Math.min(w * x[1], w * x[2]); hi += Math.max(w * x[1], w * x[2]); } } return { a, p, lo, hi }; });
      const sb = T.sector_betas || {};
      const sectors = Object.entries(sb).map(([sec, b]) => { let p = 0; for (const [fct, beta] of Object.entries(b.betas)) if (fs[fct]) p += beta * fs[fct][0]; return { sec, p }; }).sort((a, b) => a.p - b.p);
      const an = F?.economies?.USA?.analogues, reg = F?.economies?.USA?.regime;
      const enc = encodeURIComponent(JSON.stringify(Object.fromEntries(Object.entries(fs).map(([k, x]) => [k, +x[0].toFixed(4)]))));
      $('#lr').innerHTML = `<div class="grid g2"><div><h2>Factor shocks</h2><div class="scroll"><table><thead><tr><th>Factor proxy</th><th class="r">Estimate</th><th class="r">Range</th></tr></thead><tbody>${Object.entries(fs).map(([k, x]) => `<tr><td>${esc(k)}</td><td class="r">${pct(x[0], 1)}</td><td class="r">${pct(x[1], 1)} to ${pct(x[2], 1)}</td></tr>`).join('')}</tbody></table></div>
          <p><a class="btn" href="#/portfolio?s=exposures&scn=${enc}">Apply to my portfolio →</a></p></div>
        <div><h2>Asset classes</h2><div class="scroll"><table><thead><tr><th>Asset</th><th class="r">Estimate</th><th class="r">Range</th></tr></thead><tbody>${assets.sort((a, b) => a.p - b.p).map(r => `<tr><td>${esc(r.a)}</td><td class="r ${r.p < 0 ? 'dn' : 'up'}">${pct(r.p, 1)}</td><td class="r">${pct(r.lo, 1)} to ${pct(r.hi, 1)}</td></tr>`).join('')}</tbody></table></div></div></div>
        <h2 class="sect">Sectors</h2>${sectors.length ? `<p>${sectors.map(x => `<a class="chip" href="#/sector/${esc(x.sec)}">${esc(x.sec)} ${pct(x.p, 1)}</a>`).join(' ')}</p><p class="small">Historical sector-ETF betas on the factor proxies.</p>
          <h3>Companies in the most affected sectors</h3><p class="small">${[sectors[0], sectors.at(-1)].filter(Boolean).map(x => `<b>${esc(x.sec)}</b>: ${(T.companies_by_sector[x.sec] || []).slice(0, 8).map(c => `<a href="#/stock/${esc(c.ticker)}">${esc(c.ticker)}</a>${c.stance ? ` (${esc(c.stance)})` : ''}`).join(', ') || '–'}`).join(' · ')} (company-level betas are not estimated)</p>`
          : '<p class="small">Sector betas need sector-ETF and factor price history (next daily run); qualitative sector directions per named scenario are on the Scenarios page.</p>'}
        <div class="grid g2 sect"><div><h3>Evidence and context (US)</h3><p class="small"><b>Supporting the current regime:</b> ${(reg?.supporting || []).map(esc).join('; ') || '–'}<br><b>Contradicting:</b> ${(reg?.contradicting || []).map(esc).join('; ') || '–'}</p>
          ${an ? `<p class="small"><b>Historical analogues:</b> ${an.analogues.map(a => `${esc(a.month)} (CLI next 12m ${a.next_12m_cli_change >= 0 ? '+' : ''}${f2(a.next_12m_cli_change, 1)})`).join(', ')}</p>` : ''}</div>
          <div><h3>Model basis and limitations</h3><p class="small">${src.slice(0, 12).map(esc).join(' · ')}</p><p class="small">Linear, one-period mapping; ignores feedback loops, policy responses and non-linear stress. Assumption links carry a ±50% range; historical links ±1.645 standard errors. Correlation is not causation.</p></div></div>`;
    };
    f.onsubmit = e => { e.preventDefault(); run(); };
    $$('[data-pre]').forEach(b => b.onclick = () => { const p = T.presets[b.dataset.pre]; for (const [k] of vars) f[k].value = p[k] ?? 0; run(); });
  };


  /* ---------------- global macro dashboard and country intelligence ---------------- */
  window.MCViews.macro = async () => {
    const [X, F, GR] = await Promise.all([load('macro_intel.json'), load('forecasts.json'), load('growth_risk.json')]), v = $('#view');
    if (!X) { v.innerHTML = '<h1>Macro dashboard</h1>' + missing('docs/macro_intel.json', 'Produced by the daily market-data run (python -m compass.macro_intel).'); return; }
    const rows = Object.entries(X.countries).map(([iso, c]) => ({ iso, name: c.name, region: c.region, ...c.snapshot, mom: c.momentum?.score, sur: c.surprises?.index, rec: c.recession_risk?.probability,
      vul: c.vulnerability?.score, phase: F?.economies?.[iso]?.regime?.growth?.phase, infl: F?.economies?.[iso]?.regime?.inflation?.regime, tp: c.turning_points?.signal, rf: c.reaction_function?.gap }));
    const R = X.recession_model, U = X.us_recession, M = X.us_monitor || {};
    v.innerHTML = `<h1>Global macro dashboard</h1>
      <p class="sub clamp">Country comparison with momentum, surprises, recession risk, turning points, vulnerability and policy stance. Generated ${esc(fmtET(X.meta.generated))}. Click a country for its intelligence page.</p>
      <div class="grid g3"><div><h2>Recession model (all countries)</h2><p class="small">${esc(R.target)}. ${R.evaluation ? `Walk-forward Brier ${f2(R.evaluation.brier_model, 3)} vs base rate ${f2(R.evaluation.brier_base_rate, 3)} (skill ${pct(R.evaluation.brier_skill, 0)}, ${R.evaluation.forecasts} forecasts, ${R.evaluation.events} recession years).` : 'Not enough history.'} ${R.model_beats_base_rate ? badge('beats base rate', 'b-ok') : badge('does not beat base rate', 'b-warn')}</p></div>
        <div><h2>US growth at risk</h2>${GR?.current ? `<p class="small">Next-four-quarter growth, ${esc(GR.current.basis)}: 5% ${f2(GR.current.published['0.05'], 1)}% · median ${f2(GR.current.published['0.5'], 1)}% · 95% ${f2(GR.current.published['0.95'], 1)}% (as of ${esc(GR.current.as_of_quarter)}).</p>` : `<p class="small">${esc(GR?.reason || 'Not yet built (daily market-data run).')}</p>`}</div>
        <div><h2>US recession, 12 months</h2>${U?.current ? `<p><b>${pctu(U.current.probability_12m, 0)}</b> (10y−3m ${f2(U.current.curve_10y_3m)}pp)</p><p class="small">${U.evaluation ? `Brier skill ${pct(U.evaluation.brier_skill, 0)} on ${U.evaluation.forecasts} monthly forecasts. ` : ''}${esc(U.method || '')}</p>` : '<p class="small">Needs the point-in-time store (yields, NBER dates).</p>'}</div>
        <div><h2>US monitor (point-in-time)</h2><dl class="kv">${[['Core CPI y/y', M.core_cpi_yoy, 1], ['Core PCE y/y', M.core_pce_yoy, 1], ['10y−3m', M.curve_10y_3m, 2], ['HY OAS', M.hy_oas, 2], ['HY OAS 3m Δ', M.hy_oas_change_3m, 2], ['Net liquidity 3m Δ ($bn)', M.net_liquidity_change_3m_bn, 0], ['Philly Fed (PMI proxy)', M.philly_fed, 1]].filter(x => isNum(x[1])).map(([k, x, d]) => `<dt>${k}</dt><dd>${f2(x, d)}</dd>`).join('') || '<dd class="small">not available yet</dd>'}</dl></div></div>
      <div id="mct" class="sect"></div>
      <p class="small">${esc(X.meta.method.split('METHODS')[1] || '')}</p>`;
    table($('#mct'), [{ key: 'name', label: 'Country', fmt: r => `<a href="#/country/${r.iso}">${esc(r.name)}</a>` }, { key: 'phase', label: 'Growth phase', fmt: r => r.phase ? badge(r.phase, PH[r.phase]) : '–' },
      { key: 'gdp_growth', label: 'GDP', num: true, fmt: r => f2(r.gdp_growth, 1) }, { key: 'inflation', label: 'CPI', num: true, fmt: r => f2(r.inflation, 1) }, { key: 'unemployment', label: 'Unemp.', num: true, fmt: r => f2(r.unemployment, 1) },
      { key: 'policy_rate', label: 'Policy', num: true, fmt: r => f2(r.policy_rate, 2) }, { key: 'real_policy_rate', label: 'Real policy', num: true, fmt: r => f2(r.real_policy_rate, 1) },
      { key: 'gross_debt', label: 'Debt % GDP', num: true, fmt: r => f2(r.gross_debt, 0) }, { key: 'current_account', label: 'CA % GDP', num: true, fmt: r => f2(r.current_account, 1) },
      { key: 'mom', label: 'Momentum', num: true, fmt: r => f2(r.mom, 1) }, { key: 'sur', label: 'Surprises', num: true, fmt: r => f2(r.sur, 1) }, { key: 'rec', label: 'Recession risk', num: true, fmt: r => pctu(r.rec, 0) },
      { key: 'vul', label: 'Vulnerability', num: true, fmt: r => f2(r.vul, 0) }, { key: 'rf', label: 'Policy vs pattern', num: true, fmt: r => isNum(r.rf) ? (r.rf > 0 ? '+' : '') + f2(r.rf, 1) : '–' },
      { key: 'tp', label: 'Turning point', fmt: r => `<span class="small">${esc(r.tp || '')}</span>` }], rows, { sort: 'name', dir: 1 });
  };
  window.MCViews._countryIntel = async (iso) => {
    const X = await load('macro_intel.json'), v = $('#view'), c = X?.countries?.[iso];
    if (!c || !v || $('#cintel', v)) return;
    const E = await load('equity_forecasts.json'), eq = E?.markets?.assets?.[iso], tp = c.turning_points, rf = c.reaction_function, su = c.surprises;
    v.insertAdjacentHTML('beforeend', `<section class="sect" id="cintel"><h2>Country intelligence</h2><div class="grid g3">
      <div><h3>Momentum ${isNum(c.momentum.score) ? `${f2(c.momentum.score, 2)} (${esc(c.momentum.reading)})` : ''}</h3><ul class="list small">${c.momentum.components.map(x => `<li>${esc(x.indicator)}: z ${f2(x.z, 1)} (${esc(fmtET(x.as_of))}${x.vintage ? ', ' + esc(x.vintage) : ''})</li>`).join('') || '<li>no indicator</li>'}</ul>
        <h3>Surprises</h3><p class="small">${isNum(su.index) ? `Index ${f2(su.index, 2)} from ${su.events} releases. ${su.recent.map(x => `${esc(x.event)} ${x.signed >= 0 ? '+' : ''}${f2(x.signed, 1)}`).join(' · ')}` : 'No released events with consensus in 120 days.'}</p></div>
      <div><h3>Cycle</h3><p class="small">${tp?.last ? `Last ${esc(tp.last.type)} ${esc(tp.last.month)} (${tp.last.months_ago} months ago). ${esc(tp.signal || 'No turning point forming.')} ${esc(tp.caveat)}.` : 'No CLI.'}</p>
        <h3>Recession risk</h3><p class="small">${c.recession_risk ? `${pctu(c.recession_risk.probability, 0)} that next year's GDP growth is negative (base rate ${pctu(c.recession_risk.base_rate, 0)}; model output).` : 'n/a'}</p>
        <h3>Vulnerability</h3><p class="small">${isNum(c.vulnerability.score) ? `${f2(c.vulnerability.score, 0)}/100 (${c.vulnerability.components.map(esc).join(', ')})` : 'Too few indicators.'}</p></div>
      <div><h3>Central bank</h3><p class="small">${rf ? `Policy ${f2(rf.policy_rate, 2)}% vs fitted ${f2(rf.implied_rate, 2)}%: ${esc(rf.reading)}. Fit: rate = ${f2(rf.intercept, 2)} + ${f2(rf.inflation_coef, 2)}×CPI + ${f2(rf.cli_gap_coef, 2)}×CLI gap (R² ${f2(rf.r2, 2)}, ${esc(rf.period.join('–'))}). ${esc(rf.caveat)}.` : 'Not enough data.'}</p>
        <h3>Markets</h3><p class="small">${eq ? `Country ETF expected 12m ${pct(eq.expected_12m, 1)} (${esc(eq.basis)}), vol ${pctu(eq.vol_ewma, 0)}. ` : ''}<a href="#/forecasts/${esc(iso)}">Forecasts</a> · <a href="#/lab">Scenario lab</a> · <a href="#/news?eco=${esc(iso)}">News</a></p></div></div></section>`);
  };

  /* ---------------- cross-asset ---------------- */
  window.MCViews.crossasset = async () => {
    const X = await load('cross_asset.json'), v = $('#view');
    if (!X) { v.innerHTML = '<h1>Cross-asset intelligence</h1>' + missing('docs/cross_asset.json', 'Produced by the daily market-data run (python -m compass.cross_asset).'); return; }
    const r = X.rates || {}, c = X.credit || {};
    const pc = x => isNum(x) ? `${Math.round(x * 100)}th pct` : '–';
    v.innerHTML = `<h1>Cross-asset intelligence</h1><p class="sub clamp">${badge('observed', 'b-ok')} prices and yields · ${badge('percentile', 'b-slate')} vs the last 10 years · ${badge('model', 'b-warn')} estimates. Generated ${esc(fmtET(X.meta.generated))}.</p>
      <div class="grid g3"><div><h2>US rates</h2>${r.available === false ? `<p class="small">${esc(r.reason)}</p>` : `<dl class="kv"><dt>10y / 2y / 3m</dt><dd>${f2(r.y10)} / ${f2(r.y2)} / ${f2(r.y3m)}</dd><dt>Level</dt><dd>${f2(r.level)} (${pc(r.level_pct_10y)})</dd><dt>Slope 10y−3m</dt><dd>${f2(r.slope_10y_3m)} (${pc(r.slope_pct_10y)})</dd><dt>Curvature</dt><dd>${f2(r.curvature)} (${pc(r.curvature_pct_10y)})</dd>${isNum(r.term_premium_10y) ? `<dt>Term premium ${badge('model', 'b-warn')}</dt><dd>${f2(r.term_premium_10y)} (${pc(r.term_premium_pct_10y)}); expected path ${f2(r.expected_path_10y)}</dd>` : ''}<dt>Real 10y</dt><dd>${f2(r.real_10y)} (${pc(r.real_10y_pct_10y)})</dd><dt>Breakeven 10y</dt><dd>${f2(r.breakeven_10y)} (${pc(r.breakeven_pct_10y)})</dd></dl><p class="small">${esc(r.method || '')}</p>`}</div>
        <div><h2>Credit</h2>${c.available === false ? `<p class="small">${esc(c.reason)}</p>` : ['investment grade', 'high yield'].filter(k => c[k]).map(k => `<p><b>${k}</b> OAS ${f2(c[k].oas)}% · ${pc(c[k].pct_10y)} · 3m ${c[k].change_3m >= 0 ? '+' : ''}${f2(c[k].change_3m)} · ${esc(c[k].reading)}</p>`).join('')}</div>
        <div><h2>Equities and gold</h2><p class="small">${X.equity_risk_premium?.available ? `US ERP ${pct(X.equity_risk_premium.erp, 1)} (model).` : `US ERP: ${esc(X.equity_risk_premium?.reason || 'n/a')}.`}</p><p class="small">${X.gold ? esc(X.gold.reading) : 'Gold vs real yields needs the point-in-time store.'}</p><p class="small"><a href="#/equity">Expected returns →</a></p></div></div>
      <h2 class="sect">Assets: realised history and returns by past regime <span class="small mute">(historical research, not expected returns — <a href="#/equity">forward-looking estimates</a>)</span></h2><div id="cat"></div><h2 class="sect">Currencies</h2><div id="cfx"></div><h2 class="sect">Correlation (5 years, monthly)</h2><div id="ccr"></div>
      <p class="small">${esc(X.meta.method.split('REGIME PERFORMANCE')[1] || '')}</p>`;
    const phases = ['expansion', 'slowdown', 'contraction', 'recovery'];
    table($('#cat'), [{ key: 'name', label: 'Asset' }, { key: 'class', label: 'Class' }, { key: 'momentum_12_1', label: 'Momentum 12-1', num: true, fmt: x => pct(x.momentum_12_1, 0) }, { key: 'vol_12m', label: 'Vol', num: true, fmt: x => pctu(x.vol_12m, 0) },
      { key: 'drawdown_from_peak', label: 'From peak', num: true, fmt: x => pct(x.drawdown_from_peak, 0) }, ...phases.map(p => ({ key: p, label: p, num: true, val: x => x.by_regime?.[p]?.annualised, fmt: x => pct(x.by_regime?.[p]?.annualised, 0) }))], X.assets || [], { sort: 'momentum_12_1', empty: 'Asset prices appear after the next daily market-data run.' });
    table($('#cfx'), [{ key: 'currency', label: 'Currency' }, { key: 'policy_rate', label: 'Policy rate', num: true, fmt: x => f2(x.policy_rate) }, { key: 'carry_vs_usd', label: 'Carry vs USD (pp)', num: true, fmt: x => f2(x.carry_vs_usd) },
      { key: 'reer_vs_10y_mean', label: 'REER vs 10y mean', num: true, fmt: x => pct(x.reer_vs_10y_mean, 1) }], X.fx || [], { sort: 'carry_vs_usd' });
    const C = X.correlation;
    $('#ccr').innerHTML = C ? `<div class="scroll"><table><thead><tr><th></th>${C.assets.map(a => `<th class="r">${esc(a)}</th>`).join('')}</tr></thead><tbody>${C.matrix.map((row, i) => `<tr><td>${esc(C.assets[i])}</td>${row.map(x => `<td class="r">${x == null ? '' : f2(x)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>${X.diversification ? `<p class="small">Equal-weight diversification ratio ${f2(X.diversification.diversification_ratio)} (${X.diversification.months} months).</p>` : ''}` : '<p class="small">Needs monthly asset prices.</p>';
  };

  /* ---------------- model performance and validation; research memory ---------------- */
  window.MCViews.validation = async (arg, params) => {
    const [F, E, SR, ST, X] = await Promise.all([load('forecasts.json'), load('equity_forecasts.json'), load('research/signal_research.json'), load('research/strategy_research.json'), load('macro_intel.json')]), v = $('#view');
    const [G, GR] = await Promise.all([load('research/governance.json'), load('growth_risk.json')]);
    const row = (name, verdict, ok, detail) => `<tr><td>${esc(name)}</td><td>${ok === null ? badge('not run', 'b-mute') : ok ? badge('beats baseline', 'b-ok') : badge('fails / baseline kept', 'b-bad')}</td><td class="small">${esc(verdict)}</td><td class="small">${detail}</td></tr>`;
    const s = F?.backtest_summary || {};
    const gdp = s['NGDP_RPCH|h1'], cpi = s['PCPIPCH|h1'], lur = s['LUR|h1'];
    const mk = E?.markets?.backtest, sc = E?.sectors?.backtest, rec = X?.recession_model?.evaluation, usr = X?.us_recession?.evaluation;
    const topic = params?.get('topic');
    const topicLabels = { 'macro.composite': 'Macro indicators and regime methodology', 'macro.regime': 'Economic regime methodology', valuation: 'Valuation methodology', 'expected-returns': 'Expected-return calculations', ranking: 'Investment ranking and factor methodology', 'portfolio-risk': 'Portfolio construction and risk methodology', 'news-methodology': 'News and sentiment data methodology' };
    v.innerHTML = `<h1>Model performance and validation</h1>${topic && topicLabels[topic] ? `<div class="note"><b>Governance context:</b> ${esc(topicLabels[topic])}. This destination preserves the requested context; the evidence below is the authoritative published validation record.</div>` : ''}<p class="sub clamp">Every model against its simple baseline, out of sample. Failures are listed first-class: a model that does not beat its baseline is not used for published numbers.</p>
      <div class="scroll"><table><thead><tr><th>Model</th><th>Result</th><th>Verdict</th><th>Evidence</th></tr></thead><tbody>
      ${row('GDP forecasts (1 year)', 'primary model vs no-change forecast', gdp ? gdp.primary_beats_naive > gdp.economies / 2 : null, gdp ? `beats naive in ${gdp.primary_beats_naive}/${gdp.economies}; median U ${f2(gdp.median_theil_u_ensemble)}` : '')}
      ${row('CPI forecasts (1 year)', '', cpi ? cpi.primary_beats_naive > cpi.economies / 2 : null, cpi ? `${cpi.primary_beats_naive}/${cpi.economies}; U ${f2(cpi.median_theil_u_ensemble)}` : '')}
      ${row('Unemployment forecasts (1 year)', 'naive used where the model fails', lur ? lur.primary_beats_naive > lur.economies / 2 : null, lur ? `${lur.primary_beats_naive}/${lur.economies}; U ${f2(lur.median_theil_u_ensemble)}` : '')}
      ${row('Equity markets 12m model', 'historical average published unless validated', mk && !mk.insufficient ? !!mk.model_used : null, mk && !mk.insufficient ? `OOS R² ${pct(mk.oos_r2_vs_baseline, 1)}, IC ${f2(mk.mean_rank_ic)} (t ${f2(mk.ic_t_annual, 1)})` : '')}
      ${row('Sector 12m model', '', sc && !sc.insufficient ? !!sc.model_used : null, sc && !sc.insufficient ? `OOS R² ${pct(sc.oos_r2_vs_baseline, 1)}, IC ${f2(sc.mean_rank_ic)} (t ${f2(sc.ic_t_annual, 1)})` : esc(sc?.insufficient || ''))}
      ${row('Recession (pooled, next-year GDP < 0)', 'vs base rate', rec ? rec.brier_skill > 0 : null, rec ? `Brier skill ${pct(rec.brier_skill, 0)} (${rec.forecasts} forecasts)` : '')}
      ${row('US recession (12 months)', 'vs base rate', usr ? usr.brier_skill > 0 : null, usr ? `Brier skill ${pct(usr.brier_skill, 0)}` : '')}
      ${row('Signal research', SR?.headline || '', SR ? SR.accepted.length > 0 : null, SR ? `${SR.candidates_tested} candidates, FDR q=${SR.fdr_q}` : '')}
      ${row('Growth-at-risk (5% quantile, US)', 'vs unconditional distribution', GR?.evaluation ? !!GR.evaluation.beats_unconditional : null, GR?.evaluation ? `pinball skill ${pct(GR.evaluation.quantile_scores['0.05'].skill, 0)}, p ${f2(GR.evaluation.dm_q05?.p_value, 2)}, 5% exceedance ${pct(GR.evaluation.q05_exceedance_rate, 0)}` : esc(GR?.reason || ''))}
      ${row('Strategy walk-forward vs SPY', '', ST ? (ST.walk_forward.oos.information_ratio || -1) > 0 : null, ST ? `OOS Sharpe ${f2(ST.walk_forward.oos.sharpe)} vs SPY ${f2(ST.walk_forward.benchmark?.sharpe)}` : '')}
      </tbody></table></div><h2 class="sect">Model governance</h2><div id="gov"></div><h2 class="sect">Signal research detail</h2><div id="vsr"></div><p class="small"><a href="#/accuracy">Forecast accuracy detail</a> · <a href="#/equity">Expected returns</a> · <a href="#/paper">Paper trading and strategy research</a></p>`;
    const gv = $('#gov');
    if (!G) gv.innerHTML = missing('docs/research/governance.json', 'Written by the research workflow (equity stage).');
    else {
      const mf = G.macro_forecasts?.summary_h1 || {}, RG = G.registry || {}, rc = G.recession_model?.calibration, tc = G.thesis_calibration || {};
      gv.innerHTML = `<p class="small">Each model is tested against its baseline (Diebold-Mariano, Benjamini-Hochberg across series), monitored for deterioration (recent window and CUSUM), checked for calibration and stability, and logged in a hash-chained registry. Rejected hypotheses are locked: they cannot return without passing on data after their rejection. Registry chain ${G.registry_chain_valid ? badge('verified', 'b-ok') : badge('BROKEN', 'b-bad')} · ${RG.entries ?? 0} entries.</p>
        <div class="scroll"><table><thead><tr><th>Forecasts (1 year)</th><th class="r">Series</th><th class="r">Beat naive (sign test p)</th><th class="r">Significant vs naive (FDR)</th><th class="r">Median loss ratio</th><th>Deteriorating</th><th>CUSUM alarms</th></tr></thead><tbody>
        ${Object.entries(mf).map(([k, r]) => `<tr><td>${esc(VAR[k] || k)}</td><td class="r">${r.series}</td><td class="r">${r.beats_naive_count} (${f2(r.sign_test_p, 3)})</td><td class="r">${r.significant_after_fdr}</td><td class="r">${f2(r.median_loss_ratio)}</td><td class="small">${esc(r.deteriorating.join(', ') || 'none')}</td><td class="small">${esc(r.cusum_alarms.join(', ') || 'none')}</td></tr>`).join('')}</tbody></table></div>
        <div class="grid g2"><div><h3>Operational</h3><p class="small">${esc((RG.operational || []).join(', ') || 'none')}</p><h3>Rejected and locked</h3><p class="small">${esc((RG.rejected_or_locked || []).join(', ') || 'none')}</p>
        <p class="small">Trials per family (raises the bar for each new variant): ${esc(Object.entries(RG.families || {}).map(([f, n]) => `${f} ${n}`).join(' · '))}${G.signals?.best_net_sharpe?.deflated_sharpe_probability != null ? `. Best signal's deflated Sharpe probability: ${pct(G.signals.best_net_sharpe.deflated_sharpe_probability, 0)}` : ''}.</p></div>
        <div><h3>Recession model calibration</h3>${rc ? `<p class="small">Brier ${f2(rc.brier, 3)} = reliability ${f2(rc.reliability, 3)} − resolution ${f2(rc.resolution, 3)} + uncertainty ${f2(rc.uncertainty, 3)}; mean forecast minus observed rate ${pct(rc.calibration_in_the_large, 1)}. Decision: ${esc(G.recession_model.decision)}.</p>` : '<p class="small">Not yet evaluated.</p>'}
        <h3>Thesis calibration</h3><p class="small">${tc.status ? esc(tc.status) : `${tc.scored} theses scored: rank IC ${f2(tc.rank_ic)}, average expected ${pct(tc.mean_expected, 1)} vs realised ${pct(tc.mean_realised, 1)}.`} ${esc(tc.note || '')}</p></div></div>
        ${(G.unstable_links || []).length ? `<h3>Unstable macro relationships</h3><p class="small">${G.unstable_links.map(l => `${esc(l.macro)} → ${esc(l.target)}: ${esc(l.status)} (full ${f2(l.full_slope, 3)}, latest ${f2(l.recent_slope, 3)})`).join(' · ')}</p>` : ''}
        <p class="small">Point-in-time series not yet tested as signals: ${esc((G.untested_variables || []).join(', ') || 'none')}.</p>`;
    }
    if (SR) table($('#vsr'), [{ key: 'k', label: 'Candidate' }, { key: 'type', label: 'Type' }, { key: 'stat', label: 'IC / OOS R²', num: true, val: r => r.mean_ic ?? r.oos_r2, fmt: r => f2(r.mean_ic ?? r.oos_r2, 3) },
      { key: 't', label: 't (annual)', num: true, val: r => r.ic_t_annual ?? r.cw_t_annual, fmt: r => f2(r.ic_t_annual ?? r.cw_t_annual, 1) }, { key: 'net', label: 'Net L/S Sharpe', num: true, val: r => r.long_short_net_sharpe, fmt: r => f2(r.long_short_net_sharpe) },
      { key: 'sign_consistent', label: 'Both halves', fmt: r => r.sign_consistent ? 'yes' : 'no' }, { key: 'survives_fdr', label: 'FDR', fmt: r => r.survives_fdr ? badge('pass', 'b-ok') : r.status ? badge(r.status, 'b-mute') : 'fail' },
      { key: 'note', label: 'Note', fmt: r => `<span class="small">${esc(r.note || r.reason || r.insufficient || '')}</span>` }], Object.entries(SR.results).map(([k, r]) => ({ k, ...r })), { sort: 't' });
  };
  window.MCViews.memory = async () => {
    const M = await load('history/research_memory.json'), v = $('#view');
    if (!M) { v.innerHTML = '<h1>Research memory</h1>' + missing('docs/history/research_memory.json', 'Written by the daily update-data run once theses exist.'); return; }
    const rows = Object.entries(M.companies).map(([t, h]) => { const l = h.at(-1); return { t, date: l.date, stance: l.thesis?.stance, review: l.review, n: h.length }; });
    v.innerHTML = `<h1>Research memory</h1><p class="sub clamp">One snapshot per material change in each company's thesis. Theses needing review (an invalidation condition met or the stance changed) come first. ${esc(M.meta?.note || '')}</p><div id="rmt"></div>`;
    table($('#rmt'), [{ key: 't', label: 'Company', fmt: r => `<a href="#/stock/${esc(r.t)}">${esc(r.t)}</a>` }, { key: 'date', label: 'Last change' }, { key: 'stance', label: 'Stance', fmt: r => esc(r.stance || '') },
      { key: 'nr', label: 'Review', val: r => r.review?.needs_review ? 1 : 0, fmt: r => r.review?.needs_review ? badge('needs review', 'b-bad') : '' }, { key: 'n', label: 'Snapshots', num: true },
      { key: 'ch', label: 'What changed', fmt: r => `<span class="small">${[...(r.review?.invalidated_by || []).map(x => 'invalidated: ' + x), ...(r.review?.changes || [])].slice(0, 4).map(esc).join(' · ')}</span>` }], rows, { sort: 'nr' });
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
    v.innerHTML = `<h1>Investment opportunities ${badge('research', 'b-warn')}</h1>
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
  const strategyResearch = SR => {
    if (!SR) return '<h2 class="sect">Strategy research (walk-forward backtest)</h2><p class="small">Not run yet: research workflow, stage equity (python -m compass.trading.research).</p>';
    const o = SR.walk_forward.oos, ew = SR.walk_forward.equal_weight || {}, b = SR.walk_forward.benchmark || {}, at = SR.attribution;
    const row = (n, m) => `<tr><td>${n}</td><td class="r">${pct(m.total_return, 0)}</td><td class="r">${f2(m.sharpe)}</td><td class="r">${pct(m.max_drawdown, 0)}</td><td class="r">${pctu(m.volatility, 1)}</td></tr>`;
    return `<h2 class="sect">Strategy research ${badge('backtest, walk-forward', 'b-mute')}</h2><p class="small">${esc(SR.universe)}. Each year's strategy and parameters were chosen on the previous five years only, then run unchanged on that year, with costs and the ten-order ceiling. Generated ${esc(fmtET(SR.generated))}.</p>
      <div class="scroll"><table><thead><tr><th>Out of sample</th><th class="r">Total return</th><th class="r">Sharpe</th><th class="r">Max DD</th><th class="r">Volatility</th></tr></thead><tbody>${row('Walk-forward strategy', o)}${row('Equal-weight countries (passive)', ew)}${row('SPY (benchmark)', b)}</tbody></table></div>
      <p class="small">Information ratio vs SPY ${f2(o.information_ratio)} · average turnover per year ${f2(o.turnover, 1)}× · signal contribution to Sharpe: ${Object.entries(at.contribution_to_sharpe).map(([k, x]) => `${esc(k)} ${x >= 0 ? '+' : ''}${f2(x)}`).join(', ')} (leave-one-out, combo strategy).</p>
      <details class="small"><summary>Chosen each year</summary>${SR.walk_forward.folds.map(f => `${esc(f.years[0])}: ${esc(f.chosen.strategy)} top ${f.chosen.top} ${esc(f.chosen.sizing)} → ${pct(f.test.total_return, 1)}`).join(' · ')}</details>`;
  };
  window.MCViews.paper = async () => {
    const [P, SR] = await Promise.all([load('paper/summary.json'), load('research/strategy_research.json')]), v = $('#view');
    const intro = `<p class="sub clamp">Systematic paper trading on the shared intelligence layer (valuation, quality, theses, regimes, scenarios, news as context only). Paper accounts only: the engine refuses live accounts. It runs on your own computer (it needs a running broker gateway); GitHub Actions cannot hold a broker connection. Results here are <b>paper</b> results, kept separate from backtests and from any live performance.</p>`;
    if (!P) { v.innerHTML = `<h1>Paper trading ${badge('paper only', 'b-warn')}</h1>${intro}${missing('No published paper-trading summary', 'Run the engine locally (python -m compass.trading.run --broker sim, or --broker ibkr with IB Gateway in paper mode) and publish a summary with --publish. See TRADING.md.')}${strategyResearch(SR)}`; return; }
    v.innerHTML = `<h1>Paper trading ${badge('paper only', 'b-warn')}</h1>${intro}
      <div class="kpis"><div class="kpi"><b>${M.money ? M.money(P.equity) : f2(P.equity, 0)}</b><span>Equity (${esc(P.broker)}, ${esc(P.mode)})</span></div><div class="kpi"><b>${pct(P.metrics?.total_return, 1)}</b><span>Total return</span></div>
        <div class="kpi"><b>${f2(P.metrics?.sharpe)}</b><span>Sharpe</span></div><div class="kpi"><b>${pct(P.metrics?.max_drawdown, 1)}</b><span>Max drawdown</span></div><div class="kpi"><b>${P.metrics?.trades ?? 0}</b><span>Trades</span></div>
        <div class="kpi"><b>${pctu(P.metrics?.win_rate, 0)}</b><span>Win rate</span></div><div class="kpi"><b>${esc(P.state?.kill_switch ? 'ON' : 'off')}</b><span>Kill switch</span></div></div>
      ${P.equity_curve?.length > 1 ? '<div class="fig" id="pqc" style="height:220px"></div>' : ''}
      <h2 class="sect">Latest decisions</h2><div id="pqd"></div><p class="small">Generated ${esc(fmtET(P.generated))} · ${esc(P.note || '')}</p>
      ${P.rejections ? `<h2 class="sect">Why trades did not happen</h2><p class="small">${Object.entries(P.rejections.reasons).map(([k, n]) => `${esc(k)}: ${n}`).join(' · ') || 'no rejections'}</p>` : ''}${strategyResearch(SR)}`;
    if (P.equity_curve?.length > 1) lineChart($('#pqc'), [{ label: 'Paper equity', dates: P.equity_curve.map(x => x[0]), values: P.equity_curve.map(x => x[1]), width: 2 }], { endLabels: true, yfmt: x => x.toFixed(0) });
    table($('#pqd'), [{ key: 'ts', label: 'Time', fmt: r => esc(fmtET(r.ts)) }, { key: 'symbol', label: 'Symbol' }, { key: 'action', label: 'Decision' }, { key: 'confidence', label: 'Conf.', num: true, fmt: r => f2(r.confidence) },
      { key: 'expected_return', label: 'Exp. return', num: true, fmt: r => pct(r.expected_return, 1) }, { key: 'reason', label: 'Explanation', fmt: r => `<span class="small">${esc(r.reason || '')}</span>` }], P.decisions || [], { sort: 'ts' });
  };
})();
