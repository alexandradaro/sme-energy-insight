"""Reproduction test: the app's package must give notebook 05 to 08's saved results for Companies A and B.

Run from the app folder:  python -m pytest tests -v
"""
import ast
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sme_energy import run_study                                      # noqa: E402
from sme_energy.config import STUDY, project_root                    # noqa: E402
from sme_energy.forecast import load_saved_predictions, metrics      # noqa: E402

ROOT = project_root()
R07 = ROOT / 'results' / '07_detection'
R08 = ROOT / 'results' / '08_decision_support'
COMPANIES = ['A', 'B']


def close(a, b):
    return np.allclose(np.asarray(a, dtype=float), np.asarray(b, dtype=float), rtol=1e-9, atol=1e-9, equal_nan=True)


@pytest.fixture(scope='session')
def results():
    return {c: run_study(c) for c in COMPANIES}


# ---------------------------------------------------------------- settings

@pytest.mark.parametrize('company', COMPANIES)
def test_settings_match_notebook_07(company):
    cfg = STUDY[company]
    chosen = pd.read_csv(R07 / 'chosen_detection_settings.csv').set_index(['Company', 'Method'])
    assert ast.literal_eval(chosen.loc[(company, 'XGBoost, with context'), 'Setting']) == (cfg['q'], cfg['k'])
    assert ast.literal_eval(chosen.loc[(company, 'State rule'), 'Setting'])[0] == cfg['state_rule_percentile']
    model = pd.read_csv(R07 / 'expected_model_settings.csv').set_index(['Company', 'Model', 'Version'])
    row = model.loc[(company, 'XGBoost', 'With context')]
    assert row['Loss'] == 'Absolute error' and cfg['xgb']['objective'] == 'reg:absoluteerror'
    assert int(row['max_depth']) == cfg['xgb']['max_depth'] and int(row['n_estimators']) == cfg['xgb']['n_estimators']


# ---------------------------------------------------------------- step 4

@pytest.mark.parametrize('company', COMPANIES)
def test_thresholds(results, company):
    saved = pd.read_csv(R07 / 'thresholds_by_machine.csv')
    saved = saved[(saved['Company'] == company) & (saved['q'] == STUDY[company]['q'])].set_index('Machine')
    ours = results[company]['step4']['thresholds']
    assert close(ours.loc[saved.index, 'Threshold (kWh)'], saved['Threshold (kWh)'])
    assert (ours.loc[saved.index, 'Out-of-fold residuals'].to_numpy() == saved['Out-of-fold residuals'].to_numpy()).all()


@pytest.mark.parametrize('company', COMPANIES)
def test_events_and_explanations(results, company):
    saved = pd.read_csv(R07 / 'test_events_main_detector.csv')
    saved = saved[saved['Company'] == company].reset_index(drop=True)
    ours = results[company]['step4']['events']
    assert len(ours) == len(saved)
    assert (ours['Machine'].to_numpy() == saved['Machine'].to_numpy()).all()
    starts = pd.to_datetime(saved['Start (local)'], utc=True)
    assert (ours['Start (local)'].dt.tz_convert('UTC').to_numpy() == starts.to_numpy()).all()
    assert (ours['Hours'].to_numpy() == saved['Hours'].to_numpy()).all()
    assert close(ours['Excess (kWh)'], saved['Excess (kWh)'])
    assert close(ours['Expected (kWh)'], saved['Expected (kWh)'])
    assert (ours['Group'].to_numpy() == saved['Group'].to_numpy()).all()
    assert (ours['Reason'].to_numpy() == saved['Reason'].to_numpy()).all()


@pytest.mark.parametrize('company', COMPANIES)
def test_hourly_flags(results, company):
    saved = pd.read_parquet(R08 / 'test_hours_with_flags.parquet')
    saved = saved[saved['Company'] == company].reset_index(drop=True)
    ours = results[company]['step4']['checked']
    assert len(ours) == len(saved)
    for column in ['energy_kwh', 'expected_kwh', 'residual_kwh', 'threshold_kwh']:
        assert close(ours[column], saved[column]), column
    for column in ['flagged', 'candidate', 'Group']:
        assert (ours[column].to_numpy() == saved[column].to_numpy()).all(), column


# ---------------------------------------------------------------- steps 2, 3 and 5

@pytest.mark.parametrize('company', COMPANIES)
def test_machine_ranking(results, company):
    saved = pd.read_csv(R08 / f'machine_ranking_{company}.csv')
    ours = results[company]['step5']['ranking'].reset_index()
    assert list(ours['Machine'].astype(str)) == list(saved['Machine'].astype(str))
    for column in ['test_hours', 'test_energy_kwh', 'candidate_excess_kwh', 'explained_excess_kwh',
                   'inconsistent_records_kwh', 'candidate_events', 'candidate_kwh_per_week']:
        assert close(ours[column], saved[column]), column


def test_candidate_totals(results):
    assert round(results['A']['step5']['candidate_total_kwh']) == 429
    assert round(results['B']['step5']['candidate_total_kwh']) == 1684


@pytest.mark.parametrize('company', COMPANIES)
def test_priority_list(results, company):
    saved = pd.read_csv(R08 / 'priority_list.csv')
    saved = saved[saved['Company'] == company].reset_index(drop=True)
    ours = results[company]['step5']['priority']
    assert list(ours['Machine'].astype(str)) == list(saved['Machine'].astype(str))
    assert (ours['Priority'].to_numpy() == saved['Priority'].to_numpy()).all()
    for column in ['Candidate excess (kWh)', 'Candidate events', 'Non-production energy above best level (kWh)',
                   'Inconsistent production records (kWh)']:
        assert close(ours[column], saved[column]), column
    for column in ['Main state of candidate excess', 'Recurring pattern', 'Suggested first check']:
        assert list(ours[column]) == list(saved[column]), column


@pytest.mark.parametrize('company', COMPANIES)
def test_recurring_patterns(results, company):
    saved = pd.read_csv(R08 / 'recurring_patterns.csv')
    saved = saved[saved['Company'] == company].reset_index(drop=True)
    ours = results[company]['step5']['recurring']
    assert len(ours) == len(saved)
    if len(saved):
        assert list(ours['Machine'].astype(str)) == list(saved['Machine'].astype(str))
        assert list(ours['Local start hour']) == list(saved['Local start hour'])
        assert close(ours['Candidate excess (kWh)'], saved['Candidate excess (kWh)'])


@pytest.mark.parametrize('company', COMPANIES)
def test_explanation_coverage(results, company):
    saved = pd.read_csv(R08 / 'explanation_coverage.csv')
    saved = saved[saved['Company'] == company].reset_index(drop=True)
    ours = results[company]['step5']['coverage']
    assert list(ours['Group']) == list(saved['Group'])
    assert (ours['Events'].to_numpy() == saved['Events'].to_numpy()).all()
    assert close(ours['Excess (kWh)'], saved['Excess (kWh)'])


@pytest.mark.parametrize('company', COMPANIES)
def test_idle_energy(results, company):
    saved = pd.read_csv(R08 / 'non_production_energy.csv')
    saved = saved[saved['Company'] == company].reset_index(drop=True)
    ours = results[company]['step2']['table']
    assert list(ours['Machine'].astype(str)) == list(saved['Machine'].astype(str))
    for column in ['Non-production hours', 'Non-production energy (kWh)', 'Best demonstrated level (kW)',
                   'Above best level (kWh)', 'Above best level per week (kWh)']:
        assert close(ours[column], saved[column]), column
    assert close(ours['Share of checked hours (%)'], saved['Share of test hours (%)'])


@pytest.mark.parametrize('company', COMPANIES)
def test_state_rule_false_alarms(results, company):
    """Notebook 07's state-rule flagged-hours share on untouched test hours with all forecasting features."""
    saved = pd.read_csv(R07 / 'test_detection_summary.csv').set_index(['Company', 'Method'])
    hours = results[company]['step3']['hours']
    pct = hours.loc[hours['forecast_complete'], 'rule_flagged'].mean() * 100
    assert close(pct, saved.loc[(company, 'State rule'), 'Flagged hours (%)'])


def test_machine_6_inconsistent_records(results):
    """Notebook 08: 745 kWh of Company A's flagged test excess is in machine-months with inconsistent records."""
    checked = results['A']['step4']['checked']
    assert round(checked['inconsistent_excess_kwh'].sum()) == 745
    months = results['A']['step1']['inconsistent_months']
    assert set(months.get_level_values('asset')) == {6}


# ---------------------------------------------------------------- forecast screen

@pytest.mark.parametrize('company', COMPANIES)
def test_forecast_metrics(company):
    saved = pd.read_csv(ROOT / 'results' / STUDY[company]['forecast_dir'] / 'test_metrics.csv')
    saved = saved.set_index(['Model', 'Feature set'])
    ours = metrics(load_saved_predictions(company))
    assert close(ours.loc['XGBoost forecast', 'MAE (kWh)'], saved.loc[('XGBoost', 'Full'), 'MAE'])
    assert close(ours.loc['Persistence', 'MAE (kWh)'], saved.loc[('Persistence', '-'), 'MAE'])
    assert close(ours.loc['XGBoost forecast', 'RMSE (kWh)'], saved.loc[('XGBoost', 'Full'), 'RMSE'])
