"""Preparing uploads (build task 5): split by date, hourly aggregation, calendar, shutdowns, suspect values."""
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from sme_energy.prepare import analysis_frame, prepare_upload, split_months      # noqa: E402
from sme_energy.template import UploadSettings, apply_mapping, read_upload, suggest_mapping, validate   # noqa: E402

SETTINGS = {
    'A': UploadSettings(timezone='Europe/Rome', country='IT'),
    'B': UploadSettings(timezone='Europe/Rome', country='IT', working_pattern='shifts', shift_start_hour=8, shift_end_hour=17),
}


def prepare(raw, settings):
    report = validate(raw, settings)
    mapping = suggest_mapping(report.state_labels)
    return prepare_upload(apply_mapping(report.data, mapping), report, settings, mapping)


@pytest.fixture(scope='module')
def prepared():
    return {c: prepare(read_upload(APP / 'examples' / f'company_{c}_example.csv'), SETTINGS[c]) for c in 'AB'}


# ---------------------------------------------------------------- split rule (plan, Section 4)

@pytest.mark.parametrize('n, check, start, folds', [(4, 1, 1, 2), (6, 2, 1, 3), (9, 3, 2, 4), (12, 3, 3, 6)])
def test_split_rule_matches_plan_table(n, check, start, folds):
    months = list(pd.period_range('2022-01', periods=n, freq='M'))
    split = split_months(months)
    assert (len(split['check']), len(split['start']), len(split['folds'])) == (check, start, folds)
    assert split['start'] + split['folds'] + split['check'] == months


# ---------------------------------------------------------------- against notebook 04

@pytest.mark.parametrize('company', ['A', 'B'])
def test_hourly_energy_close_to_notebook_04(prepared, company):
    grid, _ = prepared[company]
    study = pd.read_parquet(APP.parent / 'prepared' / f'company_{company}_hourly.parquet')
    study = study[study['energy_kwh'].notna()][['asset', 'hour_utc', 'energy_kwh']]
    ours = grid[grid['energy_kwh'].notna()].copy()
    ours['asset_number'] = ours['asset'].str.replace('Machine ', '').astype(int)
    in_period = study[(study['hour_utc'] >= ours['hour_utc'].min()) & (study['hour_utc'] <= ours['hour_utc'].max())]
    joined = ours.merge(in_period, left_on=['asset_number', 'hour_utc'], right_on=['asset', 'hour_utc'])
    assert len(joined) == len(in_period)              # every study hour in the period is also valid here
    relative_error = (joined['energy_kwh_x'] - joined['energy_kwh_y']).abs().sum() / joined['energy_kwh_y'].sum()
    assert relative_error < 0.005                      # within 0.5% (15-minute example files vs raw records)


def test_shutdowns_inferred(prepared):
    assert prepared['B'][1]['shutdowns'] == [(date(2022, 8, 6), date(2022, 8, 21))]       # notebook 04 exactly
    (start, end), = prepared['A'][1]['shutdowns']
    assert start == date(2022, 8, 5) and date(2022, 8, 22) <= end <= date(2022, 8, 23)    # notebook 04: 5 to 22 Aug


def test_typed_shutdowns_replace_inference():
    raw = read_upload(APP / 'examples' / 'company_B_example.csv')
    settings = UploadSettings(**{**SETTINGS['B'].__dict__, 'planned_shutdowns': [(date(2022, 8, 8), date(2022, 8, 12))]})
    _, summary = prepare(raw, settings)
    assert summary['shutdowns'] == [(date(2022, 8, 8), date(2022, 8, 12))] and not summary['shutdowns_inferred']


def test_split_and_calendar(prepared):
    grid, summary = prepared['B']
    assert summary['check_months'] == ['2022-10', '2022-11'] and summary['start_months'] == ['2022-06']
    frame = analysis_frame(grid, SETTINGS['B'])
    assert (frame['is_working_day'] == 1).all()                           # shift plants: working days only
    assert frame['hour_of_day'].between(8, 16).all()
    assert set(frame['split']) == {'start', 'fold', 'check'}
    assert not frame.loc[frame['is_checked'], 'is_learning'].any()


def test_non_production_definitions(prepared):
    frame_a = analysis_frame(*[prepared['A'][0], SETTINGS['A']])
    assert (frame_a['is_non_production'] == (frame_a['items_per_min'] == 0)).all()       # Company A: no items
    frame_b = analysis_frame(prepared['B'][0], SETTINGS['B'])
    expected = frame_b['state'].isin(['Standby', 'MachineOn', 'Alarm'])
    assert (frame_b['is_non_production'] == expected).all()                               # Company B: idle states


def test_coverage_rule_and_no_zero_filling():
    times = pd.date_range('2022-01-03 00:00', periods=24 * 60 * 2, freq='5min', tz='Africa/Johannesburg')
    raw = pd.DataFrame({'timestamp': times.astype(str), 'machine': 'M1', 'power_kw': 2.0})
    hour = (times >= pd.Timestamp('2022-01-03 10:00', tz='Africa/Johannesburg')) & (times < pd.Timestamp('2022-01-03 11:00', tz='Africa/Johannesburg'))
    raw = raw[~(hour & (np.arange(len(times)) % 12 < 4))]          # 8 of 12 records in 10:00 -> below 75%
    grid, _ = prepare(raw, UploadSettings())
    ten = grid[grid['hour_local'] == pd.Timestamp('2022-01-03 10:00', tz='Africa/Johannesburg')]
    assert ten['energy_kwh'].isna().all() and ten['records'].iloc[0] == 8
    assert (grid['energy_kwh'].dropna() == 2.0).all()


def test_impossible_readings_removed_and_listed():
    raw = read_upload(APP / 'examples' / 'company_B_example.csv')
    raw.loc[raw.index[-1], 'power_kw'] = 1e6
    grid, summary = prepare(raw, SETTINGS['B'])
    assert len(summary['excluded']) == 1 and summary['excluded']['power_kw'].iloc[0] == 1e6
    assert grid['energy_kwh'].max() < 1e4                            # removed before the hourly mean


def test_typed_maximum_power_used_instead_of_rule():
    raw = read_upload(APP / 'examples' / 'company_B_example.csv')
    settings = UploadSettings(**{**SETTINGS['B'].__dict__, 'max_power_kw': {'Machine 4': 100.0}})
    _, summary = prepare(raw, settings)
    excluded = summary['excluded']
    assert len(excluded) > 0 and set(excluded['machine']) == {'Machine 4'}
    assert (excluded['power_kw'] > 100).all() and (excluded['rule'] == 'Above the maximum power entered').all()


def test_suspect_values_flagged_and_kept():
    raw = read_upload(APP / 'examples' / 'company_B_example.csv')
    _, summary = prepare(raw, SETTINGS['B'])
    machine = raw.loc[raw.index[-1], 'machine']
    raw.loc[raw.index[-1], 'power_kw'] = summary['suspect_threshold_kw'][machine] * 2     # suspect, not impossible
    grid, summary = prepare(raw, SETTINGS['B'])
    assert summary['excluded'].empty
    assert grid['suspect_records'].sum() >= 1


def test_examples_have_no_impossible_readings(prepared):
    assert prepared['A'][1]['excluded'].empty and prepared['B'][1]['excluded'].empty


# ---------------------------------------------------------------- checked period starts on a date

def test_checked_period_from_date():
    raw = read_upload(APP / 'examples' / 'company_B_example.csv')
    settings = UploadSettings(**{**SETTINGS['B'].__dict__, 'check_start': date(2022, 9, 15)})
    grid, summary = prepare(raw, settings)
    assert summary['check_start'] == date(2022, 9, 15) and summary['check_start_message'] is None
    frame = analysis_frame(grid, settings)
    assert (frame.loc[frame['is_checked'], 'hour_local'].dt.date >= date(2022, 9, 15)).all()
    assert (frame.loc[frame['is_learning'], 'hour_local'].dt.date < date(2022, 9, 15)).all()
    assert summary['start_months'] == ['2022-06'] and summary['fold_months'] == ['2022-07', '2022-08', '2022-09']
    assert summary['fold_windows'][-1] == ('2022-09-01', '2022-09-15')


def test_checked_period_date_needs_three_months_before():
    raw = read_upload(APP / 'examples' / 'company_B_example.csv')
    settings = UploadSettings(**{**SETTINGS['B'].__dict__, 'check_start': date(2022, 8, 1)})
    report = validate(raw, settings)
    grid, summary = prepare(raw, settings)
    assert summary['check_start'] is None and 'at least 3' in summary['check_start_message']
    assert summary['check_months'] == ['2022-10', '2022-11']                                # standard split used
    assert report.steps[4][0]                                                              # 5.5 months in total


def test_date_lets_step_4_run_on_short_upload():
    raw = read_upload(APP / 'examples' / 'company_B_example.csv')
    t = pd.to_datetime(raw['timestamp'], utc=True)
    short = raw[t < pd.Timestamp('2022-09-20', tz='UTC')]                                  # about 3.6 months
    plain = validate(short, SETTINGS['B'])
    dated = validate(short, UploadSettings(**{**SETTINGS['B'].__dict__, 'check_start': date(2022, 9, 5)}))
    assert not plain.steps[4][0] and dated.steps[4][0] and dated.steps['forecast'][0]


def test_energy_only_upload():
    raw = read_upload(APP / 'examples' / 'company_A_example.csv')[['timestamp', 'machine', 'power_kw']]
    grid, summary = prepare(raw, SETTINGS['A'])
    assert summary['valid_hours'] > 0 and summary['state_columns'] == []
    assert not grid['is_non_production'].any()


def test_example_products_on_labelled_machines(prepared):
    """Company A example: products on main-file Machines 2, 3 and 5 (subset IDs 0, 1, 2 mapped as in notebook 03),
    on the same machine-hours as notebook 04."""
    grid, _ = prepared['A']
    ours = grid[grid['product'].notna() & grid['energy_kwh'].notna()]
    assert set(ours['asset']) == {'Machine 2', 'Machine 3', 'Machine 5'}
    study = pd.read_parquet(APP.parent / 'prepared' / 'company_A_hourly.parquet')
    study = study[study['product'].notna() & study['energy_kwh'].notna()]
    ours_keys = set(zip(ours['asset'].str.replace('Machine ', '').astype(int), ours['hour_utc']))
    study_keys = set(zip(study['asset'], study['hour_utc']))
    assert len(study_keys - ours_keys) <= 0.02 * len(study_keys)


def test_inferred_shutdowns_ignore_first_and_last_week():
    """A low-activity run touching the first or last 7 days of the data is not taken as a shutdown."""
    from sme_energy.prepare import infer_shutdowns
    days = pd.date_range('2022-01-03', '2022-03-27', freq='D')            # Monday 3 Jan to Sunday 27 Mar
    grid = pd.DataFrame({'date_local': days, 'energy_kwh': 1.0, 'productive': True})
    low = lambda a, b: (grid['date_local'] >= a) & (grid['date_local'] <= b)
    grid.loc[low('2022-01-03', '2022-01-07') | low('2022-02-07', '2022-02-11') | low('2022-03-21', '2022-03-25'),
             'productive'] = False
    shutdowns = infer_shutdowns(grid, UploadSettings(), [])
    assert shutdowns == [(date(2022, 2, 5), date(2022, 2, 13))]           # middle run only, with its weekends
