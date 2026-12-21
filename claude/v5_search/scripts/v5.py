"""v5_search: run the frozen 222-configuration space + 400 placebo configs. Selection = S1 (S&P 2010-07..2015-12), S2 (S&P 1996-2015
price-only), U2 (Russell ex-S&P 2010-07..2024-05). C (2016-01..2026-10) = contaminated, non-selection stability check only."""
import pickle, json, itertools, numpy as np, pandas as pd
from compass.hist import candidate as C
from v5lib import *

ctx = pickle.load(open(O + 'ctx.pkl', 'rb')); c1, c2, c3 = ctx['S1'], ctx['S2'], ctx['U2']
F = pickle.load(open(S + 'F.pkl', 'rb')); d1 = pickle.load(open(O + 's1raw.pkl', 'rb')); v4 = pickle.load(open(S + 'v4_scores.pkl', 'rb'))
R, raw, mask = F['R'], d1['raw'], F['mask']
M1 = mask.loc['2010-07':'2015-12'].index; MC = mask.loc['2016-01':'2026-10'].index
M2 = c2['mask'].loc['1996-01':'2015-12'].index; M3 = c3['mask'].loc['2010-07':'2024-05'].index
ml4 = v4['ml4'].reindex_like(mask)
W3 = c3['W']
# U2 analog components, oriented so higher = better (OSAP signs)
U2RAW = {'accruals': -W3['accr'], 'issuance': -W3['issue'], 'sh_yield': W3['payout'], 'gpa': W3['gpa'], 'mom_12_1': W3['mom12_1'],
         'roa': W3['roa'], 'rev_1': -W3['rev1'], 'lowvol': -W3['vol3'], 'insider': W3['ins_cluster'], 'bm': W3['bm'], 'asset_growth': -W3['ag'],
         'ep': W3['ep'], 'fscore': W3['fscore']}
U2RULES = ['accruals', 'issuance', 'sh_yield', 'gpa', 'mom_12_1']
cacheX = {}


def comps(ctxn, tf, neut, names):
    """component panels under (transform, neutralisation); v4 exact ranks for S1 rank/ind"""
    out = {}
    for c in names:
        k = (ctxn, tf, neut, c)
        if k not in cacheX:
            if ctxn == 'S1':
                cx = c1
                if tf == 'rank' and neut == 'ind':
                    cacheX[k] = R[c]
                elif c in ('cheap_x_capex_cut', 'fcf_x_accrual_gain'):
                    a, b = (('bm', 'capex_growth') if c.startswith('cheap') else ('fcfy', 'd_accruals'))
                    G = groups(cx, neut)
                    prod = group_tf(raw[a], G, mask, 'rank').clip(lower=0) * group_tf(raw[b], G, mask, 'rank')
                    cacheX[k] = tfm(prod, cx, tf, neut)
                else:
                    cacheX[k] = tfm(raw[c], cx, tf, neut)
            elif ctxn == 'U2':
                cacheX[k] = tfm(U2RAW[c], c3, tf, neut)
            else:
                cacheX[k] = tfm(c2['R'][c], c2, tf, 'raw')
        out[c] = cacheX[k]
    return out


def tfm(x, cx, tf, neut):
    G = groups(cx, neut); m = cx['mask']
    x = x.replace([np.inf, -np.inf], np.nan)
    if tf == 'rank':
        return group_tf(x, G, m, 'rank')
    if tf == 'z3':
        return group_tf(x, G, m, 'z').clip(-3, 3)
    return group_tf(winsor(x.where(m)), G, m, 'z')


def signal(ctxn, tf='rank', neut='ind', orth=False, wmode='eq', names=None, extra=None):
    cx = {'S1': c1, 'U2': c3, 'S2': c2}[ctxn]
    names = names or (RULES if ctxn == 'S1' else U2RULES if ctxn == 'U2' else ['mom_12_1'])
    X = comps(ctxn, tf, neut, names)
    if extra is not None:
        X = X | extra
    Wt = None if wmode == 'eq' else ic_weights(X, cx['y1'], wmode)
    s = composite(X, cx['bear'], Wt)
    if orth:
        rr = comps(ctxn, 'rank', 'ind', ['bm', 'roa', 'asset_growth', 'mom_12_1']) if ctxn != 'S2' else {}
        lm = np.log(cx['mcap'].where(cx['mask'])) if cx.get('mcap') is not None else None
        regs = ([lm.sub(lm.mean(axis=1), axis=0)] if lm is not None else []) + list(rr.values())
        s = orthogonalise(s, regs) if regs else s
    return s.rank(axis=1, pct=True)


def blend_c(s):   # contaminated-era version of a modified rules half: v4 blend rule with the frozen walk-forward ML half
    return C.blend(s, ml4)


# ---------------------------------------------------------------- configuration list (frozen order = PREREG section 4)
cfgs = []
for tf, ne, orth, wm in itertools.product(['rank', 'z3', 'p1'], ['ind', 'raw', 'indsize'], [False, True], ['eq', 'ivar', 'icw']):
    cfgs.append(('S', f'grid tf={tf} neut={ne} orth={int(orth)} w={wm}', dict(sig=dict(tf=tf, neut=ne, orth=orth, wmode=wm))))
for c in RULES:
    cfgs.append(('S', f'drop {c}', dict(sig=dict(drop=c))))
for fam in ['roa', 'earn_mom', 'rev_1', 'lowvol', 'insider', 'all']:
    cfgs.append(('S', f'add {fam}', dict(sig=dict(add=fam))))
for mdl, a in [('ridge', 1), ('ridge', 10), ('ridge', 100), ('gbm_reg', None), ('gbm_v4', None)]:
    for h in (1, 3):
        for bl in (False, True):
            cfgs.append(('M', f'{mdl}{"" if a is None else a} h={h} {"blend" if bl else "alone"}', dict(ml=dict(m=mdl, a=a, h=h, blend=bl))))
for wt, q, b, rb in itertools.product(['ew', 'iv', 'rank'], [0.1, 0.2, 0.3], [0, 0.1, 0.2, 0.3, 0.4], ['m', 'q']):
    cfgs.append(('P', f'wt={wt} q={q} buf={b} reb={rb}', dict(pc=dict(wt=wt, q=q, buf=b, reb=rb))))
cfgs.append(('P', 'ew q=0.2 name cap 2xEW', dict(pc=dict(ncap=True))))
cfgs.append(('P', 'ew q=0.2 sector cap 30%', dict(pc=dict(scap=0.30))))
for lb in (3, 6, 12):
    cfgs.append(('R', f'voltarget 15% lb={lb}', dict(rk=('vt', lb))))
for k in ('dd', 'breadth', 'corr', 'credit_c', 'credit_b'):
    cfgs.append(('R', k, dict(rk=(k, 0))))
cfgs += [('C', 'turnover budget 20%', dict(pc=dict(budget=0.2))), ('C', 'turnover budget 10%', dict(pc=dict(budget=0.1))),
         ('C', 'trade only if expected gain > cost', dict(pc=dict(gaincost=True)))]
assert len(cfgs) == 192   # M configs run on S1 and U2 -> 212 logged; +10 X combos = 222


def expret(cx, score, months):
    f = cx['fw1']; rel = f.sub(f.mean(axis=1), axis=0)
    dec = (score.where(cx['mask']).rank(axis=1, pct=True) * 10).clip(upper=9.999).apply(np.floor)
    dm = pd.DataFrame({d: rel.where(dec == d).mean(axis=1) for d in range(10)})
    tab = dm.shift(1).rolling(36, min_periods=12).mean()
    out = pd.DataFrame(np.nan, index=score.index, columns=score.columns)
    for t in months:
        if t in tab.index and tab.loc[t].notna().all():
            out.loc[t] = dec.loc[t].map(tab.loc[t])
    return out


# ---------------------------------------------------------------- ML walk-forward (expanding, annual refit, 12-month purge)
def ml_scores(ctxn, m, a, h):
    import lightgbm as lgb
    from sklearn.linear_model import Ridge
    cx = c1 if ctxn == 'S1' else c3
    if ctxn == 'S1':
        X = C.v4_inputs(F); feats = sorted(X)
    else:
        X = comps('U2', 'rank', 'ind', list(U2RAW)); lm = cx['mcap'].where(cx['mask']).rank(axis=1, pct=True) - 0.5
        X = dict(X) | {'size': lm}; feats = sorted(X)
    bear = cx['bear'].reindex(cx['mask'].index).fillna(False).astype(bool)
    X = {k: (v.mask(bear, axis=0) if k in ('mom_12_1', 'mom_6_1', 'hi52') else v) for k, v in X.items()}
    y = (cx['y1'] if h == 1 else cx['y3']).rank(axis=1, pct=True) - 0.5
    D = C._long(X, cx['mask'], feats, y)
    start = pd.Timestamp('2010-07-31')
    arr = np.full(cx['mask'].shape, np.nan); pos = {d: i for i, d in enumerate(cx['mask'].index)}
    mono = [(1 if f in (RULES if ctxn == 'S1' else U2RULES) and f != 'mom_12_1' else 0) for f in feats]
    for yr in range(2012, cx['mask'].index[-1].year + 1):
        t0 = pd.Timestamp(f'{yr}-01-01'); cut = t0 - pd.offsets.MonthEnd(12 + h)
        tr = D[(D['date'] <= cut) & (D['date'] >= start) & D['y'].notna()]
        te = D[(D['date'] >= t0) & (D['date'] < pd.Timestamp(f'{yr + 1}-01-01'))]
        if len(tr) < 5000 or te.empty:
            continue
        if m == 'ridge':
            mod = Ridge(alpha=a).fit(tr[feats].fillna(0).values, tr['y'].values); p = mod.predict(te[feats].fillna(0).values)
        else:
            prm = dict(C.V4_PARAMS) if m == 'gbm_v4' else dict(C.V4_PARAMS, learning_rate=0.02, max_depth=3, num_leaves=6, min_data_in_leaf=1000,
                                                                lambda_l2=10, feature_fraction=0.6)
            prm |= {'monotone_constraints': mono, 'monotone_constraints_method': 'advanced', 'verbose': -1}
            b = lgb.train(prm, lgb.Dataset(tr[feats], tr['y']), num_boost_round=300 if m == 'gbm_v4' else 500); p = b.predict(te[feats])
        arr[[pos[d] for d in te['date']], te['col'].values] = p
    return pd.DataFrame(arr, index=cx['mask'].index, columns=cx['mask'].columns).where(cx['mask'])


# ---------------------------------------------------------------- build the signals per config and set
base = {'S1': signal('S1'), 'U2': signal('U2'), 'S2': signal('S2')}
assert (base['S1'] - C.rules_score(F).rank(axis=1, pct=True)).abs().max().max() < 1e-9
MLC = {}
FAM1 = {'roa': 'roa', 'earn_mom': 'earn_mom', 'rev_1': 'rev_1', 'lowvol': 'lowvol'}


def sig_for(cfg, ctxn):
    sg = cfg.get('sig')
    if sg is None:
        return base[ctxn]
    if ctxn == 'S2' and 'add' not in sg:
        return None
    if 'drop' in sg:
        names = RULES if ctxn == 'S1' else U2RULES
        if sg['drop'] not in names:
            return None
        return signal(ctxn, names=[c for c in names if c != sg['drop']])
    if 'add' in sg:
        fam = sg['add']
        avail = {'S1': ['roa', 'earn_mom', 'rev_1', 'lowvol'], 'U2': ['roa', 'rev_1', 'lowvol', 'insider'], 'S2': ['rev_1', 'lowvol']}[ctxn]
        fams = avail if fam == 'all' else ([fam] if fam in avail else [])
        if not fams:
            return None
        ex = comps(ctxn, 'rank', 'ind' if ctxn != 'S2' else 'raw', fams)
        return signal(ctxn, extra=ex)
    if ctxn == 'S2':
        return None
    return signal(ctxn, **sg)



if __name__ == '__main__':
    rows, keep = [], {}
    b1 = evaluate(base['S1'], c1, M1, keep=True); b3 = evaluate(base['U2'], c3, M3, keep=True); b2 = evaluate(base['S2'], c2, M2, keep=True)
    bC = evaluate(v4['blend4'].reindex_like(mask), c1, MC, keep=True)
    keep['base'] = {'S1': b1, 'U2': b3, 'S2': b2, 'C': bC}
    for i, (blk, name, cfg) in enumerate(cfgs):
        res = {}
        for ctxn, cx, mm in (('S1', c1, M1), ('U2', c3, M3), ('S2', c2, M2), ('C', c1, MC)):
            if blk == 'M':
                if ctxn in ('S2', 'C'):
                    continue
                ml = cfg['ml']; k = (ctxn, ml['m'], ml['a'], ml['h'])
                if k not in MLC:
                    MLC[k] = ml_scores(ctxn, ml['m'], ml['a'], ml['h'])
                sc = MLC[k].rank(axis=1, pct=True)
                if ml['blend']:
                    sc = C.blend(base[ctxn], MLC[k])
                tm = sc.loc[mm].dropna(how='all').index
                if len(tm) == 0:
                    continue
                r = evaluate(sc, cx, tm, keep=True); rb = evaluate(base[ctxn], cx, tm, keep=True)
                r['_ref'] = rb
            else:
                if blk in ('R',) and ctxn == 'S2':
                    sc = base['S2']
                elif ctxn == 'C':
                    if blk == 'S':
                        s1 = sig_for(cfg, 'S1')
                        if s1 is None:
                            continue
                        sc = blend_c(s1)
                    else:
                        sc = v4['blend4'].reindex_like(mask)
                else:
                    sc = sig_for(cfg, ctxn)
                    if sc is None or (ctxn == 'S2' and blk not in ('S', 'R')):
                        continue
                pc = dict(cfg.get('pc', {}))
                if pc.get('gaincost'):
                    pc['expret'] = expret(cx, sc, mm)
                r = evaluate(sc, cx, mm, pc=pc, rk=cfg.get('rk'), keep=True)
            res[ctxn] = r
            rows.append({'id': i, 'block': blk, 'set': ctxn, 'config': name, **{k: v for k, v in r.items() if not k.startswith('_')}})
        keep[i] = res
        print(i, blk, name, {k: round(v['ic'], 4) for k, v in res.items()}, flush=True)
    pickle.dump({'rows': rows, 'keep': keep, 'cfgs': cfgs}, open(O + 'search.pkl', 'wb'))

    # ---------------------------------------------------------------- placebo: 400 configs, v4 rules + persistent noise component
    rng = np.random.default_rng(2026); plc = []
    pool = [c for c in cfgs if c[0] in ('P', 'R', 'C')] + [('P', 'default', {})] * 20
    for j in range(400):
        z = np.zeros(mask.shape); e = rng.standard_normal(mask.shape)
        for t in range(1, len(z)):
            z[t] = 0.95 * z[t - 1] + np.sqrt(1 - 0.95 ** 2) * e[t]
        nz = I.ind_rank(pd.DataFrame(z, index=mask.index, columns=mask.columns), F['ind'], mask)
        sc = composite({c: R[c] for c in RULES} | {'noise': nz}, F['bear']).rank(axis=1, pct=True)
        blk, name, cfg = pool[rng.integers(len(pool))]
        pc = dict(cfg.get('pc', {}))
        if pc.get('gaincost'):
            pc['expret'] = expret(c1, sc, M1)
        r = evaluate(sc, c1, M1, pc=pc, rk=cfg.get('rk'))
        plc.append({'j': j, 'draw': name, 'd_ic': r['ic'] - b1['ic'], 'd_bs': r['buy_sell'] - b1['buy_sell'], 'd_sharpe': r['sharpe_net'] - b1['sharpe_net']})
    pd.DataFrame(plc).to_csv(O + 'placebo.csv', index=False)
    print('done', len(rows))
