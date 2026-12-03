# Design decisions: rules the app uses that are not in notebooks 04–08

This log lists every rule the prototype applies to **uploaded data** that the study notebooks did not use, with its value, the reason, who decided it, and the automated test that checks it. The built-in examples (Companies A and B) use the notebooks' own rules and are checked separately by the reproduction test (`tests/test_reproduction.py`, 24 checks against the saved results of notebooks 05–08).

Tests are named as `file::test`. Run them all with `python -m pytest tests` from the `app` folder.

Last updated: 3 December 2026 (build tasks 1–11; rules C4, C5 and D1 revised; repository prepared; presentation H6–H7).

---

## A. Input template and validation

**A1. Upload format**
- **Value:** one row per machine per interval of 1 to 15 minutes; `timestamp`, `machine` and `energy_kwh` or `power_kw` are required; `state`, `items`, `cycle_time`, `stop_reason` and `product` are optional. If only power is given, energy = power × interval length.
- **Reason:** matches the resolution of the study data (Company A 5 minutes, Company B 1 minute) and lets the 75% coverage rule (C1) work. Both energy and power are accepted because SMEs' meters report one or the other.
- **Decided by:** plan, agreed by the author.
- **Tests:** `test_template.py::test_missing_required_columns`, `::test_interval_too_long`, `::test_power_converted_to_energy`, `::test_bad_values_become_missing_with_warning`, `::test_blank_template_reads_back`.

**A2. State mapping**
- **Value:** each of the firm's state labels is assigned to one of five categories: production; production-related (loading, tooling, set-up); idle (standby, switched on, not producing); alarm or stop; off. The app suggests a category from keywords and the user confirms or changes it.
- **Reason:** uploads use their own state names. The categories are needed for the non-production definition (A3) and for the suggested first checks (F3). The five categories cover both study companies' states.
- **Decided by:** plan, agreed by the author.
- **Test:** `test_template.py::test_suggested_mapping_for_study_labels` (all of Company A's and Company B's labels get the right category).

**A3. Non-production hours for uploads**
- **Value:** if production counts are given, an hour with zero items is non-production (Company A's definition in notebooks 07–08). Otherwise an hour whose dominant state is mapped to idle, alarm or stop, or off is non-production (Company B's definition: Standby, MachineOn, Alarm; Loading and Tooling are production-related).
- **Reason:** generalises the one-definition-per-company decision of 1 December 2026 so that it reproduces both companies.
- **Decided by:** the author.
- **Tests:** `test_template.py::test_non_production_uses_counts_when_present`, `test_prepare.py::test_non_production_definitions`.

**A4. Data-length rules**
- **Value:**
  - under 2 months: step 1 only;
  - 2 to 4 months: steps 1, 2, 3 and 5 (step 5 ranks on steps 2 and 3);
  - 4 to 6 months: all five steps and the forecast, with a warning that the thresholds rest on little data;
  - 6 months or more: all five steps and the forecast.

  Step 2 also needs counts or states; steps 3 and 4 need states.
- **Reason:** 4 months = 1 start month + at least 2 out-of-fold months for the thresholds + 1 checked month (B1).
- **Decided by:** the author (2 December 2026).
- **Tests:** `test_template.py::test_example_a_all_steps`, `::test_example_b_length_warning`, `::test_under_two_months_only_step_1`, `::test_two_to_four_months_no_step_4`, `::test_no_state_column`, `::test_no_state_no_counts`.

**A5. Forecast on uploads**
- **Value:** available from 4 months, with the same split as step 4.
- **Decided by:** the author (2 December 2026).
- **Tests:** `test_template.py::test_under_two_months_only_step_1`, `test_prepare.py::test_date_lets_step_4_run_on_short_upload`. The forecast itself is built in task 9.

---

## B. Splitting an upload by date

**B1. Split rule**
- **Value:** the checked period is the last ⌈months / 4⌉ calendar months. The rest is the learning period. Its first ⌊learning months / 3⌋ months (at least 1) are the start period, and each later learning month is one expanding out-of-fold window whose residuals set the thresholds. This gives 4 → 1 checked, 1 start, 2 windows; 6 → 2, 1, 3; 9 → 3, 2, 4; 12 → 3, 3, 6.
- **Reason:** the study's splits were fixed calendar dates per company. Uploads need a rule. At 12 months it is close to what notebook 07 did (Company A: 4-month start, four 2-month windows; Company B: 3.5-month start, four 1-month windows).
- **Decided by:** the author (2 December 2026).
- **Tests:** `test_prepare.py::test_split_rule_matches_plan_table`, `::test_split_and_calendar`.

**B2. "Checked period starts on" date (optional)**
- **Value:** when set, the checked period starts on that date and the learning period is everything before it (split into start and monthly out-of-fold windows as in B1, the last window ending on the date). At least 3 months must come before the date; otherwise the app shows a message and uses the B1 split. With a usable date, step 4 and the forecast need 3 learning months instead of 4 months in total.
- **Reason:** lets a firm check a change from the day it was made (Act and improve guide, "Check" row).
- **Decided by:** the author (2 December 2026).
- **Tests:** `test_prepare.py::test_checked_period_from_date`, `::test_checked_period_date_needs_three_months_before`, `::test_date_lets_step_4_run_on_short_upload`.

---

## C. Preparing hourly data

**C1. Coverage rule for any interval length**
- **Value:** an hour has a target only if at least 75% of its intervals are present. Gaps are never filled with zero.
- **Reason:** notebook 04 used 9 of 12 (Company A) and 45 of 60 (Company B), both 75%. This states the same rule for any interval length.
- **Tests:** `test_prepare.py::test_coverage_rule_and_no_zero_filling`, `::test_hourly_energy_close_to_notebook_04` (every study hour in the example periods is also valid; energy within 0.5%).

**C2. Shift plants**
- **Value:** with the working pattern "shifts", only shift hours are kept, and the analysis uses working days only. With "24/7", every hour between a machine's first and last record is kept.
- **Reason:** generalises Company B's 08:00–17:00 logging window on working days and Company A's continuous records.
- **Test:** `test_prepare.py::test_split_and_calendar`.

**C3. Public holidays**
- **Value:** the chosen country's public holidays from the `holidays` package (version 0.109), plus any plant-specific dates typed by the user. The default country is South Africa. Companies A and B keep notebook 04's hand-typed Italian list, so the reproduction test is unaffected. For both example periods, the package's Italian holidays match notebook 04's list.
- **Decided by:** the author (2 December 2026).
- **Tests:** `test_template.py::test_country_holidays_plus_typed_dates`, `::test_country_names`.

**C4. Shutdown inference**
- **Value:** if no shutdowns are typed, a shutdown is a run of at least 5 consecutive working days on which under 10% of valid machine-hours are productive (items > 0 when counts are given, otherwise a production or production-related state), extended over adjoining weekends and holidays. A run that touches the first or last 7 days of the data is ignored. Typed shutdowns replace the inference.
- **Reason:** notebook 04 took shutdown dates from data exploration. With 3 days instead of 5, Company A's low-activity October 2022 was wrongly marked as two shutdowns. On the full raw data (upload-path check, J1), low-activity weeks at the start or end of the data were also marked (Company B 18–24 Nov 2021, the first week; Company A 21–27 Oct 2022, the last week); low activity there is more likely the start or end of recording. With both conditions, the example files give 6–21 August 2022 for Company B (exactly notebook 04) and 5–23 August 2022 for Company A (notebook 04: 5–22 August). On the full data, Company A's Christmas shutdown is inferred from 18 December 2021 (notebook 04: 25 December).
- **Decided by:** the author (5 working days and typed override: 2 December 2026; edge weeks ignored: 2 December 2026).
- **Tests:** `test_prepare.py::test_shutdowns_inferred`, `::test_typed_shutdowns_replace_inference`, `::test_inferred_shutdowns_ignore_first_and_last_week`.

**C5. Impossible readings**
- **Value:** a reading above the machine's maximum possible power (optional, entered per machine) is removed. Where no maximum is entered, readings above 10 × the machine's 99.99th percentile in the learning period are removed. Readings between 3 × and 10 × stay in and are flagged as suspect (C6). Every removed reading is listed in step 1 (data check).
- **Reason:** notebook 04 removed values above fixed limits found in data exploration (Company A: 1,000,000 kW; Company B: 1,000 kW). A general rule cannot know a firm's limits.
  - The first rule was 100 ×. On the full raw data it removed only the gross errors (Company A's 16,777,216 kW; Company B's 31,242 kW), because most of Company B's 13 readings above 1,000 kW are only 3 to 15 times the machine's 99.99th percentile.
  - At 10 ×, the full-data check removes 4 Company A readings: the overflow value, plus spikes of 477, 512 and 644 kW that notebook 04 kept, at 10 to 15 times the machine's usual maximum. It removes 5 to 6 Company B readings: 2 to 3 of notebook 04's 13 errors (31,242, 4,417 and, in the default run, 2,687 kW), plus 359 kW twice on Machine 0 and 879 kW on Machine 7, which notebook 04 kept.
  - Company B's other ten errors (1,010 to 3,493 kW) stay in as suspect values. Entering a maximum power of 1,000 kW per machine reproduces notebook 04.
  - Neither example file loses any readings.
- **Decided by:** the author (maximum-power box and 100 ×: 2 December 2026; changed to 10 ×: 2 December 2026).
- **Tests:** `test_prepare.py::test_impossible_readings_removed_and_listed`, `::test_typed_maximum_power_used_instead_of_rule`, `::test_examples_have_no_impossible_readings`, `::test_suspect_values_flagged_and_kept`.

**C6. Suspect values** (notebook 04's rule, unchanged)
- **Value:** readings above 3 × the machine's learning-period 99.99th percentile are flagged and kept.
- **Test:** `test_prepare.py::test_suspect_values_flagged_and_kept`.

---

## D. Step 1: data check

**D1. Generalised records check**
- **Value:** a production-category state is checked on a machine only if the 75th percentile, over its months with 20 or more hours in that state, of the share of those hours that recorded items or a cycle time is at least one half. A machine-month is then flagged as "production records inconsistent with machine state" if that state has 20 or more hours and none of them recorded items or a cycle time.
- **Reason:** notebook 08 checked only Company A's automatic-production hours, and uploads use their own state labels. The 75th percentile lets a state qualify even when a fault covers up to three quarters of its months, while a state that rarely records items does not qualify. In both Company A files, automatic production is at 0.97 or above on every machine and manual production at 0.15 or below. The rule finds exactly Machine 6 for June to August 2022, and no other machine-month, in both the 7-month example file and the full 19-month data, as notebook 08 did.
  - **Earlier versions:**
    - "In at least one month" (confirmed first) also flagged Machine 2's first two days of data (30–31 March 2021). On the full data, manual production records items in at least half its hours in some month on Machines 2, 5, 6 and 7.
    - "In the median month" (second) missed Machine 6 in the example file. There its automatic production has no items in 3 of 6 qualifying months, so the median is 43%.
  - **Remaining limitation:** a fault covering more than three quarters of a state's months on a machine is not detected.
- **Decided by:** the author ("any month": confirmed 2 December 2026; median month: 2 December 2026; 75th percentile: 2 December 2026, on condition that it finds exactly Machine 6 for June to August 2022 in both files, which it does).
- **Tests:** `test_upload_steps.py::test_records_check_finds_machine_6_only` (example file); full data: `reports/upload_path_check.md`, finding 7.

---

## E. Step 4: context-aware detection on uploads

**E1. Upload settings (fixed, no tuning)**
- **Value:** Company B's settings from notebook 07: main detector q = 0.90, k = 3; expected-energy XGBoost with absolute-error loss, depth 6, 600 trees (learning rate 0.05, subsample 0.8, column sample 0.8, as in notebook 07); state-rule percentile 0.99. The Limits page states that with these settings Company B's detector flagged 2.81% of test hours, above the 2% limit, and that the Company A example file, run through the upload path with these settings, flagged 2.58% of its checked hours (September and October 2022) on the author's computer, and 2.72% on the online app (G5).
- **Reason:** these settings target sustained events (3 hours or more), and the per-machine threshold needs only about 100 out-of-fold residuals (n ≥ 10 / (1 − q)), which a 4-month upload can supply. Company A's q = 0.99 would need about 1,000 per machine.
- **Decided by:** the author (2 December 2026).
- **Tests:** `test_upload_step4.py::test_upload_settings_are_company_b_settings`, `::test_flags_only_in_checked_period_with_k_3`, `test_upload_steps.py::test_steps_2_and_3_on_checked_period` (percentile 0.99).

**E2. Expected-energy inputs for uploads**
- **Value:** machine; the share of each of the firm's state labels in the hour; items per minute and mean cycle time when given; hour of day, day of week, public holiday, shutdown; and weekend for 24/7 plants only. There are no energy lags. Hours since a gap, products and stop reasons are held back for explanation.
- **Reason:** follows notebook 07's design, where Company A (24/7) used the weekend input and Company B (working days only) did not.
- **Test:** `test_upload_step4.py::test_features_follow_notebook_07`.

**E3. Pooled threshold below 100 out-of-fold residuals** (notebook 07's rule, unchanged; now shown on screen)
- **Value:** a machine with fewer than 100 out-of-fold residuals gets the pooled threshold (company-wide quantile of residual ÷ machine mean, × its own mean). The app names these machines.
- **Decided by:** the author (2 December 2026).
- **Test:** `test_upload_step4.py::test_pooled_threshold_warning` (the Company B example: Machine 16, 89 residuals).

**E4. Data-based warnings**
- **Value:** a warning appears, at any upload length, when:
  - a machine uses the pooled threshold;
  - a state label appears after the start period but not in it (checked across all machines);
  - a machine has no learning-period data, so step 4 cannot check it.
- **Reason:** the first two are from the plan. The third covers machines added late, which would otherwise silently get no flags.
- **Decided by:** the author for the first two; the third added in task 7.
- **Tests:** `test_upload_step4.py::test_pooled_threshold_warning`, `::test_missing_state_in_start_period_warning`, `::test_machine_without_learning_data_is_named`.

**E5. Explaining flags on uploads**
- **Value:** in this order:
  1. if any interval of the event has a recorded stop reason, the event is "Explained", with the most frequent reason;
  2. else, on a machine with product records, a product change within or next to the event explains it;
  3. else, an event starting within 2 hours of a gap is a start-up;
  4. otherwise it is "Unexplained", except that it is "Not checkable" when the upload has no stop reasons and the event's machine has no product records.
- **Reason:** generalises notebook 07. There, Company B (alarm reasons recorded) had no "not checkable" events, and Company A was checkable only on the three machines with product labels.
- **Test:** `test_upload_step4.py::test_explanations`.

---

## F. Step 5: priorities

**F1. Step 5 when step 4 has not run**
- **Value:** machines are ranked by non-production energy above the best demonstrated level (step 2) plus state-rule excess in production hours (step 3). State-rule excess in non-production hours is shown but left out of the ranking total, so no kWh is counted twice. Recurring patterns are runs of state-rule hours starting at the same local hour on 3 or more days. If only step 2 ran, machines are ranked on idle energy alone.
- **Reason:** the data-length rules (A4) allow step 5 from 2 months, before step 4 can run, and notebook 08's ranking needs step 4's candidate excess.
- **Decided by:** plan, agreed by the author.
- **Tests:** `test_upload_steps.py::test_step5_without_step4_ranks_without_double_counting`, `::test_company_a_shift_start_pattern`, `::test_counts_without_states_runs_steps_2_and_5`.

**F2. Step 5 when step 4 has run**
- **Value:** notebook 08's ranking on candidate excess (unexplained or not-checkable flagged energy, excluding machine-months with inconsistent records).
- **Test:** `test_upload_step4.py::test_step5_uses_candidate_excess`.

**F3. Suggested first checks for uploads**
- **Value:** chosen from the main state's category: production → notebook 08's production check; production-related → set-up, loading and tool-change procedures; idle → standby check; alarm or stop → alarm-handling check; off → whether the machine draws power while recorded as off. The text for inconsistent records refers to "this state" instead of Company A's "automatic mode".
- **Reason:** notebook 08's checks are keyed to the study companies' state names.
- **Tests:** `test_upload_step4.py::test_step5_uses_candidate_excess`; the study wording is unchanged (`test_reproduction.py::test_priority_list`).

**F4. Machines reported individually**
- **Value:** uploads report every machine by name. Company B's "Other machines" group (machines under 200 test hours) is not used.
- **Reason:** a firm wants to see each of its own machines, and the checked period of an upload can be short, so the 200-hour rule would group most machines.
- **Test:** `test_upload_steps.py::test_machines_reported_individually`.

---

## G. App behaviour

**G1. Privacy**
- **Value:** uploaded files and everything derived from them are kept in the user's session only (`st.session_state`). The app never caches uploaded data across sessions (no `st.cache_data` or `st.cache_resource`), never writes it to a file and never prints or logs it. The app states: "Uploaded files are processed during the session only and are not stored. Processing runs on Streamlit Community Cloud's servers."
- **Decided by:** the author (2 December 2026).
- **Tests:** `test_privacy.py::test_no_cache_writes_or_logging_in_app_code`, `::test_checker_catches_violations`.

**G2. Readiness check**
- **Value:** the answers to three data questions (machine-level energy; operating states; production counts or cycle times) place the user in one of the four starting points, worded exactly as in Section 5 of `content/readiness.md`. Energy recorded with counts but without states counts as "energy data only", because states are needed for steps 3 and 4. Questions on stop reasons and on the organisation (responsible person, management support, time) add notes but do not change the starting point.
- **Decided by:** the author (2 December 2026).
- **Tests:** `test_pages.py::test_readiness_outcome`, `::test_starting_points_match_readiness_guide`, `::test_home_shows_starting_point_text`.

**G3. Guide text**
- **Value:** the guides and the About page show `content/*.md` exactly as written.
- **Test:** `test_pages.py::test_guide_page`.

**G4. Example files**
- **Value:** the Company A and B example files are built from the raw data at 15-minute intervals by `tools/make_examples.py`, using notebook 04's rules (Company A: regular 5-minute records; measurement-error limits; states, items, cycle time and, for Machines 2, 3 and 5 from 1 to 21 September 2022, products, with the labelled subset's machine numbers 0, 1 and 2 mapped to main-file Machines 5, 3 and 2 as in notebook 03; Company B: states and stop reasons). Company A covers April to October 2022, so no length warning appears; Company B covers June to November 2022, so the 4–6 month warning appears.
- **Reason:** small enough to download and upload, and between them the two files show every part of the app.
- **Tests:** `test_prepare.py::test_hourly_energy_close_to_notebook_04`, `::test_example_products_on_labelled_machines`, `test_upload_page.py::test_upload_page_with_example`.


**G5. Results on the online app compared with the author's computer**
- **What was found:** the Company A example file, uploaded with the default settings, gives different Step 4 results on the two machines:

  | Step 4 | Author's computer | Online app (Streamlit Community Cloud) |
  |---|---|---|
  | Hours flagged | 2.58% | 2.72% |
  | Flagged events | 49 | 50 |
  | Candidate excess | 274 kWh | 283 kWh |
  | Explained / unexplained / not checkable | 5 / 13 / 31 | 4 / 15 / 31 |

  The online figures were reported by the author from the live app (2 December 2026).
- **What it is not:** the processor count. On the author's computer the results are identical with 1, 2, 4 and 15 threads. The library versions are pinned and the same on both.
- **Likely cause (not confirmed):** the author's computer has an Apple silicon (arm64) processor, and Streamlit Community Cloud runs Linux on x86-64. XGBoost's floating-point arithmetic can differ between processor types, which gives slightly different trees and moves a few borderline hours across their threshold. This could not be confirmed locally, because no Linux container tool is installed.
- **Scope:** only results trained on the server (uploads) are affected. The built-in Company A and B results are computed on the author's computer (H3) and are identical online: the author checked candidate excess of 429 and 1,684 kWh, and the forecast figures, on the live app.
- **Where stated:** the Limits page, Sections 2 and 7.
- **Test:** `test_analysis_pages.py::test_limits_figures_match_saved_results` (checks that the Limits page gives both the computed 2.58% and the reported online figures).
---

## H. Analysis pages

**H1. "Hours flagged", not a false-alarm rate**
- **Value:** on the step 3 and step 4 pages, the share of hours flagged is labelled "Hours flagged". For uploads it carries the note: "In the study, the settings were chosen to flag no more than 2% of hours in a period with no known excess. A higher share in your data may mean real excess, or that the model fits your machines less well." For the study examples, the note points to the Limits page for the shares flagged in the test periods.
- **Reason:** on a firm's own data there is no period known to be free of excess, so the share flagged is not a false-alarm rate.
- **Decided by:** the author (2 December 2026).
- **Tests:** `test_analysis_pages.py::test_hours_flagged_wording_and_note_for_uploads`, `::test_no_false_alarm_wording_in_pages`.

**H2. Tariff box**
- **Value:** an optional tariff in rand per kWh, in the sidebar of every analysis page. It defaults to the tariff entered on the upload page, or 0. When set, every kWh column in a table gets a matching rand column (kWh × tariff), and each headline energy box shows the rand amount on a line under it. Headline boxes show kWh below 10,000 and MWh above, so they are not cut off (on the live app, "1,684 kWh (R …)" was cut off). At 0, only kWh is shown.
- **Reason:** notebook 08 left the cost conversion to the firm.
- **Decided by:** plan, agreed by the author.
- **Tests:** `test_analysis_pages.py::test_tariff_adds_rand_columns`, `::test_metric_values_fit`.

**H3. Data source and computing**
- **Value:**
  - **Data source:** every analysis page analyses one source, chosen in the sidebar: the Company A or B study example, or the user's upload (offered once an upload has been prepared). The chosen source and the tariff are kept across pages.
  - **Study examples:** their step results are computed once on the author's computer with the reproduction-tested code (`tools/build_builtin_results.py`) and saved in `app/builtin/`. The app loads them instead of retraining.
  - **Uploads:** an upload's results are computed in the session, and recomputed whenever the file, the settings or the state mapping change. The sidebar shows how long the last analysis of the upload took. A step that cannot run on the upload shows the reason from the data-length rules (A4).
  - **Processors and warm-up:**
    - XGBoost uses at most 4 threads, and never more than the processors the app may actually use (the affinity mask and both cgroup v1 and v2 CPU quotas).
    - When the app process starts, a background warm-up runs a tiny XGBoost fit and chart build on made-up numbers.
    - The sidebar shows the time of the last upload analysis and the thread count, after the analysis has run. It says "1 processor thread" when there is one and "threads" otherwise (author, 3 December 2026).
- **Reason:**
  - On Streamlit Community Cloud, step 5 for a study example was still computing after more than 3 minutes (2 December 2026). The most likely cause was XGBoost starting one thread per host processor inside a container limited to one or two. On the author's computer, the same computation takes 3 seconds with one processor.
  - Loading saved results removes the risk for the examples. They cannot change, and the reproduction test still recomputes everything locally.
  - The choice of data source was lost when the user changed page, because Streamlit clears a widget's value when a page that does not show the widget runs. The choice is therefore stored separately from the widget.
  - Keeping results in the session, with no cross-session cache, keeps the privacy rule (G1) simple and testable.
- **Measured:**
  - **Author's computer, one processor:** for the example uploads, checking and preparation take about 1 second, steps 1–5 take 1–3 seconds and the forecast about 1 second.
  - **Online app, Company A example upload** (reported by the author, 2 December 2026): under 10 seconds in an ordinary session; more than 2½ minutes for the first analysis after the app was rebooted; about 25 seconds in a fresh session afterwards.
  - The online app's waiting message therefore says the analysis usually takes under a minute, that long files take longer, and that the first analysis after the app has been idle or restarted can take a few minutes. The sidebar shows the actual time after each analysis.
  - **Online app, 3 December 2026** (reported by the author): the first upload analysis after a reboot was still running after 4½ minutes, against about 25 seconds for a second run.
  - **Author's computer, Company A example upload, steps 1 to 5:**
    - by thread count: 3.4 s with 1, 2 or 4 threads; 5.1 s with 8; 8.2 s with 15, 30 or 60;
    - results are identical at every thread count (candidate excess 273.84 kWh);
    - in a fresh process the first and second analyses take the same time, so there is no one-off start-up cost on that computer (imports about 2 s, at app start);
    - through the app on a fresh server, the first and second browser sessions were the same (analysis 3 s, Step 5 page 11–12 s, Forecast page 4 s).
  - **Likely cause of the slow first run online (not confirmed):** too many XGBoost threads on a machine whose CPU use is limited, made worse while the server is busy starting up. The earlier processor check read only the cgroup v2 quota. The 4-thread cap and the reading of both quota types limit the threads whatever the server reports.
  - **Online app after the fix, Company A example upload (measured 3 December 2026, automated browser):**
    - the online server allows the app **1 processor thread**, shown in the sidebar;
    - first browser session after the redeploy: app load 13 s, upload check and preparation 10 s, Step 5 page 16 s (analysis 7 s), Forecast page 6 s;
    - second session: app load 8 s, upload 8 s, Step 5 page 15 s (analysis 7 s), Forecast page 6 s;
    - the previous version, measured in three sessions just before the redeploy, also took 7–8 s for the analysis, so the fix did not change an ordinary run.
  - **After a reboot by the author (3 December 2026):** first automated session app load 9 s, upload 8 s, Step 5 page 15 s (analysis 7 s), Forecast page 6 s; second session load 7 s, upload 9 s, Step 5 page 16 s (analysis 7 s), Forecast page 6 s.
  - **Result:** the 4½-minute first run was not seen after the redeploy or after the reboot; with the fix, the first analysis takes the same 7 s as later ones. Because the slow run was never reproduced on demand, its cause stays unconfirmed (see the likely cause above).
- **Decided by:** the author (saved study results, kept choices: 2 December 2026).
- **Tests:** `test_builtin_results.py::test_saved_results_equal_fresh_computation`, `::test_saved_totals_are_the_studys`, `::test_source_and_tariff_kept_in_session_values`, `::test_upload_wait_message`, `::test_cpu_quota_parsing`, `::test_xgboost_threads_capped_at_4`, `::test_warmup_runs_once_in_background`, `::test_upload_time_caption_singular_for_one_thread`, `test_analysis_pages.py::test_pages_on_study_example`, `::test_pages_on_upload`, `::test_step_not_run_message`, `test_reproduction.py` (all 24 checks, unchanged with the new processor count).

**H4. Limits page**
- **Value:** the Limits page (`content/limits.md`) states what the results cannot show. Every figure it quotes is checked against the saved results of notebook 07 or recomputed from the Company A example file:
  - Company B flagged 2.81% of test hours, and the Company A example flagged 2.58% of its checked hours with the upload settings (2.72% on the online app, G5);
  - recall with the upload settings: 41.0% of events, 58.6% of 3- and 8-hour events, and 71.5% of injected energy recovered;
  - Company A's own settings: 23.0% of events and 50.0% of energy;
  - 5.6% of Company B's 1-hour events found with k = 3;
  - 88% of Company A's events not checkable.
- **Reason:** the About page refers to it, and the plan requires the limits to be stated in the app.
- **Decided by:** draft by Claude for the author to edit (2 December 2026).
- **Tests:** `test_analysis_pages.py::test_limits_figures_match_saved_results`, `::test_limits_page_shows_text`.

**H5. CSV downloads**
- **Value:** every results table on the analysis pages has a "Download table (CSV)" button. The file is built in memory in the user's browser session; nothing is saved on the server.
- **Tests:** `test_analysis_pages.py::test_pages_on_study_example` (a download button on every page); `test_privacy.py::test_no_cache_writes_or_logging_in_app_code`.


**H6. Tables fit the page**
- **Value:** results tables are plain HTML tables (`views/display.py`):
  - **Wrapping:** words never break mid-word (text wraps only at spaces, and a value without spaces, such as 2022-06, stays on one line), and numbers never wrap.
  - **Formatting:** empty cells show "–", events and counts are whole numbers, and headers are short.
  - **Width:** each table is only as wide as its contents, so machine columns stay narrow, and never wider than the page.
  - **Length:** up to 20 rows show without scrolling; longer tables scroll inside a box.
  - **Downloads:** every table has a CSV download with all rows and columns.
  - **Step 5 priority list:** the columns are #, Machine, Candidate excess (kWh), Events, Main state, Recurring pattern, Idle above best level (kWh) and, when any, Inconsistent records (kWh). The suggested first check is on its own line under each machine.
  - **Recurring patterns:** Machine, Start, Days, Candidate excess (kWh), Typical hours, Main state, Weekdays.
  - **Step 4 events:** Machine, Start, Hours, Expected (kWh), Excess (kWh), State, Explanation (group and reason together). Actual energy (expected + excess) is in the download.
  - **Step 1 coverage:** a machine-by-month colour grid, because 20 months do not fit as table columns. A blank cell means no possible hours; the exact values are shown on hover and are in the download.
  - **Upload page:** the shift fields appear only for "Shifts on set days".
- **Reason:** the author's review of the live app at about 800 px wide (3 December 2026), where the page has 512–544 px beside the open sidebar. Streamlit's interactive tables split words and headers ("Pri/ori/ty"), showed events as 3.0000 and empty cells as "•", and were wider than the page.
- **Checked:** every page was rendered at 800 px and 1,280 px for both study examples and the Company A example upload, 25 page views at each width, with no error and no table wider than its box.
- **Decided by:** the author (2 and 3 December 2026).
- **Tests:** `test_analysis_pages.py::test_tables_show_up_to_20_rows_then_scroll`, `::test_table_cells_never_break_words`, `::test_empty_cells_show_a_dash`, `::test_priority_table_short_headers_whole_events_and_own_line_checks`, `::test_recurring_patterns_table_columns`, `::test_events_table_columns`, `::test_coverage_is_a_grid_without_none`, `test_upload_page.py::test_shift_fields_only_for_shift_plants`.

**H7. Charts**
- **Value:** charts are drawn with Altair and cannot be zoomed or panned, so scrolling the page never distorts them.
  - **Hourly charts (Step 4, Forecast):** lines break wherever an hour is missing (nights, weekends, gaps), and the series have clearly different colours: actual blue, expected or forecast orange, threshold or persistence grey dashed.
  - **Step 4 chart:** flagged hours are red points, as in notebook 07. It opens on the machine and week with the most candidate excess.
  - **Forecast chart:** opens on the machine with the most energy, in its week with the most energy.
  - **Step 2:** horizontal bars per machine, in order of energy above the best level, with legend labels "Mean idle power" and "Best level", so every machine label shows at any width.
  - **Step 5:** a coloured machine-by-hour heatmap.
- **Reason:** the author's review (3 December 2026): lines joined across nights and weekends, flags were not marked, the two blues looked alike, scrolling zoomed the chart (to a y-axis of −1,200), machines were sorted as text (0, 1, 10, 12, 2), legend labels were cut off, the forecast opened on Machine 0 (where the forecast is worse than persistence), and the Step 5 grid needed sideways scrolling.
- **Decided by:** the author (3 December 2026).
- **Tests:** `test_analysis_pages.py::test_charts_cannot_zoom`, `::test_step4_chart_breaks_at_gaps_marks_flags_and_uses_distinct_colours`, `::test_chart_opens_on_most_candidate_excess`, `::test_step2_bars_in_order_of_energy_above_best_level`, `::test_heatmap_is_a_chart_labelled_machine`, `::test_forecast_chart_opens_on_machine_with_most_energy`.
---

## I. Forecast

**I1. Study examples show the saved predictions**
- **Value:** for Companies A and B, the Forecast page shows notebook 05's and 06's saved test-period predictions (XGBoost with the previous hour's production variables) against actual energy and persistence. Nothing is refitted.
- **Decided by:** the author (2 December 2026).
- **Tests:** `test_forecast.py::test_forecast_page_study_matches_saved_metrics`, `test_reproduction.py::test_forecast_metrics`.

**I2. Forecasting inputs for uploads**
- **Value:** built as in notebook 04, by working pattern:
  - **24/7 plants (Company A's design):** energy 1, 2, 3, 24 and 168 hours earlier; the mean of the previous 24 hours (at least 18 present); the previous hour's production variables; hour of day, day of week, weekend, public holiday, shutdown. Persistence = energy 1 hour earlier.
  - **Shift plants (Company B's design):** on working days' shift hours, energy in the previous shift hour, at the same hour on the previous working day, and the mean over the previous shift's worth of hours (at least two thirds present); the last observed energy and the hours since it; the previous shift hour's production variables; a first-shift-hour flag; hour of day, day of week, public holiday, shutdown. Persistence = last observed energy. The shift length comes from the settings (Company B: 9 hours).
  - **Production variables:** every state share and, when given, items per minute. Notebooks 05 and 06 used a fixed subset per company (Company A: automatic and alarm shares and items; Company B: production and standby shares).
  - **No same-hour energy, state or production input** is used.
- **Reason:** generalises notebook 04's two designs to any firm's states and shift length. Rebuilt from notebook 04's own hourly data, the energy inputs are identical to notebook 04's for both companies.
- **Tests:** `test_forecast.py::test_lag_inputs_equal_notebook_04`, `::test_persistence_definitions`, `::test_upload_forecast_trains_on_learning_and_tests_on_checked`.

**I3. Fixed forecasting settings (no tuning)**
- **Value:** XGBoost predicting the change from the persistence value, with absolute-error loss, depth 6 and 600 trees (learning rate 0.05, subsample 0.8, column sample 0.8). Notebooks 05 and 06 chose this same configuration for both companies, so no choice between companies was needed. It is fitted once on the learning period (rows with every input present; shift plants on working days only) and tested on the checked period, without cross-validation or tuning.
- **Decided by:** the author ("train with the study's fixed settings and no tuning, like stage 4", 2 December 2026).
- **Tests:** `test_forecast.py::test_fixed_settings_are_notebooks_05_and_06_choice`, `::test_upload_forecast_beats_persistence_on_examples` (Company A example MAE 14.5% below persistence, Company B example 13.0% below).

**I4. Minimum data** (rule A5)
- **Value:** at least 4 months, or 3 months before a "checked period starts on" date. Otherwise the page shows the reason.
- **Test:** `test_forecast.py::test_forecast_needs_four_months`.

---

## J. Checks of the upload path

**J1. Upload-path check on the full raw data**
- **What:** `tools/upload_path_check.py` turns Company A's and B's raw data (A: regular 5-minute records; B: 1-minute records) into upload files and runs the whole upload path twice:
  - a comparable run: checked period from the study's test date, notebook 04's shutdowns typed in, and each company's study detection settings, passed through an override that the app itself never uses;
  - a default run: what a firm would get.
- **Results:** `reports/upload_path_check.md`: the tables are generated by the script, and the findings are written by hand in `reports/upload_path_check_findings.md`, which the script appends. This is a reported check, not a pass/fail test: the upload path is not expected to match the notebooks exactly. Last run: 2 December 2026, with rules C4, C5 and D1 as revised that day.

**J2. Cut-down files**
- **What:** the whole upload path (validation, preparation, steps, forecast) on six files:
  - under 2 months;
  - about 2 months;
  - about 5 months;
  - no state column;
  - no counts or cycle time;
  - energy only.

  Each must run exactly the steps that rules A4 and A5 allow, and every step that does not run must say why.
- **Tests:** `test_cut_down_files.py::test_cut_down_file`, `::test_five_months_warns_about_little_data`, `::test_no_counts_uses_states_for_non_production`.
