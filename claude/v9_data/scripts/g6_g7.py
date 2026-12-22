"""Gap 6: one 13F feature (change in the share of filers holding the stock). Gap 7: short interest as a share of market cap. Both only as add-ons to T3."""
import glob, zipfile, io, time, requests; from g4_rules import *
V9 = BIG + '../v9/'; UA = {'User-Agent': os.environ['SEC_USER_AGENT']}
def cusips():
    p = V9 + 'cusip.pkl'
    if os.path.exists(p): return pickle.load(open(p, 'rb'))
    o = {}
    for y in range(2013, 2026):
        for m in ('03', '09'):
            for d_ in ('data/fails-deliver-data', 'data/frequently-requested-foia-document-fails-deliver-data', 'node/add/data_distribution', 'data/other'):
                r = requests.get(f'https://www.sec.gov/files/{d_}/cnsfails{y}{m}a.zip', headers=UA, timeout=60); time.sleep(.2)
                if r.status_code == 200: break
            if r.status_code != 200: print('FTD', y, m, r.status_code); continue
            z = zipfile.ZipFile(io.BytesIO(r.content)); d = pd.read_csv(z.open(z.namelist()[0]), sep='|', encoding='latin-1', dtype=str, on_bad_lines='skip')
            for c, s in d[['CUSIP', 'SYMBOL']].dropna().drop_duplicates().values: o.setdefault(s, {}).setdefault(c, []).append(int(y))
    pickle.dump(o, open(p, 'wb')); return o

def rawprice(T):
    p = V9 + 'rawpx.pkl'
    if os.path.exists(p): return pd.read_pickle(p)
    from concurrent.futures import ThreadPoolExecutor
    C = pickle.load(open(BIG + '../P_jb.pkl', 'rb'))['close']; C = C.loc[:, ~C.columns.duplicated()].loc['2017-12':]; C = C.groupby(C.index.to_period('M')).last()
    def sp_(t):
        try: e = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{t.split('-')[0]}?period1=1512000000&period2=1797800000&interval=1mo&events=split", headers={'User-Agent': 'Mozilla/5.0'}, timeout=30).json()['chart']['result'][0].get('events', {}).get('splits', {}); return t, [(pd.Timestamp(v['date'], unit='s').to_period('M'), v['numerator'] / v['denominator']) for v in e.values()]
        except Exception: return t, []
    with ThreadPoolExecutor(6) as ex: S_ = dict(ex.map(sp_, [t for t in T if t in C]))
    o = {t: C[t] * np.prod([np.where(C.index < d, k, 1.) for d, k in v], axis=0) if v else C[t] for t, v in S_.items()}; print('splits applied to', sum(bool(v) for v in S_.values()), 'names'); o = pd.DataFrame(o); o.to_pickle(p); return o
if __name__ == '__main__':
    cu = cusips(); Q = {}
    for f in glob.glob(V9 + 'f13/*.parquet'):
        d = pl.read_parquet(f).with_columns(pl.col('PERIODOFREPORT').str.to_titlecase().str.strptime(pl.Date, '%d-%b-%Y', strict=False).alias('p')); p = d.group_by('p').len().sort('len')['p'][-1]; x = d.filter(pl.col('p') == p); Q[pd.Period(p, 'Q')] = (dict(zip(x['CUSIP'], x['holders'])), x['holders'].max())
    qs = sorted(Q); print('quarters', len(qs), qs[0], qs[-1]); c = pickle.load(open(O6 + 'ctx_all.pkl', 'rb'))['mask'].astype(bool); c.index = c.index.to_period('M'); T = [t for t in c if c.loc['2013':, t].any()]; base = lambda t: t.split('-')[0].replace('.', '')
    def hold(t, q): v = [Q[q][0][x] for x in cu.get(base(t), {}) if x in Q[q][0]]; return max(v) / Q[q][1] if v else np.nan
    Hd = pd.DataFrame({t: {q: hold(t, q) for q in qs} for t in T}); full = pd.period_range(qs[0], qs[-1], freq='Q'); Hd = Hd.reindex(full); dH = Hd.diff(); mon = pd.period_range('2013-06', '2025-11', freq='M'); X = pd.DataFrame({m: dH.loc[(m - 2).asfreq('Q') if (m - 2).month % 3 == 0 else (m - 2).asfreq('Q') - 1] if ((m - 2).asfreq('Q') if (m - 2).month % 3 == 0 else (m - 2).asfreq('Q') - 1) in dH.index else pd.Series(np.nan, T) for m in mon}).T; X.index = pd.PeriodIndex(X.index, freq='M'); brd = slotpanel(X)
    s1 = pd.read_parquet(V9 + 'si_2018.parquet')[['ticker', 'date', 'value']]; s2 = pd.read_parquet(os.path.expanduser('~/.cache/macro-compass/hist/ext/finra_si/history_shares.parquet')); s1['ticker'] = s1.ticker.str.replace('/', ''); s2['ticker'] = s2.ticker.astype(str).str.replace(r'[./-]', '', regex=True); s = pd.concat([s1, s2]).groupby(['date', 'ticker']).value.max().unstack(); mon = pd.period_range('2018-01', '2025-11', freq='M'); rows = {}
    for m in mon: z = s[s.index <= m.end_time - pd.Timedelta(days=12)]; rows[m] = z.iloc[-1] if len(z) else pd.Series(dtype=float)   # FINRA publishes about 8 business days after settlement
    Sx = pd.DataFrame(rows).T; Sx = pd.DataFrame({t: Sx[base(t)] for t in T if base(t) in Sx}); Sx.index = mon; si = slotpanel(Sx); pr = slotpanel(rawprice([t for t in T if c.loc['2018':, t].any()])); sh = -si * pr / cap; print('SI share of cap, median by year', {y: float(np.nanmedian((-sh)[mi[f'{y}-06']][sp[mi[f'{y}-06']]])) for y in (2018, 2020, 2022, 2025)}); o = []; b0 = T3('SP')
    for n, x, a, b in (('13F breadth change', brd, '2013-08', '2025-11'), ('short interest / cap', sh, '2018-01', '2025-11')):
        for lab, (p, q) in dict(all=(a, b), first_half=(a, '2019-12' if '13F' in n else '2021-06'), second_half=('2020-01' if '13F' in n else '2021-07', b)).items():
            tt = np.arange(mi[p], mi[q] + 1); cov = np.isfinite(x[tt][sp[tt]]).mean(); bs, ic = bsic(x, 'SP', tt); B, A = run(b0, 'SP', tt), run(np.where(np.isfinite(R_(x, 'SP')), .7 * R_(b0, 'SP') + .3 * R_(x, 'SP'), b0), 'SP', tt); m0, m1 = met(B), met(A); o.append(dict(feature=n, window=lab, start=p, end=q, coverage=cov, ic=np.nanmean(ic), ic_t=np.nanmean(ic) / np.nanstd(ic) * np.isfinite(ic).sum() ** .5, buy_sell_yr=np.nanmean(bs) * 12, d_sharpe=m1['sharpe'] - m0['sharpe'], d_active=m1['active'] - m0['active']))
    D = pd.DataFrame(o); D.round(4).to_csv(RDD + 'g6_g7_features.csv', index=False); print(D.round(3).to_string(index=False)); aa = {q: Q[q][0].get('037833100') for q in qs[-3:]}; print('Apple holders', aa)
