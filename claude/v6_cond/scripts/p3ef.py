"""Phase 3 E (KF49 industry rotation, standalone) and F (asset allocation). Eras W0 1926-07..1995-12, E1 1996-2009, E23 2010-2026.
Signals at month t use data known at t; returns are t -> t+1. Outputs results/p3ef.csv and scratch v6/kf_signals.pkl."""
import json, pickle, numpy as np, pandas as pd
S = '/tmp/claude-0/s/649389484484/scratchpad/'; O6 = S + 'v6/'; RD = '/home/user/macro-compass/claude/v6_cond/results/'
K = pickle.load(open(O6 + 'kf49.pkl', 'rb')); vw = K['vw']; bm = K['bm']; mc = K['mcap'].reindex(vw.index)
M = pd.read_pickle(O6 + 'macro.pkl').reindex(vw.index)
KF = pickle.load(open(S + 'fac/data/all.pkl', 'rb'))
ff = list(KF['KF']['F-F_Research_Data_Factors_CSV'].values())[0].copy(); ff.index = ff.index.to_timestamp('M'); ff = ff.reindex(vw.index)
mkt = ff['Mkt-RF'] + ff['RF']; rf = ff['RF']
fwd = vw.shift(-1); mkt_f = mkt.shift(-1); rf_f = rf.shift(-1)
ERA = {'W0': ('1926-07', '1995-12'), 'E1': ('1996-01', '2009-12'), 'E23': ('2010-01', '2026-10')}
# signals
lr = np.log1p(vw); mom = np.expm1(lr.shift(1).rolling(11, min_periods=11).sum())
val = np.log(bm.where(bm > 0))
term = (M['GS10'].fillna(M['SH_GS10']) - M['TB3MS']); dterm = term.diff()
infl = M['infl']; dinfl = infl.diff()
def beta_x_z(x, dx, win=120):
    zx = (x - x.rolling(120, min_periods=60).mean()) / x.rolling(120, min_periods=60).std()
    b = pd.DataFrame({c: vw[c].rolling(win, min_periods=60).cov(dx) / dx.rolling(win, min_periods=60).var() for c in vw.columns})
    return b.shift(1).mul(zx, axis=0)          # beta from data through t-1, times current state
SIG = {'mom': mom, 'value': val, 'yc_cond': beta_x_z(term, dterm), 'infl_cond': beta_x_z(infl, dinfl)}
SIG['composite'] = sum(s.rank(axis=1, pct=True) for s in SIG.values()) / 4
def perf(r, b=None):
    r = r.dropna(); w = (1 + r).cumprod(); dd = (w / w.cummax() - 1).min(); x = rf_f.reindex(r.index)
    out = {'cagr': w.iloc[-1] ** (12 / len(r)) - 1, 'sharpe': (r - x).mean() / r.std() * np.sqrt(12), 'maxdd': dd, 'n': len(r)}
    if b is not None:
        a = r - b.reindex(r.index); out |= {'active': a.mean() * 12, 'ir': a.mean() / a.std() * np.sqrt(12)}
    return out
rows = []; tilts = {}
for nm, s in SIG.items():
    rk = s.rank(axis=1, pct=True); valid = s.notna().sum(axis=1) >= 30
    top = rk > 0.8; bot = rk <= 0.2
    tilts[nm] = (top.astype(float) - bot.astype(float)).where(valid, axis=0)
    # LS: EW top quintile minus EW bottom quintile
    wl = top.div(top.sum(axis=1), axis=0); ws = bot.div(bot.sum(axis=1), axis=0)
    ls = ((wl - ws) * fwd).sum(axis=1).where(valid); to_ls = (wl - ws).diff().abs().sum(axis=1) / 2
    # LO: market weights, +50% on top quintile, renormalised
    wm = mc.div(mc.sum(axis=1), axis=0); wo = wm * (1 + 0.5 * top); wo = wo.div(wo.sum(axis=1), axis=0)
    lo = (wo * fwd).sum(axis=1).where(valid); to_lo = (wo - wm).diff().abs().sum(axis=1) / 2   # active turnover
    cons = [('LS quintile', ls, to_ls), ('LO +50% top quintile', lo, to_lo)] if nm != 'composite' else [('LO composite', lo, to_lo)]
    for cn, r, to in cons:
        for e, (a, b) in ERA.items():
            for bps in (10, 30):
                net = (r - to * 2 * bps / 1e4).loc[a:b]
                p = perf(net, None if cn.startswith('LS') else mkt_f.loc[a:b])
                rows.append({'block': 'E', 'config': f'{nm}: {cn}', 'era': e, 'bps': bps, **p})
for e, (a, b) in ERA.items():
    rows.append({'block': 'E', 'config': 'market (KF VW)', 'era': e, 'bps': 0, **perf(mkt_f.loc[a:b])})
pickle.dump({'tilt': tilts, 'kfcols': list(vw.columns)}, open(O6 + 'kf_signals.pkl', 'wb'))
# F: allocation equity / bills / 10y bond (duration-7 approximation from the long yield)
ly = (M['GS10'].fillna(M['SH_GS10'])) / 100
bond = (ly.shift(1) / 12 - 7 * ly.diff()).shift(-1)           # return t -> t+1 from yields at t, t+1
eq = mkt_f
cape = M['CAPE']; cp = cape.expanding(120).rank(pct=True)
vol = M['vol'].where(M['vol'].notna(), mkt.rolling(3).std() * np.sqrt(12) * 100)
crd = M['credit'].expanding(60).rank(pct=True); vlp = vol.expanding(60).rank(pct=True)
px = (1 + mkt).cumprod(); trend = px > px.rolling(10).mean()
W = {'F1 CAPE-percentile equity weight': ((1 - 0.6 * cp).clip(0.4, 1), 'bond'),
     'F2 inverted curve -> 50% bills': (pd.Series(np.where(term < 0, 0.5, 1.0), index=vw.index), 'bill'),
     'F3 credit or vol stress (>80th pct) -> 50% bills': (pd.Series(np.where((crd > 0.8) | (vlp > 0.8), 0.5, 1.0), index=vw.index), 'bill'),
     'F4 10-month trend -> bonds': (trend.astype(float), 'bond')}
for nm, (we, alt) in W.items():
    other = bond if alt == 'bond' else rf_f
    r = we * eq + (1 - we) * other
    for e, (a, b) in ERA.items():
        x = r.loc[a:b]; p = perf(x, eq.loc[a:b]); bh = perf(eq.loc[a:b])
        rows.append({'block': 'F', 'config': nm, 'era': e, 'bps': 0, **p, 'pct_time_defensive': float((we.loc[a:b] < 1).mean()),
                     'd_sharpe_vs_equity': p['sharpe'] - bh['sharpe'], 'd_maxdd_vs_equity': p['maxdd'] - bh['maxdd']})
R = pd.DataFrame(rows); R.round(4).to_csv(RD + 'p3ef.csv', index=False)
print(R[R.bps.isin([0, 10])].round(3).to_string(index=False))
