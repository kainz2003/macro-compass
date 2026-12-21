"""v5_search evaluation: X combos, deltas, bootstrap CIs, placebo, DSR, PBO, plateau, stability, funnel, tables, trials.csv"""
import pickle, json, numpy as np, pandas as pd
from v5 import *   # contexts, signal builders, configs (no search re-run)

D = pickle.load(open(O + 'search.pkl', 'rb')); keep, cfgs = D['keep'], D['cfgs']; rows = list(D['rows'])
PL = pd.read_csv(O + 'placebo.csv'); BASE = keep['base']
SETS = {'S1': (c1, M1), 'U2': (c3, M3), 'S2': (c2, M2), 'C': (c1, MC)}
RD = '/home/user/macro-compass/claude/v5_search/results/'


def ref(i, s):
    r = keep[i][s]; return r['_ref'] if '_ref' in r else BASE[s]


# ---------------------------------------------------------------- X block: mechanical combos from block winners on S1
def best(blk, key, s='S1', pred=None):
    c = [(keep[i][s][key], i) for i, (b, _, _) in enumerate(cfgs) if b == blk and s in keep[i] and (pred is None or pred(i))]
    return max(c)[1]
bS = best('S', 'ic'); bP = best('P', 'sharpe_net'); bR = best('R', 'sharpe_net'); bC = best('C', 'sharpe_net')
m_ok = [i for i, (b, _, _) in enumerate(cfgs) if b == 'M' and 'U2' in keep[i] and keep[i]['U2']['ic'] > keep[i]['U2']['_ref']['ic']]
bM = max(m_ok, key=lambda i: keep[i]['U2']['ic'] - keep[i]['U2']['_ref']['ic']) if m_ok else None
EL = {'S': bS, 'M': bM, 'P': bP, 'R': bR, 'C': bC}


def combo(els, s):
    cx, mm = SETS[s]
    sg = cfgs[els['S']][2]['sig'] if els.get('S') is not None else None
    if s == 'C':
        sc = blend_c(sig_for({'sig': sg}, 'S1')) if sg else v4['blend4'].reindex_like(mask)
    else:
        sc = sig_for({'sig': sg}, s) if sg else base[s] if s in base else None
    if sc is None:
        return None
    if els.get('M') is not None and s in ('S1', 'U2'):
        ml = cfgs[els['M']][2]['ml']; k = (s, ml['m'], ml['a'], ml['h'])
        MLC.setdefault(k, ml_scores(s, ml['m'], ml['a'], ml['h']))
        sc = C.blend(sc, MLC[k]) if ml['blend'] else MLC[k].rank(axis=1, pct=True).where(MLC[k].notna(), sc)
    pc = dict(cfgs[els['P']][2]['pc']) if els.get('P') is not None else {}
    if els.get('C') is not None:
        pc |= cfgs[els['C']][2]['pc']
    if pc.get('gaincost'):
        pc['expret'] = expret(cx, sc, mm)
    rk = cfgs[els['R']][2]['rk'] if els.get('R') is not None else None
    return evaluate(sc, cx, mm, pc=pc, rk=rk, keep=True)


order = ['S', 'M', 'P', 'R', 'C']; xdefs = []
for k in range(1, 6):
    xdefs.append((f'X cumulative {"+".join(order[:k])}', {e: EL[e] for e in order[:k]}))
for e in order:
    xdefs.append((f'X full minus {e}', {f: EL[f] for f in order if f != e}))
for name, els in xdefs:
    i = len(cfgs); cfgs.append(('X', name + ' [' + ', '.join(f'{e}={cfgs[v][1] if v is not None else "none"}' for e, v in els.items()) + ']', {'els': els}))
    keep[i] = {}
    for s in ('S1', 'U2', 'C'):
        r = combo(els, s)
        if r is not None:
            keep[i][s] = r; rows.append({'id': i, 'block': 'X', 'set': s, 'config': cfgs[i][1], **{k: v for k, v in r.items() if not k.startswith('_')}})
N_TRIALS = 222

# ---------------------------------------------------------------- deltas, bootstrap, DSR, PBO
def boot_mean(d, draws=5000, block=6):
    d = d.dropna().values; ix = mbb_idx(len(d), block, draws); v = d[ix].mean(1)
    return float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5)), float((v <= 0).mean())

allSR = []; tab = []
for i, (blk, name, cfg) in enumerate(cfgs):
    for s, r in keep[i].items():
        b = ref(i, s); e = {'id': i, 'block': blk, 'config': name, 'set': s}
        e['d_ic'] = r['ic'] - b['ic']; e['d_bs'] = r['buy_sell'] - b['buy_sell']; e['d_sharpe'] = r['sharpe_net'] - b['sharpe_net']
        e['d_maxdd'] = r['maxdd'] - b['maxdd']; e['d_calmar'] = r['calmar'] - b['calmar']; e['n'] = r['n_months']
        if s in ('S1', 'U2'):
            di = (r['_s']['ic'] - b['_s']['ic'].reindex(r['_s']['ic'].index)) if s != 'U2' or True else None
            dbs = r['_s']['bs'] - b['_s']['bs'].reindex(r['_s']['bs'].index)
            e['ic_lo'], e['ic_hi'], e['ic_p'] = boot_mean(di) if di.abs().sum() > 1e-12 else (0, 0, 1)
            lo, hi, p = boot_mean(dbs) if dbs.abs().sum() > 1e-12 else (0, 0, 1)
            e['bs_lo'], e['bs_hi'], e['bs_p'] = lo * 12, hi * 12, p
        if s == 'S1' and blk != 'M':
            bs = r['_s']['bs'].dropna(); allSR.append(bs.mean() / bs.std())
        tab.append(e)
T = pd.DataFrame(tab); var_sr = float(np.var(allSR))
T['dsr'] = np.nan
for i, (blk, name, cfg) in enumerate(cfgs):
    if 'S1' in keep[i]:
        T.loc[(T.id == i) & (T.set == 'S1'), 'dsr'] = dsr(keep[i]['S1']['_s']['bs'], N_TRIALS, var_sr)
Mx = pd.DataFrame({i: keep[i]['S1']['_s']['bs'] for i, c in enumerate(cfgs) if c[0] != 'M' and 'S1' in keep[i]})
PBO = pbo(Mx)
base_dsr = dsr(BASE['S1']['_s']['bs'], N_TRIALS, var_sr)

# ---------------------------------------------------------------- funnel
PRICE = {'add rev_1', 'add lowvol'}
q95 = PL[['d_ic', 'd_bs', 'd_sharpe']].quantile(0.95)
piv = {k: T.pivot_table(index='id', columns='set', values=k) for k in ('d_ic', 'd_bs', 'd_sharpe', 'd_maxdd')}
S1T = T[T.set == 'S1'].set_index('id'); U2T = T[T.set == 'U2'].set_index('id')


def neighbours(i):
    blk, name, cfg = cfgs[i]
    if blk == 'S' and name.startswith('grid'):
        kv = dict(p.split('=') for p in name.split()[1:]); lv = {'tf': ['rank', 'z3', 'p1'], 'neut': ['ind', 'raw', 'indsize'], 'orth': ['0', '1'], 'w': ['eq', 'ivar', 'icw']}
        out = []
        for k in lv:
            for v in lv[k]:
                if v != kv[k]:
                    nm = 'grid ' + ' '.join(f'{a}={(v if a == k else kv[a])}' for a in lv)
                    out += [j for j, c in enumerate(cfgs) if c[1] == nm]
        return out
    if blk == 'P' and name.startswith('wt='):
        kv = dict(p.split('=') for p in name.split()); lv = {'wt': ['ew', 'iv', 'rank'], 'q': ['0.1', '0.2', '0.3'], 'buf': ['0', '0.1', '0.2', '0.3', '0.4'], 'reb': ['m', 'q']}
        out = []
        for k in lv:
            ix = lv[k].index(kv[k])
            for v in (lv[k][max(ix - 1, 0)], lv[k][min(ix + 1, len(lv[k]) - 1)]):
                if v != kv[k]:
                    nm = ' '.join(f'{a}={(v if a == k else kv[a])}' for a in lv)
                    out += [j for j, c in enumerate(cfgs) if c[1] == nm]
        return out
    if blk == 'R' and name.startswith('voltarget'):
        return [j for j, c in enumerate(cfgs) if c[1].startswith('voltarget') and j != i]
    return []


F_ = []
for i, (blk, name, cfg) in enumerate(cfgs):
    pred = blk in ('S', 'M', 'X') and not (blk == 'X' and EL['S'] is None)
    met = 'd_ic' if pred else 'd_sharpe'
    v = {s: piv[met].loc[i].get(s, np.nan) for s in ('S1', 'U2', 'S2', 'C')}
    eras = [v[s] for s in ('S2', 'S1', 'C') if pd.notna(v[s]) and not (s == 'S2' and name not in PRICE and blk != 'R')]
    stable = len(eras) >= 2 and sum(x > 0 for x in eras) >= 2 and pd.notna(v['U2']) and v['U2'] > 0
    if blk == 'M':   # ML: selection length only on U2 (S1 has < 60 test months)
        stable = pd.notna(v['U2']) and v['U2'] > 0 and keep[i]['U2']['n_months'] >= 60
    s1 = S1T.loc[i] if i in S1T.index else None
    plac = s1 is not None and ((s1['d_ic'] > q95['d_ic'] and s1['d_bs'] > q95['d_bs']) if pred else s1['d_sharpe'] > q95['d_sharpe'])
    nb = neighbours(i); base_v = v['S1'] if pd.notna(v['S1']) else 0
    plat = all(pd.notna(piv[met].loc[j].get('S1')) and piv[met].loc[j]['S1'] >= 0.5 * base_v for j in nb) if base_v > 0 else False
    u2 = U2T.loc[i] if i in U2T.index else None
    promo = (pred and blk != 'M' and s1 is not None and s1['ic_lo'] > 0 and s1['bs_lo'] > 0 and s1['d_sharpe'] >= 0 and s1['d_maxdd'] >= 0
             and s1['dsr'] > 0.5 and u2 is not None and u2['d_ic'] > 0 and u2['ic_p'] < 0.05 and u2['d_bs'] > 0 and u2['bs_p'] < 0.05)
    st = 'configured'
    if stable:
        st = 'stable'
        if plac:
            st = 'placebo'
            if plat:
                st = 'plateau'
                if promo:
                    st = 'PROMOTED'
    if blk == 'M' and keep[i].get('S1', {}).get('n_months', 0) < 60:
        st += '|S1 INSUFFICIENT'
    F_.append({'id': i, 'block': blk, 'config': name, 'kind': 'prediction' if pred else 'portfolio/risk', 'status': st,
               'stable': stable, 'placebo': plac, 'plateau': plat, 'promoted': promo})
FN = pd.DataFrame(F_)
funnel = {k: {'configurations': int((FN.kind == k).sum()), 'pass_stability': int((FN.kind == k)[FN.stable].sum()),
              'pass_placebo': int(((FN.kind == k) & FN.stable & FN.placebo).sum()),
              'pass_plateau': int(((FN.kind == k) & FN.stable & FN.placebo & FN.plateau).sum()),
              'pass_promotion': int(((FN.kind == k) & FN.promoted & FN.stable & FN.placebo & FN.plateau).sum())} for k in ('prediction', 'portfolio/risk')}

# ---------------------------------------------------------------- top-3 prediction configs vs v4* (rank: funnel depth, then S1 dIC)
depth = FN.status.str.split('|').str[0].map({'configured': 0, 'stable': 1, 'placebo': 2, 'plateau': 3, 'PROMOTED': 4})
cand = FN[(FN.kind == 'prediction') & (FN.block != 'M')].assign(depth=depth).merge(S1T[['d_ic']], left_on='id', right_index=True)
top = cand.sort_values(['depth', 'd_ic'], ascending=False).head(3).id.tolist()
ci_rows = []
for i in top:
    for s in ('S1', 'U2', 'C'):
        if s not in keep[i]:
            continue
        r, b = keep[i][s], ref(i, s); n, bn = r['_s']['net'], b['_s']['net']
        e = {'id': i, 'config': cfgs[i][1][:60], 'set': s + (' (contaminated)' if s == 'C' else ''), 'ic': r['ic'], 'v4_ic': b['ic'], 'buy_sell': r['buy_sell'], 'v4_bs': b['buy_sell'],
             'sharpe': r['sharpe_net'], 'v4_sharpe': b['sharpe_net'], 'maxdd': r['maxdd'], 'v4_maxdd': b['maxdd'], 'calmar': r['calmar'], 'turnover': r['turnover'], 'vs_sp': r['vs_sp']}
        for lab, fn, a, bb in (('ic', np.mean, r['_s']['ic'], b['_s']['ic']), ('bs', f_mean, r['_s']['bs'], b['_s']['bs']), ('sharpe', f_sharpe, n, bn), ('maxdd', f_mdd, n, bn), ('calmar', f_calmar, n, bn)):
            pt, lo, hi, p = paired_ci(a, bb.reindex(a.index), fn)
            e[f'd_{lab}_ci'] = f'{pt:+.3f} [{lo:+.3f},{hi:+.3f}]'
        ci_rows.append(e)
TOP = pd.DataFrame(ci_rows)

# crisis exclusion (2000-02, 2008-09, 2020) on available sets for top configs
CR = lambda ix: ~((ix.year >= 2000) & (ix.year <= 2002) | (ix.year >= 2008) & (ix.year <= 2009) | (ix.year == 2020))
crisis = {}
for i in top:
    for s in keep[i]:
        a = keep[i][s]['_s']['ic']; b = ref(i, s)['_s']['ic'].reindex(a.index); m = CR(a.index)
        crisis[f'{i}:{s}'] = {'d_ic_all': float((a - b).mean()), 'd_ic_ex_crisis': float((a - b)[m].mean())}

# ---------------------------------------------------------------- outputs
FN.to_csv(RD + 'funnel_by_config.csv', index=False); T.round(5).to_csv(RD + 'deltas.csv', index=False); TOP.round(4).to_csv(RD + 'top3_vs_v4.csv', index=False)
st = FN.set_index('id')['status']
tr = pd.DataFrame(rows); tr['status'] = tr['id'].map(st)
cols = ['id', 'block', 'set', 'config', 'ic', 'ic_3m', 'spread_q', 'buy_sell', 'sharpe_net', 'maxdd', 'calmar', 'turnover', 'n_months', 'status']
tr[cols].round(5).to_csv('/home/user/macro-compass/claude/v5_search/trials.csv', index=False)
mlt = T[T.block == 'M'][['config', 'set', 'n', 'd_ic', 'ic_lo', 'ic_hi', 'd_bs', 'd_sharpe']].round(4)
mlt.to_csv(RD + 'ml_vs_rules.csv', index=False)
abl = T[(T.block == 'X') | T.config.str.startswith('drop ')][['config', 'set', 'd_ic', 'd_bs', 'd_sharpe', 'd_maxdd']].round(4)
abl.to_csv(RD + 'ablation.csv', index=False)
pr = T[T.block.isin(['P', 'R', 'C'])].groupby(['block', 'set'])[['d_sharpe', 'd_maxdd']].agg(['max', 'median']).round(3)
summ = {'funnel': funnel, 'placebo_q95': q95.round(4).to_dict(), 'pbo': PBO, 'var_sr': var_sr, 'base_dsr': base_dsr, 'winners': {k: (cfgs[v][1] if v is not None else None) for k, v in EL.items()},
        'top3': [cfgs[i][1] for i in top], 'crisis': crisis, 'n_trials_logged': int(tr['id'].nunique()), 'n_rows': len(tr),
        'base': {s: {k: v for k, v in BASE[s].items() if not k.startswith('_')} for s in BASE}}
json.dump(summ, open(RD + 'summary.json', 'w'), indent=1, default=float)
print(json.dumps({k: summ[k] for k in ('funnel', 'placebo_q95', 'pbo', 'base_dsr', 'winners', 'top3', 'n_trials_logged')}, default=float, indent=0))
print(TOP.to_string(index=False)); print(pr.to_string())
