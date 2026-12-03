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
    table = html_tables(at)[0]
    kwh = table['Above best level (kWh)'].map(number)
    assert (abs(table['Above best level (R)'].map(number) - kwh * 2.5) <= 0.5 + 0.0005 * kwh * 2.5).all()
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
    hours_b = pd.read_parquet(ROOT / 'results' / '08_decision_support' / 'test_hours_with_flags.parquet')
    hours_b = hours_b[hours_b['Company'] == 'B']

    expected = {
        f"{b['Flagged hours (%)']:.2f}%": 'Company B test hours flagged',
        f"{example_a:.2f}%": 'Company A example hours flagged',
        f"{hours_b['flagged'].mean() * 100:.2f}%": 'Company B share flagged over all test hours (Step 4)',
        f"{len(hours_b):,} test hours": 'Company B number of test hours',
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
    assert expected.keys() >= {'2.81%', '2.48%', '5,118 test hours', '2.58%'}
    # Reported from the online app by the author (2 December 2026); not computable here (DESIGN_DECISIONS G5)
    for online in ('2.72%', '50 events', '283 kWh'):
        assert online in text, online


# ---------------------------------------------------------------- presentation (walkthrough fixes, 2 and 3 December 2026)

import io        # noqa: E402
import json      # noqa: E402


def html_tables(at):
    """The HTML tables on a page, as DataFrames (cells as shown)."""
    return [pd.read_html(io.StringIO(m.value), keep_default_na=False)[0].astype(str)
            for m in at.markdown if 'class="sme"' in m.value]


def html_sources(at):
    return [m.value for m in at.markdown if 'class="sme"' in m.value]


def chart_specs(at):
    return [json.loads(c.proto.spec) for c in at.get('arrow_vega_lite_chart')]


def number(text):
    return float(str(text).replace(',', ''))


def test_tables_show_up_to_20_rows_then_scroll():
    from views.display import table_html
    assert '<div class="sme-wrap sme-scroll">' not in table_html(pd.DataFrame({'a': range(20)}))
    assert '<div class="sme-wrap sme-scroll">' in table_html(pd.DataFrame({'a': range(21)}))


def test_table_cells_never_break_words():
    from views.display import CSS, table_html
    assert 'word-break: normal' in CSS and 'overflow-wrap: normal' in CSS and 'hyphens: none' in CSS
    html = table_html(pd.DataFrame({'Month': ['2022-06'], 'State': ['Automatic production'], 'kWh': [1234.5]}), {'kWh': 1})
    assert '<td class="nw">2022-06</td>' in html                        # no space: kept on one line
    assert '<td class="num">1,234.5</td>' in html                        # numbers never wrap
    assert 'width: auto; max-width: 100%' in CSS                         # narrow columns, never wider than the page


def test_empty_cells_show_a_dash():
    from views.display import table_html
    html = table_html(pd.DataFrame({'a': [None, float('nan'), '-', ''], 'b': [1.0, None, 2.0, 3.0]}), {'b': 0})
    assert html.count('>–<') == 5 and 'None' not in html and 'nan' not in html


def test_priority_table_short_headers_whole_events_and_own_line_checks(study_b):
    at = page('step5_page', {'study_B': study_b, 'analysis_source': 'B'})
    source = html_sources(at)[0]
    table = html_tables(at)[0]
    assert list(table.columns) == ['#', 'Machine', 'Candidate excess (kWh)', 'Events', 'Main state', 'Recurring pattern',
                                   'Idle above best level (kWh)']
    rows = table[table['#'].str.fullmatch(r'\d+')]
    assert rows['Events'].str.fullmatch(r'\d+').all()                    # whole numbers
    assert source.count('Suggested first check:') == len(rows)           # one line under each machine
    assert 'Other machines' in set(rows['Machine'])
    assert '•' not in source and 'None' not in source


def test_recurring_patterns_table_columns():
    from sme_energy.builtin import load_study_results
    at = page('step5_page', {'study_A': load_study_results('A'), 'analysis_source': 'A'})
    recurring = html_tables(at)[1]
    assert list(recurring.columns) == ['Machine', 'Start', 'Days', 'Candidate excess (kWh)', 'Typical hours', 'Main state',
                                       'Weekdays']


def test_heatmap_is_a_chart_labelled_machine(study_b):
    at = page('step5_page', {'study_B': study_b, 'analysis_source': 'B'})
    spec = chart_specs(at)[-1]
    assert spec['mark']['type'] == 'rect' and spec['encoding']['y']['field'] == 'Machine'
    assert 'machine_label' not in json.dumps(spec)


def test_charts_cannot_zoom(study_b):
    for name in ('step2_page', 'step4_page', 'step5_page', 'forecast_page'):
        at = page(name, {'study_B': study_b, 'analysis_source': 'B'})
        for spec in chart_specs(at):
            assert 'params' not in json.dumps(spec)                      # no scale binding = no wheel zoom or pan


def test_step4_chart_breaks_at_gaps_marks_flags_and_uses_distinct_colours(study_b):
    from views.display import COLORS, segments
    times = pd.to_datetime(['2022-09-05 08:00', '2022-09-05 09:00', '2022-09-05 16:00', '2022-09-06 08:00'])
    assert list(segments(times)) == [1, 1, 2, 3]                         # a new line after every missing hour
    at = page('step4_page', {'study_B': study_b, 'analysis_source': 'B'})
    spec = json.dumps(chart_specs(at)[0])
    assert '"segment"' in spec and '"circle"' in spec and 'Flagged hour' in spec
    assert COLORS['blue'] in spec and COLORS['orange'] in spec and COLORS['red'] in spec


def test_events_table_columns(study_b):
    at = page('step4_page', {'study_B': study_b, 'analysis_source': 'B'})
    events = html_tables(at)[1]
    assert list(events.columns) == ['Machine', 'Start', 'Hours', 'Expected (kWh)', 'Excess (kWh)', 'State', 'Explanation']


def test_coverage_is_a_grid_without_none(study_b):
    at = page('step1_page', {'study_B': study_b, 'analysis_source': 'B'})
    spec = chart_specs(at)[0]
    assert spec['mark']['type'] == 'rect' and spec['encoding']['color']['field'] == 'Coverage (%)'
    assert all('None' not in s for s in html_sources(at))


def test_step2_bars_in_order_of_energy_above_best_level(study_b):
    at = page('step2_page', {'study_B': study_b, 'analysis_source': 'B'})
    spec = chart_specs(at)[0]
    table = html_tables(at)[0]
    assert spec['encoding']['y']['sort'] == list(table['Machine'])
    assert spec['encoding']['color']['scale']['domain'] == ['Mean idle power', 'Best level']   # short legend labels


def test_forecast_chart_opens_on_machine_with_most_energy():
    from sme_energy.forecast import load_saved_predictions
    at = AppTest.from_function(run_page, args=(str(APP), 'forecast_page'), default_timeout=120)
    at.session_state['analysis_source'] = 'A'
    at.run()
    predictions = load_saved_predictions('A')
    assert at.selectbox[0].value == predictions.groupby('asset')['energy_kwh'].sum().idxmax()
    assert '"segment"' in json.dumps(chart_specs(at)[0])


def test_chart_opens_on_most_candidate_excess(study_b, upload_a):
    from views.analysis import default_chart_choice
    for source, session, checked in [('B', {'study_B': study_b, 'analysis_source': 'B'}, study_b['step4']['checked']),
                                     ('upload', {**upload_a, 'analysis_source': 'upload'},
                                      upload_a['upload_results']['step4']['checked'])]:
        machine, week = default_chart_choice(checked)
        weekly = checked.assign(week=checked['hour_local'].dt.tz_localize(None).dt.to_period('W')).groupby(
            ['asset', 'week'])['candidate_excess_kwh'].sum()
        assert weekly.max() > 0 and weekly.idxmax()[0] == machine
        at = page('step4_page', session)
        values = [s.value for s in at.selectbox]
        assert machine in values and week in values
        assert not any(c.value.startswith('0 flagged hours') for c in at.caption)


@pytest.mark.parametrize('source', ['B', 'upload'])
def test_forecast_caption_names_machine_once(study_b, upload_a, source):
    """'Machine 3' for the study example, 'Machine 8' for the upload: never 'Machine Machine 8' (3 December 2026)."""
    state = {'study_B': study_b, 'analysis_source': 'B'} if source == 'B' else {**upload_a, 'analysis_source': 'upload'}
    at = page('forecast_page', state)
    line = next(c.value for c in at.caption if 'whole period' in c.value)
    assert line.startswith('Machine ') and 'Machine Machine' not in line, line
