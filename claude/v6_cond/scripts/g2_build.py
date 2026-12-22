"""G2 build: OSAP-mapped v4 components (industry-relative centred ranks, as v4) on the long S&P PIT grid 1996-2025, with
industries for every member; proxy fidelity vs XBRL v4 components in 2010-07..2015-12 (choice among proxies uses fidelity only,
never returns). Output: scratch v6/w1.pkl; results/g2_proxy.csv."""
import os, json, gzip, glob, pickle, numpy as np, pandas as pd
from compass.hist import interact as I
S = '/tmp/claude-0/s/649389484484/scratchpad/'; O = S + 'v6/'; RD = '/home/user/macro-compass/claude/v6_cond/results/'
H = os.path.expanduser('~/.cache/macro-compass/hist/')
L = pickle.load(open(H + 'study/long_panel_1995.pkl', 'rb')); F = pickle.load(open(S + 'F.pkl', 'rb'))
OP = pickle.load(open(O + 'osap_panels.pkl', 'rb')); link = json.load(open(O + 'permno_link.json'))
ex = pd.read_parquet(O + 'osap/Pred_extra.parquet')
me = L['me']; cols = L['uni'].columns
def piv(df, c):
    d = df[df['permno'].isin(set(link.values()))][['permno', 'yyyymm', c]].dropna()
    d['m'] = pd.PeriodIndex(pd.to_datetime(d['yyyymm'].astype(str), format='%Y%m'), freq='M')
    inv = {}
    for t, p in link.items():
        inv.setdefault(p, []).append(t)
    rows = [(t, m, v) for p, _, v, m in d.itertuples(index=False) for t in inv[p]]
    x = pd.DataFrame(rows, columns=['t', 'm', 'v']).drop_duplicates(['t', 'm']).pivot(index='m', columns='t', values='v')
    x = x.reindex(me.to_period('M')).reindex(columns=cols); x.index = me; return x
for c in ('PctAcc', 'TotalAccruals'):
    OP[c] = piv(ex, c)
# industries: F['ind'] (XBRL-era CIK SIC) -> SEC submissions SIC for G1-resolved CIKs -> 'NA'
ind = F['ind'].reindex(cols)
cm = json.load(open(O + 'g1/cikmap.json'))
sic_src = {'F_ind': int(ind.notna().sum())}
for t in cols:
    if pd.isna(ind.get(t)) and t in cm:
        p = O + f'g1/sub_{cm[t][0]}.json.gz'
        if os.path.exists(p):
            sic = json.load(gzip.open(p)).get('sic')
            if sic:
                ind[t] = I.ff12(int(sic))
uni = L['uni'].astype(bool)
mask = uni.copy()
w = mask.loc['1996':'2009']
ind_cov = float(w[[c for c in w.columns if pd.notna(ind.get(c))]].sum().sum() / w.sum().sum())
# impute missing industries by return co-movement (max corr of monthly returns with EW FF12 returns of known names);
# validated on known names; imputed labels are kept separately (ind_src)
rm = L['adj'].groupby(L['adj'].index.to_period('M')).last().pct_change(fill_method=None); rm.index = rm.index.to_timestamp('M')
rm = rm.reindex(me.to_period('M').to_timestamp('M')); rm.index = me; rm = rm.where(uni)
known = ind.dropna(); fam = {g: rm[[c for c in known.index[known == g] if c in rm]].mean(axis=1) for g in known.unique()}
FAM = pd.DataFrame(fam)
def classify(c):
    x = rm[c].dropna()
    if len(x) < 24:
        return None
    return FAM.loc[x.index].corrwith(x).idxmax()
samp = known.sample(min(300, len(known)), random_state=1)
hit = float(np.mean([classify(c) == g for c, g in samp.items()]))
ind_src = pd.Series(np.where(ind.notna(), 'sic', 'none'), index=cols)
for c in cols:
    if pd.isna(ind[c]):
        g = classify(c)
        if g is not None:
            ind[c] = g; ind_src[c] = 'imputed_returns'
ind_cov2 = float(w[[c for c in w.columns if pd.notna(ind.get(c))]].sum().sum() / w.sum().sum())
ind = ind.fillna('NA')
mask_i = mask & pd.DataFrame({c: [ind[c] != 'NA'] * len(mask) for c in cols}, index=mask.index)
osap_ok = pd.DataFrame({c: OP['BM'][c].notna() | OP['roaq'][c].notna() for c in cols})
rk = lambda x: I.ind_rank(x, ind, mask_i)
acc_c = -OP['PctAcc']; acc_t = -OP['TotalAccruals']; acc_s = -OP['Accruals']; acc_cfp = OP['cfp'] - OP['EP']
cands = {'accruals': {'Sloan Accruals': acc_s, 'TotalAccruals': acc_t, 'PctAcc': acc_c, 'cfp-EP': acc_cfp},
         'd_accruals': {'d Sloan': acc_s - acc_s.shift(12), 'd TotalAccruals': acc_t - acc_t.shift(12), 'd cfp-EP': acc_cfp - acc_cfp.shift(12)},
         'fcf_conv': {'cfp/EP': (OP['cfp'] / OP['EP'].where(OP['EP'] > 0)).clip(-3, 5)},
         'issuance': {'-ShareIss1Y': -OP['ShareIss1Y']},
         'sh_yield': {'NetPayoutYield|PayoutYield': OP['NetPayoutYield'].fillna(OP['PayoutYield']), 'PayoutYield|DivYieldAnn': OP['PayoutYield'].fillna(OP['DivYieldAnn'])},
         'gpa': {'GP': OP['GP']}, 'roa': {'roaq': OP['roaq']},
         'bm': {'BM': OP['BM']}, 'capex_growth': {'-grcapx1y': -OP['grcapx1y'], '-grcapx': -OP['grcapx']}, 'fcfy': {'cfp': OP['cfp'], 'CF': OP['CF']}}
R = F['R']; fm = F['mask']; win = slice('2010-07', '2015-12')
def fid(x, k):
    a = x.reindex(index=fm.index, columns=fm.columns).where(fm).loc[win]; b = R[k].where(fm).loc[win]
    return float(a.corrwith(b, axis=1, method='spearman').mean())
rows, best = [], {}
for k, dd in cands.items():
    sc = {}
    for nm, x in dd.items():
        r = rk(x); sc[nm] = fid(r, k) if k in R else np.nan
        rows.append({'component': k, 'proxy': nm, 'rank_corr_vs_xbrl_2010_15': sc[nm],
                     'coverage_1996_2009': float(x.where(mask_i).loc['1996':'2009'].notna().sum().sum() / mask_i.loc['1996':'2009'].sum().sum())})
    best[k] = rk(dd[max(sc, key=lambda z: -np.inf if np.isnan(sc[z]) else sc[z])])
C = dict(best)
C['cheap_x_capex_cut'] = rk(C['bm'].clip(lower=0) * C['capex_growth'])
C['fcf_x_accrual_gain'] = rk(C['fcfy'].clip(lower=0) * C['d_accruals'])
for k in ('cheap_x_capex_cut', 'fcf_x_accrual_gain'):
    rows.append({'component': k, 'proxy': 'composite of chosen proxies', 'rank_corr_vs_xbrl_2010_15': fid(C[k], k),
                 'coverage_1996_2009': float(C[k].where(mask_i).loc['1996':'2009'].notna().sum().sum() / mask_i.loc['1996':'2009'].sum().sum())})
# momentum from our prices, as v4 (12-1), industry-relative
px = L['adj'].resample('ME').last(); px.index = me[:len(px)] if len(px) == len(me) else px.index
mpx = L['adj'].reindex(L['adj'].index).groupby(L['adj'].index.to_period('M')).last(); mpx.index = mpx.index.to_timestamp('M')
mpx = mpx.reindex(me.to_period('M').to_timestamp('M')); mpx.index = me
C['mom_12_1'] = rk(mpx.shift(1) / mpx.shift(12) - 1)
P = pd.DataFrame(rows); P.round(3).to_csv(RD + 'g2_proxy.csv', index=False)
pickle.dump({'C': C, 'ind': ind, 'ind_src': ind_src, 'mask': mask_i, 'osap_ok': osap_ok}, open(O + 'w1.pkl', 'wb'))
print(P.round(3).to_string(index=False)); rs = pd.concat([C[k] for k in ('accruals', 'fcf_conv', 'issuance', 'sh_yield', 'gpa', 'mom_12_1')], keys=range(6)).groupby(level=1).mean() if False else None
G = {'industry_coverage_sic_1996_2009': ind_cov, 'industry_coverage_with_imputation': ind_cov2, 'imputation_hit_rate_on_known': hit}
json.dump(G, open(RD + 'g2_industry.json', 'w')); print(G)
