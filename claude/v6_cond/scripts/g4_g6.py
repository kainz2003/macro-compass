"""G4: KF49 industries 1926+ (VW monthly returns, BE/ME, firm counts, size) + stock -> KF49 via SEC SIC; G6: event coverage."""
import os, re, io, json, gzip, glob, zipfile, pickle, numpy as np, pandas as pd
S = '/tmp/claude-0/s/649389484484/scratchpad/'; O = S + 'v6/'; RD = '/home/user/macro-compass/claude/v6_cond/results/'
H = os.path.expanduser('~/.cache/macro-compass/hist/')
txt = zipfile.ZipFile(S + 'bor2/data/49_Industry_Portfolios_CSV.zip').read('49_Industry_Portfolios.csv').decode('latin-1')
secs = re.split(r'\n\s*\n(?=\s*[A-Z][^\n]*\n\s*,)', txt)
def grab(title_rx):
    for s in secs:
        lines = s.strip().splitlines()
        if lines and re.search(title_rx, lines[0], re.I):
            df = pd.read_csv(io.StringIO('\n'.join(lines[1:])), index_col=0); df.index = df.index.astype(str).str.strip()
            df = df[df.index.str.fullmatch(r'\d{4}(\d{2})?')]
            return df.apply(pd.to_numeric, errors='coerce').replace([-99.99, -999], np.nan)
    return None
vw = grab(r'Average Value Weighted Returns -- Monthly'); nf = grab(r'Number of Firms'); sz = grab(r'Average Firm Size'); be = grab(r'Sum of BE / Sum of ME')
vw.index = pd.to_datetime(vw.index, format='%Y%m') + pd.offsets.MonthEnd(0); vw = vw / 100
for d in (nf, sz):
    d.index = pd.to_datetime(d.index, format='%Y%m') + pd.offsets.MonthEnd(0)
be.index = pd.to_datetime(be.index + '12', format='%Y%m') + pd.offsets.MonthEnd(0)   # annual BE/ME of year y (BE fy y-1 / ME Dec y-1) -> usable from June y+... use July y
be_m = be.copy(); be_m.index = be_m.index + pd.DateOffset(months=7); be_m.index = be_m.index + pd.offsets.MonthEnd(0)
be_m = be_m.reindex(vw.index, method='ffill')
mcap = (nf * sz)
# SIC -> KF49 (Siccodes49)
sc = zipfile.ZipFile(S + 'bor2/data/Siccodes49.zip'); st = sc.read(sc.namelist()[0]).decode('latin-1')
rng, cur = [], None
for ln in st.splitlines():
    m = re.match(r'\s*(\d+)\s+(\S+)\s', ln); r = re.match(r'\s*(\d{4})-(\d{4})', ln)
    if m and not r:
        cur = m.group(2)
    elif r and cur:
        rng.append((int(r.group(1)), int(r.group(2)), cur))
def kf49(sic):
    for a, b, n in rng:
        if a <= sic <= b:
            return n
    return 'Other'
sic = {}
for p in glob.glob(O + 'g1/sub_*.json.gz') + glob.glob(H + 'sec_sub/*.json.gz'):
    try:
        j = json.load(gzip.open(p)); c = int(j.get('cik')) if j.get('cik') else int(re.findall(r'(\d+)', os.path.basename(p))[-1])
        if j.get('sic'):
            sic[c] = int(j['sic'])
    except Exception:
        pass
cm = json.load(open(O + 'g1/cikmap.json')); P = pickle.load(open(S + 'P_jb.pkl', 'rb'))
t2c = {t: v[0] for t, v in cm.items()} | {t: int(v['cik']) for t, v in P['cmap'].items() if v.get('cik')}
t2kf = {t: kf49(sic[c]) for t, c in t2c.items() if c in sic}
pickle.dump({'vw': vw, 'bm': be_m, 'mcap': mcap, 'nf': nf, 't2kf': t2kf}, open(O + 'kf49.pkl', 'wb'))
# G6 coverage: 8-K item 2.02 events from full submissions JSON (g1 set)
ev = []
for p in glob.glob(O + 'g1/sub_*.json.gz'):
    j = json.load(gzip.open(p))
    for blk in [j.get('filings', {}).get('recent', {})] + j.get('_extra', []):
        if not blk:
            continue
        for f, d, it in zip(blk.get('form', []), blk.get('filingDate', []), blk.get('items', [''] * len(blk.get('form', [])))):
            if f == '8-K' and '2.02' in str(it):
                ev.append((j.get('cik'), d))
E = pd.DataFrame(ev, columns=['cik', 'date']); E['year'] = E['date'].str[:4].astype(int)
ins = pickle.load(open(S + 'ins_sig.pkl', 'rb'))
g6 = {'kf49_months': int(vw.notna().all(axis=1).sum()), 'kf49_start': str(vw.index.min().date()), 'stock_kf49_mapped': len(t2kf),
      '8k_202_events': len(E), '8k_202_ciks': int(E['cik'].nunique()) if len(E) else 0,
      '8k_202_first_year': int(E['year'].min()) if len(E) else None, '8k_202_events_by_year_2004_2009': E[E['year'].between(2004, 2009)].groupby('year').size().to_dict(),
      'insider_signal_months': [str(ins['cluster_buy'].index.min().date()), str(ins['cluster_buy'].index.max().date())]}
json.dump(g6, open(RD + 'g4_g6.json', 'w'), indent=1, default=str); print(g6)
