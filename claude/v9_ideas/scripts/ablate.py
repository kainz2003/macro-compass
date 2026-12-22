"""Idea 46: remove one rule at a time. Six proxy rules in all eras; the nine v4 rules in 2010-25."""
import sys; sys.path.insert(0, '/home/user/macro-compass/claude/v9_data/scripts'); from v9lib import *; import g4_rules as G4
R9 = ('d_accruals', 'accruals', 'fcf_conv', 'issuance', 'sh_yield', 'gpa', 'cheap_x_capex_cut', 'fcf_x_accrual_gain', 'mom_12_1')
def one(a):
    k, drop, e = a; u, tt = ERAS[e]
    if k == 'proxy': P = core_parts(u, False); s = rank_pct(np.round(mean_rank([np.asarray(v, float) for n, v in P.items() if n != drop], 3), 6), UN[u])
    else: s = rank_pct(np.round(np.nanmean(np.stack([PN[n] for n in R9 if n != drop]), 0), 6), UN[u])
    m = met(run(s, u, tt)); return dict(score=k, without=drop or 'nothing', era=e, active=m['active'], sharpe=m['sharpe'], buy_sell=np.nanmean(bsic(s, u, tt)[0]) * 12)
PN = {n: G4.slotpanel(G4.F['R'][n]) for n in R9}
if __name__ == '__main__':
    J = [('proxy', d, e) for d in [None] + list(core_parts('SP', False)) for e in EE] + [('v4 rules', d, e) for d in (None,) + R9 for e in ('E3', 'E4')]; F = pd.DataFrame(pmap(one, J, 2)); b = F[F.without == 'nothing'].set_index(['score', 'era']); F['d_active'] = [r.active - b.loc[(r.score, r.era), 'active'] for r in F.itertuples()]; F['d_sharpe'] = [r.sharpe - b.loc[(r.score, r.era), 'sharpe'] for r in F.itertuples()]; F.round(4).to_csv(RD9 + 'ablation.csv', index=False); print(F.pivot_table(index=['score', 'without'], columns='era', values='d_sharpe').round(3).to_string()); print(b[['active', 'sharpe']].round(3).T.to_string())
