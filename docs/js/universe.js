/* Global universe screener: every discovered security, with its data-coverage tier and limitations.
   Data: universe/screener.json (built by `python -m compass.universe build`). Factor scores exist only where the
   research pipeline scored the company; elsewhere the cell is blank and the tier / limitations say why. */
(function () {
  const fmtET = (t, o) => window.MCTime.fmtET(t, o);   // display in America/Toronto; data stays UTC
  const { $, $$, esc, table, getJSON } = window.MC;
  const W = (window.MCViews = window.MCViews || {});
  const TIERS = { 1: 'Discovered', 2: 'Identifier validated', 3: 'Price history', 4: 'Fundamentals', 5: 'Research-ready', 6: 'Backtest-ready' };
  let UF = null, DATA = null;
  W.universe = async (arg, params) => {
    const v = $('#view');
    DATA = DATA || await getJSON('universe/screener.json', true);
    const cov = await getJSON('universe/coverage.json', true);
    if (!DATA) { v.innerHTML = '<h1>Global universe</h1><p class="sub">The universe file is not present in this published build; no securities are inferred.</p>'; return; }
    const rows = DATA.rows;
    const fresh = { q: '', c: '', x: '', s: '', i: '', tier: '', conf: '', mcapMin: '', minQ: '', minV: '', minM: '', minSf: '', scored: '' };
    if (!UF || params.toString()) UF = { ...fresh };
    for (const [k, val] of params) if (k in UF) UF[k] = val;
    const uniq = f => [...new Set(rows.map(f).filter(Boolean))].sort();
    const opts = (vals, cur) => vals.map(([a, b]) => `<option value="${esc(a)}" ${a === cur ? 'selected' : ''}>${esc(b)}</option>`).join('');
    const num = (id, label) => `<label>${label}<input id="u-${id}" inputmode="decimal" value="${esc(UF[id])}"></label>`;
    const t = cov?.tiers || {};
    v.innerHTML = `<h1>Global universe</h1>
      <p class="sub">${rows.length.toLocaleString()} securities discovered · ${(t.identifier_validated || 0).toLocaleString()} with a validated identifier · ${(t.price || 0).toLocaleString()} with prices · ${(t.fundamentals || 0).toLocaleString()} with financial statements · ${(t.research_ready || 0).toLocaleString()} research-ready.
      A company stays listed when data are incomplete; its tier and limitations say what is missing. Quality, value, momentum and safety scores exist only for research-scored companies. Tickers are not unique across exchanges: each row is one listing.</p>
      <section class="grid" style="grid-template-columns:minmax(0,15em) minmax(0,1fr)" id="uscr">
      <details open class="filters" id="ubox"><summary class="small" style="cursor:pointer">Filters</summary><div class="filters" style="margin-top:8px">
        <label>Ticker or company<input id="u-q" value="${esc(UF.q)}"></label>
        <label>Country of listing<select id="u-c"><option value="">All</option>${opts(uniq(r => r.c).map(x => [x, x]), UF.c)}</select></label>
        <label>Exchange (MIC)<select id="u-x"><option value="">All</option>${opts(uniq(r => r.x).map(x => [x, x]), UF.x)}</select></label>
        <label>Sector<select id="u-s"><option value="">All</option>${opts(uniq(r => r.s).map(x => [x, x]), UF.s)}</select></label>
        <label>Industry<select id="u-i"><option value="">All</option>${opts(uniq(r => r.i).map(x => [x, x]), UF.i)}</select></label>
        <label>Coverage tier at least<select id="u-tier"><option value="">Any</option>${opts(Object.entries(TIERS), UF.tier)}</select></label>
        <label>Data confidence<select id="u-conf"><option value="">Any</option>${opts([['high', 'High'], ['medium', 'Medium or better']], UF.conf)}</select></label>
        <label>Research-scored only<select id="u-scored"><option value="">No</option>${opts([['1', 'Yes']], UF.scored)}</select></label>
        ${num('mcapMin', 'Mkt cap ≥ $B (scored only)')}
        <div class="range">${num('minQ', 'Min quality')}${num('minV', 'Min value')}</div>
        <div class="range">${num('minM', 'Min momentum')}${num('minSf', 'Min financial safety')}</div>
        <p class="small mute">Liquidity filters need traded-value data, which is stored only for the scored set; not offered rather than shown empty.</p>
        <button class="btn ghost" id="u-reset">Reset</button></div></details>
      <div><p class="small" id="ucount"></p><div id="utbl"></div></div></section>`;
    if (innerWidth < 760) { $('#uscr').style.gridTemplateColumns = 'minmax(0,1fr)'; $('#ubox').open = false; }
    const n = x => (x === '' || x == null ? null : Number(x));
    const ge = (x, m) => m == null || (typeof x === 'number' && x >= m);
    const cols = [
      { key: 't', label: 'Ticker' }, { key: 'n', label: 'Name' }, { key: 'c', label: 'Listing' }, { key: 'x', label: 'MIC' }, { key: 's', label: 'Sector' },
      { key: 'tier', label: 'Tier', num: true, fmt: r => `${r.tier} · ${TIERS[r.tier]}` },
      { key: 'q', label: 'Quality', num: true, fmt: r => (r.q == null ? '' : Math.round(r.q)) }, { key: 'v', label: 'Value', num: true, fmt: r => (r.v == null ? '' : Math.round(r.v)) },
      { key: 'm', label: 'Momentum', num: true, fmt: r => (r.m == null ? '' : Math.round(r.m)) }, { key: 'sf', label: 'Safety', num: true, fmt: r => (r.sf == null ? '' : Math.round(r.sf)) },
      { key: 'conf', label: 'Confidence', fmt: r => esc(r.conf || '') }, { key: 'lim', label: 'Limitations', fmt: r => `<span class="small mute">${esc((r.lim || []).join('; '))}</span>` }];
    const apply = () => {
      const f = UF, q = f.q.trim().toLowerCase();
      const shown = rows.filter(r => {
        if (q && !((r.t || '').toLowerCase().includes(q) || (r.n || '').toLowerCase().includes(q))) return false;
        if (f.c && r.c !== f.c) return false; if (f.x && r.x !== f.x) return false; if (f.s && r.s !== f.s) return false; if (f.i && r.i !== f.i) return false;
        if (f.tier && r.tier < Number(f.tier)) return false;
        if (f.scored && !r.prod) return false;
        if (f.conf === 'high' && r.conf !== 'high') return false;
        if (f.conf === 'medium' && !['high', 'medium'].includes(r.conf)) return false;
        if (!ge(r.mcap, n(f.mcapMin) == null ? null : n(f.mcapMin) * 1e9)) return false;
        return ge(r.q, n(f.minQ)) && ge(r.v, n(f.minV)) && ge(r.m, n(f.minM)) && ge(r.sf, n(f.minSf));
      });
      $('#ucount').textContent = `${shown.length.toLocaleString()} of ${rows.length.toLocaleString()} listings match.`;
      table($('#utbl'), cols, shown, { sort: 'tier', href: r => '#/security/' + encodeURIComponent(r.id), empty: 'No listings match these filters.' });
    };
    $$('[id^="u-"]').forEach(el => { if (el.tagName === 'BUTTON') return; el.addEventListener(el.tagName === 'SELECT' ? 'change' : 'input', () => { UF[el.id.slice(2)] = el.value; apply(); }); });
    $('#u-reset').onclick = () => { UF = { ...fresh }; location.hash = '#/universe'; W.universe(null, new URLSearchParams()); };
    apply();
  };

  /* ------------------------------------------------------------ one page per security in the universe (identity = security_id;
     tickers collide across exchanges). Shows what is known and, explicitly, what is not: membership, identifiers, price,
     fundamentals, research and forecast coverage, portfolio exposure, related listings and peers; then the shared
     security extras (latest quote, forecast, ranking panel). */
  let SM = null;
  W._security = async (id) => {
    const v = $('#view'), M = window.MC;
    SM = SM || await getJSON('universe/security_master.json', true).catch(() => null);
    DATA = DATA || await getJSON('universe/screener.json', true).catch(() => null);
    const r = SM?.securities.find(x => x.security_id === id);
    if (!r) { v.innerHTML = `<h1>Security not found</h1><p class="sub">No security ${esc(id)} in the security master. <a href="#/universe">Global universe</a></p>`; return; }
    const sr = DATA?.rows.find(x => x.id === id) || {}, sym = r.yahoo || r.ticker, safe = sym.replace(/[^A-Za-z0-9._-]/g, '_');
    const [px, D] = await Promise.all([getJSON(`market/prices/${safe}.json`, true).catch(() => null), M.deskState()]);
    const prod = (M.data()?.stocks || []).find(x => x.ticker === sym);
    const ok = (b, yes, no) => b ? `<span class="badge b-ok">${esc(yes)}</span>` : `<span class="badge b-mute">${esc(no)}</span>`;
    const tier = sr.tier || 0;
    const ladder = [['Universe member', true, 'yes', ''], ['Identifiers validated', tier >= 2, 'validated', 'not validated'], ['Price history', !!px, `${px?.bars?.length || 0} daily bars to ${px?.bars?.at(-1)?.[0] || ''}`, r.has_price ? 'flagged priced but no price file found (identity mismatch)' : 'no price history'],
      ['Fundamentals', tier >= 4, 'retrieved statements', 'none retrieved'], ['Research-ready', tier >= 5, 'yes', 'no'], ['Backtest-ready', tier >= 6, 'yes', 'no'],
      ['Full research page', !!prod, 'production research', 'not in the production research set']];
    const held = D.ok ? Object.entries(D.state?.broker?.positions || {}).find(([k]) => k === sym || k === r.ticker) : null;
    const peers = (DATA?.rows || []).filter(x => x.id !== id && x.s && x.s === sr.s && x.c === sr.c).sort((a, b) => (b.mcap || 0) - (a.mcap || 0)).slice(0, 8);
    const rel = (r.related || []).map(x => typeof x === 'string' ? x : x.security_id || x.id).filter(Boolean);
    v.innerHTML = `<p class="small"><a href="#/universe">Global universe</a> › <a href="#/country/${esc(r.country_listing)}">${esc(r.country_listing || '?')}</a> › <a href="#/universe?s=${encodeURIComponent(r.sector || '')}">${esc(r.sector || 'unclassified')}</a> › ${esc(sym)}</p>
      <h1>${esc(r.name)} <span class="small">${esc(sym)} · ${esc(r.mic || r.exchange || '')} · ${esc(r.trading_currency || '')}</span></h1>
      <p class="sub clamp">${esc(r.security_type || '')}. ${prod ? `Full research (scores, valuation, verification): <a href="#/stock/${esc(sym)}">${esc(sym)} research page</a>.` : 'Universe security: data below is what the platform holds; missing items are stated, not estimated.'}</p>
      <div class="grid g2"><div><h2>Coverage</h2><table class="tbl"><tbody>${ladder.map(([l, b, y, n]) => `<tr><td>${esc(l)}</td><td>${ok(b, y, n)}</td></tr>`).join('')}</tbody></table>
        ${(sr.lim || []).length ? `<p class="small">Limitations: ${sr.lim.map(esc).join('; ')}</p>` : ''}</div>
      <div><h2>Identity</h2><table class="tbl"><tbody>${[['Security ID', r.security_id], ['ISIN', r.isin], ['FIGI', r.figi], ['LEI', r.lei], ['CIK', r.cik], ['Listing country', r.country_listing], ['Incorporation', r.country_incorporation], ['Industry', r.industry], ['Primary listing', r.primary_listing], ['Status', r.status], ['Last verified', r.last_verified ? fmtET(r.last_verified) : null]].map(([k, x]) => `<tr><td>${k}</td><td>${x == null || x === '' ? '<span class="small mute">not available</span>' : esc(String(x))}</td></tr>`).join('')}</tbody></table></div></div>
      <h2 class="sect">Price</h2><div class="fig" id="secpx" style="height:220px">${px ? '' : '<p class="small">No price history in the price store.</p>'}</div>
      <h2 class="sect">Portfolio exposure</h2><p class="small">${!D.ok ? `IBKR account data not available here (${esc(D.error || '')}).` : held ? `Held in the IBKR Paper account: ${held[1].quantity} at average cost ${esc(String(held[1].avg_cost))} ${esc(held[1].currency || '')} (snapshot ${esc(fmtET(D.state.broker.at))}, cached). <a href="#/portfolio?p=-1&s=holdings">Account holdings</a>` : `Not held in the IBKR Paper account (snapshot ${esc(D.state?.broker?.at ? fmtET(D.state.broker.at) : 'none')}).`}</p>
      ${rel.length ? `<h2 class="sect">Related listings</h2><p class="small">${rel.map(x => `<a href="#/security/${encodeURIComponent(x)}">${esc((SM.securities.find(y => y.security_id === x) || {}).yahoo || x)}</a>`).join(' · ')}</p>` : ''}
      ${peers.length ? `<h2 class="sect">Peers (${esc(sr.s)}, ${esc(sr.c)})</h2><p class="small">${peers.map(x => `<a href="#/security/${encodeURIComponent(x.id)}">${esc(x.t)} ${esc(x.n)}</a>`).join(' · ')}</p>` : ''}`;
    if (px?.bars?.length) M.lineChart($('#secpx'), [{ label: sym, dates: px.bars.slice(-756).map(b => b[0]), values: px.bars.slice(-756).map(b => b[5] ?? b[4]) }], {});
    await W._stockExtras?.(sym);
    await W._researchPanel?.(sym);
  };

  /* country page footer: from the economy to its securities, ETF and the account's exposure (both country views) */
  W._countryLinks = async (iso) => {
    const M = window.MC;
    SM = SM || await getJSON('universe/security_master.json', true).catch(() => null);
    const [db, D] = await Promise.all([getJSON('market/dashboard.json', true).catch(() => null), M.deskState()]);
    const list = (SM?.securities || []).filter(x => x.country_listing === iso), priced = list.filter(x => x.has_price).length;
    const etf = (db?.countries || []).find(x => x.iso3 === iso);
    const bySym = Object.fromEntries((SM?.securities || []).map(x => [x.yahoo || x.ticker, x]));
    const pos = D.ok ? Object.entries(D.state?.broker?.positions || {}) : [];
    const here = pos.filter(([k]) => (bySym[k] || {}).country_listing === iso || (iso === 'USA' && !bySym[k]));
    const eq = D.ok ? D.state?.broker?.account?.equity : null;
    const val = here.reduce((t, [, p]) => t + (p.value || 0), 0);
    const sec = document.createElement('section'); sec.className = 'sect'; sec.id = 'country-links';
    sec.innerHTML = `<h2>From this economy to investments</h2><ul class="small">
      <li>Securities listed here: <a href="#/universe?c=${esc(iso)}">${list.length} in the universe</a> (${priced} with price history)${list.length ? '' : ': none in the current universe'}</li>
      <li>Country equity ETF: ${etf ? `${esc(etf.etf)} · 1 year ${M.pct(etf.returns?.['1y'], 1)} <span class="mute">(observed, ${esc(etf.bar_date || '')})</span>` : 'none mapped'}</li>
      <li>IBKR Paper account exposure: ${!D.ok ? `not available here (${esc(D.error || '')})` : here.length ? `${here.map(([k]) => `<a href="#/stock/${esc(k)}">${esc(k)}</a>`).join(', ')} · ${eq ? M.pctu(val / eq, 1) : '–'} of net liquidation by listing country (cached snapshot)` : 'no positions listed here'}</li></ul>`;
    $('#view').append(sec);
  };

})();
