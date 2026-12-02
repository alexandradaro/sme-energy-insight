# Upload-path check

Company A's and B's raw data were fed through the app's upload path and compared with notebooks 05 to 08.

- **Comparable run:** checked period starts on the study test date (A: 1 Jul 2022; B: 1 Sep 2022); notebook 04's shutdown dates typed in; each company's study detection settings (A: q = 0.99, k = 1, 300 trees, state rule 0.975; B: q = 0.90, k = 3, 600 trees, state rule 0.99).
- **Default run:** what a firm would get: standard split, inferred shutdowns, upload settings (Company B's).

The upload path learns from every month before the checked period (the study used only the training period, not validation, to fit), builds its own monthly out-of-fold windows, and uses general rules (DESIGN_DECISIONS.md), so results are not expected to match exactly.

## Company A

| Measure | Notebooks 05–08 | Upload path, comparable | Upload path, default |
|---|---|---|---|
| checked hours | 22102 | 22102 | 28103 |
| hours flagged (%) | 1.651 | 0.792 | 3.722 |
| events | 180 | 162 | 156 |
| candidate excess (kWh) | 428.9 | 393.8 | 977.8 |
| top machines | 8, 1, 0 | 8, 1, 0 | 8, 1, 3 |
| idle above best level (kWh) | 2,210.6 | 2,210.6 | 2,450.6 |
| forecast MAE (kWh) | 0.147 | 0.139 | 0.163 |
| persistence MAE (kWh) | 0.166 | 0.166 | 0.178 |
| flagged hours in common (Jaccard, %) | 100.0 | 36.4 | 17.9 |

| Upload path | Comparable | Default |
|---|---|---|
| readings removed as impossible | 4 | 4 |
| inconsistent machine-months | M6 2022-06, M6 2022-07, M6 2022-08 | M6 2022-06, M6 2022-07, M6 2022-08 |
| shutdowns | 07 Aug 2021–22 Aug 2021; 25 Dec 2021–09 Jan 2022; 05 Aug 2022–22 Aug 2022 | 07 Aug 2021–22 Aug 2021; 18 Dec 2021–09 Jan 2022; 05 Aug 2022–23 Aug 2022 |
| checked months | 2022-07, 2022-08, 2022-09, 2022-10 | 2022-06, 2022-07, 2022-08, 2022-09, 2022-10 |
| pooled thresholds | 0 | 0 |

## Company B

| Measure | Notebooks 05–08 | Upload path, comparable | Upload path, default |
|---|---|---|---|
| checked hours | 5118 | 5118 | 6325 |
| hours flagged (%) | 2.481 | 2.013 | 2.403 |
| events | 37 | 31 | 40 |
| candidate excess (kWh) | 1,684.4 | 1,027.4 | 1,160.1 |
| top machines | 9, 4, 10 | 9, 4, 10 | 4, 10, 8 |
| idle above best level (kWh) | 15,186.2 | 14,870.9 | 18,361.9 |
| forecast MAE (kWh) | 12.4 | 12.5 | 12.3 |
| persistence MAE (kWh) | 15.8 | 15.8 | 15.3 |
| flagged hours in common (Jaccard, %) | 100.0 | 49.4 | 49.2 |

| Upload path | Comparable | Default |
|---|---|---|
| readings removed as impossible | 5 | 6 |
| inconsistent machine-months | none | none |
| shutdowns | 06 Aug 2022–21 Aug 2022 | 06 Aug 2022–21 Aug 2022 |
| checked months | 2022-09, 2022-10, 2022-11 | 2022-08, 2022-09, 2022-10, 2022-11 |
| pooled thresholds | 0 | 0 |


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
