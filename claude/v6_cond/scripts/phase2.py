"""Phase 2: one-shot W1 (1996-2009) test of frozen T3, v5-A and v4 EW; reference E2/E3; crash windows; sensitivities."""
import json, pickle, numpy as np, pandas as pd
from v6lib import *
from v5eng import run, metrics
from v5lib import paired_ci, f_mean, f_sharpe, f_mdd
ctx = build()
T3 = dict(mode='list', q=0.2, buf=0.2, reb='q'); V4EW = dict(mode='list', q=0.2, buf=0.0, reb='m', ew=True)
CANDS = {'T3': (T3, 'score_t3'), 'v5-A': (T3, 'score_v5a'), 'v4 EW': (V4EW, 'score_t3')}
rows, ser = [], {}
def one(name, cfg, key, era, cx=ctx, mm=None, tag=''):
    mm = months(cx, era) if mm is None else mm
    D = run(cx, mm, dict(cfg, score=cx[key])); m = metrics(D, cx); ic, bs = sigstats(cx, cx[key], mm)
    sp = cx['sp'].reindex(D.index); a = D['net'] - sp
    r = {'cand': name, 'era': era + tag, 'cagr': m['cagr'], 'sp_cagr': float((1 + sp).prod() ** (12 / len(sp)) - 1), 'active_vs_sp': a.mean() * 12,
         'ir_vs_sp': a.mean() / a.std() * np.sqrt(12), 'sharpe': m['sharpe'], 'maxdd': m['maxdd'], 'calmar': m['calmar'], 'ic': ic, 'buy_sell': bs,
         'turnover': m['turnover'], 'aftertax_cagr': m['aftertax_cagr']}
    for lab, a0, b0 in (('dotcom_2000_03_2002_09', '2000-03', '2002-09'), ('gfc_2007_10_2009_03', '2007-10', '2009-03')):
        x = D['net'].loc[a0:b0]; y = sp.loc[a0:b0]
        r[lab] = float((1 + x).prod() - (1 + y).prod()) if len(x) else np.nan
    rows.append(r); ser[(name, era + tag)] = D; return D
for era in ('E1', 'E2', 'E3'):
    for nm, (cfg, key) in CANDS.items():
        one(nm, cfg, key, era)
# sensitivities on E1
mm = months(ctx, 'E1'); ex = mm[~((mm >= '2000-01-01') & (mm <= '2002-12-31')) & ~((mm >= '2008-01-01') & (mm <= '2009-12-31'))]
for nm, (cfg, key) in CANDS.items():
    D = ser[(nm, 'E1')].reindex(ex).dropna(how='all'); sp = ctx['sp'].reindex(D.index); a = D['net'] - sp
    rows.append({'cand': nm, 'era': 'E1 ex 2000-02, 2008-09', 'active_vs_sp': a.mean() * 12, 'ir_vs_sp': a.mean() / a.std() * np.sqrt(12),
                 'sharpe': (D['net'] - ctx['tb'].reindex(D.index)).mean() / D['net'].std() * np.sqrt(12)})
one('T3 (all-9 proxies)', T3, 'score_t3_all9', 'E1')
cx_dv = dict(ctx, mcap=ctx['mcap'].where(ctx['cap_src'].reindex_like(ctx['mcap']) == 'cover'))   # cover-only caps (dvol-implied names dropped from weights)
one('T3 (cover-only caps)', T3, 'score_t3', 'E1', cx=cx_dv)
# paired CIs on E1
ci = {}
for a_, b_, lab in (('T3', None, 'T3 - S&P'), ('v5-A', 'T3', 'v5-A - T3'), ('T3', 'v4 EW', 'T3 - v4 EW')):
    x = ser[(a_, 'E1')]['net']; y = ctx['sp'].reindex(x.index) if b_ is None else ser[(b_, 'E1')]['net'].reindex(x.index)
    ci[lab] = {k: paired_ci(x, y, fn)[:3] for k, fn in (('return', f_mean), ('sharpe', f_sharpe), ('maxdd', f_mdd))}
R = pd.DataFrame(rows); R.round(4).to_csv(RD + 'phase2_w1.csv', index=False)
json.dump(ci, open(RD + 'phase2_ci.json', 'w'), indent=1)
pickle.dump(ser, open(O6 + 'phase2_series.pkl', 'wb'))
cov = ctx['cap_src'].loc['1996':'2009'].where(ctx['mask'].loc['1996':'2009'])
print(R.round(3).to_string(index=False)); print(json.dumps(ci)); print('cover share of member-months', float((cov == 'cover').sum().sum() / cov.notna().sum().sum()))
