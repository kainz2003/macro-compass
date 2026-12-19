from engine import *
S=pd.read_parquet('spans_pystock.parquet'); S=S[S['first']!='date']
save(score(S,'pystock',censor=pd.Timestamp('2017-03-24'),window_start=pd.Timestamp('2015-03-23')),'pystock')
