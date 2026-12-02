"""Build the template example files from the raw Company A and B data (Atzeni et al., 2023).

Output: app/examples/template_blank.csv, company_A_example.csv, company_B_example.csv
The examples are aggregated to 15-minute intervals so they are small enough to download and upload.
Run from the app folder:  python tools/make_examples.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

APP = Path(__file__).resolve().parents[1]
ROOT = APP.parent
sys.path.insert(0, str(APP))
from sme_energy.template import blank_template, COLUMN_NAMES   # noqa: E402

OUT = APP / 'examples'
TZ = 'Europe/Rome'
INTERVAL = '15min'

# Same rules as notebook 04
ERROR_LIMIT_KW = {'A': 1_000_000, 'B': 1_000}
A_STATES = {1.0: 'Manual production', 2.0: 'Automatic production', 3.0: 'Alarm'}
A_LABELLED_MACHINES = [2, 3, 5]
SUBSET_TO_MAIN_ASSET = {0: 5, 1: 3, 2: 2}    # notebook 03; applied in notebook 04
B_REASONS = {'loading_time': 'Loading', 'tooling_time': 'Tooling', 'maintenance_time': 'Maintenance',
             'support_time': 'Support (repair)'}

# Example periods (local dates): A about 7 months (no length warning), B about 5.5 months (4-6 month warning)
PERIODS = {'A': ('2022-04-01', '2022-10-28'), 'B': ('2022-06-01', '2022-11-17')}


def most_frequent(frame, keys, column):
    counts = frame.dropna(subset=[column]).groupby(keys + [column]).size().rename('n').reset_index()
    counts = counts.sort_values(keys + ['n'], ascending=[True] * len(keys) + [False])
    return counts.drop_duplicates(keys).set_index(keys)[column]


def in_period(local, company):
    start, end = PERIODS[company]
    return (local >= pd.Timestamp(start, tz=TZ)) & (local < pd.Timestamp(end, tz=TZ))


def company_a():
    raw = pd.read_csv(ROOT / 'company_A.csv')
    raw['ts'] = pd.to_datetime(raw['ts'], utc=True)
    raw = raw[(raw['ts'].dt.second == 0) & (raw['ts'].dt.minute % 5 == 0)]        # regular 5-minute records
    raw = raw[raw['power_avg'] <= ERROR_LIMIT_KW['A']]
    raw['local'] = raw['ts'].dt.tz_convert(TZ)
    raw = raw[in_period(raw['local'], 'A')].copy()
    raw['timestamp'] = raw['local'].dt.floor(INTERVAL)
    raw['state'] = raw['status'].map(A_STATES)
    keys = ['asset', 'timestamp']

    out = raw.groupby(keys).agg(power_kw=('power_avg', 'mean'), items=('items', 'sum'))
    out['cycle_time'] = raw[raw['cycle_time'] > 0].groupby(keys)['cycle_time'].mean()
    out['state'] = most_frequent(raw, keys, 'state')

    labels = pd.read_csv(ROOT / 'company_A_labelled_subset.csv')
    labels['ts'] = pd.to_datetime(labels['ts'], utc=True)
    labels['asset'] = labels['asset'].map(SUBSET_TO_MAIN_ASSET)          # the subset numbers machines differently
    labels = labels[labels['asset'].isin(A_LABELLED_MACHINES)].copy()
    labels['timestamp'] = labels['ts'].dt.tz_convert(TZ).dt.floor(INTERVAL)
    labels['product'] = 'Product ' + labels['product'].astype(int).astype(str)
    out['product'] = most_frequent(labels, keys, 'product')
    return finish(out)


def company_b():
    raw = pd.read_csv(ROOT / 'company_B.csv')
    raw['ts'] = pd.to_datetime(raw['ts'], utc=True)
    raw = raw[raw['power_avg'] <= ERROR_LIMIT_KW['B']]
    raw['local'] = raw['ts'].dt.tz_convert(TZ)
    raw = raw[in_period(raw['local'], 'B')].copy()
    raw['timestamp'] = raw['local'].dt.floor(INTERVAL)
    keys = ['asset', 'timestamp']

    sums = raw.groupby(keys)[list(B_REASONS) + ['alarm_time']].sum()
    out = raw.groupby(keys).agg(power_kw=('power_avg', 'mean'))
    out['state'] = most_frequent(raw, keys, 'status')
    reason = sums[list(B_REASONS)].idxmax(axis=1).map(B_REASONS)
    has_reason = sums[list(B_REASONS)].sum(axis=1) > 0
    out['stop_reason'] = np.where(has_reason, reason,
                                  np.where(sums['alarm_time'] > 0, 'Alarm, no single reason recorded', ''))
    return finish(out)


def finish(out):
    out = out.reset_index().rename(columns={'asset': 'machine'})
    out['machine'] = 'Machine ' + out['machine'].astype(str)
    out['timestamp'] = out['timestamp'].map(lambda t: t.isoformat())
    out['power_kw'] = out['power_kw'].round(4)
    if 'cycle_time' in out:
        out['cycle_time'] = out['cycle_time'].round(2)
    return out[[c for c in COLUMN_NAMES if c in out.columns]]


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    blank_template().to_csv(OUT / 'template_blank.csv', index=False)
    for company, build in [('A', company_a), ('B', company_b)]:
        frame = build()
        path = OUT / f'company_{company}_example.csv'
        frame.to_csv(path, index=False)
        print(f"{path.name}: {len(frame):,} rows, {frame['machine'].nunique()} machines, "
              f"{path.stat().st_size / 1e6:.1f} MB")
