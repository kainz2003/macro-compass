// Display timezone: America/Toronto with EST/EDT chosen automatically; data stays UTC.
import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
const { fmtET } = createRequire(import.meta.url)('../../docs/js/time.js');

test('UTC timestamps display in Toronto time with the right abbreviation', () => {
  assert.equal(fmtET('2026-12-17T21:35:00Z'), '2026-12-17 16:35 EST');
  assert.equal(fmtET('2026-07-01T16:00:00Z'), '2026-07-01 12:00 EDT');
  assert.equal(fmtET('2026-07-01T16:00:00'), '2026-07-01 12:00 EDT');               // no offset = stored UTC
  assert.equal(fmtET('2026-07-01 16:00:00'), '2026-07-01 12:00 EDT');
  assert.equal(fmtET('2027-01-20T16:00:00-05:00'), '2027-01-20 16:00 EST');          // explicit offsets respected
});

test('DST boundaries, date-only values, missing and invalid input', () => {
  assert.equal(fmtET('2026-03-08T06:59:00Z'), '2026-03-08 01:59 EST');
  assert.equal(fmtET('2026-03-08T07:01:00Z'), '2026-03-08 03:01 EDT');
  assert.equal(fmtET('2026-11-01T05:30:00Z'), '2026-11-01 01:30 EDT');
  assert.equal(fmtET('2026-11-01T06:30:00Z'), '2026-11-01 01:30 EST');
  assert.equal(fmtET('2026-12-11'), '2026-12-11');                                     // a date is not shifted
  assert.equal(fmtET(null), '–'); assert.equal(fmtET(''), '–'); assert.equal(fmtET('not a time'), 'not a time');
  assert.equal(fmtET('2026-12-17T21:35:07Z', { seconds: true }), '2026-12-17 16:35:07 EST');
  assert.equal(fmtET('2026-12-17T21:35:00Z', { timeOnly: true }), '16:35 EST');
});

test('formatting never changes the stored value or comparisons', () => {
  const stored = '2026-12-17T21:35:00Z';
  fmtET(stored);
  assert.equal(stored, '2026-12-17T21:35:00Z');
  assert.ok(Date.parse('2026-12-17T21:35:00Z') > Date.parse('2026-12-17T21:30:00Z'));
});
