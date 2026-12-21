"""build evaluation contexts S1/C (P_jb), S2 (long panel), U2 (Russell ex-S&P) + regime exposures; cached to v5/ctx.pkl"""
import pickle, numpy as np, pandas as pd
from compass.hist import study as ST, interact as I, candidate as C
from v5lib import O, S, cost_bp

def byp(x, me):
    """align a monthly series/frame to trading-day month ends by calendar month"""
    x = x.copy(); x.index = pd.DatetimeIndex(x.index).to_period('M')
    x = x[~x.index.duplicated(keep='last')].reindex(me.to_period('M')); x.index = me; return x

def regime(daily_adj, uni_m, me):
    m = byp(daily_adj.resample('ME').last(), me); u = uni_m.reindex(index=me, columns=m.columns).fillna(False).astype(bool)
    br = (m > m.rolling(10, min_periods=10).mean()).where(u & m.notna()).mean(axis=1)
    r = daily_adj.pct_change(fill_method=None)
    ac = {}
    for t in me:
        cols = u.columns[u.loc[t].values]
        x = r.loc[:t, r.columns.intersection(cols)].iloc[-63:].dropna(axis=1, thresh=55)
        if x.shape[1] < 30: continue
        sd = x.std(); n = x.shape[1]; ve = x.mean(axis=1).var()
        ac[t] = (n * n * ve - (sd ** 2).sum()) / (sd.sum() ** 2 - (sd ** 2).sum())
    ac = pd.Series(ac).reindex(me)
    hi = ac > ac.rolling(60, min_periods=24).quantile(0.8).shift(1)
    return {'exp_breadth': pd.Series(np.where(br < 0.4, 0.5, 1.0), index=me), 'exp_corr': pd.Series(np.where(hi, 0.5, 1.0), index=me),
            '_breadth': br, '_corr': ac}

A = pickle.load(open(S + 'fac/data/all.pkl', 'rb'))['FR']
def ser(x):
    x = x.copy(); ix = x.index; ix = ix.to_timestamp() if isinstance(ix, pd.PeriodIndex) else pd.to_datetime(ix); x.index = ix.to_period('M').to_timestamp('M'); return x.astype(float)
cs = ser(A['BAA']) - ser(A['GS10'])
z = (cs - cs.rolling(36, min_periods=36).mean()) / cs.rolling(36, min_periods=36).std()
cred = {'exp_credit_c': 1 - z.clip(0, 2) / 4, 'exp_credit_b': pd.Series(np.where(z > 1, 0.5, 1.0), index=z.index)}

P = pickle.load(open(S + 'P_jb.pkl', 'rb')); F = pickle.load(open(S + 'F.pkl', 'rb')); d = pickle.load(open(O + 's1raw.pkl', 'rb'))
mask, ind = F['mask'], F['ind']
c1 = {'mask': mask, 'ind': ind, 'mcap': d['mcap'].reindex_like(mask), 'fw1': d['fw1'].where(mask), 'vol12': d['vol12'], 'tb': d['tb'], 'sp': d['sp'], 'bear': F['bear']}
c1['y1'] = I.ind_relative(c1['fw1'], ind); c1['y3'] = I.ind_relative(d['fw3'].where(mask), ind); c1['bp'] = cost_bp(c1)
c1 |= regime(P['adj'], P['uni'], P['me']) | {k: byp(v, P['me']) for k, v in cred.items()}

L = pickle.load(open(O + 's2.pkl', 'rb'))
me2 = L['uni'].index; m2 = L['uni'].astype(bool) & L['rets'].reindex(columns=L['uni'].columns).notna()
ind2 = pd.Series('ALL', index=m2.columns)
fw = L['fw1'].where(m2)
ew = L['rets'].where(m2).mean(axis=1); bear2 = ((1 + ew).rolling(24).apply(np.prod, raw=True) - 1) < 0
c2 = {'mask': m2, 'ind': ind2, 'mcap': None, 'fw1': fw, 'vol12': L['vol12'], 'tb': L['tb'], 'sp': L['sp'], 'bear': bear2,
      'y1': fw.sub(fw.mean(axis=1), axis=0), 'y3': L['fw3'].where(m2).sub(L['fw3'].where(m2).mean(axis=1), axis=0), 'R': L['R']}
c2['bp'] = cost_bp(c2)
Lraw = pickle.load(open(ST.store.path('study', 'long_panel_1995.pkl'), 'rb'))
c2 |= regime(Lraw['adj'], L['uni'], me2) | {k: byp(v, me2) for k, v in cred.items()}

U = pickle.load(open(O + 'u2.pkl', 'rb')); W = {k: v.loc[:, v.columns.notna()] for k, v in U['W'].items()}; me3 = W['fwd'].index
m3 = W['mcap'].notna() & W['mcap'].gt(0)
ind3 = U['ind']
f3 = W['fwd'].where(m3)
y3r = ((1 + W['fwd']) * (1 + W['fwd'].shift(-1)) * (1 + W['fwd'].shift(-2)) - 1).where(m3)
ew3 = W['ret'].where(m3).mean(axis=1); bear3 = ((1 + ew3).rolling(24).apply(np.prod, raw=True) - 1) < 0
c3 = {'mask': m3, 'ind': ind3, 'mcap': W['mcap'], 'fw1': f3, 'vol12': W['ret'].rolling(12, min_periods=9).std(),
      'tb': C.tbill(me3), 'sp': C.sp500_tr(me3), 'bear': bear3, 'W': W}
c3['y1'] = I.ind_relative(f3, ind3); c3['y3'] = I.ind_relative(y3r, ind3); c3['bp'] = cost_bp(c3)
c3 |= {k: byp(c1[k], me3) for k in ('exp_breadth', 'exp_corr')} | {k: byp(v, me3) for k, v in cred.items()}
for c in (c1, c2, c3):   # portfolio return at t covers t->t+1: align month-t benchmark/T-bill series to t+1
    c['sp'] = c['sp'].shift(-1); c['tb'] = c['tb'].shift(-1)
pickle.dump({'S1': c1, 'S2': c2, 'U2': c3}, open(O + 'ctx.pkl', 'wb'))
print({n: {k: float(c[k].mean()) for k in ('exp_breadth', 'exp_corr', 'exp_credit_c', 'exp_credit_b')} for n, c in (('S1', c1), ('S2', c2), ('U2', c3))})
print('ctx', mask.shape, m2.shape, m3.shape, int(m3.sum(axis=1).median()), float(bear2.loc['1996':'2015'].mean()), float(bear3.mean()))
