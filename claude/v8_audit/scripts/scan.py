"""Shared incremental-IC machinery: residualise a signal rank against C5, size and momentum (ranks already inside sectors), then IC vs sector-relative returns."""
from v8lib import *
def srelr(X, m=None):
    p = np.where((sp if m is None else m) & np.isfinite(X), X, np.nan); o = np.full(X.shape, np.nan, np.float32)
    for t in range(NT):
        k = np.where(np.isfinite(p[t]))[0]
        if len(k) > 100: s = np.maximum(SEC[t, k], 0).astype(int); v = np.clip(p[t, k], *np.quantile(p[t, k], [.01, .99])); n = np.bincount(s, minlength=12); m = np.bincount(s, v, 12) / np.maximum(n, 1); o[t, k] = v - m[s]
    return o
def yrank(X, m=None):
    y = srelr(X, m); o = np.full(y.shape, np.nan, np.float32)
    for t in range(NT):
        k = np.where(np.isfinite(y[t]))[0]
        if len(k) > 100: r = pd.Series(y[t, k]).rank().values; o[t, k] = (r - r.mean()) / r.std()
    return o
_B = {}
def ctl():
    if not _B: _B['X'] = np.stack([np.nan_to_num(v, nan=.5) - .5 for v in (C5(), rank_pct(cap, sp), R_(sig('Mom12m')))], -1); _B['Y'] = yrank(FW); _B['big'] = rk <= 100
    return _B
def inc_ic(x, tt, Y=None, split=False):
    """monthly IC of the residual (and raw); split -> top-100 vs rest"""
    B = ctl(); Y = B['Y'] if Y is None else Y; o = np.full((NT, 4), np.nan)
    for t in tt:
        k = np.where(np.isfinite(x[t]) & np.isfinite(Y[t]))[0]
        if len(k) < 60: continue
        v = np.asarray(x[t, k], float) - .5; A = np.c_[np.ones(len(k)), B['X'][t, k]]; r = v - A @ np.linalg.lstsq(A, v, rcond=None)[0]; y = Y[t, k]; sd = r.std()
        if sd < 1e-6: continue
        o[t, 0] = np.corrcoef(r, y)[0, 1]; o[t, 1] = np.corrcoef(v, y)[0, 1]
        if split: b = B['big'][t, k]; o[t, 2] = np.corrcoef(r[b], y[b])[0, 1] if b.sum() > 20 else np.nan; o[t, 3] = np.corrcoef(r[~b], y[~b])[0, 1] if (~b).sum() > 20 else np.nan
    return o
def tst(v): v = v[np.isfinite(v)]; return (v.mean(), v.mean() / v.std() * len(v) ** .5) if len(v) > 20 and v.std() > 0 else (np.nan, np.nan)
def pnoise(sd, rho=.97):
    rng = np.random.default_rng(sd); f = rng.standard_normal(len(permno)); o = np.full(slot.shape, np.nan, np.float32)
    for t in range(NT): f = rho * f + (1 - rho ** 2) ** .5 * rng.standard_normal(len(permno)); o[t] = np.where(g[t], f[np.maximum(slot[t], 0)], np.nan)
    return R_(o)
