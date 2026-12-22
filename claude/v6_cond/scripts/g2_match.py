"""G2: match OSAP permnos to S&P price-panel tickers by momentum values (Mom12m and Mom6m recomputed from our own prices),
then build OSAP-mapped v4 components on the S&P PIT universe 1996-2025 and measure proxy error vs XBRL in 2010-2015."""
import os, json, pickle, numpy as np, pandas as pd
import sys; sys.path.insert(0, '/home/user/macro-compass/claude/v5_search/scripts')
S = '/tmp/claude-0/s/649389484484/scratchpad/'; O = S + 'v6/'; RD = '/home/user/macro-compass/claude/v6_cond/results/'
H = os.path.expanduser('~/.cache/macro-compass/hist/')
L = pickle.load(open(H + 'study/long_panel_1995.pkl', 'rb'))
pr = pd.read_parquet(O + 'osap/Predictors.parquet'); pl_ = pd.read_parquet(O + 'osap/Placebos.parquet')
os_ = pr.merge(pl_, on=['permno', 'yyyymm'], how='left')
# our monthly returns from adjusted daily prices (month-end to month-end)
adj = L['adj']; mpx = adj.resample('ME').last(); r = mpx.pct_change(fill_method=None)
# OSAP Mom12m at yyyymm = prod(1+r) over months t-11..t-1 minus 1 (skips month t); Mom6m over t-5..t-1
lr = np.log1p(r)
m12 = np.expm1(lr.shift(1).rolling(11, min_periods=11).sum()); m6 = np.expm1(lr.shift(1).rolling(5, min_periods=5).sum())
uni = L['uni'].reindex(m12.index, method='ffill').fillna(False)
os_['m'] = pd.to_datetime(os_['yyyymm'].astype(str), format='%Y%m') + pd.offsets.MonthEnd(0)
key = os_.dropna(subset=['Mom12m']).copy(); key['k'] = (key['Mom12m'] * 1000).round().astype('int64')
idx = key.groupby(['m', 'k'])['permno'].apply(list).to_dict()
votes = {}
for t in uni.columns:
    mm = uni.index[uni[t].astype(bool)]
    mm = mm[(mm >= '1995-12-31') & (mm <= '2025-12-31')]
    v = m12[t].reindex(mm).dropna()
    if len(v) < 6:
        continue
    cnt = {}
    for d, x in v.items():
        for c in idx.get((d, int(round(x * 1000))), []):
            cnt[c] = cnt.get(c, 0) + 1
    if cnt:
        best = max(cnt, key=cnt.get); votes[t] = (best, cnt[best], len(v), sorted(cnt.values())[-2] if len(cnt) > 1 else 0)
mt = pd.DataFrame(votes, index=['permno', 'hits', 'n', 'second']).T
mt['share'] = mt['hits'] / mt['n']; acc = mt[(mt['share'] >= 0.6) & (mt['hits'] >= 6) & (mt['second'] < 0.5 * mt['hits'])].copy()
# independent validation with Mom6m
k6 = os_.set_index(['permno', 'm'])['Mom6m']
val = []
for t, rw in acc.iterrows():
    mm = uni.index[uni[t].astype(bool)]; a = m6[t].reindex(mm).dropna()
    b = k6.reindex(pd.MultiIndex.from_product([[rw['permno']], a.index])).values
    ok = np.isfinite(b)
    val.append(float(np.mean(np.abs(a.values[ok] - b[ok]) < 0.005)) if ok.sum() > 5 else np.nan)
acc['mom6_agree'] = val; acc = acc[acc['mom6_agree'].fillna(0) >= 0.8]
link = acc['permno'].astype(int).to_dict(); json.dump(link, open(O + 'permno_link.json', 'w'))
mem96 = [c for c in L['uni'].columns if L['uni'].loc['1996':'2009', c].any()]
w = L['uni'].loc['1996':'2009'].astype(bool)
cover_nm = float(w[[c for c in w.columns if c in link]].sum().sum() / w.sum().sum())


# ------------------------------------------------ OSAP panels on the S&P PIT grid (tickers x month-ends)
def panel(col):
    d = os_[os_['permno'].isin(set(link.values()))][['permno', 'm', col]].dropna()
    inv = {}
    for t, p in link.items():
        inv.setdefault(p, []).append(t)
    rows = [(t, m, v) for p, m, v in d.itertuples(index=False) for t in inv[p]]
    x = pd.DataFrame(rows, columns=['t', 'm', 'v']).drop_duplicates(['t', 'm']).pivot(index='m', columns='t', values='v')
    x = x.reindex(columns=L['uni'].columns)
    me = L['me']; x.index = x.index.to_period('M'); x = x.reindex(me.to_period('M')); x.index = me
    return x
cols = ['BM', 'EP', 'SP', 'EntMult', 'roaq', 'GP', 'Accruals', 'BookLeverage', 'PayoutYield', 'NetPayoutYield', 'RD', 'Investment', 'ShareIss1Y',
        'CF', 'cfp', 'grcapx', 'RoE', 'Cash', 'sgr', 'grcapx1y', 'ChangeRoA', 'DivYieldAnn', 'PM', 'EarningsSurprise']
OP = {c: panel(c) for c in cols}
pickle.dump(OP, open(O + 'osap_panels.pkl', 'wb'))
# proxy error: OSAP-mapped v4 components vs XBRL components (S&P PIT, 2010-07..2015-12), mean monthly cross-sectional rank corr
F = pickle.load(open(S + 'F.pkl', 'rb')); R = F['R']; mask = F['mask']
def oc(x):  # align OSAP panel to the F grid
    return x.reindex(index=mask.index, columns=mask.columns)
acc_ = oc(OP['Accruals']); dacc = acc_ - acc_.shift(12)
MAP = {'accruals': -acc_, 'd_accruals': -dacc, 'fcf_conv': (oc(OP['cfp']) / oc(OP['EP']).where(oc(OP['EP']) > 0)),
       'issuance': -oc(OP['ShareIss1Y']), 'sh_yield': oc(OP['NetPayoutYield']), 'gpa': oc(OP['GP']),
       'cheap_x_capex_cut': oc(OP['BM']).rank(axis=1, pct=True) * (-oc(OP['grcapx1y'])).rank(axis=1, pct=True),
       'fcf_x_accrual_gain': oc(OP['CF']).rank(axis=1, pct=True) * (-dacc).rank(axis=1, pct=True), 'roa': oc(OP['roaq'])}
pe = {}
for k, x in MAP.items():
    if k not in R:
        continue
    a = x.where(mask).loc['2010-07':'2015-12'].rank(axis=1); b = R[k].where(mask).loc['2010-07':'2015-12'].rank(axis=1)
    cc = a.corrwith(b, axis=1); cov = float((x.where(mask).loc['2010-07':'2015-12'].notna().sum().sum()) / mask.loc['2010-07':'2015-12'].sum().sum())
    pe[k] = {'rank_corr_vs_xbrl': float(cc.mean()), 'coverage_2010_15': cov}
log = {'tickers_with_votes': len(mt), 'accepted_links': len(link), 'member_months_covered_1996_2009': cover_nm, 'proxy_error': pe}
json.dump(log, open(RD + 'g2_log.json', 'w'), indent=1); print(json.dumps(log, indent=1))
