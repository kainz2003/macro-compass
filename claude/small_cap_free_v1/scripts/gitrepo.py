import pandas as pd, subprocess, os, sys, re
from engine import *
G=os.path.expanduser('~/.cache/macro-compass/hist/ext/gh2')
repo,sub,label=sys.argv[1],sys.argv[2],sys.argv[3]
want=set(B.ticker)|set(B.ticker.str.replace('-','.',regex=False))
fs=subprocess.run(['git','-C',f'{G}/{repo}','ls-tree','-r','--name-only','HEAD'],capture_output=True,text=True).stdout.split('\n')
hit=[f for f in fs if f.startswith(sub) and f.lower().endswith('.csv') and os.path.basename(f)[:-4].upper() in want]
print(label,'files matching',len(hit))
for i in range(0,len(hit),200): subprocess.run(['git','-C',f'{G}/{repo}','checkout','-q','HEAD','--']+hit[i:i+200],capture_output=True)
rows=[]
for f in hit:
    p=f'{G}/{repo}/{f}'
    try:
        d=pd.read_csv(p,dtype=str,on_bad_lines='skip')
        col=next(c for c in d.columns if d[c].astype(str).str.match(r'^\d{4}-\d{2}-\d{2}').mean()>0.8)
        x=d[col].astype(str).str[:10]; rows.append((os.path.basename(f)[:-4],x.min(),x.max()))
    except Exception: pass
S=pd.DataFrame(rows,columns=['Ticker','first','last']); S['Ticker']=S.Ticker.str.upper().str.replace('.','-',regex=False)
if len(S):
    print(label,'span',S['first'].min(),S['last'].max(),S['last'].value_counts().head(2).to_dict())
    save(score(S,label,censor=pd.Timestamp(S['last'].max())-pd.Timedelta(days=7)),label)
