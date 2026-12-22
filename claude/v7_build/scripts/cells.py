"""Sector x ratio x state cell models with two-level empirical-Bayes shrinkage (v6 rule, vectorised), slot-based."""
from v7lib import *
R13 = ['BM', 'EP', 'SP', 'EntMult', 'roaq', 'GP', 'Accruals', 'sgr', 'ChangeRoA', 'BookLeverage', 'PayoutYield', 'RD', 'Investment']
def fwdk(k):
    o = np.where(g, 1., np.nan)
    acc = np.nan_to_num(fw) * 0 + 1.; ids = np.tile(np.arange(NS), (NT, 1)); alive = np.isfinite(fw); cur = ids.copy(); acc = np.where(alive, 1 + np.nan_to_num(fw), np.nan)
    for h in range(1, k):
        for t in range(NT - 1 - h):
            nx = np.where(cur[t] >= 0, NXT[t + h - 1][np.maximum(cur[t], 0)], -1); cur[t] = nx; r = np.where(nx >= 0, fw[t + h][np.maximum(nx, 0)], np.nan); acc[t] = np.where(np.isfinite(r), acc[t] * (1 + r), acc[t])
        acc[NT - 1 - h:] = np.nan
    return acc - 1
def srel(y, u):
    o = np.full(y.shape, np.nan, np.float32); m = UN[u] & np.isfinite(y)
    for t in range(NT):
        for s in range(12):
            j = m[t] & (SEC[t] == s)
            if j.sum() >= 6: o[t, j] = y[t, j] - y[t, j].mean()
    return o
_Y = {}
def Y(u, k=3):
    if (u, k) not in _Y:
        p = O + f'y{k}_{u}.npy'
        if not os.path.exists(p): np.save(p, srel(fwdk(k) if k > 1 else fw, u))
        _Y[u, k] = np.load(p)
    return _Y[u, k]
def slopes(r, u):
    y = Y(u); x = r - .5; o = np.full((NT, 12), np.nan)
    for t in range(NT):
        ok = np.isfinite(x[t]) & np.isfinite(y[t]); s = SEC[t][ok]; n = np.bincount(s, minlength=12); num = np.bincount(s, x[t][ok] * y[t][ok], 12); den = np.bincount(s, x[t][ok] ** 2, 12); o[t] = np.where(n >= 6, num / np.where(den > 0, den, np.nan), np.nan)
    return o
def terc(x, mn=36):
    x = pd.Series(np.asarray(x, float)); lo, hi = x.expanding(mn).quantile(1 / 3), x.expanding(mn).quantile(2 / 3); return np.where(lo.notna() & x.notna(), np.where(x > hi, 2, np.where(x < lo, 0, 1)), np.nan)
def predict(sl, ts, start, lag=3):
    P = np.full((NT, 12), np.nan)
    for i in range(start + 48, NT):
        if not np.isfinite(ts[i]): continue
        V = sl[start:i - lag + 1]; S_ = ts[start:i - lag + 1]; ok = np.isfinite(V); n = ok.sum(0); pool = np.nanmean(V); gm = np.where(n > 11, np.nanmean(V, 0), np.nan); gse = np.nanvar(V, 0) / np.maximum(n, 1)
        W = V[S_ == ts[i]]; k = np.isfinite(W).sum(0); cm = np.where(k > 5, np.nanmean(W, 0), np.nan) if len(W) else np.full(12, np.nan); cs = np.where(k > 5, np.nanvar(W, 0) / np.maximum(k, 1), np.nan) if len(W) else cm
        tg = max(np.nanvar(gm) - np.nanmean(gse), 0); gs = pool + tg / (tg + gse) * (gm - pool); d = cm - gm; tc = max(np.nanvar(d) - np.nanmean(cs), 0) if np.isfinite(d).any() else 0; pr = np.where(np.isfinite(cm), gs + tc / (tc + cs) * d, gs); P[i] = np.where(np.isfinite(pr), pr, pool)
    return P
def compose(preds, ranks, u):
    s = np.zeros(slot.shape); 
    for P, r in zip(preds, ranks): s += np.nan_to_num(np.take_along_axis(P, np.maximum(SEC, 0).astype(int), 1) * (r - .5))
    return rank_pct(np.where(UN[u], s, np.nan), UN[u])
def cond_score(sigs, state, u, start, train=None):
    """state=None -> pooled. train: universe used for the slopes (default u)"""
    tu = train or u; ts = np.ones(NT) if state is None else terc(np.where(np.arange(NT) >= start, ST[state].values, np.nan)); return compose([predict(slopes(rnk(s, tu), tu), ts, start) for s in sigs], [rnk(s, u) for s in sigs], u)
def inf_v6(u):
    """the v6 lead, frozen: 13 ratios, CPI y/y expanding terciles, 50/50 with T3"""
    p = O + f'score_INF_{u}.npy'
    if not os.path.exists(p): st = 0 if u == 'L5' else mi['1996-01']; c = cond_score(R13, 'infl', u, st); np.save(O + f'score_INFc_{u}.npy', c); np.save(p, blend(base_score('T3', u), c, u=u))
    return np.load(p)
