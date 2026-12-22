"""Gaps 2 and 8: classify index exits from EDGAR filings (Form 25 -> 8-K -> Form 15 -> proxy/tender forms), score against delist-detection's hand-labelled cases, read cash/stock terms from the closing 8-K."""
import os, re, json, html, time, zipfile, pickle, threading, requests, numpy as np, pandas as pd
from concurrent.futures import ThreadPoolExecutor
L = os.environ['L'] + '/'; H = os.path.expanduser('~/.cache/macro-compass/hist/'); TR = L + 'tp/royelee_delist-detection/data/'; RDD = '/home/user/macro-compass/claude/v9_data/results/'; UA = {'User-Agent': os.environ['SEC_USER_AGENT']}
Z = zipfile.ZipFile(H + 'ext/sec_bulk/submissions.zip'); NM = set(Z.namelist()); FC = L + 'v9/fil.pkl'; CA = pickle.load(open(FC, 'rb')) if os.path.exists(FC) else {}
def filings(c):
    if c in CA: return CA[c]
    n = f'CIK{int(c):010d}.json'
    if n not in NM: CA[c] = None; return None
    j = json.loads(Z.read(n)); X = [j['filings']['recent']] + [json.loads(Z.read(f['name'])) for f in j['filings'].get('files', []) if f['name'] in NM]; d = pd.concat([pd.DataFrame({k: x[k] for k in ('accessionNumber', 'filingDate', 'form', 'items', 'primaryDocument')}) for x in X]); d['d'] = pd.to_datetime(d.filingDate); CA[c] = d.sort_values('d').reset_index(drop=True); return CA[c]
def classify(c, start, end=None, near=None):
    """start: last date the security is known to be listed (search forward); near: last trading or removal date when known"""
    F = filings(c)
    if F is None or not len(F): return dict(kind='no filings')
    s = pd.Timestamp(start); w = F[(F.d >= s - pd.Timedelta(days=5))]; D = pd.Timedelta; f25 = w[w.form.isin(['25', '25-NSE'])]; f15 = w[w.form.str.startswith('15-1') | w.form.str.startswith('15F')]
    if near is not None: nr = pd.Timestamp(near); f25, f15 = f25[(f25.d - nr).abs() <= D(days=150)], f15[(f15.d - nr).abs() <= D(days=150)]
    A = F[F.form.isin(['10-K', '10-Q', '10-K405'])]
    def ev(T):
        k = F[(F.form.str[:3] == '8-K') & (F.d >= T - D(days=730)) & (F.d <= T + D(days=60))]; it = lambda q, a, b: k[(k.d >= T - D(days=a)) & (k.d <= T + D(days=b)) & np.array([bool(set(str(x).split(',')) & q) for x in k['items']], bool)]
        bk = it({'1.03'} | ({'3'} if T.year < 2005 else set()), 730, 60); mg = it({'2.01', '5.01'} | ({'1', '2'} if T.year < 2005 else set()), 25, 25); px = F[F.form.isin(['DEFM14A', 'DEFM14C', 'SC 14D9', 'SC TO-T', 'PREM14A', '425', 'SC 13E3', 'SC14D9', 'S-4']) & (F.d >= T - D(days=420)) & (F.d <= T + D(days=10))]; nt = it({'3.01'}, 200, 20); later = A[A.d > T + D(days=200)]; return bk, mg, px, nt, later
    if near is not None and nr > pd.Timestamp('2026-10-31'): return dict(kind='listed or transferred', when=near, basis='still trading')
    def judge(T, notice):
        bk, mg, px, nt, later = ev(T); alive = len(later) > 0; near_ = px[px.d >= T - D(days=420)]; m8 = mg.iloc[-1] if len(mg) else (nt[(nt.d - T).abs() <= D(days=25)].iloc[-1] if len(nt[(nt.d - T).abs() <= D(days=25)]) else None); done = m8 is not None and len(near_[~near_.form.isin(['S-4', '425'])]) > 0
        if len(bk) and not (done and bk.d.max() < T - D(days=300)): return 'bankruptcy', m8, px
        if done and notice: return 'merger', m8, px
        if alive: return 'listed or transferred', m8, px
        if len(px) or len(mg): return 'merger', m8, px
        return ('performance' if len(nt) else 'voluntary or unknown'), m8, px
    T = k = None
    for x in list(f25.d) + list(f15.d):      # first notice that ends the company's own listing; notices for one class of a surviving filer are skipped
        k, m8, px = judge(x, True); T = x
        if k != 'listed or transferred': break
    src = 'Form 25/15'
    if T is None or k == 'listed or transferred':
        if near is None and T is None: return dict(kind='still listed')
        if near is not None and T is None: T = nr; src = 'date'; k, m8, px = judge(T, False)
    o = dict(kind=k, when=str(T.date()), basis=src)
    if k == 'merger':
        q = m8 if m8 is not None else (px.iloc[-1] if len(px) else None)
        if q is not None: o |= dict(acc=q.accessionNumber, doc=q.primaryDocument, form=q.form)
    return o
lock, last = threading.Lock(), [0.]
def terms(c, o):
    p = L + f'v9/m8/{o["acc"]}.txt'
    if not os.path.exists(p):
        with lock: time.sleep(max(0, last[0] + .3 - time.time())); last[0] = time.time()
        u = f'https://www.sec.gov/Archives/edgar/data/{int(c)}/' + (o['acc'].replace('-', '') + '/' + o['doc'] if o.get('doc') else o['acc'] + '.txt')
        try: r = requests.get(u, headers=UA, timeout=40); x = r.text[:600000] if r.status_code == 200 else ''
        except Exception: x = ''
        open(p, 'w').write(re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', x)))[:120000])
    x = open(p).read(); a = [float(v) for v in re.findall(r'\$ ?(\d{1,4}\.\d{1,3})(?=[^$]{0,60}(?:in cash|cash))', x)]; a += [float(v) for v in re.findall(r'cash[^$.;]{0,60}\$ ?(\d{1,4}\.\d{2})', x)]; st = re.findall(r'(\d{1,2}\.\d{2,6}) (?:of a |of an |fully paid |validly issued |newly issued |duly |ordinary |American |shares? )', x) + re.findall(r'(?i)exchange ratio (?:of|was|is) (\d+\.\d+)', x); cash = bool(a) or bool(re.search(r'(?i)right to receive[^.]{0,200}cash', x)); stock = bool(st) or bool(re.search(r'(?i)right to receive[^.]{0,120}(?:shares? of|common stock of)', x) and not a)
    if not x: return dict(terms='no text')
    return dict(terms='cash and stock' if cash and stock else 'cash' if cash else 'stock' if stock else 'not stated', cash=pd.Series(a).mode().iloc[0] if a else None, ratio=st[0] if st else None)
def full(a):
    c, start, near, tag = a; o = classify(c, start, near=near) if c else dict(kind='no CIK'); return tag | dict(cik=c) | o | (terms(c, o) if o.get('acc') else {})
if __name__ == '__main__':
    os.makedirs(L + 'v9/m8', exist_ok=True); a = pd.read_csv(TR + 'accuracy_audit.csv'); a = a[a.issuer_cik.notna()]; lab = np.where(a.exit_kind == 'merger', 'merger', np.where(a.exit_kind == 'dropped', 'dropped', np.where(a.terminal == 'active', 'listed', 'other'))); a['lab'] = lab; a = a[a.lab != 'other']
    P = pickle.load(open(L + 'P_jb.pkl', 'rb')); cm = pickle.load(open(L + 'v9/cikmap.pkl', 'rb')); M = pickle.load(open(L + 'v6/w1.pkl', 'rb'))['mask'].astype(bool); M.index = M.index.to_period('M'); lastm = {t: M.index[M[t]].max() for t in M if M[t].any()}; ex = {t: m for t, m in lastm.items() if m < M.index[-1]}; J = []
    for t, m in ex.items(): lt = (P['actions'].get(t) or {}).get('last_traded'); n = pd.Timestamp(lt) if isinstance(lt, str) else (m + 1).to_timestamp(); J.append((cm.get(t), n - pd.Timedelta(days=150), n, dict(ticker=t, last_member=str(m), old_label=(P['actions'].get(t) or {}).get('event'))))
    A = [(int(r.issuer_cik), r.on, None, dict(ticker=r.ticker, on=r.on, group=r.group, label=r.lab)) for r in a.itertuples()]
    for c in sorted({x[0] for x in A + J if x[0]}): filings(c)
    pickle.dump(CA, open(FC, 'wb'))
    with ThreadPoolExecutor(6) as p: T = pd.DataFrame(p.map(full, A)); E = pd.DataFrame(p.map(full, J))
    T.to_csv(L + 'v9/truth_run.csv', index=False); E.to_csv(L + 'v9/exits.csv', index=False); mp = {'bankruptcy': 'dropped', 'performance': 'dropped', 'voluntary or unknown': 'dropped', 'listed or transferred': 'listed', 'still listed': 'listed'}; T['pred'] = T.kind.map(mp).fillna(T.kind); print(pd.crosstab(T.label, T.kind).to_string()); T['ok'] = T.pred == T.label; print('accuracy all', round(T.ok.mean(), 3), T.groupby('group').ok.agg(['mean', 'size']).round(2).to_dict('index')); s = T[T.label.isin(['merger', 'dropped'])].sample(50, random_state=1); print('random 50 (merger or dropped)', s.ok.mean()); h = T[T.group == 'random']; print('held-out random group', h.ok.mean(), len(h), h[~h.ok][['ticker', 'on', 'label', 'kind']].head(12).to_dict('records')); json.dump(dict(all=T.ok.mean(), n=len(T), sample50=s.ok.mean(), random_group=h.ok.mean(), n_random=len(h)), open(RDD + 'g2_accuracy.json', 'w'))
    print('exits', len(E), E.kind.value_counts().to_dict()); print(E.terms.value_counts().to_dict()); print(pd.crosstab(E.old_label.fillna('before 2008'), E.kind).to_string())
