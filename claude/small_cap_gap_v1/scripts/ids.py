import pandas as pd, re, os, pickle
E=os.path.expanduser('~/.cache/macro-compass/hist/ext')
p=pd.read_csv('departures_status.csv'); u=p[p.status=='uncovered'].copy()
STOP={'INC','CORP','CORPORATION','CO','COMPANY','LTD','LIMITED','PLC','LP','LLC','HLDGS','HOLDINGS','HOLDING','GROUP','GRP','THE','CL','A','B','C','NEW','COM','SA','NV','AG','INTL','INTERNATIONAL','TR','TRUST','SHS','REIT','ORD','DEL','DE','MD','NY'}
ABB={'BANCORP':'BANCORP','BANCSHARES':'BANCSHARES','FINL':'FINANCIAL','SVCS':'SERVICES','SYS':'SYSTEMS','TECH':'TECHNOLOGIES','TECHNOLOGY':'TECHNOLOGIES','PHARMS':'PHARMACEUTICALS','PHARMACEUTICAL':'PHARMACEUTICALS','ENTMT':'ENTERTAINMENT','COMMS':'COMMUNICATIONS','COMMUNICATION':'COMMUNICATIONS','RES':'RESOURCES','INDS':'INDUSTRIES','MGMT':'MANAGEMENT','ENGR':'ENGINEERING','PPTYS':'PROPERTIES','INVT':'INVESTMENT','NATL':'NATIONAL','AMER':'AMERICA','AMERN':'AMERICAN','BK':'BANK','MED':'MEDICAL','THERAP':'THERAPEUTICS','ENERGY':'ENERGY','SOLUTIONS':'SOLUTIONS','SOLTNS':'SOLUTIONS'}
def norm(s):
    s=re.sub(r'[^A-Z0-9 ]',' ',str(s).upper().replace('&',' AND '))
    t=[ABB.get(w,w) for w in s.split()]; t=[w for w in t if w not in STOP]
    return ' '.join(t)
lk={}
with open(f'{E}/sec_ids/cik-lookup-data.txt',encoding='latin-1') as f:
    for line in f:
        line=line.rstrip('\n')
        if line.count(':')<2: continue
        name,cik,_=line.rsplit(':',2)
        k=norm(name)
        if k: lk.setdefault(k,set()).add(int(cik))
# ticker-based maps first
om=pd.read_csv(f'{E}/sc/delist-detection/output/observation_map.csv',usecols=['ticker','issuer_cik','sec_id'])
om=om.dropna(subset=['issuer_cik']); om['T']=om.ticker.astype(str).str.upper().str.replace('.','-',regex=False)
tmap=om.groupby('T').issuer_cik.agg(lambda s: set(int(x) for x in s))
dd=pd.read_csv(f'{E}/sc/delist-detection/output/delistings.csv'); dd['T']=dd.ticker.astype(str).str.upper().str.replace('.','-',regex=False)
dmap=dd.dropna(subset=['cik']).groupby('T').cik.agg(lambda s:set(int(x) for x in s))
res=[]
for _,r in u.iterrows():
    k=norm(r.company); c=lk.get(k,set()); src='sec_name_exact' if len(c)==1 else ('sec_name_ambiguous' if c else '')
    tc=dmap.get(r.Ticker) or tmap.get(r.Ticker)
    if tc and (not c or c&tc): c=set(tc)&c if c&tc else set(tc); src='ticker_map'+('+name' if len(lk.get(k,set())&set(tc)) else '')
    res.append(dict(Ticker=r.Ticker,name_key=k,cik=';'.join(str(x) for x in sorted(c)),cik_source=src,n_cik=len(c)))
R=pd.DataFrame(res); R.to_csv('unres_ids.csv',index=False)
print(R.cik_source.value_counts().to_dict())
