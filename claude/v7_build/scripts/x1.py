"""Track 1 exploration, rule-based families. Every config: 30% (or stated) blend with T3 or v5-A unless noted; X2/X3 only. Random-signal placebo per family."""
from cells import *
from multiprocessing import Pool
doc = pd.read_csv(O + 'SignalDoc.csv', encoding='latin1').set_index('Acronym'); cov = pd.read_csv(RD + 'signal_coverage.csv').set_index('signal')
use = [s for s in NAMES if cov.c1024[s] >= .5 and cov.c9609[s] >= .5]; sgn = lambda s: float(doc.Sign.get(s, 1)) if np.isfinite(float(doc.Sign.get(s, 1) or 1)) else 1.
IB = lambda s: 0 if any(k in str(doc['Cat.Data'].get(s, '')).lower() for k in ('analyst', '13f', 'option', 'other')) or s in ('ShortInterest', 'DelBreadth') else 1
B = {'T3': base_score('T3', 'SP'), 'v5-A': base_score('V5A', 'SP')}
def ev(name, score, fam, mech, live=1, **kw):
    d, row = {}, dict(family=fam, config=name, mechanism=mech, live=live)
    for e in ('X2', 'X3'): u, tt = ERAS[e]; D = run(score, u, tt, **kw); m, d[e] = delta(D, e); row |= {f'{k}_{e}': round(float(v), 5) for k, v in (m | d[e]).items()}
    row['tier'] = tier(d); row['min_dsh'] = min(d[e]['d_sharpe'] for e in d); return row
def R(s): return rnk(s, 'SP', True, sgn(s))
def job(a):
    k = a[0]
    if k == 'single': s = a[1]; x = R(s); m = str(doc['Cat.Economic'].get(s, 'accounting')); return [ev(f'{s} 30% + {b}', blend(B[b], x, w=[.7, .3]), f'single signal + {b}', f'published predictor: {m}', IB(s)) for b in B]
    if k == 'chg': s = a[1]; v = sig(s); d = v - lagk(v, 12); return [ev(f'12m change in {s} 30% + T3', blend(B['T3'], rank_pct(d * sgn(s), sp, SEC), w=[.7, .3]), 'changes', 'improvement is underreacted to', IB(s))]
    if k == 'ownz':
        s = a[1]; v = sig(s); H = [v]
        for _ in range(4): H.append(lagk(H[-1], 12))
        H = np.stack(H); q = np.where(np.isfinite(H).sum(0) >= 3, (v - np.nanmean(H, 0)) / np.nanstd(H, 0), np.nan); return [ev(f'{s} vs own 5y history 30% + T3', blend(B['T3'], rank_pct(q * sgn(s), sp, SEC), w=[.7, .3]), 'own-history z', 'firm-relative cheapness/quality', IB(s))]
    if k == 'pair': s, q = a[1:]; return [ev(f'{s} x {q} 30% + T3', blend(B['T3'], rank_pct(R(s) * R(q), sp, SEC), w=[.7, .3]), 'pairs', 'multiplicative interaction', IB(s) * IB(q))]
    if k == 'theme':
        c, L = a[1:]; x = rank_pct(mean_rank([R(s) for s in L], max(1, len(L) // 2)), sp); lv = min(IB(s) for s in L); return [ev(f'theme {c} alone', x, 'themes', 'theme average', lv), ev(f'theme {c} 30% + T3', blend(B['T3'], x, w=[.7, .3]), 'themes', 'theme average', lv), ev(f'theme {c} 50% + v5-A', blend(B['v5-A'], x), 'themes', 'theme average', lv)]
    if k == 'state':
        s, b, dr = a[1:]; ts = terc(ST[s].values); return [ev(f'{b} half active when {s} {"high" if dr == 2 else "low"}', B[b], 'state timing', 'regime-dependent pay-off', 1, active=np.where(ts == dr, .5, 1.))]
    if k == 'grid': b, r, bf, q, w = a[1:]; return [ev(f'{b} reb {r}m buffer {bf} q {q} {w}', B[b], 'construction grid', 'turnover vs signal decay', 1, reb=r, buf=bf, q=q, wt=w)]
    if k == 'noise':
        rng = np.random.default_rng(a[1]); f = rng.standard_normal(len(permno)).astype(np.float32); o = np.full(slot.shape, np.nan, np.float32); rho = a[2]
        for t in range(NT): f = rho * f + (1 - rho ** 2) ** .5 * rng.standard_normal(len(permno)).astype(np.float32); o[t] = np.where(g[t], f[np.maximum(slot[t], 0)], np.nan)
        x = rank_pct(o, sp, SEC); return [ev(f'noise {a[1]}', blend(B['T3'], x, w=[.7, .3]), 'PLACEBO noise 30% + T3', 'none'), ev(f'noise {a[1]}', blend(B['v5-A'], x, w=[.7, .3]), 'PLACEBO noise 30% + v5-A', 'none')]
if __name__ == '__main__':
    tried = set(['EarningsSurprise', 'AnnouncementReturn'])                          # 3D used 25/50% blends; still listed here at 30% for completeness of the family
    acc = [s for s in use if any(k in str(doc['Cat.Data'].get(s, '')) for k in ('Accounting',))][:60]; K12 = ['BM', 'EP', 'cfp', 'roaq', 'GP', 'OperProf', 'AssetGrowth', 'ShareIss1Y', 'NetPayoutYield', 'Mom12m', 'IdioVol3F', 'Accruals']
    th = {c: [s for s in use if doc['Cat.Economic'].get(s) == c] for c in doc['Cat.Economic'].dropna().unique()}; th = {c: L for c, L in th.items() if len(L) >= 2}
    J = [('single', s) for s in use] + [('chg', s) for s in acc] + [('ownz', s) for s in acc] + [('pair', a, b) for i, a in enumerate(K12) for b in K12[i + 1:]] + [('theme', c, L) for c, L in th.items()]
    J += [('state', s, b, d) for s in ('infl', 'd_infl', 'rate', 'd_rate', 'term', 'credit', 'd_un', 'nfci', 'vol', 'trend', 'cape', 'real') for b in B for d in (0, 2)]
    J += [('grid', b, r, bf, q, w) for b in B for r in (1, 3, 6, 12) for bf in (0., .1, .2, .3) for q in (.1, .2, .3) for w in ('cap', 'score')]
    N_ = [('noise', i, .97) for i in range(200)]
    with Pool(4) as p: res = p.map(job, J + N_, chunksize=4)
    F = pd.DataFrame([x for r in res for x in r]); PLB = F[F.family.str.startswith('PLACEBO')]; F = F[~F.family.str.startswith('PLACEBO')].reset_index(drop=True); F['batch'] = F.index // 100 + 1
    for b in B:
        q = PLB[PLB.family.str.endswith(b)]; m = F.config.str.contains(b, regex=False)
        for e in ('X2', 'X3'): F.loc[m, f'plc_pct_{e}'] = [(q[f'sharpe_{e}'] < v).mean() for v in F.loc[m, f'sharpe_{e}']]
        F.loc[m, 'p_both'] = [(((q.sharpe_X2 >= a) & (q.sharpe_X3 >= c)).sum() + 1) / (len(q) + 1) for a, c in zip(F.loc[m, 'sharpe_X2'], F.loc[m, 'sharpe_X3'])]
    for f, q in F.groupby('family'):                                                 # BH inside each family
        p = q.p_both.fillna(1).sort_values(); F.loc[p.index, 'bh_q'] = np.minimum.accumulate((p.values * len(p) / np.arange(1, len(p) + 1))[::-1])[::-1]
    F.to_csv(RD + 'ledger_X1.csv', index=False); PLB.to_csv(RD + 'x1_placebo.csv', index=False)
    print('configs', len(F), '| noise LEAD rate', PLB.groupby('family').tier.apply(lambda x: (x == 'LEAD').mean()).round(3).to_dict(), '| noise mean dSharpe', PLB.groupby('family')[['d_sharpe_X2', 'd_sharpe_X3']].mean().round(3).values.tolist())
    print(F.groupby('family').agg(n=('tier', 'size'), leads=('tier', lambda x: (x == 'LEAD').sum()), rate=('tier', lambda x: (x == 'LEAD').mean()), dS2=('d_sharpe_X2', 'mean'), dS3=('d_sharpe_X3', 'mean'), min_q=('bh_q', 'min')).round(3).to_string())
    print('batches: leads above placebo 90th in any era', F[(F.tier == 'LEAD')].assign(ok=lambda d: d[['plc_pct_X2', 'plc_pct_X3']].max(axis=1) > .9).groupby('batch').ok.sum().to_dict())
    print(F[F.tier == 'LEAD'].sort_values('min_dsh', ascending=False).head(25)[['config', 'family', 'd_active_X2', 'd_active_X3', 'd_sharpe_X2', 'd_sharpe_X3', 'plc_pct_X2', 'plc_pct_X3', 'bh_q', 'live']].round(3).to_string(index=False))
