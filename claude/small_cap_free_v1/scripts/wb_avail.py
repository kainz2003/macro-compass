import pandas as pd, requests, json, os, time
B=pd.read_csv('/tmp/claude-0/s/649389484484/scratchpad/cov/baseline_1150.csv',parse_dates=['delist_date_est','last_list','left_index_by'])
out='wb_avail.jsonl'; done=set()
if os.path.exists(out): done={json.loads(l)['ticker'] for l in open(out)}
with open(out,'a') as f:
    for _,r in B.iterrows():
        if r.ticker in done: continue
        d=(r.delist_date_est if pd.notna(r.delist_date_est) else r.left_index_by)
        ts=d.strftime('%Y%m%d') if pd.notna(d) else '20140101'
        rec={'ticker':r.ticker,'target':ts}
        for k,u in [('hp',f'finance.yahoo.com/q/hp?s={r.ticker}'),('q',f'finance.yahoo.com/q?s={r.ticker}')]:
            try:
                j=requests.get('https://archive.org/wayback/available',params={'url':u,'timestamp':ts},timeout=30).json()
                c=j.get('archived_snapshots',{}).get('closest',{}); rec[k]=c.get('timestamp'); rec[k+'_url']=c.get('url')
            except Exception as e: rec[k]='err'
            time.sleep(0.5)
        f.write(json.dumps(rec)+'\n'); f.flush()
