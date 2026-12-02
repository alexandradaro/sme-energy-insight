"""Input template, upload validation and state mapping (framework stage 3, data integration).

An upload has one row per machine per interval (1 to 15 minutes). This module reads it, checks it, and works out
which analysis steps the data allow. It never writes the upload anywhere: everything stays in memory.
"""
import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .config import UPLOAD

# ---------------------------------------------------------------- the template

TEMPLATE_COLUMNS = [
    # name, status, used by, description
    ('timestamp', 'required', 'All steps',
     'Start of the interval. ISO format, e.g. 2022-09-01 08:15 or 2022-09-01T08:15:00+02:00. '
     'Times without an offset are read in the time zone chosen in the settings.'),
    ('machine', 'required', 'All steps', 'Machine name or number.'),
    ('energy_kwh', 'required (or power_kw)', 'All steps', 'Energy used in the interval (kWh).'),
    ('power_kw', 'required (or energy_kwh)', 'All steps', 'Mean power over the interval (kW).'),
    ('state', 'optional', 'Steps 3 and 4; step 2 when there are no counts',
     "Operating state in the firm's own words (e.g. Production, Standby, Alarm). Mapped to standard categories after upload."),
    ('items', 'optional', 'Step 1 consistency check; step 2 non-production hours; step 4 context',
     'Number of items produced in the interval.'),
    ('cycle_time', 'optional', 'Step 1 consistency check; step 4 context', 'Mean cycle time in the interval (seconds).'),
    ('stop_reason', 'optional', 'Step 4 explanation', 'Recorded reason for a stop or alarm, if any.'),
    ('product', 'optional', 'Step 4 explanation', 'Product or job being run.'),
]
COLUMN_NAMES = [c[0] for c in TEMPLATE_COLUMNS]
OPTIONAL_CONTEXT = ['state', 'items', 'cycle_time', 'stop_reason', 'product']

MIN_INTERVAL_MIN, MAX_INTERVAL_MIN = 1, 15

# ---------------------------------------------------------------- state categories

STATE_CATEGORIES = {
    'production': 'Production',
    'production_related': 'Production-related (loading, tooling, set-up)',
    'idle': 'Idle (standby, switched on, not producing)',
    'stop': 'Alarm or stop',
    'off': 'Off',
}
NON_PRODUCTION_CATEGORIES = ['idle', 'stop', 'off']    # Company B's definition: Standby, MachineOn, Alarm

_KEYWORDS = [   # first match wins; checked in this order
    ('production_related', ['load', 'tool', 'setup', 'set-up', 'set up', 'changeover', 'change-over', 'clean']),
    ('stop', ['alarm', 'fault', 'error', 'stop', 'maint', 'repair', 'breakdown', 'down']),
    ('off', ['off', 'shutdown', 'shut down', 'power down']),
    ('idle', ['standby', 'stand-by', 'idle', 'machineon', 'machine on', 'waiting', 'ready', 'on']),
    ('production', ['production', 'producing', 'run', 'auto', 'manual', 'cycle', 'process', 'work']),
]


_WHOLE_WORD_ONLY = {'on', 'off', 'run', 'down'}     # 'production' contains 'on'; 'download' contains 'down'


def _matches(text, word):
    if word in _WHOLE_WORD_ONLY:
        return word in re.findall(r'[a-z]+', text)
    return word in text


def suggest_mapping(labels):
    """A first guess at the category of each state label, for the user to confirm or change."""
    mapping = {}
    for label in labels:
        text = str(label).strip().lower()
        mapping[label] = next((cat for cat, words in _KEYWORDS if any(_matches(text, w) for w in words)), 'production')
    return mapping


# ---------------------------------------------------------------- settings

@dataclass
class UploadSettings:
    timezone: str = 'Africa/Johannesburg'
    working_pattern: str = '24/7'                 # '24/7' or 'shifts'
    shift_start_hour: int = 8                     # first working hour (local), shifts only
    shift_end_hour: int = 17                      # hour after the last working hour, shifts only
    working_days: tuple = (0, 1, 2, 3, 4)         # Monday = 0, shifts only
    country: str | None = 'ZA'                    # ISO code for the country's public holidays (holidays package)
    public_holidays: list = field(default_factory=list)     # extra plant-specific days off (local dates), added to the country's
    planned_shutdowns: list = field(default_factory=list)   # (start, end) local dates, inclusive; inferred if empty
    tariff_r_per_kwh: float | None = None
    check_start: object = None                    # optional date: the checked period starts here (else the split rule)
    max_power_kw: dict = field(default_factory=dict)        # optional {machine: maximum possible power, kW}


def country_options():
    """Supported countries as {ISO code: readable name}, sorted by name (from the holidays package)."""
    from holidays import registry
    names = {}
    for class_name, code, *_ in registry.COUNTRIES.values():
        names[code] = re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', class_name)
    return dict(sorted(names.items(), key=lambda item: item[1]))


def holiday_dates(settings, start, end):
    """Public holidays of the chosen country between two dates, plus the plant-specific dates typed in the settings.

    Built-in examples (Companies A and B) do not use this: they keep notebook 04's hand-typed Italian list.
    """
    dates = set(settings.public_holidays)
    if settings.country:
        import holidays
        years = range(pd.Timestamp(start).year, pd.Timestamp(end).year + 1)
        dates |= set(holidays.country_holidays(settings.country, years=years))
    start, end = pd.Timestamp(start).date(), pd.Timestamp(end).date()
    return sorted(d for d in dates if start <= d <= end)


def parse_dates(text):
    """One date per line (YYYY-MM-DD). Returns (dates, problems)."""
    dates, problems = [], []
    for line in str(text or '').splitlines():
        line = line.strip()
        if not line:
            continue
        value = pd.to_datetime(line, errors='coerce', format='%Y-%m-%d')
        (problems.append(line) if pd.isna(value) else dates.append(value.date()))
    return dates, problems


def parse_periods(text):
    """One period per line: 'YYYY-MM-DD, YYYY-MM-DD' (start, end, inclusive). Returns (periods, problems)."""
    periods, problems = [], []
    for line in str(text or '').splitlines():
        line = line.strip()
        if not line:
            continue
        parts = [p.strip() for p in re.split(r'[,;]|\s+to\s+', line) if p.strip()]
        values = [pd.to_datetime(p, errors='coerce', format='%Y-%m-%d') for p in parts]
        if len(values) == 2 and not any(pd.isna(v) for v in values) and values[0] <= values[1]:
            periods.append((values[0].date(), values[1].date()))
        else:
            problems.append(line)
    return periods, problems


# ---------------------------------------------------------------- reading and validation

@dataclass
class Report:
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    data: pd.DataFrame | None = None
    present: dict = field(default_factory=dict)       # optional column -> True if it has any values
    machines: list = field(default_factory=list)
    start: pd.Timestamp | None = None
    end: pd.Timestamp | None = None
    months: float = 0.0
    interval_minutes: float | None = None
    state_labels: list = field(default_factory=list)
    steps: dict = field(default_factory=dict)         # step -> (runs, message)

    @property
    def ok(self):
        return not self.errors


def blank_template(rows=3):
    """The template as a small example table (also offered as a CSV download)."""
    example = pd.DataFrame({
        'timestamp': ['2022-09-01 08:00', '2022-09-01 08:15', '2022-09-01 08:30'],
        'machine': ['Press 1'] * 3,
        'energy_kwh': [3.1, 3.4, 0.6],
        'power_kw': [np.nan] * 3,
        'state': ['Production', 'Production', 'Standby'],
        'items': [12, 14, 0],
        'cycle_time': [62.0, 60.5, np.nan],
        'stop_reason': ['', '', ''],
        'product': ['P-104', 'P-104', 'P-104'],
    })
    return example.head(rows)[COLUMN_NAMES]


def read_upload(file):
    """Read an uploaded CSV (path or file-like). Column names are matched without regard to case or spaces."""
    frame = pd.read_csv(file, sep=None, engine='python')
    frame.columns = [str(c).strip().lower().replace(' ', '_') for c in frame.columns]
    return frame


def _parse_timestamps(values, tz):
    text = values.astype(str).str.strip()
    has_offset = text.str.contains(r'(?:[+-]\d{2}:?\d{2}|Z)$', regex=True)
    parsed = pd.Series(pd.NaT, index=values.index, dtype=f'datetime64[ns, {tz}]')
    if has_offset.any():
        parsed[has_offset] = pd.to_datetime(text[has_offset], utc=True, errors='coerce').dt.tz_convert(tz)
    if (~has_offset).any():
        naive = pd.to_datetime(text[~has_offset], errors='coerce')
        parsed[~has_offset] = naive.dt.tz_localize(tz, ambiguous='NaT', nonexistent='NaT')
    return parsed


def validate(raw, settings: UploadSettings):
    """Check an upload against the template; return a Report with cleaned data and the steps that can run."""
    report = Report()
    columns = set(raw.columns)
    unknown = sorted(columns - set(COLUMN_NAMES))
    if unknown:
        report.warnings.append(f"Columns not in the template are ignored: {', '.join(unknown)}.")

    for name in ['timestamp', 'machine']:
        if name not in columns:
            report.errors.append(f"Required column '{name}' is missing.")
    if 'energy_kwh' not in columns and 'power_kw' not in columns:
        report.errors.append("Add either 'energy_kwh' (energy per interval) or 'power_kw' (mean power per interval).")
    if report.errors:
        return report

    data = pd.DataFrame({'machine': raw['machine'].astype(str).str.strip()})
    try:
        data['timestamp'] = _parse_timestamps(raw['timestamp'], settings.timezone)
    except Exception as error:      # unknown time zone and similar
        report.errors.append(f"Timestamps could not be read in time zone '{settings.timezone}': {error}")
        return report

    bad_time = data['timestamp'].isna()
    if bad_time.all():
        report.errors.append("No timestamp could be read. Use a format such as 2022-09-01 08:15.")
        return report
    if bad_time.any():
        report.warnings.append(f"{bad_time.sum():,} rows have a timestamp that could not be read or falls in a "
                               "daylight-saving change; they are left out.")
    blank_machine = data['machine'].isin(['', 'nan', 'None'])
    if blank_machine.any():
        report.warnings.append(f"{blank_machine.sum():,} rows have no machine name; they are left out.")

    for name in ['energy_kwh', 'power_kw', 'items', 'cycle_time']:
        if name in columns:
            values = pd.to_numeric(raw[name], errors='coerce')
            not_numeric = values.isna() & raw[name].notna() & (raw[name].astype(str).str.strip() != '')
            if not_numeric.any():
                report.warnings.append(f"{not_numeric.sum():,} values in '{name}' are not numbers; they are treated as missing.")
            negative = values < 0
            if negative.any():
                report.warnings.append(f"{negative.sum():,} negative values in '{name}' are treated as missing.")
                values = values.mask(negative)
            data[name] = values
    for name in ['state', 'stop_reason', 'product']:
        if name in columns:
            text = raw[name].astype('string').str.strip()
            data[name] = text.mask(text.isin(['', 'nan', 'None']))

    data = data[~bad_time & ~blank_machine].sort_values(['machine', 'timestamp'])
    duplicated = data.duplicated(['machine', 'timestamp'])
    if duplicated.any():
        report.warnings.append(f"{duplicated.sum():,} repeated machine-timestamp rows; the first of each is kept.")
        data = data[~duplicated]

    steps = data.groupby('machine')['timestamp'].diff().dt.total_seconds() / 60
    interval = float(steps.median()) if steps.notna().any() else None
    report.interval_minutes = interval
    if interval is None:
        report.errors.append("Each machine needs more than one row to work out the recording interval.")
        return report
    if not MIN_INTERVAL_MIN <= interval <= MAX_INTERVAL_MIN:
        report.errors.append(f"The typical interval is {interval:g} minutes. The template needs intervals of "
                             f"{MIN_INTERVAL_MIN} to {MAX_INTERVAL_MIN} minutes.")
        return report

    hours = interval / 60
    if 'energy_kwh' in data and data['energy_kwh'].notna().any():
        data['power_kw'] = data['energy_kwh'] / hours
        if 'power_kw' in columns:
            report.warnings.append("Both energy_kwh and power_kw were given; energy_kwh is used.")
    elif 'power_kw' in data:
        data['energy_kwh'] = data['power_kw'] * hours
    if data['energy_kwh'].notna().sum() == 0:
        report.errors.append("The energy or power column has no usable values.")
        return report

    report.present = {name: bool(name in data and data[name].notna().any()) for name in OPTIONAL_CONTEXT}
    report.machines = sorted(data['machine'].unique())
    report.start, report.end = data['timestamp'].min(), data['timestamp'].max()
    report.months = (report.end - report.start).days / 30.4375
    if report.present['state']:
        report.state_labels = sorted(data['state'].dropna().unique())
    report.data = data.reset_index(drop=True)
    report.steps = available_steps(report, settings)
    return report


MIN_LEARNING_MONTHS_WITH_DATE = 3     # learning period needed when the user sets the checked-period start


def check_start_problem(report, settings):
    """None if the 'checked period starts on' date can be used; otherwise the reason it cannot."""
    if settings is None or not settings.check_start:
        return None
    start = pd.Timestamp(settings.check_start).tz_localize(report.start.tz)
    learning = (start - report.start).days / 30.4375
    if start > report.end:
        return (f"The checked period cannot start on {start:%d %b %Y}: the data end on {report.end:%d %b %Y}. "
                "The standard split is used instead.")
    if learning < MIN_LEARNING_MONTHS_WITH_DATE:
        return (f"The checked period cannot start on {start:%d %b %Y}: that leaves {learning:.1f} months of "
                f"earlier data, and at least {MIN_LEARNING_MONTHS_WITH_DATE} are needed. The standard split is used instead.")
    return None


def available_steps(report, settings=None):
    """Which analysis steps the upload allows, with the reason, following the plan's data-length rules.

    With a usable 'checked period starts on' date, step 4 and the forecast need at least 3 months before that date
    instead of 4 months in total.
    """
    months, has = report.months, report.present
    min2, min4, warn = UPLOAD['min_months_steps_2_3'], UPLOAD['min_months_step_4'], UPLOAD['warn_below_months']
    dated = settings is not None and settings.check_start and check_start_problem(report, settings) is None
    steps = {1: (True, 'Runs on any length.')}

    def needs(length, columns, by_date=False):
        missing = [c for c in columns if c]          # each entry is a message when that data is missing, else ''
        if not by_date and months < length:
            return False, f"Needs at least {length} months of data (this upload has {months:.1f})."
        return (False, missing[0]) if missing else (True, '')

    steps[2] = needs(min2, ['' if (has['items'] or has['state']) else "Add 'items' or 'state' to tell producing from non-producing hours."])
    steps[3] = needs(min2, ['' if has['state'] else "Add 'state' to compare each hour with the machine's usual level for that state."])
    steps[4] = needs(min4, ['' if has['state'] else "Add 'state' so the expected-energy model knows what the machine was doing."], dated)
    if steps[4][0] and months < warn:
        steps[4] = (True, f"Warning: thresholds rest on little data ({months:.1f} months; {warn} or more recommended).")
    if steps[4][0] and not (has['stop_reason'] or has['product']):
        steps[4] = (True, (steps[4][1] + ' ' if steps[4][1] else '') +
                    "Without 'stop_reason' or 'product', flags cannot be explained and are marked not checkable.")
    earlier = [s for s in (2, 3, 4) if steps[s][0]]
    steps[5] = (bool(earlier), '' if 4 in earlier else
                ('Ranks on steps 2 and 3 only, because step 4 did not run.' if earlier else 'Needs at least one of steps 2 to 4.'))
    steps['forecast'] = needs(min4, [], dated)
    return steps


def apply_mapping(data, mapping):
    """Add the standard state category and the non-production flag (counts decide when given, as for Company A)."""
    data = data.copy()
    if 'state' in data:
        data['state_category'] = data['state'].map(mapping)
    if 'items' in data and data['items'].notna().any():
        data['is_non_production'] = data['items'].fillna(0) == 0
    elif 'state_category' in data:
        data['is_non_production'] = data['state_category'].isin(NON_PRODUCTION_CATEGORIES)
    return data
