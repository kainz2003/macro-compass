"""Final comparison: T3, v5-A, C5, six-rule v4 proxy, watch-list leads L4 and L1, S&P 500, equal-weight S&P 500."""
from leads import *
from scipy.stats import norm
src = open('/home/user/macro-compass/claude/v7_build/scripts/final.py').read(); ns = dict(np=np, run=run, slot=slot, fw=FW); exec(src[src.index('def aftertax'):src.index("sig_mom = sig(")], ns); aftertax = ns['aftertax']; NC = int(sys.argv[1]); WW = ('R1', 'X2', 'X3', 'R2', 'R3', 'H2')
def sc(n, u): return (T3(u), {}) if n == 'T3' else (V5(u), {}) if n == 'v5-A' else (base8('T3p', u), {}) if n == 'v4 proxy' else (C5(u), dict(cap_w=.1)) if n == 'C5 10% cap' else lead(n, u)
LN = ('T3', 'v5-A', 'C5', 'C5 10% cap', 'v4 proxy', 'L4', 'L1')
def f(a):
    n, e = a; u, tt = ERAS[e]; s, kw = sc(n, u); D = run(s, u, tt, keepw=True, **kw); m = met(D); return dict(line=n, era=e, **{k: m[k] for k in ('cagr', 'sharpe', 'maxdd', 'active', 'turn')}, buy_sell=np.nanmean(bsic(s, u, tt)[0]) * 12, after_tax=aftertax(u, s, kw, tt) if e in DEV + ('H2',) else np.nan, top_weight=max(w.max() for w in D['W'])), D['net'], D['bench']
if __name__ == '__main__':
    J = [(n, e) for e in WW for n in LN]; X = pmap(f, J, 4); F = pd.DataFrame([x[0] for x in X]); N = {j: x[1] for j, x in zip(J, X)}; B = {j[1]: x[2] for j, x in zip(J, X)}; o = []
    for e in WW:
        u, tt = ERAS[e]; w = np.nan_to_num(ewret(u)[tt])
        for n, x in (('S&P 500' if u == 'SP' else 'index', B[e]), ('equal weight', w)): m = met(dict(net=x, bench=B[e], turn=x * 0, tt=tt)); o.append(dict(line=n, era=e, **{k: m[k] for k in ('cagr', 'sharpe', 'maxdd', 'active')})); N['index' if n != 'equal weight' else n, e] = x
    F = pd.concat([F, pd.DataFrame(o)]); F.round(4).to_csv(RD + 'final_by_era.csv', index=False); print(F.pivot_table(index='line', columns='era', values=['cagr', 'sharpe', 'maxdd', 'buy_sell', 'after_tax'], sort=False).round(3).to_string())
    c, yr, ro = [], [], []; g_ = .5772
    for n in LN[1:]:
        for grp, es in (('development R1+X2+X3', DEV), ('all S&P + H2', DEV + ('H2',))):
            for bn in ('T3', 'v5-A', 'index'):
                if bn == n: continue
                a, b = (np.concatenate([N[k, e] for e in es]) for k in (n, bn)); _, lo, hi = boot(a, b, f_mean); d = a - b; s = d.mean() / d.std(); T = len(d); e0 = ((1 - g_) * norm.ppf(1 - 1 / NC) + g_ * norm.ppf(1 - 1 / (NC * np.e))) / T ** .5; sk, ku = pd.Series(d).skew(), pd.Series(d).kurt() + 3; c.append(dict(line=n, sample=grp, vs=bn, mean=d.mean() * 12, ci5=lo, ci95=hi, t=s * T ** .5, dsr=norm.cdf((s - e0) * (T - 1) ** .5 / (1 - sk * s + (ku - 1) / 4 * s * s) ** .5)))
    C = pd.DataFrame(c); C.round(4).to_csv(RD + 'final_ci.csv', index=False); print(C[C.vs.isin(['T3', 'index']) & C['sample'].str.startswith('dev')].round(3).to_string(index=False))
    LL = LN + ('index', 'equal weight'); idx = np.concatenate([ERAS[e][1] for e in DEV]); S_ = pd.DataFrame({n: np.concatenate([N[n, e] for e in DEV]) for n in LL}, index=pd.PeriodIndex([months[t] + 1 for t in idx])); Y = S_.groupby(S_.index.year).apply(lambda x: (1 + x).prod() - 1); Y['months'] = S_.groupby(S_.index.year).size(); Y.round(4).to_csv(RD + 'final_calendar.csv'); L_ = np.log1p(S_).rolling(60).sum().dropna(); R5 = np.expm1(L_ / 5); R5.round(4).to_csv(RD + 'final_rolling5y.csv'); print('rolling 5y: share above index', {n: round(float((R5[n] > R5['index']).mean()), 2) for n in LL[:-2]}, 'above T3', {n: round(float((R5[n] > R5['T3']).mean()), 2) for n in LL[1:-2]}); print('calendar years above index', {n: f"{int((Y[n] > Y['index']).sum())}/{len(Y)}" for n in LL[:-2]}, 'above T3', {n: int((Y[n] > Y['T3']).sum()) for n in LL[1:-2]}); print('top weight', F.pivot_table(index='line', columns='era', values='top_weight').round(2).to_string())
    Q = pd.read_csv(RD7 + 'final_placebo.csv'); P = [dict(line=n, placebo=k, window=e, pct=(Q[(Q.kind == k) & (Q.window == e)].active < (N[n, e] - N['index', e]).mean() * 12).mean()) for n in LN for k in Q.kind.unique() for e in WW if e in set(Q.window)]; P = pd.DataFrame(P); P.to_csv(RD + 'final_placebo_pct.csv', index=False); print(P.pivot_table(index=['line', 'placebo'], columns='window', values='pct').round(2).to_string())
