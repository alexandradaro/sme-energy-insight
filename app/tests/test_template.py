"""Template, validation and state mapping (build task 4)."""
import io
import sys
from pathlib import Path

import pandas as pd
import pytest

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from sme_energy.template import (UploadSettings, apply_mapping, blank_template, read_upload,   # noqa: E402
                                 suggest_mapping, validate)

ROME = UploadSettings(timezone='Europe/Rome')


@pytest.fixture(scope='module')
def example_a():
    return read_upload(APP / 'examples' / 'company_A_example.csv')


@pytest.fixture(scope='module')
def example_b():
    return read_upload(APP / 'examples' / 'company_B_example.csv')


def cut(frame, start, end):
    t = pd.to_datetime(frame['timestamp'], utc=True)
    return frame[(t >= pd.Timestamp(start, tz='UTC')) & (t < pd.Timestamp(end, tz='UTC'))]


# ---------------------------------------------------------------- examples

def test_example_a_all_steps(example_a):
    report = validate(example_a, ROME)
    assert report.ok, report.errors
    assert report.interval_minutes == 15 and len(report.machines) == 9
    assert report.months >= 6
    assert all(report.steps[s][0] for s in (1, 2, 3, 4, 5, 'forecast'))
    assert not report.steps[4][1].startswith('Warning')          # 6 months or more: no length warning
    assert report.state_labels == ['Alarm', 'Automatic production', 'Manual production']


def test_example_b_length_warning(example_b):
    report = validate(example_b, ROME)
    assert report.ok, report.errors
    assert 4 <= report.months < 6
    assert report.steps[4][0] and report.steps[4][1].startswith('Warning')
    assert report.present['stop_reason'] and not report.present['items']


def test_timestamps_keep_local_time(example_b):
    report = validate(example_b.head(50), ROME)
    first = report.data.sort_values('timestamp')['timestamp'].iloc[0]
    assert str(first.tz) == 'Europe/Rome'


# ---------------------------------------------------------------- data-length rules

def test_under_two_months_only_step_1(example_b):
    report = validate(cut(example_b, '2022-06-01', '2022-07-15'), ROME)
    assert report.steps[1][0]
    assert not any(report.steps[s][0] for s in (2, 3, 4, 5, 'forecast'))


def test_two_to_four_months_no_step_4(example_b):
    report = validate(cut(example_b, '2022-06-01', '2022-09-01'), ROME)
    assert report.steps[2][0] and report.steps[3][0] and not report.steps[4][0]
    assert report.steps[5][0] and 'steps 2 and 3 only' in report.steps[5][1]


def test_no_state_column(example_a):
    report = validate(example_a.drop(columns=['state']), ROME)
    assert report.steps[2][0]                                   # counts still give non-production hours
    assert not report.steps[3][0] and not report.steps[4][0]
    assert "Add 'state'" in report.steps[3][1]


def test_no_state_no_counts(example_b):
    report = validate(example_b.drop(columns=['state']), ROME)
    assert not any(report.steps[s][0] for s in (2, 3, 4, 5))
    assert "Add 'items' or 'state'" in report.steps[2][1]


# ---------------------------------------------------------------- validation errors

def test_missing_required_columns():
    report = validate(pd.DataFrame({'timestamp': ['2022-01-01 00:00'], 'state': ['On']}), ROME)
    assert not report.ok
    assert any("'machine'" in e for e in report.errors)
    assert any('energy_kwh' in e for e in report.errors)


def test_interval_too_long():
    frame = pd.DataFrame({'timestamp': pd.date_range('2022-01-01', periods=48, freq='h').astype(str),
                          'machine': 'M1', 'energy_kwh': 1.0})
    report = validate(frame, ROME)
    assert not report.ok and '60 minutes' in report.errors[0]


def test_power_converted_to_energy():
    frame = pd.DataFrame({'timestamp': pd.date_range('2022-01-01', periods=8, freq='15min').astype(str),
                          'machine': 'M1', 'power_kw': 4.0})
    report = validate(frame, ROME)
    assert report.ok and (report.data['energy_kwh'] == 1.0).all()


def test_bad_values_become_missing_with_warning():
    frame = pd.DataFrame({'timestamp': pd.date_range('2022-01-01', periods=6, freq='5min').astype(str),
                          'machine': 'M1', 'energy_kwh': ['1', '2', 'x', '-1', '3', '4']})
    report = validate(frame, ROME)
    assert report.ok
    assert report.data['energy_kwh'].isna().sum() == 2
    assert any('not numbers' in w for w in report.warnings) and any('negative' in w for w in report.warnings)


def test_blank_template_reads_back():
    text = blank_template().to_csv(index=False)
    report = validate(read_upload(io.StringIO(text)), ROME)
    assert report.ok


# ---------------------------------------------------------------- state mapping

def test_suggested_mapping_for_study_labels():
    a = suggest_mapping(['Manual production', 'Automatic production', 'Alarm'])
    assert a == {'Manual production': 'production', 'Automatic production': 'production', 'Alarm': 'stop'}
    b = suggest_mapping(['Production', 'MachineOn', 'Standby', 'Loading', 'Tooling', 'Alarm'])
    assert b == {'Production': 'production', 'MachineOn': 'idle', 'Standby': 'idle',
                 'Loading': 'production_related', 'Tooling': 'production_related', 'Alarm': 'stop'}


def test_non_production_uses_counts_when_present(example_a, example_b):
    a = validate(example_a.head(2000), ROME)
    mapped = apply_mapping(a.data, suggest_mapping(a.state_labels))
    assert (mapped['is_non_production'] == (mapped['items'].fillna(0) == 0)).all()       # Company A's definition

    b = validate(example_b.head(2000), ROME)
    mapped = apply_mapping(b.data, suggest_mapping(b.state_labels))
    expected = mapped['state'].isin(['Standby', 'MachineOn', 'Alarm'])                    # Company B's definition
    assert (mapped['is_non_production'] == expected).all()


# ---------------------------------------------------------------- public holidays

def test_country_holidays_plus_typed_dates():
    from datetime import date
    from sme_energy.template import holiday_dates
    settings = UploadSettings(country='ZA', public_holidays=[date(2022, 7, 4)])
    days = holiday_dates(settings, '2022-06-01', '2022-08-31')
    assert date(2022, 6, 16) in days          # Youth Day (South Africa)
    assert date(2022, 8, 9) in days           # National Women's Day
    assert date(2022, 7, 4) in days           # typed plant-specific day
    assert all(date(2022, 6, 1) <= d <= date(2022, 8, 31) for d in days)
    assert holiday_dates(UploadSettings(country=None), '2022-01-01', '2022-12-31') == []


def test_country_names():
    from sme_energy.template import country_options
    countries = country_options()
    assert countries['ZA'] == 'South Africa' and countries['IT'] == 'Italy'
