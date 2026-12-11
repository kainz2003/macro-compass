import test from 'node:test';
import assert from 'node:assert/strict';
import * as P from '../../docs/js/pf-core.mjs';

const close = (a, b, e = 1e-9) => assert.ok(Math.abs(a - b) <= e, `${a} != ${b}`);
const rng = seed => () => { seed = (seed * 1664525 + 1013904223) % 4294967296; return seed / 4294967296 - 0.5; };
const days = n => Array.from({ length: n }, (_, i) => new Date(Date.parse('2024-01-01') + i * 864e5).toISOString().slice(0, 10));

test('macro factors are defined with ETF legs and build from prices', () => {
  for (const k of ['inflation', 'credit', 'growth', 'oil']) assert.ok(P.FACTORS[k].legs.length >= 1);
  const d = days(3), px = s => [[d[0], 100], [d[1], 101], [d[2], 102]];
  const f = P.factorReturns({ TIP: px(), IEF: [[d[0], 100], [d[1], 100], [d[2], 100]], HYG: px(), XLY: px(), XLP: px(), 'CL=F': px() });
  close(f.inflation.returns[0], 0.01); close(f.growth.returns[0], 0); assert.ok(f.oil && f.credit);
});

test('beta covariance gives a scenario uncertainty band; macro sensitivity is plain-language', () => {
  const r = rng(5), d = days(300), m = d.map(() => r() * 0.02), rt = d.map(() => r() * 0.01), noise = () => r() * 0.01;
  const y = d.map((_, i) => 0.8 * m[i] + 0.5 * rt[i] + noise());
  const fe = P.factorExposures({ dates: d, returns: y }, { market: { dates: d, returns: m }, rates: { dates: d, returns: rt } });
  assert.equal(fe.cov.length, 2); assert.ok(fe.cov[0][0] > 0);
  close(Math.sqrt(fe.cov[0][0]), fe.exposures[0].se, 1e-12);
  const s = P.stressTest(fe.exposures, { id: 'x', label: 'x', shocks: { market: -0.2, rates: 0.05 } }, fe.cov);
  assert.ok(s.band90 > 0 && s.band90 < Math.abs(s.impact));
  const v = [-0.2, 0.05], manual = 1.645 * Math.sqrt(v.reduce((q, a, i) => q + v.reduce((t, b, j) => t + a * b * fe.cov[i][j], 0), 0));
  close(s.band90, manual, 1e-12);
  assert.equal(P.stressTest(fe.exposures, { id: 'y', label: 'y', shocks: { market: -0.2 } }).band90, null);   // no covariance: no band claimed
  const ms = P.macroSensitivity(fe);
  const rates = ms.find(x => x.factor === 'rates');
  close(rates.impact, fe.exposures[1].beta * 0.10); assert.ok(rates.significant && rates.band90 > 0);
  assert.deepEqual(P.macroSensitivity({ insufficient: 'x' }), []);
});
