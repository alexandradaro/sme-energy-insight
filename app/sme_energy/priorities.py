"""Step 5: priorities, recurring patterns and suggested first checks (notebook 08)."""
import numpy as np
import pandas as pd

from .config import FIRST_CHECKS, INCONSISTENT_LABEL, RECURRING_MIN_DAYS

DAY_NAMES = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']


def machine_ranking(checked, weeks):
    candidate_events = checked[checked['candidate']].groupby('machine_label')['event_id'].nunique()
    table = checked.groupby('machine_label').agg(
        test_hours=('energy_kwh', 'size'), test_energy_kwh=('energy_kwh', 'sum'),
        candidate_excess_kwh=('candidate_excess_kwh', 'sum'), explained_excess_kwh=('explained_excess_kwh', 'sum'),
        inconsistent_records_kwh=('inconsistent_excess_kwh', 'sum'))
    table['candidate_events'] = candidate_events.reindex(table.index).fillna(0).astype(int)
    table['candidate_share_of_energy_pct'] = table['candidate_excess_kwh'] / table['test_energy_kwh'] * 100
    table['candidate_kwh_per_week'] = table['candidate_excess_kwh'] / weeks
    table['share_of_company_candidate_pct'] = table['candidate_excess_kwh'] / table['candidate_excess_kwh'].sum() * 100
    table.index.name = 'Machine'
    return table.sort_values('candidate_excess_kwh', ascending=False)


def by_state(checked):
    table = checked.groupby('state').agg(
        hours=('energy_kwh', 'size'), energy_kwh=('energy_kwh', 'sum'), flagged_hours=('flagged', 'sum'),
        candidate_excess_kwh=('candidate_excess_kwh', 'sum'), explained_excess_kwh=('explained_excess_kwh', 'sum'))
    table['flagged_hours_pct'] = table['flagged_hours'] / table['hours'] * 100
    table['share_of_candidate_pct'] = table['candidate_excess_kwh'] / table['candidate_excess_kwh'].sum() * 100
    return table.sort_values('candidate_excess_kwh', ascending=False)


def recurring_patterns(checked):
    """Candidate events starting at the same local hour on the same machine on at least 3 different days."""
    events = (checked[checked['candidate']].groupby('event_id')
              .agg(machine=('machine_label', 'first'), start=('hour_local', 'min'), hours=('energy_kwh', 'size'),
                   excess=('residual_kwh', 'sum'), state=('state', lambda s: s.mode().iloc[0])))
    records = []
    if len(events):
        events['start_hour'] = events['start'].dt.hour
        events['date'] = events['start'].dt.date
        for (machine, hour), group in events.groupby(['machine', 'start_hour']):
            days = group['date'].nunique()
            if days >= RECURRING_MIN_DAYS:
                records.append({
                    'Machine': machine, 'Local start hour': f"{hour:02d}:00", 'Days': days, 'Events': len(group),
                    'Candidate excess (kWh)': group['excess'].sum(), 'Mean excess per event (kWh)': group['excess'].mean(),
                    'Typical duration (hours)': group['hours'].median(), 'Main state': group['state'].mode().iloc[0],
                    'Weekdays': ', '.join(sorted({DAY_NAMES[d.weekday()] for d in group['start']}, key=DAY_NAMES.index)),
                    'First and last date': f"{group['date'].min()} to {group['date'].max()}"})
    table = pd.DataFrame(records)
    if len(table):
        table = table.sort_values('Candidate excess (kWh)', ascending=False).reset_index(drop=True)
    return table


def explanation_coverage(checked):
    flagged = checked[checked['flagged']].copy()
    flagged['coverage_group'] = np.where(flagged['inconsistent_records'], INCONSISTENT_LABEL, flagged['Group'])
    total = flagged['residual_kwh'].sum()
    records = []
    for group in ['Explained', 'Unexplained', 'Not checkable', INCONSISTENT_LABEL]:
        part = flagged[flagged['coverage_group'] == group]
        records.append({'Group': group, 'Events': part['event_id'].nunique(), 'Excess (kWh)': part['residual_kwh'].sum(),
                        'Share of flagged excess (%)': part['residual_kwh'].sum() / total * 100 if total else 0.0})
    return pd.DataFrame(records)


STUDY_INCONSISTENT_CHECK = ('Check whether the production counter was recording, or whether the machine was idling '
                            'in automatic mode without producing. ')


def priority_list(ranking, checked, idle_table, recurring, standby_check_for_idle, first_check=None,
                  inconsistent_check=STUDY_INCONSISTENT_CHECK):
    """One row per machine with candidate excess, idle energy above the best level, or inconsistent records.

    first_check: function from a state label to the suggested first check (default: notebook 08's FIRST_CHECKS).
    """
    first_check = first_check or (lambda state: FIRST_CHECKS.get(state, '-'))
    idle_part = idle_table.set_index('Machine') if len(idle_table) else pd.DataFrame(columns=['Above best level (kWh)'])
    records = []
    for machine, row in ranking.iterrows():
        candidate_by_state = checked[checked['machine_label'] == machine].groupby('state')['candidate_excess_kwh'].sum()
        main_state = candidate_by_state.idxmax() if candidate_by_state.max() > 0 else None
        patterns = recurring[recurring['Machine'] == machine] if len(recurring) else pd.DataFrame()
        above_best = idle_part['Above best level (kWh)'].get(machine, 0.0)
        if main_state is None and above_best > 0:
            check = (FIRST_CHECKS['Standby'] if standby_check_for_idle else
                     'Check whether the machine can be switched off or set to a lower standby level when not producing.')
        else:
            check = first_check(main_state) if main_state else '-'
        records.append({
            'Machine': machine,
            'Candidate excess (kWh)': row['candidate_excess_kwh'],
            'Candidate excess per week (kWh)': row['candidate_kwh_per_week'],
            'Candidate events': row['candidate_events'],
            'Main state of candidate excess': main_state or '-',
            'Recurring pattern': '; '.join(f"{r['Local start hour']} on {r['Days']} days" for _, r in patterns.iterrows()) or '-',
            'Non-production energy above best level (kWh)': above_best,
            'Inconsistent production records (kWh)': row['inconsistent_records_kwh'],
            'Suggested first check': (inconsistent_check if row['inconsistent_records_kwh'] > 0 else '') + check
        })
    table = pd.DataFrame(records)
    table = table[(table['Candidate excess (kWh)'] > 0) | (table['Non-production energy above best level (kWh)'] > 0)
                  | (table['Inconsistent production records (kWh)'] > 0)].reset_index(drop=True)
    table['Priority'] = np.arange(1, len(table) + 1)
    return table


def run_step5(checked, idle_table, weeks, standby_check_for_idle, first_check=None,
              inconsistent_check=STUDY_INCONSISTENT_CHECK):
    ranking = machine_ranking(checked, weeks)
    recurring = recurring_patterns(checked)
    total = ranking['candidate_excess_kwh'].sum()
    return {
        'ranking': ranking, 'by_state': by_state(checked), 'recurring': recurring,
        'coverage': explanation_coverage(checked),
        'priority': priority_list(ranking, checked, idle_table, recurring, standby_check_for_idle, first_check,
                                  inconsistent_check),
        'candidate_total_kwh': total,
        'recurring_share_pct': (recurring['Candidate excess (kWh)'].sum() / total * 100) if len(recurring) and total else 0.0,
        'heatmap': checked.assign(hour=checked['hour_local'].dt.hour).pivot_table(
            index='machine_label', columns='hour', values='candidate_excess_kwh', aggfunc='sum', fill_value=0),
    }
