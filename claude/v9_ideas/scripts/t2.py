"""Tier 2 ideas."""
from v9lib import *; from scipy.cluster.hierarchy import linkage, fcluster; from scipy.spatial.distance import squareform
r1 = rt; memR = {}
def hist(k=36):
    if k not in memR:
        a = [np.asarray(rt, np.float32)]
        for _ in range(k - 1): a.append(lagk(a[-1], 1))
        memR[k] = np.stack(a)
    return memR[k]
add('ref', 'L4 itself', 'reference', lambda u, e: (line('L4', u), {}), True); add('ref', 'C5 itself', 'reference', lambda u, e: (line('C5', u), {}), True)
# 5 agreement
def votes(u): return sum((np.asarray(x) >= .9).astype(int) for x in (line('T3', u), line('L4', u), line('C5', u), base8('T3p', u)))
add(5, 'T3, double weight where 3+ scorers agree', 'agreement', lambda u, e: (line('T3', u), dict(mult=1. + (votes(u) >= 3)))); add(5, 'double weight, list = names with 2+ votes', 'agreement', lambda u, e: (line('T3', u) + .5 * (votes(u) >= 2), dict(mult=1. + (votes(u) >= 3), N=np.array([max(20, (votes(u)[t] >= 2).sum()) for t in range(NT)])))); add(5, 'only names with 3+ votes', 'agreement', lambda u, e: (line('T3', u) + (votes(u) >= 3), dict(N=np.array([max(10, (votes(u)[t] >= 3).sum()) for t in range(NT)]))))
# 9 persistence gate
def gate(u, m):
    s = np.asarray(line('T3', u)); ok = s >= .6; x = ok.astype(np.float32)
    for _ in range(m - 1): x = np.nan_to_num(lagk(x, 1)); ok &= x > 0
    top = np.where(UN[u], s >= .8, False); f = (top & ok).sum(1) / np.maximum(top.sum(1), 1); return ok, f
for m in (3, 6, 12): add(9, f'{m} months in top 40%, rest in index', 'persistence', lambda u, e, m=m: (np.where(gate(u, m)[0], line('T3', u), np.nan), dict(N=np.maximum((np.where(UN[u], line('T3', u), 0) >= .8).sum(1) * gate(u, m)[1], 10).astype(int), active=gate(u, m)[1])))
# 14 correlation clusters
@memo
def clus(u, C, k):
    s = np.asarray(line('T3', u)); d = np.zeros(slot.shape, bool); HR = hist(36)
    for t in range(mi['1963-06'], NT):
        if months[t].month % 3: d[t] = False; continue
        c = np.where(UN[u][t] & (np.nan_to_num(s[t]) >= .6))[0]
        if len(c) < C * 2: continue
        X = HR[:, t, c]; X = np.where(np.isfinite(X), X, np.nanmean(X, 1, keepdims=True)); R_c = np.corrcoef(np.nan_to_num(X - X.mean(1, keepdims=True)).T); D = np.clip(1 - np.nan_to_num(R_c), 0, 2); np.fill_diagonal(D, 0); cl = fcluster(linkage(squareform(D, checks=False), 'average'), C, 'maxclust'); rk1 = pd.Series(-s[t, c]).groupby(cl).rank(method='first').values; d[t, c[rk1 > k]] = True
    return d
def cl_(a): clus(*a)
for C, k in ((20, 8), (20, 5), (40, 4)): add(14, f'{C} clusters, at most {k} names each', 'correlation cluster', lambda u, e, C=C, k=k: (line('T3', u), dict(drop=np.asarray(clus(u, C, k), bool))))
# 21 trade when the rank has moved a lot (monthly look)
for n in ('T3', 'L4'):
    for b in (.2, .3, .4): add(21, f'{n}, monthly look, sell only {b:.0%} below the cut', 'event refresh', lambda u, e, n=n, b=b: (line(n, u), dict(reb=1, buf=b)))
# 24 speeds
def avg(x, k):
    a, y = [np.asarray(x, float)], x
    for _ in range(k - 1): y = lagk(y, 1); a.append(y)
    return np.nanmean(np.stack(a), 0)
for k in (3, 6): add(24, f'T3 averaged over {k} months', 'speed', lambda u, e, k=k: (np.where(np.isfinite(line('T3', u)), avg(line('T3', u), k), np.nan), {}))
add(24, 'T3 averaged over 6 months 80% + fresh momentum 20%', 'speed', lambda u, e: (blend(np.where(np.isfinite(line('T3', u)), avg(line('T3', u), 6), np.nan), part('Mom12m', u), w=[.8, .2], u=u), {}))
# 26 hold longer (tax clock)
for b in (.4, .6): add(26, f'T3, sell only {b:.0%} below the cut', 'holding period', lambda u, e, b=b: (line('T3', u), dict(buf=b)))
# 33 breadth of improvement
IMP = dict(ChangeRoA=1, ChPM=1, ChAssetTurnover=1, pchcurrat=1, DelLTI=-1, ShareIss1Y=-1, PctAcc=-1); 
@memo
def breadth(): a = np.stack([np.where(np.isfinite(raw(k)), (raw(k) * s > 0).astype(float), np.nan) for k, s in IMP.items()]); return np.where(np.isfinite(a).sum(0) >= 4, np.nanmean(a, 0), np.nan)
cheap = lambda u: part('BM', u) >= .6; nb = lambda: np.nan_to_num(breadth(), nan=.5)
add(33, 'drop cheap names with under half improving', 'breadth of improvement', lambda u, e: (line('T3', u), dict(drop=cheap(u) & (nb() < .5)))); add(33, 'drop all names with under 40% improving', 'breadth of improvement', lambda u, e: (line('T3', u), dict(drop=nb() < .4)))
for w in (.15, .3): add(33, f'T3 + breadth {w:.0%}', 'breadth of improvement', lambda u, e, w=w: (blend(line('T3', u), rk_(np.round(breadth(), 4), u), w=[1 - w, w], u=u), {}), True)
# 35 no new purchase right after a jump
def jump(n, u, x): s = np.asarray(line(n, u)); old = np.nan_to_num(lagk(s, 3)) >= .8; return (np.nan_to_num(rt) > x) & ~old
for n in ('T3', 'L4'):
    for x in (.1, .2, .3): add(35, f'{n}, no new name up more than {x:.0%} last month', 'entry filter', lambda u, e, n=n, x=x: (line(n, u), dict(drop=jump(n, u, x))))
# 37 Merton distance to default (naive form)
@memo
def dd_():
    F = np.clip(raw('Leverage'), 0, 50) * .6; sE = np.clip(raw('RealizedVol') * 252 ** .5, .08, 3); sV = sE / (1 + F) + F / (1 + F) * (.05 + .25 * sE); mu = np.clip(np.nan_to_num(sig('Mom12m')), -.5, .5); return np.where(F > 0, (np.log((1 + F) / np.maximum(F, 1e-3)) + mu - .5 * sV ** 2) / sV, np.nan)
low = lambda u, q: np.nan_to_num(rank_pct(np.round(dd_(), 4), UN[u]), nan=.5) <= q
add(37, 'drop weakest 10% by distance to default', 'distress', lambda u, e: (line('T3', u), dict(drop=low(u, .1)))); add(37, 'drop weakest 25%', 'distress', lambda u, e: (line('T3', u), dict(drop=low(u, .25)))); add(37, 'drop weakest 25% among cheap names', 'distress', lambda u, e: (line('T3', u), dict(drop=low(u, .25) & cheap(u)))); add(37, 'T3 + distance 20%', 'distress', lambda u, e: (blend(line('T3', u), rk_(np.round(dd_(), 4), u), w=[.8, .2], u=u), {}), True)
# 42 stock compensation (XBRL, 2010+; earlier eras unchanged)
FP = pickle.load(open(BIG + '../F.pkl', 'rb'))
@memo
def sbcp():
    df = FP['R']['sbc']; link = json.load(open(O6 + 'permno_link_v7.json')); a = np.full(slot.shape, np.nan, np.float32); r = {str(m): i for i, m in enumerate(pd.DatetimeIndex(df.index).to_period('M'))}; ci = {}; [ci.setdefault(int(link.get(t, -1)), []).append(j) for j, t in enumerate(df.columns)]; V = df.values.astype(float)
    for t in range(mi['2010-06'], NT):
        if str(months[t]) in r:
            for s in np.where(sp[t])[0]:
                q = [V[r[str(months[t])], j] for j in ci.get(int(permno[slot[t, s]]), []) if np.isfinite(V[r[str(months[t])], j])]
                if q: a[t, s] = q[-1]
    return a
lowpay = lambda: rk_(np.round(SBS * np.asarray(sbcp(), float), 6), 'SP'); SBS = 1
for nm, f in (('low stock pay 30%', lambda: lowpay()), ('earnings yield and low stock pay 30%', lambda: rk_(np.round(.5 * part('EP', 'SP') + .5 * np.nan_to_num(lowpay(), nan=.5), 6), 'SP')), ('cash yield and low stock pay 30%', lambda: rk_(np.round(.5 * part('cfp', 'SP') + .5 * np.nan_to_num(lowpay(), nan=.5), 6), 'SP'))): add(42, 'T3 70% + ' + nm, 'stock compensation', lambda u, e, f=f: (blend(line('T3', u), f(), w=[.7, .3], u=u) if e in ('E3', 'E4') else line('T3', u), {}))
# 44 narrow market
def narrow(kind, u):
    m = UN[u]; r12 = np.prod(1 + np.nan_to_num(hist(12)), 0) - 1; o = np.full(NT, np.nan)
    for t in range(mi['1963-06'], NT):
        j = np.where(m[t] & np.isfinite(cap[t]))[0]; w = cap[t, j] / cap[t, j].sum(); top = j[np.argsort(-cap[t, j])[:50]]; mk = (w * r12[t, j]).sum()
        o[t] = (cap[t, top] / cap[t, j].sum()).sum() if kind == 'top-50 share' else (r12[t, j] > mk).mean() if kind == 'share beating index' else (r12[t, j] > 0).mean()
    return o
@memo
def nflag(kind, u):
    x = narrow(kind, u); 
    if kind == 'top-50 share': return np.r_[np.full(12, False), x[12:] - x[:-12] > .01]
    return x < pd.Series(x).expanding(36).quantile(.3).shift(1).values
for n in ('T3', 'L4'):
    for k in ('top-50 share', 'share beating index', 'share above a year ago'): add(44, f'{n}, half active when {k} says narrow', 'narrow market', lambda u, e, n=n, k=k: (line(n, u), dict(active=np.where(np.asarray(nflag(k, u), bool), .5, 1.))))
if __name__ == '__main__':
    sbcp(); hist(36); hist(12); breadth(); dd_(); [nflag(k, u) for k in ('top-50 share', 'share beating index', 'share above a year ago') for u in ('L5', 'SP')]
    with Pool(3) as p: p.map(cl_, [(u, C, k) for u in ('L5', 'SP') for C, k in ((20, 8), (20, 5), (40, 4))], chunksize=1)
    F = runall('t2', 18)
