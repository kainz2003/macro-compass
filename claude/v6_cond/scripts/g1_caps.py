"""G1 caps 1996-2009: cover-page shares (known from filing date, <= 250 days stale, split-adjusted after the filing date)
x month-end close; v5 causal repair; names without a usable cover value get a dollar-volume-implied cap (flagged).
Index-tracking test vs S&P 500 TR by year. Output scratch v6/w1_caps.pkl, results/g1_tracking.csv."""
import os, sys, json, pickle, numpy as np, pandas as pd
LO, HI = (float(sys.argv[1]), float(sys.argv[2])) if len(sys.argv) > 2 else (0.01, 50)
from compass.hist import study as ST, candidate as C
S = '/tmp/claude-0/s/649389484484/scratchpad/'; O = S + 'v6/'; RD = '/home/user/macro-compass/claude/v6_cond/results/'
H = os.path.expanduser('~/.cache/macro-compass/hist/')
L = pickle.load(open(H + 'study/long_panel_1995.pkl', 'rb')); me = L['me']; uni = L['uni'].astype(bool); cols = uni.columns
D = pd.read_parquet(O + 'g1/cover_v2.parquet').dropna(subset=['shares2']); D['fd'] = pd.to_datetime(D['fd'])
sp = pd.read_parquet(S + 'bor2/data/sp_prices.parquet', columns=['date', 'ticker', 'close', 'volume', 'stock_splits'])
sp = sp[sp['ticker'].isin(cols)]
sp['m'] = sp['date'].dt.to_period('M')
close = sp.pivot_table(index='date', columns='ticker', values='close', aggfunc='last')
spl = sp.pivot_table(index='date', columns='ticker', values='stock_splits', aggfunc='last').reindex_like(close)
spl = spl.where(spl > 0).fillna(1.0)
cumspl = spl.cumprod()                                        # cumulative split factor by day
mclose = close.groupby(close.index.to_period('M')).last(); mclose.index = mclose.index.to_timestamp('M')
mclose = mclose.reindex(me.to_period('M').to_timestamp('M')); mclose.index = me
mcs = cumspl.groupby(cumspl.index.to_period('M')).last(); mcs.index = mcs.index.to_timestamp('M'); mcs = mcs.reindex(me.to_period('M').to_timestamp('M')); mcs.index = me
dv = (sp['close'] * sp['volume']).groupby([sp['m'], sp['ticker']]).sum().unstack(); dv.index = dv.index.to_timestamp('M')
dv = dv.reindex(me.to_period('M').to_timestamp('M')); dv.index = me; dv = dv.reindex(columns=cols)
# cover shares on the month grid, split-adjusted from filing date to month end
SH = pd.DataFrame(np.nan, index=me, columns=cols); AGE = SH.copy()
csd = {t: cumspl[t] for t in cumspl.columns}
for t, g in D.groupby('t'):
    if t not in cols:
        continue
    g = g.sort_values('fd'); k = np.searchsorted(g['fd'].values, me.values, side='right') - 1
    ok = k >= 0; idx = np.where(ok)[0]
    if not len(idx):
        continue
    fd = g['fd'].values[k[idx]]; val = g['shares2'].values[k[idx]]
    age = (me.values[idx] - fd).astype('timedelta64[D]').astype(float)
    if t in csd:
        cs = csd[t]; f_fd = cs.reindex(pd.DatetimeIndex(fd), method='ffill').values; f_me = mcs[t].values[idx]
        adjf = np.where(np.isfinite(f_fd) & np.isfinite(f_me) & (f_fd > 0), f_me / f_fd, 1.0)
    else:
        adjf = 1.0
    SH.iloc[idx, SH.columns.get_loc(t)] = val * adjf; AGE.iloc[idx, AGE.columns.get_loc(t)] = age
SH = SH.where(AGE <= 250)
mc = SH * mclose.reindex(columns=cols)
# v5 causal repair
shr = mc / mclose.reindex(columns=cols); ref = shr.shift(1).rolling(12, min_periods=3).median()
b1 = ((shr / ref > 3) | (shr / ref < 1 / 3)) & ref.notna(); mc = mc.mask(b1, ref * mclose.reindex(columns=cols))
dv12 = dv.rolling(12, min_periods=3).mean() * 12; turn = dv12 / mc; med = turn.where(uni).median(axis=1); rel = turn.div(med, axis=0)
b2 = ((rel < LO) | (rel > HI)) & dv12.notna(); mc = mc.mask(b2, dv12.div(med, axis=0))
src = pd.DataFrame('cover', index=me, columns=cols).where(mc.notna())
imp = dv12.div(med, axis=0); mc = mc.fillna(imp); src = src.fillna(pd.DataFrame('dvol_implied', index=me, columns=cols).where(imp.notna()))
pickle.dump({'mcap': mc, 'src': src}, open(O + 'w1_caps.pkl', 'wb'))
fw = ST.forward_returns(L['rets'], L['delist'], 1).reindex(index=me, columns=cols)
spr = C.sp500_tr(me).shift(-1)
def idx(w):
    w = w.where(uni & fw.notna()); w = w.div(w.sum(axis=1), axis=0); return (w * fw).sum(axis=1).where(w.notna().sum(axis=1) > 100)
I_cap = idx(mc); I_dv = idx(dv12); I_cov = idx(mc.where(src == 'cover'))
rows = []
for y in range(1996, 2010):
    s = slice(f'{y}-01', f'{y}-12'); yy = spr.loc[s]
    w_ = uni.loc[s]; cov = float((src.loc[s] == 'cover').where(w_).sum().sum() / w_.sum().sum())
    capcov = float((mc.where(src == 'cover').where(w_).sum(axis=1) / mc.where(w_).sum(axis=1)).loc[s].mean())
    rows.append({'year': y, 'corr_cover_caps': I_cap.loc[s].corr(yy), 'gap_cover_caps': (1 + I_cap.loc[s]).prod() - (1 + yy).prod(),
                 'corr_dvol_proxy': I_dv.loc[s].corr(yy), 'gap_dvol_proxy': (1 + I_dv.loc[s]).prod() - (1 + yy).prod(),
                 'name_cover_share': cov, 'cap_cover_share': capcov})
T = pd.DataFrame(rows).round(4); T.to_csv(RD + f'g1_tracking_{LO}_{HI}.csv', index=False)
summ = {'band': [LO, HI], 'min_corr_cover': float(T['corr_cover_caps'].min()), 'pass_098_all_years': bool((T['corr_cover_caps'] >= 0.98).all()),
        'flags_spike': int(b1.sum().sum()), 'flags_turnover': int(b2.sum().sum())}
json.dump(summ, open(RD + f'g1_caps_summary_{LO}_{HI}.json', 'w')); print(T.to_string(index=False)); print(summ)
