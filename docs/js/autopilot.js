/* Autonomous paper portfolio views: investment dashboard, paper portfolio, journal, performance, data freshness.
   Reads docs/autopilot/*.json (written by python -m compass.autopilot). Simulated only: no broker, no real orders. */
(() => {
const fmtET = (t, o) => window.MCTime.fmtET(t, o);   // display in America/Toronto; data stays UTC
  const M = window.MC;
  const { $, esc, isNum, pct, pctu, badge, table, lineChart, getJSON } = M;
  const J = {};
  const load = u => (J[u] ||= getJSON(u, true).catch(() => null));
  const loadLines = async u => { try { const r = await fetch(u, { cache: 'no-store' }); if (!r.ok) return []; return (await r.text()).split('\n').filter(Boolean).map(x => JSON.parse(x)); } catch { return []; } };
  const money = v => isNum(v) ? v.toLocaleString(undefined, { maximumFractionDigits: 0 }) : '–';
  const f2 = (v, d = 2) => isNum(v) ? v.toFixed(d) : '–';
  const none = how => `<div class="note">The paper portfolio has not run yet. <span class="small">${esc(how)}</span></div>`;
  const HOW = 'It runs automatically in its own scheduled workflow after the US close (orders fill at the next open); live records stay in a private store. Locally: python -m compass.autopilot run.';
  const stat = (L) => L.status === 'halted' ? badge('trading halted', 'b-bad') : badge(L.mode.startsWith('historical') ? 'historical replay' : 'paper · autonomous', L.mode.startsWith('historical') ? 'b-warn' : 'b-ok');
  const kpi = (v, l) => `<div class="kpi"><b>${v}</b><span>${esc(l)}</span></div>`;
  const W = window.MCViews;

  let R = null;            // live record if it exists, otherwise the labelled historical replay
  async function root() { if (R === null) R = (await load('autopilot/latest.json')) ? 'autopilot/' : (await load('autopilot/replay/latest.json')) ? 'autopilot/replay/' : ''; return R; }
  async function base() { const r = await root(); if (!r) return [null, null, null]; return Promise.all([load(r + 'latest.json'), load(r + 'performance.json'), load(r + 'monitor.json')]); }
  const replayNote = L => L?.mode?.startsWith('historical') ? `<div class="warnbox"><b>Historical replay, not the live record.</b> The live paper portfolio starts with the first scheduled run; until then this page shows the same engine replayed day by day over stored history (a backtest: bars after each day were invisible to it). The two are never pooled.</div>` : '';

  function strip(L, Pf) {
    const p = Pf?.vs_primary || {}, q = Pf?.vs_policy || {}, day = L.today || {};
    const nav0 = Pf?.curves?.portfolio, dpl = nav0 && nav0.length > 1 ? L.nav * (1 - nav0.at(-2) / nav0.at(-1)) : null;
    const bk = Object.keys(Pf?.curves || {}).find(k => k.startsWith('ACWI'));
    const bret = bk ? Pf.curves[bk].at(-1) - 1 : null;
    return `<div class="kpis">${kpi(money(L.nav), `Portfolio value (USD), ${L.market_date}`)}${kpi(money(L.capital), 'Starting capital')}${kpi(money(L.cash), 'Cash')}${kpi(money(L.invested), 'Invested')}
      ${kpi(isNum(dpl) ? (dpl >= 0 ? '+' : '') + money(dpl) : '–', 'Daily P&L')}${kpi(pct(p.total_return, 2), 'Total return')}${kpi(isNum(bret) ? pct(p.total_return - bret, 2) : '–', 'vs ACWI (total return)')}
      ${kpi(pct(L.drawdown, 1), 'Drawdown from peak')}</div>
      <p class="small">${stat(L)} Last completed cycle ${esc(fmtET(day.ts))} · market data ${esc(L.market_date)} (end-of-day; never real-time) · ledger ${L.ledger?.ok ? badge(`verified, ${L.ledger.records} records`, 'b-ok') : badge('BROKEN', 'b-bad')}${L.intraday?.nav_estimate ? ` · intraday estimate ${money(L.intraday.nav_estimate)} (${esc(L.intraday.price_type)}, ${esc(fmtET(L.intraday.as_of))})` : ''}</p>
      ${(L.halts || []).length ? `<div class="warnbox"><b>Trading halted.</b> ${L.halts.map(esc).join(' · ')}</div>` : ''}`;
  }

  W.home = async () => {
    const [L, Pf, Mo] = await base(), v = $('#view');
    if (!L) { v.innerHTML = '<h1>Investment dashboard</h1>' + none(HOW); return; }
    const d = L.today || {}, top = (L.convictions || []).slice(0, 6);
    v.innerHTML = `<h1>Investment dashboard</h1>${replayNote(L)}<p class="sub clamp">${esc(d.summary || '')}</p>${strip(L, Pf)}
      <div class="grid g21"><div><h2>Performance vs benchmarks</h2><div class="fig" id="hc" style="height:240px"></div><p class="small">${esc(Pf?.accountability?.verdict || Pf?.accountability?.active_decisions_vs_policy || '')}</p></div>
      <div><h2>What changed in markets</h2><ul class="small">${(d.markets || []).map(x => `<li>${esc(x)}</li>`).join('') || '<li>No unusual moves against each instrument\'s own volatility.</li>'}</ul>
      <h3>Key risks</h3><ul class="small">${(d.risks || []).map(x => `<li>${esc(x)}</li>`).join('')}</ul></div></div>
      <div class="grid g2 sect"><div><h2>Today's decisions</h2>${(d.trades || []).length ? `<ul class="small">${d.trades.map(t => `<li><b>${esc(t.action)} ${esc(t.asset)}</b> ${pctu(t.from, 1)} → ${pctu(t.to, 1)}. ${esc(t.why)}</li>`).join('')}</ul>` : '<p class="small">No trades decided today.</p>'}
        ${(d.fills || []).length ? `<h3>Executed at today's open</h3><p class="small">${d.fills.map(f => `${esc(f.side)} ${f.quantity} ${esc(f.symbol)} @ ${f2(f.price)}`).join(' · ')}</p>` : ''}<p class="small"><a href="#/journal">Investment journal →</a></p></div>
      <div><h2>Current convictions</h2><table><thead><tr><th>Asset</th><th>View</th><th class="r">Conviction</th><th>Confidence</th><th class="r">Weight</th></tr></thead><tbody>${top.map(c => `<tr><td>${esc(c.asset)}</td><td>${esc(c.direction)}</td><td class="r">${f2(c.directional_conviction, 0)}</td><td class="small">${esc(c.forecast_confidence)}</td><td class="r">${pctu(c.current_weight, 1)}</td></tr>`).join('')}</tbody></table>
        <p class="small">Conviction (0–100) is how strongly validated evidence points one way; confidence is how reliable that evidence has proved; they are reported separately. <a href="#/autopilot">Portfolio and convictions →</a></p></div></div>
      <div class="sect"><h2>Important developments</h2><ul class="small">${(Mo?.news || []).slice(0, 6).map(n => `<li><a href="${esc(n.url)}" target="_blank" rel="noopener">${esc(n.title)}</a> <span class="mute">${esc(n.publisher || '')} · ${esc(fmtET(n.published || ''))}</span>${n.implication ? ` — ${esc(n.implication)}` : ''}</li>`).join('') || '<li>No high-importance stories.</li>'}</ul><p class="small">News is context only: it never creates a trade by itself.</p></div>`;
    if (Pf?.curves?.dates?.length > 1) curve($('#hc'), Pf.curves);
  };

  function curve(el, C) {
    const keys = Object.keys(C).filter(k => k !== 'dates' && !k.startsWith('shadow'));
    lineChart(el, keys.map((k, i) => ({ label: k === 'portfolio' ? 'Paper portfolio' : k, dates: C.dates, values: C[k].map(x => x * 100), width: i === 0 ? 2.5 : 1.2 })), { endLabels: true, yfmt: x => x.toFixed(0) });
  }

  W.autopilot = async () => {
    const [L] = await base(), v = $('#view');
    if (!L) { v.innerHTML = '<h1>Paper portfolio</h1>' + none(HOW); return; }
    const P = L.plan || {};
    v.innerHTML = `<h1>Paper portfolio</h1><p class="sub clamp">A simulated multi-asset portfolio run by Macro Compass without manual approval: policy portfolio, plus tilts only from signals that passed validation, plus a small labelled research sleeve; volatility-targeted and limit-checked. ${esc(L.mode)}.</p>${replayNote(L)}${strip(L, null)}
      <h2 class="sect">Positions</h2><div id="apos"></div>
      <h2 class="sect">Pending orders (execute at the next session open)</h2><div class="small">${(L.pending_orders || []).length ? L.pending_orders.map(o => `${esc(o.side)} ${o.quantity} ${esc(o.symbol)} (decided ${esc(o.decision_date)})`).join(' · ') : 'none'}</div>
      <h2 class="sect">Convictions and theses</h2><div id="aconv"></div>
      <div class="grid g2 sect"><div><h2>Construction alternatives</h2><table><thead><tr><th>Construction</th><th class="r">Ex-ante vol</th><th class="r">Expected return</th></tr></thead><tbody>${Object.entries(P.alternative_stats || {}).map(([k, s]) => `<tr><td>${esc(k.replace('_', ' '))}${k === 'chosen' ? ' (in use)' : ''}</td><td class="r">${pctu(s.ex_ante_vol, 1)}</td><td class="r">${pct(s.expected_return, 1)}</td></tr>`).join('')}</tbody></table><p class="small">Alternatives are tracked as shadow portfolios on the Performance page; none is trusted automatically.</p></div>
      <div><h2>Evidence behind active positions</h2><table><thead><tr><th>Signal</th><th class="r">Samples</th><th class="r">Mean IC</th><th class="r">t</th><th class="r">Weight used</th></tr></thead><tbody>${Object.entries(P.evidence || {}).map(([k, e]) => `<tr><td>${esc(k.replace(/_/g, ' '))}${(P.locked || []).includes(k) ? ' ' + badge('locked', 'b-bad') : ''}</td><td class="r">${e.samples}</td><td class="r">${f2(e.mean_ic, 3)}</td><td class="r">${f2(e.t, 1)}</td><td class="r">${f2(P.validated_weights?.[k], 3)}</td></tr>`).join('')}</tbody></table>
        <p class="small">Walk-forward rank IC on 21-day relative returns, outcomes known before each decision; Bayesian shrinkage to zero. A signal needs ≥36 samples, t ≥ 2 and no governance lock to move money beyond the research sleeve. Ex-ante volatility ${pctu(P.ex_ante_vol, 1)}; 6-month IR vs policy ${f2(P.rolling_ir_vs_policy)}; active budget scale ${pctu(P.active_scale, 0)}.</p></div></div>
      <div class="sect"><h2>Risk limits</h2><p class="small">${Object.entries(L.limits || {}).map(([k, x]) => `${esc(k.replace(/_/g, ' '))} ${typeof x === 'number' && x < 1.01 && !Number.isInteger(x) ? pctu(x, 1) : esc(x)}`).join(' · ')}</p></div>`;
    table($('#apos'), [{ key: 'symbol', label: 'Instrument' }, { key: 'class', label: 'Class' }, { key: 'region', label: 'Region' }, { key: 'currency', label: 'Ccy' },
      { key: 'quantity', label: 'Shares', num: true }, { key: 'price', label: 'Close', num: true, fmt: r => f2(r.price) }, { key: 'value', label: 'Value', num: true, fmt: r => money(r.value) },
      { key: 'weight', label: 'Weight', num: true, fmt: r => pctu(r.weight, 1) }, { key: 'avg_cost', label: 'Avg cost', num: true, fmt: r => f2(r.avg_cost) },
      { key: 'unrealised_pnl', label: 'Unrealised P&L', num: true, fmt: r => money(r.unrealised_pnl) }, { key: 'price_date', label: 'Price date' }], L.positions || [], { sort: 'weight' });
    table($('#aconv'), [{ key: 'asset', label: 'Asset' }, { key: 'direction', label: 'View' }, { key: 'directional_conviction', label: 'Conviction', num: true, fmt: r => f2(r.directional_conviction, 0) },
      { key: 'forecast_confidence', label: 'Confidence', fmt: r => `<span class="small">${esc(r.forecast_confidence)}</span>` }, { key: 'portfolio_suitability', label: 'Suitability', fmt: r => `<span class="small">${esc(r.portfolio_suitability)}</span>` },
      { key: 'expected_return_annual', label: 'Exp. return', num: true, fmt: r => pct(r.expected_return_annual, 1) }, { key: 'downside_1m_5pct', label: '1m downside (5%)', num: true, fmt: r => pct(r.downside_1m_5pct, 1) },
      { key: 'target_weight', label: 'Target', num: true, fmt: r => pctu(r.target_weight, 1) },
      { key: 'supporting', label: 'Evidence', fmt: r => `<details class="small"><summary>${(r.supporting || []).length} for · ${(r.conflicting || []).length} against</summary>For: ${esc((r.supporting || []).join('; ') || '–')}<br>Against: ${esc((r.conflicting || []).join('; ') || '–')}<br>Would change if: ${esc((r.invalidation || []).join('; '))}<br>Regime: ${esc(r.regime?.growth_phase || '–')} / ${esc(r.regime?.inflation_regime || '–')} · data ${esc(r.data_vintage)} · ${esc(r.expected_return_basis)}</details>` }], L.convictions || [], { sort: 'directional_conviction' });
  };

  W.journal = async () => {
    const v = $('#view');
    const r = await root();
    const rows = r ? (await loadLines(r + 'journal.jsonl')).reverse() : [];
    if (!rows.length) { v.innerHTML = '<h1>Investment journal</h1>' + none(HOW); return; }
    v.innerHTML = `<h1>Investment journal</h1>${r.includes('replay') ? replayNote({ mode: 'historical' }) : ''}<p class="sub clamp">One entry per market day, written by the investment cycle and never edited (append-only; trades and decisions are also in the hash-chained ledger). Newest first.</p><div id="jr"></div>`;
    $('#jr').innerHTML = rows.slice(0, 60).map(e => `<article class="sect"><h3>${esc(e.date)} ${e.status === 'halted' ? badge('halted', 'b-bad') : ''} <span class="small mute">value ${money(e.nav)}</span></h3><p>${esc(e.summary)}</p>
      ${(e.trades || []).length ? `<p class="small"><b>Decisions</b></p><ul class="small">${e.trades.map(t => `<li>${esc(t.why)}</li>`).join('')}</ul>` : ''}
      ${(e.fills || []).length ? `<p class="small"><b>Executed:</b> ${e.fills.map(f => `${esc(f.side)} ${f.quantity} ${esc(f.symbol)} @ ${f2(f.price)} (cost ${f2(f.cost)})`).join(' · ')}</p>` : ''}
      ${(e.no_trade || []).length ? `<details class="small"><summary>Chose not to trade (${e.no_trade.length})</summary><ul>${e.no_trade.map(t => `<li>${esc(t.why)}</li>`).join('')}</ul></details>` : ''}
      ${(e.conviction_changes || []).length ? `<p class="small"><b>Conviction changes:</b> ${e.conviction_changes.map(esc).join(' · ')}</p>` : ''}
      <details class="small"><summary>Markets, regime and risks monitored</summary><ul>${(e.markets || []).map(x => `<li>${esc(x)}</li>`).join('')}</ul><p>Regime: ${esc(JSON.stringify(e.regime || {}))}</p><ul>${(e.risks || []).map(x => `<li>${esc(x)}</li>`).join('')}</ul></details></article>`).join('');
  };

  W.performance = async () => {
    const [L, Pf] = await base(), v = $('#view');
    if (!Pf || !Pf.curves) { v.innerHTML = '<h1>Performance</h1>' + none(Pf?.status || HOW); return; }
    const p = Pf.vs_primary, q = Pf.vs_policy, T = Pf.trading || {}, A = Pf.attribution || {}, F = Pf.forecasts || {};
    const row = (lab, x) => `<tr><td>${esc(lab)}</td>${['total_return', 'annualised_return', 'volatility', 'sharpe', 'sortino', 'max_drawdown', 'calmar'].map(k => `<td class="r">${k.match(/sharpe|sortino|calmar/) ? f2(x[k]) : pct(x[k], 1)}</td>`).join('')}</tr>`;
    v.innerHTML = `<h1>Performance and accountability</h1>${replayNote(L)}<p class="sub clamp">${esc(L?.mode || '')}. ${p.observations} daily observations (${esc(Pf.curves.dates[0])} to ${esc(Pf.curves.dates.at(-1))}). ${p.reliable ? '' : esc(p.note || '')} Returns are total returns: dividends, fees, spreads, slippage and cash included; benchmarks are total-return indices without costs.</p>
      <div class="fig" id="pc" style="height:300px"></div>
      <div class="grid g2 sect"><div><h2>Is it beating the market?</h2><ul class="small"><li>${esc(Pf.accountability?.outperforming_primary || Pf.accountability?.verdict || '')}</li><li>${esc(Pf.accountability?.active_decisions_vs_policy || '')}</li><li>${esc(Pf.accountability?.risk_vs_primary || '')}</li></ul>
        <table><thead><tr><th>vs</th><th class="r">Beta</th><th class="r">Alpha (ann.)</th><th class="r">Tracking error</th><th class="r">Info. ratio</th><th class="r">t</th></tr></thead><tbody>${[['ACWI', p], ['Passive policy', q]].map(([l, x]) => `<tr><td>${l}</td><td class="r">${f2(x.beta)}</td><td class="r">${pct(x.jensen_alpha, 1)}</td><td class="r">${pctu(x.tracking_error, 1)}</td><td class="r">${f2(x.information_ratio)}</td><td class="r">${f2(x.active_t, 1)}</td></tr>`).join('')}</tbody></table></div>
      <div><h2>Risk-adjusted returns</h2><table><thead><tr><th></th><th class="r">Total</th><th class="r">Annual</th><th class="r">Vol</th><th class="r">Sharpe</th><th class="r">Sortino</th><th class="r">Max DD</th><th class="r">Calmar</th></tr></thead><tbody>${row('Paper portfolio', p)}${Object.entries(Pf.benchmarks || {}).map(([k, x]) => row(k, x)).join('')}</tbody></table>
        <p class="small">Downside deviation ${pctu(p.downside_deviation, 1)} · expected shortfall (97.5%, 1 day) ${pctu(p.expected_shortfall_97_5, 2)} · recovery ${p.recovery_days == null ? 'not yet recovered' : p.recovery_days + ' days'} · risk-free: ${esc(Pf.risk_free?.source)}. Ratios need ≥63 observations; a t below 2 means indistinguishable from luck.</p></div></div>
      <div class="grid g2 sect"><div><h2>Where returns came from</h2><h3>Active return vs the passive policy</h3><table><tbody>${Object.entries(A.active_vs_policy || {}).map(([k, x]) => `<tr><td>${esc(k)}</td><td class="r">${pct(x, 2)}</td></tr>`).join('')}</tbody></table>
        <h3>Allocation and selection by asset class (Brinson–Fachler vs policy)</h3><table><thead><tr><th>Class</th><th class="r">Allocation</th><th class="r">Selection</th><th class="r">Interaction</th></tr></thead><tbody>${Object.entries(A.brinson_vs_policy || {}).map(([k, x]) => `<tr><td>${esc(k)}</td><td class="r">${pct(x.allocation, 2)}</td><td class="r">${pct(x.selection, 2)}</td><td class="r">${pct(x.interaction, 2)}</td></tr>`).join('')}</tbody></table><p class="small">${esc(A.note || '')}</p></div>
        <div><h3>By position</h3><div id="pp"></div><h3>By region and class</h3><p class="small">${Object.entries(A.by_region || {}).map(([k, x]) => `${esc(k)} ${pct(x, 2)}`).join(' · ')}<br>${Object.entries(A.by_class || {}).map(([k, x]) => `${esc(k)} ${pct(x, 2)}`).join(' · ')}</p></div></div>
      <div class="grid g2 sect"><div><h2>Trading</h2><p class="small">${T.fills} fills · ${T.round_trips} closed round trips · win rate ${pctu(T.win_rate, 0)} · profit factor ${f2(T.profit_factor)} · average win ${money(T.avg_win)} / loss ${money(T.avg_loss)} · turnover ${pctu(T.turnover_annual, 0)} a year · costs ${money(T.transaction_costs)} (${pctu(T.cost_drag_annual, 2)} a year) · dividends ${money(T.dividends)}. ${esc(T.note || '')}</p>
        <h3>Rolling returns</h3><p class="small">${Object.entries(Pf.rolling || {}).map(([k, x]) => `${k}: ${x.insufficient ? esc(x.insufficient) : `portfolio ${pct(x.portfolio, 1)}, ${Object.entries(x).filter(([n]) => n !== 'portfolio' && !n.startsWith('shadow')).map(([n, y]) => `${esc(n)} ${pct(y, 1)}`).join(', ')}`}`).join('<br>')}</p>
        <h3>Monthly</h3><p class="small">${Object.entries(Pf.monthly || {}).map(([k, x]) => `${k} ${pct(x, 1)}`).join(' · ')}</p></div>
      <div><h2>Are the convictions right?</h2>${F.scored ? `<p class="small">${F.scored} forecasts scored after their 21-day horizon (${F.independent_sample} independent). Research-score rank IC ${f2(F.research_score_rank_ic?.mean, 3)} (t ${f2(F.research_score_rank_ic?.t, 1)}, ${F.research_score_rank_ic?.dates} dates).</p>
        <table><thead><tr><th>Conviction</th><th class="r">n</th><th class="r">Hit rate</th><th class="r">Realised vs class</th></tr></thead><tbody>${Object.entries(F.by_conviction || {}).map(([k, x]) => `<tr><td>${k}</td><td class="r">${x.n}</td><td class="r">${pctu(x.hit_rate, 0)}</td><td class="r">${pct(x.mean_realised_vs_class, 2)}</td></tr>`).join('')}</tbody></table>
        ${F.calibration ? `<p class="small">Calibration: Brier ${f2(F.calibration.brier, 3)}, reliability ${f2(F.calibration.reliability, 4)}, mean forecast minus outcome ${pct(F.calibration.calibration_in_the_large, 1)}.</p>` : '<p class="small">Calibration needs at least 20 independent scored forecasts.</p>'}` : `<p class="small">${esc(F.status || 'No forecast has reached its horizon yet.')}</p>`}<p class="small">${esc(F.note || '')}</p></div></div>`;
    lineChart($('#pc'), Object.keys(Pf.curves).filter(k => k !== 'dates').map((k, i) => ({ label: k === 'portfolio' ? 'Paper portfolio' : k, dates: Pf.curves.dates, values: Pf.curves[k].map(x => x * 100), width: i === 0 ? 2.5 : 1 })), { endLabels: true, yfmt: x => x.toFixed(0) });
    table($('#pp'), [{ key: 'k', label: 'Position' }, { key: 'v', label: 'Contribution', num: true, fmt: r => pct(r.v, 2) }], Object.entries(A.positions || {}).map(([k, x]) => ({ k, v: x })), { sort: 'v' });
  };

  W.freshness = async () => {
    const [L, , Mo] = await base(), v = $('#view');
    const F = L?.freshness || [];
    v.innerHTML = `<h1>Data freshness</h1><p class="sub clamp">Every input to the investment cycle, when it last updated and whether it is fresh. Prices are end-of-day bars or ~15-minute delayed quotes from Yahoo Finance; nothing is real-time. Stale critical data halts trading.</p><div id="fr"></div>
      <h2 class="sect">Instrument prices</h2><div id="fi"></div>`;
    table($('#fr'), [{ key: 'input', label: 'Input' }, { key: 'last_update', label: 'Last update', fmt: r => esc(fmtET(r.last_update)) }, { key: 'age_days', label: 'Age (days)', num: true }, { key: 'source', label: 'Source' },
      { key: 'status', label: 'Status', fmt: r => badge(r.status, r.status === 'fresh' ? 'b-ok' : r.status === 'stale' ? 'b-warn' : 'b-bad') }], F);
    table($('#fi'), [{ key: 'symbol', label: 'Symbol' }, { key: 'date', label: 'Bar date' }, { key: 'close', label: 'Close', num: true, fmt: r => f2(r.close) }, { key: 'change_1d', label: '1d', num: true, fmt: r => pct(r.change_1d, 1) },
      { key: 'z_1d', label: 'Move (σ)', num: true, fmt: r => f2(r.z_1d, 1) }, { key: 'change_1w', label: '1w', num: true, fmt: r => pct(r.change_1w, 1) }, { key: 'change_1m', label: '1m', num: true, fmt: r => pct(r.change_1m, 1) },
      { key: 'volume_ratio', label: 'Volume ×', num: true, fmt: r => f2(r.volume_ratio, 1) }, { key: 'price_type', label: 'Type' }, { key: 'provider', label: 'Provider' }], Mo?.instruments || [], { sort: 'z_1d' });
  };
  ['home', 'autopilot', 'journal', 'performance', 'freshness'].forEach(k => dispatchEvent(new CustomEvent('mc:view-registered', { detail: k })));
})();
