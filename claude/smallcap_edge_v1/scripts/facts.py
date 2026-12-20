import zipfile, json, os, pandas as pd
Z=zipfile.ZipFile(os.path.expanduser('~/.cache/macro-compass/hist/ext/sec_bulk/companyfacts.zip'))
TAGS={'Assets','Liabilities','StockholdersEquity','StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest','Revenues','RevenueFromContractWithCustomerExcludingAssessedTax','SalesRevenueNet','RevenueFromContractWithCustomerIncludingAssessedTax',
'CostOfRevenue','CostOfGoodsAndServicesSold','CostOfGoodsSold','GrossProfit','OperatingIncomeLoss','NetIncomeLoss','ProfitLoss','NetCashProvidedByUsedInOperatingActivities','NetCashProvidedByUsedInOperatingActivitiesContinuingOperations',
'PaymentsToAcquirePropertyPlantAndEquipment','DepreciationDepletionAndAmortization','DepreciationAndAmortization','DepreciationAmortizationAndAccretionNet','LongTermDebt','LongTermDebtNoncurrent','LongTermDebtCurrent','DebtCurrent','ShortTermBorrowings',
'CashAndCashEquivalentsAtCarryingValue','CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents','AssetsCurrent','LiabilitiesCurrent','InterestExpense','IncomeTaxExpenseBenefit','CommonStockSharesOutstanding',
'WeightedAverageNumberOfSharesOutstandingBasic','WeightedAverageNumberOfDilutedSharesOutstanding','PaymentsForRepurchaseOfCommonStock','ProceedsFromIssuanceOfCommonStock','RetainedEarningsAccumulatedDeficit','ResearchAndDevelopmentExpense',
'SellingGeneralAndAdministrativeExpense','AccountsReceivableNetCurrent','InventoryNet','EarningsPerShareBasic','PaymentsOfDividends','PaymentsOfDividendsCommonStock','IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest','PreferredStockValue'}
out=[]; n=0
for name in Z.namelist():
    try: j=json.loads(Z.read(name))
    except Exception: continue
    cik=name[3:13]; f=j.get('facts',{})
    for ns,tags in (('us-gaap',f.get('us-gaap',{})),('dei',f.get('dei',{}))):
        for t,v in tags.items():
            if ns=='us-gaap' and t not in TAGS: continue
            if ns=='dei' and t!='EntityCommonStockSharesOutstanding': continue
            for unit,arr in v.get('units',{}).items():
                for x in arr:
                    fm=x.get('form','')
                    if not fm.startswith(('10-K','10-Q','20-F','40-F')): continue
                    out.append((cik,t,unit,x.get('start'),x.get('end'),x.get('val'),x.get('filed'),fm,x.get('fp'),x.get('fy')))
    n+=1
    if len(out)>3_000_000:
        pd.DataFrame(out,columns=['cik','tag','unit','start','end','val','filed','form','fp','fy']).to_parquet(f'facts_{n}.parquet'); out=[]
pd.DataFrame(out,columns=['cik','tag','unit','start','end','val','filed','form','fp','fy']).to_parquet(f'facts_{n}.parquet'); print(n)
