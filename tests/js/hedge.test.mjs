// Protection comparison (pf-core.hedgeCandidates) and the IBKR read-only portfolio construction.
import test from 'node:test';
import assert from 'node:assert/strict';
import * as P from '../../docs/js/pf-core.mjs';

const base = { cashWeight: 0.05, spot: 600, vix: 18, nav: 1_000_000, downBetas: { IEF: -0.2, TLT: -0.4, GLD: 0.05 } };

test('no hedge when a 20% fall stays within the limit', () => {
  const X = P.hedgeCandidates({ ...base, beta: 0.6, maxLoss: 0.15 });
  assert.match(X.recommendation, /^No hedge needed/);
  assert.ok(Math.abs(X.shock_loss[-0.2] + 0.12) < 1e-12);
});

test('candidates are defined-risk, ranked by expected cost, claims checked net of costs', () => {
  const X = P.hedgeCandidates({ ...base, beta: 1.3, heldSpyWeight: 0.3, sector: { name: 'TECH', etf: 'XLK', weight: 0.4, price: 250 } });
  const names = X.hedges.map(h => h.name).join(' | ');
  assert.match(names, /Trim/); assert.match(names, /SPY put, 90%/); assert.match(names, /put spread 95\/80/); assert.match(names, /Collar on held SPY/);
  assert.doesNotMatch(names.toLowerCase(), /naked|short put|ratio|straddle|strangle/);
  for (let i = 1; i < X.hedges.length; i++) assert.ok(X.hedges[i].expected_cost >= X.hedges[i - 1].expected_cost);
  for (const h of X.hedges) {
    assert.ok(h.max_loss && h.assignment && h.price_basis, h.name);
    assert.equal(h.meets_limit, -h.residual[-0.2] <= 0.15 + 1e-12, h.name);                       // the claim always matches the NET loss
    if (h.kind === 'option') assert.match(h.price_basis, /estimate/);
  }
  const put = X.hedges.find(h => /SPY put, 90%/.test(h.name)), n = +put.name.match(/(\d+) contract/)[1], cover = n * 600 * 100 / 1e6;
  assert.ok(Math.abs(put.residual[-0.35] - (X.shock_loss[-0.35] + cover * (0.9 - 0.65) - put.paid)) < 1e-12);   // net of everything paid
  assert.ok(put.paid > P.bsPut(600, 540, 63 / 252, 0.22) * n * 100 / 1e6);                          // premium plus spread and commission
  assert.match(X.recommendation, /^(Hedge candidate|No single)/);
});

test('collar only when SPY is held; option pricing sane', () => {
  assert.ok(!P.hedgeCandidates({ ...base, beta: 1.3 }).hedges.some(h => /Collar/.test(h.name)));
  const p90 = P.bsPut(100, 90, 0.25, 0.2), p95 = P.bsPut(100, 95, 0.25, 0.2);
  assert.ok(p90 > 0 && p90 < p95 && p95 < 5);
  assert.ok(Math.abs(P.bsCall(100, 100, 1, 0.2, 0) - P.bsPut(100, 100, 1, 0.2, 0)) < 1e-9);       // put-call parity at r = 0
});

test('down-market beta picks up a planted relation', () => {
  const m = Array.from({ length: 500 }, (_, i) => Math.sin(i * 1.7) * 0.02), a = m.map(x => -0.5 * x);
  assert.ok(Math.abs(P.downMarketBeta(m, a) + 0.5) < 1e-9);
});

test('a hedge that meets the limit only before costs is not claimed', () => {
  // beta chosen so a 20% fall loses 15.05%: the trim is sized on the net loss; a tiny put must not be called sufficient
  const X = P.hedgeCandidates({ ...base, beta: 0.7525, maxLoss: 0.15 });
  for (const h of X.hedges) if (h.meets_limit) assert.ok(-h.residual[-0.2] <= 0.15 + 1e-12);
  const best = X.hedges.find(h => h.meets_limit);
  if (best) assert.ok(X.recommendation.includes(best.name)); else assert.match(X.recommendation, /^No single/);
});

const bars = (n, p0, step = 0) => Array.from({ length: n }, (_, i) => [new Date(Date.UTC(2024, 0, 1) + i * 864e5).toISOString().slice(0, 10), p0 + i * step]);

test('broker snapshot: every position kept, shorts signed, missing price and FX flagged, base-currency conversion', () => {
  const px = { LONG: bars(300, 100, 0.1), SHRT: bars(300, 50, 0.05), EUR1: bars(300, 20) };
  const today = px.LONG.at(-1)[0];
  const fx = { CAD: px.LONG.map(([d]) => [d, 0.75]), EUR: px.LONG.map(([d]) => [d, 1.10]) };    // CAD→USD 0.75, EUR→USD 1.10
  const snap = { at: today + 'T21:00:00Z', source: 'IBKR (paper)', account: { currency: 'CAD', cash: 10000, equity: 999999 },
    positions: { LONG: { quantity: 10, avg_cost: 90, currency: 'USD', price: 130 }, SHRT: { quantity: -20, avg_cost: 60, currency: 'USD' },
                 EUR1: { quantity: 5, avg_cost: 18, currency: 'EUR' }, NOPX: { quantity: 3, avg_cost: 5, currency: 'USD' }, NOFX: { quantity: 2, avg_cost: 7, currency: 'JPY', price: 900 } } };
  const X = P.accountFromSnapshot(snap, { prices: px, fx, today, now: today + 'T22:00:00Z' });
  assert.equal(X.holdings.length, 5);                                                              // nothing silently omitted
  const h = Object.fromEntries(X.holdings.map(x => [x.symbol, x]));
  assert.ok(Math.abs(h.LONG.value - 10 * 130 / 0.75) < 1e-6 && h.LONG.price_source.startsWith('IBKR'));   // broker mark, USD→CAD
  assert.equal(h.SHRT.side, 'short'); assert.ok(h.SHRT.value < 0 && h.SHRT.costBase < 0);
  assert.ok(Math.abs(h.SHRT.value - (-20 * px.SHRT.at(-1)[1] / 0.75)) < 1e-6 && /stored close/.test(h.SHRT.price_source));
  assert.ok(Math.abs(h.EUR1.value - 5 * 20 * 1.10 / 0.75) < 1e-6);                                // EUR→CAD through USD
  assert.equal(h.NOPX.value, null); assert.match(h.NOPX.valuation_status, /no price/);
  assert.equal(h.NOFX.value, null); assert.match(h.NOFX.valuation_status, /no JPY\/CAD FX/);
  assert.ok(Math.abs(X.total - (h.LONG.value + h.SHRT.value + h.EUR1.value + 10000)) < 1e-6);     // unvalued excluded from value, listed in issues
  const iss = X.issues.map(i => i.symbol + ': ' + i.issue).join(' | ');
  assert.match(iss, /NOPX/); assert.match(iss, /NOFX/); assert.match(iss, /net liquidation/);
  assert.ok(X.dr.returns.length > 200 && X.vs.hypothetical && X.coverage > 0.99);
  assert.equal(X.sync.stale, false);
  assert.equal(P.accountFromSnapshot(snap, { prices: px, fx, today, now: '2030-01-01T00:00:00Z' }).sync.stale, true);
});

test('short-only history moves against the price', () => {
  const px = { S: bars(300, 100, 1) };
  const X = P.accountFromSnapshot({ at: px.S.at(-1)[0] + 'T21:00:00Z', account: { currency: 'USD', cash: 100000 }, positions: { S: { quantity: -100, avg_cost: 100, currency: 'USD' } } }, { prices: px, today: px.S.at(-1)[0] });
  assert.ok(X.dr.returns.every(r => r < 0));                                                       // rising price, short position: every day loses
});

test('broker account limits come from the approval desk', () => {
  const L = P.limitsFromDesk({ max_position: 0.10, max_sector: 0.30, max_currency_non_base: 0.50, max_drawdown: 0.15 });
  assert.equal(L.max_position, 0.10); assert.equal(L.max_sector, 0.30); assert.equal(L.max_foreign_currency, 0.50); assert.equal(L.drawdown_alert, -0.15);
  assert.match(P.limitsFromDesk(null).source, /defaults/);
});

test('short-heavy concentration: gross-based signed weights, net buckets, unvalued listed', () => {
  const C = P.concentration([{ symbol: 'L1', value: 100, sector: 'TECH' }, { symbol: 'S1', value: -300, sector: 'TECH' }, { symbol: 'L2', value: 100, sector: 'ENRG' }, { symbol: 'U', value: null, sector: 'TECH' }]);
  assert.equal(C.gross, 500); assert.equal(C.total, -100);
  assert.equal(C.largest, 0.6); assert.equal(C.weights[0].symbol, 'S1');
  assert.ok(Math.abs(C.short_share - 0.6) < 1e-12 && Math.abs(C.by_sector.TECH + 0.4) < 1e-12);       // net TECH: (100 − 300) / 500
  assert.deepEqual(C.unvalued, ['U']);
  const L = P.concentration([{ symbol: 'A', value: 60 }, { symbol: 'B', value: 40 }]);                // long-only unchanged
  assert.equal(L.largest, 0.6); assert.equal(L.short_share, 0);
});

test('short-heavy correlation and risk contribution: an offsetting short is a hedge, not concentration', () => {
  const n = 300, m = Array.from({ length: n }, (_, i) => Math.sin(i * 0.7) * 0.01 + Math.cos(i * 1.3) * 0.004);
  const mk = (f) => ({ dates: m.map((_, i) => 'd' + String(i).padStart(4, '0')), returns: m.map(f) });
  const rets = { A: mk((x, i) => x + Math.sin(i * 2.9) * 0.001), B: mk((x, i) => x + Math.cos(i * 3.1) * 0.001) };
  const RC = P.riskContribution({ A: 0.5, B: -0.45 }, rets, { minObs: 50 });
  assert.ok(Math.abs(RC.rows.reduce((s, r) => s + r.share, 0) - 1) < 1e-9);
  assert.ok(RC.rows.find(r => r.symbol === 'B').share < 0);                                                 // the short reduces risk
  const RL = P.riskContribution({ A: 0.5, B: 0.45 }, rets, { minObs: 50 });
  assert.ok(RC.portfolio_vol < RL.portfolio_vol / 5);
  const cm = { symbols: ['A', 'B'], matrix: [[1, 0.98], [0.98, 1]] };
  const I = P.correlationInsights(cm, { A: 0.5, B: -0.45 });
  assert.equal(I.highly_correlated.length, 0); assert.equal(I.offsetting_pairs.length, 1); assert.equal(I.correlated_cluster_weight, 0);
  assert.equal(P.correlationInsights(cm, { A: 0.5, B: 0.45 }).highly_correlated.length, 1);
});

test('hedge sensitivity: ranges widen with costs and volatility; robust only if every scenario passes', () => {
  const S = P.hedgeSensitivity({ ...base, beta: 1.3 });
  assert.equal(S.scenarios, 18);
  for (const r of S.rows) { assert.ok(r.loss_min <= r.loss_max && r.cost_min <= r.cost_max); assert.equal(r.robust, r.meets_in === 18); }
  const put = S.rows.find(r => /SPY put, 90%/.test(r.name));
  assert.ok(put.cost_max > put.cost_min);
  const X = P.hedgeCandidates({ ...base, beta: 1.3, assumptions: { vol_shift: 0.10 } }), Y = P.hedgeCandidates({ ...base, beta: 1.3 });
  const px = h => h.hedges.find(x => /SPY put, 90%/.test(x.name)).paid;
  assert.ok(px(X) > px(Y));
});

test('proposal impact: weights, sector, currency, risk, headroom and liquidity from one calculation', () => {
  const px = { AAA: bars(300, 100, 0.2), BBB: bars(300, 50, -0.03), CCC: bars(300, 80, 0.1) };
  const today = px.AAA.at(-1)[0];
  const acct = P.accountFromSnapshot({ at: today + 'T21:00:00Z', account: { currency: 'USD', cash: 50000, equity: 100000 },
    positions: { AAA: { quantity: 100, avg_cost: 90, currency: 'USD', price: px.AAA.at(-1)[1] }, BBB: { quantity: -200, avg_cost: 60, currency: 'USD', price: px.BBB.at(-1)[1] } } }, { prices: px, today });
  const noisy = s => ({ dates: px[s].slice(1).map(b => b[0]), returns: px[s].slice(1).map((b, i) => b[1] / px[s][i][1] - 1 + Math.sin(i * (s.charCodeAt(0) - 60)) * 0.01) });
  const rets = { AAA: noisy('AAA'), BBB: noisy('BBB'), CCC: noisy('CCC') };
  const I = P.proposalImpact(acct, { symbol: 'CCC', side: 'BUY', quantity: 50, reference_price: px.CCC.at(-1)[1], expected_return: 0.10 },
    { rets, sectorOf: { AAA: 'TECH', BBB: 'TECH', CCC: 'TECH' }, currencyOf: { CCC: 'USD' }, limits: { max_position: 0.10, max_sector: 0.30, max_currency_non_base: 0.5, max_gross_exposure: 1.0 }, advValue: 5e6 });
  const tv = 50 * px.CCC.at(-1)[1];
  assert.equal(I.weight[0], 0); assert.ok(Math.abs(I.weight[1] - tv / (acct.total - tv * 0.002)) < 1e-9);
  assert.ok(Math.abs(I.est_cost - tv * 0.002) < 1e-9);
  assert.ok(I.sector.weight[1] > I.sector.weight[0] && I.gross[1] > I.gross[0]);
  assert.ok(isFinite(I.vol[0]) && isFinite(I.vol[1]) && I.marginal_share !== null);
  assert.ok(Math.abs(I.headroom.position - (0.10 - I.weight[1])) < 1e-12);
  assert.ok(Math.abs(I.liquidity.share_of_adv - tv / 5e6) < 1e-12);
  assert.ok(Math.abs(I.expected.return_contribution - I.weight[1] * 0.10) < 1e-12);
  const J = P.proposalImpact(acct, { symbol: 'NEW', side: 'BUY', quantity: 1, reference_price: 10 }, { rets });
  assert.match(J.risk_note, /NEW/); assert.equal(J.expected, null);                                 // missing data is stated, not filled
});

test('current vs proposed: proposals change weights, costs and risk consistently', () => {
  const px = { AAA: bars(300, 100, 0.2), BBB: bars(300, 50, -0.03), SPY: bars(300, 400, 0.5) };
  const today = px.AAA.at(-1)[0];
  const acct = P.accountFromSnapshot({ at: today + 'T21:00:00Z', account: { currency: 'USD', cash: 50000 },
    positions: { AAA: { quantity: 100, avg_cost: 90, currency: 'USD', price: px.AAA.at(-1)[1] } } }, { prices: px, today });
  const noisy = (s, f) => ({ dates: px[s].slice(1).map(b => b[0]), returns: px[s].slice(1).map((b, i) => b[1] / px[s][i][1] - 1 + Math.sin(i * f) * 0.01) });
  const rets = { AAA: noisy('AAA', 1.1), BBB: noisy('BBB', 2.3) };
  const C = P.portfolioCompare(acct, [{ id: 'P1', symbol: 'BBB', side: 'BUY', quantity: 100, reference_price: px.BBB.at(-1)[1] }],
    { rets, bench: noisy('SPY', 0.7), sectorOf: { AAA: 'TECH', BBB: 'ENRG' }, forecast: { AAA: 0.08 } });
  const tv = 100 * px.BBB.at(-1)[1];
  assert.ok(Math.abs(C.est_cost - tv * 0.002) < 1e-9);
  assert.equal(C.current.sector.ENRG, undefined); assert.ok(C.proposed.sector.ENRG > 0);
  assert.ok(C.proposed.gross > C.current.gross && C.proposed.effective_positions > C.current.effective_positions);
  assert.ok(isFinite(C.current.vol) && isFinite(C.proposed.es95_1d) && isFinite(C.proposed.avg_corr));
  assert.ok(C.current.forecast_coverage === 1 && C.proposed.forecast_coverage < 1);                  // BBB has no forecast: coverage drops, not filled
  assert.ok(C.modelled);
});
