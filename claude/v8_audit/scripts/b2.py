"""Batch 2: T-C spread timing, T-D mega-cap handling, T-E defensive tilts, T-F sizing."""
from v8lib import *
CB = lambda: comp(S('CBOperProf'), S('BM'), 'SP'); SC = {'T3': T3, 'v5-A': V5, 'C5': C5, 'CB30': lambda: blend(T3(), CB(), w=[.7, .3])}
def tvblend(a, b, w): w = np.asarray(w)[:, None]; return rank_pct(np.round(np.where(np.isfinite(a), (1 - w) * a + w * np.nan_to_num(b, nan=.5), np.nan), 6), sp)
def spread(n):
    v = np.exp(np.clip(sig('BM'), -8, 5)) if n == 'BM' else sig(n); m = UN['L5']; o = np.full(NT, np.nan)
    for t in range(NT):
        k = m[t] & np.isfinite(v[t])
        if k.sum() > 100: q = np.quantile(v[t, k], [.1, .9]); o[t] = np.log(max(q[1], 1e-4) / max(q[0], 1e-4))
    s = pd.Series(o); return s.expanding(60).rank(pct=True).values
def post_two(top):
    def post(t, w, b): big = (rk[t] <= top) & (b > 0); a = np.where(big, 0, w); return np.where(big, b, 0) + (1 - b[big].sum()) * a / a.sum() if a.sum() > 0 else b
    return post
def band(d):
    def post(t, w, b): s = np.maximum(SEC[t], 0).astype(int); bs = np.bincount(s, b, 12); w = w / w.sum(); ws = np.bincount(s, w, 12); tg = np.where(ws > 0, np.clip(ws, np.maximum(bs - d, 0), bs + d), 0); tg /= tg.sum(); return w * (tg / np.where(ws > 0, ws, 1))[s]
    return post
def job(a):
    k = a[0]
    if k == 'TC':
        n, rule, b = a[1:]; p = np.nan_to_num(spread(n), nan=.5); w = {'more value when wide': .3 + .4 * p, 'less value when wide': .7 - .4 * p, 'value only in widest third': np.where(p > 2 / 3, .5, 0.), 'value except narrowest third': np.where(p < 1 / 3, 0., .5)}[rule]; c = C5c() if b == 'GPxBM' else CB(); r = ev(f'{b}: {rule} ({n} spread)', tvblend(T3(), c, w), 'TC spread timing', 'value pays more when spreads are wide'); r['pct_active'] = round(float((w[ERAS['X3'][1]] > .5).mean()), 2); return r
    if k == 'TD': n, b, kw = a[1:]; kw = dict(kw); x = kw.pop('fn', None); kw |= dict(post=post_two(x[1]) if x[0] == 'two' else band(x[1])) if x else {}; dr = kw.pop('dropbig', None); return ev(f'{b}: {n}', SC[b](), 'TD mega-cap handling', 'single-name risk without matching information', drop=(rk <= dr) if dr else None, **kw)
    if k == 'TE':
        n, b, w, st = a[1:]; V = dict(lowvol=['IdioVol3F'], lowbeta=['BetaFP'], lowlev=['BookLeverage'], stable=['VarCF'], safety=['IdioVol3F', 'BetaFP', 'BookLeverage', 'VarCF'], realvol=['RealizedVol'])[n]; x = {'BetaFP': 1 - R_(sig('BetaFP')), 'BookLeverage': 1 - R_(sig('BookLeverage')), 'VarCF': 1 - R_(sig('VarCF'))}; d = rank_pct(mean_rank([x.get(s) if s in x else S(s) for s in V], max(1, len(V) // 2)), sp); ww = np.full(NT, w)
        if st: q = {'credit spread high': ST['credit'], 'market volatility high': ST['vol'], 'CAPE high': ST['cape']}[st]; q = pd.Series(q.values).expanding(60).rank(pct=True).values; ww = np.where(np.nan_to_num(q) > .7, w, 0.)
        r = ev(f'{b} + {w:.0%} {n}{" when " + st if st else ""}', tvblend(SC[b](), d, ww), 'TE defensive tilt', 'constrained investors overpay for risk; safe firms fall less'); r['pct_active'] = round(float(np.mean([(ww[ERAS[e][1]] > 0).mean() for e in DEV])), 2); return r
    r, b = a[1:]; s = SC[b]()
    if r == 'logistic confidence x cap, 10% cap':
        c = np.load(O + 'plog_SP.npy')
        def post(t, w, bb):
            j = np.where(w > 0)[0]; x = c[t, j]
            if not np.isfinite(x).any(): return w
            q = pd.Series(np.where(np.isfinite(x), x, np.nanmedian(x))).rank(pct=True).values; o = w.copy(); o[j] *= np.clip(np.exp(1.39 * (2 * q - 1)), .5, 2); return o / o.sum()
        kw = dict(cap_w=.1, post=post)
    elif r == 'score tilt x cap': kw = dict(wt='score')
    else: v = np.array(tvol()); md = np.nanmedian(np.where(sp, v, np.nan), axis=1)[:, None]; kw = dict(mult=np.clip(md / v, .5, 2))
    return ev(f'{b}: {r}', s, 'TF sizing', 'confidence or low risk earns more per unit of risk', **kw)
if __name__ == '__main__':
    J = [('TC', n, r, b) for b in ('GPxBM', 'CBOPxBM') for n in ('BM', 'EP') for r in ('more value when wide', 'less value when wide', 'value only in widest third', 'value except narrowest third')]
    J += [('TD', n, b, kw) for b in ('T3', 'v5-A', 'C5', 'CB30') for n, kw in (('index top 10 + active rest', dict(fn=('two', 10))), ('index top 50 + active rest', dict(fn=('two', 50))), ('cap 5%', dict(cap_w=.05)), ('cap 10%', dict(cap_w=.1)), ('sector neutral', dict(fn=('band', 0.))), ('sector +/-5%, cap 10%', dict(fn=('band', .05), cap_w=.1)), ('no 50 largest', dict(dropbig=50)))]
    J += [('TE', n, b, w, None) for n in ('lowvol', 'lowbeta', 'lowlev', 'stable', 'safety') for b in ('C5', 'CB30') for w in (.2, .4)] + [('TE', 'safety', 'T3', w, None) for w in (.2, .4)] + [('TE', 'safety', b, .4, s) for b in ('C5', 'CB30') for s in ('credit spread high', 'market volatility high', 'CAPE high')]
    J += [('TF', r, b) for r in ('logistic confidence x cap, 10% cap', 'score tilt x cap', 'inverse volatility x cap') for b in ('T3', 'v5-A', 'C5')]
    F = finish(pmap(job, J), 'B02_TC_TF', 25); print(F[F.family == 'TF sizing'][['config', 'd_sharpe_R1', 'd_sharpe_X2', 'd_sharpe_X3', 'mean_dact', 'tier']].round(3).to_string(index=False)); q = F[F.family == 'TE defensive tilt']; print(q[['config', 'd_sharpe_R1', 'd_sharpe_X2', 'd_sharpe_X3', 'maxdd_R1', 'maxdd_X3', 'pct_active']].round(3).to_string(index=False)); print(F[F.family == 'TD mega-cap handling'].groupby(F.config.str.split(': ').str[1])[['mean_dsh', 'mean_dact', 'd_maxdd_R1']].mean().round(3).to_string())
