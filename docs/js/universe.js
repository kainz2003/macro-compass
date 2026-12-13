/* Global universe screener: every discovered security, with its data-coverage tier and limitations.
   Data: universe/screener.json (built by `python -m compass.universe build`). Factor scores exist only where the
   research pipeline scored the company; elsewhere the cell is blank and the tier / limitations say why. */
(function () {
  const { $, $$, esc, table, getJSON } = window.MC;
  const W = (window.MCViews = window.MCViews || {});
  const TIERS = { 1: 'Discovered', 2: 'Identifier validated', 3: 'Price history', 4: 'Fundamentals', 5: 'Research-ready', 6: 'Backtest-ready' };
  let UF = null, DATA = null;
  W.universe = async (arg, params) => {
    const v = $('#view');
    DATA = DATA || await getJSON('universe/screener.json', true);
    const cov = await getJSON('universe/coverage.json', true);
    if (!DATA) { v.innerHTML = '<h1>Global universe</h1><p class="sub">The universe file has not been built yet (python -m compass.universe build).</p>'; return; }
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
      table($('#utbl'), cols, shown, { sort: 'tier', href: r => (r.prod ? '#/stock/' + r.t : null), empty: 'No listings match these filters.' });
    };
    $$('[id^="u-"]').forEach(el => { if (el.tagName === 'BUTTON') return; el.addEventListener(el.tagName === 'SELECT' ? 'change' : 'input', () => { UF[el.id.slice(2)] = el.value; apply(); }); });
    $('#u-reset').onclick = () => { UF = { ...fresh }; location.hash = '#/universe'; W.universe(null, new URLSearchParams()); };
    apply();
  };
})();
