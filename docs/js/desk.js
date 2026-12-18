/* Owner command centre for the local IBKR paper desk. Access protects the API;
   an Approve click records one explicit human decision and never sends an order. */
(() => {
  const M = window.MC, { $, esc, money, pct, badge } = M;
  const fmtET = (t, o) => window.MCTime.fmtET(t, o);   // display in America/Toronto (EST/EDT); data stays UTC
  const n = v => typeof v === 'number' && Number.isFinite(v) ? v.toLocaleString(undefined, { maximumFractionDigits: 2 }) : '—';
  const call = async (url, init) => {
    const r = await fetch(url, { credentials: 'same-origin', ...init });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.error || `HTTP ${r.status}`);
    return j;
  };
  window.MCViews.desk = async () => {
    $('#view').innerHTML = '<h1>Command centre</h1><p class="sub">Loading the last report from the local IBKR paper desk…</p>';
    try {
      const response = await call('/api/desk/state');
      const s = response.state;
      if (!s) {
        $('#view').innerHTML = `<h1>Command centre</h1><p class="sub">${esc(response.note || 'No desk agent has published yet.')}</p><p class="small">Connect the local paper desk agent to IB Gateway. This page does not simulate an account.</p>`;
        return;
      }
      const b = s.broker || {}, a = b.account || {}, pa = b.portfolio_analysis || {};
      const proposals = s.proposals || [];
      /* actionable = proposed, passed every risk check, not expired. Every other proposed candidate is BLOCKED: listed
         separately with its reasons and never approvable (the API and the desk refuse it as well). */
      const nowMs = Date.now(), live = p => p.status === 'proposed' && Date.parse(p.expires) > nowMs;
      const pending = proposals.filter(p => live(p) && p.eligible_for_approval === true);
      const blocked = proposals.filter(p => p.status === 'proposed' && !(live(p) && p.eligible_for_approval === true));
      const held = Object.entries(b.positions || {});
      $('#view').innerHTML = `<h1>Command centre</h1><p class="sub">${esc(response.note || '')} Last report: ${esc(fmtET(response.received_at || s.generated))} · ${esc(b.source || 'broker source unknown')} · ${s.kill_switch ? badge('KILL SWITCH', 'b-bad') : s.paused ? badge('PAUSED', 'b-warn') : badge('running', 'b-ok')}</p>
        <div class="grid g4"><div class="card"><span class="small">Net liquidation</span><h2>${money(a.equity)}</h2></div><div class="card"><span class="small">Cash</span><h2>${money(a.cash)}</h2></div><div class="card"><span class="small">Buying power</span><h2>${money(a.buying_power)}</h2></div><div class="card"><span class="small">Positions / open orders</span><h2>${held.length} / ${pa.open_orders ?? b.open_orders?.length ?? 0}</h2></div></div>
        <p class="small">Portfolio risk: gross incl. open orders ${pct(pa.gross_exposure_including_open_orders, 1)} · pending notional ${money(pa.open_order_notional)} · cash ${pct(pa.cash_weight, 1)} · configured strategic instruments ${n(pa.strategic_instruments_supported)} · learning is shadow only (${n(s.learning?.evaluated)} evaluated; ${n(s.learning?.false_positives)} false positives; ${n(s.learning?.missed_opportunities)} missed opportunities). ${esc(s.learning?.caveat || '')}</p>
        <h2 class="sect">Recommendations awaiting your decision</h2><div id="desk-proposals"></div>
        <h2 class="sect">Actual IBKR positions</h2><div class="scroll"><table><thead><tr><th>Symbol</th><th class="r">Quantity</th><th class="r">Price</th><th class="r">Weight</th><th>Currency</th></tr></thead><tbody>${held.map(([sym,p]) => `<tr><td>${esc(sym)}</td><td class="r">${n(p.quantity)}</td><td class="r">${money(p.price)}</td><td class="r">${pct(p.weight, 1)}</td><td>${esc(p.currency || '')}</td></tr>`).join('') || '<tr><td colspan="5">No positions reported by the connected broker.</td></tr>'}</tbody></table></div>
        <h2 class="sect">Existing IBKR orders and recent fills</h2><div class="grid g2"><div><h3>Open orders</h3><div class="scroll"><table><thead><tr><th>Symbol</th><th>Side</th><th class="r">Quantity</th><th class="r">Limit</th><th>Status</th></tr></thead><tbody>${(b.open_orders || []).map(o => `<tr><td>${esc(o.symbol)}</td><td>${esc(o.side)}</td><td class="r">${n(o.quantity)}</td><td class="r">${money(o.limit_price)}</td><td>${esc(o.status || '')}</td></tr>`).join('') || '<tr><td colspan="5">No open orders.</td></tr>'}</tbody></table></div></div><div><h3>Recent fills</h3><div class="scroll"><table><thead><tr><th>Symbol</th><th>Side</th><th class="r">Quantity</th><th class="r">Price</th><th>Time</th></tr></thead><tbody>${(b.fills || []).slice(-20).reverse().map(f => `<tr><td>${esc(f.symbol)}</td><td>${esc(f.side)}</td><td class="r">${n(f.quantity)}</td><td class="r">${money(f.price)}</td><td>${esc(f.time || '')}</td></tr>`).join('') || '<tr><td colspan="5">No fills reported.</td></tr>'}</tbody></table></div></div></div>
        <h2 class="sect">System health</h2><p class="small">Broker sync ${esc(fmtET(s.health?.last_broker_sync))} · proposal run ${esc(s.health?.last_proposal_run ? fmtET(s.health.last_proposal_run) : 'none')} · intelligence ${esc(s.health?.last_intelligence ? fmtET(s.health.last_intelligence) : 'none')} · journal ${s.journal_ok ? badge('verified', 'b-ok') : badge('not verified', 'b-bad')} · daily orders ${n(s.limits?.max_trades_per_day)} max · ten-minute loop is run on the Gateway machine.</p><p id="desk-msg" class="small"></p>`;
      const host = $('#desk-proposals');
      const blockedHtml = blocked.length ? `<details${pending.length ? '' : ' open'} id="desk-blocked"><summary class="small"><b>${blocked.length} blocked candidate${blocked.length > 1 ? 's' : ''}</b> (diagnostic only: failed an eligibility check or expired; cannot be approved)</summary>
        <div class="scroll"><table><thead><tr><th>Candidate</th><th>Source</th><th>Rejection reasons</th></tr></thead><tbody>${blocked.map(p => {
          const reasons = [...(Date.parse(p.expires) <= nowMs ? [`expired ${fmtET(p.expires)}`] : []), ...(p.eligible_for_approval === true ? [] : (p.risk_checks || ['no eligibility result']))];
          return `<tr class="click"><td colspan="3"><details><summary><b>${esc(p.action)} ${esc(p.symbol)}</b> <span class="small">${esc(p.side)} ${n(p.quantity)} · ${esc(p.origin || 'selection')}</span></summary><div class="small desk-detail"><b>Diagnostic only — cannot be approved.</b><br>Rejection: ${esc(reasons.join('; '))}<br>Expected return: ${pct(p.expected_return, 1)} · cost: ${pct(p.est_cost_pct, 2)} · expiry: ${esc(fmtET(p.expires))}<br>Current weight: ${pct(p.weight_now, 2)} · target: ${pct(p.weight_target, 2)} · quantity: ${n(p.quantity)}<br>Liquidity: ${esc(p.liquidity || p.avg_daily_traded_value || 'unknown')} · portfolio impact: ${esc(p.portfolio_impact || 'not reported')}<br>Rationale: ${esc(p.rationale || 'not reported')}</div></details></td></tr>`;
        }).join('')}</tbody></table></div></details>` : '';
      if (!pending.length) host.innerHTML = '<p class="small">No actionable recommendations. The desk may record NO ACTION.</p>' + blockedHtml;
      else host.innerHTML = pending.map(p => `<article class="card" style="margin:.7rem 0"><h3>${esc(p.side)} ${n(p.quantity)} ${esc(p.symbol)} · ${esc(p.action)}</h3><p>${esc(p.rationale || '')}</p><p class="small">Current ${pct(p.weight_now, 2)} → target ${pct(p.weight_target, 2)} · limit ${money(p.limit_price)} · score ${n(p.evidence?.score)} · expected return ${pct(p.expected_return, 1)} · expires ${esc(fmtET(p.expires))}</p><p class="small">Risks: ${esc((p.risks || []).join('; ') || 'none recorded')} · checks: ${esc((p.risk_checks || []).join('; '))}</p><button class="btn" data-decision="approve" data-id="${esc(p.id)}">Approve this order</button> <button class="btn ghost" data-decision="reject" data-id="${esc(p.id)}">Reject</button></article>`).join('') + blockedHtml;
      host.querySelectorAll('[data-decision]').forEach(button => button.addEventListener('click', async () => {
        const verb = button.dataset.decision;
        if (verb === 'approve' && !confirm(`Approve ${button.closest('.card').querySelector('h3').textContent}? The local desk will still recheck price, account limits and buying power before any paper order.`)) return;
        button.disabled = true;
        try {
          await call(`/api/desk/proposals/${encodeURIComponent(button.dataset.id)}/decision`, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ decision: verb, note: 'Owner decision from Command centre' }) });
          $('#desk-msg').textContent = `${verb === 'approve' ? 'Approval' : 'Rejection'} queued. The local desk will collect it and revalidate; no order is sent by this page.`;
          await window.MCViews.desk();
        } catch (e) { button.disabled = false; $('#desk-msg').textContent = `Decision was not recorded: ${e.message}`; }
      }));
    } catch (e) {
      $('#view').innerHTML = `<h1>Command centre</h1><div class="warnbox">Could not load the owner desk report: ${esc(e.message)}. Sign in through the configured Access policy and check that the desk agent has published.</div>`;
    }
  };
})();
