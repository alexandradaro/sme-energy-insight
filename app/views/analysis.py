"""Analysis pages: steps 1 to 5 and Limits (build task 8).

Each page works on one data source, chosen in the sidebar: the Company A or B study example, or the user's upload.
Results are computed once per session and kept in st.session_state (no cross-session cache; see DESIGN_DECISIONS G1).
"""
import time
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

from sme_energy.builtin import load_study_results
from sme_energy.upload_steps import run_upload_steps

CONTENT = Path(__file__).resolve().parents[1] / 'content'
SOURCES = {'A': 'Company A (study example)', 'B': 'Company B (study example)', 'upload': 'Your upload'}
STEP_TITLES = {1: 'Step 1: Data check', 2: 'Step 2: Idle energy', 3: 'Step 3: State rule',
               4: 'Step 4: Context-aware detection', 5: 'Step 5: Priorities'}
UPLOAD_WAIT_MESSAGE = ("Running the analysis on your data. On the online app this usually takes under a minute; "
                       "long files with many machines take longer. The first analysis after the app has been idle or "
                       "restarted can take a few minutes.")
HOURS_FLAGGED_NOTE = ("In the study, the settings were chosen to flag no more than 2% of hours in a period with no "
                      "known excess. A higher share in your data may mean real excess, or that the model fits your "
                      "machines less well.")
STUDY_FLAGGED_NOTE = ("In the study, the settings were chosen to flag no more than 2% of hours in a period with no "
                      "known excess. The Limits page gives the shares flagged in the test periods.")
INCONSISTENT_EXPLANATION = ("Production records inconsistent with machine state: the machine was in a production state "
                            "but recorded no items or cycle time. Two explanations are possible: the counter was not "
                            "recording, or the machine was running in that state without producing. Flags in these "
                            "machine-months are not counted as candidate excess.")


# ---------------------------------------------------------------- data source and results

def upload_ready():
    return all(k in st.session_state for k in ('upload_frame', 'upload_summary', 'upload_report', 'prepared_key'))


def study_results(company):
    """A built-in example: the saved step results (app/builtin/), computed by tools/build_builtin_results.py."""
    return load_study_results(company)


def upload_results():
    s = st.session_state
    report, settings, mapping = s['upload_report'], s['upload_settings'], s.get('upload_mapping', {})
    key = (s['prepared_key'], repr(report.steps))
    if s.get('upload_results_key') != key:
        started = time.time()
        with st.spinner(UPLOAD_WAIT_MESSAGE):
            res = run_upload_steps(s['upload_grid'], s['upload_frame'], s['upload_summary'], settings, mapping, report.steps)
        s['upload_seconds'] = time.time() - started
        checked = res['checked']
        summary = s['upload_summary']
        period = (f"Checked period {checked['hour_local'].min():%d %b %Y} to {checked['hour_local'].max():%d %b %Y}"
                  if len(checked) else "No checked period")
        s['upload_results'] = {'source': 'upload', 'is_upload': True, **res, 'steps': report.steps, 'period': period,
                               'summary': summary, 'warnings': res.get('step4', {}).get('warnings', [])}
        s['upload_results_key'] = key
    return s['upload_results']


def results(source):
    if source == 'upload':
        return upload_results()
    key = f'study_{source}'
    if key not in st.session_state:
        with st.spinner(f"Loading the {SOURCES[source]}"):
            st.session_state[key] = study_results(source)
    return st.session_state[key]


def _keep(widget_key, store_key):
    st.session_state[store_key] = st.session_state[widget_key]


def sidebar():
    """Data source and tariff, kept across pages.

    The choices live in ordinary session values ('analysis_source', 'tariff'), which Streamlit keeps when the user
    changes page; widget values themselves are cleared when a page that does not show the widget runs.
    """
    s = st.session_state
    options = ['A', 'B'] + (['upload'] if upload_ready() else [])
    if s.get('analysis_source') not in options:
        s['analysis_source'] = 'upload' if upload_ready() else 'B'
    s['_source_widget'] = s['analysis_source']
    source = st.sidebar.radio("Data", options, format_func=SOURCES.get, key='_source_widget',
                              on_change=_keep, args=('_source_widget', 'analysis_source'))
    if not upload_ready():
        st.sidebar.caption("Upload your own data on the Upload page to analyse it here.")
    if 'tariff' not in s:
        upload_tariff = getattr(s.get('upload_settings'), 'tariff_r_per_kwh', None)
        s['tariff'] = float(upload_tariff or 0.0)
    s['_tariff_widget'] = float(s['tariff'])
    st.sidebar.number_input("Tariff (rand per kWh)", min_value=0.0, step=0.1, key='_tariff_widget',
                            on_change=_keep, args=('_tariff_widget', 'tariff'),
                            help="Converts kWh to rand. Leave at 0 to show kWh only.")
    if source == 'upload' and s.get('upload_seconds') is not None:
        st.sidebar.caption(f"Analysis of your data took {s['upload_seconds']:.0f} seconds.")
    return source


def tariff():
    return float(st.session_state.get('tariff') or 0.0)


def compact_kwh(kwh):
    """Short enough for a metric box: kWh below 10,000, else MWh."""
    return f"{kwh:,.0f} kWh" if abs(kwh) < 10_000 else f"{kwh / 1000:,.1f} MWh"


def kwh_metric(column, label, kwh):
    """A metric box with the energy, and the cost in rand on a line under it when a tariff is set."""
    column.metric(label, compact_kwh(kwh), help=f"{kwh:,.1f} kWh")
    rate = tariff()
    if rate:
        column.caption(f"R {kwh * rate:,.0f} at R {rate:g} per kWh")


def with_cost(table, columns):
    """Adds a rand column after each kWh column when a tariff is set."""
    rate = tariff()
    if not rate or table is None or table.empty:
        return table
    table = table.copy()
    for column in columns:
        if column in table:
            position = list(table.columns).index(column) + 1
            table.insert(position, column.replace('(kWh)', '(R)').replace('_kwh', '_rand'), table[column] * rate)
    return table


ROW_PX, HEADER_PX, MAX_ROWS = 35, 38, 20


def table_height(rows):
    """Height that shows up to 20 rows without scrolling inside the table; longer tables scroll."""
    return HEADER_PX + ROW_PX * max(1, min(int(rows), MAX_ROWS)) + 3


MACHINE_COLUMN = {'Machine': st.column_config.TextColumn('Machine', width='medium')}   # fits "Other machines"


def dataframe(table, hide_index=True):
    st.dataframe(table, hide_index=hide_index, width='stretch', height=table_height(len(table)),
                 column_config=MACHINE_COLUMN)


def show_table(table, file_name, key, round_to=2):
    if table is None or len(table) == 0:
        st.caption("Nothing to show.")
        return
    shown = table.round(round_to) if hasattr(table, 'round') else table
    dataframe(shown)
    st.download_button("Download table (CSV)", table.to_csv(index=False), file_name, 'text/csv', key=key)


def header(step):
    source = sidebar()
    R = results(source)
    st.title(STEP_TITLES[step])
    st.caption(f"{SOURCES[source]} · {R['period']}")
    runs, note = R['steps'].get(step, (False, ''))
    if not runs or f'step{step}' not in R:
        st.info(f"This step did not run on your data. {note}".strip())
        return None, source
    if note and step == 4:
        st.warning(note)
    return R, source


def flagged_note(R):
    st.caption(HOURS_FLAGGED_NOTE if R['is_upload'] else STUDY_FLAGGED_NOTE)


def file_name(R, name):
    return f"{'upload' if R['is_upload'] else 'company_' + R['source']}_{name}.csv"


# ---------------------------------------------------------------- step 1

def step1_page():
    R, source = header(1)
    if R is None:
        return
    s1 = R['step1']
    st.write("How complete and plausible the records are, per machine and month. Fix gaps and inconsistent records "
             "before trusting any flag.")

    st.subheader("Coverage")
    coverage = s1['coverage'].reset_index()
    coverage['Month'] = coverage['Month'].astype(str)
    pivot = coverage.pivot(index='Machine', columns='Month', values='Coverage (%)').round(0)
    st.caption("Share of possible hours with enough records (at least 75% of the hour), in %.")
    dataframe(pivot.reset_index())
    st.download_button("Download table (CSV)", coverage.to_csv(index=False), file_name(R, 'coverage'), 'text/csv',
                       key='dl_coverage')

    if R['is_upload']:
        st.subheader("Readings removed as impossible")
        excluded = s1['excluded'].copy()
        if len(excluded):
            excluded['timestamp'] = excluded['timestamp'].astype(str)
        show_table(excluded, file_name(R, 'removed_readings'), 'dl_removed')

    st.subheader("Suspect values (kept)")
    st.caption("Hours with at least one reading above 3 times the machine's 99.99th percentile in the learning period.")
    suspect = s1['suspect'].reset_index()
    if len(suspect):
        suspect['Month'] = suspect['Month'].astype(str)
    show_table(suspect, file_name(R, 'suspect_values'), 'dl_suspect')

    st.subheader("Production records consistent with machine state?")
    table = s1['records_check']
    if table is None:
        st.caption("Needs production counts and operating states.")
        return
    bad = table[table['inconsistent']].reset_index()
    if len(bad) == 0:
        st.success("No machine-month with production records inconsistent with machine state.")
    else:
        st.warning(INCONSISTENT_EXPLANATION)
        bad['Month'] = bad['Month'].astype(str)
        show_table(bad, file_name(R, 'inconsistent_records'), 'dl_inconsistent')


# ---------------------------------------------------------------- step 2

def step2_page():
    R, source = header(2)
    if R is None:
        return
    s2 = R['step2']
    st.write("Energy used when machines are not producing, compared with each machine's best demonstrated level: "
             "the 25th percentile of its own non-production energy in the learning period.")
    summary = s2['summary']
    c = st.columns(3)
    kwh_metric(c[0], "Non-production energy", summary['Non-production energy (kWh)'])
    kwh_metric(c[1], "Above the best level", summary['Above best level (kWh)'])
    c[2].metric("Share of energy", f"{summary['Above best level, share of checked energy (%)']:.1f}%",
                help="Energy above the best level, as a share of all energy in the period.")
    st.caption("This is an upper bound on what could be saved: it assumes every non-production hour could run at "
               "the machine's best level.")
    table = s2['table'].rename(columns={'Share of checked hours (%)': 'Share of hours (%)'})
    table = with_cost(table, ['Non-production energy (kWh)', 'Above best level (kWh)', 'Above best level per week (kWh)'])
    show_table(table, file_name(R, 'idle_energy'), 'dl_idle')
    if len(s2['table']):
        st.bar_chart(s2['table'].set_index('Machine')[['Mean non-production power (kW)', 'Best demonstrated level (kW)']],
                     stack=False, y_label='kW')


# ---------------------------------------------------------------- step 3

def step3_page():
    R, source = header(3)
    if R is None:
        return
    s3 = R['step3']
    st.write(f"Hours whose energy is above the machine's usual level for the state it was in: the "
             f"{s3['percentile'] * 100:g}th percentile of its learning-period energy in that state.")
    c = st.columns(2)
    c[0].metric("Hours flagged", f"{s3['flagged_pct']:.2f}%")
    kwh_metric(c[1], "Above the usual level", s3['by_machine']['energy_above_kwh'].sum())
    flagged_note(R)
    by_machine = s3['by_machine'].reset_index().rename(columns={
        'checked_hours': 'Hours', 'flagged_hours': 'Hours flagged', 'energy_above_kwh': 'Energy above usual level (kWh)',
        'flagged_hours_pct': 'Hours flagged (%)'})
    show_table(with_cost(by_machine, ['Energy above usual level (kWh)']), file_name(R, 'state_rule_by_machine'), 'dl_rule_m')
    st.subheader("By state")
    by_state = s3['by_state'].reset_index().rename(columns={
        'state': 'State', 'checked_hours': 'Hours', 'flagged_hours': 'Hours flagged',
        'energy_above_kwh': 'Energy above usual level (kWh)'})
    show_table(with_cost(by_state, ['Energy above usual level (kWh)']), file_name(R, 'state_rule_by_state'), 'dl_rule_s')


# ---------------------------------------------------------------- step 4

def default_chart_choice(checked):
    """Machine and week (start date) with the most candidate excess; else the most flagged hours; else the first."""
    week = checked['hour_local'].dt.tz_localize(None).dt.to_period('W').map(lambda w: str(w.start_time.date()))
    totals = pd.DataFrame({'asset': checked['asset'], 'week': week, 'excess': checked['candidate_excess_kwh'],
                           'flagged': checked['flagged'].astype(int)}).groupby(['asset', 'week'], sort=True).sum()
    for column in ('excess', 'flagged'):
        if totals[column].max() > 0:
            return totals[column].idxmax()
    return totals.index[0]



def step4_page():
    R, source = header(4)
    if R is None:
        return
    s4 = R['step4']
    checked, events = s4['checked'], s4['events']
    st.write("Each hour's energy is compared with the energy expected for what the machine was doing (its state mix, "
             "production and the calendar). Sustained excess above the machine's threshold is flagged, then checked "
             "against stop reasons, product changes and start-ups.")
    for warning in R['warnings']:
        st.warning(warning)
    candidate = checked['candidate_excess_kwh'].sum()
    c = st.columns(2)
    c[0].metric("Hours flagged", f"{checked['flagged'].mean() * 100:.2f}%")
    c[1].metric("Flagged events", f"{len(events):,}")
    c = st.columns(2)
    kwh_metric(c[0], "Candidate excess", candidate)
    kwh_metric(c[1], "Explained excess", checked['explained_excess_kwh'].sum())
    flagged_note(R)
    st.caption("Candidate excess = energy above expected in flagged events that are unexplained or not checkable, "
               "outside machine-months with inconsistent production records. It is not confirmed waste.")

    if 'step5' in R and 'coverage' in R['step5']:
        st.subheader("Could the flags be explained?")
        show_table(R['step5']['coverage'], file_name(R, 'explanation_coverage'), 'dl_cov', 1)

    st.subheader("Flagged events")
    groups = sorted(events['Group'].unique()) if len(events) else []
    chosen = st.multiselect("Show", groups, default=groups, key='event_groups')
    shown = events[events['Group'].isin(chosen)].drop(columns=['event_id'], errors='ignore').copy() if len(events) else events
    for column in ('Start (local)', 'End (local)'):
        if column in shown:
            shown[column] = shown[column].dt.strftime('%Y-%m-%d %H:%M')
    show_table(with_cost(shown, ['Excess (kWh)']), file_name(R, 'flagged_events'), 'dl_events')

    st.subheader("Actual and expected energy for one machine")
    machines = sorted(checked['asset'].unique(), key=str)
    best_machine, best_week = default_chart_choice(checked)
    machine = st.selectbox("Machine", machines, index=machines.index(best_machine), key='chart_machine')
    part = checked[checked['asset'] == machine].sort_values('hour_local')
    weeks = part['hour_local'].dt.tz_localize(None).dt.to_period('W')
    week_labels = [str(w.start_time.date()) for w in weeks.unique()]
    week_default = best_week if machine == best_machine else default_chart_choice(part)[1]
    week = st.selectbox("Week starting", week_labels, index=week_labels.index(week_default),
                        key=f'chart_week_{machine}')
    part = part[weeks.astype(str).str.startswith(week)]
    chart = pd.DataFrame({'Actual (kWh)': part['energy_kwh'].to_numpy(),
                          'Expected (kWh)': part['expected_kwh'].to_numpy(),
                          'Expected + threshold (kWh)': (part['expected_kwh'] + part['threshold_kwh']).to_numpy()},
                         index=part['hour_local'].dt.tz_localize(None))
    st.line_chart(chart, y_label='kWh')
    st.caption(f"{int(part['flagged'].sum())} flagged hours on this machine in this week.")

    st.subheader("Thresholds")
    thresholds = s4['thresholds'].reset_index()
    show_table(thresholds, file_name(R, 'thresholds'), 'dl_thr', 3)
    if thresholds['Pooled threshold used'].any():
        st.caption("Machines with fewer than 100 out-of-fold residuals use the pooled threshold.")


# ---------------------------------------------------------------- step 5

PRIORITY_COLUMNS = ['Priority', 'Machine', 'Candidate excess (kWh)', 'Candidate events', 'Main state of candidate excess',
                    'Recurring pattern', 'Non-production energy above best level (kWh)',
                    'Inconsistent production records (kWh)', 'Total used for ranking (kWh)',
                    'Main state of state-rule excess', 'Suggested first check']


def priority_view(priority):
    """Key columns for the page; a static table so the first checks wrap instead of being cut off."""
    columns = [c for c in PRIORITY_COLUMNS if c in priority.columns]
    if 'Inconsistent production records (kWh)' in columns and not (priority['Inconsistent production records (kWh)'] > 0).any():
        columns.remove('Inconsistent production records (kWh)')
    view = priority[columns].copy()
    for column in view.columns:
        if '(kWh)' in column:
            view[column] = view[column].map(lambda v: f"{v:,.1f}")
            if tariff():
                view[column.replace('(kWh)', '(R)')] = priority[column].map(lambda v: f"{v * tariff():,.0f}")
    view['Machine'] = view['Machine'].astype(str)
    return view.set_index('Priority')



def step5_page():
    R, source = header(5)
    if R is None:
        return
    s5 = R['step5']
    based_on = s5.get('based_on', 'step 4')
    if based_on != 'step 4':
        st.info(f"Step 4 did not run on your data, so machines are ranked on {based_on} only: non-production energy "
                "above the best level, plus state-rule excess in production hours (no kWh counted twice).")
    else:
        kwh_metric(st, "Candidate excess", s5['candidate_total_kwh'])
        if s5.get('recurring_share_pct'):
            st.caption(f"{s5['recurring_share_pct']:.0f}% of the candidate excess falls in recurring patterns.")
    st.write("Where to look first. The suggested first checks are questions to investigate, not diagnoses: your staff "
             "know the machines.")
    priority = s5['priority']
    kwh_columns = [c for c in priority.columns if '(kWh)' in c]
    full = with_cost(priority[['Priority'] + [c for c in priority.columns if c != 'Priority']], kwh_columns)
    if len(priority):
        st.table(priority_view(priority))
    else:
        st.caption("Nothing to show.")
    st.caption("All columns are in the download.")
    st.download_button("Download table (CSV)", full.to_csv(index=False), file_name(R, 'priority_list'), 'text/csv',
                       key='dl_priority')

    st.subheader("Recurring patterns")
    st.caption("Events on the same machine starting at the same local hour on at least 3 different days.")
    show_table(with_cost(s5['recurring'], ['Candidate excess (kWh)']) if len(s5['recurring']) else s5['recurring'],
               file_name(R, 'recurring_patterns'), 'dl_recurring', 1)

    if 'heatmap' in s5:
        st.subheader("Candidate excess by machine and hour of day (kWh)")
        heatmap = s5['heatmap']
        heatmap = heatmap.loc[heatmap.sum(axis=1).sort_values(ascending=False).index].round(1)
        heatmap.index.name, heatmap.columns.name = 'Machine', None
        heatmap.columns = [f"{h:02d}:00" for h in heatmap.columns]
        dataframe(heatmap.reset_index())


# ---------------------------------------------------------------- Limits

def limits_page():
    path = CONTENT / 'limits.md'
    if path.exists():
        st.markdown(path.read_text(encoding='utf-8'))
    else:
        st.info("The Limits page will appear here.")


# ---------------------------------------------------------------- Forecast

FORECAST_EXPLANATION = ("Next-hour forecast: each hour's energy is predicted from the energy in the previous hours and "
                        "the previous hour's production records, never from the same hour. Persistence (the last "
                        "observed value) is shown for comparison: a useful forecast should beat it.")


def forecast_results(source):
    """Saved notebook 05/06 test predictions for the study examples; trained on the learning period for uploads."""
    if source in ('A', 'B'):
        key = f'forecast_{source}'
        if key not in st.session_state:
            from sme_energy.forecast import load_saved_predictions
            st.session_state[key] = {'predictions': load_saved_predictions(source), 'study': True}
        return st.session_state[key]
    s = st.session_state
    runs, note = s['upload_report'].steps['forecast']
    if not runs:
        return {'not_run': note}
    if s.get('forecast_upload_key') != s['prepared_key']:
        from sme_energy.forecast import run_upload_forecast
        with st.spinner("Training the forecasting model on your learning period"):
            result = run_upload_forecast(s['upload_grid'], s['upload_settings'], s['upload_summary'])
        s['forecast_upload'] = result or {'not_run': "No hours have every forecasting input in both the learning "
                                                     "and the checked period."}
        s['forecast_upload_key'] = s['prepared_key']
    return s['forecast_upload']


def forecast_page():
    source = sidebar()
    st.title("Forecast")
    result = forecast_results(source)
    if 'not_run' in result:
        st.caption(SOURCES[source])
        st.info(f"The forecast did not run on your data. {result['not_run']}".strip())
        return
    from sme_energy.forecast import machine_series, metrics
    predictions = result['predictions']
    period = (f"{predictions['hour_local'].min():%d %b %Y} to {predictions['hour_local'].max():%d %b %Y}")
    label = 'Test period' if result.get('study') else 'Checked period'
    st.caption(f"{SOURCES[source]} · {label} {period}")
    st.write(FORECAST_EXPLANATION)
    if result.get('study'):
        st.caption("Saved test-period predictions of notebook " + ('05' if source == 'A' else '06') +
                   " (XGBoost with the previous hour's production variables).")
    else:
        st.caption("Trained on your learning period with the study's fixed forecasting settings (not tuned to your "
                   "data), and tested on your checked period.")

    table = metrics(predictions).reset_index()
    c = st.columns(3)
    model_mae = table.loc[table['Method'] == 'XGBoost forecast', 'MAE (kWh)'].iloc[0]
    persistence_mae = table.loc[table['Method'] == 'Persistence', 'MAE (kWh)'].iloc[0]
    c[0].metric("Forecast error (MAE)", f"{model_mae:.3g} kWh")
    c[1].metric("Persistence error (MAE)", f"{persistence_mae:.3g} kWh")
    c[2].metric("Change against persistence", f"{(model_mae / persistence_mae - 1) * 100:+.1f}%")
    st.caption("MAE: mean absolute error per machine-hour. RMSE weighs large errors more heavily.")
    show_table(table, f"{'upload' if source == 'upload' else 'company_' + source}_forecast_accuracy.csv", 'dl_fc_metrics', 3)

    st.subheader("Forecast and actual energy for one machine")
    machines = sorted(predictions['asset'].unique(), key=str)
    machine = st.selectbox("Machine", machines, key='forecast_machine')
    series = machine_series(predictions, machine)
    weeks = series['hour_local'].dt.tz_localize(None).dt.to_period('W')
    week_labels = [str(w.start_time.date()) for w in weeks.unique()]
    week = st.selectbox("Week starting", week_labels, key='forecast_week')
    part = series[weeks.astype(str).str.startswith(week)]
    st.line_chart(part.set_index(part['hour_local'].dt.tz_localize(None))[['Actual', 'XGBoost forecast', 'Persistence']],
                  y_label='kWh')
    machine_table = metrics(predictions[predictions['asset'] == machine]).reset_index()
    st.caption(f"Machine {machine}, whole period: forecast MAE {machine_table.iloc[0]['MAE (kWh)']:.3g} kWh, "
               f"persistence MAE {machine_table.iloc[1]['MAE (kWh)']:.3g} kWh.")
    download = predictions.assign(hour_local=predictions['hour_local'].astype(str)).drop(columns=['hour_utc'], errors='ignore')
    st.download_button("Download predictions (CSV)", download.to_csv(index=False),
                       f"{'upload' if source == 'upload' else 'company_' + source}_forecast.csv", 'text/csv', key='dl_fc')
