"""RE block: every v7 row voided or mis-signed, re-run with documented directions on three eras; exits and stop-losses redone on T3, v5-A, C5."""
from v8lib import *
R = pd.read_csv(RD + 'signal_registry.csv').set_index('signal'); cov = pd.read_csv(RD7 + 'signal_coverage.csv').set_index('signal'); X1 = pd.read_csv(RD7 + 'ledger_X1.csv'); doc = pd.read_csv(O + 'SignalDoc.csv', encoding='latin1').set_index('Acronym')
osap = R.basis.str.startswith('OSAP'); fix = [s for s in R.index if R.direction.notna()[s] and not osap[s] and cov.c1024[s] >= .5 and cov.c9609[s] >= .5]; W = [s for s in fix if R.v7_wrong_direction[s]]
def jb(a):
    k, s = a; B = {'T3': T3(), 'v5-A': V5(), 'C5': C5()}
    if k == 'single': x = S(s); return [ev(f'{s} 30% + {b}', blend(B[b], x, w=[.7, .3]), 'RE single', 'published direction', signal_ := 1) | dict(signal=s) for b in ('T3', 'v5-A')]
    if k == 'chg': v = sig(s) * direction(s); return [ev(f'12m change in {s} 30% + T3', blend(B['T3'], rank_pct(v - lagk(v, 12), sp, SEC), w=[.7, .3]), 'RE change', 'improvement underreacted') | dict(signal=s)]
    if k == 'ownz':
        v = sig(s) * direction(s); H = [v]
        for _ in range(4): H.append(lagk(H[-1], 12))
        H = np.stack(H); q = np.where(np.isfinite(H).sum(0) >= 3, (v - np.nanmean(H, 0)) / np.nanstd(H, 0), np.nan); return [ev(f'{s} vs own 5y history 30% + T3', blend(B['T3'], rank_pct(q, sp, SEC), w=[.7, .3]), 'RE own-history', 'firm-relative') | dict(signal=s)]
    if k == 'theme':
        F_ = ('FailureProbability', 'FailureProbabilityJune'); DR = rank_pct(mean_rank([S(x) for x in F_], 1), sp); VP = comp(S('BM'), S('OperProf'), 'SP'); QV = rank_pct(mean_rank([S('OperProf'), VP, DR], 2), sp); o = []
        for b in ('T3', 'v5-A', 'C5'):
            for n, c in (('low default risk', DR), ('QV', QV)):
                for w in (.3, .5): o.append(ev(f'{b} + {n} {w:.0%}', blend(B[b], c, w=[1 - w, w]), 'RE round 1', 'safety premium') | dict(signal=';'.join(F_)))
        SZ = rank_pct(cap, sp); o.append(ev('low default risk alone', DR, 'RE round 3', 'ablation') | dict(signal=';'.join(F_))); o.append(ev('v5-A + low default risk within sector 50%', blend(B['v5-A'], rank_pct(DR, sp, SEC)), 'RE round 3', 'ablation')); o.append(ev('v5-A + size 50% (falsifier)', blend(B['v5-A'], SZ), 'RE round 3', 'ablation')); return o
    b = B[s]; r3 = 1 + np.nan_to_num(rt); t3 = r3 * (1 + np.nan_to_num(lagk(rt, 1))) * (1 + np.nan_to_num(lagk(rt, 2))) - 1; vr = rank_pct(np.array(tvol()), sp); mr = rank_pct(sig('Mom12m'), sp); o = []; A = lambda n, x, m, **kw: o.append(ev(f'{s} {n}', x, 'RE round 2 exits', m, **kw))
    for x in (.15, .25, .35): A(f'exit names down >{x:.0%} in 3m', np.where(t3 < -x, b * .3, b), 'value traps')
    A('stop-loss: monthly check, names down >25% in 3m', np.where(t3 < -.25, b * .3, b), 'stop-loss', reb=1); A('stop-loss: monthly check, names down >15% in 1m', np.where(rt < -.15, b * .3, b), 'stop-loss', reb=1)
    A('exit bottom-decile 12m momentum', np.where(mr < .1, b * .3, b), 'value traps'); A('exit bottom-quintile 12m momentum', np.where(mr < .2, b * .3, b), 'value traps')
    for x in (.9, .8): A(f'exclude volatility above percentile {x}', np.where(vr > x, b * .3, b), 'lottery demand')
    A('time stop: refresh all names every 12m', b, 'signal decay', reb=12, buf=0.); ex = tr('1996-01', '2024-11'); D = run(b, 'SP', ex); a = pd.Series(D['net'] - D['bench']); c = a.cumsum(); act = np.ones(NT); act[ex] = np.where((c - c.rolling(36, min_periods=1).max()).shift(1).fillna(0) < -.05, .5, 1.); A('drawdown dial on active bet', b, 'risk dial', active=act); act = np.ones(NT); act[ex] = (a.rolling(12).std().expanding(24).median() / a.rolling(12).std()).shift(1).clip(.4, 1).fillna(1).values; A('active scaled by trailing active volatility', b, 'risk dial', active=act)
    return o
if __name__ == '__main__':
    [f() for f in (T3, V5, C5)]; J = [('single', s) for s in fix] + [('chg', s) for s in W] + [('ownz', s) for s in W] + [('theme', '')] + [('exit', b) for b in ('T3', 'v5-A', 'C5')]
    F = pd.DataFrame([y for o in pmap(jb, J, 2) for y in o]); F.to_csv(RD + 'ledger_RE.csv', index=False); print(len(F), F.groupby('family').tier.value_counts().unstack().to_string()); print(F[F.tier == 'LEAD'].sort_values('min_dsh', ascending=False)[['config', 'd_sharpe_R1', 'd_sharpe_X2', 'd_sharpe_X3', 'mean_dact', 'mean_dC5']].head(12).round(3).to_string(index=False)); print(F[F.family == 'RE round 2 exits'][['config', 'd_sharpe_R1', 'd_sharpe_X2', 'd_sharpe_X3', 'd_maxdd_R1', 'mean_dC5', 'tier']].round(3).to_string(index=False))
