"""Loading the built-in examples (Companies A and B) from notebook 04's prepared files."""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .config import STUDY, STATE_LABELS, project_root


def feature_sets(root: Path | None = None) -> dict:
    root = root or project_root()
    return json.load(open(root / 'prepared' / 'feature_sets.json'))


def load_grid(company: str, root: Path | None = None) -> pd.DataFrame:
    """Full hourly grid, as written by notebook 04."""
    root = root or project_root()
    grid = pd.read_parquet(root / 'prepared' / STUDY[company]['file'])
    return grid.sort_values(['asset', 'hour_utc']).reset_index(drop=True)


def load_study(company: str, root: Path | None = None) -> pd.DataFrame:
    """Valid hours used by notebooks 07 and 08, with the columns the steps need.

    Adds: state (label of the dominant state), is_non_production, is_learning, is_checked, forecast_complete.
    The learning period is the study's training period; the checked period is its test period.
    The validation period is not used by any step (it was used only for tuning in notebook 07).
    """
    cfg = STUDY[company]
    grid = load_grid(company, root)
    rows = grid['energy_kwh'].notna()
    if cfg['working_days_only']:
        rows &= grid['is_working_day'] == 1
    frame = grid[rows].reset_index(drop=True)

    fs = feature_sets(root)[company]
    frame['state'] = frame['dominant_status'].map(STATE_LABELS)
    frame['forecast_complete'] = frame[fs['forecasting_features']].notna().all(axis=1)
    frame['is_learning'] = (frame['split'] == 'train').to_numpy()
    frame['is_checked'] = (frame['split'] == 'test').to_numpy()

    if cfg['non_production'] == 'no_items':
        frame['is_non_production'] = (frame['items_per_min'] == 0).to_numpy()
    else:
        frame['is_non_production'] = frame['dominant_status'].isin(cfg['non_production_states']).to_numpy()
    return frame


def detection_features(company: str, root: Path | None = None) -> list[str]:
    return feature_sets(root)[company]['detection_features']


def month_of(series: pd.Series) -> pd.Series:
    return series.dt.tz_localize(None).dt.to_period('M')


def machine_labels(checked: pd.DataFrame, group_small: bool, min_hours: int) -> np.ndarray:
    """Machine label for reporting; machines with too few checked hours are grouped (Company B rule)."""
    if not group_small:
        return checked['asset'].astype(str).to_numpy()
    counts = checked.groupby('asset').size()
    reported = counts[counts >= min_hours].index
    return np.where(checked['asset'].isin(reported), checked['asset'].astype(str), 'Other machines')
