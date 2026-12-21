"""retail_v1: cap-weighted v4 variants with repaired caps (T0-T3), new retail-accessible patterns (T4-T7), combination (T8)."""
import sys, json, pickle, numpy as np, pandas as pd
sys.path.insert(0, '/home/user/macro-compass/claude/v5_search/scripts')
from v5lib import *
from compass.hist import study as ST, candidate as C

OUT = '/home/user/macro-compass/claude/retail_v1/'
ctx = pickle.load(open(O + 'ctx.pkl', 'rb')); c1, c2, c3 = ctx['S1'], ctx['S2'], ctx['U2']
F = pickle.load(open(S + 'F.pkl', 'rb')); v4 = pickle.load(open(S + 'v4_scores.pkl', 'rb')); mask = F['mask']
mc = pickle.load(open(O + 'mcap_repaired.pkl', 'rb'))
bl = v4['blend4'].reindex_like(mask)
M1 = mask.loc['2010-07':'2015-12'].index; MC = mask.loc['2016-01':'2026-10'].index
cg = lambda x: (1 + x).prod() ** (12 / len(x)) - 1


def flat(cx, bp):
    return pd.DataFrame(float(bp), index=cx['mask'].index, columns=cx['mask'].columns)


def mstats(net, sp, tb):
    d = pd.concat([net, sp, tb], axis=1).dropna(); n, s, t = d.iloc[:, 0], d.iloc[:, 1], d.iloc[:, 2]
    w = (1 + n).cumprod(); ws = (1 + s).cumprod()
    act = n - s; lo, hi, p = (lambda v: (np.percentile(v, 2.5) * 12, np.percentile(v, 97.5) * 12, (v <= 0).mean()))(act.values[mbb_idx(len(act), 6, 5000)].mean(1))
    return {'cagr': cg(n), 'sp_cagr': cg(s), 'sharpe': (n - t).mean() / (n - t).std() * np.sqrt(12), 'sp_sharpe': (s - t).mean() / (s - t).std() * np.sqrt(12),
            'maxdd': (w / w.cummax() - 1).min(), 'sp_maxdd': (ws / ws.cummax() - 1).min(), 'active': act.mean() * 12, 'active_lo': lo, 'active_hi': hi, 'active_p': p,
            'te': act.std() * np.sqrt(12), 'beta': np.cov(n, s)[0, 1] / s.var(), 'n': len(d)}


# ---------------------------------------------------------------- T0-T3
VAR = {'T0': dict(wt='cap'), 'T1': dict(wt='captilt', q=0.8), 'T2': dict(wt='cap', nfix=30, wcap=0.10), 'T3': dict(wt='cap', reb='q', buf=0.2)}
res = {'mcap_gate': json.load(open(OUT + 'mcap_repair.json'))['gate_pass']}; series = {}
for bp in (3, 10):
    cx = dict(c1, mcap=mc, bp=flat(c1, bp))
    for per, mm in (('S1', M1), ('C', MC)):
        for k, pc in VAR.items():
            r = portfolio(bl, cx, mm, 'buy', **pc)
            st = mstats(r['net'], cx['sp'].reindex(mm), cx['tb'].reindex(mm)); st['turnover'] = float(r['turnover'].iloc[1:].mean())
            res[f'{k}|{per}|{bp}bp'] = st; series[f'{k}|{per}|{bp}bp'] = r['net']
        ew = portfolio(bl, cx, mm, 'buy')
        res[f'v4 EW|{per}|{bp}bp'] = mstats(ew['net'], cx['sp'].reindex(mm), cx['tb'].reindex(mm))
        idx = portfolio(bl.where(mask, np.nan) * 0 + 1, cx, mm, 'buy', q=1.0, wt='cap')
        res[f'cap index recon|{per}|{bp}bp'] = mstats(idx['net'], cx['sp'].reindex(mm), cx['tb'].reindex(mm))


def verdict_v(k):
    a = res[f'{k}|S1|3bp']; ok = a['sharpe'] > a['sp_sharpe'] and a['active_lo'] > 0 and a['maxdd'] >= a['sp_maxdd'] - 0.03
    pr = a['active'] > 0 and a['sharpe'] >= a['sp_sharpe']
    if k != 'T0':
        b = res['T0|S1|3bp']; better = a['sharpe'] >= b['sharpe'] and a['active'] > b['active']; ok, pr = ok and better, pr and better
    return 'FORWARD-TEST CANDIDATE' if ok else 'PROMISING' if pr else 'REJECTED'


# ---------------------------------------------------------------- price-only patterns on the long S&P panel
L = pickle.load(open(ST.store.path('study', 'long_panel_1995.pkl'), 'rb'))
adj = L['adj']; uni = L['uni'].astype(bool); me2 = uni.index
sp_m = C.sp500_tr(me2); tb_m = C.tbill(me2)        # month-t realised (unshifted)
DES, CONF = ('1996-01', '2009-12'), ('2010-01', '2026-10')


def nwt(x, lag):
    return ST.nw_t(pd.Series(x).dropna(), lag)


def split_stats(x, lag, per_year):
    out = {}
    for nm, (a, b) in (('design', DES), ('confirm', CONF)):
        y = x.loc[a:b].dropna(); out[nm] = {'mean_ann': float(y.mean() * per_year), 'nw_t': nwt(y, lag), 'n': int(len(y)),
                                            'sharpe': float(y.mean() / y.std() * np.sqrt(per_year)) if len(y) > 2 else np.nan}
    return out

# T5 seasonality (monthly, S&P long panel; replication U2)
def seasonal(rets):
    acc = sum(rets.shift(12 * k - 1).fillna(0) for k in range(1, 11)); cnt = sum(rets.shift(12 * k - 1).notna().astype(int) for k in range(1, 11))
    return (acc / cnt.replace(0, np.nan)).where(cnt >= 3)

def ls_monthly(sig, cx, mm, bp):
    cx = dict(cx, bp=flat(cx, bp)); sc = sig.where(cx['mask'])
    b = portfolio(sc, cx, mm, 'buy'); s = portfolio(sc, cx, mm, 'sell')
    return (b['gross'] - s['gross']) - ((b['gross'] - b['net']) + (s['gross'] - s['net']))

sig5 = seasonal(L['rets'])
mm5 = c2['mask'].loc['1999-01':'2026-10'].index
t5 = ls_monthly(sig5, c2, mm5, 3)
res['T5'] = split_stats(t5, 6, 12)
W3 = c3['W']; sig5u = seasonal(W3['ret'])
t5u = ls_monthly(sig5u, c3, c3['mask'].loc['2013-01':'2024-05'].index, 10)
res['T5']['U2_replication_10bp'] = {'mean_ann': float(t5u.mean() * 12), 'nw_t': nwt(t5u, 6), 'n': int(t5u.notna().sum())}

# daily membership (as of the last month-end) and returns
dly = adj.pct_change(fill_method=None)
u_d = uni.reindex(adj.index, method='ffill').fillna(False).astype(bool)
u_d = u_d.shift(1).fillna(False).astype(bool)      # membership known at the previous close

# T6 weekly reversal
wk = adj.groupby(adj.index.to_period('W-FRI')).tail(1).index
pw = adj.loc[wk]; r_past = pw / pw.shift(1) - 1; r_next = (pw.shift(-1) / pw - 1)
uw = uni.reindex(wk, method='ffill').fillna(False).astype(bool)
rows6, prev = [], set()
for i, t in enumerate(wk[:-1]):
    x = r_past.loc[t].where(uw.loc[t]).dropna()
    if len(x) < 100:
        continue
    n = max(int(len(x) * 0.1), 1); pick = set(x.nsmallest(n).index)
    nxt = r_next.loc[t].where(uw.loc[t]); ew = nxt.mean()
    ret = nxt.reindex(list(pick)).fillna(0).mean()
    to = 1.0 if not prev else len(pick - prev) / n
    rows6.append((t, ret - ew, to)); prev = pick
W6 = pd.DataFrame(rows6, columns=['t', 'ex', 'to']).set_index('t')
t6_3 = W6['ex'] - 2 * W6['to'] * 3e-4; t6_10 = W6['ex'] - 2 * W6['to'] * 10e-4
res['T6'] = split_stats(t6_3, 4, 52); res['T6']['at_10bp'] = split_stats(t6_10, 4, 52); res['T6']['turnover_weekly'] = float(W6['to'].mean())

# T7 turn-of-month: days -1, +1, +2, +3
ewd = dly.where(u_d).mean(axis=1).loc['1996':]
per = ewd.index.to_period('M'); pos_f = ewd.groupby(per).cumcount() + 1; pos_b = ewd.groupby(per).cumcount(ascending=False) + 1
inw = (pos_b == 1) | (pos_f <= 3)
tbd = tb_m.reindex(ewd.index, method='bfill').fillna(0) / 21
sw = inw.astype(int).diff().abs().fillna(0)
tom = ewd.where(inw, tbd) - sw * 3e-4
tom_m = (1 + tom).groupby(per).prod() - 1; bh_m = (1 + ewd).groupby(per).prod() - 1; tb_mm = (1 + tbd).groupby(per).prod() - 1
tom_m.index = tom_m.index.to_timestamp('M'); bh_m.index = tom_m.index; tb_mm.index = tom_m.index
res['T7'] = split_stats(tom_m - tb_mm, 6, 12)
for nm, (a, b) in (('design', DES), ('confirm', CONF)):
    x, y, z = tom_m.loc[a:b], bh_m.loc[a:b], tb_mm.loc[a:b]
    res['T7'][nm] |= {'bh_sharpe': float((y - z).mean() / (y - z).std() * np.sqrt(12)), 'tom_cagr': cg(x), 'bh_cagr': cg(y), 'share_days_in': float(inw.loc[a:b].mean())}

# T4 S&P deletion rebound (calendar-time portfolio, 12-month holds, 10 bp each way)
iv = pd.read_parquet(S + 'bor2/data/sp_membership_intervals.parquet')
px = pd.read_parquet(S + 'bor2/data/sp_prices.parquet', columns=['date', 'ticker', 'adj_close'])
pm = px.assign(m=px['date'].dt.to_period('M')).groupby(['ticker', 'm'])['adj_close'].last().unstack(0)
pm.index = pm.index.to_timestamp('M')
lastd = px.groupby('ticker')['date'].max()
ev = []
for _, r in iv.dropna(subset=['end']).iterrows():
    tk, e = r['ticker'], r['end']
    if ((iv['ticker'] == tk) & (iv['start'] > e) & (iv['start'] <= e + pd.Timedelta(days=31))).any():
        continue
    m0 = (e + pd.offsets.MonthEnd(0)) if e.day < (e + pd.offsets.MonthEnd(0)).day else e + pd.offsets.MonthEnd(1)
    if tk not in pm.columns or m0 not in pm.index or pd.isna(pm.at[m0, tk]):
        continue
    ev.append((tk, e, m0))
rets_ev = {}
for tk, e, m0 in ev:
    p = pm[tk].loc[m0:m0 + pd.offsets.MonthEnd(12)]
    r = p.pct_change().iloc[1:]
    if len(r) == 0 or p.notna().sum() < 1:
        continue
    if r.notna().sum() < len(r):                    # delisted during the hold: last price < $5 -> -30% delisting return, else 0
        last_px = px.loc[(px.ticker == tk), 'adj_close'].iloc[-1] if False else p.dropna().iloc[-1]
        k = r.notna().sum()
        if k < len(r):
            r.iloc[k] = -0.30 if p.dropna().iloc[-1] < 5 else 0.0
            r.iloc[k + 1:] = 0.0
    r.iloc[0] -= 10e-4; r.iloc[-1] -= 10e-4
    rets_ev[(tk, m0)] = r
cal = pd.DataFrame(rets_ev).mean(axis=1)
spc = sp_m.copy(); spc.index = spc.index.to_period('M').to_timestamp('M'); cal.index = cal.index.to_period('M').to_timestamp('M')
t4 = (cal - spc.reindex(cal.index)).dropna()
res['T4'] = split_stats(t4, 6, 12); res['T4']['events'] = {'design': sum(1 for _, _, m0 in ev if pd.Timestamp('1996-01-01') <= m0 <= pd.Timestamp('2009-12-31')), 'confirm': sum(1 for _, _, m0 in ev if m0 > pd.Timestamp('2009-12-31')),
                                                            'total_deletions_in_intervals': int(iv['end'].notna().sum())}

# ---------------------------------------------------------------- verdicts, DSR (N = 9)
SL = {'T4': t4, 'T5': t5, 'T6': t6_3, 'T7': (tom_m - tb_mm)}
sr = [x.loc[CONF[0]:CONF[1]].mean() / x.loc[CONF[0]:CONF[1]].std() for x in SL.values()]
sr += [(series[f'{k}|S1|3bp'] - c1['sp'].reindex(M1)).mean() / (series[f'{k}|S1|3bp'] - c1['sp'].reindex(M1)).std() for k in VAR]
vsr = float(np.var(sr))
ver = {k: verdict_v(k) for k in VAR}
for k, x in SL.items():
    d, c_ = res[k]['design'], res[k]['confirm']
    res[k]['dsr_confirm'] = dsr(x.loc[CONF[0]:CONF[1]], 9, vsr)
    extra = (res['T7']['confirm']['sharpe'] > res['T7']['confirm']['bh_sharpe'] and res['T7']['design']['sharpe'] > res['T7']['design']['bh_sharpe']) if k == 'T7' else True
    pd_ = d['nw_t'] is not None and d['nw_t'] >= 2; pc_ = c_['nw_t'] is not None and c_['nw_t'] >= 2.5 and c_['mean_ann'] > 0
    ver[k] = 'FORWARD-TEST CANDIDATE' if (pd_ and pc_ and extra and res[k]['dsr_confirm'] > 0.5) else ('PROMISING' if (pd_ or pc_) else 'REJECTED')
# T8 combination
bestk = max(VAR, key=lambda k: res[f'{k}|S1|3bp']['sharpe'])
conf = [k for k in SL if ver[k] == 'FORWARD-TEST CANDIDATE']
mm8 = mask.loc['2010-07':'2026-10'].index
cx = dict(c1, mcap=mc, bp=flat(c1, 3)); core = portfolio(bl, cx, mm8, 'buy', **VAR[bestk])['net']
comb = core.copy()
if conf:
    sl = pd.concat([SL[k].reindex(mm8) for k in conf], axis=1).fillna(0) + cx['sp'].reindex(mm8).values[:, None] * 0  # sleeves as active returns over their benchmarks
    comb = (1 - 0.2 * len(conf)) * core + 0.2 * (sl.sum(axis=1) + cx['sp'].reindex(mm8) * len(conf))
for nm, (a, b) in (('S1', ('2010-07', '2015-12')), ('C', ('2016-01', '2026-10'))):
    mm = mask.loc[a:b].index; res[f'T8|{nm}'] = mstats(comb.reindex(mm), cx['sp'].reindex(mm), cx['tb'].reindex(mm))
res['T8_def'] = {'core': bestk, 'sleeves': conf}
ver['T8'] = 'see T0-T3' if not conf else ('FORWARD-TEST CANDIDATE' if res['T8|S1']['active_lo'] > 0 else 'PROMISING' if res['T8|S1']['active'] > 0 else 'REJECTED')
res['verdict'] = ver
json.dump(res, open(OUT + 'results.json', 'w'), indent=1, default=lambda x: float(x) if isinstance(x, (np.floating, np.integer)) else str(x))
tr = []
for k, v in res.items():
    if '|' in k:
        tr.append({'trial': k, **{a: b for a, b in v.items()}})
pd.DataFrame(tr).round(4).to_csv(OUT + 'trials.csv', index=False)
print(json.dumps(ver))
for k in ('T0', 'T1', 'T2', 'T3', 'v4 EW', 'cap index recon'):
    for per in ('S1', 'C'):
        a = res[f'{k}|{per}|3bp']; print(f"{k:16s} {per} cagr {a['cagr']:.3f} sp {a['sp_cagr']:.3f} sh {a['sharpe']:.2f}/{a['sp_sharpe']:.2f} dd {a['maxdd']:.3f}/{a['sp_maxdd']:.3f} act {a['active']:+.3f} [{a['active_lo']:+.3f},{a['active_hi']:+.3f}] to {a.get('turnover', 0):.2f}")
for k in ('T4', 'T5', 'T6', 'T7'):
    print(k, {a: res[k][a] for a in ('design', 'confirm')}, {a: res[k][a] for a in res[k] if a not in ('design', 'confirm')})
print('T8', res['T8_def'], {p: {a: round(res[f'T8|{p}'][a], 3) for a in ('cagr', 'sharpe', 'maxdd', 'active')} for p in ('S1', 'C')})
