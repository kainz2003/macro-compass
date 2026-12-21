"""factors_v1 data pull + parse (cached to scratch fac/data). Raw data never committed."""
import os, io, re, json, zipfile, urllib.request, pickle, numpy as np, pandas as pd
D = '/tmp/claude-0/s/649389484484/scratchpad/fac/data'
KF = 'https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/'
def get(u, f, ua='Mozilla/5.0'):
    p = f'{D}/{f}'
    if not os.path.exists(p):
        try: open(p, 'wb').write(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': ua}), timeout=180).read())
        except Exception as e: return None
    return open(p, 'rb').read()
def kf_blocks(name):
    b = get(KF + name + '.zip', name + '.zip')
    if b is None: return None
    z = zipfile.ZipFile(io.BytesIO(b)); out = {}
    for fn in z.namelist():
        L = z.read(fn).decode('latin1').splitlines(); title = fn; i = 0
        while i < len(L):
            l = L[i]; p = [x.strip() for x in l.split(',')]
            if (l.startswith(',') or (p[0] == '' and len(p) > 2)) and i + 1 < len(L) and re.match(r'^\s*\d{6}\s*,', L[i + 1]):
                cols = p[1:]; rows = []; i += 1
                while i < len(L) and re.match(r'^\s*\d{6}\s*,', L[i]):
                    q = [x.strip() for x in L[i].split(',')]; rows.append([q[0]] + [float(x) if x not in ('', ) else np.nan for x in q[1:len(cols) + 1]]); i += 1
                d = pd.DataFrame(rows, columns=['m'] + cols); d.index = pd.PeriodIndex(d.m, freq='M'); d = d.drop(columns='m')
                d = d.where(d > -99.98) / 100
                key = f'{fn}|{title.strip()}'; k2 = key; j = 2
                while k2 in out: k2 = f'{key}#{j}'; j += 1
                out[k2] = d; continue
            if l.strip() and not re.match(r'^\s*\d{4}\s*,', l): title = l
            i += 1
    return out
names = ['F-F_Research_Data_Factors_CSV', 'F-F_Research_Data_5_Factors_2x3_CSV', 'F-F_Momentum_Factor_CSV', 'Portfolios_Formed_on_ME_CSV', 'Portfolios_Formed_on_BE-ME_CSV',
         'Portfolios_Formed_on_E-P_CSV', '10_Portfolios_Prior_12_2_CSV', 'Portfolios_Formed_on_OP_CSV', 'Portfolios_Formed_on_VAR_CSV', 'Portfolios_Formed_on_D-P_CSV',
         'Portfolios_Formed_on_BETA_CSV', 'Developed_ex_US_5_Factors_CSV', 'Developed_ex_US_Mom_Factor_CSV', 'Emerging_5_Factors_CSV', 'Emerging_MOM_Factor_CSV', 'F-F_International_Indices']
KFD, conn = {}, {}
for n in names:
    r = kf_blocks(n); conn['KF:' + n] = r is not None
    if r: KFD[n] = r
AQ = {}
for k, u in [('BAB', 'https://www.aqr.com/-/media/AQR/Documents/Insights/Data-Sets/Betting-Against-Beta-Equity-Factors-Monthly.xlsx'),
             ('QMJ', 'https://www.aqr.com/-/media/AQR/Documents/Insights/Data-Sets/Quality-Minus-Junk-Factors-Monthly.xlsx')]:
    b = get(u, k + '.xlsx'); conn['AQR:' + k] = b is not None
    if b:
        x = pd.read_excel(io.BytesIO(b), sheet_name=k + ' Factors' if k != 'QMJ' else 'QMJ Factors', header=None)
        h = x.index[x.iloc[:, 0].astype(str).str.upper().str.strip() == 'DATE'][0]; d = x.iloc[h + 1:].copy(); d.columns = x.iloc[h].astype(str).str.strip()
        d['DATE'] = pd.to_datetime(d['DATE'], errors='coerce'); d = d.dropna(subset=['DATE']); d.index = d.DATE.dt.to_period('M'); AQ[k] = d.drop(columns='DATE').apply(pd.to_numeric, errors='coerce')
FR = {}
for s in ['USREC', 'GS10', 'TB3MS', 'BAA']:
    b = get(f'https://api.stlouisfed.org/fred/series/observations?series_id={s}&api_key={os.environ["FRED_API_KEY"]}&file_type=json', f'fred_{s}.json'); conn['FRED:' + s] = b is not None
    if b:
        j = json.loads(b); v = pd.to_numeric(pd.Series({o['date']: o['value'] for o in j['observations']}), errors='coerce'); v.index = pd.PeriodIndex(pd.to_datetime(v.index), freq='M'); FR[s] = v.groupby(level=0).last()
import yfinance as yf
ETF = {}
for t in ['SPY', 'IWM', 'SIZE', 'VLUE', 'MTUM', 'QUAL', 'USMV', 'VYM', 'EFA', 'EFAV', 'IQLT', 'IMTM', 'IVLU', 'IDV', 'EEM', 'EEMV']:
    f = f'{D}/yf_{t}.parquet'
    if not os.path.exists(f):
        try:
            h = yf.Ticker(t).history(period='max', auto_adjust=False)
            if len(h): h.index = h.index.tz_localize(None); h.to_parquet(f)
        except Exception: pass
    conn['yfinance:' + t] = os.path.exists(f)
    if os.path.exists(f):
        h = pd.read_parquet(f); m = h['Adj Close'].groupby(h.index.to_period('M')).last(); ETF[t] = (m.pct_change(), h.index.min())
pickle.dump(dict(KF=KFD, AQ=AQ, FR=FR, ETF=ETF, conn=conn), open(f'{D}/all.pkl', 'wb'))
print(json.dumps(conn)); print({k: [kk.split('|')[1][:50] for kk in v][:8] for k, v in KFD.items() if 'International' in k or 'Emerging_5' in k})
print({k: list(v.columns)[:30] for k, v in AQ.items()})
