/* Shared, data-driven contextual explanations. Views register facts by id and render one common panel. */
(() => {
  const facts = new Map();
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const panel = () => document.getElementById('explain-panel');
  const close = () => { const p = panel(); if (p) p.hidden = true; };
  const open = id => {
    const d = facts.get(id); if (!d) return;
    let p = panel();
    if (!p) { p = document.createElement('aside'); p.id = 'explain-panel'; p.className = 'explain-panel'; p.hidden = true; document.body.appendChild(p); }
    p.innerHTML = `<div class="explain-head"><div><span class="eyebrow">Explain this</span><h2>${esc(d.title || 'Metric')}</h2></div><button class="explain-close" type="button" aria-label="Close explanation">×</button></div><dl><dt>What does this mean?</dt><dd>${esc(d.meaning)}</dd><dt>Why does it matter?</dt><dd>${esc(d.matters)}</dd><dt>What drives it?</dt><dd>${esc(d.drivers)}</dd><dt>What could invalidate it?</dt><dd>${esc(d.invalidate)}</dd></dl>${d.governance ? `<a class="explain-governance" href="#/validation?topic=${encodeURIComponent(d.governance)}">How it was calculated · Governance</a>` : ''}`;
    p.hidden = false; p.querySelector('.explain-close').onclick = close;
  };
  document.addEventListener('click', e => { const b = e.target.closest('[data-explain]'); if (b) { e.preventDefault(); open(b.dataset.explain); } else if (e.target === panel()) close(); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape') close(); });
  window.MCExplain = { define: (id, data) => facts.set(id, data), button: id => `<button class="explain-button" type="button" data-explain="${esc(id)}" aria-label="Explain this">i</button>`, open, close };
  facts.set('macro.composite', { title: 'Composite macro score', meaning: 'A production score combining covered economy indicators into a comparable strength measure.', matters: 'It compares regimes consistently; it is not a forecast or trade instruction.', drivers: 'Growth, inflation, labour, leading indicators and market inputs available for the economy.', invalidate: 'Missing or revised source data, regime changes, or an economy falling outside model coverage.', governance: 'macro.composite' });
  const add = (id, title, meaning, matters, drivers, invalidate, governance) => facts.set(id, { title, meaning, matters, drivers, invalidate, governance });
  add('macro.regime','Economic regime','The current growth and inflation phase assigned by the production macro model.','Regime context helps frame cross-asset and country comparisons.','Growth, inflation, labour and leading-indicator observations available at the published vintage.','Revisions, missing indicators or a transition between phases.','macro.regime');
  add('valuation.fair_value','Fair value','The model’s estimate of value from the security’s available fundamentals and valuation inputs.','Price relative to fair value frames valuation risk; it is not a guarantee of future price.','Filed financials, market data, peer context and the documented valuation formula.','New filings, currency issues, stale prices or assumptions outside observed ranges.','valuation');
  add('returns.scenario','Expected-return scenario','An assumption-driven bull, base or bear outcome over a stated horizon.','It shows how conclusions depend on explicit assumptions rather than implying a calibrated probability.','Future price, dividends, costs, horizon and scenario assumptions in the published artifact.','Assumption changes, missing data or events outside the scenario.','expected-returns');
  add('ranking.factor','Factor ranking','A peer-relative research score or factor contribution for the selected universe.','It supports research comparison and does not authorize trades by itself.','The factor definition, coverage, peer set and frozen model version.','Coverage changes, data anomalies or out-of-sample deterioration.','ranking');
  add('portfolio.risk','Portfolio risk','A measured exposure, concentration or risk contribution for the selected portfolio snapshot.','It identifies where portfolio outcomes may be concentrated.','Holdings, weights, prices, correlations and configured risk methodology.','Stale holdings, missing prices or correlation instability.','portfolio-risk');
  add('news.sentiment','News sentiment','A source-labelled summary of available news tone; unavailable sentiment is not inferred.','It provides context for research review, not a standalone signal.','Only the published news source fields and documented classifier, when present.','Sparse coverage, source bias or ambiguous language.','news-methodology');
  const routeFacts = { overview:'macro.composite', country:'macro.regime', stock:'valuation.fair_value', security:'valuation.fair_value', equity:'returns.scenario', scenarios:'returns.scenario', scanner:'ranking.factor', rranking:'ranking.factor', portfolio:'portfolio.risk', autopilot:'portfolio.risk', performance:'portfolio.risk', news:'news.sentiment', earnings:'ranking.factor' };
  const decorate = () => { const sec = (location.hash.replace(/^#\/?/,'').split(/[/?]/)[0] || 'home'); const id = routeFacts[sec]; const h = document.querySelector('#view h1'); if (id && h && !h.querySelector('[data-explain]')) h.insertAdjacentHTML('beforeend', button(id)); };
  new MutationObserver(decorate).observe(document.getElementById('view') || document.body, { childList:true, subtree:true });
})();
