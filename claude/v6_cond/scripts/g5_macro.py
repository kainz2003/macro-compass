"""G5: point-in-time monthly macro/market-state panel (scratch v6/macro.pkl) + availability table (results/g5_macro.csv).
Market series (rates, spreads, VIX, oil, USD): month-end value, known at t. Monthly macro (CPI, INDPRO, claims, M2, NFCI):
first-release (ALFRED) where available, else revised value lagged one extra month and flagged."""
import os, io, json, gzip, zipfile, numpy as np, pandas as pd, requests
S = '/tmp/claude-0/s/649389484484/scratchpad/'; O = S + 'v6/'; RD = '/home/user/macro-compass/claude/v6_cond/results/'
H = os.path.expanduser('~/.cache/macro-compass/hist/')
KEY = os.environ.get('FRED_API_KEY')


def fred(sid, vint=False):
    p = O + f'fred_{sid}{"_first" if vint else ""}.json'
    if not os.path.exists(p):
        prm = {'series_id': sid, 'api_key': KEY, 'file_type': 'json'}
        if vint:
            prm |= {'realtime_start': '1776-07-04', 'realtime_end': '9999-12-31'}
        r = requests.get('https://api.stlouisfed.org/fred/series/observations', params=prm, timeout=90)
        r.raise_for_status(); json.dump(r.json()['observations'], open(p, 'w'))
    ob = json.load(open(p)); d = pd.DataFrame(ob)
    d['value'] = pd.to_numeric(d['value'], errors='coerce'); d['date'] = pd.to_datetime(d['date'])
    if vint:   # first release: earliest realtime_start per observation date; known from that date
        d['rt'] = pd.to_datetime(d['realtime_start'].replace('1776-07-04', None), errors='coerce')
        d = d.sort_values('rt').groupby('date').first()
        return d['value'], d['rt']
    return d.set_index('date')['value'], None


me = pd.date_range('1925-12-31', '2026-11-30', freq='ME')
out, meta = {}, []
MKT = {'GS10': 'GS10', 'TB3MS': 'TB3MS', 'AAA': 'AAA', 'BAA': 'BAA', 'VIXCLS': 'VIXCLS', 'VXOCLS': 'VXOCLS', 'WTI': 'WTISPLC',
       'TWEXB': 'TWEXBMTH', 'DTWEXBGS': 'DTWEXBGS', 'T10Y3M': 'T10Y3M', 'NFCI': 'NFCI'}
for k, sid in MKT.items():
    s, _ = fred(sid); m = s.resample('ME').last().reindex(me)
    if k in ('GS10', 'TB3MS', 'AAA', 'BAA', 'WTI', 'TWEXB'):   # monthly averages dated the 1st: known at month end
        m = s.resample('ME').last().reindex(me)
    out[k] = m; meta.append({'series': k, 'fred_id': sid, 'start': str(s.dropna().index.min().date()), 'pit': 'market (known at t)'})
for k, sid in {'CPI': 'CPIAUCSL', 'INDPRO': 'INDPRO', 'M2': 'M2SL', 'ICSA': 'ICSA', 'UNRATE': 'UNRATE'}.items():
    try:
        v, rt = fred(sid, vint=True); kn = pd.Series(v.values, index=rt.values).dropna().sort_index()
        kn = kn[~kn.index.duplicated(keep='last')]
        m = kn.reindex(kn.index.union(me)).ffill().reindex(me)        # latest first-release value known by month end
        # convert to "value of the latest observation known" -> need the observation date as well for yoy: use obs-level yoy
        obs = pd.DataFrame({'v': v, 'rt': rt}).dropna(); obs['yoy'] = obs['v'] / obs['v'].shift(12) - 1
        y = pd.Series(obs['yoy'].values, index=obs['rt'].values).dropna().sort_index(); y = y[~y.index.duplicated(keep='last')]
        out[k] = m; out[k + '_yoy'] = y.reindex(y.index.union(me)).ffill().reindex(me)
        meta.append({'series': k, 'fred_id': sid, 'start': str(v.dropna().index.min().date()), 'pit': f'ALFRED first release from {rt.min().date()}'})
    except Exception as e:
        s, _ = fred(sid); m = s.resample('ME').last().shift(1).reindex(me)
        out[k] = m; out[k + '_yoy'] = (m / m.shift(12) - 1)
        meta.append({'series': k, 'fred_id': sid, 'start': str(s.dropna().index.min().date()), 'pit': 'REVISED, +1m lag (look-ahead risk)', 'err': str(e)[:80]})
for k in ('USREC',):
    s, _ = fred(k); out[k] = s.resample('ME').last().reindex(me)
    meta.append({'series': k, 'fred_id': k, 'start': str(s.index.min().date()), 'pit': 'NBER dates are announced with long lags: diagnostics only (look-ahead)'})
# Shiller CAPE (Yale) and Welch-Goyal
try:
    r = requests.get('http://www.econ.yale.edu/~shiller/data/ie_data.xls', timeout=90); r.raise_for_status()
    x = pd.read_excel(io.BytesIO(r.content), sheet_name='Data', skiprows=7)
    x = x[pd.to_numeric(x['Date'], errors='coerce').notna()]
    d = x['Date'].astype(float); yr = d.astype(int); mo = ((d - yr) * 100).round().astype(int).clip(1, 12)
    x.index = pd.to_datetime(dict(year=yr, month=mo, day=1)) + pd.offsets.MonthEnd(0)
    cape = pd.to_numeric(x['CAPE'], errors='coerce')
    out['CAPE'] = cape.reindex(me).shift(1)      # earnings lag: CAPE uses lagged earnings; extra month for safety
    out['SH_GS10'] = pd.to_numeric(x['Rate GS10'], errors='coerce').reindex(me)
    meta.append({'series': 'CAPE', 'fred_id': 'Shiller ie_data', 'start': str(cape.dropna().index.min().date()), 'pit': '+1m lag; earnings are revised (some look-ahead)'})
except Exception as e:
    meta.append({'series': 'CAPE', 'fred_id': 'Shiller ie_data', 'start': None, 'pit': 'NOT AVAILABLE: ' + str(e)[:80]})
try:
    r = requests.get('https://docs.google.com/spreadsheets/d/1OIZg6htTK60wtnCVXvxAujvG1aKEOVYv/export?format=xlsx', timeout=90); r.raise_for_status()
    w = pd.read_excel(io.BytesIO(r.content), sheet_name='Monthly'); w.index = pd.to_datetime(w['yyyymm'].astype(str), format='%Y%m') + pd.offsets.MonthEnd(0)
    for c in ('b/m', 'ntis', 'tbl', 'lty', 'infl', 'svar', 'dfy'):
        if c in w:
            out['WG_' + c.replace('/', '')] = pd.to_numeric(w[c], errors='coerce').reindex(me).shift(1)
    meta.append({'series': 'Welch-Goyal', 'fred_id': 'Goyal monthly', 'start': str(w.index.min().date()), 'pit': '+1m lag; revised data'})
except Exception as e:
    meta.append({'series': 'Welch-Goyal', 'fred_id': 'Goyal monthly', 'start': None, 'pit': 'NOT AVAILABLE: ' + str(e)[:80]})
M = pd.DataFrame(out)
# derived state variables (all known at t)
M['term'] = M['GS10'] - M['TB3MS']; M['credit'] = M['BAA'] - M['AAA']; M['infl'] = M['CPI_yoy'] * 100
M['real'] = M['GS10'] - M['infl']; M['d_real'] = M['real'] - M['real'].shift(12)
M['vol'] = M['VIXCLS'].fillna(M['VXOCLS'] * 0.9)          # VXO (S&P 100) before 1990 scaled to the VIX level (overlap ratio ~0.9)
pd.to_pickle(M, O + 'macro.pkl')
A = pd.DataFrame(meta); A['months_1996_2026'] = [int(M[c].loc['1996':].notna().sum()) if c in M else 0 for c in A['series']]
A.to_csv(RD + 'g5_macro.csv', index=False); print(A.to_string(index=False))
