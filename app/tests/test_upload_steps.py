"""Steps 1, 2, 3 and 5 for uploads (build task 6)."""
import sys
from pathlib import Path

import pandas as pd
import pytest

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from sme_energy.prepare import analysis_frame, prepare_upload        # noqa: E402
from sme_energy.template import UploadSettings, apply_mapping, read_upload, suggest_mapping, validate   # noqa: E402
from sme_energy.upload_steps import run_upload_steps                 # noqa: E402

SETTINGS = {
    'A': UploadSettings(timezone='Europe/Rome', country='IT'),
    'B': UploadSettings(timezone='Europe/Rome', country='IT', working_pattern='shifts', shift_start_hour=8, shift_end_hour=17),
}


def run(raw, settings, without_step_4=True):
    report = validate(raw, settings)
    mapping = suggest_mapping(report.state_labels)
    grid, summary = prepare_upload(apply_mapping(report.data, mapping), report, settings, mapping)
    steps = {**report.steps, 4: (False, 'not built yet')} if without_step_4 else report.steps
    return run_upload_steps(grid, analysis_frame(grid, settings), summary, settings, mapping, steps), report


@pytest.fixture(scope='module')
def results():
    return {c: run(read_upload(APP / 'examples' / f'company_{c}_example.csv'), SETTINGS[c])[0] for c in 'AB'}


def test_records_check_finds_machine_6_only(results):
    """Rule D1, 75th-percentile version (author's decision, 2 December 2026): in the Company A example file the check
    finds exactly Machine 6 for June to August 2022, as notebook 08 did; manual production never qualifies."""
    table = results['A']['step1']['records_check']
    months = results['A']['step1']['inconsistent_months']
    assert set(months.get_level_values('asset')) == {'Machine 6'}
    assert [str(m) for m in months.get_level_values('month')] == ['2022-06', '2022-07', '2022-08']
    checked_states = set(table[table['checked_state']].index.get_level_values('State'))
    assert checked_states == {'Automatic production'}
    assert results['B']['step1']['records_check'] is None          # Company B has no counts


def test_step1_tables(results):
    coverage = results['A']['step1']['coverage']
    assert coverage['Coverage (%)'].between(0, 100).all()
    assert results['A']['step1']['excluded'].empty


@pytest.mark.parametrize('company', ['A', 'B'])
def test_steps_2_and_3_on_checked_period(results, company):
    step2, step3 = results[company]['step2'], results[company]['step3']
    assert step2['summary']['Above best level (kWh)'] > 0
    assert 0 < step3['flagged_pct'] < 5
    assert step3['percentile'] == 0.99                             # upload setting (Company B's)
    assert (step3['hours']['is_checked']).all()


@pytest.mark.parametrize('company', ['A', 'B'])
def test_step5_without_step4_ranks_without_double_counting(results, company):
    table = results[company]['step5']['priority']
    assert results[company]['step5']['based_on'] == 'steps 2 and 3'
    total = table['Non-production energy above best level (kWh)'] + table['State-rule excess in production hours (kWh)']
    assert (abs(table['Total used for ranking (kWh)'] - total) < 1e-9).all()
    assert table['Total used for ranking (kWh)'].is_monotonic_decreasing
    assert list(table['Priority']) == list(range(1, len(table) + 1))


def test_company_a_shift_start_pattern(results):
    """The 06:00 shift-start pattern of notebook 08 also shows up in the state-rule flags."""
    recurring = results['A']['step5']['recurring']
    assert (recurring['Local start hour'] == '06:00').sum() >= 3


def test_energy_only_upload_runs_step_1_only():
    raw = read_upload(APP / 'examples' / 'company_B_example.csv')[['timestamp', 'machine', 'power_kw']]
    results, report = run(raw, SETTINGS['B'])
    assert set(results) == {'step1', 'checked', 'weeks'}


def test_counts_without_states_runs_steps_2_and_5():
    raw = read_upload(APP / 'examples' / 'company_A_example.csv').drop(columns=['state'])
    results, report = run(raw, SETTINGS['A'])
    assert 'step2' in results and 'step3' not in results
    assert results['step5']['based_on'] == 'step 2' and len(results['step5']['priority']) > 0


def test_machines_reported_individually(results):
    """Uploads report every machine by name; the 'Other machines' group (Company B, under 200 test hours) is not used."""
    checked = results['B']['checked']
    assert (checked['machine_label'] == checked['asset'].astype(str)).all()
    assert 'Other machines' not in set(checked['machine_label'])
