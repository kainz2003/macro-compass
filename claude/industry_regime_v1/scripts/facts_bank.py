import zipfile, json, os, pandas as pd
Z=zipfile.ZipFile(os.path.expanduser('~/.cache/macro-compass/hist/ext/sec_bulk/companyfacts.zip'))
TAGS={'Deposits','LoansAndLeasesReceivableNetReportedAmount','LoansAndLeasesReceivableNetOfDeferredIncome','LoansAndLeasesReceivableGrossCarryingAmount',
'FinancingReceivableExcludingAccruedInterestBeforeAllowanceForCreditLoss','InterestExpenseDeposits','LoansAndLeasesReceivableCommercialRealEstate','LoansReceivableCommercialRealEstate'}
out=[]
for name in Z.namelist():
    try: j=json.loads(Z.read(name))
    except Exception: continue
    g=j.get('facts',{}).get('us-gaap',{})
    for t in TAGS & g.keys():
        for unit,arr in g[t].get('units',{}).items():
            for x in arr:
                fm=x.get('form','')
                if fm.startswith(('10-K','10-Q')): out.append((name[3:13],t,unit,x.get('start'),x.get('end'),x.get('val'),x.get('filed'),fm,x.get('fp'),x.get('fy')))
pd.DataFrame(out,columns=['cik','tag','unit','start','end','val','filed','form','fp','fy']).to_parquet('facts_bank.parquet'); print(len(out))
