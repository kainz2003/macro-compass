import test from 'node:test';
import assert from 'node:assert/strict';
import { handle } from '../../functions/api/[[route]].js';
import { makeDB } from './d1fake.mjs';

const OWNER = { email: 'eric@example.com' }, AGENT = { service: true, client: 'cid' }, OTHER = { service: true, client: 'x' };
const call = async (env, user, method, path, body, tok) => {
  const h = { 'content-type': 'application/json' }; if (tok) h.authorization = 'Bearer ' + tok;
  const r = await handle(new Request('https://mc.example.com/api' + path, { method, headers: h, body: body == null ? undefined : JSON.stringify(body) }), env, user);
  return { status: r.status, body: await r.json() };
};
const future = new Date(Date.now() + 36e5).toISOString();
const state = { proposals: [{ id: 'P1', status: 'proposed', eligible_for_approval: true, expires: future }, { id: 'P2', status: 'proposed', eligible_for_approval: false, expires: future }] };

test('desk: agent publishes, owner approves on the website, agent collects once', async () => {
  const env = { DB: makeDB(), DESK_SERVICE_CLIENT_ID: 'cid', DESK_TOKEN: 't' };
  assert.equal((await call(env, AGENT, 'POST', '/desk/state', state, 'wrong')).status, 403);
  assert.equal((await call(env, OTHER, 'POST', '/desk/state', state, 't')).status, 403);
  assert.equal((await call(env, OWNER, 'POST', '/desk/state', state, 't')).status, 403);   // the owner cannot impersonate the agent
  assert.equal((await call(env, AGENT, 'POST', '/desk/state', state, 't')).status, 200);
  assert.equal((await call(env, OWNER, 'GET', '/desk/state')).body.state.proposals.length, 2);
  assert.equal((await call(env, OWNER, 'POST', '/desk/proposals/P2/decision', { decision: 'approve' })).status, 409);   // failed risk checks
  assert.equal((await call(env, OWNER, 'POST', '/desk/proposals/P9/decision', { decision: 'approve' })).status, 404);
  assert.equal((await call(env, OWNER, 'POST', '/desk/proposals/P1/decision', { decision: 'approve', note: 'ok' })).status, 200);
  assert.equal((await call(env, OWNER, 'POST', '/desk/proposals/P1/decision', { decision: 'reject' })).status, 409);   // one decision per proposal
  const d1 = (await call(env, AGENT, 'GET', '/desk/decisions', null, 't')).body.decisions;
  assert.deepEqual(d1.map(x => [x.id, x.decision, x.by]), [['P1', 'approve', 'eric@example.com']]);
  assert.equal((await call(env, AGENT, 'GET', '/desk/decisions', null, 't')).body.decisions.length, 0);
});
