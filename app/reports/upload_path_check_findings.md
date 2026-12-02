## Findings

Rules as revised on 2 December 2026: records check on the 75th-percentile month (D1), 10 × removal limit (C5), inferred shutdowns not touching the first or last week of the data (C4).

1. **Preparation reproduces notebook 04 exactly at native resolution.** The checked period has exactly the study's test hours (Company A 22,102; Company B 5,118). Company A's idle energy above the best level is identical (2,210.6 kWh). Company B's is 2.1% lower (14,871 against 15,186 kWh), because the upload path sets each machine's best level from all months before the checked period, including the study's validation months (July and August 2022).
2. **Forecast:** the upload path matches notebooks 05 and 06. Company A's MAE is 0.139 kWh against 0.147 (the upload path also learns from the validation months); Company B's is 12.5 kWh against 12.4.
3. **Detection, comparable run:** the same three machines lead the candidate excess for both companies (A: 8, 1, 0; B: 9, 4, 10), but the amounts and the individual flagged hours differ:
   - candidate excess is 394 against 429 kWh for Company A (−8%) and 1,027 against 1,684 kWh for Company B (−39%);
   - hours flagged are 0.79% against 1.65% (A) and 2.01% against 2.48% (B);
   - 36% (A) and 49% (B) of flagged hours are shared.

   The thresholds come from different out-of-fold windows: monthly windows after a start of about a third of the learning period, against the study's fixed windows (A: four 2-month windows after a 4-month start; B: four monthly windows after a 3.5-month start). The model is also fitted on the validation months, and Company A's study input `status_time_mean` has no template column. Which months set the thresholds therefore changes the result noticeably, even with the same settings.
4. **Detection, default run** (what a firm would get, with the upload settings): Company A flags 3.72% of checked hours (above the study's 2% limit), with 978 kWh of candidate excess; Company B flags 2.40%, with 1,160 kWh.
5. **Inferred shutdowns:** with no shutdowns typed, the rule finds the study's shutdowns and no others. Low-activity weeks at the start or end of the data are no longer taken as shutdowns. Company A's Christmas shutdown starts on 18 Dec 2021 instead of 25 Dec, and its August 2022 shutdown ends on 23 Aug instead of 22 Aug.
6. **Impossible readings (10 × limit):**
   - **Company A:** 4 readings are removed. One is the overflow value 16,777,216 kW (notebook 04 also removed it). The others are three spikes of 477, 512 and 644 kW, at 10 to 15 times the machine's usual maximum, which notebook 04 kept.
   - **Company B:** 5 readings are removed in the comparable run and 6 in the default run. 2 to 3 of them (31,242, 4,417 and, in the default run, 2,687 kW) are among notebook 04's 13 errors. The other three are 359 kW twice on Machine 0 (about 42 times its 99.99th percentile) and 879 kW on Machine 7, which notebook 04 kept.
   - Company B's other ten errors (1,010 to 3,493 kW) stay in and are listed as suspect values. Entering a maximum power of 1,000 kW per machine reproduces notebook 04.
7. **Records check (75th-percentile month):** the check finds exactly Machine 6 for June to August 2022 and no other machine-month, in both runs on the full Company A data and in the 7-month Company A example file, as notebook 08 did. Company B has no counts, so the check does not apply.
