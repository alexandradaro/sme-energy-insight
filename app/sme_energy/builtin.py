"""Built-in examples (Companies A and B): step results computed once and saved, so the online app does not retrain.

`tools/build_builtin_results.py` computes them with run_study (the code the reproduction test checks against the
notebooks) and saves them in app/builtin/. The app loads the saved file; if it is missing, it computes the results.
`tests/test_builtin_results.py` checks that the saved files equal a fresh computation.
"""
import pickle
from pathlib import Path

from .pipeline import run_study

BUILTIN_DIR = Path(__file__).resolve().parents[1] / 'builtin'

# Columns the pages use from the hourly test-period table (the rest are not needed to show the results)
CHECKED_COLUMNS = ['asset', 'hour_utc', 'hour_local', 'state', 'energy_kwh', 'expected_kwh', 'residual_kwh',
                   'threshold_kwh', 'flagged', 'event_id', 'Group', 'Reason', 'candidate', 'candidate_excess_kwh',
                   'explained_excess_kwh', 'inconsistent_records', 'machine_label']


def compute_study_results(company, root=None):
    """The study example's step results, in the form the pages use, without the large intermediate objects."""
    res = run_study(company, root)
    checked = res['step4']['checked'][CHECKED_COLUMNS].copy()
    step4 = {'checked': checked, 'events': res['step4']['events'], 'thresholds': res['step4']['thresholds']}
    step3 = {k: v for k, v in res['step3'].items() if k != 'hours'}
    step2 = {k: v for k, v in res['step2'].items() if k != 'hours'}
    return {'source': company, 'is_upload': False, 'weeks': res['weeks'], 'checked': checked,
            'step1': res['step1'], 'step2': step2, 'step3': step3, 'step4': step4, 'step5': res['step5'],
            'steps': {i: (True, '') for i in (1, 2, 3, 4, 5)},
            'period': f"Test period {checked['hour_local'].min():%d %b %Y} to {checked['hour_local'].max():%d %b %Y}",
            'warnings': []}


def builtin_path(company):
    return BUILTIN_DIR / f'company_{company}.pkl'


def load_study_results(company):
    """Saved results if present (the online app), otherwise computed now."""
    path = builtin_path(company)
    if path.exists():
        with open(path, 'rb') as handle:
            return pickle.load(handle)
    return compute_study_results(company)
