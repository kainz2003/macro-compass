/* Display timezone: America/Toronto (EST / EDT chosen automatically). Stored timestamps and every comparison stay in UTC;
   this only formats for display. A bare date (YYYY-MM-DD) is shown as is (no time, no zone shift). A timestamp
   without an explicit offset is treated as UTC, which is how the platform stores them. */
(function (root) {
  const TZ = 'America/Toronto';
  const F = new Intl.DateTimeFormat('en-CA', { timeZone: TZ, year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23', timeZoneName: 'short' });
  function parts(ts) {
    if (ts == null || ts === '') return null;
    if (ts instanceof Date) return isNaN(ts) ? null : Object.fromEntries(F.formatToParts(ts).map(x => [x.type, x.value]));
    let s = String(ts).trim().replace(' ', 'T');
    if (!/[zZ]$|[+-]\d{2}:?\d{2}$/.test(s)) s += 'Z';
    const d = new Date(s);
    return isNaN(d) ? null : Object.fromEntries(F.formatToParts(d).map(x => [x.type, x.value]));
  }
  function fmtET(ts, o = {}) {
    if (ts == null || ts === '') return '–';
    if (typeof ts === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(ts.trim())) return ts.trim();
    const p = parts(ts);
    if (!p) return String(ts);
    return o.timeOnly ? `${p.hour}:${p.minute} ${p.timeZoneName}` : `${p.year}-${p.month}-${p.day} ${p.hour}:${p.minute}${o.seconds ? ':' + p.second : ''} ${p.timeZoneName}`;
  }
  const api = { fmtET, TZ };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  root.MCTime = api;
})(typeof window !== 'undefined' ? window : globalThis);
