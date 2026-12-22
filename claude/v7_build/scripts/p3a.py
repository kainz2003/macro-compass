"""Phase 3A: opening 1 of R2 (1963-95, top 500). 12 x 9 state cells (108) + the frozen inflation rule (1). Plus mechanism splits (2d)."""
from cells import *
from multiprocessing import Pool
F12 = [('roaq', 1), ('GP', 1), ('OperProf', 1), ('EP', 1), ('BM', 1), ('SP', 1), ('sgr', 1), ('AssetGrowth', -1), ('Accruals', -1), ('Investment', -1), ('BookLeverage', 1), ('PayoutYield', 1)]
S9 = ['infl', 'd_infl', 'rate', 'd_rate', 'term', 'credit', 'd_un', 'nfci', 'vol']; W = {'1963-95': ('L5', tr('1963-07', '1995-12')), '1996-2024': ('SP', tr('1996-01', '2024-11'))}
def icser(r, u, tt, lab=None, sub=None):
    y = Y(u, 1); o = np.full(len(tt), np.nan)
    for i, t in enumerate(tt):
        k = np.isfinite(r[t]) & np.isfinite(y[t]) & (True if sub is None else np.isin(SEC[t], sub))
        if k.sum() >= 40: o[i] = np.corrcoef(r[t, k], pd.Series(y[t, k]).rank().values)[0, 1]
    return o
def one(a):
    s, sg = a; out = []; mech = []
    for wn, (u, tt) in W.items():
        r = rnk(s, u, True, sg); ic = icser(r, u, tt)
        for st in S9:
            ts = terc(ST[st].values)[tt]; h, l = ic[ts == 2], ic[ts == 0]; h, l = h[np.isfinite(h)], l[np.isfinite(l)]
            if len(h) < 24 or len(l) < 24: continue
            x = np.where(ts == 2, 1., np.where(ts == 0, 0., np.nan)); k = np.isfinite(x) & np.isfinite(ic); e = ic[k] - np.where(x[k] == 1, h.mean(), l.mean()); infl = 1 + 2 * sum((1 - j / 4) * np.corrcoef(e[j:], e[:-j])[0, 1] for j in (1, 2, 3)); se = np.sqrt((h.var() / len(h) + l.var() / len(l)) * max(infl, 1)); out.append((wn, s, st, h.mean(), l.mean(), h.mean() - l.mean(), se, len(h) / len(tt)))
        if s in ('roaq', 'sgr', 'EP'):
            ts = terc(ST.infl.values)[tt]; dr = ST.d_rate.values[tt]; REAL = [3, 4, 7]                       # energy, chemicals, utilities = real assets
            for lab, sub in (('real-asset sectors', REAL), ('other sectors', [i for i in range(12) if i not in REAL])): q = icser(r, u, tt, sub=sub); mech.append((wn, s, lab, np.nanmean(q[ts == 2]) - np.nanmean(q[ts == 0])))
            for lab, c in (('rates rising', dr > 0), ('rates falling', dr <= 0)): mech.append((wn, s, lab, np.nanmean(ic[(ts == 2) & c]) - np.nanmean(ic[(ts == 0) & c]) if ((ts == 0) & c).sum() > 11 and ((ts == 2) & c).sum() > 11 else np.nan))
            gm = rnk('GP', u); pw = np.where(gm > .5, r, np.nan); q = icser(pw, u, tt); mech.append((wn, s, 'pricing power (GP above median)', np.nanmean(q[ts == 2]) - np.nanmean(q[ts == 0])))
    return out, mech
if __name__ == '__main__':
    for k in (1, 3): Y('L5', k); Y('SP', k)
    with Pool(4) as p: res = p.map(one, F12)
    C = pd.DataFrame([x for r in res for x in r[0]], columns=['window', 'signal', 'state', 'ic_high', 'ic_low', 'diff', 'se', 'pct_high']); C['t'] = C['diff'] / C.se
    for w, q in C.groupby('window'):                                      # shrink toward the state mean effect
        for s, v in q.groupby('state'): mu = np.average(v['diff'], weights=1 / v.se ** 2); tau = max(v['diff'].var() - (v.se ** 2).mean(), 0); C.loc[v.index, 'shrunk'] = mu + tau / (tau + v.se ** 2) * (v['diff'] - mu)
    C.round(4).to_csv(RD + 'p3a_state_cells.csv', index=False); a, b = [C[C.window == w].set_index(['signal', 'state']) for w in W]; j = a.join(b, lsuffix='_old', rsuffix='_new', how='inner')
    print('cells', len(j), 'sign agreement old/new', round((np.sign(j.diff_old) == np.sign(j.diff_new)).mean(), 3), 'corr of effects', round(j.diff_old.corr(j.diff_new), 3)); print(j.groupby('state').apply(lambda q: pd.Series({'agree': (np.sign(q.diff_old) == np.sign(q.diff_new)).mean(), 'corr': q.diff_old.corr(q.diff_new), 'n|t|>2 old': (q.t_old.abs() > 2).sum(), 'n|t|>2 new': (q.t_new.abs() > 2).sum(), 'both same sign': ((q.t_old.abs() > 2) & (q.t_new.abs() > 2) & (np.sign(q.t_old) == np.sign(q.t_new))).sum()})).round(2).to_string())
    print(j.xs('infl', level='state')[['ic_high_old', 'ic_low_old', 'diff_old', 't_old', 'shrunk_old', 'ic_high_new', 'ic_low_new', 'diff_new', 't_new', 'shrunk_new']].round(3).to_string())
    m = pd.DataFrame([x for r in res for x in r[1]], columns=['window', 'signal', 'split', 'd_ic']); m.round(4).to_csv(RD + 'p2d_inflation_mechanism.csv', index=False); print(m.pivot_table(index=['signal', 'split'], columns='window', values='d_ic').round(3).to_string())
    L = []
    for e in ('R2', 'X2', 'X3'):                                           # frozen rule vs T3 and vs the pooled (unconditional) twin
        u, tt = ERAS[e]; tt = tt[tt >= 60] if e == 'R2' else tt; S = {'T3': base_score('T3', u), 'INF+T3': inf_v6(u)}; pc = cond_score(R13, None, u, 0 if u == 'L5' else mi['1996-01']); S['pooled+T3'] = blend(base_score('T3', u), pc, u=u); S['INF alone'] = np.load(O + f'score_INFc_{u}.npy'); S['pooled alone'] = pc
        np.save(O + f'score_POOL_{u}.npy', S['pooled+T3']); 
        for n, s in S.items(): D = run(s, u, tt); L.append(dict(era=e, line=n, **met(D), buy_sell=bsic(s, u, tt)[0]))
    L = pd.DataFrame(L); L.round(4).to_csv(RD + 'p3a_frozen_rule.csv', index=False); print(L[['era', 'line', 'cagr', 'sharpe', 'maxdd', 'active', 'ir', 'buy_sell']].round(3).to_string(index=False))
