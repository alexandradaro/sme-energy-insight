"""Settings for the built-in examples (the study's settings from notebooks 05 to 08) and for uploads.

Values here are copied from the saved results of notebooks 07 and 08. tests/test_reproduction.py checks
that they still match those files.
"""
from pathlib import Path

RANDOM_STATE = 42

# Shared by every configuration (notebooks 07 and 08)
MIN_RESIDUALS_FOR_MACHINE_THRESHOLD = 100   # below this, a machine gets the pooled threshold
STATE_RULE_MIN_HOURS = 30                   # below this, a machine-state uses the machine-level percentile
BEST_PRACTICE_QUANTILE = 0.25               # best demonstrated level: 25th percentile of reference non-production energy
RECURRING_MIN_DAYS = 3                      # same machine and start hour on at least this many days
START_UP_WINDOW_HOURS = 2
MIN_REPORTED_HOURS = 200                    # machines with fewer checked hours are grouped as 'Other machines' (Company B)
MIN_AUTOMATIC_HOURS_FOR_CHECK = 20
FALSE_ALARM_LIMIT_PCT = 2.0
CANDIDATE_GROUPS = ['Unexplained', 'Not checkable']
INCONSISTENT_LABEL = 'Production records inconsistent with machine state'

MAX_XGB_THREADS = 4     # measured: for data of this size, more threads only add overhead (DESIGN_DECISIONS H3)


def cgroup_cpu_limit(cpu_max=None, cfs_quota=None, cfs_period=None):
    """Processors allowed by a Linux CPU quota, from cgroup v2 ('cpu.max': "200000 100000" or "max 100000") or
    cgroup v1 ('cpu.cfs_quota_us' and 'cpu.cfs_period_us', quota -1 = no limit). None when there is no limit."""
    import math
    try:
        if cpu_max:
            quota, period = cpu_max.split()[:2]
            if quota != 'max':
                return max(1, math.ceil(int(quota) / int(period)))
        if cfs_quota and cfs_period and int(cfs_quota) > 0:
            return max(1, math.ceil(int(cfs_quota) / int(cfs_period)))
    except ValueError:
        pass
    return None


def _read(path):
    try:
        return open(path).read().strip()
    except OSError:
        return None


def available_cpus():
    """Processors this process may actually use.

    os.cpu_count() can report the host's processors inside a container (such as Streamlit Community Cloud) that is
    limited to one or two; XGBoost would then start far too many threads. Reads the affinity mask and both kinds of
    Linux CPU quota. On an ordinary computer this equals os.cpu_count().
    """
    import os
    count = os.cpu_count() or 1
    if hasattr(os, 'sched_getaffinity'):
        count = min(count, len(os.sched_getaffinity(0)))
    limit = cgroup_cpu_limit(_read('/sys/fs/cgroup/cpu.max'), _read('/sys/fs/cgroup/cpu/cpu.cfs_quota_us'),
                             _read('/sys/fs/cgroup/cpu/cpu.cfs_period_us'))
    return max(1, min(count, limit) if limit else count)


XGB_THREADS = min(available_cpus(), MAX_XGB_THREADS)
XGB_FIXED = dict(tree_method='hist', learning_rate=0.05, subsample=0.8, colsample_bytree=0.8,
                 n_jobs=XGB_THREADS, random_state=RANDOM_STATE)

STATE_LABELS = {'status_1_share': 'Manual production', 'status_2_share': 'Automatic production', 'status_3_share': 'Alarm',
                'production_share': 'Production', 'machineon_share': 'MachineOn', 'standby_share': 'Standby',
                'loading_share': 'Loading', 'tooling_share': 'Tooling', 'alarm_share': 'Alarm'}

REASON_LABELS_B = {'alarm_loading_min': 'Alarm: loading', 'alarm_tooling_min': 'Alarm: tooling',
                   'alarm_maintenance_min': 'Alarm: maintenance', 'alarm_support_min': 'Alarm: support (repair)',
                   'alarm_other_min': 'Alarm without a single recorded reason'}

FIRST_CHECKS = {
    'Manual production': 'Check how the machine is operated in manual mode at these times (set-up, adjustments, running without output).',
    'Automatic production': 'Compare process settings, products and output in flagged hours with normal automatic hours.',
    'Production': 'Compare process settings, products and output in flagged hours with normal production hours.',
    'MachineOn': 'Check whether the machine is left switched on without producing before or after production.',
    'Standby': 'Check standby settings and whether the machine can be switched off when idle.',
    'Alarm': 'Check alarm handling: how long the machine stays powered while stopped.',
    'Loading': 'Check loading procedures and how long they keep the machine at high power.',
    'Tooling': 'Check tool-change procedures and how long they keep the machine at high power.'
}

# Built-in examples: the study's company-specific settings
STUDY = {
    'A': {
        'name': 'Company A',
        'file': 'company_A_hourly.parquet',
        'working_days_only': False,
        'break_each_day': False,
        'folds': [('2021-08-01', '2021-10-01'), ('2021-10-01', '2021-12-01'),
                  ('2021-12-01', '2022-02-01'), ('2022-02-01', '2022-04-01')],
        'xgb': {'objective': 'reg:absoluteerror', 'max_depth': 6, 'n_estimators': 300},
        'q': 0.99, 'k': 1,
        'state_rule_percentile': 0.975,
        'non_production': 'no_items',             # items_per_min == 0
        'reasons': None,
        'product_machines': [2, 3, 5],            # labelled machines (product recorded 1 to 21 Sep 2022)
        'not_checkable_without_context': True,
        'records_check_state': 'Automatic production',
        'group_small_machines': False,
        'forecast_dir': '05_company_A',
    },
    'B': {
        'name': 'Company B',
        'file': 'company_B_hourly.parquet',
        'working_days_only': True,
        'break_each_day': True,
        'folds': [('2022-03-01', '2022-04-01'), ('2022-04-01', '2022-05-01'),
                  ('2022-05-01', '2022-06-01'), ('2022-06-01', '2022-07-01')],
        'xgb': {'objective': 'reg:absoluteerror', 'max_depth': 6, 'n_estimators': 600},
        'q': 0.90, 'k': 3,
        'state_rule_percentile': 0.99,
        'non_production': 'idle_states',          # dominant state Standby, MachineOn or Alarm
        'non_production_states': ['standby_share', 'machineon_share', 'alarm_share'],
        'reasons': REASON_LABELS_B,
        'product_machines': None,
        'not_checkable_without_context': False,
        'records_check_state': None,
        'group_small_machines': True,
        'forecast_dir': '06_company_B',
    },
}

# Uploads: Company B's settings, fixed, no tuning (user decision 2026-12-02)
UPLOAD = {
    'xgb': {'objective': 'reg:absoluteerror', 'max_depth': 6, 'n_estimators': 600},
    'q': 0.90, 'k': 3,
    'state_rule_percentile': 0.99,
    'min_months_step_4': 4,
    'warn_below_months': 6,
    'min_months_steps_2_3': 2,
}


def project_root() -> Path:
    """Folder that holds prepared/ and results/ (the parent of app/)."""
    return Path(__file__).resolve().parents[2]
