import test from 'node:test';
import assert from 'node:assert/strict';
import * as P from '../../docs/js/pf-core.mjs';

const close = (a, b, e = 1e-9) => assert.ok(Math.abs(a - b) <= e, `${a} != ${b}`);
const days = (n, start = '2024-01-01') => Array.from({ length: n }, (_, i) => new Date(Date.parse(start) + i * 864e5).toISOString().slice(0, 10));

test('average-cost accounting: buys, partial sale, fees, dividends, cash', () => {
  const L = P.ledger([
    { id: 1, date: '2024-01-02', type: 'deposit', amount: 10000 },
    { id: 2, date: '2024-01-03', type: 'buy', symbol: 'AAA', quantity: 10, price: 100, fee: 5 },
    { id: 3, date: '2024-02-01', type: 'buy', symbol: 'AAA', quantity: 10, price: 120, fee: 5 },
    { id: 4, date: '2024-03-01', type: 'sell', symbol: 'AAA', quantity: 5, price: 150, fee: 5 },
    { id: 5, date: '2024-03-15', type: 'dividend', symbol: 'AAA', amount: 30 },
    { id: 6, date: '2024-04-01', type: 'withdrawal', amount: 1000 },
    { id: 7, date: '2024-04-02', type: 'fee', amount: 10 }]);
  const p = L.positions.AAA;
  close(p.qty, 15); close(p.cost, 2210 * 15 / 20);                      // avg cost 110.5 incl. fees
  close(p.realised, (750 - 5) - 5 * 110.5); close(p.dividends, 30);
  close(L.cash.USD, 10000 - 1005 - 1205 + 745 + 30 - 1000 - 10);
  assert.deepEqual(L.flows.map(f => f.amount), [10000, -1000]);
});

test('a sale larger than the position is reported, not applied', () => {
  const L = P.ledger([{ id: 1, date: '2024-01-02', type: 'buy', symbol: 'X', quantity: 2, price: 1 }, { id: 2, date: '2024-01-03', type: 'sell', symbol: 'X', quantity: 3, price: 1 }]);
  assert.equal(L.errors.length, 1); close(L.positions.X.qty, 2);
});

test('splits: quantities follow split-adjusted prices; post-split sale is valid', () => {
  const splits = { X: [['2024-06-01', 4]] };
  const t = [{ id: 1, date: '2024-01-02', type: 'buy', symbol: 'X', quantity: 10, price: 400 }, { id: 2, date: '2024-07-01', type: 'sell', symbol: 'X', quantity: 40, price: 110 }];
  const L = P.ledger(t, { splits });
  assert.equal(L.errors.length, 0); close(L.positions.X.qty, 0); close(L.positions.X.realised, 4400 - 4000);
  const before = P.ledger(t.slice(0, 1), { splits }); close(before.positions.X.qty, 40); close(before.positions.X.cost, 4000);
});

test('currency conversion incl. minor units (GBp)', () => {
  const fx = { CAD: [['2024-01-01', 0.75]], GBP: [['2024-01-01', 1.25]] };
  close(P.fxToBase(fx, 'USD', 'CAD', '2024-01-05'), 1 / 0.75);
  close(P.fxToBase(fx, 'GBp', 'CAD', '2024-01-05'), 0.01 * 1.25 / 0.75);
  assert.equal(P.fxToBase({}, 'EUR', 'CAD', '2024-01-05'), null);       // missing rate: null, never 1 or 0
});

test('value series, TWR unaffected by external flows, MWR', () => {
  const prices = { A: [['2024-01-01', 100], ['2024-01-02', 110], ['2024-01-03', 110], ['2024-01-04', 121]] };
  const t = [{ id: 1, date: '2024-01-01', type: 'deposit', amount: 1000 }, { id: 2, date: '2024-01-01', type: 'buy', symbol: 'A', quantity: 10, price: 100 },
             { id: 3, date: '2024-01-03', type: 'deposit', amount: 1100 }, { id: 4, date: '2024-01-03', type: 'buy', symbol: 'A', quantity: 10, price: 110 }];
  const vs = P.valueSeries(t, { prices, base: 'USD' });
  assert.deepEqual(vs.values, [1000, 1100, 2200, 2420]);
  const dr = P.twrDaily(vs);
  close(P.compound(dr.returns), 0.21);                                  // 10% then 10%: the deposit does not count as return
  close(P.xirr([{ date: '2024-01-01', amount: -1000 }, { date: '2025-01-01', amount: 1100 }]), Math.pow(1.1, 365.25 / 366) - 1, 1e-6);
  const m = P.mwr(vs); assert.ok(m.irr > 0 && m.days === 3 && m.annualisable === false);
});

test('missing prices are carried forward and flagged; no price at all leaves the value unknown', () => {
  const t = [{ id: 1, date: '2024-01-01', type: 'buy', symbol: 'A', quantity: 1, price: 10 }, { id: 2, date: '2024-01-01', type: 'deposit', amount: 10 }];
  const vs = P.valueSeries(t, { prices: { A: [['2024-01-01', 10], ['2024-01-20', 12]], B: [['2024-01-10', 1]] } });
  assert.equal(vs.values[vs.dates.indexOf('2024-01-10')], 10);
  assert.ok(vs.gaps.some(g => g.stale_days === 9));
  const vs2 = P.valueSeries([{ id: 1, date: '2024-01-01', type: 'buy', symbol: 'Z', quantity: 1, price: 10 }], { prices: {} });
  assert.equal(vs2.values[0], null);
});

test('risk metrics: insufficient data, beta 2, alpha 0, drawdown, Sharpe/Sortino/IR', () => {
  const d = days(300);
  const b = d.map((_, i) => 0.01 * Math.sin(i / 3) + 0.0003);
  const pr = { dates: d, returns: b.map(x => 2 * x) }, br = { dates: d, returns: b };
  const r = P.risk(pr, br, { rf: 0 });
  close(r.beta, 2, 1e-9); close(r.alpha, 0, 1e-9); close(r.r_squared, 1, 1e-9);
  assert.ok(r.sharpe > 0 && r.sortino > r.sharpe && r.volatility > 0 && r.information_ratio > 0);
  const short = P.risk({ dates: d.slice(0, 10), returns: b.slice(0, 10) });
  assert.ok(short.insufficient && short.sharpe === undefined);
  const D = P.drawdowns([0.1, -0.5, 0.2, 1.0], null);
  close(D.max_drawdown, -0.5); assert.equal(D.current_drawdown, 0);
  assert.equal(P.rolling(pr, br, 63).length, 300 - 63 + 1);
});

test('correlation matrix and insights', () => {
  const d = days(60), a = d.map((_, i) => Math.sin(i)), c = d.map((_, i) => Math.cos(i * 1.7));
  const cm = P.correlationMatrix({ A: { dates: d, returns: a }, B: { dates: d, returns: a.map(x => 3 * x) }, C: { dates: d, returns: c } });
  close(cm.matrix[0][1], 1, 1e-12);
  const ins = P.correlationInsights(cm, { A: 0.3, B: 0.3, C: 0.4 }, { C: 0.1 });
  assert.equal(ins.highly_correlated[0].a, 'A'); close(ins.correlated_cluster_weight, 0.6); assert.equal(ins.diversifiers[0].symbol, 'C');
});

test('concentration with ETF look-through does not double count', () => {
  const c = P.concentration([{ symbol: 'AAPL', value: 50, sector: 'TECH', country: 'USA' }, { symbol: 'SPY', value: 50, sector: 'ETF', country: 'USA' }],
                            { SPY: { holdings: [{ symbol: 'AAPL', weight: 0.07 }, { symbol: 'MSFT', weight: 0.06 }] } });
  close(c.hhi, 0.5); close(c.effective_n, 2);
  const lt = Object.fromEntries(c.look_through);
  close(lt.AAPL, 0.5 + 0.5 * 0.07); close(lt.MSFT, 0.03); close(c.look_through.reduce((s, [, w]) => s + w, 0), 1);
});

test('earnings exposure, clusters, event relevance and news ranking', () => {
  const H = [{ symbol: 'A', value: 40, country: 'USA', sector: 'TECH' }, { symbol: 'B', value: 40, country: 'USA', sector: 'FINL' }, { symbol: 'C', value: 20, country: 'JPN', sector: 'INDU' }];
  const e = P.earningsExposure(H, { A: { date: '2026-12-15' }, B: { date: '2026-12-16' }, C: { date: '2027-03-01' } }, '2026-12-10', 30);
  close(e.exposed_weight, 0.8); assert.equal(e.clusters[0].symbols.join(), 'A,B');
  const ev = P.eventRelevance([{ event: 'BoJ', countries: ['JPN'], affected_sectors: ['FINL'], importance: 3 }, { event: 'US CPI', countries: ['USA'], affected_sectors: ['*'], importance: 3 }], H);
  assert.equal(ev[0].event, 'US CPI'); close(ev[0].exposure, 0.8);
  const n = P.rankNews([{ title: 'x', related: ['C'], published: '2026-12-10T00:00:00Z' }, { title: 'y', related: ['A'], published: '2026-12-10T00:00:00Z' }, { title: 'z', related: ['Q'] }], { A: 0.4, C: 0.2 }, '2026-12-10T12:00:00Z');
  assert.deepEqual(n.map(x => x.title), ['y', 'x']);
});

test('CSV round trip and validation', () => {
  const t = [{ date: '2024-01-02', type: 'buy', symbol: 'SHOP.TO', quantity: 3, price: 99.5, fee: 1, note: 'a, "quoted"' }];
  const back = P.parseCSV(P.toCSV(t));
  assert.equal(back.errors.length, 0); assert.equal(back.rows[0].note, 'a, "quoted"'); assert.equal(back.rows[0].quantity, 3);
  const badCsv = P.parseCSV('date,type,symbol,quantity,price\n2024-13-01,buy,AAPL,1,1\n2024-01-01,opening,MSFT,2,300');
  assert.equal(badCsv.errors.length, 1); assert.equal(badCsv.rows[0].type, 'transfer_in');
});

test('period returns are null when history is shorter than the window; not annualised under a year', () => {
  const d = days(40, '2026-11-01'), r = d.map(() => 0.001);
  const pr = P.periodReturns({ dates: d, returns: r });
  assert.equal(pr['1y'], null); assert.equal(pr.annualised, null); assert.ok(pr['1m'] > 0);
});
