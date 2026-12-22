"""v8 engine layer on v7lib: audited missing-return policy, signal-direction registry, three development eras, v8 tier rule."""
import sys, os; sys.path.insert(0, '/home/user/macro-compass/claude/v7_build/scripts')
import v7lib as L7
from v7lib import *
from multiprocessing import Pool
RD = '/home/user/macro-compass/claude/v8_audit/results/'; RD7 = '/home/user/macro-compass/claude/v7_build/results/'; O8 = os.environ.get('V8_CACHE', O + '../v8/'); os.makedirs(O8, exist_ok=True)
DEV = ('R1', 'X2', 'X3')
# --- missing returns. Policy 'drop' (default): a missing month is excluded from book and index alike (never 0%). 'zero' = old behaviour,
# 'loss' = sensitivity: last month of a firm with trailing 12m return < -40% gets -55%, other last months 0%
def _fill():
    p = O8 + 'fw_filled.npy'
    if os.path.exists(p): return np.load(p)
    c = pickle.load(open(O6 + 'ctx_all.pkl', 'rb'))['fw1']; link = json.load(open(O6 + 'permno_link_v7.json')); c.index = c.index.to_period('M'); f = np.array(fw); col = {}; n = 0
    for tk in c.columns:
        if tk in link: col.setdefault(int(link[tk]), []).append(tk)
    A = c.values; ci = {k: j for j, k in enumerate(c.columns)}; ri = {str(m): i for i, m in enumerate(c.index)}
    for t in range(mi['2010-07'], NT):
        for s in np.where(sp[t] & ~np.isfinite(f[t]))[0]:
            v = [A[ri[str(months[t])], ci[k]] for k in col.get(int(permno[slot[t, s]]), []) if str(months[t]) in ri]; v = [x for x in v if np.isfinite(x)]
            if v: f[t, s] = v[-1]; n += 1
    np.save(p, f); print('S&P returns filled from own observed panel:', n); return f
FW0 = fw; FW = _fill(); POLICY = 'drop'
def fwx(policy=None):
    p = policy or POLICY
    if p == 'zero': return np.nan_to_num(FW0)
    if p == 'drop': return FW
    m = sig('Mom12m'); last = ~np.isfinite(FW) & (NXT < 0) & g; return np.where(last, np.where(m < -.4, -.55, 0.), FW)
def bench(u, tt, X=None):
    X = fwx() if X is None else X; w = np.where(UN[u][tt] & np.isfinite(cap[tt]) & np.isfinite(X[tt]), cap[tt], 0.); return (w * np.nan_to_num(X[tt])).sum(1) / w.sum(1)
def ewret(u, X=None): X = FW if X is None else X; m = UN[u] & np.isfinite(X); return np.where(m.sum(1) > 50, np.where(m, X, 0).sum(1) / np.maximum(m.sum(1), 1), np.nan)
def run(score, u, tt, q=.2, buf=.2, reb=3, wt='cap', cap_w=None, N=None, mult=None, active=None, post=None, bp=3., delay=0, keepw=False, k=None, policy=None, drop=None, costf=None, off=0):
    """drop: bool[t, slot] names excluded from the book (index unchanged). costf(t, |trade|) -> extra cost as a share of the book, on top of bp. off: rebalance month offset"""
    score = detie(score, u); X = fwx(policy); m = UN[u]; held = np.zeros(NS, bool); w = np.zeros(NS); net, trn = np.empty(len(tt)), np.empty(len(tt)); W = []; vol = tvol() if wt == 'iv' else None; SDl = lagk(score, delay) if delay else score
    for i, t in enumerate(tt):
        cost = xc = 0.
        if i == 0 or (months[t].month + off) % reb == 0 or reb == 1:
            b = np.where(m[t] & np.isfinite(cap[t]), cap[t], 0.); b /= b.sum(); s = np.where((b > 0) & np.isfinite(SDl[t]), SDl[t], -1.)
            if drop is not None: s = np.where(drop[t], -1., s)
            c = np.where(s >= 0)[0]
            if len(c) >= 30:
                pr = np.full(NS, -1.); pr[c] = pd.Series(s[c]).rank(pct=True).values; n = int(round(q * len(c))) if N is None else int(N if np.isscalar(N) else N[t]); n = min(max(n, 1), len(c)); thr = 1 - n / len(c) - (buf if N is None else min(buf, n / len(c)))
                kp = np.where(held & (pr >= thr))[0]; kp = kp[np.argsort(-pr[kp])][:n]; rest = np.setdiff1d(c, kp); new = rest[np.argsort(-pr[rest])][:n - len(kp)]; ix = np.concatenate([kp, new]); sel = np.zeros(NS, bool); sel[ix] = True; nw = np.zeros(NS)
                if wt == 'cap': nw[ix] = b[ix]
                elif wt == 'ew': nw[ix] = 1.
                elif wt == 'iv': v = vol[t, ix]; v = np.where(np.isfinite(v), v, np.nanmedian(v)); nw[ix] = 1 / v
                elif wt == 'score': nw[ix] = b[ix] * (pr[ix] - (1 - n / len(c)) + .02).clip(.02)
                elif wt == 'sqrt': nw[ix] = np.sqrt(b[ix])
                if mult is not None: nw = nw * np.nan_to_num(mult[t], nan=1.)
                nw /= nw.sum()
                if post is not None: nw = post(t, nw, b)
                if cap_w: j = nw > 0; nw[j] = capped(nw[j], cap_w)
                if active is not None: nw = active[t] * nw + (1 - active[t]) * b
                cost = np.abs(nw - w).sum(); xc = costf(t, np.abs(nw - w)) if costf else 0.; w, held = nw, sel
        ok = np.isfinite(X[t]); x = np.where(ok, X[t], 0.); gr = (w * x).sum() / max((w * ok).sum(), 1e-9); net[i] = gr - cost * bp / 1e4 - xc; trn[i] = cost / 2
        if keepw: W.append(w.copy())
        w2 = w * (1 + np.where(ok, x, gr)); n2 = np.zeros(NS); h2 = np.zeros(NS, bool); j = np.where((w2 > 0) & (NXT[t] >= 0))[0]; n2[NXT[t, j]] = w2[j]; j = np.where(held & (NXT[t] >= 0))[0]; h2[NXT[t, j]] = True; w = n2 / max(w2.sum(), 1e-9); held = h2
    return dict(net=net, bench=bench(u, tt, X), turn=trn, W=W, tt=tt)
def bsic(score, u, tt, y=None):
    X = FW if y is None else y; bs, ic = [], []
    for t in tt:
        s = np.where(UN[u][t], score[t], np.nan); k = np.isfinite(s) & np.isfinite(X[t])
        if k.sum() < 50: bs.append(np.nan); ic.append(np.nan); continue
        r = pd.Series(s[k]).rank(pct=True).values; f = X[t, k]; bs.append(f[r > .8].mean() - f[r <= .2].mean()); ic.append(np.corrcoef(r, pd.Series(f).rank().values)[0, 1])
    return np.array(bs), np.array(ic)
# --- signal registry: no documented direction -> KeyError
def direction(s):
    global REG
    if REG is None: REG = pd.read_csv(RD + 'signal_registry.csv').set_index('signal').direction
    d = REG.get(s, np.nan)
    if not (d == 1 or d == -1): raise KeyError(f'no documented direction for signal {s}')
    return float(d)
REG = None
def S(s, u='SP', ind=True): return rnk(s, u, ind, direction(s))
_GP = {}
def detie(x, u):
    """audited tie rule: scores equal to 1e-5 are ordered by market cap (larger first). Without it the pick depended on float32 rounding"""
    x = np.asarray(x, np.float64); c = np.where(UN[u] & np.isfinite(cap), cap, 0.); return np.where(np.isfinite(x), np.round(x, 5) + 1e-7 * c / np.maximum(c.max(1, keepdims=True), 1e-9), np.nan)
def comp(x, y, u): return rank_pct(np.round(np.asarray(x, np.float64) * y, 6), UN[u], SEC)             # rounded: exact product ties share a rank (v7 let float32 noise order them)
def blend(*xs, w=None, u='SP'):
    w = w or [1 / len(xs)] * len(xs); a = np.stack([np.nan_to_num(np.asarray(x, np.float64), nan=.5) * k for x, k in zip(xs, w)]).sum(0); return rank_pct(np.round(np.where(np.isfinite(xs[0]), a, np.nan), 6), UN[u])
def base8(w, u):
    """base_score with exact ties sharing a rank in the proxy part (frozen scores from 2010-07 unchanged)"""
    p = O8 + f'base_{w}_{u}.npy'
    if os.path.exists(p): return np.load(p)
    s = base_score(w, u).copy(); x = rank_pct(np.round(mean_rank([np.asarray(v, np.float64) for v in core_parts(u, w.startswith('V5A')).values()], 3), 6), UN[u]); a = mi['2010-07'] if u == 'SP' and not w.endswith('p') else NT; s[:a] = x[:a]; np.save(p, s); return s
def T3(u='SP'): return base8('T3', u)
def V5(u='SP'): return base8('V5A', u)
def C5c(u='SP'): return comp(S('GP', u), S('BM', u), u)
def C5(u='SP'): return blend(T3(u), C5c(u), u=u)
_REF8 = {}
def ref8(e, w='T3'):
    if (e, w) not in _REF8: u, tt = ERAS[e]; s = {'T3': T3, 'v5-A': V5, 'C5': C5}[w](u); D = run(s, u, tt); b, i = bsic(s, u, tt); _REF8[e, w] = (D, met(D) | dict(bs=np.nanmean(b) * 12))
    return _REF8[e, w]
def tier8(d, eras=DEV):
    if min(d[e]['d_maxdd'] for e in eras) < -.03: return 'NO IMPROVEMENT'
    for k, th in (('d_active', .005), ('d_sharpe', .05)):
        a = np.array([d[e][k] for e in eras])
        if (a > 0).sum() >= 2 and a.mean() >= th: return 'LEAD'
    return 'NO IMPROVEMENT'
def ev(name, score, fam, mech, live=1, eras=DEV, bs=True, u=None, **kw):
    d, row, df = {}, dict(family=fam, config=name, mechanism=mech, live=live), []
    for e in eras:
        uu, tt = ERAS[e]; D = run(score[uu] if isinstance(score, dict) else score, uu, tt, **kw); m = met(D); r, c = ref8(e)[1], ref8(e, 'C5')[1]; df.append(D['net'] - ref8(e)[0]['net'])
        d[e] = {f'd_{k}': m[k] - r[k] for k in ('active', 'sharpe', 'maxdd')}; row |= {f'{k}_{e}': round(float(m[k]), 4) for k in ('cagr', 'sharpe', 'maxdd', 'active', 'vol', 'turn')} | {f'{k}_{e}': round(float(v), 4) for k, v in d[e].items()} | {f'dC5_sharpe_{e}': round(float(m['sharpe'] - c['sharpe']), 4)}
        if bs: row[f'bs_{e}'] = round(float(np.nanmean(bsic(score[uu] if isinstance(score, dict) else score, uu, tt)[0]) * 12), 4)
    x = np.concatenate(df); row['t_dact'] = round(float(x.mean() / max(x.std(), 1e-9) * len(x) ** .5), 3); row['tier'] = tier8(d, eras); row['mean_dsh'] = round(np.mean([d[e]['d_sharpe'] for e in eras]), 4); row['min_dsh'] = round(min(d[e]['d_sharpe'] for e in eras), 4); row['mean_dact'] = round(np.mean([d[e]['d_active'] for e in eras]), 4); row['mean_dC5'] = round(np.mean([row[f'dC5_sharpe_{e}'] for e in eras]), 4); return row
def pmap(f, J, n=4):
    with Pool(n) as p: return p.map(f, J, chunksize=max(1, len(J) // (n * 8)))

def bh(p):
    """Benjamini-Hochberg q; missing p-values stay missing and do not count as tests (a NaN used to wipe every q)"""
    p = np.asarray(p, float); r = np.full(len(p), np.nan); k = np.where(np.isfinite(p))[0]; o = k[np.argsort(p[k])]; q = p[o] * len(o) / (np.arange(len(o)) + 1); r[o] = np.minimum(np.minimum.accumulate(q[::-1])[::-1], 1); return r
def finish(rows, block, show=12):
    """placebo percentile (noise blends), BH q inside family, save ledger, print a short digest"""
    from scipy.stats import norm
    F = pd.DataFrame(rows); P = pd.read_csv(RD + 'placebo_noise.csv'); P = P[P.family == '0.3|T3'].mean_dsh.values; F['placebo_pct'] = [(P < v).mean() for v in F.mean_dsh]; F['q'] = np.nan
    for f, i in F.groupby('family').groups.items(): F.loc[i, 'q'] = bh(2 * norm.sf(F.loc[i, 't_dact'].abs()))
    F.to_csv(RD + f'ledger_{block}.csv', index=False); G = F[(F.tier == 'LEAD') & (F.mean_dC5 > 0)].sort_values('min_dsh', ascending=False); print(f'== {block}: {len(F)} configs, leads {(F.tier == "LEAD").sum()}, leads also above C5 {len(G)}, above placebo 90th {(F.placebo_pct > .9).sum()}, min q {F.q.min():.2f}'); print(F.groupby('family').agg(n=('tier', 'size'), leads=('tier', lambda x: (x == 'LEAD').sum()), dsh=('mean_dsh', 'mean'), dact=('mean_dact', 'mean'), bs=('bs_X3', 'mean')).round(3).to_string()); print(G[['config', 'd_sharpe_R1', 'd_sharpe_X2', 'd_sharpe_X3', 'd_maxdd_R1', 'mean_dact', 'mean_dC5', 't_dact', 'q', 'placebo_pct']].head(show).round(3).to_string(index=False)); return F
_K = {}
def intang(u='SP'):
    """capitalised R&D (15% depreciation) and 30% of SG&A excluding R&D (20%), perpetual inventory, from OSAP ratios known at t. Returns K/ME, K/AT"""
    if 'K' in _K: return _K['K']
    p = O8 + 'intang.npz'
    if os.path.exists(p): z_ = np.load(p); _K['K'] = (z_['kme'], z_['kat']); return _K['K']
    am = sig('AM'); am = np.where(np.isfinite(am) & (am > 0), am, np.nan); rd = np.nan_to_num(np.clip(sig('RD'), 0, None)) * cap; sg = np.nan_to_num(np.clip((sig('GP') - sig('OperProfRD')) * am, 0, None)) * cap * .3; K = np.zeros(slot.shape)
    for f, dl in ((rd, .15), (sg, .20)):
        k_ = np.full(slot.shape, np.nan)
        for t in range(NT):
            base = f[t] / (.1 + dl)
            if t >= 12:
                pos = np.full(len(permno), -1); s = np.where(g[t - 12])[0]; pos[slot[t - 12, s]] = s; j = np.where(g[t])[0]; q = pos[slot[t, j]]; pr = np.where(q >= 0, k_[t - 12][np.maximum(q, 0)], np.nan); v = base.copy(); v[j] = np.where(np.isfinite(pr), (1 - dl) * pr + f[t, j], base[j]); k_[t] = v
            else: k_[t] = base
        K += k_
    kme = np.where(g & np.isfinite(am), K / cap, np.nan); kat = kme / am; np.savez_compressed(p, kme=kme.astype(np.float32), kat=kat.astype(np.float32)); _K['K'] = (kme, kat); return _K['K']
def R_(x, u='SP', ind=True): return rank_pct(np.asarray(x, np.float64), UN[u], SEC if ind else None)
def iBM(u='SP', ind=True): return R_(np.exp(np.clip(sig('BM'), -8, 5)) + intang()[0], u, ind)
def iGP(u='SP', ind=True): return R_(sig('GP') / (1 + intang()[1]), u, ind)
def iOP(u='SP', ind=True): return R_(sig('OperProfRD') / (1 + intang()[1]), u, ind)
def iCB(u='SP', ind=True): return R_(sig('CBOperProf') / (1 + intang()[1]), u, ind)
