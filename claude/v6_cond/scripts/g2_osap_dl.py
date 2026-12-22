"""G2 step 1: download an OSAP 2026.10 column subset (1993-2025) via HTTP range reads; data stays in scratch."""
import polars as pl
U = 'https://huggingface.co/datasets/OpenSourceAP/CrossSection/resolve/Data-Release-2026.10/Firm%20Level%20Characteristics/'
O = '/tmp/claude-0/s/649389484484/scratchpad/v6/osap/'
PRED = ['Mom12m', 'Mom6m', 'BM', 'EP', 'SP', 'EntMult', 'roaq', 'GP', 'Accruals', 'BookLeverage', 'PayoutYield', 'NetPayoutYield', 'RD',
        'Investment', 'ShareIss1Y', 'CF', 'cfp', 'grcapx', 'RoE', 'Cash', 'AssetGrowth', 'ChEQ', 'OperProf', 'EarningsSurprise', 'ShareRepurchase']
PLAC = ['sgr', 'grcapx1y', 'ChangeRoA', 'DivYieldAnn', 'PM']
for f, cols in (('Predictors.parquet', PRED), ('Placebos.parquet', PLAC)):
    d = pl.scan_parquet(U + f).select(['permno', 'yyyymm'] + cols).filter(pl.col('yyyymm') >= 199301).collect()
    d.write_parquet(O + f); print(f, d.shape, flush=True)
