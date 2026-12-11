import { identify } from './lib/auth.js';

/* Runs for every request (pages and data files included). Cloudflare Access already blocks unauthenticated visitors at
   the edge; this re-verifies the Access token server-side so a misconfigured Access policy or a direct *.pages.dev
   request cannot expose anything. Personal portfolio data additionally lives only in D1, behind /api. */
export async function onRequest(context) {
  try {
    context.data.user = await identify(context.request, context.env);
  } catch (e) {
    return new Response('Forbidden: ' + e.message, { status: 403, headers: { 'content-type': 'text/plain', 'cache-control': 'no-store' } });
  }
  if (context.data.user.service && !new URL(context.request.url).pathname.startsWith('/api/symbols'))
    return new Response('Forbidden: service tokens may only read /api/symbols', { status: 403 });
  const res = await context.next();
  const h = new Headers(res.headers);
  h.set('x-content-type-options', 'nosniff'); h.set('referrer-policy', 'no-referrer'); h.set('x-frame-options', 'DENY');
  if (new URL(context.request.url).pathname.startsWith('/api/')) h.set('cache-control', 'no-store');
  return new Response(res.body, { status: res.status, statusText: res.statusText, headers: h });
}
