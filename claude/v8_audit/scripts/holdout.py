"""Opens H2 (mid caps 1963-95) or H3 (small caps 1996-2024) once with the frozen leads. usage: holdout.py H2 | holdout.py H3 (with V7_DIR, V8_CACHE set)"""
from leads import *
e = sys.argv[1]; u, tt = ERAS[e]; AT = ['C5', 'L1', 'L2', 'L3', 'L4', 'L5']
def one(n):
    s, kw = lead(n, u) if n != 'T3' else (T3(u), {}); D = run(s, u, tt, **kw); m = met(D); b, i = bsic(s, u, tt); r = dict(window=e, id=n, **{k: m[k] for k in ('cagr', 'sharpe', 'maxdd', 'active', 'vol', 'turn')}, bs=np.nanmean(b) * 12, ic=np.nanmean(i)); T = ref8(e)[0]
    for k, a in (('25bp', dict(bp=25.)), ('delay1m', dict(delay=1)), ('10bp', dict(bp=10.))): x, y = met(run(s, u, tt, **(kw | a))), met(run(T3(u), u, tt, **a)); r |= {f'{k}_active': x['active'], f'{k}_dact': x['active'] - y['active'], f'{k}_dsharpe': x['sharpe'] - y['sharpe']}
    if n != 'T3':
        d = D['net'] - T['net']; yr = pd.Series(d).groupby(months[tt].year).sum(); r['drop_best_year_dact'] = (d.sum() - yr.max()) / (len(d) - 12) * 12; _, r['ci_lo'], r['ci_hi'] = boot(D['net'], T['net'], f_mean); h = len(tt) // 2; r['first_half'], r['second_half'] = d[:h].mean() * 12, d[h:].mean() * 12
    return r, D['net'], D['bench']
def noise(sd):
    rng = np.random.default_rng(sd + 900); f = rng.standard_normal(len(permno)); o = np.full(slot.shape, np.nan, np.float32); rho = .97
    for t in range(tt[0], tt[-1] + 1): f = rho * f + (1 - rho ** 2) ** .5 * rng.standard_normal(len(permno)); o[t] = np.where(g[t], f[np.maximum(slot[t], 0)], np.nan)
    m, r = met(run(blend(T3(u), rank_pct(o, UN[u], SEC), w=[.7, .3], u=u), u, tt)), ref8(e)[1]; return m['sharpe'] - r['sharpe'], m['active'] - r['active']
if __name__ == '__main__':
    ref8(e); ref8(e, 'C5'); X = pmap(one, ['T3'] + AT, 2); P = np.array(pmap(noise, range(60), 2)); F = pd.DataFrame([x[0] for x in X]); b = F.iloc[0]
    for k in ('sharpe', 'active', 'maxdd', 'bs'): F[f'd_{k}'] = F[k] - b[k]
    F['placebo_pct_sharpe'] = [(P[:, 0] < v).mean() for v in F.d_sharpe]; F['placebo_pct_active'] = [(P[:, 1] < v).mean() for v in F.d_active]; F.round(5).to_csv(RD + f'holdout_{e}.csv', index=False); pickle.dump({n: x[1] for n, x in zip(['T3'] + AT, X)} | dict(bench=X[0][2], ew=ewret(u)[tt], months=[str(m + 1) for m in months[tt]]), open(O + f'../v8/series_{e}.pkl', 'wb')); print(e, 'index sharpe', round(met(dict(net=X[0][2], bench=X[0][2], turn=X[0][2] * 0, tt=tt))['sharpe'], 3)); print(F[['id', 'cagr', 'sharpe', 'maxdd', 'active', 'bs', 'ic', 'd_sharpe', 'd_active', 'd_maxdd', 'd_bs', 'placebo_pct_sharpe', 'ci_lo', 'ci_hi']].round(3).to_string(index=False)); print(F[['id', 'turn', '25bp_active', '25bp_dact', '25bp_dsharpe', 'delay1m_dact', 'delay1m_dsharpe', 'drop_best_year_dact', 'first_half', 'second_half']].round(3).to_string(index=False))
