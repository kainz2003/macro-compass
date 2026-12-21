"""v5 engine (separate from frozen v4): benchmark-relative construction around T3, overlays, taxes, attribution.
Contexts: S1 = S&P 2010-07..2015-12 (contaminated-selection), C = S&P 2016-01..2026-10 (contaminated era),
U2L = 400 largest Russell-3000 names outside the S&P 500 (repaired caps), 2010-07..2024-05 (replication)."""
import sys, json, pickle, numpy as np, pandas as pd
sys.path.insert(0, '/home/user/macro-compass/claude/v5_search/scripts')
from v5lib import *
from compass.hist import study as ST, interact as I, candidate as C

ctx0 = pickle.load(open(O + 'ctx.pkl', 'rb')); c1, c3 = ctx0['S1'], ctx0['U2']
F = pickle.load(open(S + 'F.pkl', 'rb')); v4 = pickle.load(open(S + 'v4_scores.pkl', 'rb')); mask = F['mask']
mc = pickle.load(open(O + 'mcap_repaired.pkl', 'rb'))
SP = dict(c1, mcap=mc, score=v4['blend4'].reindex_like(mask))


def u2l_context():
    """U2L: repaired Russell caps, tightened (no dollar volume -> excluded; > 10x dollar-volume-implied -> implied)."""
    m3 = pickle.load(open(O + 'u_mcap_repaired.pkl', 'rb'))
    u = pd.read_parquet(S + 'sc2/features.parquet', columns=['Ticker', 'm', 'dvol'])
    u['date'] = u['m'].dt.to_timestamp('M') if hasattr(u['m'], 'dt') else pd.PeriodIndex(u['m'], freq='M').to_timestamp('M')
    dv = u.dropna(subset=['Ticker']).drop_duplicates(['date', 'Ticker']).pivot(index='date', columns='Ticker', values='dvol')
    dv12 = dv.rolling(12, min_periods=3).mean() * 12; m3 = m3.reindex_like(dv12)
    impl = dv12.div((dv12 / m3).median(axis=1), axis=0)
    m4 = m3.where(m3 <= 10 * impl, impl).where(dv12.notna())
    cols = c3['mask'].columns; m4 = m4.reindex(index=c3['mask'].index, columns=cols)
    base = c3['mask'] & m4.notna()
    top = m4.where(base).rank(axis=1, ascending=False) <= 400
    cx = dict(c3, mask=top, mcap=m4)
    sys.path.insert(0, '/home/user/macro-compass/claude/v5_search/scripts')
    import v5 as V5   # analog proxy rules (5 components) on U2
    cx['score'] = V5.base['U2'].where(top)
    cx['y1'] = I.ind_relative(c3['fw1'].where(top), c3['ind']); cx['fw1'] = c3['fw1'].where(top)
    return cx, V5


# ------------------------------------------------------------------ engine
def bench_w(cx, t):
    b = cx['mcap'].loc[t].where(cx['mask'].loc[t]).dropna(); return b / b.sum()


def target(cx, t, s, cfg, held):
    """target weights at rebalance t (Series summing to ~1; may hold negatives for 130/30)"""
    b = bench_w(cx, t); s = s.reindex(b.index).dropna(); b = b.reindex(s.index); b = b / b.sum()
    mode = cfg.get('mode', 'list'); q, buf = cfg.get('q', 0.2), cfg.get('buf', 0.2)
    if mode == 'tilt':
        tl = pd.Series(np.where(s > 0.8, 1.0, np.where(s <= 0.2, -1.0, 0.0)), index=s.index)
        w = (b * (1 + cfg['k'] * tl)).clip(lower=0)
        if cfg.get('sn'):
            sec = cx['ind'].reindex(w.index).fillna('NA'); bs = b.groupby(sec).transform('sum'); ws = w.groupby(sec).transform('sum')
            w = w * bs / ws.replace(0, np.nan); w = w.fillna(0)
        w = w / w.sum()
        if cfg.get('acap'):
            w = (b + (w - b).clip(-cfg['acap'], cfg['acap'])).clip(lower=0); w = w / w.sum()
        return w, b, set(w.index[w > b])
    n = max(int(round(q * len(s))), 1)
    keep = [h for h in held if h in s.index and s[h] >= 1 - q - buf]
    if cfg.get('taxaware') and 'g' in cfg:
        keep += [h for h in held if h in s.index and h not in keep and cfg['g'].get(h, 1) > 1 and cfg['age'].get(h, 99) < 12 and s[h] >= 0.5]
    if cfg.get('harvest') and 'g' in cfg:
        keep = [h for h in keep if not (cfg['g'].get(h, 1) < 0.9 and s[h] < 0.9)]
    keep = list(s[keep].sort_values(ascending=False).index[:max(n, len(keep) if cfg.get('taxaware') else n)])
    new = list(s.drop(keep, errors='ignore').sort_values(ascending=False).index[:max(n - len(keep), 0)])
    names = keep + new
    w = cx['mcap'].loc[t].reindex(names); w = w.fillna(w.median()); w = w / w.sum()
    if cfg.get('ew'):
        w = pd.Series(1.0 / len(names), index=names)
    if mode == '130_30':
        sell = s[s <= 0.2].index; ws = cx['mcap'].loc[t].reindex(sell).fillna(0)
        if cfg.get('sn'):
            sec = cx['ind']; lw = w.groupby(sec.reindex(w.index).fillna('NA')).sum(); ss = ws.groupby(sec.reindex(ws.index).fillna('NA')).transform('sum')
            ws = ws / ss.replace(0, np.nan) * sec.reindex(ws.index).fillna('NA').map(lw).fillna(0); ws = ws.fillna(0)
        ws = ws / ws.sum() if ws.sum() > 0 else ws
        w = pd.concat([1.3 * w, -0.3 * ws]).groupby(level=0).sum()
    return w, b, set(names)


def run(cx, months, cfg, bp=3.0, keepw=False):
    """monthly portfolio; cfg['m'] optional Series (active multiplier per month) or callable(t, w, b) -> w"""
    fw = cx['fw1']; s_all = cfg.get('score', cx['score']).where(cx['mask']).rank(axis=1, pct=True)
    reb = cfg.get('reb', 'q'); RM = {'q': (3, 6, 9, 12), 's': (6, 12), 'e': (2, 5, 8, 11), 'm': tuple(range(1, 13))}[reb]
    prev = pd.Series(dtype=float); held = set(); g, age = {}, {}; out = []; W = {}
    st = {'st': 0.0, 'lt': 0.0, 'carry': 0.0}; taxlog = []
    for i, t in enumerate(months):
        s = s_all.loc[t].dropna(); r = fw.loc[t].fillna(0)
        if len(s) < 30:
            continue
        b = bench_w(cx, t)
        if (t.month in RM) or not len(prev):
            c = dict(cfg, g=g, age=age)
            w, b, held = target(cx, t, s, c, held)
            mlt = cfg.get('m')
            if mlt is not None:
                if callable(mlt):
                    w = mlt(t, w, b)
                else:
                    mv = float(mlt.get(t, 1.0)) if hasattr(mlt, 'get') else 1.0
                    allx = w.index.union(b.index); w = (b.reindex(allx).fillna(0) + mv * (w.reindex(allx).fillna(0) - b.reindex(allx).fillna(0)))
                    if cfg.get('mode') != '130_30':
                        w = w.clip(lower=0); w = w / w.sum()
                    w = w[w.abs() > 1e-12]
            if cfg.get('gaincost') and len(prev):
                e = cfg['expret'].loc[t]; allx = w.index.union(prev.index)
                dw = w.reindex(allx).fillna(0) - prev.reindex(allx).fillna(0)
                gain = (dw * (e.reindex(allx).fillna(0) - e.reindex(allx).fillna(0).mean())).sum(); cost = (dw.abs() * bp / 1e4).sum()
                if gain <= cost:
                    w = prev.copy()
        else:
            w = prev.copy()
        allx = w.index.union(prev.index); dw = w.reindex(allx).fillna(0) - prev.reindex(allx).fillna(0)
        # tax accounting on reductions of long positions (average cost per name)
        for nm_, d in dw.items():
            if d < 0 and prev.get(nm_, 0) > 0:
                gain_frac = 1 - 1 / g.get(nm_, 1.0); realized = -d * gain_frac
                st['st' if age.get(nm_, 0) < 12 else 'lt'] += realized
                if w.get(nm_, 0) <= 1e-12:
                    g.pop(nm_, None); age.pop(nm_, None)
            elif d > 0:
                val = max(prev.get(nm_, 0), 0); gi = g.get(nm_, 1.0)
                g[nm_] = (val + d) / (val / gi + d) if val > 0 else 1.0; age.setdefault(nm_, 0)
        to = 0.5 * dw.abs().sum(); cost = dw.abs().sum() * bp / 1e4
        short = -w[w < 0].sum(); borrow = short * 0.005 / 12
        gr = float((w * r.reindex(w.index).fillna(0)).sum()); bret = float((b * r.reindex(b.index).fillna(0)).sum())
        net = gr - cost - borrow; tax = 0.0
        if t.month == 12:
            liab = 0.24 * st['st'] + 0.15 * st['lt'] + st['carry']
            tax = max(liab, 0.0); st = {'st': 0.0, 'lt': 0.0, 'carry': min(liab, 0.0)}
        out.append((t, gr, net, net - tax, bret, to))
        if keepw:
            W[t] = (w, b, r)
        for nm_ in list(g):
            g[nm_] *= (1 + r.get(nm_, 0.0)); age[nm_] = age.get(nm_, 0) + 1
        drift = w * (1 + r.reindex(w.index).fillna(0)); prev = drift / drift.sum()
    D = pd.DataFrame(out, columns=['t', 'gross', 'net', 'aftertax', 'bench', 'turnover']).set_index('t')
    return (D, W) if keepw else D


def metrics(D, cx, ic=None, bs=None):
    n, b, tb = D['net'], D['bench'], cx['tb'].reindex(D.index).fillna(0); sp = cx['sp'].reindex(D.index)
    act = n - b; w = (1 + n).cumprod(); dd = (w / w.cummax() - 1).min(); cg = w.iloc[-1] ** (12 / len(w)) - 1
    at = D['aftertax']; wa = (1 + at).cumprod(); sp_ok = sp.notna().all()
    return {'cagr': cg, 'sharpe': (n - tb).mean() / (n - tb).std() * np.sqrt(12), 'maxdd': dd, 'calmar': cg / abs(dd), 'active': act.mean() * 12,
            'te': act.std() * np.sqrt(12), 'ir': act.mean() / act.std() * np.sqrt(12) if act.std() > 0 else np.nan,
            'vs_sp': (n - sp).mean() * 12 if sp_ok else np.nan, 'turnover': D['turnover'].iloc[1:].mean(),
            'aftertax_cagr': wa.iloc[-1] ** (12 / len(wa)) - 1, 'ic': ic, 'buy_sell': bs, 'n': len(D)}
