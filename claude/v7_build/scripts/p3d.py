"""3D declared non-obvious patterns. Blends with T3; gates on the active share; KF49 rotation by state 1926-95; sector lead-lag."""
from cells import *
doc = pd.read_csv(O + 'SignalDoc.csv', encoding='latin1').set_index('Acronym'); sgn = lambda s: float(doc.Sign.get(s, 1) or 1); IBES = {'REV6', 'AnalystRevision', 'ForecastDispersion', 'ShortInterest', 'DelBreadth', 'FEPS', 'EarningsForecastDisparity', 'fgr5yrLag', 'sfe'}
L = Ledger('3D'); T3 = base_score('T3', 'SP')
MECH = {'EarningsSurprise': 'post-earnings drift', 'AnnouncementReturn': 'post-earnings drift', 'NumEarnIncrease': 'earnings streaks underreacted', 'REV6': 'analyst underreaction', 'AnalystRevision': 'analyst underreaction', 'ForecastDispersion': 'disagreement overpricing', 'ShareRepurchase': 'buyback signalling', 'XFIN': 'net external financing', 'TotalAccruals': 'accrual overpricing', 'PctTotAcc': 'accrual overpricing', 'MomSeason': 'return seasonality', 'MomSeasonShort': 'return seasonality', 'MomOffSeason': 'long-run reversal', 'ShortInterest': 'informed short sellers', 'DelBreadth': '13F ownership breadth', 'ResidualMomentum': 'firm-specific momentum'}
for s, mch in MECH.items():
    x = rnk(s, 'SP', True, sgn(s))
    for w in (.25, .5): L.test(f'{s} blend {w:.0%}', blend(T3, x, w=[1 - w, w]), mch, live=0 if s in IBES else 1)
pair = {'quality x value (GP x BM)': ('GP', 'BM'), 'profitability x low investment': ('OperProf', 'AssetGrowth'), 'momentum x quality': ('Mom12m', 'roaq'), 'ROA x earnings yield': ('roaq', 'EP'), 'R&D x gross profit': ('RD', 'GP')}
for n, (a, b) in pair.items(): x = rank_pct(rnk(a, 'SP', True, sgn(a)) * rnk(b, 'SP', True, sgn(b)), sp, SEC); L.test(f'{n} blend 50%', blend(T3, x), 'multiplicative interaction')
sz = np.digitize(rk, [101, 251]); mm = rank_pct(sig('ResidualMomentum'), sp, SEC.astype(int) * 3 + sz, 4); L.test('size-and-sector-neutral momentum blend 50%', blend(T3, mm), 'momentum without sector or size bets')
# insider (ticker keyed, 2009+): multiplier
INS = pickle.load(open(O + '../ins_sig.pkl', 'rb')); link = json.load(open(O6 + 'permno_link_v7.json'))
def tick(d):
    ii = d.index.to_period('M'); o = np.full(slot.shape, np.nan, np.float32); col = {int(np.searchsorted(permno, link[c])): j for j, c in enumerate(d.columns) if c in link}
    for r, m in enumerate(ii):
        if str(m) in mi:
            t = mi[str(m)]
            for q in np.where(sp[t])[0]:
                j = col.get(slot[t, q]); o[t, q] = d.values[r, j] if j is not None else np.nan
    return o
cb, nb = tick(INS['cluster_buy']), tick(INS['net_buyers']); np.save(O + 'ins_cb.npy', cb); np.save(O + 'ins_nb.npy', nb)
L.test('insider cluster buy x2', T3, 'insiders buy ahead of good news', mult=np.where(np.nan_to_num(cb) > 0, 2., 1.)); L.test('insider net selling x0.5', T3, 'insiders sell ahead of bad news', mult=np.where(np.nan_to_num(nb) <= -3, .5, 1.))
# gates
f = np.where(sp, rt, np.nan); disp = pd.Series(np.nanstd(f, 1)).rolling(3).mean(); ew = pd.Series(np.nanmean(f, 1)); avv = pd.Series(np.nanmean(np.where(sp, rt, np.nan) ** 2, 1)).rolling(12).mean(); corr = ew.rolling(12).var() / avv
spread = pd.Series([np.nanstd(np.where(sp[t], mean_rank_raw[t], np.nan)) if sp[t].any() else np.nan for t in range(NT)]) if (mean_rank_raw := mean_rank(list(core_parts('SP').values()), 3)) is not None else None
G_ = {'dispersion': disp, 'low correlation': -corr, 'score spread': spread}; pickle.dump({k: v.values for k, v in G_.items()}, open(O + 'gates.pkl', 'wb'))
for n, x in G_.items():
    x = pd.Series(np.where(np.arange(NT) >= mi['1996-01'], x, np.nan)); hi = (x > x.expanding(36).median()).values
    for a in (.5, 0.): L.test(f'gate: active x{a} when {n} below median', T3, 'more mispricing to harvest when the gate is open', active=np.where(hi, 1., a))
# sector lead-lag: last month's return of the largest 30% in the industry, and sector momentum 1m
L.test('industry lead-lag (IndRetBig) blend 50%', blend(T3, rank_pct(sig('IndRetBig'), sp)), 'small names follow industry leaders', live=1); L.test('sector momentum (IndMom) blend 50%', blend(T3, rank_pct(sig('IndMom'), sp)), 'slow diffusion across an industry')
d = L.save(); print(d[['config', 'd_active_X2', 'd_active_X3', 'd_sharpe_X2', 'd_sharpe_X3', 'd_maxdd_X2', 'd_maxdd_X3', 'tier', 'live']].round(3).to_string(index=False))
# KF49 rotation 1926-95 by state: long-only +50% on top momentum quintile only in a state (8 configs, separate window)
K = pickle.load(open(O + '../v6/kf49.pkl', 'rb')); vw = K['vw'].copy(); vw = vw / 100 if vw.abs().median().median() > .5 else vw; vw = vw.where(vw > -.98); vw.index = pd.PeriodIndex(vw.index, freq='M'); mc = K['mcap'].copy(); mc.index = pd.PeriodIndex(mc.index, freq='M'); full = pd.read_pickle(O + 'states.pkl')
mom = (1 + vw).rolling(12).apply(np.prod, raw=True) - 1; b = mc.reindex(vw.index).ffill().where(vw.notna()); b = b.div(b.sum(axis=1), axis=0); top = mom.rank(axis=1, pct=True) > .8; w = b * (1 + .5 * top); w = w.div(w.sum(axis=1), axis=0); a = ((w - b).shift(1) * vw).sum(axis=1) - (w - w.shift(1)).abs().sum(axis=1).shift(1) * 1e-3 * .5
def terc_(x): lo, hi = x.expanding(60).quantile(1 / 3), x.expanding(60).quantile(2 / 3); return np.where(x > hi, 2, np.where(x < lo, 0, np.where(x.notna(), 1, -1)))
R = []
for s in ('infl', 'vol', 'trend', 'credit'):
    ts = pd.Series(terc_(full[s]), full.index).shift(1).reindex(a.index)
    for k, lab in ((2, 'high'), (0, 'low')):
        for wn, x, y in (('1927-95', '1927', '1995'), ('1996-2024', '1996', '2024-11')): q = a.loc[x:y]; z_ = q[ts.loc[x:y] == k]; R.append((s, lab, wn, z_.mean() * 12, z_.mean() / z_.std() * len(z_) ** .5 if len(z_) > 5 else np.nan, len(z_) / len(q)))
R = pd.DataFrame(R, columns=['state', 'tercile', 'window', 'active_ann', 't', 'pct_time']); R.round(4).to_csv(RD + 'p3d_kf49_state.csv', index=False); print(R.pivot_table(index=['state', 'tercile'], columns='window', values=['active_ann', 't']).round(3).to_string())
