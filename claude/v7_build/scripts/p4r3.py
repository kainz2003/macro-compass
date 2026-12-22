"""Phase 4 Round 3: ablation, falsification (is default risk a size bet?), EDGAR-computable simplification, plateau."""
from p4 import *
def resid(x, regs, u='SP'):
    o = np.full(slot.shape, np.nan, np.float32); m = UN[u]
    for t in range(NT):
        k = m[t] & np.isfinite(x[t])
        if k.sum() > 60: A = np.c_[np.ones(k.sum()), np.stack([np.nan_to_num(r[t, k], nan=.5) for r in regs], 1)]; b = np.linalg.lstsq(A, x[t, k], rcond=None)[0]; o[t, k] = x[t, k] - A @ b
    return rank_pct(o, m)
def safe_parts(u): m = UN[u]; return {'ROA': rank_pct(sig('roaq'), m), 'low leverage': rank_pct(-sig('Leverage'), m), 'low vol': rank_pct(-np.array(tvol()), m), 'momentum': rank_pct(sig('Mom12m'), m)}
def SAFE(u, drop=()): L_ = [v for k, v in safe_parts(u).items() if k not in drop]; return rank_pct(mean_rank(L_, 2), UN[u])
if __name__ == '__main__':
    V5, T3 = B['v5-A'], B['T3']; DR = parts_u('SP')['DR']; SZ = rank_pct(cap, sp); VO = rank_pct(np.array(tvol()), sp); MO = rank_pct(sig('Mom12m'), sp); r = []; S_ = SAFE('SP')
    ad = lambda n, s, mech, **kw: r.append(cf(n, s, 'R3', mech, **kw))
    ad('DR alone', DR, 'ablation'); ad('v5-A + SIZE 50% (falsifier)', blend(V5, SZ), 'is DR a size bet?'); ad('v5-A + DR residual to size 50%', blend(V5, resid(DR, [SZ])), 'is DR a size bet?'); ad('v5-A + DR residual to size, vol, momentum 50%', blend(V5, resid(DR, [SZ, VO, MO])), 'accounting part only'); ad('v5-A + low vol 50%', blend(V5, 1 - VO), 'ablation'); ad('v5-A + momentum 50%', blend(V5, MO), 'ablation'); ad('v5-A + DR within-sector 50%', blend(V5, rank_pct(DR, sp, SEC)), 'sector bet?')
    for w in (.2, .4, .6, .7): ad(f'v5-A + DR {w:.0%}', blend(V5, DR, w=[1 - w, w]), 'H11 plateau')
    ad('v5-A + SAFE 50%', blend(V5, S_), 'H10 EDGAR-computable proxy: ROA, low leverage, low vol, momentum'); ad('v5-A + SAFE 30%', blend(V5, S_, w=[.7, .3]), 'H10'); ad('T3 + SAFE 50%', blend(T3, S_), 'H10'); ad('v5-A + SAFE residual to size 50%', blend(V5, resid(S_, [SZ])), 'size bet?')
    for d in safe_parts('SP'): ad(f'v5-A + SAFE 50% without {d}', blend(V5, SAFE('SP', (d,))), 'ablation')
    b = blend(V5, DR); ad('v5-A + DR 50%, cap 15%, sector +/-5%', b, 'H7+H3', cap_w=.15, post=sec_band(.05)); ad('v5-A + SAFE 50%, cap 15%, sector +/-5%', blend(V5, S_), 'H7+H3', cap_w=.15, post=sec_band(.05)); ad('v5-A + SAFE 50%, cap 15%', blend(V5, S_), 'H7', cap_w=.15); ad('v5-A + DR 50%, ex-top10 sleeve', np.where(rk <= 10, np.nan, b), 'edge outside mega-caps', post=lambda t, w, bb: np.where(rk[t] <= 10, bb, 0) + (1 - bb[rk[t] <= 10].sum()) * w / w.sum())
    F = pd.DataFrame(r); F.to_csv(RD + 'ledger_P4_r3.csv', index=False); print(F[['config', 'sharpe_X2', 'sharpe_X3', 'd_active_X2', 'd_active_X3', 'd_sharpe_X2', 'd_sharpe_X3', 'd_maxdd_X2', 'd_maxdd_X3', 'tier']].round(3).to_string(index=False)); k = sp & np.isfinite(DR) & np.isfinite(SZ); k[:mi['2010-07']] = False
    print('corr DR with size/vol/mom', [round(np.corrcoef(DR[k], np.nan_to_num(x[k], nan=.5))[0, 1], 2) for x in (SZ, VO, MO)], 'sign', {s: sgn(s) for s in DRL}, 'SAFE~DR', round(np.corrcoef(DR[k], np.nan_to_num(S_[k], nan=.5))[0, 1], 2), 'coverage L5 1963-79/80-95, MID 96+', [round(float(np.isfinite(sig(DRL[0]))[UN[u] & (np.arange(NT)[:, None] >= mi[a]) & (np.arange(NT)[:, None] <= mi[c])].mean()), 2) for u, a, c in (('L5', '1963-07', '1979-12'), ('L5', '1980-01', '1995-12'), ('MID', '1996-01', '2024-11'))])
