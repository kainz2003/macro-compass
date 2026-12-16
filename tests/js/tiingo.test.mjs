import test from 'node:test';
import assert from 'node:assert/strict';
import { handle, tiingoSym, parseTiingo } from '../../functions/api/[[route]].js';
import { makeDB } from './d1fake.mjs';

const A = { email: 'eric@example.com' };
const call = async (env, path) => { const r = await handle(new Request('https://mc.example.com/api' + path), env, A); return { status: r.status, body: await r.json() }; };
const chart = p => ({ chart: { result: [{ meta: { regularMarketPrice: p, chartPreviousClose: p - 1, currency: 'CAD', regularMarketTime: 1765000000 } }] } });
const TQ = [{ ticker: 'aapl', timestamp: '2026-12-14T15:30:01.123456789-05:00', tngoLast: 250.1, last: 250.12, bidPrice: 250.1, askPrice: 250.14, bidSize: 100, askSize: 200, volume: 1.2e7, prevClose: 248 },
            { ticker: 'brk-b', timestamp: '2026-12-14T20:30:00Z', tngoLast: 500, bidPrice: null, askPrice: null }];

test('tiingo: one batched real-time request, labelled, cached 60 s, Yahoo fallback for non-US', async () => {
  const urls = [];
  const env = { DB: makeDB(), TIINGO_API_KEY: 'k', fetchImpl: async (url, init) => {
    urls.push(url);
    if (url.includes('api.tiingo.com')) { assert.equal(init.headers.Authorization, 'Token k'); assert.ok(!url.includes('token=')); return new Response(JSON.stringify(TQ)); }
    return new Response(JSON.stringify(chart(80)));
  } };
  const q = (await call(env, '/quotes?symbols=AAPL,BRK.B,RY.TO')).body;
  assert.equal(urls.filter(u => u.includes('tiingo')).length, 1);
  assert.match(urls.find(u => u.includes('tiingo')), /tickers=aapl,brk-b$/);
  const a = q.quotes.AAPL;
  assert.equal(a.data_type, 'real-time'); assert.equal(a.bid, 250.1); assert.equal(a.ask_size, 200);
  assert.ok(Math.abs(a.spread - 0.04) < 1e-9); assert.equal(a.market_time, '2026-12-14T20:30:01.123Z');
  assert.equal(q.quotes['BRK.B'].spread, null);                                        // bid/ask null: never invented
  assert.equal(q.quotes['RY.TO'].data_type, 'delayed'); assert.match(q.quotes['RY.TO'].source, /Yahoo/);
  await call(env, '/quotes?symbols=AAPL,BRK.B');
  assert.equal(urls.filter(u => u.includes('tiingo')).length, 1);                       // cached
  const u = (await call(env, '/tiingo/usage')).body;
  assert.equal(u.hour, '1/30'); assert.equal(u.unique_symbols_month, '2/400');
});

test('tiingo: budget cap and errors fall back to labelled delayed quotes', async () => {
  const env = { DB: makeDB(), TIINGO_API_KEY: 'k', TIINGO_MAX_HOUR: '1', fetchImpl: async url => url.includes('tiingo') ? new Response('[]') : new Response(JSON.stringify(chart(100))) };
  const q1 = (await call(env, '/quotes?symbols=MSFT')).body.quotes.MSFT;          // tiingo returned nothing for MSFT
  assert.equal(q1.data_type, 'delayed'); assert.match(q1.fallback_reason, /no Tiingo quote/);
  env.DB._db.prepare("UPDATE quote_cache SET fetched_at = '2000-01-01T00:00:00Z'").run();
  const q2 = (await call(env, '/quotes?symbols=MSFT')).body.quotes.MSFT;
  assert.match(q2.fallback_reason, /hourly cap 1/);
  const env2 = { DB: makeDB(), TIINGO_API_KEY: 'k', fetchImpl: async url => url.includes('tiingo') ? new Response('x', { status: 429 }) : new Response(JSON.stringify(chart(1))) };
  assert.match((await call(env2, '/quotes?symbols=SPY')).body.quotes.SPY.fallback_reason, /429/);
  assert.match((await call(env2, '/tiingo/usage')).body.paused_429 + '', /true/);
});

test('tiingo: no key means no Tiingo request; symbol mapping', async () => {
  let hit = 0;
  const env = { DB: makeDB(), fetchImpl: async url => { if (url.includes('tiingo')) hit++; return new Response(JSON.stringify(chart(2))); } };
  assert.equal((await call(env, '/quotes?symbols=AAPL')).body.quotes.AAPL.data_type, 'delayed');
  assert.equal(hit, 0);
  assert.equal(tiingoSym('BRK.B'), 'brk-b'); assert.equal(tiingoSym('7203.T'), null); assert.equal(tiingoSym('^GSPC'), null);
  assert.equal(parseTiingo('X', { tngoLast: null }), null);
});
