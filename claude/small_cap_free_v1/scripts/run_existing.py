from engine import *
S=pd.read_parquet('/tmp/claude-0/s/649389484484/scratchpad/cov/spans_all.parquet')
cut={'wiki':'2018-03-01','finsaber':'2024-12-01','yahoo':'2026-11-15','sina':'2026-11-15','quotelinks':'2099-01-01'}
db=S[S.src=='defeatbeta']['last'].max(); cut['defeatbeta']=str((db-pd.Timedelta(days=14)).date())
for s,c in cut.items():
    save(score(S[S.src==s][['Ticker','first','last']],s,censor=pd.Timestamp(c)),s)
