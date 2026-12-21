"""v5_search data cache: raw S&P features (S1/C), S2 long price panel features, U2 Russell analog panel, factors.
Writes only to scratch (v5/). Reads cached inputs; never touches production caches."""
import pickle, re, numpy as np, pandas as pd
from compass.hist import study as ST, interact as I, candidate as C
S = '/tmp/claude-0/s/649389484484/scratchpad/'; O = S + 'v5/'
P = pickle.load(open(S + 'P_jb.pkl', 'rb')); F = pickle.load(open(S + 'F.pkl', 'rb'))
me, uni = P['me'], P['uni']
# --- raw (un-ranked) v4 features, same construction as candidate.features lines 43-49
pt = ST.pit_table(P['cmap'], P['ever'], me)
raw = ST.price_factors(P['adj'], me) | ST.fundamental_factors(pt, P['close'], P['adj'], me)
raw = {k: v.reindex(columns=uni.columns) for k, v in raw.items()}
px = I.pit_extra(P['cmap'], P['ever'], me)
raw |= {k: v.reindex(columns=uni.columns) for k, v in I.extra_features(pt, px, raw, me).items()}
mcap = raw.pop('_mcap')
fw1 = ST.forward_returns(P['rets'], P['delist'], 1).reindex(index=me, columns=uni.columns)
fw3 = ST.forward_returns(P['rets'], P['delist'], 3).reindex(index=me, columns=uni.columns)
vol12 = P['rets'].reindex(index=me, columns=uni.columns).rolling(12, min_periods=9).std()
pickle.dump({'raw': raw, 'mcap': mcap, 'fw1': fw1, 'fw3': fw3, 'vol12': vol12, 'tb': C.tbill(me), 'sp': C.sp500_tr(me)}, open(O + 's1raw.pkl', 'wb'))
# --- S2: long S&P price panel 1995+
L = pickle.load(open(ST.store.path('study', 'long_panel_1995.pkl'), 'rb'))
pf = ST.price_factors(L['adj'], L['me'])
lw1 = ST.forward_returns(L['rets'], L['delist'], 1).reindex(index=L['me'], columns=L['uni'].columns)
lw3 = ST.forward_returns(L['rets'], L['delist'], 3).reindex(index=L['me'], columns=L['uni'].columns)
lvol = L['rets'].rolling(12, min_periods=9).std()
m = L['adj'].resample('ME').last().reindex(L['me'])
pickle.dump({'R': pf, 'uni': L['uni'], 'fw1': lw1, 'fw3': lw3, 'vol12': lvol, 'rets': L['rets'], 'px': m,
             'tb': C.tbill(L['me']), 'sp': C.sp500_tr(L['me'])}, open(O + 's2.pkl', 'wb'))
# --- U2: Russell 3000 PIT ex-S&P 500 members (CIK match against P_jb PIT membership)
cols = ['Ticker', 'm', 'cik', 'mcap', 'fwd', 'sic', 'ret', 'bm', 'ep', 'roa', 'gpa', 'ag', 'accr', 'mom12_1', 'rev1', 'vol3',
        'fscore', 'buyback', 'shares', 'shares12', 'ins3', 'nbuy', 'dvol']
u = pd.read_parquet(S + 'sc2/features.parquet', columns=cols)
u['date'] = u['m'].dt.to_timestamp('M') if hasattr(u['m'], 'dt') else pd.PeriodIndex(u['m'], freq='M').to_timestamp('M')
cik_lab = {int(v['cik']): k for k, v in P['cmap'].items() if v.get('cik')}
spm = uni.reindex(pd.DatetimeIndex(sorted(u['date'].unique())), method='ffill').fillna(False)
lab = u['cik'].map(lambda c: cik_lab.get(int(c)) if pd.notna(c) else None)
insp = np.array([bool(spm.at[d, l]) if (l is not None and l in spm.columns) else False for d, l in zip(u['date'], lab)])
u = u[~insp].copy()
u['issue'] = np.log(u['shares'] / u['shares12'])                          # OSAP share issuance (12 m change in shares)
u['payout'] = u['buyback'].replace([np.inf, -np.inf], np.nan) / u['mcap']  # buyback yield
u['ins_cluster'] = (u['nbuy'] >= 2).astype(float)                          # >=2 distinct insider open-market buys in 3 m
u['ff12'] = u['sic'].map(lambda s: I.ff12(int(s)) if pd.notna(s) else None)
u = u.drop_duplicates(['date', 'Ticker'])
W = {c: u.pivot(index='date', columns='Ticker', values=c) for c in
     ['mcap', 'fwd', 'ret', 'bm', 'ep', 'roa', 'gpa', 'ag', 'accr', 'mom12_1', 'rev1', 'vol3', 'fscore', 'payout', 'issue', 'ins_cluster', 'dvol']}
ind = u.groupby('Ticker')['ff12'].agg(lambda s: s.dropna().iloc[-1] if s.notna().any() else None)
pickle.dump({'W': W, 'ind': ind, 'n_removed_sp': int(insp.sum())}, open(O + 'u2.pkl', 'wb'))
print('ok', len(raw), mcap.shape, L['uni'].shape, W['fwd'].shape, int(insp.sum()))
