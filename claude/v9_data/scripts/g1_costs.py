"""Gap 1b: bias-corrected spreads for every stock-month and net results of T3, C5, L4 at estimated costs. Small caps: set V7_DIR, V8_CACHE, V7_ELIG=0."""
import sys; sys.path.insert(0, '/home/user/macro-compass/claude/v8_audit/scripts')
from leads import *
import polars as pl
RDD = '/home/user/macro-compass/claude/v9_data/results/'; SM = 'V7_DIR' in os.environ; BIG = '/tmp/claude-0/s/649389484484/scratchpad/v7/'
def raw(n):
    if n in NAMES: return sig(n)
    p = O8 + f'x_{n}.npy'
    if os.path.exists(p): return np.load(p)
    f = next(f for f in ('Predictors', 'Placebos') if n in pl.scan_parquet(BIG + f + '.parquet').collect_schema().names()); k = pl.DataFrame({'permno': permno[slot[g]].astype(np.int64), 'yyyymm': np.array([m.year * 100 + m.month for m in months])[np.where(g)[0]].astype(np.int64), 'pos': np.flatnonzero(g).astype(np.int64)}); d = pl.scan_parquet(BIG + f + '.parquet').select('permno', 'yyyymm', n).with_columns(pl.col('permno').cast(pl.Int64), pl.col('yyyymm').cast(pl.Int64)).filter(pl.col('yyyymm') >= 196201).collect(); j = k.join(d, on=['permno', 'yyyymm'], how='left', maintain_order='left'); a = np.full(slot.size, np.nan, np.float32); a[j['pos'].to_numpy()] = j[n].cast(pl.Float32).to_numpy(); a = a.reshape(slot.shape); np.save(p, a); return a
def curve():
    """mean CS estimate (daily floor at zero) per unit of daily volatility as a function of true spread / volatility; simulated without overnight moves"""
    K, D, v = 390, 6000, .01; x = np.cumsum(np.random.default_rng(5).standard_normal((D, K)).ravel() * v / K ** .5).reshape(D, K); q = np.random.default_rng(6).choice([-1, 1], (D, K)); r = np.r_[0, .05, .1, .2, .3, .5, .75, 1, 1.5, 2, 3, 5, 10]; o = []
    for s in r * v: p = x + q * np.log(1 + s / 2); h, l = p.max(1), p.min(1); b = (h - l)[1:] ** 2 + (h - l)[:-1] ** 2; gm = (np.maximum(h[1:], h[:-1]) - np.minimum(l[1:], l[:-1])) ** 2; d = 3 - 2 * 2 ** .5; a = ((2 * b) ** .5 - b ** .5) / d - (gm / d) ** .5; o.append(np.maximum(2 * np.expm1(a) / (1 + np.exp(a)), 0).mean() / v)
    return r, np.maximum.accumulate(np.array(o))
def tmean(a, n=12):
    s = np.zeros(slot.shape); c = np.zeros(slot.shape); x = np.array(a)
    for _ in range(n): f = np.isfinite(x); s += np.where(f, x, 0); c += f; x = lagk(x, 1)
    return np.where(c > 0, s / np.maximum(c, 1), np.nan)
CS, VL = tmean(raw('BidAskSpread')), tmean(raw('RealizedVol')); VL = np.where(VL > 0, VL, np.nan); r_, c_ = curve(); AF = O + '../v9/anchor.json'
def corr(k): v = VL * k; return np.where(np.isfinite(CS / v), np.interp(CS / v, c_, r_) * v, np.nan)
if not SM:      # anchor: scale the noise term so that the median S&P 500 spread in 2016-24 is 3 bp (large-cap spreads are a few basis points)
    tt0 = ERAS['X3'][1]; med = lambda k: np.nanmedian(np.where(sp[tt0], corr(k)[tt0], np.nan)); lo, hi = .3, 1.2
    for _ in range(25): k_ = (lo + hi) / 2; lo, hi = (k_, hi) if med(k_) > 3e-4 else (lo, k_)
    json.dump(dict(k=k_), open(AF, 'w')); print('noise scale', round(k_, 3))
adj = corr(json.load(open(AF))['k'])
def side(a):  # cost per side = half the spread, at least 1 bp; missing -> that month's median
    h = np.maximum(a / 2, 1e-4)
    md = np.nanmedian(np.where(g, h, np.nan), axis=1)[:, None]; return np.where(np.isfinite(h), h, md)
HC, HU = side(adj), side(CS); DV = np.exp(raw('DolVol')) * 1e6 / 21   # average daily dollar volume
def one(a):
    e, n = a; u, tt = ERAS[e]; s, kw = (T3(u), {}) if n == 'T3' else lead(n, u); yr_ = len(tt) / 12; K = [0.]; G = run(s, u, tt, bp=0, **kw); tv = G['turn'].sum() * 2 / yr_; act = met(G)['active']
    def imp(t, d): v = np.where(np.isfinite(VL[t]), VL[t], .02); q = np.where(np.isfinite(DV[t]) & (DV[t] > 0), DV[t], np.nanmedian(DV[t][UN[u][t]])); K[0] += (d * v * np.sqrt(d / np.maximum(q, 1.))).sum(); return 0.
    run(s, u, tt, bp=0, costf=imp, **kw); o = dict(window=e, line=n, gross_active=act, trades_per_yr=tv, breakeven_bp=act / tv * 1e4, capacity_usd_m=(.5 * max(act, 0) / (K[0] / yr_)) ** 2 / 1e6)
    for k, f in (('est', HC), ('est_x2', 2 * HC), ('upper', HU)): D = run(s, u, tt, bp=0, costf=lambda t, d, f=f: (d * f[t]).sum(), **kw); m = met(D); o |= {f'{k}_active': m['active'], f'{k}_sharpe': m['sharpe']}
    for b in (3, 10, 20, 30): m = met(run(s, u, tt, bp=b, **kw)); o |= {f'{b}bp_active': m['active']}
    return o
if __name__ == '__main__':
    EE = ('H3',) if SM else ('R1', 'X2', 'X3', 'H2', 'R3'); q = []
    for e in EE:
        u, tt = ERAS[e]; m = UN[u][tt]; q.append(dict(window=e, raw_cs_bp=np.nanmedian(np.where(m, CS[tt], np.nan)) * 1e4, corrected_bp=np.nanmedian(np.where(m, adj[tt], np.nan)) * 1e4, corrected_mean_bp=np.nanmean(np.where(m, adj[tt], np.nan)) * 1e4, daily_vol=np.nanmedian(np.where(m, VL[tt], np.nan)), adv_usd_m=np.nanmedian(np.where(m, DV[tt], np.nan)) / 1e6, p90_bp=np.nanquantile(np.where(m, adj[tt], np.nan), .9) * 1e4, coverage=np.isfinite(CS[tt][m]).mean()))
    Q = pd.DataFrame(q); Q.round(4).to_csv(RDD + f'g1_levels_{"small" if SM else "main"}.csv', index=False); print(Q.round(3).to_string(index=False)); F = pd.DataFrame(pmap(one, [(e, n) for e in EE for n in ('T3', 'C5', 'L4')], 2)); F.round(4).to_csv(RDD + f'g1_net_{"small" if SM else "main"}.csv', index=False); print(F.drop(columns=['est_sharpe', 'est_x2_sharpe', 'upper_sharpe']).round(3).to_string(index=False)); print(F[['window', 'line', 'est_sharpe', 'est_x2_sharpe']].round(3).T.to_string(header=False))
