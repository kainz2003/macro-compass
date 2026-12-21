"""Phase 1 data-integrity audit (zero trials). Outputs results/audit.json + audit_items.csv + tracking_by_year.csv."""
import sys, json, pickle, numpy as np, pandas as pd
sys.path.insert(0, '/home/user/macro-compass/claude/v5_search/scripts')
from v5lib import *
from compass.hist import study as ST, interact as I, candidate as C

RD = '/home/user/macro-compass/claude/v5_engine/results/'; import os; os.makedirs(RD, exist_ok=True)
ctx = pickle.load(open(O + 'ctx.pkl', 'rb')); c1, c3 = ctx['S1'], ctx['U2']
F = pickle.load(open(S + 'F.pkl', 'rb')); P = pickle.load(open(S + 'P_jb.pkl', 'rb')); d1 = pickle.load(open(O + 's1raw.pkl', 'rb'))
v4 = pickle.load(open(S + 'v4_scores.pkl', 'rb')); mask = F['mask']; mc_raw = d1['mcap'].reindex_like(mask); mc = pickle.load(open(O + 'mcap_repaired.pkl', 'rb'))
out = {}

# (a) EDGAR item scan
pt = pd.read_pickle(ST.store.path('study', 'pit_table.pkl.gz'))
V = {k: g.pivot_table(index='date', columns='ticker', values='value', aggfunc='last') for k, g in pt.groupby('item')}
rows = []
for k, x in V.items():
    x = x.astype(float); a = x.abs().replace(0, np.nan)
    med = a.shift(1).rolling(12, min_periods=3).median(); r = a / med
    jump = ((r > 10) | (r < 0.1)) & med.notna()
    n = int(x.notna().sum().sum())
    e = {'item': k, 'name_months': n, 'jump_10x': int(jump.sum().sum()), 'jump_rate': float(jump.sum().sum() / max(n, 1)),
         'jump_pre2016': int(jump.loc[:'2015'].sum().sum()), 'jump_2016plus': int(jump.loc['2016':].sum().sum())}
    rows.append(e)
A = V['assets'].astype(float)
for k, test in (('revenue', lambda v: v / A > 20), ('net_income', lambda v: v.abs() / A > 2), ('equity', lambda v: v / A > 1.5),
                ('liabilities', lambda v: v / A > 3), ('ocf', lambda v: v.abs() / A > 2), ('capex', lambda v: v.abs() / A > 2)):
    v = V[k].astype(float).reindex_like(A); f = test(v) & A.notna() & v.notna()
    next(r for r in rows if r['item'] == k)['ratio_flags'] = int(f.sum().sum())
mcr = mc_raw.where(mask); sh_flag = ((mcr / mcr.shift(1) > 3) | (mcr / mcr.shift(1) < 1 / 3)).sum().sum()
next(r for r in rows if r['item'] == 'shares_outstanding')['ratio_flags'] = int(((mcr > 1e12).loc[:'2017']).sum().sum())
AI = pd.DataFrame(rows); AI.to_csv(RD + 'audit_items.csv', index=False)
rep = json.load(open('/home/user/macro-compass/claude/retail_v1/mcap_repair.json'))
out['mcap_repair_flags'] = {'share_spike': rep['flag_spike'], 'turnover': rep['flag_turnover'], 'name_months_in_universe': int(mask.sum().sum()),
                            'share_of_universe': (rep['flag_spike'] + rep['flag_turnover']) / int(mask.sum().sum())}

# index tracking by year (raw vs repaired caps)
one = pd.DataFrame(1.0, index=mask.index, columns=mask.columns).where(mask)
mm = mask.loc['2010-01':'2026-10'].index
tr = {}
for nm, m_ in (('raw', mc_raw), ('repaired', mc)):
    tr[nm] = portfolio(one, dict(c1, mcap=m_), mm, 'buy', q=1.0, wt='cap')['gross']
sp = c1['sp'].reindex(mm)
TY = pd.DataFrame({nm: (1 + s).groupby(s.index.year).prod() - (1 + sp).groupby(sp.index.year).prod() for nm, s in tr.items()})
TY['corr_raw'] = [tr['raw'][tr['raw'].index.year == y].corr(sp[sp.index.year == y]) for y in TY.index]
TY['corr_rep'] = [tr['repaired'][tr['repaired'].index.year == y].corr(sp[sp.index.year == y]) for y in TY.index]
TY.round(4).to_csv(RD + 'tracking_by_year.csv')

# (b) affected v4 inputs: value ratios rebuilt with repaired caps
raw = d1['raw']; fac = (mc_raw / mc).reindex_like(mask)
VAL = ['ey', 'sy', 'fcfy', 'bm', 'sh_yield']
R2 = dict(F['R'])
for k in VAL:
    R2[k] = I.ind_rank(raw[k] * fac, F['ind'], mask)
R2['cheap_x_capex_cut'] = I.ind_rank(R2['bm'].clip(lower=0) * R2['capex_growth'], F['ind'], mask)
R2['fcf_x_accrual_gain'] = I.ind_rank(R2['fcfy'].clip(lower=0) * R2['d_accruals'], F['ind'], mask)
chg = {k: float(((F['R'][k] * 10).round() != (R2[k] * 10).round()).where(mask & F['R'][k].notna()).mean().mean()) for k in VAL + ['cheap_x_capex_cut', 'fcf_x_accrual_gain']}
rs_old = C.rules_score(F).rank(axis=1, pct=True); rs_new = C.rules_score(dict(F, R=R2)).rank(axis=1, pct=True)
M1 = mask.loc['2010-07':'2015-12'].index; MC = mask.loc['2016-01':'2026-10'].index
eff = {}
for nm, mm_ in (('S1', M1), ('C', MC)):
    for lab, sc in (('rules_old', rs_old), ('rules_repaired', rs_new)):
        r = evaluate(sc, c1, mm_); eff[f'{lab}|{nm}'] = {k: r[k] for k in ('ic', 'buy_sell', 'sharpe_net', 'maxdd')}
    c1r = dict(c1, mcap=mc, bp=cost_bp(dict(c1, mcap=mc)))
    r = evaluate(v4['blend4'].reindex_like(mask) if nm == 'C' else rs_old, c1r, mm_); eff[f'v4_repaired_cost_tiers|{nm}'] = {k: r[k] for k in ('ic', 'buy_sell', 'sharpe_net', 'maxdd')}
    r = evaluate(v4['blend4'].reindex_like(mask) if nm == 'C' else rs_old, c1, mm_); eff[f'v4_raw_cost_tiers|{nm}'] = {k: r[k] for k in ('ic', 'buy_sell', 'sharpe_net', 'maxdd')}
size_chg = float((((mc_raw.where(mask).rank(axis=1, pct=True) * 3).clip(upper=2.999) // 1) != ((mc.where(mask).rank(axis=1, pct=True) * 3).clip(upper=2.999) // 1)).where(mask).mean().mean())
out['v4_inputs'] = {'decile_changed_share': chg, 'size_tercile_reassigned_share': size_chg, 'effects': eff,
                    'note': 'frozen v4 ML used the unrepaired size and value ranks; v4 is not changed'}

# Russell panel (smallcap_edge, boring_v1, v5 U2): same repair rule
u = pd.read_parquet(S + 'sc2/features.parquet', columns=['Ticker', 'm', 'mcap', 'price', 'shares', 'dvol'])
u['date'] = u['m'].dt.to_timestamp('M') if hasattr(u['m'], 'dt') else pd.PeriodIndex(u['m'], freq='M').to_timestamp('M')
u = u.dropna(subset=['Ticker']).drop_duplicates(['date', 'Ticker'])
W = {c: u.pivot(index='date', columns='Ticker', values=c) for c in ('mcap', 'price', 'dvol')}
shr = W['mcap'] / W['price']; ref = shr.shift(1).rolling(12, min_periods=3).median()
b1 = ((shr / ref > 3) | (shr / ref < 1 / 3)) & ref.notna(); m2 = shr.mask(b1, ref) * W['price']
dv12 = W['dvol'].rolling(12, min_periods=3).mean() * 12; turn = dv12 / m2; med = turn.median(axis=1); rel = turn.div(med, axis=0)
b2 = ((rel < 0.01) | (rel > 50)) & dv12.notna(); m3 = m2.mask(b2, dv12.div(med, axis=0))
pickle.dump(m3, open(O + 'u_mcap_repaired.pkl', 'wb'))
valid = W['mcap'].notna()
t_raw = (W['mcap'].where(valid).rank(axis=1, pct=True) * 3).clip(upper=2.999) // 1; t_rep = (m3.where(valid).rank(axis=1, pct=True) * 3).clip(upper=2.999) // 1
p20 = lambda m: m.ge(m.quantile(0.2, axis=1), axis=0)
out['russell_panel'] = {'flag_share_spike': int(b1.sum().sum()), 'flag_turnover': int(b2.sum().sum()), 'name_months': int(valid.sum().sum()),
                        'max_mcap_raw_bn': float(W['mcap'].max().max() / 1e9), 'max_mcap_rep_bn': float(m3.max().max() / 1e9),
                        'size_tercile_reassigned': float((t_raw != t_rep).where(valid).mean().mean()),
                        'p20_filter_flips': float((p20(W['mcap']) != p20(m3)).where(valid).mean().mean())}

# (d) prices: split/dividend artefacts and delisting returns
def artefacts(adj):
    r = adj.pct_change(fill_method=None)
    spike = (r.abs() > 0.5) & (r.shift(-1).abs() > 0.3) & (np.sign(r) != np.sign(r.shift(-1)))
    return int(spike.sum().sum()), int(r.notna().sum().sum())
L = pickle.load(open(ST.store.path('study', 'long_panel_1995.pkl'), 'rb'))
a1, n1 = artefacts(P['adj']); a2, n2 = artefacts(L['adj'])
ex = (P['uni'].astype(bool) & ~P['uni'].astype(bool).shift(-1, fill_value=False)).sum().sum()
out['prices'] = {'P_jb_reversing_spikes': a1, 'P_jb_daily_obs': n1, 'long_panel_reversing_spikes': a2, 'long_panel_daily_obs': n2,
                 'P_jb_delist_records': len(P['delist']), 'L_delist_records': len(L['delist']), 'P_jb_universe_exits': int(ex)}

# (e) 1996-2009 price-only tracking with dollar-volume-implied caps
px = pd.read_parquet(S + 'bor2/data/sp_prices.parquet', columns=['date', 'ticker', 'close', 'volume'])
px['dv'] = px['close'] * px['volume']; px['m'] = px['date'].dt.to_period('M')
dvm = px.groupby(['m', 'ticker'])['dv'].sum().unstack(); dvm.index = dvm.index.to_timestamp('M')
me2 = L['uni'].index; dvm = dvm.reindex(me2.to_period('M').to_timestamp('M')); dvm.index = me2
dv12 = dvm.rolling(12, min_periods=6).mean().reindex(columns=L['uni'].columns)
w = dv12.where(L['uni'].astype(bool)); w = w.div(w.sum(axis=1), axis=0)
fw = ST.forward_returns(L['rets'], L['delist'], 1).reindex(index=me2, columns=L['uni'].columns)
idx = (w * fw.fillna(0)).sum(axis=1).where(w.notna().sum(axis=1) > 100)
spL = C.sp500_tr(me2).shift(-1)
e = {}
for a, b in (('1996', '2002'), ('2003', '2009'), ('2010', '2015')):
    x, y = idx.loc[a:b].dropna(), spL.loc[a:b]; y = y.reindex(x.index)
    e[f'{a}-{b}'] = {'cagr': float((1 + x).prod() ** (12 / len(x)) - 1), 'sp_cagr': float((1 + y).prod() ** (12 / len(y)) - 1), 'corr': float(x.corr(y)), 'te': float((x - y).std() * np.sqrt(12))}
out['pre2010_dvol_proxy_tracking'] = e
json.dump(out, open(RD + 'audit.json', 'w'), indent=1, default=float)
print(AI.to_string(index=False)); print(TY.round(3).to_string())
print(json.dumps({k: out[k] for k in ('mcap_repair_flags', 'russell_panel', 'prices', 'pre2010_dvol_proxy_tracking')}, default=float))
print(json.dumps(out['v4_inputs'], default=float))
