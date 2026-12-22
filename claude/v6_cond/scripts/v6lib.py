"""v6 shared context on the long S&P PIT grid 1996-01..2026-10 (one grid, three eras).
E1 1996-2009: OSAP-proxy rules (frozen v4 rule logic; ML absent pre-2016 as in v4), G1 caps.
E2 2010-07..2015-12 / E3 2016-01..2026-10: frozen v4 blend and v5-A scores, v5 repaired caps (as in v5_engine)."""
import os, sys, json, pickle, numpy as np, pandas as pd
sys.path.insert(0, '/home/user/macro-compass/claude/v5_search/scripts'); sys.path.insert(0, '/home/user/macro-compass/claude/v5_engine/scripts')
from compass.hist import study as ST, interact as I, candidate as C
S = '/tmp/claude-0/s/649389484484/scratchpad/'; O6 = S + 'v6/'; RD = '/home/user/macro-compass/claude/v6_cond/results/'
H = os.path.expanduser('~/.cache/macro-compass/hist/')
ERAS = {'E1': ('1996-01', '2009-12'), 'E2': ('2010-07', '2015-12'), 'E3': ('2016-01', '2026-10')}
CORE = ['accruals', 'fcf_conv', 'issuance', 'sh_yield', 'gpa', 'mom_12_1']          # components with a usable OSAP proxy
ALL9 = ['d_accruals', 'accruals', 'fcf_conv', 'issuance', 'sh_yield', 'gpa', 'cheap_x_capex_cut', 'fcf_x_accrual_gain', 'mom_12_1']


def rules(Cp, names, mask, fw_hist, min_n):
    X = {k: Cp[k].where(mask) for k in names}
    ew24 = fw_hist.where(mask).mean(axis=1).rolling(24, min_periods=12).apply(lambda x: np.prod(1 + x) - 1).shift(1)   # EW 24m return known at t
    if 'mom_12_1' in X:
        X['mom_12_1'] = X['mom_12_1'].where(ew24.reindex(mask.index).fillna(0) >= 0)
    st = np.stack([x.values for x in X.values()]); n = np.isfinite(st).sum(0)
    s = pd.DataFrame(np.where(n >= min_n, np.nanmean(st, 0), np.nan), index=mask.index, columns=mask.columns)
    return s.rank(axis=1, pct=True)


def build(force=False):
    p = O6 + 'ctx_all.pkl'
    if os.path.exists(p) and not force:
        return pickle.load(open(p, 'rb'))
    L = pickle.load(open(H + 'study/long_panel_1995.pkl', 'rb')); me = L['me']; cols = L['uni'].columns
    W1 = pickle.load(open(O6 + 'w1.pkl', 'rb')); cap1 = pickle.load(open(O6 + 'w1_caps.pkl', 'rb'))
    F = pickle.load(open(S + 'F.pkl', 'rb')); v4 = pickle.load(open(S + 'v4_scores.pkl', 'rb'))
    mc5 = pickle.load(open(S + 'v5/mcap_repaired.pkl', 'rb'))
    fw = ST.forward_returns(L['rets'], L['delist'], 1).reindex(index=me, columns=cols)
    fw3 = ST.forward_returns(L['rets'], L['delist'], 3).reindex(index=me, columns=cols)
    ind = W1['ind']
    # masks
    EARLY = pd.DataFrame(np.broadcast_to(np.asarray(me <= pd.Timestamp('2009-12-31'))[:, None], (len(me), len(cols))), index=me, columns=cols)
    m1 = W1['mask'].reindex(index=me, columns=cols).fillna(False).astype(bool) & EARLY
    m2 = F['mask'].reindex(index=me, columns=cols).fillna(False).astype(bool) & ~EARLY
    mask = (m1 | m2)
    ind2 = F['ind'].reindex(cols).fillna(ind)                            # XBRL-era industries where known
    # caps
    mcap = cap1['mcap'].reindex(index=me, columns=cols).where(EARLY).combine_first(mc5.reindex(index=me, columns=cols))
    # scores: E1 proxies; E2/E3 frozen v4 blend / v5-A
    Cp = W1['C']
    t3_core = rules(Cp, CORE, m1, fw, 3); t3_all9 = rules(Cp, ALL9, m1, fw, 4)
    v5a_core = rules(Cp | {'roa': Cp['roa']}, CORE + ['roa'], m1, fw, 3)
    import v5 as V5
    v5a_post = V5.blend_c(V5.signal('S1', extra=V5.comps('S1', 'rank', 'ind', ['roa'])))
    b4 = v4['blend4'].reindex(index=me, columns=cols)
    late = ~EARLY
    score_t3 = t3_core.where(~late).combine_first(b4.where(late))
    score_v5a = v5a_core.where(~late).combine_first(v5a_post.reindex(index=me, columns=cols).where(late))
    score_t3_all9 = t3_all9.where(~late).combine_first(b4.where(late))
    # benchmark, bills
    KF = pickle.load(open(S + 'fac/data/all.pkl', 'rb'))
    rf = list(KF['KF']['F-F_Research_Data_Factors_CSV'].values())[0]['RF'].copy(); rf.index = rf.index.to_timestamp('M')
    tb = rf.reindex(me.to_period('M').to_timestamp('M')); tb.index = me; tb = tb.shift(-1)
    sp = C.sp500_tr(me).shift(-1)
    y1 = I.ind_relative(fw.where(mask), ind2); y3 = I.ind_relative(fw3.where(mask), ind2)
    ctx = dict(mask=mask, ind=ind2, mcap=mcap, fw1=fw, fw3=fw3, y1=y1, y3=y3, tb=tb, sp=sp, score=score_t3, score_t3=score_t3,
               score_v5a=score_v5a, score_t3_all9=score_t3_all9, cap_src=cap1['src'], Cp=Cp, me=me)
    pickle.dump(ctx, open(p, 'wb')); return ctx


def months(ctx, era):
    a, b = ERAS[era]; return ctx['mask'].loc[a:b].index


def sigstats(ctx, score, mm):
    sc = score.reindex(mm).where(ctx['mask'].reindex(mm)); y = ctx['y1'].reindex(mm)
    ic = sc.rank(axis=1).corrwith(y.rank(axis=1), axis=1).mean()
    pr = sc.rank(axis=1, pct=True); f = ctx['fw1'].reindex(mm)
    return float(ic), float((f.where(pr > .8).mean(axis=1) - f.where(pr <= .2).mean(axis=1)).mean() * 12)
