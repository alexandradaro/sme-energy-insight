"""Upload your data: template, settings, validation and state mapping (framework stage 3, data integration).

Privacy: the uploaded file and everything derived from it live only in st.session_state for this session.
Nothing here uses st.cache_data / st.cache_resource (shared across sessions), writes to disk, or logs data.
"""
import hashlib
from pathlib import Path
from zoneinfo import available_timezones

import pandas as pd
import streamlit as st

from sme_energy.template import (NON_PRODUCTION_CATEGORIES, STATE_CATEGORIES, UploadSettings, apply_mapping,
                                 available_steps, country_options, holiday_dates, parse_dates, parse_periods, read_upload,
                                 suggest_mapping, validate)
from sme_energy.prepare import analysis_frame, prepare_upload
from views.guides import template_downloads

EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'
EXAMPLE_FILES = {
    'Company A example (about 7 months, 24/7)': ('company_A_example.csv', {'working_pattern': '24/7'}),
    'Company B example (about 5.5 months, weekday shifts 08:00 to 17:00)': (
        'company_B_example.csv', {'working_pattern': 'shifts', 'shift_start_hour': 8, 'shift_end_hour': 17}),
}
DAY_NAMES = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
STEP_NAMES = {1: '1 Data check', 2: '2 Idle energy', 3: '3 State rule', 4: '4 Context-aware detection',
              5: '5 Priorities', 'forecast': 'Forecast'}

st.title("Upload your data")
st.write("Upload machine energy data in the template below. The app checks the file, tells you which analysis "
         "steps your data allow, and asks you to map your operating states to standard categories.")
st.info("Uploaded files are processed during the session only and are not stored. "
        "Processing runs on Streamlit Community Cloud's servers.", icon=":material/lock:")

# ---------------------------------------------------------------- template
with st.expander("The template", expanded=False):
    st.write("One row per machine per interval of 1 to 15 minutes, as a CSV file.")
    template_downloads()

# ---------------------------------------------------------------- data source
source = st.radio("Data", ['Upload a file', *EXAMPLE_FILES], horizontal=False)
example_defaults = EXAMPLE_FILES.get(source, (None, {}))[1]

# ---------------------------------------------------------------- settings
st.subheader("Settings")
# Outside the form so that choosing shifts shows the shift fields at once (form widgets only update on submit)
pattern = st.radio("Working pattern", ['24/7', 'shifts'], horizontal=True,
                   index=1 if example_defaults.get('working_pattern') == 'shifts' else 0,
                   format_func=lambda p: '24 hours, 7 days' if p == '24/7' else 'Shifts on set days',
                   key=f'working_pattern_{source}')
with st.form('settings'):
    zones = sorted(available_timezones())
    default_zone = 'Europe/Rome' if source in EXAMPLE_FILES else 'Africa/Johannesburg'
    left, right = st.columns(2)
    timezone = left.selectbox("Time zone of the timestamps", zones, index=zones.index(default_zone))
    tariff = right.number_input("Tariff (rand per kWh)", min_value=0.0, value=0.0, step=0.1,
                                help="Used to convert kWh to rand. Leave at 0 to show kWh only.")
    if pattern == 'shifts':
        a, b, c = st.columns([1, 1, 2])
        shift_start = a.number_input("First working hour", 0, 23, example_defaults.get('shift_start_hour', 8))
        shift_end = b.number_input("Hour after the last working hour", 1, 24, example_defaults.get('shift_end_hour', 17))
        days = c.multiselect("Working days", DAY_NAMES, DAY_NAMES[:5])
    else:                      # not used for 24/7 plants; kept at their defaults
        shift_start, shift_end, days = 8, 17, DAY_NAMES[:5]
    countries = country_options()
    codes = [''] + list(countries)
    default_country = 'IT' if source in EXAMPLE_FILES else 'ZA'
    country = st.selectbox("Country (for public holidays)", codes, index=codes.index(default_country),
                           format_func=lambda c: countries.get(c, 'None (no public holidays)'))
    left, right = st.columns(2)
    holidays_text = left.text_area("Other days off (one date per line, YYYY-MM-DD)", height=110,
                                   help="Plant-specific days such as local holidays. They are added to the "
                                        "country's public holidays.")
    shutdowns_text = right.text_area("Planned shutdowns (one per line: start, end)", height=110,
                                     help="Leave empty to let the app infer shutdowns from the data.")
    check_start = st.date_input("Checked period starts on (optional)", value=None, format='YYYY-MM-DD',
                                help="For example the date of a change you want to check. Leave empty to check the "
                                     "last quarter of the months (the standard split). At least 3 months of data must "
                                     "come before this date.")
    st.form_submit_button("Apply settings")

holidays, bad_holidays = parse_dates(holidays_text)
shutdowns, bad_shutdowns = parse_periods(shutdowns_text)
for line in bad_holidays:
    st.warning(f"Holiday not read (use YYYY-MM-DD): {line}")
for line in bad_shutdowns:
    st.warning(f"Shutdown not read (use 'YYYY-MM-DD, YYYY-MM-DD'): {line}")
settings = UploadSettings(timezone=timezone, working_pattern=pattern, shift_start_hour=int(shift_start),
                          shift_end_hour=int(shift_end), working_days=tuple(DAY_NAMES.index(d) for d in days),
                          country=country or None, public_holidays=holidays, planned_shutdowns=shutdowns, tariff_r_per_kwh=tariff or None,
                          check_start=check_start)

# ---------------------------------------------------------------- read and validate (once per file and settings)
content, name = None, None
if source == 'Upload a file':
    uploaded = st.file_uploader("CSV file in the template format", type=['csv'])
    if uploaded is not None:
        content, name = uploaded.getvalue(), uploaded.name
else:
    file_name = EXAMPLE_FILES[source][0]
    content, name = (EXAMPLES / file_name).read_bytes(), file_name

if content is None:
    st.stop()

key = hashlib.sha256(content).hexdigest() + repr(settings.timezone)
if st.session_state.get('upload_key') != key:
    with st.spinner("Checking the file"):
        try:
            import io
            raw = read_upload(io.BytesIO(content))
            report = validate(raw, settings)
        except Exception as error:     # unreadable file
            report = None
            st.session_state['upload_error'] = f"The file could not be read as CSV: {error}"
    st.session_state.update(upload_key=key, upload_report=report, upload_name=name,
                            upload_mapping=suggest_mapping(report.state_labels) if report and report.ok else {})
    if report is not None:
        st.session_state.pop('upload_error', None)

if st.session_state.get('upload_error'):
    st.error(st.session_state['upload_error'])
    st.stop()

report = st.session_state['upload_report']
if report is not None and report.ok:
    report.steps = available_steps(report, settings)        # depends on settings such as the checked-period date

st.subheader("Check")
for message in report.errors:
    st.error(message)
for message in report.warnings:
    st.warning(message)
if not report.ok:
    st.stop()

m = st.columns(4)
m[0].metric("Machines", len(report.machines))
m[1].metric("Months of data", f"{report.months:.1f}")
m[2].metric("Interval", f"{report.interval_minutes:g} min")
m[3].metric("Rows", f"{len(report.data):,}")
st.caption(f"{st.session_state['upload_name']}: {report.start:%d %b %Y %H:%M} to {report.end:%d %b %Y %H:%M} "
           f"({report.start.tz}). Optional columns found: "
           + (', '.join(k for k, v in report.present.items() if v) or 'none') + '.')
days_off = holiday_dates(settings, report.start, report.end)
sources = []
if settings.country:
    sources.append(f"{countries.get(settings.country, settings.country)} public holidays")
if settings.public_holidays:
    sources.append(f"{len(settings.public_holidays)} typed date(s)")
st.caption(f"Days off in this period: {len(days_off)} "
           f"({' plus '.join(sources) if sources else 'no country or dates chosen'}).")

st.subheader("What your data allow")
st.dataframe(pd.DataFrame([{'Step': STEP_NAMES[s], 'Runs': 'Yes' if runs else 'No', 'Note': note}
                           for s, (runs, note) in report.steps.items()]), hide_index=True, width='stretch')

# ---------------------------------------------------------------- state mapping
if report.state_labels:
    st.subheader("Map your states")
    st.write("Assign each of your state labels to a standard category. The app's first guess is shown; change any "
             "that are wrong.")
    data = report.data
    counts = data.groupby('state').agg(rows=('energy_kwh', 'size'), mean_power_kw=('power_kw', 'mean'))
    mapping = st.session_state['upload_mapping']
    table = pd.DataFrame({'Your label': report.state_labels,
                          'Rows': [int(counts.loc[s, 'rows']) for s in report.state_labels],
                          'Mean power (kW)': [round(counts.loc[s, 'mean_power_kw'], 2) for s in report.state_labels],
                          'Category': [STATE_CATEGORIES[mapping[s]] for s in report.state_labels]})
    edited = st.data_editor(
        table, hide_index=True, width='stretch', disabled=['Your label', 'Rows', 'Mean power (kW)'],
        column_config={'Category': st.column_config.SelectboxColumn(options=list(STATE_CATEGORIES.values()),
                                                                    required=True)})
    reverse = {v: k for k, v in STATE_CATEGORIES.items()}
    mapping = {row['Your label']: reverse[row['Category']] for _, row in edited.iterrows()}
    st.session_state['upload_mapping'] = mapping

if report.present['items']:
    rule = "an interval with zero items counts as non-production (counts are given)"
elif report.state_labels:
    names = [STATE_CATEGORIES[c].split(' (')[0].lower() for c in NON_PRODUCTION_CATEGORIES]
    rule = "states mapped to " + ', '.join(names[:-1]) + ' or ' + names[-1] + " count as non-production"
else:
    rule = None
if rule:
    st.caption(f"Non-production hours: {rule}.")

st.session_state['upload_data'] = apply_mapping(report.data, st.session_state.get('upload_mapping', {}))

# ---------------------------------------------------------------- maximum possible power (optional)
with st.expander("Maximum possible power per machine (optional)"):
    st.write("Readings above a machine's maximum possible power are treated as measurement errors and removed. "
             "Where you leave it empty, readings above 10 times the machine's 99.99th percentile in the learning "
             "period are removed instead. Removed readings are listed in the data check (step 1).")
    stored = st.session_state.get('max_power', {}) if st.session_state.get('max_power_key') == key else {}
    limits = st.data_editor(pd.DataFrame({'Machine': report.machines,
                                          'Maximum power (kW)': [stored.get(m) for m in report.machines]}),
                            hide_index=True, width='stretch', disabled=['Machine'],
                            column_config={'Maximum power (kW)': st.column_config.NumberColumn(min_value=0.0)})
    settings.max_power_kw = {r['Machine']: float(r['Maximum power (kW)']) for _, r in limits.iterrows()
                             if pd.notna(r['Maximum power (kW)']) and r['Maximum power (kW)'] > 0}
    st.session_state.update(max_power=settings.max_power_kw, max_power_key=key)
st.session_state['upload_settings'] = settings

# ---------------------------------------------------------------- hourly preparation (once per file, settings and mapping)
mapping = st.session_state.get('upload_mapping', {})
prep_key = (key, repr(settings), repr(sorted(mapping.items())))
if st.session_state.get('prepared_key') != prep_key:
    with st.spinner("Preparing hourly data"):
        grid, summary = prepare_upload(st.session_state['upload_data'], report, settings, mapping)
    st.session_state.update(prepared_key=prep_key, upload_grid=grid, upload_summary=summary,
                            upload_frame=analysis_frame(grid, settings))
summary = st.session_state['upload_summary']

st.subheader("How your data will be used")
if summary['check_start_message']:
    st.warning(summary['check_start_message'])
frame = st.session_state['upload_frame']
st.write(f"**{summary['valid_hours']:,}** machine-hours have enough records (at least 75% of the hour); "
         f"{len(frame):,} are used in the analysis"
         + (" (working days in shift hours only)." if settings.working_pattern == 'shifts' else "."))
split_table = pd.DataFrame([
    {'Part': 'Start period (first model fit)', 'Months': ', '.join(summary['start_months'])},
    {'Part': 'Out-of-fold months (set the thresholds)', 'Months': ', '.join(summary['fold_months']) or '–'},
    {'Part': 'Checked period (results are shown for this)',
     'Months': (f"From {summary['check_start']:%d %b %Y}: " if summary['check_start'] else '') + ', '.join(summary['check_months'])},
])
st.dataframe(split_table, hide_index=True, width='stretch')
if summary['shutdowns']:
    how = "inferred from the data (5 or more working days in a row with under 10% productive machine-hours)" \
        if summary['shutdowns_inferred'] else "as entered"
    st.caption("Plant shutdowns, " + how + ": "
               + '; '.join(f"{a:%d %b %Y} to {b:%d %b %Y}" for a, b in summary['shutdowns']) + '.')
if len(summary['excluded']):
    st.caption(f"{len(summary['excluded']):,} readings were removed as impossible; the data check (step 1) lists them.")
suspect = int(st.session_state['upload_grid']['suspect_records'].sum())
if suspect:
    st.caption(f"{suspect:,} records are above 3 times their machine's learning-period 99.99th percentile. "
               "They are kept and counted; the data check (step 1) lists them.")
st.success("The data are ready for the analysis steps.", icon=":material/check:")
