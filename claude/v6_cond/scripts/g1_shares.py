"""G1: cover-page shares outstanding for 1996-2009 S&P 500 members from EDGAR 10-K/10-Q main documents.
Stages (checkpointed in scratch v6/g1/): 1 CIK resolution with identity validation, 2 filing lists, 3 document heads + parse.
No data is written to the repo; the run log (counts) goes to claude/v6_cond/results/g1_log.json."""
import os, re, json, gzip, time, pickle, html, threading
from concurrent.futures import ThreadPoolExecutor
import numpy as np, pandas as pd, requests
from compass.hist import ciks as CK

S = '/tmp/claude-0/s/649389484484/scratchpad/'; G = S + 'v6/g1/'; os.makedirs(G + 'docs', exist_ok=True); os.makedirs(G + 'txt', exist_ok=True)
H = os.path.expanduser('~/.cache/macro-compass/hist/')
RD = '/home/user/macro-compass/claude/v6_cond/results/'; os.makedirs(RD, exist_ok=True)
HDR = CK.sec_headers(); SES = requests.Session(); SES.headers.update(HDR)
LOCK = threading.Lock(); LAST = [0.0]


def get(url, rng=None, tries=4):
    for k in range(tries):
        with LOCK:                                   # global pacing: <= ~8 requests/s
            w = LAST[0] + 0.125 - time.time()
            if w > 0:
                time.sleep(w)
            LAST[0] = time.time()
        try:
            if rng:
                r = SES.get(url, headers={'Range': f'bytes=0-{rng}'}, timeout=30, stream=True)
                if r.status_code in (200, 206):
                    body = r.raw.read(rng, decode_content=True); r.close()
                    class _R: pass
                    o = _R(); o.status_code = r.status_code; o.content = body; return o
                r.close()
            else:
                r = SES.get(url, timeout=30)
            if r.status_code in (200, 206):
                return r
            if r.status_code == 404:
                return None
        except Exception:
            pass
        time.sleep(2 ** k)
    return None


# ---------------------------------------------------------------- stage 1: CIKs
L = pickle.load(open(H + 'study/long_panel_1995.pkl', 'rb'))
uni = L['uni'].loc['1995-12':'2010-06']; mem = [c for c in uni.columns if uni[c].any()]
iv = pd.read_parquet(S + 'bor2/data/sp_membership_intervals.parquet')
P = pickle.load(open(S + 'P_jb.pkl', 'rb'))
lc = pd.read_parquet(S + 'bor2/data/label_cik.parquet').dropna(subset=['cik'])
cikmap = {}
for t in mem:
    if t in P['cmap'] and P['cmap'][t].get('cik'):
        cikmap[t] = (int(P['cmap'][t]['cik']), 'P_cmap')
for _, r in lc.iterrows():
    if r['label'] in mem and r['label'] not in cikmap:
        cikmap[r['label']] = (int(r['cik']), 'label_cik:' + str(r['how']))
try:
    mc = json.load(gzip.open(H + 'membership/ciks.json.gz'))
    for t, v in (mc.items() if isinstance(mc, dict) else []):
        c = v.get('cik') if isinstance(v, dict) else v
        if t in mem and t not in cikmap and c:
            cikmap[t] = (int(c), 'membership_ciks')
except Exception:
    pass
# names of removed members from the Wikipedia changes table
wh = pd.read_html(S + 'bor2/data/wiki_hist.html')[0]
wh.columns = ['date', 'add_t', 'add_n', 'rem_t', 'rem_n', 'reason', 'x'][:wh.shape[1]]
wh['date'] = pd.to_datetime(wh['date'], errors='coerce')
names = {}
for _, r in wh.iterrows():
    for tk, nm in ((r['rem_t'], r['rem_n']), (r['add_t'], r['add_n'])):
        if isinstance(tk, str) and isinstance(nm, str):
            names.setdefault(tk.strip(), []).append((r['date'], nm))
lk = {}
with open(S + 'bor2/data/cik-lookup-data.txt', encoding='latin-1') as f:
    for line in f:
        p = line.rstrip('\n').rsplit(':', 2)
        if len(p) >= 2 and p[0]:
            lk.setdefault(frozenset(CK.tokens(p[0])), set()).add(int(p[1]))
wd = pd.read_parquet(S + 'bor2/data/wikidata_cik.parquet').dropna(subset=['cik', 'tick'])


def sub_json(cik):
    p = G + f'sub_{cik}.json.gz'
    if os.path.exists(p):
        return json.load(gzip.open(p))
    r = get(f'https://data.sec.gov/submissions/CIK{cik:010d}.json')
    if r is None:
        return None
    j = r.json(); extra = []
    for fl in j.get('filings', {}).get('files', []):
        rr = get('https://data.sec.gov/submissions/' + fl['name'])
        if rr is not None:
            extra.append(rr.json())
    j['_extra'] = extra; json.dump(j, gzip.open(p, 'wt')); return j


def filings(j):
    rows = []
    for blk in [j.get('filings', {}).get('recent', {})] + j.get('_extra', []):
        if not blk:
            continue
        n = len(blk.get('form', []))
        for i in range(n):
            rows.append({k: blk[k][i] for k in ('form', 'filingDate', 'accessionNumber', 'primaryDocument', 'reportDate') if k in blk} | {'items': blk.get('items', [''] * n)[i]})
    return pd.DataFrame(rows)


def interval(t):
    base = t.split('-')[0]; r = iv[iv['ticker'] == t]
    if r.empty:
        r = iv[iv['ticker'] == base]
    s = r['start'].min() if len(r) else pd.Timestamp('1990-01-01'); e = r['end'].max() if len(r) and r['end'].notna().all() else pd.Timestamp('2099-01-01')
    return s, e


def files_periodic_during(cik, s, e):
    j = sub_json(cik)
    if j is None:
        return False, None
    f = filings(j)
    if f.empty:
        return False, j.get('name')
    d = pd.to_datetime(f['filingDate']); per = f['form'].str.match(r'^10-[KQ]')
    lo, hi = max(s, pd.Timestamp('1993-01-01')), min(e, pd.Timestamp('2026-12-31'))
    return bool((per & (d >= lo - pd.Timedelta(days=200)) & (d <= hi + pd.Timedelta(days=200))).any()), j.get('name')


todo = [t for t in mem if t not in cikmap]
for t in todo:
    base = t.split('-')[0]; s, e = interval(t); cands = []
    for dt, nm in names.get(base, []):
        if s - pd.Timedelta(days=400) <= dt <= e + pd.Timedelta(days=400):
            cands += [(c, 'wiki_name:' + nm) for c in lk.get(frozenset(CK.tokens(nm)), set())]
    cands += [(int(c), 'wikidata:' + str(l)) for c, l in wd[wd['tick'] == base][['cik', 'label']].values]
    ok = []
    for c, how in dict.fromkeys(cands):
        good, nm = files_periodic_during(c, s, e)
        if good:
            ok.append((c, how, nm))
    if len(ok) >= 1:
        c, how, nm = ok[0]
        cikmap[t] = (c, how + (' (ambiguous)' if len({o[0] for o in ok}) > 1 else ''))
json.dump({t: list(v) for t, v in cikmap.items()}, open(G + 'cikmap.json', 'w'))
log = {'members_1996_2009': len(mem), 'cik_resolved': len(cikmap), 'by_source': pd.Series([v[1].split(':')[0] for v in cikmap.values()]).value_counts().to_dict(),
       'ambiguous': sum('ambiguous' in v[1] for v in cikmap.values())}
print(log, flush=True)

# ---------------------------------------------------------------- stage 2: filing lists (10-K/10-Q 1995-07..2010-12)
jobs = []
for t, (cik, how) in cikmap.items():
    j = sub_json(cik)
    if j is None:
        continue
    f = filings(j)
    if f.empty:
        continue
    f = f[f['form'].isin(['10-K', '10-K405', '10-Q', '10-K/A', '10-KT', '10-QT']) & (f['filingDate'] >= '1995-07-01') & (f['filingDate'] <= '2010-12-31')]
    f = f[~f['form'].str.endswith('/A')]
    for _, r in f.iterrows():
        jobs.append((t, cik, r['form'], r['filingDate'], r['accessionNumber'], r.get('primaryDocument') or ''))
# thinning: keep every 10-K and a 10-Q only if >= 150 days after the last kept filing (2-3 values per year)
J = pd.DataFrame(jobs, columns=['t', 'cik', 'form', 'fd', 'acc', 'doc']).sort_values(['t', 'fd']); keep = []
for t, g in J.groupby('t'):
    last = None
    for r in g.itertuples(index=False):
        d = pd.Timestamp(r.fd)
        if r.form.startswith('10-K') or last is None or (d - last).days >= 150 or os.path.exists(G + f'docs/{r.acc}.json'):
            keep.append(tuple(r)); last = d
jobs = keep
log['documents'] = len(jobs); print('documents', len(jobs), flush=True)

# ---------------------------------------------------------------- stage 3: fetch heads and parse
NUM = r'(\d{1,3}(?:,\d{3}){1,4}|\d{6,12})'
PAT = [re.compile(NUM + r'\s*(?:shares|common shares)\b(?:[^.]{0,120}?)\boutstanding', re.I),
       re.compile(r'outstanding[^.]{0,200}?' + NUM + r'\s*(?:shares)?', re.I),
       re.compile(NUM + r'\s+shares\s+of\s+(?:the\s+registrant.s\s+)?(?:class\s+[ab]\s+)?common', re.I)]


def clean(txt):
    txt = re.sub(r'(?is)<(script|style).*?</\1>', ' ', txt); txt = re.sub(r'<[^>]+>', ' ', txt)
    return re.sub(r'\s+', ' ', html.unescape(txt))


def parse(txt):
    t = clean(txt) if '<' in txt[:5000] else txt
    i = t.lower().find('outstanding'); head = t[:30000]
    vals = []
    for p in PAT:
        for m in p.finditer(head):
            v = int(m.group(1).replace(',', ''))
            ctx = head[max(0, m.start() - 150): m.end() + 150].lower()
            if v >= 1_000_000 and 'preferred' not in ctx[:150] and ('$' not in head[max(0, m.start() - 3):m.start()]):
                cls = re.findall(r'class\s+([ab])\b', ctx)
                vals.append((m.start(), v, cls[0] if cls else ''))
        if vals:
            break
    if not vals:
        return None, 0
    vals.sort(); first = vals[0]
    by = {}
    for pos, v, c in vals:
        if c and c not in by and pos - first[0] < 1500:
            by[c] = v
    return (sum(by.values()) if len(by) >= 2 else first[1]), len(by)


def work(jb):
    t, cik, form, fd, acc, doc = jb
    out = G + f'docs/{acc}.json'
    if os.path.exists(out):
        return json.load(open(out))
    a = acc.replace('-', '')
    url = f'https://www.sec.gov/Archives/edgar/data/{cik}/{a}/{doc}' if doc else f'https://www.sec.gov/Archives/edgar/data/{cik}/{a}/{acc}.txt'
    r = get(url, rng=120000)
    if r is None and doc:
        r = get(f'https://www.sec.gov/Archives/edgar/data/{cik}/{a}/{acc}.txt', rng=120000)
    res = {'t': t, 'cik': cik, 'form': form, 'fd': fd, 'acc': acc, 'ok': r is not None, 'range': (r.status_code == 206) if r is not None else None}
    if r is not None:
        txt = clean(r.content.decode('latin-1', 'ignore'))[:40000]
        with gzip.open(G + f'txt/{acc}.txt.gz', 'wt') as fh:
            fh.write(txt)
        sh, ncls = parse(txt)
        res |= {'shares': sh, 'nclass': ncls}
    json.dump(res, open(out, 'w')); return res


with ThreadPoolExecutor(16) as ex:
    R = list(ex.map(work, jobs))
D = pd.DataFrame(R); D.to_parquet(G + 'cover_shares.parquet')
log |= {'fetched': int(D['ok'].sum()), 'range_honoured': float(D['range'].mean()), 'parsed': int(D['shares'].notna().sum()),
        'parse_rate': float(D['shares'].notna().sum() / max(D['ok'].sum(), 1)), 'tickers_with_any': int(D.dropna(subset=['shares'])['t'].nunique())}
json.dump(log, open(RD + 'g1_log.json', 'w'), indent=1, default=str); print(log)
