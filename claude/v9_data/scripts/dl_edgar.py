"""Gaps 3 and 4: for S&P members, the 10-K filed in sampled years -> SIC in the filing header; EX-27 tags in 1996-2001; statement rows from a 60-firm sample of 2005 and 2010 10-Ks. Raw text is not kept."""
import os, re, json, gzip, time, zipfile, pickle, threading, html, numpy as np, pandas as pd, requests
from concurrent.futures import ThreadPoolExecutor
L = os.environ['L'] + '/'; H = os.path.expanduser('~/.cache/macro-compass/hist/'); O = L + 'v9/edgar.pkl'; UA = {'User-Agent': os.environ['SEC_USER_AGENT']}
P = pickle.load(open(L + 'P_jb.pkl', 'rb')); mask = pickle.load(open(L + 'v6/w1.pkl', 'rb'))['mask'].astype(bool); mem = set(mask.columns); cm = {t: int(v['cik']) for t, v in P['cmap'].items() if v.get('cik') and t in mem}; lc = pd.read_parquet(L + 'bor2/data/label_cik.parquet').dropna(subset=['cik'])
for r in lc.to_dict('records'):
    if r['label'] in mem and r['label'] not in cm: cm[r['label']] = int(r['cik'])
mc = json.load(gzip.open(H + 'membership/ciks.json.gz'))
for t, v in (mc.items() if isinstance(mc, dict) else []):
    c = v.get('cik') if isinstance(v, dict) else v
    if t in mem and t not in cm and isinstance(c, (int, str)) and str(c).isdigit(): cm[t] = int(c)
Z = zipfile.ZipFile(H + 'ext/sec_bulk/submissions.zip'); NM = set(Z.namelist()); lock, zl, last = threading.Lock(), threading.Lock(), [0.]
def filings(c):
    n = f'CIK{c:010d}.json'
    if n not in NM: return None, pd.DataFrame()
    with zl: j = json.loads(Z.read(n)); X = [j['filings']['recent']] + [json.loads(Z.read(f['name'])) for f in j['filings'].get('files', []) if f['name'] in NM]
    d = pd.concat([pd.DataFrame({k: x[k] for k in ('accessionNumber', 'filingDate', 'form', 'primaryDocument')}) for x in X]); return j.get('sic'), d[d.form.isin(['10-K', '10-K405', '10-KT', '10-K405/A', '10-KSB'])].sort_values('filingDate')
def get(u, full):
    for k in range(3):
        with lock: w = last[0] + .13 - time.time(); time.sleep(max(w, 0)); last[0] = time.time()
        try:
            r = requests.get(u, headers=UA, stream=True, timeout=40)
            if r.status_code != 200: r.close(); return None
            if not full: b = next(r.iter_content(6000)); r.close(); return b.decode('latin-1')
            b = b''
            for x in r.iter_content(1 << 18):
                b += x
                if len(b) > 1.2e7: break
            r.close(); return b.decode('latin-1')
        except Exception: time.sleep(1 + k)
def rows_(t):
    t = html.unescape(re.sub(r'<[^>]+>', ' ', re.sub(r'(?i)</t[dr]>', ' | ', t))); t = re.sub(r'[\s|$]+', ' ', t); o = {}
    for k, p in dict(ocf=r'net cash (?:provided by|from|flows? from|provided from)(?: \(used (?:in|for)\))? (?:operating activities|operations)', capex=r'(?:capital expenditures|purchases? of property|additions to property|expenditures for property|payments for property)[^0-9(]{0,80}', assets=r'total assets', ni=r'net (?:income|earnings)(?: \(loss\))?').items():
        v = []
        for m in re.finditer(r'(?i)' + p + r'[ :.]*(\(? ?[\d,]{3,}(?:\.\d+)? ?\)?)[ ]+(\(? ?[\d,]{3,})', t):
            f = lambda s: float(re.sub(r'[^\d.]', '', s) or 0) * (-1 if '(' in s else 1); v.append((f(m.group(1)), f(m.group(2))))
        o[k] = v[:12]
    return o
def job(a):
    t, c, y, kind = a; sic, F = filings(c); r = dict(ticker=t, cik=c, year=y, kind=kind, cur_sic=sic)
    if not len(F): return r | dict(err='no filings')
    f = F[F.filingDate.str[:4] == str(y)]
    if not len(f): return r | dict(err='no 10-K that year')
    f = f.iloc[0]; base = f'https://www.sec.gov/Archives/edgar/data/{c}/'; r |= dict(filed=f.filingDate, acc=f.accessionNumber)
    if kind == 'stmt': x = get(base + f.accessionNumber.replace('-', '') + '/' + f.primaryDocument, True) if f.primaryDocument else get(base + f.accessionNumber + '.txt', True); return r | (rows_(x) if x else dict(err='no text'))
    x = get(base + f.accessionNumber + '.txt', y <= 2001)
    if not x: return r | dict(err='no text')
    m = re.search(r'STANDARD INDUSTRIAL CLASSIFICATION:.*?\[(\d{4})\]', x[:6000]); r['sic'] = m.group(1) if m else None
    if y <= 2001:
        e = re.search(r'(?s)<TYPE>EX-27.*?</TEXT>', x); r['ex27'] = {k: v.replace(',', '') for k, v in re.findall(r'<([A-Z&\-]+)>\s+(\(?-?[\d,\.]+\)?)', e.group(0))} if e else None
    return r
if __name__ == '__main__':
    J = []; print('members with CIK', len(cm), 'of', len(mem), flush=True)
    for y in (1997, 1999, 2001, 2003, 2005, 2007, 2009, 2013, 2017, 2021, 2025): d = mask.index[(mask.index.year == y)]; k = mask.loc[d].any(); J += [(t, cm[t], y, 'sic') for t in k.index[k] if t in cm]
    rng = np.random.default_rng(3); s = [t for t in P['cmap'] if t in cm and mask.loc['2010', t].any() and mask.loc['2005', t].any()] ; s = list(rng.permutation(s)[:60]); J = [(t, cm[t], y, 'stmt') for t in s for y in (2010, 2005)] + J; print('jobs', len(J), flush=True); R = []; pickle.dump(cm, open(L + 'v9/cikmap.pkl', 'wb'))
    with ThreadPoolExecutor(8) as ex:
        for i, r in enumerate(ex.map(job, J)): R.append(r); (i % 500 == 499) and (pickle.dump(R, open(O, 'wb')), print(i + 1, flush=True))
    pickle.dump(R, open(O, 'wb')); print('done', len(R), flush=True)
