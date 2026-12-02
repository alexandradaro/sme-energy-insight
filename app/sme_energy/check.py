"""Step 1: data check (coverage, suspect values, production records inconsistent with machine state)."""
import pandas as pd

from .config import INCONSISTENT_LABEL, MIN_AUTOMATIC_HOURS_FOR_CHECK
from .data import month_of


def coverage(grid, frame, working_days_only):
    """Valid hours as a share of possible hours, per machine and month."""
    possible = grid[grid['is_working_day'] == 1] if working_days_only else grid
    table = pd.DataFrame({
        'Possible hours': possible.groupby(['asset', month_of(possible['hour_local'])]).size(),
        'Valid hours': frame.groupby(['asset', month_of(frame['hour_local'])]).size(),
    }).fillna(0).astype(int)
    table['Coverage (%)'] = table['Valid hours'] / table['Possible hours'] * 100
    table.index.names = ['Machine', 'Month']
    return table


def suspect_hours(frame):
    """Hours containing at least one suspect value (more than 3 x the machine's learning-period 99.99th percentile)."""
    if 'suspect_records' not in frame:
        return pd.DataFrame(columns=['Hours with suspect values'])
    part = frame[frame['suspect_records'] > 0]
    table = part.groupby(['asset', month_of(part['hour_local'])]).size().to_frame('Hours with suspect values')
    table.index.names = ['Machine', 'Month']
    return table


def records_check(frame, state):
    """Machine-months where hours in a production state have no items and no cycle time (notebook 08).

    Labelled 'production records inconsistent with machine state'. Two explanations are possible:
    the counter was not recording, or the machine was idling in that state without producing.
    """
    part = frame[frame['state'] == state]
    table = part.groupby(['asset', month_of(part['hour_local'])]).agg(
        period=('split', 'first'),
        state_hours=('energy_kwh', 'size'),
        hours_with_items=('items_per_min', lambda s: int((s > 0).sum())),
        hours_with_cycle_time=('cycle_time_mean', lambda s: int((s > 0).sum())),
        mean_energy_kwh=('energy_kwh', 'mean'))
    table['inconsistent'] = ((table['state_hours'] >= MIN_AUTOMATIC_HOURS_FOR_CHECK)
                             & (table['hours_with_items'] == 0) & (table['hours_with_cycle_time'] == 0))
    table.index.names = ['Machine', 'Month']
    return table


def run_step1(grid, frame, cfg):
    out = {'coverage': coverage(grid, frame, cfg['working_days_only']), 'suspect': suspect_hours(frame),
           'records_check': None, 'inconsistent_months': pd.MultiIndex.from_tuples([], names=['asset', 'month']),
           'label': INCONSISTENT_LABEL}
    if cfg.get('records_check_state'):
        table = records_check(frame, cfg['records_check_state'])
        out['records_check'] = table
        out['inconsistent_months'] = table[table['inconsistent']].index.rename(['asset', 'month'])
    return out


RECORDING_STATE_SHARE = 0.5     # a state 'records items' on a machine if, in its 75th-percentile month, at least half its hours have items
RECORDING_MONTH_QUANTILE = 0.75


def records_check_upload(frame, mapping):
    """Uploads: machine-months where a production state that normally records items has none (notebook 08, generalised).

    A production-category state is checked on a machine only if the 75th percentile, over its months with 20 or more
    hours in that state, of the share of those hours with items or a cycle time is at least one half (author's decision,
    2 December 2026; replaces 'in at least one month' and then 'in the median month'). This tolerates a fault that
    covers up to three quarters of the months. Company A: automatic production qualifies on every machine (0.97 or
    above), manual production on none (0.15 or below), so the check finds Machine 6 for June to August 2022, as
    notebook 08 did, in both the example file and the full data.
    """
    if 'items_per_min' not in frame or 'state' not in frame:
        return None
    production_states = [s for s, c in mapping.items() if c == 'production']
    part = frame[frame['state'].isin(production_states)].copy()
    if part.empty:
        return None
    cycle = part['cycle_time_mean'] if 'cycle_time_mean' in part else pd.Series(0.0, index=part.index)
    part['recorded'] = (part['items_per_min'] > 0) | (cycle > 0)
    part['month'] = month_of(part['hour_local'])
    table = part.groupby(['asset', 'state', 'month']).agg(
        period=('split', 'first'), state_hours=('energy_kwh', 'size'), hours_with_records=('recorded', 'sum'),
        mean_energy_kwh=('energy_kwh', 'mean'))
    share = table['hours_with_records'] / table['state_hours']
    eligible = share.where(table['state_hours'] >= MIN_AUTOMATIC_HOURS_FOR_CHECK).groupby(level=['asset', 'state']).quantile(RECORDING_MONTH_QUANTILE) >= RECORDING_STATE_SHARE
    table['checked_state'] = [bool(eligible.get((a, s), False)) for a, s, _ in table.index]
    table['inconsistent'] = (table['checked_state'] & (table['state_hours'] >= MIN_AUTOMATIC_HOURS_FOR_CHECK)
                             & (table['hours_with_records'] == 0))
    table.index.names = ['Machine', 'State', 'Month']
    return table
