"""Correction: signals without a documented sign. Variant inherits its base signal's sign; no base sign -> direction undocumented -> VOID.
Voided rows stay in the ledger (counted). Affected-but-fixable configs are re-run. Then round 2/3 redone on the best VALID live base."""
import x1, p4
from p4 import *
def base_of(s):
    for c in (s.replace('_q', ''), s.replace('Quarterly', ''), s.replace('Quart', ''), s.replace('June', ''), s[:-1] if s.endswith('q') else s):
        if c != s and c in doc.index and np.isfinite(float(doc.Sign.get(c) or np.nan)): return c
MISS = [s for s in use if s not in doc.index or not np.isfinite(float(doc.Sign.get(s) if doc.Sign.get(s) is not None else np.nan))]; INH = {s: float(doc.Sign[base_of(s)]) for s in MISS if base_of(s)}; UND = [s for s in MISS if s not in INH]; BAD = [s for s, v in INH.items() if v != 1.]
old = x1.sgn; new = lambda s: INH.get(s, old(s)); 
for m in (x1, p4): m.sgn = new
def R_(s): return rank_pct(sig(s) * new(s), sp, SEC)
x1.R = R_
if __name__ == '__main__':
    print('undocumented', len(UND), '| inherited', len(INH), '| wrong sign before', BAD)
    F = pd.read_csv(RD + 'ledger_X1.csv'); th = {c: [s for s in use if doc['Cat.Economic'].get(s) == c] for c in doc['Cat.Economic'].dropna().unique()}; tb = {c for c, L in th.items() if set(L) & set(BAD + UND)}
    def void(r):
        w = r.config.split(' ')
        if r.family in ('changes', 'own-history z') or r.family.startswith('single'): s = w[3] if r.config.startswith('12m change') else w[0]; return s in BAD + UND
        if r.family == 'themes': return any(r.config.startswith(f'theme {c} ') for c in tb)
        return False
    F['void'] = F.apply(void, axis=1); F.to_csv(RD + 'ledger_X1.csv', index=False); print('X1 rows voided', F.void.sum(), 'of', len(F), '| LEAD rate valid rows', F[~F.void].groupby('family').tier.apply(lambda x: (x == 'LEAD').mean()).round(3).to_dict())
    acc = set(F[F.family == 'changes'].config.str.split(' ').str[3]); J = [('single', s) for s in BAD] + [('chg', s) for s in BAD if s in acc] + [('ownz', s) for s in BAD if s in acc]
    for c in tb:
        L = [s for s in th[c] if s not in UND]
        if len(L) >= 2: J.append(('theme', c, L))
    res = pd.DataFrame([y for j in J for y in x1.job(j)]); PLB = pd.read_csv(RD + 'x1_placebo.csv'); res['batch'] = 12; res['void'] = False
    for e in ('X2', 'X3'): res[f'plc_pct_{e}'] = [(PLB[PLB.family.str.endswith('v5-A' if 'v5-A' in c else 'T3')][f'sharpe_{e}'] < v).mean() for c, v in zip(res.config, res[f'sharpe_{e}'])]
    res.to_csv(RD + 'ledger_X1_fixed.csv', index=False); print('re-run', len(res), 'leads', (res.tier == 'LEAD').sum()); print(res[res.tier == 'LEAD'].sort_values('min_dsh').tail(5)[['config', 'd_sharpe_X2', 'd_sharpe_X3']].round(3).to_string(index=False))
    # Round 2/3 redo on the best valid live base
    A = pd.concat([F[~F.void], res]); q = A[(A.tier == 'LEAD') & (A.live == 1)].sort_values('min_dsh', ascending=False); print('top valid live leads\n', q.head(8)[['config', 'family', 'min_dsh', 'plc_pct_X2', 'plc_pct_X3']].round(3).to_string(index=False))
    T3, V5 = B['T3'], B['v5-A']; Q = lambda s: rnk(s, 'SP', True, old(s)); BMr, OPr = Q('BM'), Q('OperProf'); VP = rank_pct(BMr * OPr, sp, SEC); base = blend(T3, VP, w=[.7, .3]); r = []; ad = lambda n, s, m, **k: r.append(cf(n, s, 'R2redo', m, **k))
    for x in (.1, .15): ad(f'VPbase cap {x:.0%}', base, 'H7', cap_w=x)
    for k, kw in {'score-weighted cap': dict(wt='score'), 'equal weight': dict(wt='ew'), 'reb 1m': dict(reb=1), 'reb 6m': dict(reb=6), 'buffer .1': dict(buf=.1), 'buffer .3': dict(buf=.3), 'q .15': dict(q=.15), 'q .30': dict(q=.3)}.items(): ad(f'VPbase {k}', base, 'H8 plateau', **kw)
    ad('VPbase sector band +/-5%', base, 'H3', post=sec_band(.05)); ad('VPbase cap 15%, sector +/-5%', base, 'H7+H3', cap_w=.15, post=sec_band(.05))
    for w in (.1, .2, .4, .6): ad(f'T3 + VP {w:.0%}', blend(T3, VP, w=[1 - w, w]), 'H11 plateau')
    ad('T3 + BM 30%', blend(T3, BMr, w=[.7, .3]), 'ablation'); ad('T3 + mean(BM, OP) 30% (additive)', blend(T3, rank_pct(BMr + OPr, sp, SEC), w=[.7, .3]), 'ablation: product vs sum'); ad('VP alone', VP, 'ablation'); ad('T3 + VP 30% + ROA (v5-A) mix', blend(T3, V5, VP, w=[.35, .35, .3]), 'H2')
    Z = pd.DataFrame(r); Z.to_csv(RD + 'ledger_P4_redo.csv', index=False); print(Z[['config', 'sharpe_X2', 'sharpe_X3', 'd_active_X2', 'd_active_X3', 'd_sharpe_X2', 'd_sharpe_X3', 'd_maxdd_X2', 'd_maxdd_X3', 'tier', 'min_dsh']].round(3).to_string(index=False))
