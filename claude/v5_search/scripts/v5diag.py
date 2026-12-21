"""v5_search diagnosis of frozen v4: components, losses, factor exposures, decay/delay, lookahead audit.
S1 = 2010-07..2015-12 (selection era; v4* = rules half, no ML rows); C = 2016-01..2026-10 (CONTAMINATED, live-era v4 blend)."""
import pickle, json, numpy as np, pandas as pd, statsmodels.api as sm
from compass.hist import study as ST, interact as I, candidate as C
from v5lib import O, S, RULES, rank_ic, portfolio, perf, composite

ctx = pickle.load(open(O + 'ctx.pkl', 'rb')); c1 = ctx['S1']
F = pickle.load(open(S + 'F.pkl', 'rb')); P = pickle.load(open(S + 'P_jb.pkl', 'rb')); v4 = pickle.load(open(S + 'v4_scores.pkl', 'rb'))
mask, ind, R = F['mask'], F['ind'], F['R']
rules = C.rules_score(F)
# v4's own ML rule on S1: rows available before each refit (needs >= 20,000)
y3 = c1['y3']; rows = {yr: int((mask & y3.notna()).loc['2011-07':pd.Timestamp(f'{yr}-01-01') - pd.offsets.MonthEnd(4)].sum().sum()) for yr in range(2012, 2017)}
M1 = c1['mask'].loc['2010-07':'2015-12'].index; MC = c1['mask'].loc['2016-01':'2026-10'].index
v4s = {'S1': rules.rank(axis=1, pct=True), 'C': v4['blend4'].reindex_like(mask)}
out = {'ml_rows_before_refit': rows}
dir_ = '/home/user/macro-compass/claude/v5_search/results/'
import os; os.makedirs(dir_, exist_ok=True)

# ---------------- D1 components
mvol = c1['sp'].rolling(3).std(); hv = mvol > mvol.median(); up = c1['sp'] > 0
terc = (c1['mcap'].where(mask).rank(axis=1, pct=True) * 3).clip(upper=2.999).apply(np.floor)
rows1 = []
for era, mm in (('S1', M1), ('C', MC)):
    for c in RULES + ['v4']:
        x = (R[c] if c != 'v4' else v4s[era]).reindex(mm).where(mask.reindex(mm))
        if c == 'mom_12_1':
            x = x.mask(F['bear'].reindex(mm).fillna(False).astype(bool), axis=0)
        y = c1['y1'].reindex(mm); ic = rank_ic(x, y)
        H = hv.reindex(mm).fillna(False).astype(bool).values; U = up.shift(-1).reindex(mm).fillna(False).astype(bool).values
        pr = x.rank(axis=1, pct=True); f = c1['fw1'].reindex(mm)
        sq = (f.where(pr > .8).mean(axis=1) - f.where(pr <= .2).mean(axis=1))
        sec = []
        for g, cols in ind.dropna().groupby(ind.dropna()).groups.items():
            cols = [k for k in cols if k in x.columns]; sec.append(rank_ic(x[cols], y[cols]).mean())
        sz = [rank_ic(x.where(terc.reindex(mm) == k), y).mean() for k in (0, 1, 2)]
        rows1.append({'era': era, 'comp': c, 'ic': ic.mean(), 'ic_nw_t': ST.nw_t(ic, 3), 'hit': (ic > 0).mean(), 'q5_q1': sq.mean() * 12,
                      'sec_pos': np.mean(np.array(sec) > 0), 'ic_small': sz[0], 'ic_mid': sz[1], 'ic_large': sz[2],
                      'ic_hivol': ic[H].mean(), 'ic_lovol': ic[~H].mean(), 'ic_up': ic[U].mean(), 'ic_down': ic[~U].mean()})
D1 = pd.DataFrame(rows1).round(4); D1.to_csv(dir_ + 'diag_components.csv', index=False)
cm = {}
for era, mm in (('S1', M1), ('C', MC)):
    X = {c: R[c].reindex(mm) for c in RULES}
    cm[era] = pd.DataFrame({a: {b: np.nanmean([X[a].loc[t].corr(X[b].loc[t], method='spearman') for t in mm[::3]]) for b in RULES} for a in RULES}).round(2)
    cm[era].to_csv(dir_ + f'diag_corr_{era}.csv')
out['mean_offdiag_corr'] = {e: float(m.values[~np.eye(len(m), dtype=bool)].mean()) for e, m in cm.items()}

# ---------------- D2 where v4 loses
KF = pickle.load(open(S + 'fac/data/all.pkl', 'rb'))
def kf(name):
    b = KF['KF'][name]; d = list(b.values())[0].copy(); d.index = d.index.to_timestamp('M'); return d
ff = kf('F-F_Research_Data_5_Factors_2x3_CSV').drop(columns='RF').join(kf('F-F_Momentum_Factor_CSV').iloc[:, :1].rename(columns=lambda c: 'UMD'))
bab = KF['AQ']['BAB']['USA'].copy(); bab.index = bab.index.to_timestamp('M') if isinstance(bab.index, pd.PeriodIndex) else pd.to_datetime(bab.index).to_period('M').to_timestamp('M'); ff['BAB'] = bab
ff = ff.shift(-1)   # factor month t+1 aligns with portfolio return t->t+1
d2 = {}
for era, mm in (('S1', M1), ('C', MC)):
    sc = v4s[era]
    b = portfolio(sc, c1, mm, 'buy'); s = portfolio(sc, c1, mm, 'sell')
    ew = c1['fw1'].reindex(mm).mean(axis=1)
    bs = b['gross'] - s['gross']
    w = (1 + b['net']).cumprod(); dd = w / w.cummax() - 1; tr = dd.idxmin(); pk = w.loc[:tr].idxmax()
    rel = (1 + (b['net'] - c1['sp'].reindex(mm))).cumprod(); rdd = rel / rel.cummax() - 1
    e = {'buy_sell_ann': bs.mean() * 12, 'long_leg_vs_ew': (b['gross'] - ew).mean() * 12, 'short_leg_ew_minus_sell': (ew - s['gross']).mean() * 12,
         'worst5_bs': {str(k.date()): round(v, 4) for k, v in bs.nsmallest(5).items()}, 'buy_net_maxdd': dd.min(), 'dd_peak': str(pk.date()), 'dd_trough': str(tr.date()),
         'rel_sp_maxdd': rdd.min(), 'rel_sp_trough': str(rdd.idxmin().date()), **perf(b['net'], c1), 'turnover': b['turnover'].iloc[1:].mean()}
    for lab, y in (('bs', bs), ('buy_ex', b['gross'] - c1['tb'].reindex(mm))):
        X = ff.reindex(mm).dropna(); yy = y.reindex(X.index)
        r = sm.OLS(yy, sm.add_constant(X)).fit(cov_type='HAC', cov_kwds={'maxlags': 3})
        e[f'ff_{lab}'] = {'alpha_ann': r.params['const'] * 12, 'alpha_t': r.tvalues['const'], 'r2': r.rsquared,
                          **{k: round(r.params[k], 3) for k in X.columns}, 'share_spread_explained': 1 - r.params['const'] / yy.mean() if yy.mean() else np.nan}
    # sector concentration and turnover sources
    pr = sc.where(mask).rank(axis=1, pct=True)
    top = pr.reindex(mm) > 0.8
    sw = top.T.groupby(ind.reindex(top.columns).values).sum().T; sw = sw.div(sw.sum(axis=1), axis=0)
    uw = mask.reindex(mm).T.groupby(ind.reindex(top.columns).values).sum().T; uw = uw.div(uw.sum(axis=1), axis=0)
    e['sector_max_w'] = sw.max(axis=1).mean(); e['sector_active_share'] = 0.5 * (sw - uw).abs().sum(axis=1).mean()
    ex_u = ex_r = 0
    for t0, t1 in zip(mm[:-1], mm[1:]):
        held = top.loc[t0][top.loc[t0]].index; now = pr.loc[t1]
        gone = held[now.reindex(held).isna().values]; drop = held[(now.reindex(held) <= 0.8).values]
        ex_u += len(gone); ex_r += len(drop)
    e['exits_universe_share'] = ex_u / max(ex_u + ex_r, 1)
    d2[era] = e
out['losses'] = d2

# ---------------- D3 decay and delay
d3 = {}
for era, mm in (('S1', M1), ('C', MC)):
    sc = v4s[era].reindex(mm)
    dec = {}
    for k in (1, 3, 6, 12):
        yk = c1['y1'].shift(-(k - 1)).reindex(mm)
        fh = ST.forward_returns(P['rets'], P['delist'], k).reindex(index=P['me'], columns=mask.columns).where(mask)
        dec[k] = {'ic_month_k': rank_ic(sc, yk).mean(), 'ic_cum_h': rank_ic(sc, I.ind_relative(fh, ind).reindex(mm)).mean()}
    d3[era] = {'decay': dec}
adj = P['adj']; dly = adj.pct_change(fill_method=None); ix = adj.index
for era, mm in (('S1', M1), ('C', MC)):
    sc = v4s[era]; res = {}
    for dl in (0, 1, 5, 21):
        bsl, icl = [], []
        for t in mm:
            p0 = ix.searchsorted(t, side='right') - 1 + dl; p1 = p0 + 21
            if p1 >= len(ix): continue
            r = adj.iloc[p1] / adj.iloc[p0] - 1
            s = sc.loc[t].where(mask.loc[t]).dropna(); rr = r.reindex(s.index)
            ok = rr.notna(); s, rr = s[ok], rr[ok]
            if len(s) < 50: continue
            pr = s.rank(pct=True)
            bsl.append(rr[pr > .8].mean() - rr[pr <= .2].mean()); icl.append(s.corr(rr, method='spearman'))
        res[dl] = {'buy_sell_ann': np.mean(bsl) * 12, 'ic_raw': np.mean(icl)}
    d3[era]['delay_days'] = res
out['decay_delay'] = d3

# ---------------- D4 lookahead audit
pt = pd.read_pickle(ST.store.path('study', 'pit_table.pkl.gz'))
f = pt[pt['item'] != 'shares_outstanding']; lag = (f['date'] - pd.to_datetime(f['end'], errors='coerce')).dt.days
out['lookahead'] = {'rule': 'sec.pit keeps only rows with filed < as-of date (strict), latest amendment filed before as-of',
                    'rows': int(len(f)), 'period_end_after_asof': int((lag < 0).sum()), 'lag_days_p1_p50': [float(lag.quantile(.01)), float(lag.quantile(.5))],
                    'price_features': 'mom/rev/hi52/vol use prices through t; labels start after t',
                    'industry': 'FF12 from the issuer SIC as fetched today (static; mild look-ahead for SIC changes)'}
# ex-ante MDE on S1 (80% power, 5% two-sided): 2.8 * sd / sqrt(n)
ic1 = rank_ic(v4s['S1'].reindex(M1), c1['y1'].reindex(M1)).dropna()
b1 = portfolio(v4s['S1'], c1, M1, 'buy')['gross'] - portfolio(v4s['S1'], c1, M1, 'sell')['gross']
out['mde_S1'] = {'n': len(ic1), 'ic_sd': ic1.std(), 'mde_ic_abs': 2.8 * ic1.std() / np.sqrt(len(ic1)), 'bs_sd_m': b1.std(), 'mde_bs_ann': 2.8 * b1.std() / np.sqrt(len(b1)) * 12}
json.dump(out, open(dir_ + 'diagnosis.json', 'w'), indent=1, default=lambda x: float(x) if isinstance(x, (np.floating, np.integer)) else str(x))
print(D1[D1.comp == 'v4'].to_string()); print(json.dumps({k: out[k] for k in ('ml_rows_before_refit', 'mde_S1', 'mean_offdiag_corr')}, default=float))
