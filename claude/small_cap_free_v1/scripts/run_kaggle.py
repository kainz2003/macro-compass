from engine import *
C={'aceofit':'2020-07-28','boris':'2017-11-01','jacksoncrow':'2020-03-25','qks1lver':'2020-06-12','thehss':'2021-10-26','ehallmar':'2018-08-17','ericstanley':'2024-06-26','raymond':'2020-01-31','tsaustin':'2021-05-28','polygon_sbg':'2024-08-20'}
for s,c in C.items():
    S=pd.read_parquet(f'spans_{s}.parquet'); save(score(S,s,censor=pd.Timestamp(c),window_start=pd.Timestamp('2022-08-29') if s=='polygon_sbg' else None),s)
