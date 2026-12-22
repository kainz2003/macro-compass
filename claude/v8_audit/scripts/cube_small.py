"""Small-cap cube for holdout H3 (slots: eligible cap ranks 1001-3500, so lags survive moves in and out of 1501-3000). Same sources and rules as v7 cube.py; prints coverage only, never returns."""
import json, os, numpy as np, pandas as pd, polars as pl
S0 = '/tmp/claude-0/s/649389484484/scratchpad/'; O = S0 + 'v7/'; D_ = S0 + 'v7s/'; os.makedirs(D_, exist_ok=True); os.makedirs(S0 + 'v8s', exist_ok=True)
z = np.load(O + 'crsp_rec.npz'); ym = pd.PeriodIndex(z['ym'], freq='M'); P = z['permno']; ret, cap, alive = z['ret'], z['cap'], z['alive']; big = np.load(O + 'cube.npz'); months = pd.PeriodIndex(big['months'], freq='M'); T0 = list(ym).index(months[0]); elig = np.isfinite(ret).sum(0) > 0; NS = 2500
slot = np.full((len(months), NS), -1, np.int32); rk = np.full((len(months), NS), 10 ** 6, np.int64)
for k in range(len(months)):
    c = np.where(alive[T0 + k] & elig, np.nan_to_num(cap[T0 + k], nan=-1), -1); o = np.argsort(-c, kind='stable'); o = o[c[o] > 0][1000:3500]; slot[k, :len(o)] = o; rk[k, :len(o)] = np.arange(1001, 1001 + len(o))
g = slot >= 0; tt = np.broadcast_to(np.arange(T0, T0 + len(months))[:, None], slot.shape)
def pick(a, k=0): o = np.full(slot.shape, np.nan, np.float32); o[g] = a[np.minimum(tt + k, a.shape[0] - 1)[g], slot[g]]; return o
names = ['PctAcc', 'cfp', 'EP', 'ShareIss1Y', 'NetPayoutYield', 'PayoutYield', 'GP', 'Mom12m', 'roaq', 'CBOperProf', 'BM', 'BetaFP', 'IdioVol3F', 'BookLeverage', 'VarCF', 'IdioVolCAPM', 'IndMom']
keys = pl.DataFrame({'permno': P[slot[g]].astype(np.int64), 'yyyymm': np.array([m.year * 100 + m.month for m in months])[np.where(g)[0]].astype(np.int64), 'pos': np.flatnonzero(g).astype(np.int64)}); A = {}
for f in ('Predictors', 'Placebos'):
    ch = [c for c in names if c in pl.scan_parquet(O + f + '.parquet').collect_schema().names() and c not in A]
    if not ch: continue
    d = pl.scan_parquet(O + f + '.parquet').select(['permno', 'yyyymm'] + ch).with_columns(pl.col('permno').cast(pl.Int64), pl.col('yyyymm').cast(pl.Int64)).filter(pl.col('yyyymm') >= 196201).collect(); j = keys.join(d, on=['permno', 'yyyymm'], how='left', maintain_order='left')
    for c in ch: a = np.full(slot.size, np.nan, np.float32); a[j['pos'].to_numpy()] = j[c].cast(pl.Float32).to_numpy(); A[c] = a.reshape(slot.shape)
np.save(D_ + 'sig.npy', np.stack([A[n] for n in names])); json.dump(names, open(D_ + 'signames.json', 'w'))
BI = np.load(O + 'sig.npy', mmap_mode='r')[json.load(open(O + 'signames.json')).index('IndMom')]; BS = np.load(O + 'sector.npy'); vote = np.zeros((len(P), 12), np.float32); sec = np.full(slot.shape, -1, np.int8)   # sector: industry group -> sector map taken month by month from the large-cap cube
for t in range(len(months)):
    k = np.isfinite(BI[t]) & (BS[t] >= 0); m = pd.crosstab(np.round(BI[t][k].astype(float), 6), BS[t][k]); mp = m.idxmax(axis=1).to_dict() if len(m) else {}; s = np.where(g[t] & np.isfinite(A['IndMom'][t]))[0]; v = np.array([mp.get(x, -1) for x in np.round(A['IndMom'][t, s].astype(float), 6)]); ok = v >= 0; sec[t, s[ok]] = v[ok]; np.add.at(vote, (slot[t, s[ok]], v[ok]), 1)
lab = np.where(vote.sum(1) > 0, vote.argmax(1), 11); direct = (sec[g] >= 0).mean(); sec = np.where(g, lab[np.maximum(slot, 0)], -1).astype(np.int8); np.save(D_ + 'sector.npy', sec)
np.savez_compressed(D_ + 'cube.npz', slot=slot, sp=np.zeros(slot.shape, bool), rk=rk, cap=pick(cap), fw=pick(ret, 1), rt=pick(ret), months=big['months'], permno=P, indg=np.full(slot.shape, -1, np.int16))
for f in ('states.pkl', 'crsp_rec.npz'):
    if not os.path.exists(D_ + f): os.symlink(O + f, D_ + f)
q = (rk > 1500) & (rk <= 3000) & (np.array([m.year for m in months]) >= 1996)[:, None]; print('H3 firm-months', int(q.sum()), 'names per month', round(q.sum(1)[q.sum(1) > 0].mean()), 'sector direct match', round(float(direct), 2), 'coverage', {n: round(float(np.isfinite(A[n][q]).mean()), 2) for n in names})
