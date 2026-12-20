import re, gzip, glob, html, os, hashlib, pandas as pd, numpy as np, json
H=pd.read_parquet('data/fts_hits.parquet')
H['path']=[f"data/docs/{i.split(':',1)[0]}_{hashlib.md5(i.split(':',1)[1].encode()).hexdigest()[:8]}.gz" for i in H.id]
MON='(?:January|February|March|April|May|June|July|August|September|October|November|December)'
DATE=MON+r'\s+\d{1,2},\s+\d{4}'
NOTE=r'(?:convertible senior (?:subordinated )?notes|senior convertible notes)'
FR={'1/8':.125,'1/4':.25,'3/8':.375,'1/2':.5,'5/8':.625,'3/4':.75,'7/8':.875}
def num(s): return float(s.replace(',',''))
def text(p):
    b=gzip.open(p).read().decode('utf-8','ignore'); b=re.sub(r'(?is)<(script|style).*?</\1>',' ',b); b=re.sub(r'<[^>]+>',' ',b); b=html.unescape(b)
    return re.sub(r'\s+',' ',b)
P={
 'principal':re.compile(r'\$\s?([\d,]+(?:\.\d+)?)\s*(million|billion)\s+(?:in\s+)?(?:aggregate\s+)?principal amount',re.I),
 'coupon':re.compile(r'(\d{1,2}(?:\.\d{1,4})?(?:\s+\d/\d)?|zero)\s*(?:%|percent)\s+'+NOTE,re.I),
 'maturity':re.compile(NOTE+r'\s+due\s+(\d{4})',re.I),
 'matdate':re.compile(r'(?:notes\s+)?(?:will\s+)?mature\s+on\s+('+DATE+')',re.I),
 'rate':re.compile(r'(?:initial\s+)?conversion rate (?:for the notes )?(?:will be|of|is|equal to)\s+(?:approximately\s+)?([\d,]+\.\d+|[\d,]+)\s+shares',re.I),
 'cprice':re.compile(r'conversion price of (?:approximately\s+)?\$\s?([\d,]+\.\d+|[\d,]+)',re.I),
 'premium':re.compile(r'(?:conversion\s+)?premium of (?:approximately\s+)?(\d{1,3}(?:\.\d+)?)\s*(?:%|percent)',re.I),
 'call':re.compile(r'(?:(?:may not|will not|cannot)\s+(?:be\s+)?redeem(?:ed|able)?[^.]{0,120}?(?:prior to|before)\s+('+DATE+r')|redeem[^.]{0,160}?on or after\s+('+DATE+r')|(not be redeemable (?:by us )?prior to (?:the )?maturity|may not redeem the notes prior to (?:the )?maturity))',re.I),
 'put':re.compile(r'require (?:us|the company|[A-Z][\w&.,\s]{0,40}?)\s+to (?:re)?purchase[^.]{0,200}?on\s+('+DATE+')',re.I),
 'settle':re.compile(r'(cash,\s+shares of (?:our|its|the company\'s)?\s*common stock,?\s+or a combination|net share settle|cash up to the (?:aggregate )?principal amount|settle conversions[^.]{0,60}cash)',re.I),
}
rows=[]
for r in H.itertuples():
    if not os.path.exists(r.path): continue
    t=text(r.path); rec={'cik':str(r.cik).zfill(10),'file_date':r.file_date,'form':r.form,'id':r.id,'name':r.name,'sic':r.sic}
    for k,p in P.items():
        m=p.search(t)
        if not m: rec[k]=None; continue
        rec[k+'_ctx']=t[max(0,m.start()-90):m.end()+40]
        g=[x for x in m.groups() if x]; v=g[0] if g else None
        if k=='principal': rec[k]=num(v)*(1e9 if m.group(2).lower()=='billion' else 1e6)
        elif k=='coupon':
            v=v.lower(); 
            if v=='zero': rec[k]=0.0
            else:
                pts=v.split(); rec[k]=(float(pts[0])+FR.get(pts[1],0) if len(pts)>1 else float(pts[0]))/100
        elif k=='maturity': rec[k]=int(v)
        elif k=='matdate': rec[k]=pd.to_datetime(v,errors='coerce')
        elif k in('rate','cprice'): rec[k]=num(v)
        elif k=='premium': rec[k]=float(v)/100
        elif k=='call': rec[k]=('none' if m.group(3) else str(pd.to_datetime(v,errors='coerce').date()))
        elif k=='put': rec[k]=str(pd.to_datetime(v,errors='coerce').date())
        elif k=='settle':
            s=v.lower(); rec[k]='net_share' if ('net share' in s or 'up to the' in s) else ('flexible' if 'combination' in s else 'cash')
    rows.append(rec)
D=pd.DataFrame(rows)
D['K']=D.cprice.where(D.cprice.notna(),1000/D.rate)
D=D[D.principal.notna()&D.K.notna()&(D.maturity.notna()|D.matdate.notna())].copy()
D['mat']=D.matdate.where(D.matdate.notna(),pd.to_datetime(D.maturity.astype('Int64').astype(str)+'-12-31',errors='coerce'))
D['ikey']=D.cik+'|'+D.coupon.round(5).astype(str)+'|'+D.mat.dt.year.astype(str)
D=D.sort_values('file_date'); D.to_parquet('data/parsed_all.parquet')
I=D.groupby('ikey').agg(cik=('cik','first'),name=('name','first'),sic=('sic','first'),file_date=('file_date','first'),principal=('principal','first'),coupon=('coupon','first'),
  mat=('mat','first'),K=('K','first'),premium=('premium','first'),call=('call','first'),put=('put','first'),settle=('settle','first'),n_filings=('id','size'),n_amend=('form',lambda x:(x=='8-K/A').sum())).reset_index()
I.to_parquet('data/issues.parquet'); json.dump({'docs':int(len(rows)),'records':int(len(D)),'issues':int(len(I)),'issuers':int(I.cik.nunique())},open('parse_stats.json','w'))
print(open('parse_stats.json').read())
