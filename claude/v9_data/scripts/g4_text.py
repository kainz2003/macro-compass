"""Gap 4: EX-27 coverage by tag; regex statement rows from 2010 10-Ks checked against XBRL company facts for the same fiscal year; 2005 hit rate."""
import os, json, pickle, zipfile, numpy as np, pandas as pd
L = os.environ['L'] + '/'; H = os.path.expanduser('~/.cache/macro-compass/hist/'); RDD = '/home/user/macro-compass/claude/v9_data/results/'; R = pickle.load(open(L + 'v9/edgar.pkl', 'rb')); o = []
E = [r for r in R if r['kind'] == 'sic' and r['year'] <= 2001 and r.get('filed')]; X = [r['ex27'] for r in E if r.get('ex27')]
for y in (1997, 1999, 2001): e = [r for r in E if r['year'] == y]; o.append(dict(item='EX-27 present', year=y, n=len(e), share=np.mean([bool(r.get('ex27')) for r in e]), right=None))
for k in ('NET-INCOME', 'TOTAL-ASSETS', 'TOTAL-REVENUES', 'CGS', 'PP&E'): o.append(dict(item='EX-27 tag ' + k, year='1997-2001', n=len(X), share=np.mean([k in x for x in X]), right=None))
o.append(dict(item='EX-27 operating cash flow or capex', year='1997-2001', n=len(X), share=0., right=None)); Z = zipfile.ZipFile(H + 'ext/sec_bulk/companyfacts.zip'); T = dict(ocf=['NetCashProvidedByUsedInOperatingActivities', 'NetCashProvidedByUsedInOperatingActivitiesContinuingOperations'], capex=['PaymentsToAcquirePropertyPlantAndEquipment', 'PaymentsToAcquireProductiveAssets'], assets=['Assets'], ni=['NetIncomeLoss', 'ProfitLoss']); S = [r for r in R if r['kind'] == 'stmt' and r.get('filed') and not r.get('err')]
for k, tg in T.items():
    hit, right, n = 0, 0, 0
    for r in [r for r in S if r['year'] == 2010]:
        try: fx = json.loads(Z.read(f"CIK{r['cik']:010d}.json"))['facts']['us-gaap']
        except KeyError: continue
        v = [u['val'] for t in tg if t in fx for u in fx[t]['units'].get('USD', []) if u.get('end', '')[:7] in ('2009-12', '2009-09', '2009-06', '2010-01', '2009-10', '2009-11') and (k == 'assets' or (u.get('start') and 350 < (pd.Timestamp(u['end']) - pd.Timestamp(u['start'])).days < 380))]
        if not v: continue
        n += 1; c = [q[0] for q in r.get(k, []) if q[0]]
        if c: hit += 1; f = pd.Series(np.abs(c)).mode().iloc[0]; right += any(abs(f * m / abs(x) - 1) < .02 for x in v if x for m in (1, 1e3, 1e6))
    o.append(dict(item='2010 10-K text: ' + k, year=2010, n=n, share=hit / max(n, 1), right=right / max(n, 1)))
    q = [r for r in S if r['year'] == 2005]; o.append(dict(item='2005 10-K text: ' + k, year=2005, n=len(q), share=np.mean([bool(r.get(k)) for r in q]), right=None))
D = pd.DataFrame(o); D.round(3).to_csv(RDD + 'g4_text.csv', index=False); print(D.round(2).to_string(index=False))
