"""Final evaluation: finalists vs T3 / v4 EW / v5-A by era, placebo percentiles (P1/P2), paired CIs, DSR (cumulative N),
crisis-exclusion sensitivity, D6 index-deletion re-test on W1, after-tax and 10 bp. Writes results/final_*.csv/json."""
import json, pickle, numpy as np, pandas as pd
from v6lib import *
from v5eng import run, metrics
from v5lib import paired_ci, f_mean, f_sharpe, f_mdd, dsr
ctx = build()
ST_ = pickle.load(open(O6 + 'p3_store.pkl', 'rb')); TR = pd.read_csv('/home/user/macro-compass/claude/v6_cond/trials.csv')
PL = pd.read_csv(O6 + 'v6_placebo.csv'); summ = json.load(open(RD + 'p3_summary.json'))
names = ST_['CFnames']; store = ST_['store']
tiers = TR.groupby('id')['tier'].first(); dS = TR.groupby('id')['d_sharpe'].mean()
pt = [i for i in dS.sort_values(ascending=False).index if tiers[i] == 'PAPER-TRACK CANDIDATE']
fin = pt[:4]
N_CUM = 1881 + 152 + 300
rows, cis = [], {}
def stats(net, act, e):
    tb = ctx['tb'].reindex(net.index); w = (1 + net).cumprod(); dd = (w / w.cummax() - 1).min(); cg = w.iloc[-1] ** (12 / len(w)) - 1
    sp = ctx['sp'].reindex(net.index)
    return {'cagr': cg, 'sharpe': (net - tb).mean() / net.std() * np.sqrt(12), 'maxdd': dd, 'calmar': cg / abs(dd), 'active': act.mean() * 12,
            'ir': act.mean() / act.std() * np.sqrt(12), 'vs_sp': (net - sp).mean() * 12}
lines = {'T3': ST_['base'], 'v5-A': ST_['v5a']} | {names[i]: store[i] for i in fin}
for nm, d in lines.items():
    for e in ('E1', 'E2', 'E3'):
        net, act = d[e]['_net'], d[e]['_act']; s = stats(net, act, e)
        for k, lab in (('active', 'active'), ('sharpe', 'sharpe')):
            col = f'{k}_{e}'; s[f'P1_pct_{lab}'] = float((PL[PL.kind == 'P1'][col] < s[k]).mean()); s[f'P2_pct_{lab}'] = float((PL[PL.kind == 'P2'][col] < s[k]).mean())
        tr = TR[(TR.config == nm) & (TR.era == e)]
        if len(tr):
            s |= {'buy_sell': tr['buy_sell'].iloc[0], 'turnover': tr['turnover'].iloc[0], 'aftertax_cagr': tr['aftertax_cagr'].iloc[0]}
        if nm != 'T3':
            b = ST_['base'][e]['_net']; v = ST_['v4ew'][e]['_net']
            for lab, ref in (('vsT3', b), ('vsV4', v)):
                for k, fn in (('ret', f_mean), ('sharpe', f_sharpe), ('mdd', f_mdd)):
                    p, lo, hi, _ = paired_ci(net, ref.reindex(net.index), fn); s[f'd{k}_{lab}'] = f'{p:+.3f} [{lo:+.3f},{hi:+.3f}]'
        rows.append({'line': nm, 'era': e} | s)
for e in ('E1', 'E2', 'E3'):
    net = ST_['v4ew'][e]['_net']; rows.append({'line': 'v4 EW (frozen)', 'era': e} | stats(net, net * 0, e))
FT = pd.DataFrame(rows); FT.round(4).to_csv(RD + 'final_lines.csv', index=False)
# DSR (active, pooled eras) and crisis-exclusion sensitivity
srs = [pd.concat([store[i][e]['_act'] for e in ('E1', 'E2', 'E3')]) for i in store]
vsr = float(np.nanvar([x.mean() / x.std() for x in srs]))
sens = {}
for nm, d in lines.items():
    a = pd.concat([d[e]['_act'] for e in ('E1', 'E2', 'E3')]); n = pd.concat([d[e]['_net'] for e in ('E1', 'E2', 'E3')])
    ex = ~(((a.index >= '2000-01-01') & (a.index <= '2002-12-31')) | ((a.index >= '2008-01-01') & (a.index <= '2009-12-31')) | ((a.index >= '2020-01-01') & (a.index <= '2020-12-31')))
    b = pd.concat([ST_['base'][e]['_net'] for e in ('E1', 'E2', 'E3')]).reindex(n.index)
    sens[nm] = {'dsr_active_pooled': dsr(a, N_CUM, vsr), 'active_all': a.mean() * 12, 'active_ex_crises': a[ex].mean() * 12,
                'd_return_vs_T3_ex_crises': (n - b)[ex].mean() * 12, 'd_return_vs_T3_all': (n - b).mean() * 12}
# 10 bp and after-tax for finalists (rerun at 10 bp)
CFN = {names[i]: i for i in fin}
# D6: index deletions 1996-2009 (event study): names leaving the S&P that keep trading; abnormal return vs S&P months t+1..t+3
L = pickle.load(open(H + 'study/long_panel_1995.pkl', 'rb')); uni = L['uni'].astype(bool); fw = ctx['fw1']
ev = []
for t_i in range(1, len(uni.index) - 4):
    t = uni.index[t_i]
    if t > pd.Timestamp('2009-12-31') or t < pd.Timestamp('1996-01-31'):
        continue
    out = uni.columns[uni.iloc[t_i - 1] & ~uni.iloc[t_i]]
    for c in out:
        r = fw[c].iloc[t_i:t_i + 3]
        if r.notna().sum() == 3:
            ev.append(float((1 + r).prod() - (1 + ctx['sp'].iloc[t_i:t_i + 3]).prod()))
ev = pd.Series(ev)
d6 = {'events': len(ev), 'mean_3m_abnormal': float(ev.mean()) if len(ev) else None, 't': float(ev.mean() / ev.std() * np.sqrt(len(ev))) if len(ev) > 2 else None}
json.dump({'finalists': [names[i] for i in fin], 'sensitivity': sens, 'D6_index_deletion_W1': d6, 'N_cum': N_CUM,
           'placebo_medians': PL.groupby('kind').median(numeric_only=True).round(4).to_dict()}, open(RD + 'final_summary.json', 'w'), indent=1, default=float)
print(FT[['line', 'era', 'cagr', 'sharpe', 'maxdd', 'active', 'vs_sp', 'buy_sell', 'P1_pct_active', 'P2_pct_active', 'dsharpe_vsT3']].round(3).to_string(index=False))
print(json.dumps({'sens': sens, 'd6': d6}, default=float, indent=0)[:3000])
