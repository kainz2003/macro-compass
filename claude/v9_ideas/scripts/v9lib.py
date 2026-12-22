"""v9 layer: four eras, one evaluation rule, raw-signal loader, trailing (walk-forward) helpers. Scores and options are written for any universe."""
import sys; sys.path.insert(0, '/home/user/macro-compass/claude/v8_audit/scripts')
from leads import *; import polars as pl
RD9 = '/home/user/macro-compass/claude/v9_ideas/results/'; O9 = O8 + '../v9/' + ('small_' if os.environ.get('V7_DIR') else ''); BIG = '/tmp/claude-0/s/649389484484/scratchpad/v7/'
ERAS |= dict(E1=ERAS['R2'], E2=ERAS['R1'], E3=ERAS['X2'], E4=('SP', tr('2016-01', '2025-11'))) if not os.environ.get('V7_DIR') else {}
EE = ('E1', 'E2', 'E3', 'E4'); LINES = ('T3', 'L4', 'C5'); HALF = []; T96 = mi['1996-01']; MEM = {}
def raw(n):
    if n in NAMES: return sig(n)
    p = O8 + f'x_{n}.npy'
    if os.path.exists(p): return np.load(p)
    f = next(f for f in ('Predictors', 'Placebos') if n in pl.scan_parquet(BIG + f + '.parquet').collect_schema().names()); k = pl.DataFrame({'permno': permno[slot[g]].astype(np.int64), 'yyyymm': np.array([m.year * 100 + m.month for m in months])[np.where(g)[0]].astype(np.int64)}); d = pl.scan_parquet(BIG + f + '.parquet').select('permno', 'yyyymm', n).with_columns(pl.col('permno').cast(pl.Int64), pl.col('yyyymm').cast(pl.Int64)).filter(pl.col('yyyymm') >= 196201).collect(); j = k.join(d, on=['permno', 'yyyymm'], how='left', maintain_order='left'); a = np.full(slot.shape, np.nan, np.float32); a[g] = j[n].cast(pl.Float32).to_numpy(); np.save(p, a); return a
def memo(f):
    def w(*a):
        k = (f.__name__,) + a
        if k not in MEM:
            p = O9 + '_'.join(map(str, k)) + '.npy'
            if os.path.exists(p): MEM[k] = np.load(p)
            else:
                assert not HALF, ('would cache a partial universe', k); MEM[k] = np.asarray(f(*a)); np.save(p, MEM[k])
        return MEM[k]
    return w
@memo
def line(n, u): return T3(u) if n == 'T3' else lead(n, u)[0]
@memo
def part(n, u): return S(n, u)
@memo
def comp_raw(n, u):          # raw composite before the final ranking: its spread shows how many names stand out
    A = mean_rank([np.asarray(v, np.float64) for v in core_parts(u, False).values()], 3)
    if n == 'L4': v = line('L4', u); return .7 * A + .3 * own('IdioVolCAPM', u)
    return A if n == 'T3' else .5 * A + .5 * part('GP', u) * part('BM', u)
@memo
def z5(n):                   # today's value against the firm's own five yearly readings
    v = np.asarray(raw(n), np.float64); v = np.where(np.abs(v) < 1e8, v, np.nan); Hh = [v]
    for _ in range(4): Hh.append(lagk(Hh[-1], 12))
    Hh = np.stack(Hh); sd = np.nanstd(Hh, 0); return np.where((np.isfinite(Hh).sum(0) >= 3) & (sd > 0), (v - np.nanmean(Hh, 0)) / np.where(sd > 0, sd, 1), np.nan)
@memo
def own(n, u):
    d = direction(n) if n not in DIR else DIR[n]; return np.nan_to_num(rk_(np.round(d * z5(n), 6), u), nan=.5)
DIR = dict(sgr=-1., cfp=1., SP=1., EP=1., CBOperProf=1., GP=1., BM=1., AssetGrowth=-1., std_turn=-1., IdioVolCAPM=-1., NetPayoutYield=1., roaq=1.)
def xs(x, u, f=np.nanstd): return np.array([f(np.where(UN[u][t], x[t], np.nan)) if (UN[u][t] & np.isfinite(x[t])).sum() > 50 else np.nan for t in range(NT)])
def past(x, f='median', mn=36): s = pd.Series(x).expanding(mn); return getattr(s, f)().shift(1).values
UNI = lambda t: 'L5' if t < T96 else 'SP'
@memo
def ics(n):                  # monthly rank IC, top 500 before 1996 and S&P after; value at t is known one month later
    a = bsic(line(n, 'L5') if n in LINES else part(n, 'L5'), 'L5', np.arange(mi['1963-07'], T96))[1]; b = bsic(line(n, 'SP') if n in LINES else part(n, 'SP'), 'SP', np.arange(T96, NT))[1]; o = np.full(NT, np.nan); o[mi['1963-07']:T96] = a; o[T96:T96 + len(b)] = b; return o
def trail(x, k, mn=24, f='mean'): return getattr(pd.Series(x).rolling(k, min_periods=mn), f)().shift(1).values
def books(n, N=None):        # active return of a line at list size N, top 500 before 1996 and S&P after
    p = O9 + f'bk_{n}_{N}.npy'
    if os.path.exists(p): return np.load(p)
    assert not HALF; o = np.full(NT, np.nan)
    for u, tt in (('L5', np.arange(mi['1963-07'], T96)), ('SP', np.arange(T96, mi['2025-11'] + 1))): D = run(line(n, u), u, tt, N=N) if N else run(line(n, u), u, tt); o[tt] = D['net'] - D['bench']
    np.save(p, o); return o
REFM = {}
def ref9(e):
    if e not in REFM: u, tt = ERAS[e]; D = run(line('T3', u), u, tt); REFM[e] = (D['net'], met(D))
    return REFM[e]
def tier9(d):
    if min(d[e]['maxdd'] for e in EE) < -.03: return 'NO'
    for k, th in (('sharpe', .05), ('active', .005)):
        a = np.array([d[e][k] for e in EE])
        if (a > 0).sum() >= 2 and a.mean() >= th: return 'LEAD'
    return 'NO'
def ev9(idea, name, sig_, fn, bs=False):
    """fn(u, e) -> (score, engine options)"""
    row, d, nets, df = dict(idea=idea, config=name, signal=sig_), {}, {}, []
    for e in EE:
        u, tt = ERAS[e]; s, kw = fn(u, e); D = kw['custom'](u, tt) if 'custom' in kw else run(s, u, tt, **kw); m = met(D); rn, r = ref9(e); nets[e] = D['net'].astype(np.float32); d[e] = {k: m[k] - r[k] for k in ('sharpe', 'active', 'maxdd')}; df.append(D['net'] - rn); row |= {f'{k}_{e}': round(float(m[k]), 4) for k in ('sharpe', 'active', 'maxdd', 'cagr', 'calmar', 'vol', 'turn')} | {f'd_{k}_{e}': round(float(d[e][k]), 4) for k in d[e]}
        if bs: row[f'bs_{e}'] = round(float(np.nanmean(bsic(s, u, tt)[0]) * 12), 4)
    x = np.concatenate(df); a = [d[e]['sharpe'] for e in EE]; row |= dict(mean_dsh=round(float(np.mean(a)), 4), min_dsh=round(float(min(a)), 4), eras_up=int(sum(v > 0 for v in a)), mean_dact=round(float(np.mean([d[e]['active'] for e in EE])), 4), worst_ddd=round(float(min(d[e]['maxdd'] for e in EE)), 4), t_diff=round(float(x.mean() / max(x.std(), 1e-9) * len(x) ** .5), 2), tier=tier9(d)); return row, nets
JOBS = []
def add(idea, name, sig_, fn, bs=False): JOBS.append((idea, name, sig_, fn, bs))
def _go(i): return ev9(*JOBS[i])
def runall(block, show=14, nproc=4):
    with Pool(nproc) as p: R = p.map(_go, range(len(JOBS)), chunksize=1)
    F = pd.DataFrame([r for r, _ in R]); pickle.dump({r['config']: n for r, n in R}, open(O9 + f'nets_{block}.pkl', 'wb')); pp = RD9 + 'placebo.csv'
    if os.path.exists(pp) and block != 'placebo': P = pd.read_csv(pp); a = P[P.idea == 'noise'].mean_dsh.values; F['placebo_pct'] = [(a < v).mean().round(3) for v in F.mean_dsh]
    F.to_csv(RD9 + (f'ledger_{block}.csv' if block != 'placebo' else 'placebo.csv'), index=False); print(f'== {block}: {len(F)} configs, leads {(F.tier == "LEAD").sum()}', '' if 'placebo_pct' not in F else f'above placebo 90th {(F.placebo_pct > .9).sum()}'); c = ['idea', 'config', 'mean_dsh', 'min_dsh', 'eras_up', 'mean_dact', 'worst_ddd'] + [f'd_sharpe_{e}' for e in EE]; print(F.sort_values('mean_dsh', ascending=False)[c].head(show).round(3).to_string(index=False)); print(F.groupby('idea').agg(n=('config', 'size'), best=('mean_dsh', 'max'), med=('mean_dsh', 'median'), leads=('tier', lambda x: (x == 'LEAD').sum())).round(3).T.to_string()); return F
