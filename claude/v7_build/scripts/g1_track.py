"""G1 gate: cap-weighted S&P 500 PIT membership (1996+) rebuilt with recovered caps/returns vs ^SP500TR, by year; panel-return cross-check; top500 pre-1996."""
import numpy as np, pandas as pd, json, pickle, os
from compass.hist import candidate as C, study as ST
O = '/tmp/claude-0/s/649389484484/scratchpad/v7/'; O6 = O + '../v6/'
z = np.load(O + 'crsp_rec.npz'); ym = pd.PeriodIndex(z['ym'], freq='M'); P = z['permno']; pi = {int(p): i for i, p in enumerate(P)}
L = pickle.load(open(os.path.expanduser('~/.cache/macro-compass/hist/study/long_panel_1995.pkl'), 'rb')); link = json.load(open(O6 + 'permno_link_v7.json'))
uni = L['uni'].astype(bool); uni.index = uni.index.to_period('M'); cols = [c for c in uni.columns if c in link]; ix = [pi[int(link[c])] for c in cols]
R = pd.DataFrame(z['ret'][:, ix], index=ym, columns=cols).reindex(uni.index); K = pd.DataFrame(z['cap'][:, ix], index=ym, columns=cols).reindex(uni.index)
rp = L['rets'].copy(); rp.index = rp.index.to_period('M'); rp = rp.reindex(index=uni.index, columns=cols)
M = uni[cols]; d = (R - rp).abs().where(M); ok = d.notna(); print('member-month return agreement (|diff|<0.5pp):', round((d < .005).where(ok).stack().mean(), 4), 'n', int(ok.sum().sum()))
bad = (d > .05).where(ok); print('share >5pp off by year', bad.groupby(bad.index.year).apply(lambda x: x.stack().mean()).round(4).to_dict())
sp = C.sp500_tr(pd.date_range('1988-01-31', '2026-10-31', freq='ME')); sp.index = sp.index.to_period('M')
k0 = K.shift(1).where(M.shift(1).fillna(False).astype(bool)); rr = R.where(R.notna(), rp); w = k0.where(rr.notna()); idx = (w * rr).sum(axis=1) / w.sum(axis=1)
old = pd.read_csv('/home/user/macro-compass/claude/v6_cond/results/g1_tracking_0.25_4.0.csv').set_index('year')['corr_cover_caps']
rows = []
for y in range(1996, 2026):
    a = idx.loc[str(y)]; b = sp.reindex(a.index); g = a.notna() & b.notna() & (w.loc[str(y)].notna().sum(axis=1) > 300)
    if g.sum() < 6: continue
    c = a[g].corr(b[g]); rows.append(dict(year=y, corr_v6=old.get(y, np.nan), corr_v7=c, ret_gap=(1 + a[g]).prod() - (1 + b[g]).prod(), name_cover=float((w.loc[str(y)].notna().sum(axis=1) / uni.loc[str(y)].sum(axis=1)).mean()), status='PASS' if c >= .98 else 'PARTIAL' if c >= .95 else 'FAIL'))
T = pd.DataFrame(rows); T.round(4).to_csv('../results/g1_tracking.csv', index=False); print(T.round(4).to_string(index=False))
V = pd.read_pickle(O + 'track.pkl'); x = V.loc['1963':'1995']; yy = pd.DataFrame({'top500_kf': x.groupby(x.index.year).apply(lambda q: q.top500.corr(q.kf_mkt)), 'all_kf': x.groupby(x.index.year).apply(lambda q: q['all'].corr(q.kf_mkt)), 'top500_sp': x.groupby(x.index.year).apply(lambda q: q.top500.corr(q.sp))}); yy.round(4).to_csv('../results/g1_tracking_pre1996.csv'); print('pre-1996 min by year', yy.min().round(4).to_dict())
