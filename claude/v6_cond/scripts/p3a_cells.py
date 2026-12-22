"""Phase 3A: industry x ratio x macro-state cell models (walk-forward, empirical-Bayes shrinkage) and conditional score panels.
Outputs: scratch v6/p3a.pkl (score panels), results/p3a_cells.csv (91 configs: OOS IC of conditional vs pooled single-ratio
score by era, end-sample shrunk state spreads), results/p3a_effects.csv (largest shrunk sector x state effects)."""
import json, pickle, numpy as np, pandas as pd
from v6lib import *
ctx = build(); me = ctx['me']; mask = ctx['mask']; ind = ctx['ind']; y3 = ctx['y3']
OP = pickle.load(open(O6 + 'osap_panels.pkl', 'rb'))
RAT = {'BM': OP['BM'], 'EP': OP['EP'], 'SP': OP['SP'], 'EntMult': OP['EntMult'], 'roaq': OP['roaq'], 'GP': OP['GP'], 'Accruals': OP['Accruals'],
       'sgr': OP['sgr'], 'ChangeRoA': OP['ChangeRoA'], 'BookLeverage': OP['BookLeverage'], 'PayoutYield': OP['PayoutYield'], 'RD': OP['RD'],
       'Investment': OP['Investment']}
RK = {k: I.ind_rank(v.reindex(index=me, columns=mask.columns), ind, mask) for k, v in RAT.items()}
M = pd.read_pickle(O6 + 'macro.pkl'); Mp = M.copy(); Mp.index = Mp.index.to_period('M')
def st(c):
    x = Mp[c].reindex(me.to_period('M')); x.index = me; return x
STATES = {'term': st('term'), 'credit': st('credit'), 'infl': st('infl'), 'd_real': st('d_real'), 'nfci': st('NFCI'), 'vol': st('vol')}
def terc(x):
    lo = x.expanding(36).quantile(1 / 3); hi = x.expanding(36).quantile(2 / 3)
    return pd.Series(np.where(x > hi, 2, np.where(x < lo, 0, 1)), index=x.index).where(lo.notna() & x.notna())
TS = {k: terc(v) for k, v in STATES.items()}; TS['pooled'] = pd.Series(1, index=me)
sectors = sorted(set(ind.dropna()) - {'NA'})
# monthly within-sector slopes of 3m industry-relative return on centred sector ranks
def slopes(R):
    out = {}
    for g in sectors:
        c = [x for x in mask.columns if ind.get(x) == g]
        r = R[c].where(mask[c]); y = y3[c]; ok = r.notna() & y.notna()
        num = (r * y).where(ok).sum(axis=1); den = (r ** 2).where(ok).sum(axis=1)
        out[g] = (num / den).where(ok.sum(axis=1) >= 6)
    return pd.DataFrame(out)
SL = {k: slopes(v) for k, v in RK.items()}
T = list(me); pos = {d: i for i, d in enumerate(T)}
def predict(sl, ts):
    """walk-forward shrunk prediction pred[t][g] for the state tercile at t, from slopes with tau <= t-3"""
    P = pd.DataFrame(np.nan, index=me, columns=sectors)
    vals = sl.values; tsv = ts.values
    for i in range(48, len(T)):
        h = slice(0, i - 2)                              # months 0..i-3
        s_now = tsv[i]
        if not np.isfinite(s_now):
            continue
        V = vals[h]; S_ = tsv[h]
        pool = np.nanmean(V); g_m, g_se, cell_m, cell_se = [], [], [], []
        for j in range(len(sectors)):
            v = V[:, j]; okv = np.isfinite(v)
            g_m.append(np.nanmean(v) if okv.sum() > 11 else np.nan); g_se.append(np.nanvar(v) / max(okv.sum(), 1))
            sel = okv & (S_ == s_now)
            cell_m.append(np.nanmean(v[sel]) if sel.sum() > 5 else np.nan); cell_se.append(np.nanvar(v[sel]) / max(sel.sum(), 1) if sel.sum() > 5 else np.nan)
        g_m, g_se, cell_m, cell_se = map(np.array, (g_m, g_se, cell_m, cell_se))
        tg = max(np.nanvar(g_m) - np.nanmean(g_se), 0); wg = tg / (tg + g_se); gs = pool + wg * (g_m - pool)
        dev = cell_m - g_m; tc = max(np.nanvar(dev) - np.nanmean(cell_se), 0); wc = tc / (tc + cell_se)
        pr = np.where(np.isfinite(cell_m), gs + wc * dev, gs)
        P.iloc[i] = np.where(np.isfinite(pr), pr, pool)
    return P
def score_from(preds, keys):
    s = 0
    for k in keys:
        pm = preds[k]; g = pd.Series(ind).reindex(mask.columns)
        b = pd.DataFrame({c: pm[g[c]] if g[c] in pm else np.nan for c in mask.columns}, index=me)
        s = s + (b * RK[k]).fillna(0)
    return s.where(mask)
PRED = {}; rows = []
for sname, ts in TS.items():
    for k in RK:
        PRED[(k, sname)] = predict(SL[k], ts)
for k in RK:
    pooled = score_from({k: PRED[(k, 'pooled')]}, [k])
    for sname in TS:
        sc = score_from({k: PRED[(k, sname)]}, [k])
        r = {'ratio': k, 'state': sname}
        for e in ERAS:
            mm = months(ctx, e); mm = mm[mm <= pd.Timestamp('2025-09-30')]
            r[f'ic_{e}'] = sigstats(ctx, sc, mm)[0]; r[f'dic_vs_pooled_{e}'] = r[f'ic_{e}'] - sigstats(ctx, pooled, mm)[0]
        if sname != 'pooled':
            P = PRED[(k, sname)]; tt = TS[sname]
            last = {s: P[tt == s].iloc[-60:].mean() for s in (0, 2)}
            r['state_spread_end'] = float((last[2] - last[0]).abs().max()); r['pct_time_high'] = float((tt.loc['1996':] == 2).mean())
        rows.append(r)
CELL = pd.DataFrame(rows); CELL.round(4).to_csv(RD + 'p3a_cells.csv', index=False)
# effects table: end-sample shrunk slope by sector x tercile for the 10 largest state spreads
eff = []
for (k, sname), P in PRED.items():
    if sname == 'pooled':
        continue
    tt = TS[sname]
    for g in sectors:
        lo, hi = P[g][tt == 0].iloc[-60:].mean(), P[g][tt == 2].iloc[-60:].mean()
        eff.append({'ratio': k, 'state': sname, 'sector': g, 'slope_low': lo, 'slope_high': hi, 'spread': hi - lo})
EF = pd.DataFrame(eff); EF.reindex(EF['spread'].abs().sort_values(ascending=False).index).head(15).round(4).to_csv(RD + 'p3a_effects.csv', index=False)
# 20 strategy score panels
SC = {}
for sname in TS:
    comp = score_from({k: PRED[(k, sname)] for k in RK}, list(RK)).rank(axis=1, pct=True)
    SC[f'A cond composite [{sname}]'] = comp
    SC[f'A cond composite [{sname}] + T3 50/50'] = (0.5 * comp + 0.5 * ctx['score_t3'].rank(axis=1, pct=True)).where(mask)
SEC = {'banks (Money)': (['Money'], {'BM': 1, 'RoE': 1, 'BookLeverage': -1}), 'utilities (Utils)': (['Utils'], {'PayoutYield': 1, 'BookLeverage': -1}),
       'energy/materials': (['Enrgy', 'Chems'], {'SP': 1, 'EntMult': -1}), 'tech (BusEq)': (['BusEq'], {'GP': 1, 'RD': 1, 'SP': 1}),
       'healthcare (Hlth)': (['Hlth'], {'RD': 1, 'Cash': 1}), 'staples/discretionary': (['NoDur', 'Shops', 'Durbl'], {'GP': 1, 'roaq': 1})}
base = ctx['score_t3']
for nm, (gs, wts) in SEC.items():
    c = [x for x in mask.columns if ind.get(x) in gs]
    comp = sum(sg * OP[k].reindex(index=me, columns=c).where(mask[c]).rank(axis=1, pct=True).fillna(0.5) for k, sg in wts.items())
    new = base.copy()
    for t in me:
        b = base.loc[t, c].dropna()
        if len(b) < 3:
            continue
        order = comp.loc[t, b.index].rank(method='first').sort_values().index
        new.loc[t, order] = np.sort(b.values)                     # same score distribution, new ordering inside the sector
    SC[f'A sector pre-test: {nm}'] = new
pickle.dump({'SC': SC, 'TS': TS, 'STATES': STATES}, open(O6 + 'p3a.pkl', 'wb'))
print(CELL.round(3).head(3).to_string()); print(len(CELL), len(SC))
