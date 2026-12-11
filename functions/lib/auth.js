/* Cloudflare Access JWT verification (RS256, WebCrypto). Every request to the site passes through
   functions/_middleware.js, which calls verifyAccessJwt: a request without a valid token for this application's
   audience is refused server-side (403), static files included. Signing keys: <team>/cdn-cgi/access/certs. */
const b64u = s => Uint8Array.from(atob(s.replace(/-/g, '+').replace(/_/g, '/').padEnd(Math.ceil(s.length / 4) * 4, '=')), c => c.charCodeAt(0));
const dec = s => JSON.parse(new TextDecoder().decode(b64u(s)));
let JWKS = { at: 0, keys: null, url: null };

export async function getKeys(teamDomain, fetchImpl = fetch, now = Date.now()) {
  const url = teamDomain.replace(/\/$/, '') + '/cdn-cgi/access/certs';
  if (JWKS.keys && JWKS.url === url && now - JWKS.at < 3600e3) return JWKS.keys;
  const r = await fetchImpl(url);
  if (!r.ok) throw new Error('cannot load Access signing keys: HTTP ' + r.status);
  JWKS = { at: now, url, keys: (await r.json()).keys || [] };
  return JWKS.keys;
}
export function resetKeyCache() { JWKS = { at: 0, keys: null, url: null }; }

export async function verifyAccessJwt(token, { teamDomain, aud, fetchImpl = fetch, now = Date.now() }) {
  if (!token) throw new Error('missing Cf-Access-Jwt-Assertion');
  if (!teamDomain || !aud) throw new Error('server misconfigured: ACCESS_TEAM_DOMAIN and ACCESS_AUD are required');
  const parts = token.split('.');
  if (parts.length !== 3) throw new Error('malformed token');
  const [h, p, s] = parts, head = dec(h), pay = dec(p);
  if (head.alg !== 'RS256') throw new Error('unexpected algorithm');
  const jwk = (await getKeys(teamDomain, fetchImpl, now)).find(k => k.kid === head.kid);
  if (!jwk) throw new Error('unknown signing key');
  const key = await crypto.subtle.importKey('jwk', { kty: 'RSA', n: jwk.n, e: jwk.e, alg: 'RS256', ext: true }, { name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256' }, false, ['verify']);
  const ok = await crypto.subtle.verify('RSASSA-PKCS1-v1_5', key, b64u(s), new TextEncoder().encode(h + '.' + p));
  if (!ok) throw new Error('bad signature');
  const t = Math.floor(now / 1000), auds = Array.isArray(pay.aud) ? pay.aud : [pay.aud];
  if (!auds.includes(aud)) throw new Error('wrong audience');
  if (pay.iss && pay.iss.replace(/\/$/, '') !== teamDomain.replace(/\/$/, '')) throw new Error('wrong issuer');
  if (typeof pay.exp !== 'number' || pay.exp < t) throw new Error('token expired');
  if (typeof pay.nbf === 'number' && pay.nbf > t + 60) throw new Error('token not yet valid');
  return pay;
}

export async function identify(request, env, fetchImpl = fetch) {
  const host = new URL(request.url).hostname;
  if (env.DEV_BYPASS === '1' && (host === 'localhost' || host === '127.0.0.1'))   // local development only; never on a public host
    return { email: env.DEV_EMAIL || 'dev@localhost', service: false, dev: true };
  const pay = await verifyAccessJwt(request.headers.get('Cf-Access-Jwt-Assertion'),
    { teamDomain: env.ACCESS_TEAM_DOMAIN, aud: env.ACCESS_AUD, fetchImpl });
  if (pay.email) return { email: pay.email.toLowerCase(), service: false };
  if (pay.common_name) return { service: true, client: pay.common_name };          // Access service token (automation)
  throw new Error('token has no identity');
}
