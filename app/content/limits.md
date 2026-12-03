# Limits

What the results can and cannot show. Read this before acting on any flag.

## 1. Flags are candidates, not confirmed waste

- A flag means a machine used more energy than expected for what it was recorded as doing. It does not prove waste. There may be a reason the data do not record.
- **Candidate excess** is the energy above expected in flagged events that could not be explained (or could not be checked). It is a starting point for investigation.
- **Energy above the best demonstrated level** (step 2) is an upper bound on what could be saved. It assumes that every non-production hour could run at the machine's best level.

## 2. How often flags appear in data with no known excess

The settings were chosen in the study to flag no more than 2% of hours in a period with no known excess. In practice the share can be higher:

- **Company B, test period:** with the settings that the app also uses for uploads (q = 0.90, k = 3), the detector flagged **2.81%** of test hours, above the 2% limit. This is measured, as in the detection test, on the test hours with a complete history of earlier hours. Over all 5,118 test hours, Step 4 shows **2.48%**.
- **Company A example file:** run through the upload path with the same settings, the detector flagged **2.58%** of its checked hours (September and October 2022) on the computer where the study was run, and **2.72%** on the online app (see Section 7).

On your data, a higher share may mean real excess, or that the model fits your machines less well. The app does not tune its settings to each firm.

## 3. What the detector can miss

Detection was measured by adding known excess energy to the test periods (+10% to +100% of each machine's mean hourly energy, lasting 1, 3 or 8 hours) and counting how much was found.

- **With the upload settings (Company B's test period):** 41.0% of added events were found, 58.6% of those lasting 3 or 8 hours, and 71.5% of the added energy was recovered.
- **With Company A's own settings (q = 0.99, k = 1):** 23.0% of added events were found, and 50.0% of the added energy was recovered.
- **Short excess:** with k = 3, an excess shorter than 3 hours cannot be flagged on its own. Only 5.6% of Company B's 1-hour events were found, and only because they fell next to other high hours.
- **Small excess:** an excess of around 10% of a machine's usual energy is mostly missed.
- **Added excess is not real excess.** Real inefficiency may be shaped differently (for example, rising slowly), so it may be found more or less often than the added events.

## 4. Flags that cannot be explained

- Flags are checked against recorded stop reasons, product changes and start-ups after a gap. Without stop reasons or product records, a flag can be found but not checked.
- In the study, 88% of Company A's flagged events could not be checked, because Company A recorded neither stop reasons nor (except on three machines for three weeks) products.

## 5. Records that do not match the machine state

When a machine is recorded in a production state but records no items or cycle time, the records are inconsistent with the machine state. There are two possible explanations: the counter was not recording, or the machine was running in that state without producing. Company A's Machine 6 is an example, from June 2022. Flags in such machine-months are not counted as candidate excess; check the counter first.

## 6. How much data the thresholds rest on

- Each machine's threshold is set from the earlier part of your data. With 4 to 6 months, the thresholds rest on little data and the app shows a warning.
- A machine with fewer than 100 out-of-fold residuals uses a pooled threshold, shared across the firm's machines and scaled to the machine's mean energy. The app names these machines.
- If a machine changes (repair, new product range, new settings), its normal level changes too. Start a fresh baseline after a major change.

## 7. What has not been tested

- The app has been tested on two companies' data (Atzeni et al. 2023), not with SMEs using it. Its settings come from those two companies.
- For Companies A and B, the app's results reproduce the study's analysis. Results on other firms' data have no such check.
- **Uploaded data can give slightly different results on the online app** than on the computer where the study was run. For the Company A example file, the online app flags 2.72% of checked hours (50 events, 283 kWh of candidate excess), against 2.58% (49 events, 274 kWh) on that computer. The software versions are the same. The likely cause is that the model's arithmetic runs on a different type of processor, which changes a few borderline hours. The built-in Company A and B results are computed on the study computer and are the same online.
