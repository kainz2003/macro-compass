"""v5_search shared library: contexts (S1, C, S2, U2), signal construction, portfolio engine, overlays, statistics."""
import pickle, numpy as np, pandas as pd
from scipy import stats
from compass.hist import study as ST, interact as I, candidate as C

S = '/tmp/claude-0/s/649389484484/scratchpad/'; O = S + 'v5/'
RULES = list(C.RULES)
BASE7 = [c for c in RULES if c not in ('cheap_x_capex_cut', 'fcf_x_accrual_gain')]


# ------------------------------------------------------------------ ranking / neutralisation helpers
def _codes(ind: pd.Series, cols) -> pd.Series:
    c = ind.reindex(cols)
    m = {g: i for i, g in enumerate(sorted(c.dropna().unique()))}
    return c.map(m)


def group_tf(x: pd.DataFrame, G: pd.DataFrame, mask: pd.DataFrame, how: str = 'rank', min_n: int = 6) -> pd.DataFrame:
    """centred percentile rank ('rank') or z-score ('z') within (date, group); groups with < min_n valid -> NaN"""
    x = x.reindex_like(mask).where(mask)
    s = x.stack(); s = s[np.isfinite(s)]
    g = G.reindex_like(mask).stack().reindex(s.index)
    d = pd.DataFrame({'v': s.values, 'g': g.values, 't': s.index.get_level_values(0)}, index=s.index).dropna(subset=['g'])
    gb = d.groupby(['t', 'g'])['v']
    n = gb.transform('count')
    if how == 'rank':
        r = (gb.rank() - 0.5) / n - 0.5
    else:
        sd = gb.transform('std').replace(0, np.nan)
        r = (d['v'] - gb.transform('mean')) / sd
    r = r.where(n >= min_n)
    return r.unstack().reindex(index=mask.index, columns=mask.columns)


def groups(ctx: dict, neut: str) -> pd.DataFrame:
    mask = ctx['mask']
    code = _codes(ctx['ind'], mask.columns)
    G = pd.DataFrame(np.tile(code.values, (len(mask), 1)), index=mask.index, columns=mask.columns)
    if neut == 'raw':
        return pd.DataFrame(0.0, index=mask.index, columns=mask.columns).where(mask)
    if neut == 'ind':
        return G
    terc = (ctx['mcap'].where(mask).rank(axis=1, pct=True) * 3).clip(upper=2.999).apply(np.floor)
    return G * 3 + terc


def winsor(x: pd.DataFrame, lo=0.01, hi=0.99) -> pd.DataFrame:
    q = x.quantile([lo, hi], axis=1).T
    return x.clip(q.iloc[:, 0], q.iloc[:, 1], axis=0)


def composite(X: dict, bear: pd.Series, W: pd.DataFrame | None = None, min_k: int = 4) -> pd.DataFrame:
    """weighted mean of available components; momentum masked in bear states; >= min(4, k) components"""
    num = den = cnt = 0
    for c, x in X.items():
        if c in ('mom_12_1', 'mom_6_1'):
            x = x.mask(bear.reindex(x.index).fillna(False).astype(bool), axis=0)
        w = 1.0 if W is None else W[c].reindex(x.index)
        a = x.notna()
        num = num + x.fillna(0).mul(w, axis=0) if W is not None else num + x.fillna(0)
        den = den + a.astype(float).mul(w, axis=0) if W is not None else den + a.astype(float)
        cnt = cnt + a.astype(int)
    return (num / den.replace(0, np.nan)).where(cnt >= min(min_k, len(X)))


def rank_ic(score: pd.DataFrame, y: pd.DataFrame) -> pd.Series:
    a = score.where(y.notna()); b = y.where(score.notna())
    a = a.rank(axis=1); b = b.rank(axis=1)
    a = a.sub(a.mean(axis=1), axis=0); b = b.sub(b.mean(axis=1), axis=0)
    r = (a * b).sum(axis=1) / np.sqrt((a ** 2).sum(axis=1) * (b ** 2).sum(axis=1))
    return r.where(score.notna().sum(axis=1) >= 30)


def ic_weights(X: dict, y: pd.DataFrame, mode: str) -> pd.DataFrame:
    """weights at t from component ICs realised by t (months <= t-1), trailing 36 m, >= 12 m else equal"""
    ic = pd.DataFrame({c: rank_ic(x, y) for c, x in X.items()})
    h = ic.shift(1).rolling(36, min_periods=12)
    w = (1 / h.var()) if mode == 'ivar' else h.mean().clip(lower=0)
    w = w.where(w.sum(axis=1) > 0)
    return w.div(w.sum(axis=1), axis=0).fillna(1 / len(X))


def orthogonalise(s: pd.DataFrame, regs: list) -> pd.DataFrame:
    out = pd.DataFrame(np.nan, index=s.index, columns=s.columns)
    for t in s.index:
        y = s.loc[t]; ok = y.notna()
        if ok.sum() < 50:
            continue
        Z = np.column_stack([np.ones(ok.sum())] + [r.loc[t][ok].fillna(r.loc[t][ok].mean()).fillna(0).values for r in regs])
        b, *_ = np.linalg.lstsq(Z, y[ok].values, rcond=None)
        out.loc[t, ok] = y[ok].values - Z @ b
    return out


# ------------------------------------------------------------------ portfolio engine
def cost_bp(ctx: dict) -> pd.DataFrame:
    """size-tiered one-way cost: top mcap tercile 10 bp, middle 15, bottom 25 (flat 15 if no mcap)"""
    mask = ctx['mask']
    if ctx.get('mcap') is None:
        return pd.DataFrame(15.0, index=mask.index, columns=mask.columns)
    p = ctx['mcap'].where(mask).rank(axis=1, pct=True)
    return pd.DataFrame(np.select([p > 2 / 3, p > 1 / 3], [10.0, 15.0], 25.0), index=mask.index, columns=mask.columns)


def _cap(w: pd.Series, cap: float) -> pd.Series:
    for _ in range(20):
        over = w > cap + 1e-12
        if not over.any():
            break
        ex = (w[over] - cap).sum(); w[over] = cap
        free = ~over & (w < cap)
        w[free] += ex * w[free] / w[free].sum()
    return w


def _sector_cap(w: pd.Series, sec: pd.Series, cap: float) -> pd.Series:
    for _ in range(20):
        sw = w.groupby(sec.reindex(w.index).fillna('NA')).sum()
        over = sw[sw > cap + 1e-12]
        if over.empty:
            break
        s = sec.reindex(w.index).fillna('NA')
        for g, v in over.items():
            w[s == g] *= cap / v
        rest = ~s.isin(over.index)
        w[rest] *= (1 - w[~rest].sum()) / w[rest].sum()
    return w


def portfolio(score: pd.DataFrame, ctx: dict, months, side: str = 'buy', q: float = 0.2, buf: float = 0.0,
              wt: str = 'ew', reb: str = 'm', ncap: bool = False, scap: float | None = None,
              budget: float | None = None, gaincost: bool = False, expret: pd.DataFrame | None = None,
              nfix: int | None = None, wcap: float | None = None) -> pd.DataFrame:
    """monthly gross/net/turnover of a long list; weights set at t, earn fw1 over t->t+1; costs on drifted weights"""
    fw = ctx['fw1']; bp = ctx['bp']; vol = ctx['vol12']; mask = ctx['mask']
    pct = score.where(mask).rank(axis=1, pct=True)
    if side == 'sell':
        pct = 1 - pct + 1 / pct.notna().sum(axis=1).values[:, None]
    prev = pd.Series(dtype=float); out = []
    for i, t in enumerate(months):
        s = pct.loc[t].dropna()
        r = fw.loc[t].fillna(0)
        if len(s) < 30:
            out.append((t, np.nan, np.nan, np.nan)); continue
        n_t = nfix if nfix else max(int(round(q * len(s))), 1)
        held = prev.index[prev > 0]
        if reb == 'q' and t.month not in (3, 6, 9, 12) and len(held):
            w = prev.copy()
        else:
            keep = [h for h in held if h in s.index and s[h] >= 1 - q - buf]
            keep = list(s[keep].sort_values(ascending=False).index[:n_t])
            new = list(s.drop(keep, errors='ignore').sort_values(ascending=False).index[:n_t - len(keep)])
            names = keep + new
            if (budget is not None or gaincost) and len(held):
                tgt = set(s[s >= 1 - q].sort_values(ascending=False).index[:n_t])
                cur = [h for h in held]
                sells = sorted([h for h in cur if h not in tgt], key=lambda h: s.get(h, -1))
                buys = [b for b in s.sort_values(ascending=False).index if b in tgt and b not in cur]
                k = min(len(sells), len(buys))
                if budget is not None:
                    k = min(k, int(np.floor(budget * max(len(cur), 1))))
                swaps = []
                for a, b in zip(sells[:k] if budget is not None else sells, buys[:k] if budget is not None else buys):
                    if gaincost and a in s.index:
                        e = expret.loc[t]
                        gain = e.get(b, np.nan) - e.get(a, np.nan)
                        cost = (bp.loc[t].get(a, 25.0) + bp.loc[t].get(b, 25.0)) / 1e4
                        if not (gain > cost):
                            continue
                    swaps.append((a, b))
                names = [h for h in cur if h not in {a for a, _ in swaps}] + [b for _, b in swaps]
                names = [x for x in names if x in s.index] or names
            if wt == 'ew':
                w = pd.Series(1.0, index=names)
            elif wt == 'iv':
                v = vol.loc[t].reindex(names); w = 1 / v.fillna(v.median())
            elif wt == 'captilt':
                v = ctx['mcap'].loc[t].reindex(names); w = v.fillna(v.median()) * (0.5 + s.reindex(names))
            elif wt == 'cap':
                v = ctx['mcap'].loc[t].reindex(names); w = v.fillna(v.median())
            else:
                w = s.reindex(names).rank()
            w = w / w.sum()
            if ncap:
                w = _cap(w, 2 / len(w))
            if wcap:
                w = _cap(w, wcap)
            if scap:
                w = _sector_cap(w, ctx['ind'], scap)
        allx = w.index.union(prev.index)
        dw = (w.reindex(allx).fillna(0) - prev.reindex(allx).fillna(0)).abs()
        to = 0.5 * dw.sum(); cost = (dw * bp.loc[t].reindex(allx).fillna(25.0)).sum() / 1e4
        g = float((w * r.reindex(w.index).fillna(0)).sum())
        out.append((t, g, g - cost, to))
        drift = w * (1 + r.reindex(w.index).fillna(0)); prev = drift / drift.sum()
    return pd.DataFrame(out, columns=['t', 'gross', 'net', 'turnover']).set_index('t')


# ------------------------------------------------------------------ overlays (exposure in [0,1], rest in T-bills)
def overlay(net: pd.Series, ctx: dict, kind: str, lb: int = 6) -> pd.Series:
    tb = ctx['tb'].reindex(net.index).fillna(0)
    if kind == 'vt':
        sd = net.rolling(lb, min_periods=max(3, lb // 2)).std() * np.sqrt(12)
        e = (0.15 / sd).clip(upper=1).shift(1).fillna(1)
    elif kind == 'dd':
        e = pd.Series(1.0, index=net.index); w = pk = 1.0; on = 1.0
        for i, t in enumerate(net.index):
            e.iloc[i] = on
            w *= 1 + on * net.iloc[i] + (1 - on) * tb.iloc[i]; pk = max(pk, w); dd = w / pk - 1
            on = 0.5 if dd < -0.15 else (1.0 if dd > -0.05 else on)
    else:
        e = ctx['exp_' + kind].reindex(net.index).fillna(1)
    chg = e.diff().abs().fillna(0) * 15 / 1e4
    return e * net + (1 - e) * tb - chg


# ------------------------------------------------------------------ metrics and statistics
def perf(net: pd.Series, ctx: dict) -> dict:
    net = net.dropna(); tb = ctx['tb'].reindex(net.index).fillna(0); sp = ctx['sp'].reindex(net.index)
    ex = net - tb
    w = (1 + net).cumprod(); dd = float((w / w.cummax() - 1).min())
    cagr = float(w.iloc[-1] ** (12 / len(w)) - 1) if len(w) else np.nan
    return {'sharpe_net': float(ex.mean() / ex.std() * np.sqrt(12)), 'maxdd': dd, 'calmar': cagr / abs(dd) if dd < 0 else np.nan,
            'cagr': cagr, 'vs_sp': float((net - sp).mean() * 12)}


def evaluate(score: pd.DataFrame, ctx: dict, months, pc: dict | None = None, rk: tuple | None = None, keep=False) -> dict:
    pc = pc or {}
    sc = score.reindex(index=months)
    ic = rank_ic(sc, ctx['y1'].reindex(months)); ic3 = rank_ic(sc, ctx['y3'].reindex(months))
    pr = sc.where(ctx['mask'].reindex(months)).rank(axis=1, pct=True)
    f = ctx['fw1'].reindex(months)
    sq = (f.where(pr > 0.8).mean(axis=1) - f.where(pr <= 0.2).mean(axis=1))
    b = portfolio(score, ctx, months, 'buy', **pc)
    s = portfolio(score, ctx, months, 'sell', **(pc | ({'expret': -pc['expret']} if 'expret' in pc else {})))
    net = b['net']
    if rk:
        net = overlay(net, ctx, *rk)
    bs = (b['gross'] - s['gross'])
    m = {'ic': float(ic.mean()), 'ic_3m': float(ic3.mean()), 'spread_q': float(sq.mean() * 12), 'buy_sell': float(bs.mean() * 12),
         **perf(net, ctx), 'turnover': float(b['turnover'].iloc[1:].mean()), 'n_months': int(ic.notna().sum())}
    if keep:
        m['_s'] = {'ic': ic, 'bs': bs, 'net': net, 'buy_g': b['gross'], 'sell_g': s['gross'], 'to': b['turnover']}
    return m


def mbb_idx(n: int, block: int, draws: int, seed: int = 7):
    rng = np.random.default_rng(seed); k = int(np.ceil(n / block))
    st = rng.integers(0, n - block + 1, size=(draws, k))
    return (st[:, :, None] + np.arange(block)[None, None, :]).reshape(draws, -1)[:, :n]


def paired_ci(a: pd.Series, b: pd.Series, fn, block=6, draws=5000):
    d = pd.concat([a, b], axis=1).dropna(); A, B = d.iloc[:, 0].values, d.iloc[:, 1].values
    ix = mbb_idx(len(d), block, draws)
    v = np.array([fn(A[i]) - fn(B[i]) for i in ix])
    return float(fn(A) - fn(B)), float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5)), float((v <= 0).mean())


def f_mean(x): return x.mean() * 12
def f_sharpe(x): return x.mean() / x.std() * np.sqrt(12)
def f_mdd(x):
    w = np.cumprod(1 + x); return (w / np.maximum.accumulate(w) - 1).min()
def f_calmar(x):
    w = np.cumprod(1 + x); dd = (w / np.maximum.accumulate(w) - 1).min(); return (w[-1] ** (12 / len(x)) - 1) / abs(dd)


def dsr(x: pd.Series, n_trials: int, var_sr: float) -> float:
    x = x.dropna(); T = len(x); sr = x.mean() / x.std()
    g = 0.5772156649
    sr0 = np.sqrt(var_sr) * ((1 - g) * stats.norm.ppf(1 - 1 / n_trials) + g * stats.norm.ppf(1 - 1 / (n_trials * np.e)))
    sk, ku = stats.skew(x), stats.kurtosis(x, fisher=False)
    return float(stats.norm.cdf((sr - sr0) * np.sqrt(T - 1) / np.sqrt(1 - sk * sr + (ku - 1) / 4 * sr ** 2)))


def pbo(M: pd.DataFrame, nb: int = 16) -> float:
    """CSCV probability of backtest overfitting on a T x N matrix of returns"""
    from itertools import combinations
    M = M.dropna(how='any', axis=1).dropna(); T = len(M) // nb * nb; X = M.iloc[:T].values
    blocks = np.array_split(np.arange(T), nb); lam = []
    for c in combinations(range(nb), nb // 2):
        tr = np.concatenate([blocks[i] for i in c]); te = np.setdiff1d(np.arange(T), tr)
        a, b = X[tr], X[te]
        srt = a.mean(0) / a.std(0); sre = b.mean(0) / b.std(0)
        j = np.argmax(srt); w = (stats.rankdata(sre)[j]) / (len(sre) + 1)
        lam.append(np.log(w / (1 - w)))
    return float((np.array(lam) <= 0).mean())
