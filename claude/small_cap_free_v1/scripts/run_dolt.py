from engine import *
import glob, json, os
D=os.path.expanduser('~/.cache/macro-compass/hist/ext/dolthub_stocks')
rows=[]
for f in glob.glob(f'{D}/20*.json'):
    ds=os.path.basename(f)[:10]
    for r in json.load(open(f)): rows.append((r['act_symbol'],ds))
P=pd.DataFrame(rows,columns=['T','d']); P['T']=P['T'].str.replace('.','-',regex=False); P['d']=pd.to_datetime(P.d)
days=pd.Series(sorted(P.d.unique())); maxd=days.max()
LL=B.set_index('ticker').last_list
spans=[]
for t,g in P.groupby('T'):
    s=g.d.sort_values().reset_index(drop=True); pos=days.searchsorted(s.values)
    run=[0]; 
    for i in range(1,len(s)): run.append(run[-1]+(1 if pos[i]-pos[i-1]>20 else 0))
    s=pd.DataFrame({'d':s,'run':run}); ll=LL.get(t,pd.NaT)
    cand=s.groupby('run').d.agg(['min','max'])
    cand=cand[cand['max']>=ll-pd.Timedelta(days=7)] if pd.notna(ll) else cand
    if len(cand): spans.append((t,cand.iloc[0]['min'],cand.iloc[0]['max']))
S=pd.DataFrame(spans,columns=['Ticker','first','last'])
print('dolt days',len(days),'max',maxd.date(),'tickers',len(S))
save(score(S,'dolthub_stocks',censor=maxd-pd.Timedelta(days=7),window_start=pd.Timestamp('2016-01-04')),'dolthub_stocks')
