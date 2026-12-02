"""Preparing an upload (build task 5): hourly machine data in the same form notebook 04 produced for A and B.

Rules follow notebook 04 unless noted:
- an hour has a target only if at least 75% of its intervals are present (A: 9 of 12; B: 45 of 60); never filled with zero;
- hourly energy = mean power over the hour's intervals x 1 h;
- impossible readings: above the maximum power entered for the machine, or else above 10 x its learning-period
  99.99th percentile, are removed and listed (notebook 04 used fixed limits found in data exploration);
- suspect values: interval power above 3 x the machine's learning-period 99.99th percentile, counted and kept;
- 24/7 plants: every hour between a machine's first and last record (as Company A);
  shift plants: only shift hours, analysed on working days only (as Company B);
- one share column per state label, the dominant state, hours since a gap and time in state (as notebook 04);
- the split by date follows the plan: checking period = last ceil(months / 4) calendar months; start period =
  first floor(learning months / 3) months (at least 1); every later learning month is one out-of-fold window.
  If the user sets 'checked period starts on' (and at least 3 months come before it), the checked period starts on
  that date instead and the learning period is everything before it.
All data stay in memory.
"""
import math
import re

import numpy as np
import pandas as pd

from .template import NON_PRODUCTION_CATEGORIES, check_start_problem, holiday_dates

MIN_COVERAGE = 0.75
SUSPECT_MULTIPLE, SUSPECT_QUANTILE = 3, 0.9999
IMPOSSIBLE_MULTIPLE = 10                   # without a typed maximum, readings above 10 x the 99.99th percentile are removed
SHUTDOWN_PRODUCTIVE_SHARE = 0.10          # a day with under 10% productive machine-hours is a non-production day
EDGE_DAYS = 7                              # inferred shutdowns may not touch the first or last week of the data
SHUTDOWN_MIN_WORKING_DAYS = 5             # at least 5 such working days in a row (a working week) make a shutdown


def slug(label):
    return re.sub(r'[^a-z0-9]+', '_', str(label).lower()).strip('_') or 'state'


# ---------------------------------------------------------------- split by date

def split_months(months):
    """Split a sorted list of calendar months into start, out-of-fold windows and checking months."""
    n = len(months)
    n_check = math.ceil(n / 4)
    learning = months[:n - n_check]
    n_start = max(1, len(learning) // 3)
    return {'start': learning[:n_start], 'folds': learning[n_start:], 'check': months[n - n_check:]}


# ---------------------------------------------------------------- hourly aggregation

def hourly_from_intervals(data, interval_minutes, state_labels):
    data = data.copy()
    data['hour_utc'] = data['timestamp'].dt.tz_convert('UTC').dt.floor('h')
    group = data.groupby(['machine', 'hour_utc'])
    hourly = group.agg(records=('power_kw', 'count'), mean_power_kw=('power_kw', 'mean'),
                       suspect_records=('is_suspect', 'sum'))
    if 'items' in data and data['items'].notna().any():
        hourly['items_per_min'] = group['items'].mean() / interval_minutes
    if 'cycle_time' in data and data['cycle_time'].notna().any():
        hourly['cycle_time_mean'] = data[data['cycle_time'] > 0].groupby(['machine', 'hour_utc'])['cycle_time'].mean()
        hourly['cycle_time_mean'] = hourly['cycle_time_mean'].fillna(0)
    for label in state_labels:
        hourly[f'state_{slug(label)}_share'] = (data['state'] == label).groupby([data['machine'], data['hour_utc']]).mean()
    if 'stop_reason' in data and data['stop_reason'].notna().any():
        with_reason = data[data['stop_reason'].notna()]
        hourly['reason_minutes'] = with_reason.groupby(['machine', 'hour_utc']).size() * interval_minutes
        hourly['reason_minutes'] = hourly['reason_minutes'].fillna(0)
        top = with_reason.groupby(['machine', 'hour_utc', 'stop_reason']).size().rename('n').reset_index()
        top = top.sort_values(['machine', 'hour_utc', 'n'], ascending=[True, True, False]).drop_duplicates(['machine', 'hour_utc'])
        hourly['main_reason'] = top.set_index(['machine', 'hour_utc'])['stop_reason']
    if 'product' in data and data['product'].notna().any():
        with_product = data[data['product'].notna()]
        top = with_product.groupby(['machine', 'hour_utc', 'product']).size().rename('n').reset_index()
        top = top.sort_values(['machine', 'hour_utc', 'n'], ascending=[True, True, False]).drop_duplicates(['machine', 'hour_utc'])
        hourly['product'] = top.set_index(['machine', 'hour_utc'])['product']
    return hourly.reset_index().rename(columns={'machine': 'asset'})


def hour_grid(hourly, settings):
    """Every hour (24/7) or every shift hour (shifts) in each machine's span, so gaps are explicit."""
    tz = settings.timezone
    frames = []
    for asset, group in hourly.groupby('asset'):
        if settings.working_pattern == 'shifts':
            local = group['hour_utc'].dt.tz_convert(tz)
            days = pd.date_range(local.min().normalize().tz_localize(None), local.max().normalize().tz_localize(None), freq='D')
            hours = [day + pd.Timedelta(hours=h) for day in days for h in range(settings.shift_start_hour, settings.shift_end_hour)]
            index = pd.DatetimeIndex(hours).tz_localize(tz, ambiguous='NaT', nonexistent='NaT').dropna().tz_convert('UTC')
        else:
            index = pd.date_range(group['hour_utc'].min(), group['hour_utc'].max(), freq='h')
        frames.append(group.set_index('hour_utc').reindex(index).rename_axis('hour_utc').reset_index().assign(asset=asset))
    grid = pd.concat(frames, ignore_index=True)
    grid['records'] = grid['records'].fillna(0).astype(int)
    grid['suspect_records'] = grid['suspect_records'].fillna(0).astype(int)
    return grid


# ---------------------------------------------------------------- calendar and shutdowns

def infer_shutdowns(grid, settings, holidays):
    """Runs of at least 5 working days with under 10% productive machine-hours, extended over adjoining days off.

    Runs that touch the first or last 7 days of the data are ignored (author's decision, 2 December 2026): low activity
    there is more likely the start or end of recording than a planned shutdown.
    """
    if 'productive' not in grid:
        return []
    valid = grid[grid['energy_kwh'].notna()]
    share = valid.groupby('date_local')['productive'].mean()
    working = set(settings.working_days) if settings.working_pattern == 'shifts' else {0, 1, 2, 3, 4}
    days = pd.date_range(grid['date_local'].min(), grid['date_local'].max(), freq='D')
    is_day_off = pd.Series([d.dayofweek not in working or d.date() in holidays for d in days], index=days)
    low = pd.Series([share.get(d, 0.0) < SHUTDOWN_PRODUCTIVE_SHARE for d in days], index=days)

    periods, run = [], []
    for day in days:
        if is_day_off[day]:
            if run:
                run.append(day)       # days off inside or right after a run belong to it
            continue
        if low[day]:
            run.append(day)
        else:
            periods.append(run)
            run = []
    periods.append(run)

    shutdowns = []
    for run in periods:
        working_days = [d for d in run if not is_day_off[d]]
        if len(working_days) >= SHUTDOWN_MIN_WORKING_DAYS:
            start, end = run[0], max(working_days)
            while start - pd.Timedelta(days=1) in is_day_off.index and is_day_off[start - pd.Timedelta(days=1)]:
                start -= pd.Timedelta(days=1)
            while end + pd.Timedelta(days=1) in is_day_off.index and is_day_off[end + pd.Timedelta(days=1)]:
                end += pd.Timedelta(days=1)
            if start < days[0] + pd.Timedelta(days=EDGE_DAYS) or end > days[-1] - pd.Timedelta(days=EDGE_DAYS):
                continue
            shutdowns.append((start.date(), end.date()))
    return shutdowns


def add_calendar(grid, settings, holidays, shutdowns):
    local = grid['hour_utc'].dt.tz_convert(settings.timezone)
    dates = local.dt.date
    working = set(settings.working_days) if settings.working_pattern == 'shifts' else {0, 1, 2, 3, 4}
    grid['hour_local'] = local
    grid['date_local'] = pd.to_datetime(dates)
    grid['hour_of_day'] = local.dt.hour
    grid['day_of_week'] = local.dt.dayofweek
    grid['month'] = local.dt.month
    grid['is_weekend'] = (~local.dt.dayofweek.isin(working)).astype(int)
    grid['is_public_holiday'] = pd.Series(dates).isin(set(holidays)).astype(int).values
    in_shutdown = pd.Series(False, index=grid.index)
    for start, end in shutdowns:
        in_shutdown |= (grid['date_local'] >= pd.Timestamp(start)) & (grid['date_local'] <= pd.Timestamp(end))
    grid['is_shutdown'] = in_shutdown.astype(int)
    grid['is_working_day'] = ((grid['is_weekend'] == 0) & (grid['is_public_holiday'] == 0) & (grid['is_shutdown'] == 0)).astype(int)
    return grid


def add_timing_context(grid, share_cols):
    """Hours since the last hour without a target, the dominant state and its run length (notebook 04)."""
    grid = grid.sort_values(['asset', 'hour_utc']).reset_index(drop=True)
    has_target = grid['energy_kwh'].notna()
    gap_block = (~has_target).groupby(grid['asset']).cumsum()
    grid['hours_since_gap'] = has_target.groupby([grid['asset'], gap_block]).cumsum().where(has_target)
    if share_cols:
        dominant = grid[share_cols].fillna(-1).idxmax(axis=1).where(has_target)
        new_run = (dominant != dominant.groupby(grid['asset']).shift()) | dominant.isna()
        run_id = new_run.groupby(grid['asset']).cumsum()
        grid['dominant_status'] = dominant
        grid['dominant_status_run_hours'] = grid.groupby(['asset', run_id]).cumcount().add(1).where(has_target)
    return grid


# ---------------------------------------------------------------- the whole preparation

def prepare_upload(data, report, settings, mapping):
    """Hourly frame for the analysis steps, plus a summary of what was done.

    data: interval rows after validation and state mapping (template.apply_mapping).
    """
    interval = report.interval_minutes
    per_hour = 60 / interval
    labels = report.state_labels
    data = data[data['energy_kwh'].notna()].copy()

    # Calendar months and the split by date: the user's 'checked period starts on' date if usable, else the split rule
    local_month = data['timestamp'].dt.tz_localize(None).dt.to_period('M')
    months = sorted(local_month.unique())
    check_start_message = check_start_problem(report, settings)
    check_start = None
    if settings.check_start and check_start_message is None:
        check_start = pd.Timestamp(settings.check_start).tz_localize(settings.timezone)
        before = data['timestamp'] < check_start
        learning_list = sorted(local_month[before].unique())
        n_start = max(1, len(learning_list) // 3)
        split = {'start': learning_list[:n_start], 'folds': learning_list[n_start:],
                 'check': sorted(local_month[~before].unique())}
    else:
        split = split_months(months)

    def learning_mask(frame_month, timestamps):
        if check_start is not None:
            return (timestamps < check_start).to_numpy()
        return frame_month.isin(set(split['start'] + split['folds'])).to_numpy()

    # Impossible readings: above the typed maximum power, or else above 10 x the machine's learning-period
    # 99.99th percentile. They are removed and listed in step 1.
    p9999 = data[learning_mask(local_month, data['timestamp'])].groupby('machine')['power_kw'].quantile(SUSPECT_QUANTILE)
    rule_limit = data['machine'].map(p9999 * IMPOSSIBLE_MULTIPLE)
    typed_limit = data['machine'].map({m: v for m, v in settings.max_power_kw.items() if v and v > 0})
    limit = typed_limit.where(typed_limit.notna(), rule_limit)
    impossible = data['power_kw'] > limit
    excluded = data.loc[impossible, ['machine', 'timestamp', 'power_kw']].assign(
        limit_kw=limit[impossible],
        rule=np.where(typed_limit[impossible].notna(), 'Above the maximum power entered',
                      f'Above {IMPOSSIBLE_MULTIPLE} x the learning-period 99.99th percentile'))
    data, local_month = data[~impossible].copy(), local_month[~impossible]

    # Suspect values: learning-period threshold per machine, flagged and kept (notebook 04)
    learning_rows = learning_mask(local_month, data['timestamp'])
    threshold = data[learning_rows].groupby('machine')['power_kw'].quantile(SUSPECT_QUANTILE) * SUSPECT_MULTIPLE
    data['is_suspect'] = data['power_kw'] > data['machine'].map(threshold)

    hourly = hourly_from_intervals(data, interval, labels)
    grid = hour_grid(hourly, settings)
    valid = grid['records'] >= MIN_COVERAGE * per_hour
    grid['coverage'] = grid['records'] / per_hour
    grid['energy_kwh'] = grid['mean_power_kw'].where(valid)
    context = [c for c in grid.columns if c.endswith('_share') or c in ('items_per_min', 'cycle_time_mean')]
    grid[context] = grid[context].where(valid)

    share_cols = [f'state_{slug(label)}_share' for label in labels]
    label_of = {f'state_{slug(label)}_share': label for label in labels}
    grid = add_timing_context(grid, share_cols)
    grid['state'] = grid['dominant_status'].map(label_of) if share_cols else np.nan

    # Non-production hours: no items when counts are given (Company A), else a non-production state (Company B)
    category = grid['state'].map(mapping) if share_cols else pd.Series(np.nan, index=grid.index)
    if 'items_per_min' in grid:
        grid['is_non_production'] = (grid['items_per_min'] == 0) & grid['energy_kwh'].notna()
        grid['productive'] = grid['items_per_min'] > 0
    elif share_cols:
        grid['is_non_production'] = category.isin(NON_PRODUCTION_CATEGORIES) & grid['energy_kwh'].notna()
        grid['productive'] = category.isin(['production', 'production_related'])
    else:
        grid['is_non_production'] = False
    grid['state_category'] = category

    start, end = report.start, report.end
    holidays = holiday_dates(settings, start, end)
    grid['date_local'] = pd.to_datetime(grid['hour_utc'].dt.tz_convert(settings.timezone).dt.date)
    shutdowns = list(settings.planned_shutdowns) or infer_shutdowns(grid, settings, holidays)
    grid = add_calendar(grid, settings, holidays, shutdowns)

    grid['month_period'] = grid['hour_local'].dt.tz_localize(None).dt.to_period('M')
    if check_start is not None:
        checked = (grid['hour_local'] >= check_start).to_numpy()
        grid['split'] = np.where(checked, 'check', np.where(grid['month_period'].isin(split['start']), 'start', 'fold'))
    else:
        grid['split'] = np.select([grid['month_period'].isin(split['start']), grid['month_period'].isin(split['folds'])],
                                  ['start', 'fold'], default='check')
    grid['is_learning'] = grid['split'].isin(['start', 'fold'])
    grid['is_checked'] = grid['split'] == 'check'

    summary = {
        'months': [str(m) for m in months], 'start_months': [str(m) for m in split['start']],
        'fold_months': [str(m) for m in split['folds']], 'check_months': [str(m) for m in split['check']],
        'fold_windows': [(m.start_time.strftime('%Y-%m-%d'),
                          min((m + 1).start_time, check_start.tz_localize(None) if check_start is not None else (m + 1).start_time)
                          .strftime('%Y-%m-%d')) for m in split['folds']],
        'check_start': check_start.date() if check_start is not None else None,
        'check_start_message': check_start_message,
        'excluded': excluded.reset_index(drop=True),
        'holidays': holidays, 'shutdowns': shutdowns,
        'shutdowns_inferred': not settings.planned_shutdowns,
        'suspect_threshold_kw': threshold.round(3).to_dict(),
        'grid_hours': len(grid), 'valid_hours': int(grid['energy_kwh'].notna().sum()),
        'state_columns': share_cols,
    }
    return grid, summary


def analysis_frame(grid, settings):
    """Valid hours used by the analysis steps (shift plants: working days only, as Company B)."""
    rows = grid['energy_kwh'].notna()
    if settings.working_pattern == 'shifts':
        rows &= grid['is_working_day'] == 1
    return grid[rows].reset_index(drop=True)
