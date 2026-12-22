"""Macro / market states known at each month end, 1950+. CPI NSA (never revised), +1 month lag; rates, spreads: month averages known at t;
UNRATE and INDPRO: revised series, +1m lag, FLAGGED; NFCI: FLAGGED (modelled, revised). Market states from the cube itself."""
import os, json, requests, numpy as np, pandas as pd, pickle
O = '/tmp/claude-0/s/649389484484/scratchpad/v7/'; KEY = os.environ.get('FRED_API_KEY')
def fred(s):
    p = O + f'fred_{s}.json'
    if not os.path.exists(p):
        r = requests.get('https://api.stlouisfed.org/fred/series/observations', params={'series_id': s, 'api_key': KEY, 'file_type': 'json'}, timeout=60); r.raise_for_status(); json.dump(r.json()['observations'], open(p, 'w'))
    d = pd.DataFrame(json.load(open(p))); v = pd.to_numeric(d.value, errors='coerce'); v.index = pd.PeriodIndex(pd.to_datetime(d.date), freq='M'); return v.groupby(level=0).last()
ix = pd.period_range('1925-01', '2026-11', freq='M'); g = lambda s: fred(s).reindex(ix); yoy = lambda x: (x / x.shift(12) - 1) * 100; M = pd.DataFrame(index=ix); meta = []
for k, s, l in (('infl', 'CPIAUCNS', 1), ('core', 'CPILFENS', 1), ('ppi', 'PPIACO', 1), ('wage', 'AHETPI', 1)): 
    try: M[k] = yoy(g(s)).shift(l); meta.append((k, s, 'NSA/not revised' if s != 'AHETPI' and s != 'PPIACO' else 'revised within months, +1m lag'))
    except Exception as e: meta.append((k, s, 'FAILED ' + str(e)[:60].split('?')[0]))
for k, s, l, n in (('bei5', 'T5YIE', 0, 'market'), ('expinf', 'EXPINF10YR', 1, 'model, revised FLAG'), ('mich', 'MICH', 1, 'survey'), ('gs10', 'GS10', 0, 'market'), ('tb3', 'TB3MS', 0, 'market'), ('aaa', 'AAA', 0, 'market'), ('baa', 'BAA', 0, 'market'), ('nfci', 'NFCI', 0, 'revised FLAG'), ('un', 'UNRATE', 1, 'revised slightly FLAG'), ('ip', 'INDPRO', 1, 'revised FLAG'), ('vix', 'VIXCLS', 0, 'market')):
    try: M[k] = g(s).shift(l); meta.append((k, s, n))
    except Exception as e: meta.append((k, s, 'FAILED ' + str(e)[:60].split('?')[0]))
KF = pickle.load(open('/tmp/claude-0/s/649389484484/scratchpad/fac/data/all.pkl', 'rb'))['KF']; ff = list(KF['F-F_Research_Data_Factors_CSV'].values())[0].copy(); ff.index = pd.PeriodIndex(ff.index, freq='M'); mk = (ff['Mkt-RF'] + ff['RF']).reindex(ix)
M['rate'] = M.gs10; M['d_rate'] = M.gs10 - M.gs10.shift(12); M['term'] = M.gs10 - M.tb3; M['credit'] = M.baa - M.aaa; M['d_un'] = M.un - M.un.shift(12); M['real'] = M.gs10 - M.infl; M['d_infl'] = M.infl - M.infl.shift(12)
M['vol'] = mk.rolling(12).std() * np.sqrt(12) * 100; M['trend'] = (1 + mk).rolling(12).apply(np.prod, raw=True) - 1
m6 = pd.read_pickle(O + '../v6/macro.pkl'); m6.index = m6.index.to_period('M'); M['cape'] = m6['CAPE'].reindex(ix).ffill(limit=40)
M['rf'] = ff['RF'].reindex(ix); M['mkt'] = mk
M.to_pickle(O + 'states.pkl'); T = pd.DataFrame(meta, columns=['state', 'fred_id', 'pit']); T['first'] = [str(M[k].first_valid_index()) if k in M else None for k in T.state]; T.to_csv('../results/g5_states.csv', index=False); print(T.to_string(index=False)); print('CAPE last fresh', m6['CAPE'].last_valid_index(), 'RF last', ff.index[-1])
E = pickle.load(open('/tmp/claude-0/s/649389484484/scratchpad/fac/data/all.pkl', 'rb'))['ETF']; me_ = KF['Portfolios_Formed_on_ME_CSV']; print(type(E), list(getattr(E, 'columns', E if isinstance(E, dict) else []))[:40]); d = list(me_.values())[0]; print(list(d.columns)); 
V = pd.read_pickle(O + 'track.pkl'); d = d.copy(); d.index = pd.PeriodIndex(d.index, freq='M'); mid = d.iloc[:, [i for i, c in enumerate(d.columns) if 'Med' in c or 'Mid' in c][0]]; sc = 100 if mid.abs().max() > 2 else 1
x = pd.DataFrame({'mid': V.mid, 'kf': mid / sc}).dropna(); print('MID vs KF middle-40% size portfolio by era', {a: (round(x.loc[a:b].mid.corr(x.loc[a:b].kf), 4), round((x.loc[a:b].mid - x.loc[a:b].kf).mean() * 12, 4)) for a, b in (('1963', '1995'), ('1996', '2009'), ('2010', '2025'))}, 'min yearly corr 1996+', round(x.loc['1996':'2025'].groupby(x.loc['1996':'2025'].index.year).apply(lambda q: q.mid.corr(q.kf)).min(), 4))
