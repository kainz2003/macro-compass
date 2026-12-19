from engine import *
import glob, os
G=os.path.expanduser('~/.cache/macro-compass/hist/ext/gh2')
rows=[]; flags={}
for f in glob.glob(f'{G}/sye3124_lfs/*.csv'):
    try: d=pd.read_csv(f,usecols=['date','open','close'])
    except Exception: continue
    if not len(d): continue
    d=d.sort_values('date'); l=d.iloc[-1]
    rows.append((os.path.basename(f)[:-4],d.date.min(),d.date.max()))
    if l.open and abs(l.close/l.open-1)>0.5: flags[os.path.basename(f)[:-4]]='final close implausible vs open'
M=pd.concat([pd.read_csv(f'{G}/sye3124_lfs/_metadata_delisted.csv'),pd.read_csv(f'{G}/sye3124_lfs/_metadata_listed.csv')]).drop_duplicates('Symbol',keep='first')
S=pd.DataFrame(rows,columns=['Ticker','first','last']); S['name']=S.Ticker.map(dict(zip(M.Symbol,M['Company Name']))); S['Ticker']=S.Ticker.str.upper().str.replace('.','-',regex=False)
print('sye3124 range',S['first'].min(),S['last'].max(),S['last'].value_counts().head(3).to_dict())
O=score(S,'sye3124_nasdaq',censor=pd.Timestamp(S['last'].max())-pd.Timedelta(days=7)); O['data_flag']=O.ticker.map(flags); save(O,'sye3124_nasdaq')
print('flags among confirmed',O[(O.result=='confirmed')&O.data_flag.notna()].shape[0])
rows=[]
for f in glob.glob(f'{G}/willhjw__big_movers/collected_stocks/*.csv'):
    d=pd.read_csv(f,usecols=['DateTime']); rows.append((os.path.basename(f)[:-4],d.DateTime.min()[:10],d.DateTime.max()[:10]))
S=pd.DataFrame(rows,columns=['Ticker','first','last']); S['Ticker']=S.Ticker.str.upper()
print('big_movers range',S['first'].min(),S['last'].max())
save(score(S,'big_movers',censor=pd.Timestamp(S['last'].max())-pd.Timedelta(days=7)),'big_movers')
