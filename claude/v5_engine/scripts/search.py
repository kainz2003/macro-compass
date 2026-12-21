"""Phase 3: fixed 73-config search around T3 (batches A, B, C+D, E+F) + 200 placebo runs; tiers; trials ledger."""
import json, pickle, itertools, numpy as np, pandas as pd
from v5eng import *
import v5 as V5
RD = '/home/user/macro-compass/claude/v5_engine/'
M1 = mask.loc['2010-07':'2015-12'].index; MC = mask.loc['2016-01':'2026-10'].index; ERAS = {'S1': M1, 'C': MC}
T3 = dict(mode='list', q=0.2, buf=0.2, reb='q')
y1 = SP['y1']; fw = SP['fw1']
N_PRIOR = 1610


def sigstats(score, mm):
    sc = score.reindex(mm).where(mask.reindex(mm)); ic = rank_ic(sc, y1.reindex(mm)).mean()
    pr = sc.rank(axis=1, pct=True); f = fw.reindex(mm)
    return float(ic), float((f.where(pr > .8).mean(axis=1) - f.where(pr <= .2).mean(axis=1)).mean() * 12)


def evalcfg(cfg, bp=3.0):
    out = {}
    for e, mm in ERAS.items():
        D = run(SP, mm, cfg, bp=bp); sc = cfg.get('score', SP['score'])
        ic, bs = sigstats(sc, mm); out[e] = metrics(D, SP, ic, bs); out[e]['_net'] = D['net']; out[e]['_act'] = D['net'] - D['bench']
    return out


# ---------------------------------------------------------------- ex-ante condition series
sp_t = c1['sp'].shift(1)                                         # month-t realised S&P return
rs_raw = C.rules_score(F)
disp = rs_raw.where(mask).std(axis=1)
def terc(x):
    lo = x.expanding(24).quantile(1 / 3); hi = x.expanding(24).quantile(2 / 3); return lo, hi
def z_exp(x, w=None):
    m = x.rolling(w, min_periods=36).mean() if w else x.expanding(24).mean(); s = x.rolling(w, min_periods=36).std() if w else x.expanding(24).std()
    return (x - m) / s
lo, hi = terc(disp); m_disp_b = pd.Series(np.where(disp > hi, 1.5, np.where(disp < lo, 0.5, 1.0)), index=disp.index).where(lo.notna(), 1.0)
m_disp_c = (1 + 0.5 * z_exp(disp)).clip(0.5, 1.5).fillna(1.0)
vol = sp_t.rolling(6, min_periods=6).std(); lo, hi = terc(vol)
m_vol_b = pd.Series(np.where(vol > hi, 0.5, 1.0), index=vol.index).where(hi.notna(), 1.0)
m_vol_c = (1 - 0.5 * z_exp(vol)).clip(0.5, 1.5).fillna(1.0)
FR = pickle.load(open(S + 'fac/data/all.pkl', 'rb'))['FR']
def ser(x):
    x = x.copy(); ix = x.index; ix = ix.to_timestamp() if isinstance(ix, pd.PeriodIndex) else pd.to_datetime(ix); x.index = ix.to_period('M'); return x.astype(float)
slope = ser(FR['GS10']) - ser(FR['TB3MS']); zs = z_exp(slope, 60)
zs = zs[~zs.index.duplicated()].reindex(mask.index.to_period('M')); zs.index = mask.index
m_yc_b = pd.Series(np.where(zs < -1, 1.5, 1.0), index=mask.index)
m_yc_c = (1 - 0.25 * zs).clip(0.5, 1.5).fillna(1.0)
m_earn = pd.Series(np.where(mask.index.month.isin([2, 5, 8, 11]), 1.5, 1.0), index=mask.index)
secs = F['ind'].dropna()
sic = pd.DataFrame({g: rank_ic(SP['score'][list(c)].where(mask[list(c)]), y1[list(c)]) for g, c in secs.groupby(secs).groups.items()})
sic36 = sic.shift(1).rolling(36, min_periods=12).mean()
def sector_m(binary):
    def f(t, w, b):
        v = sic36.loc[t] if t in sic36.index else pd.Series(dtype=float)
        mult = (v > 0).astype(float) if binary else (2 * v.rank(pct=True)).clip(0, 2)
        allx = w.index.union(b.index); sec = F['ind'].reindex(allx).fillna('NA')
        mm_ = sec.map(mult).fillna(1.0); ww = b.reindex(allx).fillna(0) + mm_ * (w.reindex(allx).fillna(0) - b.reindex(allx).fillna(0))
        return ww / ww.sum()
    return f
COND_TIME = {'disp_b': m_disp_b, 'disp_c': m_disp_c, 'vol_b': m_vol_b, 'vol_c': m_vol_c, 'yc_b': m_yc_b, 'yc_c': m_yc_c, 'earn_c': m_earn}

# ---------------------------------------------------------------- configuration list (PREREG order)
cfgs = []
for k, sn, ac in itertools.product([0.5, 1, 2], [False, True], [0.01, 0.02]):
    cfgs.append(('A', f'tilt k={k} sn={int(sn)} acap={ac}', dict(mode='tilt', k=k, sn=sn, acap=ac, reb='q')))
for te, sn in itertools.product([0.02, 0.03, 0.04], [False, True]):
    cfgs.append(('A', f'te budget {te} sn={int(sn)}', dict(mode='tilt', k=1, sn=sn, reb='q', te=te)))
for sn in (False, True):
    cfgs.append(('A', f'130/30 sn={int(sn)}', dict(T3, mode='130_30', sn=sn)))
SB = [('raw ranks', dict(neut='raw')), ('orth size/value/mom', dict(orth=True)), ('ic weights ivar', dict(wmode='ivar')), ('ic weights mean', dict(wmode='icw'))]
SB += [(f'drop {c}', dict(names=[x for x in RULES if x != c])) for c in RULES]
SB += [(f'add {f}', dict(add=[f])) for f in ('roa', 'earn_mom', 'rev_1', 'lowvol')] + [('add all4', dict(add=['roa', 'earn_mom', 'rev_1', 'lowvol']))]
for nm, kw in SB:
    cfgs.append(('B', nm, dict(T3, sig=kw)))
for k in ('disp_b', 'disp_c', 'vol_b', 'vol_c', 'yc_b', 'yc_c'):
    cfgs.append(('C', f'cond {k}', dict(T3, cond=k)))
cfgs.append(('C', 'cond earnings-season rebalance (Feb/May/Aug/Nov)', dict(T3, reb='e')))
cfgs.append(('C', 'cond earnings month x1.5 (monthly)', dict(T3, reb='m', cond='earn_c')))
cfgs.append(('C', 'cond sector IC>0 binary', dict(T3, sector='b')))
cfgs.append(('C', 'cond sector IC rank continuous', dict(T3, sector='c')))
cfgs += [('D', 'active vol scale 3% lb=6', dict(T3, avs=6)), ('D', 'active vol scale 3% lb=12', dict(T3, avs=12)),
         ('D', 'active drawdown de-risk', dict(T3, add_dd=True)), ('D', 'correlation filter on active', dict(T3, corrf=True))]
for b_, r_ in itertools.product([0.1, 0.2, 0.3, 0.4], ['m', 'q', 's']):
    cfgs.append(('E', f'buffer {b_} reb={r_}', dict(T3, buf=b_, reb=r_)))
cfgs += [('E', 'cost-aware (gain>cost)', dict(T3, gaincost=True)), ('E', 'tax-aware hold', dict(T3, taxaware=True)), ('E', 'loss harvesting', dict(T3, harvest=True))]
cfgs += [('F', f'{m_} {u_}', dict(T3, ml=m_, mlb=u_)) for m_ in ('ridge', 'gbm') for u_ in ('alone', 'blend')]
assert len(cfgs) == 71, len(cfgs)


# ---------------------------------------------------------------- cross-universe ML scores (train on Russell ex-S&P analogs, apply to S&P)
def ml_cross():
    import lightgbm as lgb
    from sklearn.linear_model import Ridge
    P = pickle.load(open(S + 'P_jb.pkl', 'rb'))
    u = pd.read_parquet(S + 'sc2/features.parquet', columns=['m', 'cik', 'accr', 'shares', 'shares12', 'buyback', 'mcap', 'gpa', 'mom12_1', 'roa', 'rev1', 'vol3', 'ins3', 'nbuy', 'bm', 'ag', 'ep', 'fscore'])
    u['date'] = u['m'].dt.to_timestamp('M') if hasattr(u['m'], 'dt') else pd.PeriodIndex(u['m'], freq='M').to_timestamp('M')
    cl = {int(v['cik']): k for k, v in P['cmap'].items() if v.get('cik')}
    u['lab'] = u['cik'].map(lambda c: cl.get(int(c)) if pd.notna(c) else None)
    u = u.dropna(subset=['lab']).drop_duplicates(['date', 'lab'])
    raw = {'accruals': -u['accr'], 'issuance': -np.log(u['shares'] / u['shares12']), 'sh_yield': u['buyback'].replace([np.inf, -np.inf], np.nan) / u['mcap'],
           'gpa': u['gpa'], 'mom_12_1': u['mom12_1'], 'roa': u['roa'], 'rev_1': -u['rev1'], 'lowvol': -u['vol3'], 'insider': (u['nbuy'] >= 2).astype(float),
           'bm': u['bm'], 'asset_growth': -u['ag'], 'ep': u['ep'], 'fscore': u['fscore']}
    me_ = pd.DatetimeIndex(sorted(u['date'].unique()))
    Xs = {}
    for k, v in raw.items():
        p = pd.DataFrame({'date': u['date'], 'lab': u['lab'], 'v': v}).pivot(index='date', columns='lab', values='v')
        p.index = p.index.to_period('M'); p = p.reindex(mask.index.to_period('M')); p.index = mask.index
        Xs[k] = I.ind_rank(p.reindex(columns=mask.columns), F['ind'], mask)
    Xs['size'] = mc.where(mask).rank(axis=1, pct=True) - 0.5
    XU = dict(V5.comps('U2', 'rank', 'ind', list(V5.U2RAW)))
    um = pickle.load(open(O + 'u_mcap_repaired.pkl', 'rb')).reindex(index=c3['mask'].index, columns=c3['mask'].columns)
    XU['size'] = um.where(c3['mask']).rank(axis=1, pct=True) - 0.5
    feats = sorted(Xs)
    yU = c3['y1'].rank(axis=1, pct=True) - 0.5
    DU = C._long(XU, c3['mask'], feats, yU); DS = C._long(Xs, mask, feats)
    res = {}
    for m_ in ('ridge', 'gbm'):
        arr = np.full(mask.shape, np.nan); pos = {d: i for i, d in enumerate(mask.index)}
        for yr in range(2012, 2027):
            t0 = pd.Timestamp(f'{yr}-01-01'); cut = t0 - pd.offsets.MonthEnd(13)
            tr = DU[(DU['date'] <= cut) & DU['y'].notna()]; te = DS[(DS['date'] >= t0) & (DS['date'] < pd.Timestamp(f'{yr + 1}-01-01'))]
            if len(tr) < 5000 or te.empty:
                continue
            if m_ == 'ridge':
                p = Ridge(alpha=10).fit(tr[feats].fillna(0).values, tr['y'].values).predict(te[feats].fillna(0).values)
            else:
                prm = dict(C.V4_PARAMS, learning_rate=0.02, max_depth=3, num_leaves=6, min_data_in_leaf=1000, lambda_l2=10, feature_fraction=0.6, verbose=-1)
                p = lgb.train(prm, lgb.Dataset(tr[feats], tr['y']), num_boost_round=500).predict(te[feats])
            arr[[pos[d] for d in te['date']], te['col'].values] = p
        res[m_] = pd.DataFrame(arr, index=mask.index, columns=mask.columns).where(mask)
    return res


def prepare(blk, cfg):
    c = dict(cfg)
    if 'sig' in c:
        kw = dict(c.pop('sig')); add = kw.pop('add', None)
        extra = V5.comps('S1', 'rank', 'ind', add) if add else None
        c['score'] = V5.blend_c(V5.signal('S1', extra=extra, **kw))
    if 'cond' in c:
        c['m'] = COND_TIME[c.pop('cond')]
    if 'sector' in c:
        c['m'] = sector_m(c.pop('sector') == 'b')
    if c.get('te'):
        base = run(SP, mask.loc['2010-07':'2026-10'].index, dict(mode='tilt', k=1, sn=c['sn'], reb='q'))
        te_hat = (base['net'] - base['bench']).rolling(24, min_periods=12).std().shift(1) * np.sqrt(12)
        c['m'] = (c.pop('te') / te_hat).clip(0.25, 3).fillna(1.0)
    if c.get('avs') or c.get('add_dd') or c.get('corrf'):
        base = run(SP, mask.loc['2010-07':'2026-10'].index, T3); a = base['net'] - base['bench']
        if c.get('avs'):
            c['m'] = (0.03 / (a.rolling(c['avs'], min_periods=3).std() * np.sqrt(12))).clip(0, 2).shift(1).fillna(1.0)
        elif c.get('add_dd'):
            w = (1 + a).cumprod(); dd = w / w.cummax() - 1; on = 1.0; mv = []
            for v in dd.values:
                mv.append(on); on = 0.5 if v < -0.05 else (1.0 if v > -0.02 else on)
            c['m'] = pd.Series(mv, index=a.index)
        else:
            c['m'] = c1['exp_corr']
    if c.get('gaincost'):
        c['expret'] = V5.expret(SP, SP['score'], mask.loc['2010-07':'2026-10'].index)
    if c.get('ml'):
        sc = MLX[c.pop('ml')]; mode = c.pop('mlb')
        c['score'] = sc.rank(axis=1, pct=True).where(sc.notna(), SP['score'].rank(axis=1, pct=True)) if mode == 'alone' else C.blend(SP['score'].rank(axis=1, pct=True), sc)
    return c


base = evalcfg(T3); base10 = evalcfg(T3, 10)
v4ew = {e: metrics(run(SP, mm, dict(mode='list', q=0.2, buf=0.0, reb='m', ew=True)), SP) for e, mm in ERAS.items()}
TARG = ['ic', 'buy_sell', 'sharpe', 'cagr', 'maxdd', 'active', 'aftertax_cagr']
rows, store, cand_by_batch = [], {}, {}
MLX = None
BATCHES = [('A',), ('B',), ('C', 'D'), ('E', 'F')]
no_new = 0
for bt in BATCHES:
    if no_new >= 3:
        break
    if 'F' in bt:
        MLX = ml_cross()
    newc = 0
    for i, (blk, name, cfg) in enumerate(cfgs):
        if blk not in bt:
            continue
        r = evalcfg(prepare(blk, cfg)); store[i] = r
        d = {e: {k: (r[e][k] - base[e][k]) if r[e][k] is not None and base[e][k] is not None else np.nan for k in TARG} for e in ERAS}
        imp = [k for k in TARG if d['S1'][k] > 1e-9 and k not in ('aftertax_cagr',)]
        stable = [k for k in imp if d['C'][k] > 1e-9]
        ok = bool(stable) and d['S1']['sharpe'] >= -1e-9 and d['S1']['maxdd'] >= -0.03
        tier = 'PAPER-TRACK CANDIDATE' if ok else ('WATCHLIST' if imp and d['S1']['sharpe'] >= -1e-9 and d['S1']['maxdd'] >= -0.03 else 'NO IMPROVEMENT')
        newc += tier == 'PAPER-TRACK CANDIDATE'
        for e in ERAS:
            rows.append({'id': i, 'batch': '+'.join(bt), 'block': blk, 'config': name, 'era': e, **{k: r[e][k] for k in TARG + ['te', 'ir', 'calmar', 'turnover', 'vs_sp']},
                         **{f'd_{k}': d[e][k] for k in TARG}, 'improved_S1': ','.join(imp), 'stable_targets': ','.join(stable), 'tier': tier})
    cand_by_batch['+'.join(bt)] = newc; no_new = no_new + 1 if newc == 0 else 0
    print('batch', bt, 'candidates', newc, flush=True)
T = pd.DataFrame(rows)

# ---------------------------------------------------------------- placebo (S1): persistent-noise score inside random A/D/E construction
rng = np.random.default_rng(5); pl = []; pool = [c for c in cfgs if c[0] in ('A', 'D', 'E') and not c[2].get('gaincost')]
for j in range(200):
    z = np.zeros(mask.shape); e_ = rng.standard_normal(mask.shape)
    for t in range(1, len(z)):
        z[t] = 0.95 * z[t - 1] + np.sqrt(1 - 0.95 ** 2) * e_[t]
    nz = I.ind_rank(pd.DataFrame(z, index=mask.index, columns=mask.columns), F['ind'], mask)
    blk, name, cfg = pool[rng.integers(len(pool))]
    c = prepare(blk, cfg); c['score'] = nz
    D = run(SP, M1, c); mt = metrics(D, SP)
    pl.append({'d_active': mt['active'] - base['S1']['active'], 'd_sharpe': mt['sharpe'] - base['S1']['sharpe'], 'd_cagr': mt['cagr'] - base['S1']['cagr']})
PL = pd.DataFrame(pl); PL.to_csv(O + 'v5eng_placebo.csv', index=False)

# ---------------------------------------------------------------- percentiles, DSR (cumulative N), PBO, plateau, top-3 CIs
n_trials = N_PRIOR + len(store) + 200
s1 = T[T.era == 'S1'].set_index('id')
s1['placebo_pct_active'] = [float((PL['d_active'] < v).mean()) for v in s1['d_active']]
s1['placebo_pct_sharpe'] = [float((PL['d_sharpe'] < v).mean()) for v in s1['d_sharpe']]
srs = [store[i]['S1']['_act'].mean() / store[i]['S1']['_act'].std() for i in store]
vsr = float(np.nanvar(srs))
s1['dsr_active'] = [dsr(store[i]['S1']['_act'], n_trials, vsr) for i in s1.index]
Mx = pd.DataFrame({i: store[i]['S1']['_net'] for i in store}); PBO = pbo(Mx) if Mx.shape[1] > 4 else np.nan
def neighbours(i):
    blk, name, cfg = cfgs[i]
    if blk == 'E' and name.startswith('buffer'):
        b_, r_ = cfg['buf'], cfg['reb']; out = []
        for j, (bk, nm, cf) in enumerate(cfgs):
            if bk == 'E' and nm.startswith('buffer') and j != i and ((cf['reb'] == r_ and abs(cf['buf'] - b_) < 0.11) or (cf['buf'] == b_ and {cf['reb'], r_} in ({'m', 'q'}, {'q', 's'}))):
                out.append(j)
        return out
    if blk == 'A' and name.startswith('tilt'):
        return [j for j, (bk, nm, cf) in enumerate(cfgs) if bk == 'A' and nm.startswith('tilt') and j != i and cf['sn'] == cfg['sn'] and
                ((cf['acap'] == cfg['acap'] and abs(np.log2(cf['k'] / cfg['k'])) <= 1.01) or (cf['k'] == cfg['k']))]
    if blk == 'A' and name.startswith('te'):
        return [j for j, (bk, nm, cf) in enumerate(cfgs) if bk == 'A' and nm.startswith('te') and j != i and cf['sn'] == cfg['sn'] and abs(cf['te'] - cfg['te']) < 0.011]
    return []
def plateau(i):
    tg = [k for k in s1.loc[i, 'stable_targets'].split(',') if k]
    nb = [j for j in neighbours(i) if j in s1.index]
    if not tg or not nb:
        return None
    return all(all(s1.loc[j, f'd_{k}'] >= 0.5 * s1.loc[i, f'd_{k}'] for k in tg) for j in nb)
s1['plateau'] = [plateau(i) for i in s1.index]
cands = s1[s1.tier == 'PAPER-TRACK CANDIDATE'].copy()
cands['score_rank'] = cands['d_active'].rank(ascending=False) + cands['d_sharpe'].rank(ascending=False)
top = cands.sort_values('score_rank').index[:3].tolist() if len(cands) else s1.sort_values('d_sharpe', ascending=False).index[:3].tolist()
ci = []
for i in top:
    for e in ERAS:
        a, b = store[i][e], base[e]
        rec = {'id': i, 'config': cfgs[i][1], 'era': e + (' (contaminated)' if e == 'C' else ' (contaminated-selection)')}
        for lab, fn, x, y in (('active', f_mean, a['_act'], b['_act']), ('sharpe', f_sharpe, a['_net'], b['_net']), ('maxdd', f_mdd, a['_net'], b['_net'])):
            pt_, lo_, hi_, p_ = paired_ci(x, y.reindex(x.index), fn); rec[f'd_{lab}_vsT3'] = f'{pt_:+.3f} [{lo_:+.3f},{hi_:+.3f}]'
        r10 = evalcfg(prepare(cfgs[i][0], cfgs[i][2]), 10)[e]
        rec |= {k: a[k] for k in ('active', 'ir', 'te', 'sharpe', 'maxdd', 'calmar', 'buy_sell', 'turnover', 'cagr', 'aftertax_cagr', 'vs_sp')}
        rec |= {'T3_' + k: b[k] for k in ('active', 'sharpe', 'maxdd', 'cagr', 'aftertax_cagr')} | {'v4ew_cagr': v4ew[e]['cagr'], 'v4ew_sharpe': v4ew[e]['sharpe'], 'v4ew_maxdd': v4ew[e]['maxdd'],
                                                                                                     'active_10bp': r10['active'], 'sharpe_10bp': r10['sharpe']}
        ci.append(rec)
TOP = pd.DataFrame(ci)
# conditioning diagnostics: interaction of monthly IC and T3 active return with each condition (S1+C pooled)
icm = rank_ic(SP['score'].where(mask), y1); a_all = run(SP, mask.loc['2010-07':'2026-10'].index, dict(T3, reb='m'))
act_m = a_all['net'] - a_all['bench']
cd = {}
for k, sr in (('dispersion', z_exp(disp)), ('market_vol', z_exp(vol)), ('yield_slope', zs), ('earnings_month', pd.Series(mask.index.month.isin([2, 5, 8, 11]).astype(float), index=mask.index))):
    for lab, yv in (('ic', icm), ('active', act_m)):
        dd_ = pd.concat([yv, sr], axis=1).dropna().loc['2010-07':'2026-10']
        if len(dd_) > 30:
            r_ = sm_ols = np.polyfit(dd_.iloc[:, 1], dd_.iloc[:, 0], 1)
            res_ = dd_.iloc[:, 0] - np.polyval(r_, dd_.iloc[:, 1]); se = res_.std() / (dd_.iloc[:, 1].std() * np.sqrt(len(dd_)))
            cd[f'{k}|{lab}'] = {'slope': float(r_[0]), 't': float(r_[0] / se), 'n': len(dd_)}
act_cond = {k: float((v.reindex(mask.loc['2010-07':'2026-10'].index) != 1.0).mean()) for k, v in COND_TIME.items()}
summ = {'n_configs': len(store), 'cumulative_trials': n_trials, 'candidates_by_batch': cand_by_batch, 'stopped_early': no_new >= 3 and len(store) < 71,
        'pbo': PBO, 'placebo_q95': PL.quantile(0.95).to_dict(), 'base_T3': {e: {k: base[e][k] for k in TARG + ['te', 'ir', 'calmar', 'turnover', 'vs_sp']} for e in ERAS},
        'base_T3_10bp': {e: {k: base10[e][k] for k in ('active', 'sharpe')} for e in ERAS}, 'v4_ew': v4ew, 'cond_interactions': cd, 'pct_time_active': act_cond,
        'funnel': {'configurations': len(store), 'placebo_95': int((s1['placebo_pct_active'] >= 0.95).sum() + 0), 'paper_track': int((s1.tier == 'PAPER-TRACK CANDIDATE').sum()),
                   'paper_track_and_plateau_ok_or_na': int(((s1.tier == 'PAPER-TRACK CANDIDATE') & (s1['plateau'] != False)).sum()),
                   'watchlist': int((s1.tier == 'WATCHLIST').sum())}, 'top': top}
T.round(5).to_csv(RD + 'trials.csv', index=False); s1.drop(columns=[c for c in s1.columns if c.startswith('_')], errors='ignore').round(4).to_csv(RD + 'results/s1_with_controls.csv')
TOP.round(4).to_csv(RD + 'results/top3.csv', index=False)
json.dump(summ, open(RD + 'results/search_summary.json', 'w'), indent=1, default=float)
print(json.dumps({k: summ[k] for k in ('n_configs', 'cumulative_trials', 'candidates_by_batch', 'pbo', 'placebo_q95', 'funnel', 'top', 'pct_time_active')}, default=float))
print(s1[['block', 'config', 'tier', 'd_active', 'd_sharpe', 'd_maxdd', 'd_ic', 'd_buy_sell', 'placebo_pct_active', 'plateau']].sort_values('d_sharpe', ascending=False).head(25).round(4).to_string())
print(TOP.to_string(index=False))
