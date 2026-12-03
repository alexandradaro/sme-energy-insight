"""Forecast (build task 9): saved study predictions, upload forecasting with fixed settings, and the Forecast page."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1]
ROOT = APP.parent
sys.path.insert(0, str(APP))

from sme_energy.forecast import (FORECAST_TARGET_FORM, FORECAST_XGB, forecast_features, metrics,   # noqa: E402
                                 run_upload_forecast)
from sme_energy.prepare import analysis_frame, prepare_upload                                          # noqa: E402
from sme_energy.template import UploadSettings, apply_mapping, read_upload, suggest_mapping, validate  # noqa: E402

SETTINGS = {
    'A': UploadSettings(timezone='Europe/Rome', country='IT'),
    'B': UploadSettings(timezone='Europe/Rome', country='IT', working_pattern='shifts', shift_start_hour=8, shift_end_hour=17),
}


def prepared(company, raw=None, settings=None):
    settings = settings or SETTINGS[company]
    raw = read_upload(APP / 'examples' / f'company_{company}_example.csv') if raw is None else raw
    report = validate(raw, settings)
    mapping = suggest_mapping(report.state_labels)
    grid, summary = prepare_upload(apply_mapping(report.data, mapping), report, settings, mapping)
    return report, mapping, grid, summary, settings


@pytest.fixture(scope='module')
def forecasts():
    out = {}
    for company in 'AB':
        report, mapping, grid, summary, settings = prepared(company)
        out[company] = (run_upload_forecast(grid, settings, summary), report, mapping, grid, summary, settings)
    return out


def test_fixed_settings_are_notebooks_05_and_06_choice():
    for folder in ('05_company_A', '06_company_B'):
        chosen = json.load(open(ROOT / 'results' / folder / 'selected_configurations.json'))['best_configurations']['XGBoost | Full']
        assert chosen == {'target_form': FORECAST_TARGET_FORM, **FORECAST_XGB}


@pytest.mark.parametrize('company, settings, columns', [
    ('A', UploadSettings(), {f'energy_lag_{l}h': f'energy_lag_{l}h' for l in (1, 2, 3, 24, 168)}
     | {'energy_roll_mean_24h': 'energy_roll_mean_24h'}),
    ('B', UploadSettings(working_pattern='shifts', shift_start_hour=8, shift_end_hour=17),
     {'energy_prev_window_hour': 'energy_prev_window_hour',
      'energy_same_hour_prev_working_day': 'energy_same_hour_prev_working_day',
      'energy_prev_window_mean': 'energy_prev_9_window_hours_mean', 'energy_last_observed': 'energy_last_observed',
      'hours_since_last_observed': 'hours_since_last_observed', 'is_first_window_hour': 'is_first_window_hour'}),
])
def test_lag_inputs_equal_notebook_04(company, settings, columns):
    """The upload code rebuilds notebook 04's energy-lag inputs exactly from notebook 04's own hourly data."""
    grid = pd.read_parquet(ROOT / 'prepared' / f'company_{company}_hourly.parquet').sort_values(['asset', 'hour_utc'])
    grid = grid.reset_index(drop=True)
    ours, _, _ = forecast_features(grid.drop(columns=list(columns.values())), settings, [])
    for new, old in columns.items():
        assert np.allclose(ours[new].to_numpy(float), grid[old].to_numpy(float), equal_nan=True), new


def test_upload_forecast_trains_on_learning_and_tests_on_checked(forecasts):
    for company in 'AB':
        result, report, mapping, grid, summary, settings = forecasts[company]
        predictions = result['predictions']
        checked_hours = set(grid.loc[grid['is_checked'], 'hour_utc'])
        assert set(predictions['hour_utc']) <= checked_hours
        features = set(result['features'])
        assert not features & {'energy_kwh', 'mean_power_kw', 'records', 'coverage', 'items_per_min', 'cycle_time_mean'}
        assert not any(f.endswith('_share') for f in features)               # same-hour states: lagged versions only
        assert result['learning_rows'] > result['checked_rows'] > 0


def test_upload_forecast_beats_persistence_on_examples(forecasts):
    for company in 'AB':
        table = metrics(forecasts[company][0]['predictions'])
        assert table.loc['XGBoost forecast', 'MAE (kWh)'] < table.loc['Persistence', 'MAE (kWh)']


def test_persistence_definitions(forecasts):
    assert forecasts['A'][0]['persistence'] == 'energy_lag_1h'         # Company A (24/7)
    assert forecasts['B'][0]['persistence'] == 'energy_last_observed'  # Company B (shifts)


# ---------------------------------------------------------------- page

def run_page(app_dir):
    import sys
    sys.path.insert(0, app_dir)
    from views import analysis
    analysis.forecast_page()


@pytest.mark.parametrize('company', ['A', 'B'])
def test_forecast_page_study_matches_saved_metrics(company):
    at = AppTest.from_function(run_page, args=(str(APP),), default_timeout=120)
    at.session_state['analysis_source'] = company
    at.run()
    assert not at.exception, at.exception
    saved = pd.read_csv(ROOT / 'results' / ('05_company_A' if company == 'A' else '06_company_B') / 'test_metrics.csv')
    saved = saved.set_index(['Model', 'Feature set'])
    import io
    html = next(m.value for m in at.markdown if 'class="sme"' in m.value)
    shown = pd.read_html(io.StringIO(html))[0].set_index('Method')
    assert np.isclose(shown.loc['XGBoost forecast', 'MAE (kWh)'], round(saved.loc[('XGBoost', 'Full'), 'MAE'], 3))
    assert np.isclose(shown.loc['Persistence', 'MAE (kWh)'], round(saved.loc[('Persistence', '-'), 'MAE'], 3))


def test_forecast_page_upload(forecasts):
    result, report, mapping, grid, summary, settings = forecasts['B']
    at = AppTest.from_function(run_page, args=(str(APP),), default_timeout=120)
    state = {'upload_report': report, 'upload_settings': settings, 'upload_mapping': mapping, 'upload_grid': grid,
             'upload_summary': summary, 'upload_frame': analysis_frame(grid, settings), 'prepared_key': ('t',),
             'forecast_upload': result, 'forecast_upload_key': ('t',), 'analysis_source': 'upload'}
    for key, value in state.items():
        at.session_state[key] = value
    at.run()
    assert not at.exception, at.exception
    assert any('fixed forecasting settings' in c.value for c in at.caption)


def test_forecast_needs_four_months():
    raw = read_upload(APP / 'examples' / 'company_B_example.csv')
    raw = raw[pd.to_datetime(raw['timestamp'], utc=True) < pd.Timestamp('2022-09-01', tz='UTC')]
    report, mapping, grid, summary, settings = prepared('B', raw)
    assert not report.steps['forecast'][0]
    at = AppTest.from_function(run_page, args=(str(APP),), default_timeout=60)
    state = {'upload_report': report, 'upload_settings': settings, 'upload_mapping': mapping, 'upload_grid': grid,
             'upload_summary': summary, 'upload_frame': analysis_frame(grid, settings), 'prepared_key': ('short',),
             'analysis_source': 'upload'}
    for key, value in state.items():
        at.session_state[key] = value
    at.run()
    assert not at.exception and at.info and '4 months' in at.info[0].value
