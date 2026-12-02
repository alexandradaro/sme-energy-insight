"""Step 4 (context-aware detection) and step 5 for uploads (build task 7)."""
import sys
from pathlib import Path

import pandas as pd
import pytest

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from sme_energy.config import STUDY, UPLOAD                            # noqa: E402
from sme_energy.prepare import analysis_frame, prepare_upload          # noqa: E402
from sme_energy.template import UploadSettings, apply_mapping, read_upload, suggest_mapping, validate   # noqa: E402
from sme_energy.upload_steps import run_upload_steps, step4_config     # noqa: E402

SETTINGS = {
    'A': UploadSettings(timezone='Europe/Rome', country='IT'),
    'B': UploadSettings(timezone='Europe/Rome', country='IT', working_pattern='shifts', shift_start_hour=8, shift_end_hour=17),
}


def run(raw, settings):
    report = validate(raw, settings)
    mapping = suggest_mapping(report.state_labels)
    grid, summary = prepare_upload(apply_mapping(report.data, mapping), report, settings, mapping)
    frame = analysis_frame(grid, settings)
    return run_upload_steps(grid, frame, summary, settings, mapping, report.steps), frame, summary


@pytest.fixture(scope='module')
def results():
    return {c: run(read_upload(APP / 'examples' / f'company_{c}_example.csv'), SETTINGS[c]) for c in 'AB'}


def test_upload_settings_are_company_b_settings(results):
    b = STUDY['B']
    assert (UPLOAD['q'], UPLOAD['k'], UPLOAD['xgb'], UPLOAD['state_rule_percentile']) == \
           (b['q'], b['k'], b['xgb'], b['state_rule_percentile']) == (0.90, 3, b['xgb'], 0.99)
    assert b['xgb']['n_estimators'] == 600
    _, frame, summary = results['B']
    cfg = step4_config(frame, summary, SETTINGS['B'])
    assert (cfg['q'], cfg['k'], cfg['xgb']) == (0.90, 3, UPLOAD['xgb'])
    assert cfg['folds'] == summary['fold_windows']


def test_features_follow_notebook_07(results):
    features_a = results['A'][0]['step4']['features']
    assert {'items_per_min', 'cycle_time_mean', 'is_weekend'} <= set(features_a)
    features_b = results['B'][0]['step4']['features']
    assert 'is_weekend' not in features_b and 'items_per_min' not in features_b
    for features in (features_a, features_b):
        assert not any('lag' in f for f in features)                  # no energy lags (notebook 07)
        assert 'hours_since_gap' not in features and 'product' not in features   # held back for explanation


def test_flags_only_in_checked_period_with_k_3(results):
    for company in 'AB':
        checked = results[company][0]['step4']['checked']
        assert checked['is_checked'].all() and checked['flagged'].any()
        events = results[company][0]['step4']['events']
        assert (events['Hours'] >= 3).all()                           # k = 3: shorter runs cannot be flagged


def test_explanations(results):
    groups_b = results['B'][0]['step4']['events']['Group']
    assert set(groups_b) <= {'Explained', 'Unexplained'}             # stop reasons recorded: every flag is checkable
    reasons_b = results['B'][0]['step4']['events']['Reason']
    assert reasons_b.str.startswith('Stop reason: ').any()
    events_a = results['A'][0]['step4']['events']
    not_checkable = events_a[events_a['Group'] == 'Not checkable']
    assert len(not_checkable) and not not_checkable['Machine'].isin(['Machine 2', 'Machine 3', 'Machine 5']).all()


def test_step5_uses_candidate_excess(results):
    for company in 'AB':
        res = results[company][0]
        assert res['step5']['based_on'] == 'step 4'
        assert abs(res['step5']['candidate_total_kwh'] - res['checked']['candidate_excess_kwh'].sum()) < 1e-9
        assert set(res['checked'].loc[res['checked']['candidate'], 'Group']) <= {'Unexplained', 'Not checkable'}


def test_pooled_threshold_warning(results):
    step4 = results['B'][0]['step4']
    pooled = step4['thresholds'][step4['thresholds']['Pooled threshold used']]
    assert (pooled['Out-of-fold residuals'] < 100).all() and len(pooled) >= 1
    assert any('pooled threshold' in w for w in step4['warnings'])


def test_missing_state_in_start_period_warning():
    raw = read_upload(APP / 'examples' / 'company_B_example.csv')
    june = pd.to_datetime(raw['timestamp'], utc=True) < pd.Timestamp('2022-07-01', tz='UTC')
    raw.loc[june & (raw['state'] == 'Tooling'), 'state'] = 'Production'
    results, _, _ = run(raw, SETTINGS['B'])
    assert any('Tooling' in w and 'start period' in w for w in results['step4']['warnings'])


def test_machine_without_learning_data_is_named():
    raw = read_upload(APP / 'examples' / 'company_B_example.csv')
    late = raw[(raw['machine'] == 'Machine 4') & (pd.to_datetime(raw['timestamp'], utc=True) >= pd.Timestamp('2022-10-01', tz='UTC'))]
    raw = pd.concat([raw, late.assign(machine='Machine 99')], ignore_index=True)
    results, _, _ = run(raw, SETTINGS['B'])
    assert any('Machine 99' in w for w in results['step4']['warnings'])
    assert not results['step4']['checked'].loc[results['step4']['checked']['asset'] == 'Machine 99', 'flagged'].any()
