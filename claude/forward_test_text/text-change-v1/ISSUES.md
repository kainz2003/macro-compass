# ISSUES: forward-text-change-v1

1. **Pre-schedule check failed** (DISTRESS PROXY). The monthly scheduled task was not created.
2. **Altman-type score omits retained earnings** (not in the cached XBRL items) and covers about 243 names a month
   (few financials).
   - The controlled regression therefore runs on that sub-sample.
   - The text signal is also weak there even without controls (t 0.43), and falls to t 1.11 on the full sample with
     momentum, leverage and size only. Both readings fall short of the threshold.
3. results.csv holds only a header: no forward snapshot was scored.
4. To revisit this signal, use a new dated prereg version with a new trial count. Do not edit this one.
