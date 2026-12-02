"""Analysis pages (build task 8): each step page runs on a study example and on an upload; wording; tariff; Limits figures."""
import re
import sys
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1]
ROOT = APP.parent
sys.path.insert(0, str(APP))

from sme_energy.prepare import analysis_frame, prepare_upload          # noqa: E402
from sme_energy.template import UploadSettings, apply_mapping, read_upload, suggest_mapping, validate   # noqa: E402
from sme_energy.upload_steps import run_upload_steps                   # noqa: E402
from views.analysis import HOURS_FLAGGED_NOTE, study_results           # noqa: E402

PAGES = ['step1_page', 'step2_page', 'step3_page', 'step4_page', 'step5_page']
A_SETTINGS = UploadSettings(timezone='Europe/Rome', country='IT')


def run_page(app_dir, name):
    import sys
    sys.path.insert(0, app_dir)
    from views import analysis
    getattr(analysis, name)()


@pytest.fixture(scope='module')
def study_b():
    return study_results('B')


@pytest.fixture(scope='module')
def upload_a():
    """Session-state contents after uploading the Company A example (as the upload page leaves them)."""
    raw = read_upload(APP / 'examples' / 'company_A_example.csv')
    report = validate(raw, A_SETTINGS)
    mapping = suggest_mapping(report.state_labels)
    grid, summary = prepare_upload(apply_mapping(report.data, mapping), report, A_SETTINGS, mapping)
    frame = analysis_frame(grid, A_SETTINGS)
    res = run_upload_steps(grid, frame, summary, A_SETTINGS, mapping, report.steps)
    state = {'upload_report': report, 'upload_settings': A_SETTINGS, 'upload_mapping': mapping, 'upload_grid': grid,
             'upload_summary': summary, 'upload_frame': frame, 'prepared_key': ('test',)}
    state['upload_results'] = {'source': 'upload', 'is_upload': True, **res, 'steps': report.steps, 'summary': summary,
                               'period': 'Checked period (test)', 'warnings': res['step4']['warnings']}
    state['upload_results_key'] = (('test',), repr(report.steps))
    return state


def page(name, session):
    at = AppTest.from_function(run_page, args=(str(APP), name), default_timeout=120)
    for key, value in session.items():
        at.session_state[key] = value
    at.run()
    assert not at.exception, at.exception
    return at


def texts(at):
    return [e.value for kind in ('caption', 'markdown', 'info', 'warning', 'success') for e in getattr(at, kind)]


@pytest.mark.parametrize('name', PAGES)
def test_pages_on_study_example(study_b, name):
    at = page(name, {'study_B': study_b, 'analysis_source': 'B'})
    assert at.title[0].value.startswith('Step')
    assert len(at.get('download_button')) >= 1


@pytest.mark.parametrize('name', PAGES)
def test_pages_on_upload(upload_a, name):
    at = page(name, {**upload_a, 'analysis_source': 'upload'})
    assert at.title[0].value.startswith('Step')


@pytest.mark.parametrize('name', ['step3_page', 'step4_page'])
def test_hours_flagged_wording_and_note_for_uploads(upload_a, name):
    at = page(name, {**upload_a, 'analysis_source': 'upload'})
    assert 'Hours flagged' in [m.label for m in at.metric]
    assert HOURS_FLAGGED_NOTE in texts(at)


def test_metric_values_fit(study_b):
    for name in PAGES:
        at = page(name, {'study_B': study_b, 'analysis_source': 'B', 'tariff': 2.5})
        assert all(len(m.value) <= 10 for m in at.metric), [m.value for m in at.metric]


def test_no_false_alarm_wording_in_pages():
    source = (APP / 'views' / 'analysis.py').read_text(encoding='utf-8').lower()
    assert 'false alarm' not in source and 'false-alarm' not in source


def test_tariff_adds_rand_columns(study_b):
    at = page('step2_page', {'study_B': study_b, 'analysis_source': 'B', 'tariff': 2.5})
    table = at.dataframe[0].value
    assert 'Above best level (R)' in table.columns
    assert (abs(table['Above best level (R)'] - table['Above best level (kWh)'] * 2.5) < 0.05).all()
    assert any(c.value.startswith('R ') for c in at.caption)      # rand on a line under the boxes
    assert all(len(m.value) <= 10 for m in at.metric)              # box values short enough not to be cut off


def test_step_not_run_message():
    raw = read_upload(APP / 'examples' / 'company_B_example.csv')[['timestamp', 'machine', 'power_kw']]
    settings = UploadSettings(timezone='Europe/Rome', working_pattern='shifts', shift_start_hour=8, shift_end_hour=17)
    report = validate(raw, settings)
    grid, summary = prepare_upload(apply_mapping(report.data, {}), report, settings, {})
    state = {'upload_report': report, 'upload_settings': settings, 'upload_mapping': {}, 'upload_grid': grid,
             'upload_summary': summary, 'upload_frame': analysis_frame(grid, settings), 'prepared_key': ('energy only',),
             'analysis_source': 'upload'}
    at = page('step4_page', state)
    assert at.info and "Add 'state'" in at.info[0].value


# ---------------------------------------------------------------- Limits page figures

def limits_text():
    return (APP / 'content' / 'limits.md').read_text(encoding='utf-8')


def test_limits_page_shows_text():
    at = AppTest.from_function(run_page, args=(str(APP), 'limits_page'), default_timeout=60)
    at.run()
    assert not at.exception and at.markdown[0].value.strip() == limits_text().strip()


def test_limits_figures_match_saved_results(upload_a):
    text = limits_text()
    summary = pd.read_csv(ROOT / 'results' / '07_detection' / 'test_detection_summary.csv').set_index(['Company', 'Method'])
    b, a = summary.loc[('B', 'XGBoost, with context')], summary.loc[('A', 'XGBoost, with context')]
    combos = pd.read_csv(ROOT / 'results' / '07_detection' / 'test_detection_by_combination.csv')
    main = combos[combos['Method'] == 'XGBoost, with context']
    sustained_b = main[(main['Company'] == 'B') & (main['Duration'] >= 3)][['Events', 'Detected']].sum()
    one_hour_b = main[(main['Company'] == 'B') & (main['Duration'] == 1)][['Events', 'Detected']].sum()
    events = pd.read_csv(ROOT / 'results' / '07_detection' / 'test_events_main_detector.csv')
    not_checkable_a = (events[events['Company'] == 'A']['Group'] == 'Not checkable').mean() * 100
    example_a = upload_a['upload_results']['step4']['checked']['flagged'].mean() * 100

    expected = {
        f"{b['Flagged hours (%)']:.2f}%": 'Company B test hours flagged',
        f"{example_a:.2f}%": 'Company A example hours flagged',
        f"{b['Event recall (%)']:.1f}%": 'Company B event recall',
        f"{int(sustained_b['Detected'] / sustained_b['Events'] * 1000) / 10:.1f}%": 'Company B sustained recall (as printed in 07)',
        f"{b['Energy recovered (%)']:.1f}%": 'Company B energy recovered',
        f"{a['Event recall (%)']:.1f}%": 'Company A event recall',
        f"{a['Energy recovered (%)']:.1f}%": 'Company A energy recovered',
        f"{one_hour_b['Detected'] / one_hour_b['Events'] * 100:.1f}%": 'Company B 1-hour recall',
        f"{not_checkable_a:.0f}%": 'Company A not checkable',
    }
    for figure, meaning in expected.items():
        assert figure in text, f"{meaning}: {figure} not on the Limits page"
    assert expected.keys() >= {'2.81%', '2.58%'}
    # Reported from the online app by the author (2 December 2026); not computable here (DESIGN_DECISIONS G5)
    for online in ('2.72%', '50 events', '283 kWh'):
        assert online in text, online


# ---------------------------------------------------------------- presentation (walkthrough fixes, 2 December 2026)

def test_tables_show_up_to_20_rows():
    from views.analysis import table_height
    assert table_height(5) < table_height(20) == table_height(50)        # longer tables scroll inside
    assert table_height(20) >= 38 + 20 * 35


def test_priority_table_fits_and_wraps(study_b):
    at = page('step5_page', {'study_B': study_b, 'analysis_source': 'B'})
    table = at.table[0].value
    assert 'Suggested first check' in table.columns and 'Machine' in table.columns
    assert len(table.columns) <= 8                                       # key columns only; all in the download
    assert 'Other machines' in set(table['Machine'])


def test_heatmap_labelled_machine(study_b):
    at = page('step5_page', {'study_B': study_b, 'analysis_source': 'B'})
    heatmap = at.dataframe[-1].value
    assert heatmap.columns[0] == 'Machine' and 'machine_label' not in heatmap.columns


@pytest.mark.parametrize('source', ['B', 'upload'])
def test_chart_opens_on_most_candidate_excess(study_b, upload_a, source):
    from views.analysis import default_chart_choice
    session = {'study_B': study_b, 'analysis_source': 'B'} if source == 'B' else {**upload_a, 'analysis_source': 'upload'}
    checked = (study_b if source == 'B' else upload_a['upload_results'])['step4']['checked']
    machine, week = default_chart_choice(checked)
    weekly = checked.assign(week=checked['hour_local'].dt.tz_localize(None).dt.to_period('W')).groupby(
        ['asset', 'week'])['candidate_excess_kwh'].sum()
    assert weekly.max() > 0 and weekly.idxmax()[0] == machine
    at = page('step4_page', session)
    values = [s.value for s in at.selectbox]
    assert machine in values and week in values
    assert not any('0 flagged hours' in c.value for c in at.caption)
