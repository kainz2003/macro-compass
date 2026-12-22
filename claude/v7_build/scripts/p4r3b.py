"""Round 3b: sign audit of every signal used, and the correctly named / correctly signed versions of the default-risk lead."""
from p4 import *
if __name__ == '__main__':
    raw = doc.Sign; print(doc.loc[DRL, ['Cat.Signal', 'Sign', 'Year', 'LongDescription']].to_string()); miss = [s for s in use if s not in raw.index or not np.isfinite(float(raw.get(s) if raw.get(s) is not None else np.nan))]
    print('signals with no documented sign (defaulted to +1):', len(miss), 'of', len(use), miss[:12])
    fam = {}                                                                                  # same-construct variants with opposite signs
    for s in use:
        b = s.replace('_q', '').replace('June', '').replace('Quarterly', '').replace('Quart', '')
        if b != s and b in use and sgn(b) != sgn(s): fam[s] = (sgn(b), sgn(s))
    print('variant pairs with contradictory signs:', fam)
    V5 = B['v5-A']; F, J = sig('FailureProbability'), sig('FailureProbabilityJune'); r = []; ad = lambda n, s, m: r.append(cf(n, s, 'R3b', m))
    low = rank_pct(-F, sp, SEC); ad('v5-A + low failure probability 50% (correct sign)', blend(V5, low), 'safety premium'); ad('v5-A + low failure probability 30%', blend(V5, low, w=[.7, .3]), 'safety premium'); ad('v5-A + low FP both variants 50%', blend(V5, rank_pct(mean_rank([low, rank_pct(-J, sp, SEC)], 1), sp)), 'safety premium'); ad('v5-A + FP improvement since June 50%', blend(V5, rank_pct(J - F, sp, SEC)), 'POST HOC: improving distress risk underreacted'); ad('v5-A + FP 12m improvement 50%', blend(V5, rank_pct(lagk(F, 12) - F, sp, SEC)), 'POST HOC: same idea, clean definition')
    Q = pd.DataFrame(r); Q.to_csv(RD + 'ledger_P4_r3b.csv', index=False); print(Q[['config', 'sharpe_X2', 'sharpe_X3', 'd_active_X2', 'd_active_X3', 'd_sharpe_X2', 'd_sharpe_X3', 'tier']].round(3).to_string(index=False))
