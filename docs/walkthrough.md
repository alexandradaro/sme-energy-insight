# SME Energy Insight: walkthrough of the prototype

This walkthrough is a scripted tour of every page of the prototype web app, SME Energy Insight, for Chapter 4. Together with the reproduction test (`app/tests/test_reproduction.py`, 24 checks against the saved results of notebooks 05–08), it is the evaluation of Objective 5. No SMEs used or evaluated the app.

**How the screenshots were made.** All 20 screenshots in `screenshots/` were taken from the live app at https://sme-energy-insight.streamlit.app on 3 December 2026, in one browser session at a window width of 1,440 pixels (headless Chromium driven by `app/tools/take_screenshots.py`). Each page was captured at full length after it had finished computing. The tour follows the six framework stages of Chapter 2 (Section 2.8, Figure 2.2). It uses two data sets:

- **Company B (study example):** the built-in results for Company B, which reproduce notebook 08.
- **Company A example file:** a cut-down Company A file in the upload template, run through the upload path that any company would use, with the fixed upload settings (Company B's: q = 0.90, k = 3, 600 trees, state-rule percentile 0.99).

The five analysis steps sit inside framework stages 3 to 5. They are called "steps" in the app to keep them apart from the framework's "stages".

| Framework stage | Screens in this walkthrough |
|---|---|
| 1. Readiness and energy assessment | 1–3: Home readiness check, Readiness guide |
| 2. Minimum viable data | 4: Getting data guide |
| 3. Data integration | 12: Upload page; 6 and 13: Step 1 (data check) |
| 4. Predictive analytics | 7–9, 11 and 14–16, 18: Steps 2–4 and Forecast |
| 5. Decision support | 10 and 17: Step 5 (priorities) |
| 6. Implementation and continuous improvement | 5: Act and improve guide |
| Across all stages | 19: Limits; 20: About |

---

## Part 1. Before any data: framework stages 1, 2 and 6

### Screen 1. Home: readiness check (`01_home.png`)

**Stage 1, readiness and energy assessment.** The app opens on a short readiness check: four questions about the firm's data (machine-level electricity, machine states, production counts, stop reasons or products) and three about its organisation (someone responsible for energy, management support, an hour a month for review). The questions follow the technology and organisation contexts of the TOE framework. Until the data questions are answered, the page asks the user to answer them.

### Screen 2. Home: starting point (`02_home_starting_point.png`)

The answers in the screenshot are: machine-level electricity yes, machine states yes, production counts no, stop reasons no, someone responsible yes, management support yes, an hour a month no. The app gives the starting point **"Energy and states: upload your data and run the analysis"**, one of four starting points defined in the Readiness guide (Section 5). It adds two consequences of the answers:

- without stop reasons or product records, flagged events can be found but not explained, with a pointer to Getting data, Section 3;
- because no one can spend an hour a month on review, a "before you start" note points to the monthly routine in Act and improve and to the Readiness guide's ways to start small.

Links lead on to Upload your data and the Readiness guide.

### Screen 3. Readiness guide (`03_guide_readiness.png`)

**Stage 1.** Five sections: why machine-level energy matters (South African tariff increases and load shedding, waste from how machines are run), checking three areas (technology, organisation, environment, after Oliveira and Martins 2011), a first energy assessment that needs no equipment, common barriers with a way to start small for each, and the four starting points used on Home. Sources are cited in the text and listed in full on About.

### Screen 4. Getting data guide (`04_guide_getting_data.png`)

**Stage 2, minimum viable data.** Data levels and what each level unlocks in the app, measuring energy at machine level, recording what each machine is doing, how to record it, how long to record before analysing (a table matching the app's data-length rules: under 2 months, step 1 only; 2 to 4 months, steps 1, 2, 3 and 5; 4 to 6 months, all five steps and the forecast with a reliability warning; 6 months or more, everything without a warning), and keeping data safe.

### Screen 5. Act and improve guide (`05_guide_act_and_improve.png`)

**Stage 6, implementation and continuous improvement.** The Plan-Do-Check-Act cycle, with each phase tied to the app (Plan from the Step 5 priority list; Check by uploading data again with the checked period starting on the date of the change), a monthly review routine of about one hour, typical first actions, checking whether a change worked, refreshing the baseline, and growing the data over time.

---

## Part 2. Company B study example: stages 3 to 5

The sidebar's **Data** choice is set to *Company B (study example)*. Every analysis page shows the source and the test period (1 September to 16 November 2022) under its title. The tariff box is left at 0, so results are in kWh; a tariff adds rand columns.

### Screen 6. Step 1: Data check (`06_company_B_step1.png`)

**Stage 3, data integration.** A heatmap of coverage per machine (0–17) and month (November 2021 to November 2022): the share of possible hours with at least 75% of their records. A blank cell means the machine had no possible hours that month. Below it, **suspect values (kept)**: hours with a reading above 3 times the machine's 99.99th percentile in the learning period (15 machine-months, mostly 1 hour each). The check of production records against machine state needs production counts, which Company B does not have, and the page says so.

### Screen 7. Step 2: Idle energy (`07_company_B_step2.png`)

**Stage 4, predictive analytics (descriptive baseline).** Energy used when machines are not producing, compared with each machine's best demonstrated level (the 25th percentile of its own non-production energy in the learning period). In the test period: **35.2 MWh** of non-production energy, of which **15.2 MWh** is above the best level, **5.5%** of all energy. The page states that this is an upper bound on savings. The table and the bar chart (mean idle power against best level) list machines in order of energy above the best level; machine 1 is first with 3,295 kWh.

### Screen 8. Step 3: State rule (`08_company_B_step3.png`)

**Stage 4.** The simple comparison method: an hour is flagged when its energy is above the machine's 99th percentile for the state it was in. It flags **3.69%** of hours, with **305 kWh** above the usual level. A note reminds the reader that the study's settings were chosen to flag no more than 2% of hours in a period with no known excess. Tables by machine and by state follow.

### Screen 9. Step 4: Context-aware detection (`09_company_B_step4.png`)

**Stage 4, the main method.** Each hour's energy is compared with the energy expected for what the machine was doing (an XGBoost model of its state mix, production and the calendar). Sustained excess above the machine's threshold is flagged and then checked against stop reasons, product changes and start-ups.

- Headline figures: **2.48%** of hours flagged, **37** events, **1,684 kWh** of candidate excess and **1,464 kWh** explained. The candidate excess equals notebook 08's figure.
- **Could the flags be explained?** 20 events explained (1,464.0 kWh, 46.5% of the excess) and 17 unexplained (1,684.4 kWh, 53.5%).
- **Flagged events:** one row per event with its start, length, expected energy, excess, state and explanation, for example *Explained: alarm: loading* or *Unexplained: potential inefficiency*. A filter shows or hides each group.
- **Chart:** actual energy, expected energy and the expected-plus-threshold line for one machine and week, with flagged hours as red points. It opens on the machine and week with the most candidate excess (machine 9, week of 12 September 2022). Lines break where hours are missing.
- **Thresholds:** each machine's threshold and the number of out-of-fold residuals it rests on.

The 2.48% here is the share of all 5,118 test hours flagged in notebook 08. The 2.81% on the Limits page (screen 19) is notebook 07's figure for the same settings, measured on the test hours with a complete history of earlier hours. The two figures are measured on different sets of hours.

### Screen 10. Step 5: Priorities (`10_company_B_step5.png`)

**Stage 5, decision support.** The page opens with the total candidate excess (**1,684 kWh**) and states that the suggested first checks are "questions to investigate, not diagnoses: your staff know the machines". The priority table ranks machines by candidate excess (machine 9 first with 658.6 kWh, then machine 4 with 472.3 kWh and machine 10 with 318.1 kWh), with events, main state, recurring pattern and idle energy above the best level. Each row has a suggested first check on its own line: for flags in production, comparing process settings, products and output with normal production hours; for machines with only idle energy, checking standby settings and whether the machine can be switched off. Recurring patterns (events on the same machine starting at the same hour on at least 3 days) are listed next; Company B has none. A heatmap shows candidate excess by machine and hour of day.

### Screen 11. Forecast (`11_company_B_forecast.png`)

**Stage 4.** The next-hour forecast from notebook 06's saved test predictions: each hour's energy is predicted from earlier hours and the previous hour's production records, never from the same hour. The forecast's mean absolute error is **12.4 kWh** per machine-hour against **15.8 kWh** for persistence (the last observed value), **21.4%** lower. The chart opens on the machine with the most energy (machine 3) in its week with the most energy, and compares actual, forecast and persistence.

---

## Part 3. A company's own data: the upload path

### Screen 12. Upload your data (`12_upload_company_A_example.png`)

**Stage 3, data integration.** The page explains the template and states that uploaded files are processed during the session only and are not stored, and that processing runs on Streamlit Community Cloud's servers. The built-in *Company A example (about 7 months, 24/7)* is chosen in place of a file. In order, the page shows:

1. **Settings:** working pattern (24 hours, 7 days), time zone, country for public holidays, other days off, planned shutdowns and an optional start for the checked period.
2. **Check:** 9 machines, 6.9 months, 15-minute interval, 163,212 rows, 1 April to 27 October 2022, with the optional columns found (state, items, cycle time, product) and 6 Italian public holidays in the period.
3. **What your data allow:** all five steps and the Forecast can run.
4. **Map your states:** each state label (Alarm, Automatic production, Manual production) with its rows and mean power, and the app's first guess of its standard category, which the user can change.
5. **How your data will be used:** 40,767 machine-hours with enough records; April 2022 as the start period, May to August 2022 as the out-of-fold months that set the thresholds, and September and October 2022 as the checked period. A plant shutdown from 5 to 23 August 2022 is inferred from the data, and 3 suspect records are kept and counted.

The page ends with "The data are ready for the analysis steps." The sidebar's Data choice is then set to *Your upload*.

### Screen 13. Step 1: Data check (`13_upload_step1.png`)

Coverage by machine and month, readings removed as impossible (none) and suspect values (one hour on Machine 6 in June 2022). Because Company A records items and cycle times, the consistency check runs: Machine 6 was in *Automatic production* for 671, 264 and 80 hours in June, July and August 2022 with no items or cycle time recorded. These counts differ slightly from notebook 08's (641, 258 and 79 hours) because the example file is aggregated to 15-minute intervals. The page gives both possible explanations (the counter was not recording, or the machine ran without producing) and excludes flags in these machine-months from the candidate excess. The sidebar shows how long the analysis took.

### Screen 14. Step 2: Idle energy (`14_upload_step2.png`)

In the checked period: **1,329 kWh** of non-production energy, **1,083 kWh** above the best level, **11.2%** of all energy. Machine 8 is first, with 268.6 kWh above its best level.

### Screen 15. Step 3: State rule (`15_upload_step3.png`)

**1.66%** of hours flagged, **425 kWh** above the usual level, most of it on Machine 8 (350.6 kWh) and in *Automatic production* (376.7 kWh). For uploads, the note adds that a higher share in the user's own data may mean real excess, or that the model fits their machines less well.

### Screen 16. Step 4: Context-aware detection (`16_upload_step4.png`)

**2.72%** of hours flagged, **50** events, **283 kWh** of candidate excess and **166 kWh** explained. Of the events, 4 are explained (165.7 kWh), 15 unexplained (54.6 kWh) and 31 not checkable (228.2 kWh). Company A records no stop reasons, and product labels exist only for Machines 2, 3 and 5 for three weeks, so most events cannot be checked against recorded context; most of them are on Machine 1. The chart opens on Machine 3 in the week of 5 September 2022, with 65 flagged hours shown as red points. The thresholds table shows that every machine's threshold rests on more than 2,000 out-of-fold residuals, well above the minimum of 100.

On the author's computer the same file gives 2.58% of hours, 49 events and 274 kWh. The difference is recorded on the Limits page and in the design log (G5); the likely cause is the different processor type of the online server.

### Screen 17. Step 5: Priorities (`17_upload_step5.png`)

**283 kWh** of candidate excess, **44%** of it in recurring patterns. Machine 8 is first (113.8 kWh, 11 events, recurring at 06:00 on 6 days), then Machine 1 (106.0 kWh, recurring at 05:00 on 4 days) and Machine 3 (47.1 kWh, recurring at 19:00 on 4 days). The recurring-patterns table gives the weekdays of each pattern, and the heatmap shows the excess concentrated around 05:00 to 08:00 on Machines 8 and 1. Machines 0 and 6 have no candidate excess, so their first check is about switching off or a lower standby level when not producing.

### Screen 18. Forecast (`18_upload_forecast.png`)

For uploads, the forecast is trained on the learning period with the study's fixed forecasting settings (not tuned to the data) and tested on the checked period. Its mean absolute error is **0.163 kWh** against **0.191 kWh** for persistence, **14.6%** lower. The chart opens on Machine 8 in the week of 12 September 2022.

---

## Part 4. Across all stages

### Screen 19. Limits (`19_limits.png`)

What the results can and cannot show: flags are candidates, not confirmed waste; how often flags appear in data with no known excess (2.81% for Company B's test period and 2.58% or 2.72% for the Company A example, against the study's 2% limit). Section 2 explains that the 2.81% is measured, as in the detection test, on the test hours with a complete history of earlier hours, and that over all 5,118 test hours Step 4 shows 2.48%. The page also covers what the detector can miss, flags that cannot be explained, records that do not match the machine state, how much data the thresholds rest on, and what has not been tested, including that the app has not been used by SMEs and that uploads can give slightly different results online.

### Screen 20. About (`20_about.png`)

The study the app belongs to, a table mapping each framework stage to the app's pages, how the app was built (the data, the methods and the reproduction check), the data credit and terms for the dataset of Atzeni et al. (2023), a statement that the app has not yet been used or evaluated by SMEs, and the full reference list for the guides.

---

## What the walkthrough shows

- Every framework stage has at least one page, and a user can move from the readiness check to a ranked list of first checks without leaving the app.
- The built-in Company B results reproduce notebook 08 (candidate excess 1,684 kWh, screens 9 and 10). The reproduction test checks this and the Company A figure (429 kWh) automatically.
- The upload path runs every step on a file in the template, chooses which steps the data allow, and reports what it cannot check (for example events with no recorded context, and Machine 6's inconsistent production records).
- The app states its limits on the pages where results appear: candidate excess is not confirmed waste, step 2 gives an upper bound, and flag rates above the study's 2% limit are reported, not hidden.
