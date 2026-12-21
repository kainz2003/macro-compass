"""Phase 2: T3 reproduction, attribution and decay; U2L gate vs the S&P MidCap 400 ETF (MDY)."""
import json, pickle, numpy as np, pandas as pd, statsmodels.api as sm
from v5eng import *
RD = '/home/user/macro-compass/claude/v5_engine/results/'
T3 = dict(mode='list', q=0.2, buf=0.2, reb='q')
M1 = mask.loc['2010-07':'2015-12'].index; MC = mask.loc['2016-01':'2026-10'].index
KF = pickle.load(open(S + 'fac/data/all.pkl', 'rb'))
def kf(n):
    d = list(KF['KF'][n].values())[0].copy(); d.index = d.index.to_timestamp('M'); return d
ff = kf('F-F_Research_Data_5_Factors_2x3_CSV').drop(columns='RF').join(kf('F-F_Momentum_Factor_CSV').iloc[:, :1].rename(columns=lambda c: 'UMD'))
bab = KF['AQ']['BAB']['USA'].copy(); bab.index = bab.index.to_timestamp('M') if isinstance(bab.index, pd.PeriodIndex) else pd.to_datetime(bab.index).to_period('M').to_timestamp('M')
ff['BAB'] = bab; ff = ff.shift(-1)
ffm = ff.copy(); ffm.index = ffm.index.to_period('M')
out = {}
for era, mm in (('S1', M1), ('C', MC)):
    D, W = run(SP, mm, T3, keepw=True)
    m = metrics(D, SP); act = D['net'] - D['bench']
    alloc = sel = ow = uw = mega = rest = 0.0; contrib = {}; ash = []; hit = []
    for t, (w, b, r) in W.items():
        allx = w.index.union(b.index); w_, b_ = w.reindex(allx).fillna(0), b.reindex(allx).fillna(0); rr = r.reindex(allx).fillna(0)
        B = (b_ * rr).sum(); a = (w_ - b_) * (rr - B)
        sec = SP['ind'].reindex(allx).fillna('NA')
        ws, bs = w_.groupby(sec).sum(), b_.groupby(sec).sum()
        Rs = (w_ * rr).groupby(sec).sum() / ws.replace(0, np.nan); Bs = (b_ * rr).groupby(sec).sum() / bs.replace(0, np.nan)
        alloc += ((ws - bs) * (Bs.fillna(B) - B)).sum(); sel += (ws * (Rs - Bs.fillna(B))).fillna(0).sum()
        ow += a[w_ > b_].sum(); uw += a[w_ <= b_].sum()
        top50 = b_.nlargest(50).index; mega += a[top50].sum(); rest += a.drop(top50).sum()
        for k_, v_ in a.items():
            contrib[k_] = contrib.get(k_, 0) + v_
        ash.append(0.5 * (w_ - b_).abs().sum())
    nmon = len(W); cs = pd.Series(contrib)
    q = act.groupby(act.index.to_period('Q')).sum()
    yr = act.groupby(act.index.year).agg(lambda x: x.mean() / x.std() * np.sqrt(12) if x.std() > 0 else np.nan)
    roll = act.rolling(36).apply(lambda x: x.mean() / x.std() * np.sqrt(12))
    X = ff.reindex(act.index).dropna(); rg = sm.OLS(act.reindex(X.index), sm.add_constant(X)).fit(cov_type='HAC', cov_kwds={'maxlags': 3})
    out[era] = {**{k: m[k] for k in ('cagr', 'sharpe', 'maxdd', 'active', 'te', 'ir', 'vs_sp', 'turnover', 'aftertax_cagr')},
                'brinson_alloc_ann': alloc / nmon * 12, 'brinson_select_ann': sel / nmon * 12, 'overweights_ann': ow / nmon * 12, 'underweights_ann': uw / nmon * 12,
                'mega50_ann': mega / nmon * 12, 'rest_ann': rest / nmon * 12, 'top10_share': float(cs.nlargest(10).sum() / cs.sum()) if cs.sum() > 0 else np.nan,
                'active_share': float(np.mean(ash)), 'quarter_hit_rate': float((q > 0).mean()), 'ir_by_year': yr.round(2).to_dict(),
                'rolling36_ir_min_max': [float(roll.min()), float(roll.max())], 'factor_alpha_ann': rg.params['const'] * 12, 'factor_alpha_t': rg.tvalues['const'],
                'factor_r2': rg.rsquared, 'loadings': {k: round(v, 3) for k, v in rg.params.items() if k != 'const'}}
    out[era]['_act'] = act
a1, a2 = out['S1'].pop('_act'), out['C'].pop('_act')
ix1, ix2 = mbb_idx(len(a1), 6, 5000, 1), mbb_idx(len(a2), 6, 5000, 2)
dif = (a2.values[ix2].mean(1) - a1.values[ix1].mean(1)) * 12
out['decay'] = {'S1_active': a1.mean() * 12, 'C_active': a2.mean() * 12, 'diff': (a2.mean() - a1.mean()) * 12, 'diff_ci': [float(np.percentile(dif, 2.5)), float(np.percentile(dif, 97.5))]}
# U2L gate vs MDY (S&P MidCap 400 ETF, total return via adjusted close)
UL, V5 = u2l_context()
mmU = UL['mask'].loc['2010-07':'2024-05'].index
idx = run(UL, mmU, dict(mode='list', q=1.0, buf=0.0, reb='m'))['gross']
try:
    import yfinance as yf
    mdy = yf.download('MDY', start='2010-01-01', end='2024-07-01', auto_adjust=True, progress=False)['Close'].squeeze()
    mm_ = mdy.resample('ME').last().pct_change().shift(-1); mm_.index = mm_.index.to_period('M')
    x = idx.copy(); x.index = x.index.to_period('M'); y = mm_.reindex(x.index); ok = y.notna()
    g = {'cagr': float((1 + x[ok]).prod() ** (12 / ok.sum()) - 1), 'mdy_cagr': float((1 + y[ok]).prod() ** (12 / ok.sum()) - 1), 'corr': float(x[ok].corr(y[ok])), 'te': float((x[ok] - y[ok]).std() * np.sqrt(12))}
    g['gate_pass'] = bool(g['corr'] >= 0.95 and abs(g['cagr'] - g['mdy_cagr']) <= 0.02)
except Exception as e:
    g = {'gate_pass': None, 'error': str(e)[:200]}
out['U2L_gate'] = g
DU = run(UL, mmU, T3); out['U2L_T3'] = {k: v for k, v in metrics(DU, UL).items() if k not in ('ic', 'buy_sell')}
json.dump(out, open(RD + 'attribution.json', 'w'), indent=1, default=float)
pickle.dump({'UL_ok': g.get('gate_pass')}, open(O + 'u2l_gate.pkl', 'wb'))
print(json.dumps({e: {k: (round(v, 4) if isinstance(v, float) else v) for k, v in out[e].items() if k != 'ir_by_year'} for e in ('S1', 'C')}, default=float))
print(json.dumps({k: out[k] for k in ('decay', 'U2L_gate', 'U2L_T3')}, default=float))
