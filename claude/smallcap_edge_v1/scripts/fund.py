import pandas as pd, numpy as np, glob
F=pd.concat([pd.read_parquet(f) for f in glob.glob('facts_*.parquet')])
X=pd.read_parquet('master.parquet'); ciks=set(X.cik.dropna())
F=F[F.cik.isin(ciks)&F.unit.isin(['USD','shares','USD/shares'])].copy()
F['end']=pd.to_datetime(F.end,errors='coerce'); F['start']=pd.to_datetime(F.start,errors='coerce'); F['filed']=pd.to_datetime(F.filed,errors='coerce')
F=F.dropna(subset=['end','filed','val'])
F['dur']=(F.end-F.start).dt.days
# first-reported value per (cik, tag, start, end): point-in-time, no restatement look-ahead
F=F.sort_values('filed').drop_duplicates(['cik','tag','start','end'],keep='first')
inst=F[F.start.isna()]; ann=F[F.dur.between(340,390)]; qtr=F[F.dur.between(80,100)]
def coalesce(df,groups,cols):
    out={}
    for name,tags in groups.items():
        d=df[df.tag.isin(tags)].copy(); d['o']=d.tag.map({t:i for i,t in enumerate(tags)})
        d=d.sort_values(['o']).drop_duplicates(cols,keep='first')
        out[name]=d.set_index(cols)[['val','filed']].rename(columns={'val':name,'filed':name+'_f'})
    return pd.concat(out.values(),axis=1)
IG={'assets':['Assets'],'liab':['Liabilities'],'equity':['StockholdersEquity','StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest'],
 'cash':['CashAndCashEquivalentsAtCarryingValue','CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents'],'ca':['AssetsCurrent'],'cl':['LiabilitiesCurrent'],
 'ltd':['LongTermDebtNoncurrent','LongTermDebt'],'std':['LongTermDebtCurrent','DebtCurrent','ShortTermBorrowings'],'shares':['EntityCommonStockSharesOutstanding','CommonStockSharesOutstanding'],
 'ar':['AccountsReceivableNetCurrent'],'inv':['InventoryNet'],'re':['RetainedEarningsAccumulatedDeficit'],'pref':['PreferredStockValue']}
DG={'rev':['Revenues','RevenueFromContractWithCustomerExcludingAssessedTax','SalesRevenueNet','RevenueFromContractWithCustomerIncludingAssessedTax'],'cogs':['CostOfRevenue','CostOfGoodsAndServicesSold','CostOfGoodsSold'],
 'gp':['GrossProfit'],'oi':['OperatingIncomeLoss'],'ni':['NetIncomeLoss','ProfitLoss'],'cfo':['NetCashProvidedByUsedInOperatingActivities','NetCashProvidedByUsedInOperatingActivitiesContinuingOperations'],
 'capex':['PaymentsToAcquirePropertyPlantAndEquipment'],'da':['DepreciationDepletionAndAmortization','DepreciationAndAmortization','DepreciationAmortizationAndAccretionNet'],'intexp':['InterestExpense'],
 'tax':['IncomeTaxExpenseBenefit'],'buyback':['PaymentsForRepurchaseOfCommonStock'],'issue':['ProceedsFromIssuanceOfCommonStock'],'rd':['ResearchAndDevelopmentExpense'],'sga':['SellingGeneralAndAdministrativeExpense'],
 'div':['PaymentsOfDividendsCommonStock','PaymentsOfDividends'],'wsh':['WeightedAverageNumberOfSharesOutstandingBasic'],'pretax':['IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest']}
I=coalesce(inst,IG,['cik','end']); A=coalesce(ann,DG,['cik','end']); Q=coalesce(qtr,DG,['cik','end'])
for n,d in [('inst',I),('ann',A),('qtr',Q)]:
    d.reset_index().to_parquet(f'fund_{n}.parquet'); print(n,len(d))
