import test from 'node:test';
import assert from 'node:assert/strict';
import { handle, parseChart } from '../../functions/api/[[route]].js';
import { makeDB } from './d1fake.mjs';

const A = { email: 'eric@example.com' }, B = { email: 'other@example.com' };
const call = async (env, user, method, path, body) => {
  const r = await handle(new Request('https://mc.example.com/api' + path, { method, body: body == null ? undefined : JSON.stringify(body), headers: { 'content-type': 'application/json' } }), env, user);
  const t = await r.text(); let j; try { j = JSON.parse(t); } catch { j = t; }
  return { status: r.status, body: j };
};
const chart = (price, t = 1733932800) => ({ chart: { result: [{ meta: { regularMarketPrice: price, chartPreviousClose: price - 1, currency: 'USD', exchangeName: 'NMS',
  regularMarketTime: t, exchangeTimezoneName: 'America/New_York', currentTradingPeriod: { regular: { start: t - 3600, end: t + 3600 } } } }] } });

test('portfolio objective and constraints are validated and stored', async () => {
  const env = { DB: makeDB() };
  assert.equal((await call(env, A, 'POST', '/portfolios', { name: 'X', constraints: { max_position: 5 } })).status, 400);
  assert.equal((await call(env, A, 'POST', '/portfolios', { name: 'X', constraints: { nonsense: 0.1 } })).status, 400);
  const p = (await call(env, A, 'POST', '/portfolios', { name: 'Core', objective: 'Long-term growth, moderate risk', constraints: { max_position: 0.1, max_sector: 0.3 } })).body.portfolio;
  assert.deepEqual(JSON.parse(p.constraints_json), { max_position: 0.1, max_sector: 0.3 });
  const u = (await call(env, A, 'PATCH', `/portfolios/${p.id}`, { constraints: { drawdown_alert: -0.2 } })).body.portfolio;
  assert.deepEqual(JSON.parse(u.constraints_json), { drawdown_alert: -0.2 }); assert.equal(u.objective, 'Long-term growth, moderate risk');
});

test('new transaction types persist through the API and the ledger check', async () => {
  const env = { DB: makeDB() };
  const p = (await call(env, A, 'POST', '/portfolios', { name: 'Core', base_currency: 'CAD' })).body.portfolio;
  const r = await call(env, A, 'POST', `/portfolios/${p.id}/transactions`, { transactions: [
    { date: '2024-01-02', type: 'deposit', amount: 2000, currency: 'CAD' },
    { date: '2024-01-03', type: 'fx', currency: 'cad', amount: 1370, to_currency: 'usd', to_amount: 1000 },
    { date: '2024-01-04', type: 'buy', symbol: 'X', quantity: 100, price: 5, currency: 'USD' },
    { date: '2024-02-01', type: 'split', symbol: 'X', ratio: 0.1 }] });
  assert.equal(r.status, 201); assert.equal(r.body.transactions[1].to_currency, 'USD'); assert.equal(r.body.transactions[3].ratio, 0.1);
  // after the 1-for-10 reverse split only 10 shares exist
  assert.equal((await call(env, A, 'POST', `/portfolios/${p.id}/transactions`, { date: '2024-03-01', type: 'transfer_out', symbol: 'X', quantity: 11, price: 60 })).status, 409);
  assert.equal((await call(env, A, 'POST', `/portfolios/${p.id}/transactions`, { date: '2024-03-01', type: 'transfer_out', symbol: 'X', quantity: 4, price: 60 })).status, 201);
});

test('instruments are owner-scoped and validated', async () => {
  const env = { DB: makeDB() };
  assert.equal((await call(env, A, 'PUT', '/instruments/PRIV1', { name: 'Private Co', manual_price: 12.5 })).status, 400);     // date required
  const ok = await call(env, A, 'PUT', '/instruments/priv1', { name: 'Private Co', security_type: 'private equity', currency: 'cad', manual_price: 12.5, manual_price_date: '2024-06-30' });
  assert.equal(ok.status, 200); assert.equal(ok.body.instrument.symbol, 'PRIV1'); assert.equal(ok.body.instrument.currency, 'CAD');
  assert.equal((await call(env, B, 'GET', '/instruments')).body.instruments.length, 0);
  assert.equal((await call(env, A, 'GET', '/instruments')).body.instruments.length, 1);
  assert.equal((await call(env, A, 'DELETE', '/instruments/PRIV1')).status, 200);
  assert.ok(env.DB._db.prepare("SELECT count(*) n FROM audit_log WHERE entity = 'instrument'").get().n >= 2);
});

test('quotes: parsed, cached for 5 minutes, stale fallback labelled, never real-time', async () => {
  let calls = 0, fail = false;
  const env = { DB: makeDB(), fetchImpl: async url => { calls++; if (fail) return new Response('no', { status: 429 }); assert.match(url, /v8\/finance\/chart\/AAPL/); return new Response(JSON.stringify(chart(200))); } };
  assert.equal((await call(env, A, 'GET', '/quotes?symbols=')).status, 400);
  assert.equal((await call(env, A, 'GET', '/quotes?symbols=bad%20sym')).status, 400);
  const q1 = (await call(env, A, 'GET', '/quotes?symbols=aapl')).body.quotes.AAPL;
  assert.equal(q1.status, 'fresh'); assert.equal(q1.price, 200); assert.match(q1.delay, /not real-time/);
  const q2 = (await call(env, A, 'GET', '/quotes?symbols=AAPL')).body.quotes.AAPL;
  assert.equal(q2.status, 'cached'); assert.equal(calls, 1);
  env.DB._db.prepare("UPDATE quote_cache SET fetched_at = '2000-01-01T00:00:00Z'").run();
  fail = true;
  const q3 = (await call(env, A, 'GET', '/quotes?symbols=AAPL,MSFT')).body.quotes;
  assert.equal(q3.AAPL.status, 'stale'); assert.equal(q3.AAPL.price, 200); assert.equal(q3.MSFT.status, 'unavailable');
  assert.equal(parseChart('X', { chart: { result: [{ meta: {} }] } }), null);
  const s = parseChart('X', chart(5, 1000), 1000 * 1000).session;
  assert.equal(s, 'open');
});
