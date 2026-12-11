import test from 'node:test';
import assert from 'node:assert/strict';
import * as P from '../../docs/js/pf-core.mjs';

function rng(seed) { let s = seed >>> 0; return () => { s = (s * 1664525 + 1013904223) >>> 0; return s / 2 ** 32; }; }
function normals(r, n) { return Array.from({ length: n }, () => Math.sqrt(-2 * Math.log(r() + 1e-12)) * Math.cos(2 * Math.PI * r())); }

test('Ledoit-Wolf shrinkage is bounded and moves the sample towards the target', () => {
  const r = rng(1), X = Array.from({ length: 60 }, () => normals(r, 20).map(z => 0.01 * z));
  const { cov, shrinkage, sample } = P.ledoitWolf(X);
  assert.ok(shrinkage > 0.2 && shrinkage <= 1);                      // few observations, many assets: heavy shrinkage
  const off = M => M.flatMap((row, i) => row.filter((_, j) => j !== i)).reduce((s, x) => s + x * x, 0);
  assert.ok(off(cov) < off(sample));                                  // spurious correlations are damped (true covariance is diagonal)
});

test('HRP equals inverse-variance weights for uncorrelated assets', () => {
  const C = [[0.04, 0, 0, 0], [0, 0.01, 0, 0], [0, 0, 0.09, 0], [0, 0, 0, 0.0025]];
  const w = P.hrp(C), iv = C.map((r, i) => 1 / r[i]), t = iv.reduce((a, b) => a + b, 0);
  w.forEach((x, i) => assert.ok(Math.abs(x - iv[i] / t) < 1e-12));
  assert.ok(Math.abs(w.reduce((a, b) => a + b, 0) - 1) < 1e-12);
});

test('expected-shortfall contributions add up to the total', () => {
  const r = rng(2), X = Array.from({ length: 500 }, () => normals(r, 3).map((z, i) => 0.01 * (i + 1) * z));
  const tr = P.tailRisk([0.5, 0.3, 0.2], X);
  assert.equal(tr.tail_days, 12);
  assert.ok(Math.abs(tr.contributions.reduce((a, b) => a + b, 0) - tr.es) < 1e-12 && tr.es >= tr.var);
});

test('the estimator walk-forward prefers shrinkage when estimation noise dominates', () => {
  const r = rng(3), N = 25;
  const X = Array.from({ length: 1300 }, () => { const m = normals(r, 1)[0]; return normals(r, N).map(z => 0.006 * m + 0.01 * z); });
  const bt = P.estimatorBacktest(X, { window: 60, hold: 21 });
  assert.ok(['ledoit_wolf', 'sample'].includes(bt.estimator) && bt.rebalances > 50);
  assert.equal(bt.estimator, 'ledoit_wolf');
  assert.ok(bt.results.min_var_shrunk.annual_turnover < bt.results.min_var_sample.annual_turnover);
  assert.ok(P.estimatorBacktest(X.slice(0, 100)).insufficient);
});
