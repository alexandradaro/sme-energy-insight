"""Cut-down files (build task 11): the whole upload path on files that are short or miss columns.

Each case runs validation, preparation, the analysis steps and the forecast, and checks that exactly the steps allowed
by the data-length and missing-data rules (DESIGN_DECISIONS A4, A5) produce results.
"""
import sys
from pathlib import Path

import pandas as pd
import pytest

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from sme_energy.forecast import run_upload_forecast                  # noqa: E402
from sme_energy.prepare import analysis_frame, prepare_upload        # noqa: E402
from sme_energy.template import UploadSettings, apply_mapping, read_upload, suggest_mapping, validate   # noqa: E402
from sme_energy.upload_steps import run_upload_steps                 # noqa: E402

A = UploadSettings(timezone='Europe/Rome', country='IT')
B = UploadSettings(timezone='Europe/Rome', country='IT', working_pattern='shifts', shift_start_hour=8, shift_end_hour=17)


def example(company):
    return read_upload(APP / 'examples' / f'company_{company}_example.csv')


def until(raw, end):
    return raw[pd.to_datetime(raw['timestamp'], utc=True) < pd.Timestamp(end, tz='UTC')]


CASES = {
    # name: (file, settings, steps with results, forecast runs, step 5 based on)
    'Under 2 months (B, June to mid-July)': (lambda: until(example('B'), '2022-07-20'), B, {1}, False, None),
    'About 2 months (B, June to early August)': (lambda: until(example('B'), '2022-08-05'), B, {1, 2, 3, 5}, False,
                                                 'steps 2 and 3'),
    'About 5 months (B, June to October)': (lambda: until(example('B'), '2022-11-01'), B, {1, 2, 3, 4, 5}, True, 'step 4'),
    'No state column (A)': (lambda: example('A').drop(columns=['state']), A, {1, 2, 5}, True, 'step 2'),
    'No counts or cycle time (A)': (lambda: example('A').drop(columns=['items', 'cycle_time']), A, {1, 2, 3, 4, 5},
                                    True, 'step 4'),
    'Energy only (B)': (lambda: example('B')[['timestamp', 'machine', 'power_kw']], B, {1}, True, None),
}


@pytest.mark.parametrize('case', list(CASES))
def test_cut_down_file(case):
    build, settings, expected_steps, forecast_runs, based_on = CASES[case]
    raw = build()
    report = validate(raw, settings)
    assert report.ok, report.errors
    mapping = suggest_mapping(report.state_labels)
    grid, summary = prepare_upload(apply_mapping(report.data, mapping), report, settings, mapping)
    frame = analysis_frame(grid, settings)
    results = run_upload_steps(grid, frame, summary, settings, mapping, report.steps)

    ran = {step for step in (1, 2, 3, 4, 5) if f'step{step}' in results}
    assert ran == expected_steps, (case, ran)
    assert {s for s in (1, 2, 3, 4, 5) if report.steps[s][0]} == expected_steps
    for step in {1, 2, 3, 4, 5} - expected_steps:
        assert report.steps[step][1]                       # every step that does not run says why
    if based_on:
        assert results['step5']['based_on'] == based_on
    assert report.steps['forecast'][0] == forecast_runs
    if forecast_runs:
        assert run_upload_forecast(grid, settings, summary) is not None


def test_five_months_warns_about_little_data():
    report = validate(until(example('B'), '2022-11-01'), B)
    assert report.steps[4][0] and report.steps[4][1].startswith('Warning: thresholds rest on little data')


def test_no_counts_uses_states_for_non_production():
    raw = example('A').drop(columns=['items', 'cycle_time'])
    report = validate(raw, A)
    mapping = suggest_mapping(report.state_labels)
    grid, summary = prepare_upload(apply_mapping(report.data, mapping), report, A, mapping)
    frame = analysis_frame(grid, A)
    assert (frame['is_non_production'] == frame['state'].isin(['Alarm'])).all()     # A's states: only Alarm is non-production
    results = run_upload_steps(grid, frame, summary, A, mapping, report.steps)
    assert results['step1']['records_check'] is None                                  # needs counts
