"""Phase 1.1: direction registry for every OSAP signal in the cube + numeric sign check. direction() raises for anything undocumented."""
import sys; sys.path.insert(0, '.')
from v8lib import *
import polars as pl, glob
doc = pd.read_csv(O + 'SignalDoc.csv', encoding='latin1').set_index('Acronym'); ok = lambda s: s in doc.index and np.isfinite(float(doc.Sign.get(s) if doc.Sign.get(s) is not None else np.nan))
SIB = dict(IdioVolCAPM='IdioVol3F', IdioVolQF='IdioVol3F', ReturnSkewCAPM='ReturnSkew', ReturnSkewQF='ReturnSkew', ResidualMomentum6m='ResidualMomentum', OrgCapNoAdj='OrgCap', OperProfLag='OperProf', OperProfLag_q='OperProf', GPlag='GP', GPlag_q='GP', CBOperProfLagAT='CBOperProf', CBOperProfLagAT_q='CBOperProf', OperProfRDLagAT='OperProfRD', OperProfRDLagAT_q='OperProfRD', fgr5yrNoLag='fgr5yrLag', grcapx1y='grcapx', BetaDimson='Beta', WW_Q='WW', DivYieldAnn='DivYieldST')
LIT = dict(sgr=(-1, 'Lakonishok-Shleifer-Vishny 1994: high past sales growth, low return'), sgr_q=(-1, 'same as sgr'), ChangeRoE=(1, 'Hou-Xue-Zhang 2015: rising ROE, high return'), ChangeRoA=(1, 'Hou-Xue-Zhang 2020: rising ROA, high return'), IntrinsicValue=(1, 'Frankel-Lee 1998: high value/price, high return'))
rows = []
for s in NAMES:
    c = [x for x in (s.replace('_q', ''), s.replace('Quarterly', ''), s.replace('Quart', ''), s.replace('June', ''), s[:-1] if s.endswith('q') else s) if x != s and ok(x)]
    if ok(s): d, b = float(doc.Sign[s]), 'OSAP SignalDoc Sign'
    elif s in SIB and ok(SIB[s]): d, b = float(doc.Sign[SIB[s]]), f'same construct as {SIB[s]}'
    elif c: d, b = float(doc.Sign[c[0]]), f'quarterly/June variant of {c[0]}'
    elif s in LIT: d, b = LIT[s]
    else: d, b = np.nan, 'UNDOCUMENTED - excluded'
    q = doc.loc[s] if s in doc.index else {}; rows.append(dict(signal=s, direction=d, basis=b, higher_is={1: 'better', -1: 'worse'}.get(d, 'unknown'), source=f"{q.get('Authors', '')} {q.get('Year', '')} {q.get('Journal', '')}", definition=str(q.get('LongDescription', ''))[:120], v7_direction=float(doc.Sign.get(s)) if ok(s) else 1.))
R = pd.DataFrame(rows).set_index('signal'); P = pl.scan_parquet(O + 'PredictorPortsFull.parquet').filter(pl.col('port') == 'LS').group_by('signalname').agg(pl.col('ret').mean().alias('m'), pl.col('ret').count().alias('n')).collect().to_pandas().set_index('signalname'); R['osap_ls_mean_pct_month'] = P.m
tt = tr('1964-01', '1995-12'); tt2 = tr('1996-01', '2024-11')
def own(s):
    x = rank_pct(sig(s), g & (rk <= 1500)); o = []
    for T_ in (tt, tt2):
        v = [np.nanmean(FW[t][x[t] > .9]) - np.nanmean(FW[t][x[t] < .1]) for t in T_ if np.isfinite(x[t]).sum() > 200]; o += [np.mean(v) * 100 if len(v) > 60 else np.nan, np.mean(v) / np.std(v) * len(v) ** .5 if len(v) > 60 else np.nan]
    return o
if __name__ == '__main__':
    A = np.array(pmap(own, list(R.index)), float); R['top_minus_bottom_6495'], R['t_6495'], R['top_minus_bottom_9624'], R['t_9624'] = A.T; R['sign_check'] = np.where(R.direction.isna(), 'n/a', np.where(R.osap_ls_mean_pct_month > 0, 'agrees (OSAP LS > 0)', np.where(np.sign(R.top_minus_bottom_6495.fillna(R.top_minus_bottom_9624)) == R.direction, 'agrees (own spread)', 'own spread disagrees')))
    wrong = R.direction.notna() & (R.direction != R.v7_direction); R['v7_wrong_direction'] = wrong; R.round(4).to_csv(RD + 'signal_registry.csv')
    print(R.basis.str.split(' of| as| 19| 20').str[0].str[:28].value_counts().to_dict(), '| undocumented', R.direction.isna().sum()); print('v7 direction wrong:', list(R.index[wrong])); print(R.sign_check.value_counts().to_dict()); print('significant disagreement |t|>2:', [(s, round(R.t_6495[s], 1)) for s in R.index[(R.sign_check == 'own spread disagrees') & (R.t_6495.abs() > 2)]])
    # which earlier ledgers used an undocumented / wrong signal
    bad = set(R.index[R.direction.isna() | wrong]); out = []
    for f in sorted(glob.glob(RD7 + 'ledger_*.csv')):
        d = pd.read_csv(f)
        if 'config' not in d: continue
        h = d.config.astype(str).apply(lambda c: next((s for s in bad if s in c.replace('|', ' ').split(' ')), None)); out.append((os.path.basename(f), len(d), int(h.notna().sum()), sorted(set(h.dropna()))[:12]))
    [print(x) for x in out if x[2]]
