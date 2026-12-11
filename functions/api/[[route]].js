/* Private portfolio API (Cloudflare Pages Function, D1 binding DB). The middleware has already verified the Cloudflare
   Access identity; every query below is additionally scoped to that identity (owner = email), so one user can never
   read or change another user's portfolios. All writes are validated with the shared core and audited.

   GET    /api/me                               identity
   GET    /api/portfolios                       list
   POST   /api/portfolios                       {name, base_currency, benchmark, risk_free, objective, constraints}
   PATCH  /api/portfolios/:id                   rename / settings
   DELETE /api/portfolios/:id
   GET    /api/portfolios/:id/transactions
   POST   /api/portfolios/:id/transactions      one transaction or {transactions: [...]}
   POST   /api/portfolios/:id/import            text/csv body (opening positions: type transfer_in or opening)
   GET    /api/portfolios/:id/export            CSV
   PATCH  /api/transactions/:id
   DELETE /api/transactions/:id
   GET    /api/instruments                      instrument metadata (name, exchange, type, notes, manual price)
   PUT    /api/instruments/:symbol              upsert;  DELETE /api/instruments/:symbol
   GET    /api/quotes?symbols=A,B               delayed quotes (Yahoo chart endpoint), cached 5 minutes per symbol in D1
   GET    /api/symbols                          held symbols only (Access service token used by the market-data workflow)
   POST   /api/refresh                          dispatches the market-data workflow (at most every 10 minutes)        */
import { validateTxn, ledger, parseCSV, toCSV } from '../../docs/js/pf-core.mjs';

const J = (o, status = 200) => new Response(JSON.stringify(o), { status, headers: { 'content-type': 'application/json' } });
const bad = (msg, status = 400) => J({ error: msg }, status);
const FIELDS = ['date', 'type', 'symbol', 'quantity', 'price', 'amount', 'fee', 'currency', 'fx_rate', 'ratio', 'to_currency', 'to_amount', 'note'];
const LIMIT_KEYS = { max_position: [0.01, 1], max_sector: [0.05, 1], max_country: [0.05, 1], max_foreign_currency: [0, 1], max_corr_cluster: [0.05, 1], drawdown_alert: [-0.9, -0.01], vol_spike: [1.1, 5] };
const SYM = /^[A-Za-z0-9.^=_-]{1,20}$/;
function cleanConstraints(c) {        // only known numeric limits within sane bounds; returns [json|null, error|null]
  if (c == null || c === '') return [null, null];
  if (typeof c !== 'object' || Array.isArray(c)) return [null, 'constraints must be an object'];
  const o = {};
  for (const [k, v] of Object.entries(c)) {
    if (v === null || v === '') continue;
    const b = LIMIT_KEYS[k]; if (!b) return [null, `unknown constraint ${k}`];
    const n = Number(v); if (!(n >= b[0] && n <= b[1])) return [null, `${k} must be between ${b[0]} and ${b[1]}`];
    o[k] = n;
  }
  return [Object.keys(o).length ? JSON.stringify(o) : null, null];
}
const CCY = /^[A-Z]{3}$/;

function clean(t) {
  const o = {};
  for (const k of FIELDS) if (t[k] !== undefined && t[k] !== null && t[k] !== '') o[k] = t[k];
  for (const k of ['quantity', 'price', 'amount', 'fee', 'fx_rate', 'ratio', 'to_amount']) if (o[k] !== undefined) o[k] = Number(o[k]);
  if (o.to_currency) o.to_currency = String(o.to_currency).trim().toUpperCase();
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

/* Delayed quotes: Yahoo's chart endpoint, at most one request per symbol per 5 minutes (D1 cache). A failed fetch serves
   the last good quote labelled 'stale'; nothing is ever labelled real-time. */
export const QUOTE_TTL_MS = 300e3;
export function parseChart(sym, j, nowMs = Date.now()) {
  const m = j?.chart?.result?.[0]?.meta;
  if (!m || !Number.isFinite(m.regularMarketPrice)) return null;
  const reg = m.currentTradingPeriod?.regular, now = nowMs / 1000;
  const session = reg ? (now >= reg.start && now < reg.end ? 'open' : now < reg.start ? 'pre-market' : 'closed') : 'unknown';
  return { symbol: sym, price: m.regularMarketPrice, previous_close: m.chartPreviousClose ?? m.previousClose ?? null, currency: m.currency || null,
           exchange: m.fullExchangeName || m.exchangeName || null, timezone: m.exchangeTimezoneName || null,
           market_time: Number.isFinite(m.regularMarketTime) ? new Date(m.regularMarketTime * 1000).toISOString() : null, session,
           delay: 'delayed (exchange-dependent, typically 15-20 minutes); not real-time', source: 'Yahoo Finance chart endpoint (unofficial)' };
}
async function quotes(DB, list, fetcher) {
  const out = {}, now = Date.now();
  const cached = Object.fromEntries(((await DB.prepare(`SELECT * FROM quote_cache WHERE symbol IN (${list.map(() => '?').join(',')})`).bind(...list).all()).results || []).map(r => [r.symbol, r]));
  const todo = list.filter(s => !(cached[s] && now - Date.parse(cached[s].fetched_at) < QUOTE_TTL_MS));
  list.filter(s => !todo.includes(s)).forEach(s => { out[s] = { ...JSON.parse(cached[s].json), fetched_at: cached[s].fetched_at, status: 'cached' }; });
  for (let i = 0; i < todo.length; i += 6) {
    await Promise.all(todo.slice(i, i + 6).map(async s => {
      try {
        const r = await fetcher(`https://query1.finance.yahoo.com/v8/finance/chart/${encodeURIComponent(s)}?range=1d&interval=5m`, { headers: { 'user-agent': 'Mozilla/5.0 (macro-compass private research)' } });
        if (!r.ok) throw new Error('HTTP ' + r.status);
        const q = parseChart(s, await r.json(), now);
        if (!q) throw new Error('no quote in response');
        const at = new Date(now).toISOString();
        await DB.prepare('INSERT INTO quote_cache (symbol, json, fetched_at) VALUES (?, ?, ?) ON CONFLICT(symbol) DO UPDATE SET json = excluded.json, fetched_at = excluded.fetched_at').bind(s, JSON.stringify(q), at).run();
        out[s] = { ...q, fetched_at: at, status: 'fresh' };
      } catch (e) {
        out[s] = cached[s] ? { ...JSON.parse(cached[s].json), fetched_at: cached[s].fetched_at, status: 'stale', error: String(e.message || e).slice(0, 120) }
                           : { symbol: s, status: 'unavailable', error: String(e.message || e).slice(0, 120) };
      }
    }));
  }
  return { quotes: out, ttl_seconds: QUOTE_TTL_MS / 1000, note: 'Delayed quotes; a stale quote is the last successful fetch and is labelled as such.' };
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

  if (seg[0] === 'quotes' && m === 'GET') {
    const list = [...new Set((url.searchParams.get('symbols') || '').split(',').map(x => x.trim().toUpperCase()).filter(Boolean))];
    if (!list.length || list.length > 60 || !list.every(x => SYM.test(x))) return bad('symbols: 1-60 Yahoo symbols, comma-separated');
    return J(await quotes(DB, list, env.fetchImpl || fetch));
  }

  if (seg[0] === 'instruments') {
    if (seg.length === 1 && m === 'GET') return J({ instruments: (await DB.prepare('SELECT * FROM instruments WHERE owner = ? ORDER BY symbol').bind(owner).all()).results || [] });
    const sym = String(seg[1] || '').toUpperCase();
    if (!SYM.test(sym)) return bad('invalid symbol');
    const before = await DB.prepare('SELECT * FROM instruments WHERE owner = ? AND symbol = ?').bind(owner, sym).first();
    if (m === 'DELETE') {
      await DB.prepare('DELETE FROM instruments WHERE owner = ? AND symbol = ?').bind(owner, sym).run();
      await audit(DB, owner, 'delete', 'instrument', null, before, null);
      return J({ ok: true });
    }
    if (m === 'PUT') {
      const b = await body() || {};
      const str = (v, n) => v == null || v === '' ? null : String(v).slice(0, n);
      const mp = b.manual_price == null || b.manual_price === '' ? null : Number(b.manual_price);
      if (mp != null && !(mp > 0)) return bad('manual_price must be > 0');
      const mpd = str(b.manual_price_date, 10);
      if (mp != null && !/^\d{4}-\d{2}-\d{2}$/.test(mpd || '')) return bad('manual_price_date (YYYY-MM-DD) required with a manual price');
      const cur = str(b.currency, 3);
      if (cur && !CCY.test(cur.toUpperCase())) return bad('currency must be a 3-letter code');
      const row = await DB.prepare(`INSERT INTO instruments (owner, symbol, name, exchange, security_type, currency, notes, manual_price, manual_price_date) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(owner, symbol) DO UPDATE SET name = excluded.name, exchange = excluded.exchange, security_type = excluded.security_type, currency = excluded.currency,
        notes = excluded.notes, manual_price = excluded.manual_price, manual_price_date = excluded.manual_price_date, updated_at = strftime('%Y-%m-%dT%H:%M:%SZ','now') RETURNING *`)
        .bind(owner, sym, str(b.name, 120), str(b.exchange, 40), str(b.security_type, 30), cur ? cur.toUpperCase() : null, str(b.notes, 1000), mp, mp != null ? mpd : null).first();
      await audit(DB, owner, before ? 'update' : 'create', 'instrument', null, before, row);
      return J({ instrument: row });
    }
    return bad('not found', 404);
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
      const [cons, ce] = cleanConstraints(b.constraints);
      if (ce) return bad(ce);
      const p = await DB.prepare('INSERT INTO portfolios (owner, name, base_currency, benchmark, risk_free, objective, constraints_json) VALUES (?, ?, ?, ?, ?, ?, ?) RETURNING *')
        .bind(owner, name, base, String(b.benchmark || 'SPY').toUpperCase().slice(0, 20), rf, b.objective ? String(b.objective).slice(0, 500) : null, cons).first();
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
      const [cons, ce] = b.constraints !== undefined ? cleanConstraints(b.constraints) : [p.constraints_json, null];
      if (ce) return bad(ce);
      const obj = b.objective !== undefined ? (b.objective ? String(b.objective).slice(0, 500) : null) : p.objective;
      const n = await DB.prepare("UPDATE portfolios SET name = ?, base_currency = ?, benchmark = ?, risk_free = ?, objective = ?, constraints_json = ?, updated_at = strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id = ? AND owner = ? RETURNING *")
        .bind(upd.name, upd.base_currency, upd.benchmark, upd.risk_free, obj, cons, pid, owner).first();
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
