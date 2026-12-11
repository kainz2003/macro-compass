import test from 'node:test';
import assert from 'node:assert/strict';
import * as P from '../../docs/js/pf-core.mjs';

const close = (a, b, e = 1e-9) => assert.ok(Math.abs(a - b) <= e, `${a} != ${b}`);
const days = (n, start = '2024-01-01') => Array.from({ length: n }, (_, i) => new Date(Date.parse(start) + i * 864e5).toISOString().slice(0, 10));
// deterministic pseudo-random returns
const rng = seed => () => { seed = (seed * 1664525 + 1013904223) % 4294967296; return seed / 4294967296 - 0.5; };

test('new transaction types validate', () => {
  assert.deepEqual(P.validateTxn({ date: '2024-01-02', type: 'split', symbol: 'X', ratio: 0.1 }), []);
  assert.ok(P.validateTxn({ date: '2024-01-02', type: 'split', symbol: 'X', ratio: 1 }).length);
  assert.deepEqual(P.validateTxn({ date: '2024-01-02', type: 'fx', currency: 'CAD', amount: 1370, to_currency: 'USD', to_amount: 1000 }), []);
  assert.ok(P.validateTxn({ date: '2024-01-02', type: 'fx', currency: 'USD', amount: 1, to_currency: 'USD', to_amount: 1 }).length);
  assert.deepEqual(P.validateTxn({ date: '2024-01-02', type: 'transfer_out', symbol: 'X', quantity: 1, price: 10 }), []);
});

test('manual reverse split adjusts quantity; duplicate of a price-data split is not applied twice', () => {
  const tx = [{ id: 1, date: '2024-01-02', type: 'buy', symbol: 'X', quantity: 100, price: 1 }, { id: 2, date: '2024-03-01', type: 'split', symbol: 'X', ratio: 0.1 }];
  const L = P.ledger(tx);
  close(L.positions.X.qty, 10); close(L.positions.X.cost, 100);           // cost unchanged
  const L2 = P.ledger(tx, { splits: { X: [['2024-03-03', 0.1]] } });      // Yahoo already has it (2 days later)
  close(L2.positions.X.qty, 10);
  const L3 = P.ledger([...tx, { id: 3, date: '2024-04-01', type: 'sell', symbol: 'X', quantity: 11, price: 12 }]);
  assert.equal(L3.errors.length, 1);                                       // only 10 post-split shares
});

test('transfer out removes shares at average cost without realising; fx converts cash', () => {
  const L = P.ledger([
    { id: 1, date: '2024-01-02', type: 'deposit', amount: 2000, currency: 'CAD' },
    { id: 2, date: '2024-01-03', type: 'fx', currency: 'CAD', amount: 1370, to_currency: 'USD', to_amount: 1000, fee: 2 },
    { id: 3, date: '2024-01-04', type: 'buy', symbol: 'X', quantity: 10, price: 50, currency: 'USD' },
    { id: 4, date: '2024-02-01', type: 'transfer_out', symbol: 'X', quantity: 4, price: 60, currency: 'USD' }], { base: 'USD' });
  close(L.cash.CAD, 2000 - 1372); close(L.cash.USD, 500);
  close(L.positions.X.qty, 6); close(L.positions.X.cost, 300); close(L.positions.X.realised, 0);
  assert.equal(L.flows.at(-1).kind, 'transfer_out'); close(L.flows.at(-1).amount, -240);
});

test('capture ratios: a 2x levered copy captures ~2x on the way up and down', () => {
  const r = rng(7), d = days(400), br = { dates: d, returns: d.map(() => r() * 0.02) };
  const pr = { dates: d, returns: br.returns.map(x => 2 * x) };
  const c = P.captureRatios(pr, br);
  assert.ok(c.upside_capture > 1.8 && c.upside_capture < 2.4, c.upside_capture);
  assert.ok(c.downside_capture > 1.6 && c.downside_capture < 2.4, c.downside_capture);
  assert.ok(P.captureRatios({ dates: d.slice(0, 60), returns: pr.returns.slice(0, 60) }, br).capture_insufficient);
});

test('risk contribution shares sum to 1 and the riskier asset dominates', () => {
  const r = rng(3), d = days(300);
  const rets = { A: { dates: d, returns: d.map(() => r() * 0.04) }, B: { dates: d, returns: d.map(() => r() * 0.01) } };
  const rc = P.riskContribution({ A: 0.5, B: 0.5 }, rets);
  close(rc.rows.reduce((s, x) => s + x.share, 0), 1, 1e-9);
  assert.equal(rc.rows[0].symbol, 'A'); assert.ok(rc.rows[0].share > 0.8);
  close(rc.rows.reduce((s, x) => s + x.component, 0), rc.portfolio_vol, 1e-9);
  assert.ok(P.riskContribution({ A: 1 }, { A: { dates: d.slice(0, 10), returns: rets.A.returns.slice(0, 10) } }).insufficient);
});

test('currency split of unrealised P&L is exact', () => {
  const s = P.currencySplit({ qty: 10, cost: 1000, costBase: 1300 }, 120, 1.4);
  close(s.local, 280); close(s.currency, 100); close(s.total, 10 * 120 * 1.4 - 1300);
});

test('attribution: per-holding contributions sum to the portfolio price return when fully invested', () => {
  const d = days(5);
  const prices = { A: d.map((x, i) => [x, 100 * (1 + 0.01 * i)]), B: d.map((x, i) => [x, 50 * (1 - 0.005 * i)]) };
  const tx = [{ id: 1, date: d[0], type: 'transfer_in', symbol: 'A', quantity: 10, price: 100 }, { id: 2, date: d[0], type: 'transfer_in', symbol: 'B', quantity: 20, price: 50 }];
  const vs = P.valueSeries(tx, { prices, perPosition: true });
  const at = P.attribution(vs);
  const tw = P.twrDaily(vs);
  // daily arithmetic contributions equal daily portfolio returns exactly (no cash, no flows)
  close(at.total, tw.returns.reduce((s, x) => s + x, 0), 1e-12);
  assert.ok(at.rows.find(r => r.symbol === 'A').contribution > 0 && at.rows.find(r => r.symbol === 'B').contribution < 0);
});

test('OLS recovers known factor betas', () => {
  const r = rng(11), d = days(400);
  const f1 = d.map(() => r() * 0.02), f2 = d.map(() => r() * 0.01);
  const y = d.map((_, i) => 0.0001 + 1.2 * f1[i] - 0.5 * f2[i] + r() * 0.001);
  const fe = P.factorExposures({ dates: d, returns: y }, { market: { dates: d, returns: f1 }, rates: { dates: d, returns: f2 } });
  close(fe.exposures[0].beta, 1.2, 0.02); close(fe.exposures[1].beta, -0.5, 0.03);
  assert.ok(fe.r_squared > 0.95 && Math.abs(fe.exposures[0].t) > 50);
  assert.ok(P.factorExposures({ dates: d.slice(0, 50), returns: y.slice(0, 50) }, { market: { dates: d, returns: f1 } }).insufficient);
});

test('factor returns build long-short spreads', () => {
  const d = days(3);
  const f = P.factorReturns({ SPY: [[d[0], 100], [d[1], 101], [d[2], 102.01]], IWM: [[d[0], 50], [d[1], 51], [d[2], 51]] });
  close(f.size.returns[0], 0.02 - 0.01); close(f.market.returns[1], 0.01);
});

test('characteristics: multiples averaged as yields; market-cap and cyclical buckets', () => {
  const H = [{ symbol: 'A', value: 50 }, { symbol: 'B', value: 50 }];
  const pr = { A: { info: { trailingPE: 10, sector: 'Utilities', marketCap: 300e9, currency: 'USD' } }, B: { info: { trailingPE: 40, sector: 'Technology', marketCap: 5e9, currency: 'USD' } } };
  const c = P.characteristics(H, pr, {}, '2024-06-01');
  close(c.pe, 1 / (0.5 / 10 + 0.5 / 40));                                    // 16, not the arithmetic 25
  close(c.by_market_cap['Mega (≥200bn)'], 0.5); close(c.cyclical_defensive.Defensive, 0.5);
});

test('risk warnings cite values and respect portfolio limits', () => {
  const conc = P.concentration([{ symbol: 'A', value: 60, sector: 'TECH', country: 'USA', currency: 'USD' }, { symbol: 'B', value: 40, sector: 'TECH', country: 'CAN', currency: 'CAD' }]);
  const w = P.riskWarnings({ conc, base: 'CAD', risk: { current_drawdown: -0.2, current_drawdown_days: 30 }, recentVol: 0.4, longVol: 0.2 });
  const kinds = w.map(x => x.kind);
  for (const k of ['concentration', 'sector', 'drawdown', 'volatility']) assert.ok(kinds.includes(k), k);
  assert.equal(w[0].severity, 'high');
  const relaxed = P.riskWarnings({ conc, base: 'CAD' }, { max_position: 0.7, max_sector: 1 });
  assert.ok(!relaxed.some(x => x.kind === 'concentration' || x.kind === 'sector'));
});

test('stress test is the sum of beta x shock', () => {
  const s = P.stressTest([{ factor: 'market', beta: 1.1 }, { factor: 'rates', beta: -0.2 }, { factor: 'usd', beta: 0.3 }], { id: 'x', label: 'x', shocks: { market: -0.2, rates: 0.05 } });
  close(s.impact, 1.1 * -0.2 + -0.2 * 0.05); assert.equal(s.parts.length, 2);
});

test('CSV round-trips the new columns', () => {
  const csv = P.toCSV([{ date: '2024-01-02', type: 'fx', currency: 'CAD', amount: 137, to_currency: 'USD', to_amount: 100 }, { date: '2024-01-03', type: 'split', symbol: 'X', ratio: 0.5 }]);
  const { rows, errors } = P.parseCSV(csv);
  assert.deepEqual(errors, []); assert.equal(rows[0].to_currency, 'USD'); assert.equal(rows[1].ratio, 0.5);
});

test('calendar returns compound within periods and flag the partial one', () => {
  const dr = { dates: ['2024-01-30', '2024-01-31', '2024-02-01', '2024-04-02'], returns: [0.01, 0.02, -0.01, 0.03] };
  const c = P.calendarReturns(dr, { dates: dr.dates, returns: [0, 0, 0, 0.01] });
  close(c.monthly[0].return, 1.01 * 1.02 - 1); assert.equal(c.quarterly.length, 2); assert.equal(c.annual[0].partial, true);
  close(c.quarterly[1].benchmark, 0.01);
});

test('fundamental signals detect consensus cuts, net downgrades and misses', () => {
  const s = P.fundamentalSignals({ analyst: { eps_trend: [{ period: '0q' }, { period: '+1q' }, { period: '0y' }, { period: '+1y', current: 9, '30daysAgo': 10 }], eps_revisions: [{ upLast30days: 1, downLast30days: 5 }] },
    earnings: { earnings_dates: [{ 'Surprise(%)': null }, { 'Surprise(%)': -12 }] } });
  assert.equal(s.length, 3);
  assert.deepEqual(P.fundamentalSignals({}), []);
});
