"""Signal cube. Slots = the 1500 largest US common names by recovered cap each month (1962-01..end) plus S&P members (1996+).
Writes: slots (permno), cap, ret (t->t+1 and t), SIC2-group id from IndMom, S&P flag, and every usable OSAP signal as float32 raw values."""
import json, os, pickle, numpy as np, pandas as pd, polars as pl
O = '/tmp/claude-0/s/649389484484/scratchpad/v7/'; O6 = O + '../v6/'
z = np.load(O + 'crsp_rec.npz'); ym = pd.PeriodIndex(z['ym'], freq='M'); P = z['permno']; ret, cap, alive = z['ret'], z['cap'], z['alive']
nr = np.isfinite(ret).sum(1); T1 = max(i for i in range(len(ym)) if nr[i] > 2000); T0 = list(ym).index(pd.Period('1962-01')); print('last return month', ym[T1])
L = pickle.load(open(os.path.expanduser('~/.cache/macro-compass/hist/study/long_panel_1995.pkl'), 'rb')); link = json.load(open(O6 + 'permno_link_v7.json')); uni = L['uni'].astype(bool); uni.index = uni.index.to_period('M')
pi = {int(p): i for i, p in enumerate(P)}; NS = 1600; months = ym[T0:T1 + 1]; slot = np.full((len(months), NS), -1, np.int32); sp = np.zeros((len(months), NS), bool); rk = np.full((len(months), NS), 9999, np.int16)
for k, t in enumerate(range(T0, T1 + 1)):
    c = np.where(alive[t], np.nan_to_num(cap[t], nan=-1), -1); top = np.argsort(-c)[:1500]; top = top[c[top] > 0]; mem = []
    if ym[t] in uni.index: mem = sorted({pi[int(link[x])] for x in uni.columns[uni.loc[ym[t]].values] if x in link and np.isfinite(cap[t, pi[int(link[x])]])})
    ids = np.concatenate([top, np.setdiff1d(mem, top)]).astype(int)[:NS]; slot[k, :len(ids)] = ids; sp[k, :len(ids)] = np.isin(ids, mem); rk[k, :len(ids)] = (-c[ids]).argsort().argsort() + 1
ever = np.unique(slot[slot >= 0]); print('firms ever', len(ever)); g = slot >= 0; tt = np.broadcast_to(np.arange(T0, T1 + 1)[:, None], slot.shape)
def pick(a, k=0):
    o = np.full(slot.shape, np.nan, np.float32); t2 = np.minimum(tt + k, a.shape[0] - 1); o[g] = a[t2[g], slot[g]]; return o
base = dict(slot=slot, sp=sp, rk=rk, cap=pick(cap), fw=pick(ret, 1), rt=pick(ret), months=np.array([str(x) for x in months]), permno=P)
keys = pl.DataFrame({'permno': P[slot[g]].astype(np.int64), 'yyyymm': np.array([months[i].year * 100 + months[i].month for i in np.where(g)[0]], np.int64), 'pos': np.flatnonzero(g).astype(np.int64)})
SK = {'permno', 'yyyymm', 'IndMom'}; sig, cov = {}, []; D = np.lib.format.open_memmap(O + 'sig.npy', mode='w+', dtype=np.float32, shape=(330,) + slot.shape); names = []
yr = np.array([m.year for m in months]); big = (rk <= 500) & g
for f in ('Predictors', 'Placebos'):
    cols = [c for c in pl.scan_parquet(O + f + '.parquet').collect_schema().names() if c not in ('permno', 'yyyymm')]
    for i in range(0, len(cols), 24):
        ch = cols[i:i + 24]; d = pl.scan_parquet(O + f + '.parquet').select(['permno', 'yyyymm'] + ch).filter((pl.col('yyyymm') >= 196201) & pl.col('permno').is_in(P[ever].tolist())).with_columns(pl.col('permno').cast(pl.Int64), pl.col('yyyymm').cast(pl.Int64)).collect()
        j = keys.join(d, on=['permno', 'yyyymm'], how='left', maintain_order='left')
        for c in ch:
            a = np.full(slot.size, np.nan, np.float32); a[j['pos'].to_numpy()] = j[c].cast(pl.Float32).to_numpy(); a = a.reshape(slot.shape); D[len(names)] = a; names.append(c)
            e = [np.isfinite(a[(yr >= p) & (yr <= q)][big[(yr >= p) & (yr <= q)]]).mean() for p, q in ((1964, 1979), (1980, 1995), (1996, 2009), (2010, 2024))]
            cov.append([f[:4], c] + [round(float(x), 3) for x in e] + [len(np.unique(a[(yr == 2005)][np.isfinite(a[yr == 2005])]))])
        del d, j
D.flush(); im = D[names.index('IndMom')]; indg = np.full(slot.shape, -1, np.int16)
for k in range(slot.shape[0]):
    v = im[k]; ok = np.isfinite(v); u, inv = np.unique(np.round(v[ok].astype(float), 9), return_inverse=True); indg[k, ok] = inv
base['indg'] = indg; np.savez_compressed(O + 'cube.npz', **base); json.dump(names, open(O + 'signames.json', 'w'))
C = pd.DataFrame(cov, columns=['file', 'signal', 'c6479', 'c8095', 'c9609', 'c1024', 'nuniq05']); C.to_csv('../results/signal_coverage.csv', index=False)
print('usable (>=50% in 2010-24 and 1996-2009):', ((C.c1024 >= .5) & (C.c9609 >= .5)).sum(), '; also 1964-95:', ((C.c1024 >= .5) & (C.c9609 >= .5) & (C.c8095 >= .5) & (C.c6479 >= .4)).sum(), 'ind groups median', np.median([len(np.unique(x[x >= 0])) for x in indg]))
print(C[C.signal.isin(['ShortInterest', 'DelBreadth', 'REV6', 'AnalystRevision', 'EarningsSurprise', 'AnnouncementReturn', 'IdioVol3F', 'Beta', 'grcapx', 'PctAcc', 'GP', 'roaq', 'cfp', 'NetPayoutYield', 'IndMom', 'Herf'])].to_string(index=False))
