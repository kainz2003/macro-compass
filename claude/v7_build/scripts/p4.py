"""Phase 4: three self-improvement rounds. Selection only on X2/X3 with the frozen LEAD rule; next-round base = live config with the highest min(X2,X3) delta Sharpe."""
from x1 import *
from cells import *
CONF = {}
def cf(name, score, fam, mech, live=1, **kw): CONF[name] = (score, kw); return ev(name, score, fam, mech, live, **kw)
def parts_u(u):
    Q = lambda s: rnk(s, u, True, sgn(s)); m = UN[u]; op = Q('OperProf'); vp = rank_pct(Q('BM') * Q('OperProf'), m, SEC); dr = rank_pct(mean_rank([Q(s) for s in DRL], max(1, len(DRL) // 2)), m); return dict(OP=op, VP=vp, DR=dr, QV=rank_pct(mean_rank([op, vp, dr], 2), m))
DRL = [s for s in use if doc['Cat.Economic'].get(s) == 'default risk']
def sec_band(d):
    def post(t, w, b):
        s = np.maximum(SEC[t], 0).astype(int); bs = np.bincount(s, b, 12); w = w / w.sum(); ws = np.bincount(s, w, 12)
        tg = np.clip(ws, np.maximum(bs - d, 0), bs + d); tg = np.where(ws > 0, tg, 0); tg /= tg.sum(); return w * (tg / np.where(ws > 0, ws, 1))[s]
    return post
def mega(fr):
    def post(t, w, b): w = w / w.sum(); fl = np.where(rk[t] <= 10, b * fr, 0); lift = np.maximum(fl - w, 0); o = w * (1 - lift.sum()) + lift; return o
    return post
if __name__ == '__main__':
    T3, V5, INF, M12 = B['T3'], B['v5-A'], inf_v6('SP'), rank_pct(mean_rank([np.load(O + f'ml_{m}_h12.npy') for m in ('ridge', 'enet', 'gbm', 'rf')], 2), sp); C = parts_u('SP'); print('default-risk theme =', DRL)
    r = []
    for bn, b in B.items():
        for cn, c in C.items():
            for w in (.3, .5): r.append(cf(f'{bn} + {cn} {w:.0%}', blend(b, c, w=[1 - w, w]), 'R1', 'H1 remove the short-quality bet'))
    for n, L_ in {'T3+v5A+INF': [T3, V5, INF], 'T3+v5A+ML12': [T3, V5, M12], 'v5A+ML12+DR': [V5, M12, C['DR']], 'T3+v5A+INF+ML12+QV': [T3, V5, INF, M12, C['QV']]}.items(): r.append(cf('ensemble ' + n, blend(*L_), 'R1', 'H2 averaging'))
    for bn, b in B.items(): r.append(cf(f'{bn} persistent (3m-ago rank > .6)', np.where(np.nan_to_num(lagk(b, 3), nan=1) > .6, b, b * .75), 'R1', 'H4 persistence')); r.append(cf(f'{bn} mega-cap floor 50% of index weight', b, 'R1', 'H3 mega-cap deviation', post=mega(.5)))
    for bn, b in B.items():
        for d in (0., .03, .05): r.append(cf(f'{bn} sector band +/-{d:.0%}', b, 'R1', 'H3 sector deviation', post=sec_band(d)))
    R1 = pd.DataFrame(r); best = R1[(R1.tier == 'LEAD') & (R1.live == 1)].sort_values('min_dsh').iloc[-1].config; bs, _ = CONF[best]; print('ROUND 1', len(R1), 'leads', (R1.tier == 'LEAD').sum(), 'base ->', best)
    r3 = (1 + np.nan_to_num(rt)); l1 = lagk(rt, 1); l2 = lagk(rt, 2); t3 = r3 * (1 + np.nan_to_num(l1)) * (1 + np.nan_to_num(l2)) - 1; vr = rank_pct(np.array(tvol()), sp); mr = rank_pct(sig('Mom12m'), sp); r = []; nm = 'BASE'
    for x in (.15, .25, .35): r.append(cf(f'{nm} drop names down >{x:.0%} in 3m', np.where(t3 < -x, bs * .3, bs), 'R2', 'H5 value traps'))
    r.append(cf(f'{nm} stop: monthly, drop names down >25% in 3m', np.where(t3 < -.25, bs * .3, bs), 'R2', 'H5 stop-loss', reb=1)); r.append(cf(f'{nm} drop bottom-decile 12m momentum', np.where(mr < .1, bs * .3, bs), 'R2', 'H5 value traps')); r.append(cf(f'{nm} drop bottom-quintile 12m momentum', np.where(mr < .2, bs * .3, bs), 'R2', 'H5 value traps'))
    for x in (.9, .8): r.append(cf(f'{nm} exclude vol above pct {x}', np.where(vr > x, bs * .3, bs), 'R2', 'H6 low volatility'))
    for x in (.05, .1, .15, .2): r.append(cf(f'{nm} cap {x:.0%}', bs, 'R2', 'H7 name caps', cap_w=x))
    for k, kw in {'score-weighted cap': dict(wt='score'), 'inverse vol': dict(wt='iv'), 'sqrt cap': dict(wt='sqrt'), 'equal weight': dict(wt='ew'), 'reb 1m': dict(reb=1), 'reb 6m': dict(reb=6), 'reb 12m': dict(reb=12), 'buffer 0': dict(buf=0.), 'buffer .1': dict(buf=.1), 'buffer .3': dict(buf=.3), 'q .10': dict(q=.1), 'q .30': dict(q=.3), 'q .15': dict(q=.15)}.items(): r.append(cf(f'{nm} {k}', bs, 'R2', 'H8 plateau / construction', **kw))
    for d in (.03, .05): r.append(cf(f'{nm} sector band +/-{d:.0%}', bs, 'R2', 'H3 sector deviation', post=sec_band(d)))
    r.append(cf(f'{nm} mega-cap floor 50%', bs, 'R2', 'H3', post=mega(.5)))
    ex = tr('1998-01', '2025-11'); D = run(bs, 'SP', ex); a = pd.Series(D['net'] - D['bench'], index=ex); act = np.ones(NT); act[ex] = (a.rolling(12).std().expanding(24).median() / a.rolling(12).std()).shift(1).clip(.4, 1).fillna(1).values; r.append(cf(f'{nm} active scaled by trailing active vol', bs, 'R2', 'H9 risk dial', active=act)); c = a.cumsum(); act2 = np.ones(NT); act2[ex] = np.where((c - c.rolling(36, min_periods=1).max()).shift(1).fillna(0) < -.05, .5, 1.); r.append(cf(f'{nm} drawdown dial on active bet', bs, 'R2', 'H9 risk dial', active=act2))
    R2 = pd.DataFrame(r); print('ROUND 2', len(R2), 'leads', (R2.tier == 'LEAD').sum())
    W = {'R1': R1, 'R2': R2}
    for k, f in W.items(): print(f[['config', 'd_active_X2', 'd_active_X3', 'd_sharpe_X2', 'd_sharpe_X3', 'd_maxdd_X2', 'd_maxdd_X3', 'tier']].round(3).sort_values('d_sharpe_X3', ascending=False).to_string(index=False))
    pd.concat([R1, R2]).to_csv(RD + 'ledger_P4_r12.csv', index=False); json.dump(dict(base=best), open(O + 'p4.json', 'w'))
