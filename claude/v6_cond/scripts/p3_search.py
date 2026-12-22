"""Phase 3 portfolio search on the unified grid (E1/E2/E3): A strategies, B momentum-aware, C macro scaling, D events,
E sector-tilt layers on T3, G combinations, H loss harvesting. Tiers per PREREG; ledger rows -> trials.csv."""
import json, pickle, numpy as np, pandas as pd
from v6lib import *
from v5eng import run, metrics
from v5lib import paired_ci, f_mean, f_sharpe, f_mdd, dsr
ctx = build(); me = ctx['me']; mask = ctx['mask']; ind = ctx['ind']; cols = mask.columns
T3 = dict(mode='list', q=0.2, buf=0.2, reb='q')
A3 = pickle.load(open(O6 + 'p3a.pkl', 'rb'))
L = pickle.load(open(H + 'study/long_panel_1995.pkl', 'rb'))
mpx = L['adj'].groupby(L['adj'].index.to_period('M')).last(); mpx.index = mpx.index.to_timestamp('M'); mpx = mpx.reindex(me.to_period('M').to_timestamp('M')); mpx.index = me
mom_raw = (mpx.shift(1) / mpx.shift(12) - 1).where(mask); mom_pct = mom_raw.rank(axis=1, pct=True); mom_c = mom_pct - 0.5
Rm = ctx['fw1'].shift(1)                                            # realised month-t returns (known at t)
mc = ctx['mcap']
# ---------------- B helpers
def mom_floor(X):
    def f(t, w, b):
        allx = w.index.union(b.index); mcen = mom_c.loc[t].reindex(allx).fillna(0)
        ww, bb = w.reindex(allx).fillna(0), b.reindex(allx).fillna(0)
        def expo(c):
            v = ww * (1 + c * mcen).clip(lower=0); v = v / v.sum(); return float(((v - bb) * mcen).sum()), v
        e0, v0 = expo(0.0)
        if e0 >= X:
            return w
        lo, hi = 0.0, 8.0
        for _ in range(25):
            mid = (lo + hi) / 2; e, _ = expo(mid)
            lo, hi = (mid, hi) if e < X else (lo, mid)
        return expo(hi)[1][lambda s: s > 0]
    return f
def r12(x):
    return (1 + x).rolling(12, min_periods=12).apply(np.prod, raw=True) - 1
bw = mc.where(mask); bw = bw.div(bw.sum(axis=1), axis=0)
idx_ret = (bw.shift(1) * Rm).sum(axis=1); idx12 = r12(idx_ret)
top10 = mc.where(mask).rank(axis=1, ascending=False) <= 10; top50 = mc.where(mask).rank(axis=1, ascending=False) <= 50
mega12 = mom_raw.where(top10).mean(axis=1) - idx12                 # 12-1 return of the 10 largest names vs cap index
disp50 = mom_raw.where(top50).std(axis=1)
gate_trend = mega12 > mega12.expanding(36).quantile(0.75); gate_disp = disp50 > disp50.expanding(36).quantile(0.75)
def gate(g, scale):
    return pd.Series(np.where(g, scale, 1.0), index=me)
def mega_protect(X):
    def f(t, w, b):
        allx = w.index.union(b.index); ww = w.reindex(allx).fillna(0); bb = b.reindex(allx).fillna(0)
        prot = top50.loc[t].reindex(allx).fillna(False) & (mom_pct.loc[t].reindex(allx) > X / 100).fillna(False)
        floor = bb.where(prot, 0); lift = (floor - ww).clip(lower=0)
        if lift.sum() == 0:
            return w
        rest = ww.where(~prot, 0); ww = ww + lift - rest / rest.sum() * lift.sum() if rest.sum() > 0 else ww + lift
        ww = ww.clip(lower=0); return (ww / ww.sum())[lambda s: s > 0]
    return f
# ---------------- C macro score
M = pd.read_pickle(O6 + 'macro.pkl'); Mp = M.copy(); Mp.index = Mp.index.to_period('M')
def st(c):
    x = Mp[c].reindex(me.to_period('M')); x.index = me; return x
def zx(x):
    return (x - x.expanding(36).mean()) / x.expanding(36).std()
zc = pd.concat([zx(st('term')), -zx(st('credit')), -zx(st('vol')), -zx(st('NFCI'))], axis=1).mean(axis=1)
m_macro = (1 + 0.5 * zc).clip(0.5, 1.5).fillna(1.0)
# ---------------- D events
OP = pickle.load(open(O6 + 'osap_panels.pkl', 'rb')); sue = OP['EarningsSurprise'].reindex(index=me, columns=cols)
pr = pd.read_parquet(O6 + 'osap/Predictors.parquet', columns=['permno', 'yyyymm', 'ShareRepurchase']); link = json.load(open(O6 + 'permno_link.json'))
pr = pr[pr['permno'].isin(set(link.values()))].dropna(); inv = {}
for t_, p_ in link.items():
    inv.setdefault(p_, []).append(t_)
rows_ = [(t_, pd.Period(str(int(y)), 'M') if False else pd.Period(f'{int(y) // 100}-{int(y) % 100:02d}', 'M'), v) for p_, y, v in pr.itertuples(index=False) for t_ in inv[p_]]
buyb = pd.DataFrame(rows_, columns=['t', 'm', 'v']).drop_duplicates(['t', 'm']).pivot(index='m', columns='t', values='v').reindex(me.to_period('M')).reindex(columns=cols); buyb.index = me
INS = pickle.load(open(S + 'ins_sig.pkl', 'rb'))
cb = INS['cluster_buy'].reindex(index=me, columns=cols); nb = INS['net_buyers'].reindex(index=me, columns=cols)
def tilt_by(panel, fn):
    def f(t, w, b):
        x = panel.loc[t].reindex(w.index) if t in panel.index else pd.Series(np.nan, index=w.index)
        ww = (w * fn(x)).clip(lower=0); return (ww / ww.sum())[lambda s: s > 0] if ww.sum() > 0 else w
    return f
pead = tilt_by(sue, lambda x: 1 + 0.5 * np.sign(x.fillna(0)))
sue_ex = tilt_by(sue, lambda x: np.where(x.fillna(0) < -1, 0.0, 1.0))
ins_buy = tilt_by(cb, lambda x: np.where(x.fillna(0) > 0, 1.5, 1.0))
ins_sell = tilt_by(nb, lambda x: np.where(x.fillna(0) <= -3, 0.5, 1.0))
bbk = tilt_by(buyb, lambda x: np.where(x.fillna(0) > 0, 1.25, 1.0))
# ---------------- E tilt layers (KF49 signals mapped to stocks)
KS = pickle.load(open(O6 + 'kf_signals.pkl', 'rb')); K49 = pickle.load(open(O6 + 'kf49.pkl', 'rb')); t2kf = K49['t2kf']
def kf_tilt(sig):
    T_ = KS['tilt'][sig]; Tp = T_.copy(); Tp.index = Tp.index.to_period('M')
    def f(t, w, b):
        p = t.to_period('M')
        if p not in Tp.index:
            return w
        row = Tp.loc[p]; s = pd.Series([row.get(t2kf.get(c), 0.0) if t2kf.get(c) in row.index else 0.0 for c in w.index], index=w.index).fillna(0)
        ww = w * (1 + 0.25 * s); return ww / ww.sum()
    return f
def compose(*fs):
    def f(t, w, b):
        for g in fs:
            w = g(t, w, b) if callable(g) else _scale(g, t, w, b)
        return w
    return f
def _scale(ser, t, w, b):
    mv = float(ser.get(t, 1.0)); allx = w.index.union(b.index)
    ww = (b.reindex(allx).fillna(0) + mv * (w.reindex(allx).fillna(0) - b.reindex(allx).fillna(0))).clip(lower=0)
    return (ww / ww.sum())[lambda s: s > 0]
# ---------------- configuration list (PREREG order)
CF = []
for nm, sc in A3['SC'].items():
    CF.append(('A', nm, dict(T3, score=sc), 'conditional ratio pay-offs by sector/state (shrunk)'))
for X in (0.0, -0.1, -0.2):
    CF.append(('B', f'B momentum exposure floor {X}', dict(T3, m=mom_floor(X)), 'remove unrewarded anti-momentum bet'))
for gname, g in (('trend', gate_trend), ('dispersion', gate_disp)):
    for sc_ in (0.5, 0.0):
        CF.append(('B', f'B mega-cap regime gate [{gname}] x{sc_}', dict(T3, m=gate(g, sc_)), 'shrink active bet in narrow mega-cap rallies'))
for X in (70, 80, 90):
    CF.append(('B', f'B no mega-cap underweight above mom pct {X}', dict(T3, m=mega_protect(X)), 'do not fight mega-cap winners'))
CF.append(('C', 'C macro-state scaling of active bet', dict(T3, m=m_macro), 'mispricing corrects faster in calm, steep-curve regimes'))
CF += [('D', 'D PEAD tilt (OSAP SUE)', dict(T3, m=pead), 'slow reaction to earnings news'), ('D', 'D exclude BUY names with SUE < -1', dict(T3, m=sue_ex), 'avoid negative drift'),
       ('D', 'D insider cluster buy x1.5', dict(T3, m=ins_buy), 'insider information'), ('D', 'D insider net selling x0.5', dict(T3, m=ins_sell), 'insider information'),
       ('D', 'D buyback x1.25', dict(T3, m=bbk), 'repurchase signalling')]
for s_ in ('mom', 'value', 'yc_cond', 'infl_cond'):
    CF.append(('E', f'E T3 sector tilt [{s_}]', dict(T3, m=kf_tilt(s_)), 'industry pay-offs as sector layer'))
def evalcfg(cfg, bp=3.0, eras=('E1', 'E2', 'E3')):
    out = {}
    for e in eras:
        mm = months(ctx, e); D = run(ctx, mm, cfg, bp=bp); sc = cfg.get('score', ctx['score'])
        ic, bs = sigstats(ctx, sc, mm); m = metrics(D, ctx, ic, bs); m['_net'] = D['net']; m['_act'] = D['net'] - D['bench']; m['_D'] = D
        out[e] = m
    return out
TG = ['ic', 'buy_sell', 'sharpe', 'cagr', 'maxdd', 'active']
base = evalcfg(T3); v5a = evalcfg(dict(T3, score=ctx['score_v5a'])); v4ew = evalcfg(dict(mode='list', q=0.2, buf=0.0, reb='m', ew=True))
def tier(r, ref=base):
    d = {e: {k: r[e][k] - ref[e][k] for k in TG} for e in r}
    stable = [k for k in TG if sum(d[e][k] > 1e-9 for e in d) >= 2 and np.mean([d[e][k] for e in d]) > 0]
    harm = np.mean([d[e]['sharpe'] for e in d]) < -1e-9 or min(d[e]['maxdd'] for e in d) < -0.03
    any_imp = [k for k in TG if any(d[e][k] > 1e-9 for e in d)]
    t = 'PAPER-TRACK CANDIDATE' if stable and not harm else ('WATCHLIST' if any_imp and not harm else 'NO IMPROVEMENT')
    return t, d, stable
rows, store, tiers = [], {}, {}
BATCH = [('A',), ('B', 'C'), ('D',), ('E',)]; no_new = 0; cand_by = {}
for bt in BATCH:
    if no_new >= 3:
        break
    n_new = 0
    for i, (blk, nm, cfg, mech) in enumerate(CF):
        if blk not in bt:
            continue
        r = evalcfg(cfg); t, d, stable = tier(r); store[i] = r; tiers[i] = t; n_new += t == 'PAPER-TRACK CANDIDATE'
        for e in r:
            rows.append({'id': i, 'batch': '+'.join(bt), 'block': blk, 'config': nm, 'mechanism': mech, 'era': e,
                         **{k: r[e][k] for k in TG + ['te', 'ir', 'calmar', 'turnover', 'aftertax_cagr', 'vs_sp']}, **{f'd_{k}': d[e][k] for k in TG},
                         'stable_targets': ','.join(stable), 'tier': t})
    cand_by['+'.join(bt)] = n_new; no_new = no_new + 1 if n_new == 0 else 0; print('batch', bt, n_new, flush=True)
# ---------------- G combinations and H
TR = pd.DataFrame(rows)
def best_of(blks):
    s = TR[(TR.block.isin(blks)) & (TR.tier == 'PAPER-TRACK CANDIDATE')].groupby('id')['d_sharpe'].mean()
    return int(s.idxmax()) if len(s) else None
picks = {b: best_of([b]) for b in ('A', 'B', 'D', 'E')}
picks = {b: i for b, i in picks.items() if i is not None}
def merge(base_cfg, extra):
    c = dict(base_cfg); fs = [c.pop('m')] if 'm' in c else []
    for e in extra:
        cf = CF[e][2]
        if 'score' in cf and CF[e][0] == 'A':
            c['score'] = (0.5 * cf['score'].rank(axis=1, pct=True) + 0.5 * c['score'].rank(axis=1, pct=True)).where(mask)
        if 'm' in cf:
            fs.append(cf['m'])
    if fs:
        c['m'] = compose(*fs)
    return c
V5A = dict(T3, score=ctx['score_v5a'])
GCF = [(f'G v5-A + {CF[i][1]}', merge(V5A, [i])) for b, i in picks.items()]
if len(picks) >= 2:
    GCF.append(('G v5-A + all picked layers', merge(V5A, list(picks.values()))))
    GCF.append(('G v5-A + all picked layers + loss harvesting', dict(merge(V5A, list(picks.values())), harvest=True)))
GCF += [('H T3 + loss harvesting', dict(T3, harvest=True)), ('H v5-A + loss harvesting', dict(V5A, harvest=True))]
gres = {}
for nm, cfg in GCF:
    i = len(CF) + len(gres); r = evalcfg(cfg); t, d, stable = tier(r); store[i] = r; tiers[i] = t; gres[nm] = i
    for e in r:
        rows.append({'id': i, 'batch': 'G+H', 'block': nm[0], 'config': nm, 'mechanism': 'combination / tax', 'era': e,
                     **{k: r[e][k] for k in TG + ['te', 'ir', 'calmar', 'turnover', 'aftertax_cagr', 'vs_sp']}, **{f'd_{k}': d[e][k] for k in TG},
                     'stable_targets': ','.join(stable), 'tier': t})
TR = pd.DataFrame(rows)
# redundancy: correlation of active returns (E2+E3) among picked layers
act = pd.DataFrame({CF[i][1]: pd.concat([store[i][e]['_act'] for e in ('E1', 'E2', 'E3')]) for i in picks.values()})
red = act.corr().round(2).to_dict() if act.shape[1] > 1 else {}
pickle.dump({'store': {i: {e: {k: v for k, v in store[i][e].items() if k in ('_net', '_act')} for e in store[i]} for i in store},
             'base': {e: {'_net': base[e]['_net'], '_act': base[e]['_act']} for e in base}, 'v5a': {e: {'_net': v5a[e]['_net'], '_act': v5a[e]['_act']} for e in v5a},
             'v4ew': {e: {'_net': v4ew[e]['_net']} for e in v4ew}, 'CFnames': [c[1] for c in CF] + [g[0] for g in GCF]}, open(O6 + 'p3_store.pkl', 'wb'))
TR.round(5).to_csv('/home/user/macro-compass/claude/v6_cond/trials.csv', index=False)
summ = {'n_portfolio_configs': len(store), 'candidates_by_batch': cand_by, 'picks': {b: CF[i][1] for b, i in picks.items()}, 'redundancy_corr': red,
        'base': {e: {k: base[e][k] for k in TG + ['te', 'ir', 'calmar', 'turnover', 'aftertax_cagr', 'vs_sp']} for e in base},
        'v5a': {e: {k: v5a[e][k] for k in TG + ['te', 'ir', 'calmar', 'turnover', 'aftertax_cagr', 'vs_sp']} for e in v5a},
        'v4ew': {e: {k: v4ew[e][k] for k in TG + ['calmar', 'turnover', 'aftertax_cagr', 'vs_sp']} for e in v4ew}}
json.dump(summ, open(RD + 'p3_summary.json', 'w'), indent=1, default=float)
s1 = TR.groupby(['id', 'config', 'tier'])[['d_sharpe', 'd_active', 'd_maxdd', 'd_ic', 'd_buy_sell']].mean().reset_index().sort_values('d_sharpe', ascending=False)
print(s1.head(25).round(4).to_string(index=False)); print(json.dumps({k: summ[k] for k in ('n_portfolio_configs', 'candidates_by_batch', 'picks')}))
