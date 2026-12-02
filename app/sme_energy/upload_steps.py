"""Analysis steps 1 to 5 for an uploaded file (build tasks 6 and 7).

Uses the same step functions as the built-in examples, with the upload settings (Company B's: state-rule
percentile 0.99). Machines are reported individually (no 'Other machines' group). Everything stays in memory.
"""
import numpy as np
import pandas as pd

from .check import coverage, records_check_upload, suspect_hours
from .config import FIRST_CHECKS, INCONSISTENT_LABEL, UPLOAD
from .expected import event_ids, run_step4, sequence_breaks
from .priorities import recurring_patterns, run_step5
from .rules import run_step2, run_step3

CATEGORY_CHECKS = {
    'production': FIRST_CHECKS['Production'],
    'production_related': 'Check set-up, loading and tool-change procedures and how long they keep the machine at high power.',
    'idle': FIRST_CHECKS['Standby'],
    'stop': FIRST_CHECKS['Alarm'],
    'off': 'Check whether the machine draws power while it is recorded as off.',
}
IDLE_CHECK = 'Check whether the machine can be switched off or set to a lower standby level when not producing.'
INCONSISTENT_CHECK = ('Check whether the production counter was recording, or whether the machine was running in '
                      'this state without producing. ')


# ---------------------------------------------------------------- step 4 for uploads

def detection_features(frame, summary, settings):
    """Expected-energy inputs, as in notebook 07: machine, same-hour state shares and production, calendar."""
    features = ['asset'] + list(summary['state_columns'])
    features += [c for c in ('items_per_min', 'cycle_time_mean') if c in frame]
    features += ['hour_of_day', 'day_of_week', 'is_public_holiday', 'is_shutdown']
    if settings.working_pattern != 'shifts':
        features.append('is_weekend')          # Company A (24/7) used it; Company B (working days only) did not
    return features


def step4_config(frame, summary, settings, detection=None):
    """detection: optional {'q', 'k', 'xgb'} overriding the upload settings (used only by tools/upload_path_check.py)."""
    detection = {**UPLOAD, **(detection or {})}
    has_reasons = 'reason_minutes' in frame
    product_machines = sorted(frame.loc[frame['product'].notna(), 'asset'].unique()) if 'product' in frame else []
    return {'xgb': detection['xgb'], 'q': detection['q'], 'k': detection['k'], 'folds': summary['fold_windows'],
            'break_each_day': settings.working_pattern == 'shifts',
            'reasons': 'upload' if has_reasons else None,
            'product_machines': product_machines or None,
            'not_checkable_without_context': not has_reasons}


def data_warnings(frame, step4):
    """The plan's data-based warnings: pooled thresholds, and states missing from the start period."""
    warnings = []
    table = step4['thresholds']
    pooled = table.index[table['Pooled threshold used']].astype(str).tolist()
    if pooled:
        warnings.append(f"{len(pooled)} machine(s) have fewer than 100 out-of-fold residuals and use the pooled "
                        f"threshold: {', '.join(pooled)}.")
    later_states = set(frame.loc[frame['split'] != 'start', 'state'].dropna())
    start_states = set(frame.loc[frame['split'] == 'start', 'state'].dropna())
    missing = sorted(later_states - start_states)
    if missing:
        warnings.append("The start period has no hours in these states, which appear later: " + ', '.join(missing)
                        + ". The first out-of-fold model has not seen them, so thresholds may be less reliable.")
    unlearned = sorted(set(frame.loc[frame['is_checked'], 'asset']) - set(frame.loc[frame['is_learning'], 'asset']))
    if unlearned:
        warnings.append("No learning-period data, so not checked by step 4: " + ', '.join(map(str, unlearned)) + ".")
    return warnings


def step4(frame, summary, settings, inconsistent_months, detection=None):
    result = run_step4(frame, detection_features(frame, summary, settings),
                       step4_config(frame, summary, settings, detection), inconsistent_months)
    result['checked']['machine_label'] = result['checked']['asset'].astype(str)
    result['warnings'] = data_warnings(frame, result)
    result['features'] = detection_features(frame, summary, settings)
    return result


def step1(grid, frame, summary, settings, mapping):
    out = {'coverage': coverage(grid, frame, settings.working_pattern == 'shifts'),
           'suspect': suspect_hours(frame), 'excluded': summary['excluded'], 'label': INCONSISTENT_LABEL,
           'records_check': records_check_upload(frame, mapping),
           'inconsistent_months': pd.MultiIndex.from_tuples([], names=['asset', 'month'])}
    table = out['records_check']
    if table is not None and table['inconsistent'].any():
        bad = table[table['inconsistent']].reset_index()[['Machine', 'Month']].drop_duplicates()
        out['inconsistent_months'] = pd.MultiIndex.from_frame(bad, names=['asset', 'month'])
    return out


def checked_rows(frame, inconsistent_months):
    checked = frame[frame['is_checked']].reset_index(drop=True)
    checked['month'] = checked['hour_local'].dt.tz_localize(None).dt.to_period('M')
    checked['inconsistent_records'] = (pd.MultiIndex.from_frame(checked[['asset', 'month']]).isin(inconsistent_months)
                                       if len(inconsistent_months) else False)
    checked['machine_label'] = checked['asset'].astype(str)
    return checked


def step5_rules(step2, step3, mapping, break_each_day):
    """Priorities when step 4 has not run: idle energy above the best level, and state-rule excess in other hours.

    Ranking total = non-production energy above the best demonstrated level + state-rule excess in production
    hours, so no kWh is counted twice (a non-production hour can appear in both steps).
    """
    hours = step3['hours']
    rule = hours[hours['rule_flagged']]
    producing_excess = rule[~rule['is_non_production']].groupby('machine_label')['above_rule_kwh'].sum()
    rule_total = rule.groupby('machine_label')['above_rule_kwh'].sum()
    rule_events = (rule.assign(n=1).groupby('machine_label')['n'].sum())
    idle = step2['table'].set_index('Machine')['Above best level (kWh)'] if len(step2['table']) else pd.Series(dtype=float)

    # Recurring patterns: runs of state-rule hours starting at the same local hour on 3 or more days
    breaks = sequence_breaks(hours, break_each_day)
    patterns = recurring_patterns(hours.assign(candidate=hours['rule_flagged'],
                                               event_id=event_ids(hours['rule_flagged'].to_numpy(), breaks),
                                               residual_kwh=hours['above_rule_kwh']))

    records = []
    for machine in sorted(set(hours['machine_label'])):
        above_best = float(idle.get(machine, 0.0))
        in_production = float(producing_excess.get(machine, 0.0))
        by_state = rule[rule['machine_label'] == machine].groupby('state')['above_rule_kwh'].sum()
        main_state = by_state.idxmax() if len(by_state) and by_state.max() > 0 else None
        if above_best >= in_production and above_best > 0:
            check = IDLE_CHECK
        else:
            check = CATEGORY_CHECKS.get(mapping.get(main_state), '-') if main_state else '-'
        machine_patterns = patterns[patterns['Machine'] == machine] if len(patterns) else pd.DataFrame()
        records.append({
            'Machine': machine,
            'Non-production energy above best level (kWh)': above_best,
            'State-rule excess (kWh)': float(rule_total.get(machine, 0.0)),
            'State-rule excess in production hours (kWh)': in_production,
            'Total used for ranking (kWh)': above_best + in_production,
            'Flagged hours (state rule)': int(rule_events.get(machine, 0)),
            'Main state of state-rule excess': main_state or '-',
            'Recurring pattern': '; '.join(f"{r['Local start hour']} on {r['Days']} days"
                                           for _, r in machine_patterns.iterrows()) or '-',
            'Suggested first check': check,
        })
    table = pd.DataFrame(records)
    table = table[table['Total used for ranking (kWh)'] > 0].sort_values('Total used for ranking (kWh)', ascending=False)
    table = table.reset_index(drop=True)
    table['Priority'] = np.arange(1, len(table) + 1)
    return {'priority': table, 'recurring': patterns, 'based_on': 'steps 2 and 3'}


def run_upload_steps(grid, frame, summary, settings, mapping, steps, detection=None):
    """Runs the steps the upload allows (steps: the validator's step table). Returns a dict like run_study's.

    detection: optional {'q', 'k', 'xgb', 'state_rule_percentile'} overriding the upload settings. The app never
    passes it; tools/upload_path_check.py uses it to run the upload path with each company's study settings.
    """
    detection = {**UPLOAD, **(detection or {})}
    results = {'step1': step1(grid, frame, summary, settings, mapping)}
    if steps[4][0]:
        results['step4'] = step4(frame, summary, settings, results['step1']['inconsistent_months'], detection)
        checked = results['step4']['checked']
    else:
        checked = checked_rows(frame, results['step1']['inconsistent_months'])
    weeks = max((checked['hour_local'].max() - checked['hour_local'].min()).days / 7, 1 / 7) if len(checked) else 0
    results.update(checked=checked, weeks=weeks)
    if steps[2][0] and len(checked):
        results['step2'] = run_step2(frame, checked, weeks)
    if steps[3][0] and len(checked):
        results['step3'] = run_step3(frame, checked, detection['state_rule_percentile'])
    if not steps[5][0]:
        return results
    if 'step4' in results:                 # notebook 08's ranking on candidate excess
        idle = results['step2']['table'] if 'step2' in results else pd.DataFrame(columns=['Machine', 'Above best level (kWh)'])
        step5 = run_step5(checked, idle, weeks, standby_check_for_idle=False,
                          first_check=lambda state: CATEGORY_CHECKS.get(mapping.get(state), '-'),
                          inconsistent_check=INCONSISTENT_CHECK)
        step5['based_on'] = 'step 4'
        results['step5'] = step5
    elif 'step3' in results:
        empty2 = {'table': pd.DataFrame(columns=['Machine', 'Above best level (kWh)'])}
        results['step5'] = step5_rules(results.get('step2', empty2), results['step3'], mapping,
                                       settings.working_pattern == 'shifts')
    elif 'step2' in results:               # only step 2 ran: rank on idle energy
        table = results['step2']['table'][['Machine', 'Above best level (kWh)']].rename(
            columns={'Above best level (kWh)': 'Non-production energy above best level (kWh)'})
        table = table[table.iloc[:, 1] > 0].reset_index(drop=True)
        table['Suggested first check'] = IDLE_CHECK
        table['Priority'] = np.arange(1, len(table) + 1)
        results['step5'] = {'priority': table, 'recurring': pd.DataFrame(), 'based_on': 'step 2'}
    return results
