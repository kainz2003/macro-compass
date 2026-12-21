"""Scoreboard: every strategy family we tried on the S&P 500 point-in-time panel, under one engine, costs and periods, vs S&P 500 TR.
Descriptive only (2016+ is spent history; nothing here is selection)."""
import sys, json, pickle, numpy as np, pandas as pd
sys.path.insert(0, '/home/user/macro-compass/claude/v5_search/scripts')
from v5lib import *
from compass.hist import candidate as C

ctx = pickle.load(open(O + 'ctx.pkl', 'rb')); c1 = ctx['S1']
F = pickle.load(open(S + 'F.pkl', 'rb')); v4 = pickle.load(open(S + 'v4_scores.pkl', 'rb')); mask, R = F['mask'], F['R']
bl = v4['blend4'].reindex_like(mask)          # v4 definition: rules-only where ML missing (before 2016), blend after
lv = composite({c: R[c] for c in RULES} | {'lowvol': R['lowvol']}, F['bear']).rank(axis=1, pct=True)
bl_lv = C.blend(lv, v4['ml4'].reindex_like(mask))
PER = {'2010-07..2015-12': ('2010-07', '2015-12'), '2016-01..2026-10': ('2016-01', '2026-10'), 'full 2010-07..2026-10': ('2010-07', '2026-10')}
T = json.load(open('/home/user/macro-compass/claude/timing_v1/results.json')) if len(sys.argv) > 1 else None


def stats(net, mm):
    net = net.reindex(mm).dropna(); tb = c1['tb'].reindex(net.index).fillna(0); sp = c1['sp'].reindex(net.index)
    ex = net - tb; w = (1 + net).cumprod(); dd = (w / w.cummax() - 1).min(); cagr = w.iloc[-1] ** (12 / len(w)) - 1
    act = net - sp; beta = np.cov(net, sp)[0, 1] / sp.var()
    return {'CAGR': cagr, 'vol': net.std() * np.sqrt(12), 'Sharpe': ex.mean() / ex.std() * np.sqrt(12), 'maxDD': dd, 'Calmar': cagr / abs(dd),
            'vs_SP_ann': act.mean() * 12, 'beta': beta, 'IR': act.mean() / act.std() * np.sqrt(12), 'pct_yrs_beat_SP': float(((1 + net).groupby(net.index.year).prod() > (1 + sp).groupby(sp.index.year).prod()).mean())}


def strategies(mm):
    out = {}
    out['S&P 500 TR (benchmark)'] = c1['sp']
    P = lambda sc, **k: portfolio(sc, c1, mm, 'buy', **k)
    out['S&P members, equal weight'] = P(bl, q=1.0)['net']
    out['S&P members, cap weight (our reconstruction)'] = P(bl, q=1.0, wt='cap')['net']
    out['v4 BUY, equal weight (frozen v4)'] = b = P(bl)['net']
    out['v4 BUY, cap weight'] = P(bl, wt='cap')['net']
    out['v4 BUY, inverse-vol weight'] = P(bl, wt='iv')['net']
    out['v4 BUY, buffer 20%'] = P(bl, buf=0.2)['net']
    out['v4 BUY, top decile'] = P(bl, q=0.1)['net']
    out['v4 ex-SELL index (cap wt, drop bottom 20%)'] = P(bl, q=0.8, wt='cap')['net']
    out['v4 ex-SELL index (equal wt, drop bottom 20%)'] = P(bl, q=0.8)['net']
    out['v4 + lowvol component, BUY EW'] = P(bl_lv)['net']
    out['v4 BUY + credit overlay'] = overlay(b, c1, 'credit_c')
    s = portfolio(bl, c1, mm, 'sell')
    out['v4 market-neutral BUY-SELL (+T-bill)'] = P(bl)['net'] - s['net'] + c1['tb'].reindex(mm).fillna(0) - 2 * 0.0 + 0  # short leg pays its own costs
    tb = c1['tb'].reindex(mm).fillna(0)
    out['v4 BUY levered 1.3x constant'] = 1.3 * b - 0.3 * tb - 0.3 * 0.005 / 12
    ex = b - tb; mu = ex.expanding(min_periods=24).mean().shift(1); var = b.rolling(6, min_periods=3).var().shift(1)
    e = (0.5 * mu / var).clip(0, 1.3).where(mu.notna() & var.notna(), 1.0)
    out['v4 BUY half-Kelly (T2a, cap 1.3x)'] = e * b + (1 - e) * tb - (e - 1).clip(lower=0) * 0.005 / 12 - e.diff().abs().fillna(0) * 15e-4
    e2 = (0.5 * 0.005 / var).clip(0, 1.3).fillna(1.0)
    out['v4 BUY half-Kelly prior (T2b, cap 1.3x)'] = e2 * b + (1 - e2) * tb - (e2 - 1).clip(lower=0) * 0.005 / 12 - e2.diff().abs().fillna(0) * 15e-4
    return out


rows = []
mm_all = mask.loc['2010-07':'2026-10'].index
ser = strategies(mm_all)
for pn, (a, b_) in PER.items():
    mm = mask.loc[a:b_].index
    for k, v in ser.items():
        rows.append({'period': pn, 'strategy': k, **stats(v, mm)})
D = pd.DataFrame(rows)
D.round(4).to_csv('/home/user/macro-compass/claude/timing_v1/scoreboard.csv', index=False)
pd.set_option('display.width', 250)
for pn in PER:
    print('==', pn); print(D[D.period == pn].drop(columns='period').set_index('strategy').round(3).to_string())
