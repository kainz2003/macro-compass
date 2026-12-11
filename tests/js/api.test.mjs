import test from 'node:test';
import assert from 'node:assert/strict';
import { handle } from '../../functions/api/[[route]].js';
import { verifyAccessJwt, identify, resetKeyCache } from '../../functions/lib/auth.js';
import { onRequest as middleware } from '../../functions/_middleware.js';
import { makeDB } from './d1fake.mjs';

const A = { email: 'eric@example.com' }, B = { email: 'other@example.com' };
const call = async (env, user, method, path, body, ctype = 'application/json') => {
  const r = await handle(new Request('https://mc.example.com/api' + path, { method, body: body == null ? undefined : (typeof body === 'string' ? body : JSON.stringify(body)), headers: { 'content-type': ctype } }), env, user);
  const txt = await r.text(); let j; try { j = JSON.parse(txt); } catch { j = txt; }
  return { status: r.status, body: j };
};

test('portfolio CRUD, transactions, ledger checks, CSV, audit, owner isolation', async () => {
  const env = { DB: makeDB() };
  const p = (await call(env, A, 'POST', '/portfolios', { name: 'Growth', base_currency: 'CAD' })).body.portfolio;
  assert.equal(p.owner, A.email);
  assert.equal((await call(env, B, 'GET', `/portfolios/${p.id}/transactions`)).status, 404);           // other user: invisible
  assert.equal((await call(env, B, 'GET', '/portfolios')).body.portfolios.length, 0);
  assert.equal((await call(env, A, 'POST', `/portfolios/${p.id}/transactions`, { date: '2024-01-02', type: 'buy', symbol: 'aapl', quantity: 0, price: 1 })).status, 400);
  const ok = await call(env, A, 'POST', `/portfolios/${p.id}/transactions`, { transactions: [
    { date: '2024-01-01', type: 'deposit', amount: 5000, currency: 'USD' }, { date: '2024-01-02', type: 'buy', symbol: 'aapl', quantity: 10, price: 190, fee: 1 }] });
  assert.equal(ok.status, 201); assert.equal(ok.body.transactions[1].symbol, 'AAPL');
  assert.equal((await call(env, A, 'POST', `/portfolios/${p.id}/transactions`, { date: '2024-02-01', type: 'sell', symbol: 'AAPL', quantity: 11, price: 200 })).status, 409);
  const sell = await call(env, A, 'POST', `/portfolios/${p.id}/transactions`, { date: '2024-02-01', type: 'sell', symbol: 'AAPL', quantity: 4, price: 200 });
  assert.equal(sell.status, 201);
  const buyId = ok.body.transactions[1].id;
  assert.equal((await call(env, A, 'DELETE', `/transactions/${buyId}`)).status, 409);                  // would orphan the sale
  assert.equal((await call(env, A, 'PATCH', `/transactions/${buyId}`, { quantity: 3 })).status, 409);
  assert.equal((await call(env, A, 'PATCH', `/transactions/${buyId}`, { quantity: 12 })).status, 200);
  assert.equal((await call(env, B, 'DELETE', `/transactions/${buyId}`)).status, 404);
  const csv = (await call(env, A, 'GET', `/portfolios/${p.id}/export`)).body;
  assert.match(csv, /^date,type,symbol/); assert.match(csv, /AAPL,12,190/);
  const imp = await call(env, A, 'POST', `/portfolios/${p.id}/import`, 'date,type,symbol,quantity,price\n2023-06-01,opening,MSFT,5,300', 'text/csv');
  assert.equal(imp.status, 201); assert.equal(imp.body.transactions[0].type, 'transfer_in');
  assert.equal((await call(env, A, 'POST', `/portfolios/${p.id}/import`, 'date,type\nbad,buy', 'text/csv')).status, 400);
  const audit = env.DB._db.prepare('SELECT action, entity FROM audit_log').all();
  assert.ok(audit.length >= 6 && audit.some(a => a.action === 'update' && a.entity === 'transaction'));
  assert.equal((await call(env, A, 'DELETE', `/portfolios/${p.id}`)).status, 200);
  assert.ok(env.DB._db.prepare("SELECT before_json FROM audit_log WHERE entity='portfolio' AND action='delete'").get().before_json.includes('MSFT'));
});

test('post-split sale validates with split data from the deployed price files', async () => {
  const assets = { fetch: async req => new URL(req.url).pathname === '/market/prices/NVDA.json'
    ? new Response(JSON.stringify({ splits: [['2024-06-10', 10]] })) : new Response('nf', { status: 404 }) };
  const env = { DB: makeDB(), ASSETS: assets };
  const p = (await call(env, A, 'POST', '/portfolios', { name: 'S' })).body.portfolio;
  await call(env, A, 'POST', `/portfolios/${p.id}/transactions`, { date: '2024-01-02', type: 'buy', symbol: 'NVDA', quantity: 10, price: 500 });
  assert.equal((await call(env, A, 'POST', `/portfolios/${p.id}/transactions`, { date: '2024-07-01', type: 'sell', symbol: 'NVDA', quantity: 100, price: 120 })).status, 201);
});

test('service token reads held symbols only', async () => {
  const env = { DB: makeDB(), MARKET_SERVICE_CLIENT_ID: 'svc.access' };
  const p = (await call(env, A, 'POST', '/portfolios', { name: 'X' })).body.portfolio;
  await call(env, A, 'POST', `/portfolios/${p.id}/transactions`, { date: '2024-01-02', type: 'transfer_in', symbol: 'SHOP.TO', quantity: 1, price: 1 });
  assert.deepEqual((await call(env, { service: true, client: 'svc.access' }, 'GET', '/symbols')).body, { symbols: ['SHOP.TO'] });
  assert.equal((await call(env, { service: true, client: 'other' }, 'GET', '/symbols')).status, 403);
  assert.equal((await call(env, { service: true, client: 'svc.access' }, 'GET', '/portfolios')).status, 403);
  assert.equal((await call(env, A, 'POST', '/refresh')).status, 501);
});

/* ---- Access JWT */
const b64u = b => Buffer.from(b).toString('base64url');
async function keyPair() {
  const k = await crypto.subtle.generateKey({ name: 'RSASSA-PKCS1-v1_5', modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: 'SHA-256' }, true, ['sign', 'verify']);
  const jwk = await crypto.subtle.exportKey('jwk', k.publicKey);
  return { k, jwks: { keys: [{ kid: 'k1', kty: 'RSA', n: jwk.n, e: jwk.e, alg: 'RS256' }] } };
}
async function sign(k, payload, kid = 'k1') {
  const h = b64u(JSON.stringify({ alg: 'RS256', kid })), p = b64u(JSON.stringify(payload));
  const s = await crypto.subtle.sign('RSASSA-PKCS1-v1_5', k.privateKey, new TextEncoder().encode(h + '.' + p));
  return `${h}.${p}.${b64u(new Uint8Array(s))}`;
}
const TEAM = 'https://team.cloudflareaccess.com', AUD = 'aud-123';

test('Access JWT: valid accepted; wrong audience, expired, bad signature, unknown key rejected', async () => {
  resetKeyCache();
  const { k, jwks } = await keyPair(), f = async () => new Response(JSON.stringify(jwks));
  const now = Date.now(), base = { aud: [AUD], iss: TEAM, exp: Math.floor(now / 1000) + 600, email: 'Eric@Example.com' };
  const ok = await verifyAccessJwt(await sign(k, base), { teamDomain: TEAM, aud: AUD, fetchImpl: f, now });
  assert.equal(ok.email, 'Eric@Example.com');
  for (const [tok, msg] of [[await sign(k, { ...base, aud: ['x'] }), /audience/], [await sign(k, { ...base, exp: 1 }), /expired/],
                            [await sign(k, base, 'nope'), /unknown signing key/], [(await sign(k, base)).slice(0, -6) + 'AAAAAA', /signature/],
                            [await sign(k, { ...base, iss: 'https://evil.example' }), /issuer/]])
    await assert.rejects(verifyAccessJwt(tok, { teamDomain: TEAM, aud: AUD, fetchImpl: f, now }), msg);
  await assert.rejects(verifyAccessJwt(null, { teamDomain: TEAM, aud: AUD, fetchImpl: f }), /missing/);
});

test('middleware refuses unauthenticated requests (pages and data) and honours dev bypass only on localhost', async () => {
  resetKeyCache();
  const env = { ACCESS_TEAM_DOMAIN: TEAM, ACCESS_AUD: AUD, DEV_BYPASS: '1' };
  const ctx = url => ({ request: new Request(url), env, data: {}, next: async () => new Response('page') });
  assert.equal((await middleware(ctx('https://mc.pages.dev/data.json'))).status, 403);
  assert.equal((await middleware(ctx('https://mc.pages.dev/market/profiles/AAPL.json'))).status, 403);
  const local = await middleware(ctx('http://localhost:8788/'));
  assert.equal(local.status, 200); assert.equal(local.headers.get('x-frame-options'), 'DENY');
  const u = await identify(new Request('http://127.0.0.1/'), { DEV_BYPASS: '0', ACCESS_TEAM_DOMAIN: TEAM, ACCESS_AUD: AUD }, async () => new Response('{"keys":[]}')).catch(e => e.message);
  assert.match(u, /missing/);
});
