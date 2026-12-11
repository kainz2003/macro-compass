/* Local test server: serves a docs/ directory and runs the real Pages Functions (middleware + API) on a SQLite-backed
   D1 stand-in. DEV_BYPASS applies only because the host is localhost (as in production code). */
import http from 'node:http';
import { readFile } from 'node:fs/promises';
import { extname, join, normalize } from 'node:path';
import { onRequest as middleware } from '../../functions/_middleware.js';
import { onRequest as api } from '../../functions/api/[[route]].js';
import { makeDB } from '../js/d1fake.mjs';

const [, , root, port, bypass] = process.argv;
const DB = makeDB();
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css', '.json': 'application/json' };
const env = { DB, DEV_BYPASS: bypass || '1', DEV_EMAIL: 'eric@example.com', ACCESS_TEAM_DOMAIN: 'https://team.cloudflareaccess.com', ACCESS_AUD: 'aud',
  ASSETS: { fetch: async req => staticFile(new URL(req.url).pathname) },
  // delayed quotes: deterministic stub (tests never call Yahoo); the last daily close + 1% at a fixed time
  fetchImpl: async url => { const sym = decodeURIComponent(url.split('/chart/')[1].split('?')[0]);
    if (/=X$/.test(sym)) return new Response('unavailable', { status: 503 });
    try { const f = JSON.parse(await readFile(join(root, 'market/prices', sym.replace(/[^A-Za-z0-9._-]/g, '_') + '.json'), 'utf8')); const last = f.bars.at(-1);
      const t = Date.parse(last[0] + 'T20:00:00Z') / 1000;
      return new Response(JSON.stringify({ chart: { result: [{ meta: { regularMarketPrice: last[4] * 1.01, chartPreviousClose: last[4], currency: 'USD', exchangeName: 'TEST', regularMarketTime: t,
        currentTradingPeriod: { regular: { start: t - 23400, end: t } } } }] } }));
    } catch { return new Response('none', { status: 404 }); } } };
async function staticFile(path) {
  const p = normalize(join(root, decodeURIComponent(path === '/' ? '/index.html' : path)));
  if (!p.startsWith(normalize(root))) return new Response('no', { status: 403 });
  try { return new Response(await readFile(p), { headers: { 'content-type': TYPES[extname(p)] || 'application/octet-stream' } }); }
  catch { return new Response('not found', { status: 404 }); }
}
http.createServer(async (req, res) => {
  const chunks = []; for await (const c of req) chunks.push(c);
  const url = `http://localhost:${port}${req.url}`;
  const request = new Request(url, { method: req.method, headers: req.headers, body: ['GET', 'HEAD'].includes(req.method) ? undefined : Buffer.concat(chunks) });
  const data = {};
  const r = await middleware({ request, env, data, next: async () => new URL(url).pathname.startsWith('/api/') ? api({ request, env, data }) : staticFile(new URL(url).pathname) });
  res.writeHead(r.status, Object.fromEntries(r.headers)); res.end(Buffer.from(await r.arrayBuffer()));
}).listen(+port, '127.0.0.1', () => console.log('ready'));
