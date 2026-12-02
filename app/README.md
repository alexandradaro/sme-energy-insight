# SME energy framework – prototype app

Analysis package behind the prototype web app (Objective 5). Built-in examples: Companies A and B,
using the study's settings from notebooks 05 to 08.

**Data credit and terms.** The worked examples use data derived from the SME Manufacturing Dataset:
Atzeni, D., Ramjattan, R., Figliè, R., Baldi, G. and Mazzei, D. 2023. Data-driven insights through industrial retrofitting: an anonymized dataset with machine learning use cases. *Sensors*, 23(13): 6078. https://doi.org/10.3390/s23136078.
Dataset: https://github.com/HumanCenteredTechnology/SME-Manufacturing-Dataset. These data are shared for research and educational purposes only and remain under the
dataset authors' terms. The repository licence (MIT) covers the code only.

## Layout

| File | Step | Source notebook |
|---|---|---|
| `sme_energy/config.py` | Settings: built-in examples (A, B) and uploads (Company B's settings, no tuning) | 07, 08 |
| `sme_energy/data.py` | Loads `prepared/` hourly files | 04 |
| `sme_energy/check.py` | 1 Data check: coverage, suspect values, production records inconsistent with machine state | 04, 08 |
| `sme_energy/rules.py` | 2 Idle energy against best demonstrated level; 3 State rule | 07, 08 |
| `sme_energy/expected.py` | 4 Context-aware detection: expected-energy model, out-of-fold thresholds, flags, explanations | 07, 08 |
| `sme_energy/priorities.py` | 5 Priorities, recurring patterns, first checks | 08 |
| `sme_energy/forecast.py` | Forecast screen (saved 05/06 test predictions) | 05, 06 |
| `sme_energy/pipeline.py` | Runs steps 1–5 for a built-in example | – |
| `sme_energy/builtin.py`, `builtin/`, `tools/build_builtin_results.py` | Saved step results for Companies A and B, loaded by the app; rebuild with the tool after any analysis-code change | – |
| `tests/test_reproduction.py` | Reproduction test against the saved results of 05–08 | – |
| `sme_energy/template.py` | Input template, upload validation, data-length rules, state mapping | – |
| `sme_energy/prepare.py` | Preparing uploads: hourly energy, coverage, calendar (country holidays + typed days), shutdowns, suspect values, split by date | 04 rules |
| `sme_energy/upload_steps.py` | Steps 1 to 5 for uploads (step 5 ranks on steps 2–3 when step 4 cannot run) | 07, 08 |
| `streamlit_app.py` | App entry point and page navigation | – |
| `views/home.py` | Home: readiness check; the four starting points are read from `content/readiness.md` | – |
| `views/guides.py` | Guide pages and About, showing `content/*.md` unchanged | – |
| `views/upload.py` | Upload page: template download, settings, validation report, state mapping | – |
| `tools/make_examples.py` | Builds `examples/` (blank template; Company A and B example files at 15 minutes) from the raw data | 04 rules |
| `tests/test_template.py`, `tests/test_prepare.py`, `tests/test_upload_steps.py`, `tests/test_upload_step4.py`, `tests/test_upload_page.py`, `tests/test_pages.py`, `tests/test_privacy.py` | Validator, data-length rules, state mapping; upload page smoke test | – |

## Run the app locally

```
cd app
streamlit run streamlit_app.py
```

## Privacy

Uploaded files live only in the session (`st.session_state`). The app never caches uploaded data with
`st.cache_data` / `st.cache_resource` (shared across sessions), never writes it to disk and never logs it.

Every rule the app uses that is not in notebooks 04–08 is listed, with its reason and test, in `DESIGN_DECISIONS.md`.

The notebooks are not changed. The package reads `prepared/` and `results/` from the parent folder.

## Run the reproduction test

```
cd app
python -m pytest tests -v
```
