"""timing_v1: factor-momentum timing of v4 rule components (T1a on/off, T1b sign) and capped half-Kelly leverage (T2a, T2b).
Reuses the v5_search contexts and engine. Selection S1/S2/U2; C = contaminated report only."""
import sys, json, pickle, numpy as np, pandas as pd
sys.path.insert(0, '/home/user/macro-compass/claude/v5_search/scripts')
from v5 import *   # contexts c1 c2 c3, months M1 M2 M3 MC, comps, composite, evaluate, blend_c, v4 scores

PRICE = ['mom_12_1', 'mom_6_1', 'rev_1', 'lowvol', 'hi52']
SETS = {'S1': (c1, M1, lambda: {c: R[c] for c in RULES}), 'U2': (c3, M3, lambda: comps('U2', 'rank', 'ind', U2RULES)),
        'S2': (c2, M2, lambda: comps('S2', 'rank', 'raw', PRICE))}
OUT = '/home/user/macro-compass/claude/timing_v1/'
CR = lambda ix: ~(((ix.year >= 2000) & (ix.year <= 2002)) | ((ix.year >= 2008) & (ix.year <= 2009)) | (ix.year == 2020))


def masked(X, bear):
    b = bear.reindex(next(iter(X.values())).index).fillna(False).astype(bool)
    return {c: (x.mask(b, axis=0) if c in ('mom_12_1', 'mom_6_1') else x) for c, x in X.items()}


def comp_returns(X, cx):
    f = cx['y1']; out = {}
    for c, x in X.items():
        pr = x.where(cx['mask']).rank(axis=1, pct=True)
        out[c] = f.where(pr > 0.8).mean(axis=1) - f.where(pr <= 0.2).mean(axis=1)
    return pd.DataFrame(out)


def timing_weights(cr):
    """+1 if trailing 12 realised component returns (months <= t-1) sum > 0, else -1; < 6 months of history -> +1"""
    h = cr.shift(1).rolling(12, min_periods=6).sum()
    return pd.DataFrame(np.where(h.isna() | (h > 0), 1.0, -1.0), index=cr.index, columns=cr.columns)


def score_from(X, sgn, mode, bear):
    if mode == 'base':
        return composite(X, bear).rank(axis=1, pct=True)
    if mode == 'onoff':
        W = (sgn > 0).astype(float); W[W.sum(axis=1) == 0] = 1.0
        return composite(X, bear, W).rank(axis=1, pct=True)
    Xs = {c: x.mul(sgn[c].reindex(x.index).fillna(1), axis=0) for c, x in X.items()}
    return composite(Xs, bear).rank(axis=1, pct=True)


def lever(net, tb, mode):
    ex = (net - tb)
    mu = ex.expanding(min_periods=24).mean().shift(1) if mode == 'emp' else pd.Series(0.005, index=net.index)
    var = net.rolling(6, min_periods=3).var().shift(1)
    e = (0.5 * mu / var).clip(0, 1.3)
    e = e.where(mu.notna() & var.notna(), 1.0) if mode == 'emp' else e.fillna(1.0)
    return levered(net, tb, e), e


def levered(net, tb, e):
    e = e if isinstance(e, pd.Series) else pd.Series(e, index=net.index)
    fin = (e - 1).clip(lower=0) * 0.005 / 12
    return e * net + (1 - e) * tb - fin - e.diff().abs().fillna(0) * 15 / 1e4


res, ser, rows = {}, {}, []
for s, (cx, mm, Xf) in list(SETS.items()) + [('C', (c1, MC, SETS['S1'][2]))]:
    X = Xf(); bear = cx['bear']
    cr = comp_returns(masked(X, bear), cx); sgn = timing_weights(cr)
    sc = {m: score_from(X, sgn, m, bear) for m in ('base', 'onoff', 'sign')}
    if s == 'C':
        sc = {'base': v4['blend4'].reindex_like(mask), 'onoff': blend_c(sc['onoff']), 'sign': blend_c(sc['sign'])}
    ev = {m: evaluate(v, cx, mm, keep=True) for m, v in sc.items()}
    tb = cx['tb'].reindex(mm).fillna(0); net = ev['base']['_s']['net'].reindex(mm)
    L = {'e1': net, 'e13': levered(net, tb, 1.3)}
    L['T2a'], ea = lever(net, tb, 'emp'); L['T2b'], eb = lever(net, tb, 'prior')
    res[s] = {'ev': ev, 'L': L, 'exp': {'T2a': ea, 'T2b': eb}, 'off_share': float((sgn.reindex(mm) < 0).mean().mean()), 'sgn': sgn}
    for m, t in (('base', 'v4*/baseline'), ('onoff', 'T1a'), ('sign', 'T1b')):
        r = ev[m]; rows.append({'trial': t, 'set': s, **{k: r[k] for k in ('ic', 'buy_sell', 'sharpe_net', 'maxdd', 'calmar', 'turnover', 'n_months')}})
    for k in ('e1', 'e13', 'T2a', 'T2b'):
        p = perf(L[k], cx); rows.append({'trial': {'e1': 'lev 1.0x', 'e13': 'lev 1.3x const'}.get(k, k), 'set': s, 'ic': np.nan, 'buy_sell': np.nan,
                                         'sharpe_net': p['sharpe_net'], 'maxdd': p['maxdd'], 'calmar': p['calmar'], 'turnover': np.nan, 'n_months': int(L[k].notna().sum())})
    print(s, 'done', flush=True)

# ---------------------------------------------------------------- tests
T = {}
for t, m in (('T1a', 'onoff'), ('T1b', 'sign')):
    d = {}
    for s in ('S1', 'U2', 'S2', 'C'):
        a, b = res[s]['ev'][m]['_s'], res[s]['ev']['base']['_s']
        d[s] = {'d_ic': paired_ci(a['ic'], b['ic'], np.mean), 'd_bs': paired_ci(a['bs'], b['bs'], f_mean),
                'd_sharpe': res[s]['ev'][m]['sharpe_net'] - res[s]['ev']['base']['sharpe_net'], 'd_maxdd': res[s]['ev'][m]['maxdd'] - res[s]['ev']['base']['maxdd']}
        if s == 'S2':
            di = (a['ic'] - b['ic']); d[s]['d_ic_ex_crisis'] = float(di[CR(di.index)].mean())
    T[t] = d
# placebo (S1): same count of off/flipped components each month, random choice
cx, mm, Xf = SETS['S1']; X = Xf(); sg = res['S1']['sgn']; rng = np.random.default_rng(11); pl = {'T1a': [], 'T1b': []}
base_ic = res['S1']['ev']['base']['ic']; k = (sg < 0).sum(axis=1)
for j in range(200):
    rs = pd.DataFrame(1.0, index=sg.index, columns=sg.columns)
    for t in sg.index:
        if k[t]:
            rs.loc[t, rng.choice(sg.columns, int(k[t]), replace=False)] = -1.0
    for t, m in (('T1a', 'onoff'), ('T1b', 'sign')):
        pl[t].append(float(rank_ic(score_from(X, rs, m, c1['bear']).reindex(mm), c1['y1'].reindex(mm)).mean()) - base_ic)
for t in ('T1a', 'T1b'):
    T[t]['placebo_q95'] = float(np.percentile(pl[t], 95)); T[t]['placebo_rank'] = float(np.mean(np.array(pl[t]) < T[t]['S1']['d_ic'][0]))
for t in ('T2a', 'T2b'):
    d = {}
    for s in ('S1', 'U2', 'S2', 'C'):
        L = res[s]['L']; tbs = SETS.get(s, (c1,))[0]['tb'].reindex(L['e1'].index).fillna(0)
        xs = {k: (v - tbs) for k, v in L.items()}
        d[s] = {'vs_1x': paired_ci(xs[t], xs['e1'], f_sharpe), 'vs_13x': paired_ci(xs[t], xs['e13'], f_sharpe),
                'calmar_d_vs_1x': perf(L[t], c1 if s in ('S1', 'C') else SETS[s][0])['calmar'] - perf(L['e1'], c1 if s in ('S1', 'C') else SETS[s][0])['calmar'],
                'mean_exposure': float(res[s]['exp'][t].mean()), 'share_at_cap': float((res[s]['exp'][t] >= 1.299).mean())}
        if s == 'S2':
            m_ = CR(xs[t].index); d[s]['dsharpe_vs_1x_ex_crisis'] = float(f_sharpe(xs[t][m_].values) - f_sharpe(xs['e1'][m_].values))
        d[s] = d[s] | {'maxdd': perf(L[t], c1 if s in ('S1', 'C') else SETS[s][0])['maxdd'], 'maxdd_1x': perf(L['e1'], c1 if s in ('S1', 'C') else SETS[s][0])['maxdd'],
                       'maxdd_13x': perf(L['e13'], c1 if s in ('S1', 'C') else SETS[s][0])['maxdd']}
    T[t] = d
# DSR, N = 4 (S1 series: T1 = BUY-SELL, T2 = excess net)
s1 = {'T1a': res['S1']['ev']['onoff']['_s']['bs'], 'T1b': res['S1']['ev']['sign']['_s']['bs'],
      'T2a': res['S1']['L']['T2a'] - c1['tb'].reindex(M1).fillna(0), 'T2b': res['S1']['L']['T2b'] - c1['tb'].reindex(M1).fillna(0)}
vsr = float(np.var([x.mean() / x.std() for x in s1.values()]))
for t, x in s1.items():
    T[t]['dsr_S1'] = dsr(x, 4, max(vsr, 1e-6))
# verdicts
def v1(t):
    d = T[t]; ok = (d['S1']['d_ic'][2] > 0 and d['S1']['d_bs'][2] > 0 and d['U2']['d_ic'][0] > 0 and d['U2']['d_ic'][3] < .05 and d['U2']['d_bs'][0] > 0
                    and d['U2']['d_bs'][3] < .05 and d['S2']['d_ic'][0] > 0 and d['S1']['d_ic'][0] > d['placebo_q95'] and d['S1']['d_sharpe'] >= 0
                    and d['S1']['d_maxdd'] >= 0 and d['dsr_S1'] > .5)
    signs = all(d[s]['d_ic'][0] > 0 for s in ('S1', 'U2', 'S2')) and d['S1']['d_bs'][0] > 0 and d['U2']['d_bs'][0] > 0
    return 'FORWARD-TEST CANDIDATE' if ok else ('PROMISING' if signs else 'REJECTED')
def v2(t):
    d = T[t]; ok = (d['S2']['vs_1x'][1] > 0 and d['S2']['vs_13x'][1] > 0 and all(d[s]['vs_1x'][0] >= 0 and d[s]['vs_13x'][0] >= 0 for s in ('S1', 'U2'))
                    and all(d[s]['calmar_d_vs_1x'] >= 0 for s in ('S1', 'U2', 'S2')) and d['dsr_S1'] > .5)
    signs = all(d[s]['vs_1x'][0] > 0 and d[s]['vs_13x'][0] > 0 for s in ('S1', 'U2', 'S2'))
    return 'FORWARD-TEST CANDIDATE' if ok else ('PROMISING' if signs else 'REJECTED')
verdict = {t: (v1(t) if t.startswith('T1') else v2(t)) for t in ('T1a', 'T1b', 'T2a', 'T2b')}
tr = pd.DataFrame(rows); tr['status'] = tr['trial'].map(verdict).fillna('comparator')
tr.round(5).to_csv(OUT + 'trials.csv', index=False)
json.dump({'verdict': verdict, 'tests': T, 'off_share': {s: res[s]['off_share'] for s in res}}, open(OUT + 'results.json', 'w'), indent=1, default=float)
print(json.dumps(verdict)); print(tr.round(3).to_string(index=False))
