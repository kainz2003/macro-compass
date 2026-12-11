/* Private portfolio API (Cloudflare Pages Function, D1 binding DB). The middleware has already verified the Cloudflare
   Access identity; every query below is additionally scoped to that identity (owner = email), so one user can never
   read or change another user's portfolios. All writes are validated with the shared core and audited.

   GET    /api/me                               identity
   GET    /api/portfolios                       list
   POST   /api/portfolios                       {name, base_currency, benchmark, risk_free}
   PATCH  /api/portfolios/:id                   rename / settings
   DELETE /api/portfolios/:id
   GET    /api/portfolios/:id/transactions
   POST   /api/portfolios/:id/transactions      one transaction or {transactions: [...]}
   POST   /api/portfolios/:id/import            text/csv body (opening positions: type transfer_in or opening)
   GET    /api/portfolios/:id/export            CSV
   PATCH  /api/transactions/:id
   DELETE /api/transactions/:id
   GET    /api/symbols                          held symbols only (Access service token used by the market-data workflow)
   POST   /api/refresh                          dispatches the market-data workflow (at most every 10 minutes)        */
import { validateTxn, ledger, parseCSV, toCSV } from '../../docs/js/pf-core.mjs';

const J = (o, status = 200) => new Response(JSON.stringify(o), { status, headers: { 'content-type': 'application/json' } });
const bad = (msg, status = 400) => J({ error: msg }, status);
const FIELDS = ['date', 'type', 'symbol', 'quantity', 'price', 'amount', 'fee', 'currency', 'fx_rate', 'note'];
const CCY = /^[A-Z]{3}$/;

function clean(t) {
  const o = {};
  for (const k of FIELDS) if (t[k] !== undefined && t[k] !== null && t[k] !== '') o[k] = t[k];
  for (const k of ['quantity', 'price', 'amount', 'fee', 'fx_rate']) if (o[k] !== undefined) o[k] = Number(o[k]);
  if (o.symbol) o.symbol = String(o.symbol).trim().toUpperCase();
  if (o.currency) o.currency = String(o.currency).trim().toUpperCase();
  if (o.type) o.type = String(o.type).trim().toLowerCase() === 'opening' ? 'transfer_in' : String(o.type).trim().toLowerCase();
  if (o.note) o.note = String(o.note).slice(0, 500);
  return o;
}

async function owned(DB, owner, pid) {
  return DB.prepare('SELECT * FROM portfolios WHERE id = ? AND owner = ?').bind(pid, owner).first();
}
async function txns(DB, pid) {
  return (await DB.prepare('SELECT * FROM transactions WHERE portfolio_id = ? ORDER BY date, id').bind(pid).all()).results || [];
}
async function audit(DB, owner, action, entity, id, before, after) {
  await DB.prepare('INSERT INTO audit_log (owner, action, entity, entity_id, before_json, after_json) VALUES (?, ?, ?, ?, ?, ?)')
    .bind(owner, action, entity, id ?? null, before ? JSON.stringify(before) : null, after ? JSON.stringify(after) : null).run();
}
/* Split history from the deployed market-data files (static assets), so post-split sales validate correctly. */
const safeSym = s => s.replace(/[^A-Za-z0-9._-]/g, '_');
async function splitsFor(env, request, list) {
  const out = {};
  if (!env.ASSETS) return out;
  for (const sym of [...new Set(list.map(t => t.symbol).filter(Boolean))]) {
    try {
      const r = await env.ASSETS.fetch(new Request(new URL(`/market/prices/${safeSym(sym)}.json`, request.url)));
      if (r.ok) out[sym] = (await r.json()).splits || [];
    } catch { /* no price file yet: validate without splits */ }
  }
  return out;
}
/* A change is accepted only if the whole ledger stays valid (no sale larger than the position at that date). */
async function ledgerErrors(env, request, list) {
  return ledger(list, { splits: await splitsFor(env, request, list) }).errors.map(e => e.error);
}
async function insertTxn(DB, pid, t) {
  const r = await DB.prepare(`INSERT INTO transactions (portfolio_id, ${FIELDS.join(', ')}) VALUES (?, ${FIELDS.map(() => '?').join(', ')}) RETURNING *`)
    .bind(pid, ...FIELDS.map(k => t[k] ?? null)).first();
  return r;
}

export async function handle(request, env, user) {
  const DB = env.DB;
  const url = new URL(request.url);
  const seg = url.pathname.replace(/^\/api\/?/, '').split('/').filter(Boolean);
  const m = request.method;
  if (user.service) {
    if (seg[0] === 'symbols' && m === 'GET' && env.MARKET_SERVICE_CLIENT_ID && user.client === env.MARKET_SERVICE_CLIENT_ID) {
      const r = (await DB.prepare("SELECT DISTINCT symbol FROM transactions WHERE symbol IS NOT NULL ORDER BY symbol").all()).results || [];
      return J({ symbols: r.map(x => x.symbol) });
    }
    return bad('forbidden', 403);
  }
  const owner = user.email;
  if (!owner) return bad('no identity', 403);
  const body = async () => { try { return await request.json(); } catch { return null; } };

  if (seg[0] === 'me' && m === 'GET') return J({ email: owner, dev: !!user.dev });

  if (seg[0] === 'refresh' && m === 'POST') {
    if (!env.GITHUB_DISPATCH_TOKEN || !env.GITHUB_REPO) return bad('refresh not configured (GITHUB_DISPATCH_TOKEN, GITHUB_REPO)', 501);
    const last = await DB.prepare("SELECT v FROM app_meta WHERE k = 'last_refresh'").first();
    if (last && Date.now() - Date.parse(last.v) < 600e3) return bad('a refresh was requested less than 10 minutes ago', 429);
    const r = await fetch(`https://api.github.com/repos/${env.GITHUB_REPO}/actions/workflows/market.yml/dispatches`, {
      method: 'POST', headers: { authorization: `Bearer ${env.GITHUB_DISPATCH_TOKEN}`, accept: 'application/vnd.github+json', 'user-agent': 'macro-compass' },
      body: JSON.stringify({ ref: env.GITHUB_REF || 'main', inputs: { scope: 'quotes' } }) });
    if (!r.ok) return bad('GitHub dispatch failed: HTTP ' + r.status, 502);
    await DB.prepare("INSERT INTO app_meta (k, v) VALUES ('last_refresh', ?) ON CONFLICT(k) DO UPDATE SET v = excluded.v").bind(new Date().toISOString()).run();
    return J({ ok: true, note: 'market data refresh started; new prices appear after the workflow and deployment finish (a few minutes)' });
  }

  if (seg[0] === 'portfolios') {
    if (seg.length === 1 && m === 'GET')
      return J({ portfolios: (await DB.prepare('SELECT * FROM portfolios WHERE owner = ? ORDER BY id').bind(owner).all()).results || [] });
    if (seg.length === 1 && m === 'POST') {
      const b = await body() || {};
      const name = String(b.name || '').trim().slice(0, 80), base = String(b.base_currency || 'CAD').toUpperCase();
      if (!name) return bad('name required');
      if (!CCY.test(base)) return bad('base_currency must be a 3-letter code');
      const rf = b.risk_free == null ? 0.03 : Number(b.risk_free);
      if (!(rf >= -0.05 && rf <= 0.25)) return bad('risk_free must be an annual rate between -5% and 25%');
      const p = await DB.prepare('INSERT INTO portfolios (owner, name, base_currency, benchmark, risk_free) VALUES (?, ?, ?, ?, ?) RETURNING *')
        .bind(owner, name, base, String(b.benchmark || 'SPY').toUpperCase().slice(0, 20), rf).first();
      await audit(DB, owner, 'create', 'portfolio', p.id, null, p);
      return J({ portfolio: p }, 201);
    }
    const pid = Number(seg[1]);
    const p = Number.isInteger(pid) ? await owned(DB, owner, pid) : null;
    if (!p) return bad('portfolio not found', 404);                // also for portfolios owned by someone else
    if (seg.length === 2 && m === 'PATCH') {
      const b = await body() || {};
      const upd = { name: b.name != null ? String(b.name).trim().slice(0, 80) : p.name, base_currency: b.base_currency ? String(b.base_currency).toUpperCase() : p.base_currency,
                    benchmark: b.benchmark ? String(b.benchmark).toUpperCase().slice(0, 20) : p.benchmark, risk_free: b.risk_free != null ? Number(b.risk_free) : p.risk_free };
      if (!upd.name || !CCY.test(upd.base_currency) || !(upd.risk_free >= -0.05 && upd.risk_free <= 0.25)) return bad('invalid portfolio settings');
      const n = await DB.prepare("UPDATE portfolios SET name = ?, base_currency = ?, benchmark = ?, risk_free = ?, updated_at = strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id = ? AND owner = ? RETURNING *")
        .bind(upd.name, upd.base_currency, upd.benchmark, upd.risk_free, pid, owner).first();
      await audit(DB, owner, 'update', 'portfolio', pid, p, n);
      return J({ portfolio: n });
    }
    if (seg.length === 2 && m === 'DELETE') {
      const all = await txns(DB, pid);
      await audit(DB, owner, 'delete', 'portfolio', pid, { portfolio: p, transactions: all }, null);
      await DB.prepare('DELETE FROM transactions WHERE portfolio_id = ?').bind(pid).run();
      await DB.prepare('DELETE FROM portfolios WHERE id = ? AND owner = ?').bind(pid, owner).run();
      return J({ ok: true });
    }
    if (seg[2] === 'transactions' && m === 'GET') return J({ portfolio: p, transactions: await txns(DB, pid) });
    if ((seg[2] === 'transactions' && m === 'POST') || (seg[2] === 'import' && m === 'POST')) {
      let list;
      if (seg[2] === 'import') {
        const { rows, errors } = parseCSV(await request.text());
        if (errors.length) return J({ error: 'CSV rejected; nothing imported', details: errors.slice(0, 50) }, 400);
        list = rows;
      } else {
        const b = await body();
        if (!b) return bad('JSON body required');
        list = Array.isArray(b.transactions) ? b.transactions : [b];
      }
      list = list.map(clean);
      const errs = list.flatMap((t, i) => validateTxn(t).map(e => `#${i + 1}: ${e}`));
      if (errs.length) return J({ error: 'invalid transaction(s); nothing saved', details: errs }, 400);
      const le = await ledgerErrors(env, request, [...(await txns(DB, pid)), ...list]);
      if (le.length) return J({ error: 'rejected: the ledger would become inconsistent', details: le }, 409);
      const out = [];
      for (const t of list) { const r = await insertTxn(DB, pid, t); out.push(r); await audit(DB, owner, 'create', 'transaction', r.id, null, r); }
      return J({ transactions: out }, 201);
    }
    if (seg[2] === 'export' && m === 'GET')
      return new Response(toCSV(await txns(DB, pid)), { headers: { 'content-type': 'text/csv', 'content-disposition': `attachment; filename="portfolio-${pid}.csv"` } });
    return bad('not found', 404);
  }

  if (seg[0] === 'transactions' && seg[1]) {
    const tid = Number(seg[1]);
    const t = await DB.prepare('SELECT t.* FROM transactions t JOIN portfolios p ON p.id = t.portfolio_id WHERE t.id = ? AND p.owner = ?').bind(tid, owner).first();
    if (!t) return bad('transaction not found', 404);
    const rest = (await txns(DB, t.portfolio_id)).filter(x => x.id !== tid);
    if (m === 'DELETE') {
      const le = await ledgerErrors(env, request, rest);
      if (le.length) return J({ error: 'rejected: deleting this would make later sales exceed holdings', details: le }, 409);
      await DB.prepare('DELETE FROM transactions WHERE id = ?').bind(tid).run();
      await audit(DB, owner, 'delete', 'transaction', tid, t, null);
      return J({ ok: true });
    }
    if (m === 'PATCH') {
      const b = await body() || {};
      const n = clean({ ...Object.fromEntries(FIELDS.map(k => [k, t[k]])), ...b });
      const e = validateTxn(n);
      if (e.length) return J({ error: 'invalid transaction', details: e }, 400);
      const le = await ledgerErrors(env, request, [...rest, { ...n, id: tid }]);
      if (le.length) return J({ error: 'rejected: the ledger would become inconsistent', details: le }, 409);
      const r = await DB.prepare(`UPDATE transactions SET ${FIELDS.map(k => k + ' = ?').join(', ')}, updated_at = strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id = ? RETURNING *`)
        .bind(...FIELDS.map(k => n[k] ?? null), tid).first();
      await audit(DB, owner, 'update', 'transaction', tid, t, r);
      return J({ transaction: r });
    }
  }
  return bad('not found', 404);
}

export async function onRequest(context) {
  try {
    return await handle(context.request, context.env, context.data.user);
  } catch (e) {
    return bad('server error: ' + (e && e.message ? e.message.slice(0, 200) : 'unknown'), 500);
  }
}
