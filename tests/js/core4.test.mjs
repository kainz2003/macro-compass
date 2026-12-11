import test from 'node:test';
import assert from 'node:assert/strict';
import * as P from '../../docs/js/pf-core.mjs';

const close = (a, b, e = 1e-6) => assert.ok(Math.abs(a - b) <= e, `${a} != ${b}`);
const rng = seed => () => { seed = (seed * 1664525 + 1013904223) % 4294967296; return seed / 4294967296 - 0.5; };
const days = n => Array.from({ length: n }, (_, i) => new Date(Date.parse('2024-01-01') + i * 864e5).toISOString().slice(0, 10));
const diag = v => v.map((x, i) => v.map((_, j) => i === j ? x / 252 : 0));

test('capped simplex projection', () => {
  const w = P.capSimplex([0.9, 0.05, 0.05], 0.5);
  close(w.reduce((a, b) => a + b, 0), 1); assert.ok(Math.max(...w) <= 0.5 + 1e-9);
  assert.throws(() => P.capSimplex([1, 1], 0.4));
});

test('min variance and risk parity match closed forms for uncorrelated assets', () => {
  const C = diag([0.04, 0.16]);                                      // vols 20% and 40%
  const mv = P.optimise(C, { method: 'min_variance' });
  close(mv[0], 0.8, 1e-4);                                           // w ∝ 1/σ²: 25 : 6.25
  const rp = P.optimise(C, { method: 'risk_parity' });
  close(rp[0], 2 / 3, 1e-4);                                         // w ∝ 1/σ
  const capped = P.optimise(C, { method: 'min_variance', cap: 0.6 });
  close(capped[0], 0.6, 1e-6);
});

test('max Sharpe matches the tangency portfolio (uncorrelated, no cap)', () => {
  const C = diag([0.04, 0.09]), mu = [0.08, 0.09];
  const w = P.optimise(C, { method: 'max_sharpe', mu });
  const raw = [0.08 / 0.04, 0.09 / 0.09], s = raw[0] + raw[1];      // w ∝ Σ⁻¹ μ
  close(w[0], raw[0] / s, 2e-3);
  assert.throws(() => P.optimise(C, { method: 'max_sharpe' }));
});

test('what-if shows the effect of a trade on risk, concentration, expected return and costs', () => {
  const r = rng(9), d = days(200);
  const rets = { A: { dates: d, returns: d.map(() => r() * 0.04) }, B: { dates: d, returns: d.map(() => r() * 0.01) } };
  const w = P.whatIf({ A: 0.6, B: 0.3 }, [{ symbol: 'A', value: -20000 }, { symbol: 'B', value: 20000 }], rets, { total: 100000, expected: { A: 0.10, B: 0.05 } });
  assert.ok(w.after.vol < w.before.vol && w.after.max_weight < w.before.max_weight);
  close(w.before.expected, 0.075); close(w.after.expected, 0.065);
  close(w.transaction_cost, 40000 * 10 / 1e4 + 2);
  assert.match(P.whatIf({ A: 0.1 }, [{ symbol: 'A', value: -20000 }], rets, { total: 100000 }).error, /exceeds/);
});

test('regime resilience groups returns by phase; hedge analysis separates currency risk', () => {
  const d = days(100), dr = { dates: d, returns: d.map((_, i) => i < 50 ? 0.001 : -0.001) };
  const rr = P.regimeResilience(dr, x => x < d[50] ? 'expansion' : 'contraction');
  close(rr.expansion.annual_return, 0.252); close(rr.contraction.annual_return, -0.252);
  const pos = { X: Object.fromEntries(d.map((x, i) => [x, { value: 100, price: 100 * (1 + 0.001 * i), fx: 1 + 0.01 * Math.sin(i), qty: 1 }])) };
  const h = P.hedgeAnalysis({ dates: d, values: d.map(() => 100), positions: pos }, { foreignWeight: 0.5, carryCost: 0.02 });
  assert.ok(h.vol_unhedged > h.vol_hedged && h.hedge_cost_annual === 0.01);
});
