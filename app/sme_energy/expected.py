"""Step 4: context-aware detection with the expected-energy model (notebooks 07 and 08).

The logic is the notebooks' logic, written once so the app and the tests use the same code.
"""
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from xgboost import XGBRegressor

from .config import (CANDIDATE_GROUPS, MIN_RESIDUALS_FOR_MACHINE_THRESHOLD, START_UP_WINDOW_HOURS, XGB_FIXED)


# ---------------------------------------------------------------- model and thresholds

def make_model(features, params):
    numeric = [f for f in features if f != 'asset']
    preprocess = ColumnTransformer([
        ('categorical', OneHotEncoder(handle_unknown='ignore', sparse_output=False), ['asset']),
        ('numeric', 'passthrough', numeric)
    ])
    return Pipeline([('preprocess', preprocess), ('model', XGBRegressor(**XGB_FIXED, **params))])


def fold_positions(frame, windows):
    """Expanding-window folds inside the learning period: fit on hours before each window, predict the window."""
    local = frame['hour_local'].dt.tz_localize(None)
    learning = frame['is_learning'].to_numpy()
    return [(np.where(learning & (local < start).to_numpy())[0],
             np.where(learning & ((local >= start) & (local < end)).to_numpy())[0]) for start, end in windows]


def fit_expected(frame, features, params, windows):
    """Out-of-fold residuals (for thresholds) and the final model's expected energy for every row."""
    oof = np.full(len(frame), np.nan)
    for fit_rows, check_rows in fold_positions(frame, windows):
        model = make_model(features, params).fit(frame.iloc[fit_rows][features], frame.iloc[fit_rows]['energy_kwh'])
        oof[check_rows] = np.clip(model.predict(frame.iloc[check_rows][features]), 0, None)
    oof_residual = frame['energy_kwh'].to_numpy() - oof

    learning = frame['is_learning'].to_numpy()
    model = make_model(features, params).fit(frame.loc[learning, features], frame.loc[learning, 'energy_kwh'])
    expected = np.clip(model.predict(frame[features]), 0, None)
    return expected, oof_residual, model


def machine_scale(frame):
    """Mean learning-period hourly energy per machine."""
    return frame[frame['is_learning']].groupby('asset')['energy_kwh'].mean()


def machine_quantile_thresholds(oof_residual, frame, q, min_residuals=MIN_RESIDUALS_FOR_MACHINE_THRESHOLD):
    """Per-machine quantile q of out-of-fold residuals.

    Returns (threshold per machine, residual count per machine, True where the pooled threshold was used).
    A machine with fewer than `min_residuals` residuals gets the pooled threshold: the company-wide quantile of
    residual / machine mean, times its own mean (as in notebooks 07 and 08).
    """
    residual = pd.Series(oof_residual, index=frame.index)
    scale = machine_scale(frame)
    counts = residual.groupby(frame['asset']).count().reindex(scale.index, fill_value=0)
    own = residual.groupby(frame['asset']).quantile(q).reindex(scale.index)
    pooled_ratio = (residual / frame['asset'].map(scale)).quantile(q)
    pooled = counts < min_residuals
    return own.where(~pooled, pooled_ratio * scale), counts, pooled


# ---------------------------------------------------------------- flagging

def sequence_breaks(frame, break_each_day):
    """True where a new run of consecutive hours starts (new machine, a gap, and for shift data each new day)."""
    breaks = (frame['asset'].ne(frame['asset'].shift()).to_numpy()
              | frame['hour_utc'].diff().ne(pd.Timedelta('1h')).to_numpy())
    if break_each_day:
        breaks |= frame['date_local'].ne(frame['date_local'].shift()).to_numpy()
    breaks[0] = True
    return breaks


def detect(values, thresholds, breaks, k):
    """Flag hours in runs of at least k consecutive hours above the threshold."""
    exceed = values > thresholds
    previous = np.r_[False, exceed[:-1]]
    run_id = np.cumsum(exceed & (breaks | ~previous))
    lengths = np.bincount(run_id[exceed], minlength=run_id.max() + 1)
    return exceed & (lengths[run_id] >= k)


def event_ids(flagged, breaks):
    previous = np.r_[False, flagged[:-1]]
    return np.where(flagged, np.cumsum(flagged & (breaks | ~previous)), 0)


# ---------------------------------------------------------------- explanation

def explain(checked, rows, cfg):
    """Explanation group and reason for one event (rows: positions in the checked-period frame).

    Order as in notebook 07: recorded stop reason, product change, start-up after a gap, then
    'Not checkable' (no recorded context) or 'Unexplained'.
    """
    event = checked.iloc[rows]
    machine = event['asset'].iloc[0]
    reasons = cfg.get('reasons')
    if reasons == 'upload':                     # uploads: recorded minutes with a stop reason, and the main reason
        if event['reason_minutes'].sum() > 0:
            return 'Explained', f"Stop reason: {event['main_reason'].dropna().mode().iloc[0]}"
    elif reasons:                               # Company B: alarm-reason minute columns
        minutes = event[list(reasons)].sum()
        if minutes.sum() > 0:
            return 'Explained', reasons[minutes.idxmax()]

    product_machines = cfg.get('product_machines')
    has_product = product_machines is not None and machine in product_machines and event['product'].notna().any()
    if has_product:
        neighbours = checked.iloc[max(rows[0] - 1, 0): rows[-1] + 2]
        products = neighbours.loc[neighbours['asset'] == machine, 'product'].dropna().unique()
        if len(products) > 1:
            return 'Explained', 'Product change'

    if event['hours_since_gap'].iloc[0] <= START_UP_WINDOW_HOURS:
        return 'Explained', 'Start-up after a gap'
    if cfg.get('not_checkable_without_context') and not has_product:
        return 'Not checkable', 'No recorded context'
    return 'Unexplained', 'Potential inefficiency'


# ---------------------------------------------------------------- the step

def run_step4(frame, features, cfg, inconsistent_months=None):
    """Expected energy, thresholds, flags, events and their explanation for the checked period.

    cfg needs: xgb, q, k, folds, break_each_day, and the explanation keys used by `explain`.
    inconsistent_months: (machine, month) pairs from step 1 whose flags are not counted as candidate excess.
    """
    expected, oof_residual, model = fit_expected(frame, features, cfg['xgb'], cfg['folds'])
    frame = frame.assign(expected_kwh=expected, residual_kwh=frame['energy_kwh'].to_numpy() - expected)

    thresholds, counts, pooled = machine_quantile_thresholds(oof_residual, frame, cfg['q'])
    checked = frame[frame['is_checked']].reset_index(drop=True)
    checked['threshold_kwh'] = checked['asset'].map(thresholds)
    breaks = sequence_breaks(checked, cfg['break_each_day'])
    flagged = detect(checked['residual_kwh'].to_numpy(), checked['threshold_kwh'].to_numpy(), breaks, cfg['k'])
    checked['flagged'] = flagged
    checked['event_id'] = event_ids(flagged, breaks)

    records = []
    checked['Group'], checked['Reason'] = 'Not flagged', ''
    for eid in np.unique(checked.loc[flagged, 'event_id']):
        rows = np.flatnonzero(checked['event_id'].to_numpy() == eid)
        group, reason = explain(checked, rows, cfg)
        checked.loc[rows, 'Group'], checked.loc[rows, 'Reason'] = group, reason
        event = checked.iloc[rows]
        records.append({
            'Machine': event['asset'].iloc[0],
            'Start (local)': event['hour_local'].iloc[0], 'End (local)': event['hour_local'].iloc[-1],
            'Hours': len(rows), 'Energy (kWh)': event['energy_kwh'].sum(),
            'Expected (kWh)': (event['energy_kwh'] - event['residual_kwh']).sum(),   # as in notebook 07 (float64)
            'Excess (kWh)': event['residual_kwh'].sum(),
            'Dominant state': event['state'].mode().iloc[0] if event['state'].notna().any() else '-',
            'Group': group, 'Reason': reason, 'event_id': eid
        })
    events = pd.DataFrame(records)

    checked['month'] = checked['hour_local'].dt.tz_localize(None).dt.to_period('M')
    if inconsistent_months is not None and len(inconsistent_months):
        checked['inconsistent_records'] = pd.MultiIndex.from_frame(checked[['asset', 'month']]).isin(inconsistent_months)
    else:
        checked['inconsistent_records'] = False
    inc = checked['inconsistent_records']
    checked['candidate'] = checked['flagged'] & checked['Group'].isin(CANDIDATE_GROUPS) & ~inc
    checked['candidate_excess_kwh'] = np.where(checked['candidate'], checked['residual_kwh'], 0.0)
    checked['inconsistent_excess_kwh'] = np.where(checked['flagged'] & inc, checked['residual_kwh'], 0.0)
    checked['explained_excess_kwh'] = np.where(checked['flagged'] & (checked['Group'] == 'Explained') & ~inc,
                                               checked['residual_kwh'], 0.0)

    threshold_table = pd.DataFrame({'Threshold (kWh)': thresholds, 'Out-of-fold residuals': counts,
                                    'Pooled threshold used': pooled})
    threshold_table.index.name = 'Machine'
    return {'checked': checked, 'events': events, 'thresholds': threshold_table,
            'oof_residual': oof_residual, 'frame': frame, 'breaks': breaks, 'model': model}
