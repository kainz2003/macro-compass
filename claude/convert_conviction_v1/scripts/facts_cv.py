import zipfile, json, os, pandas as pd
Z=zipfile.ZipFile(os.path.expanduser('~/.cache/macro-compass/hist/ext/sec_bulk/companyfacts.zip'))
T={'ConvertibleNotesPayable','ConvertibleNotesPayableCurrent','ConvertibleDebtNoncurrent','ConvertibleDebt','ConvertibleDebtCurrent',
'DebtInstrumentConvertibleConversionPrice1','DebtInstrumentConvertibleConversionRatio1','DebtInstrumentInterestRateStatedPercentage',
'ShareBasedCompensation','AllocatedShareBasedCompensationExpense','RevenueRemainingPerformanceObligation'}
out=[]
for name in Z.namelist():
    try: g=json.loads(Z.read(name)).get('facts',{}).get('us-gaap',{})
    except Exception: continue
    for t in T & g.keys():
        for unit,arr in g[t].get('units',{}).items():
            for x in arr:
                if x.get('form','').startswith(('10-K','10-Q')): out.append((name[3:13],t,unit,x.get('start'),x.get('end'),x.get('val'),x.get('filed'),x.get('form')))
pd.DataFrame(out,columns=['cik','tag','unit','start','end','val','filed','form']).to_parquet('facts_cv.parquet'); print(len(out))
