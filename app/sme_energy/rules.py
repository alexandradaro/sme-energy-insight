"""Step 2 (idle energy against the best demonstrated level) and step 3 (state rule)."""
import numpy as np
import pandas as pd

from .config import BEST_PRACTICE_QUANTILE, STATE_RULE_MIN_HOURS


# ---------------------------------------------------------------- step 2

def run_step2(frame, checked, weeks):
    """Non-production energy in the checked period against each machine's best demonstrated level.

    Best demonstrated level: 25th percentile of the machine's learning-period non-production hourly energy.
    'Above best level' is an upper bound on what could be saved: it assumes every non-production hour
    could run at that level.
    """
    reference = frame[frame['is_learning'] & frame['is_non_production']]
    best_level = reference.groupby('asset')['energy_kwh'].quantile(BEST_PRACTICE_QUANTILE)
    idle = checked[checked['is_non_production'] & ~checked['inconsistent_records']].copy()
    idle['best_level_kwh'] = idle['asset'].map(best_level)
    idle['above_best_kwh'] = (idle['energy_kwh'] - idle['best_level_kwh']).clip(lower=0)

    records = []
    for machine, group in idle.groupby('machine_label'):
        machine_hours = checked['machine_label'] == machine
        machine_energy = checked.loc[machine_hours, 'energy_kwh'].sum()
        records.append({
            'Machine': machine,
            'Non-production hours': len(group),
            'Share of checked hours (%)': len(group) / machine_hours.sum() * 100,
            'Non-production energy (kWh)': group['energy_kwh'].sum(),
            'Share of machine energy (%)': group['energy_kwh'].sum() / machine_energy * 100,
            'Mean non-production power (kW)': group['energy_kwh'].mean(),
            'Best demonstrated level (kW)': group['best_level_kwh'].mean(),
            'Above best level (kWh)': group['above_best_kwh'].sum(),
            'Above best level per week (kWh)': group['above_best_kwh'].sum() / weeks
        })
    table = pd.DataFrame(records)
    if len(table):
        table = table.sort_values('Above best level (kWh)', ascending=False).reset_index(drop=True)
    total_energy = checked['energy_kwh'].sum()
    summary = {
        'Non-production energy (kWh)': table['Non-production energy (kWh)'].sum() if len(table) else 0.0,
        'Above best level (kWh)': table['Above best level (kWh)'].sum() if len(table) else 0.0,
    }
    summary['Share of checked energy (%)'] = summary['Non-production energy (kWh)'] / total_energy * 100
    summary['Above best level, share of checked energy (%)'] = summary['Above best level (kWh)'] / total_energy * 100
    return {'table': table, 'summary': summary, 'hours': idle}


# ---------------------------------------------------------------- step 3

def state_rule_thresholds(frame, p):
    """Percentile p of learning-period energy per machine and dominant state (machine level below 30 hours)."""
    learning = frame[frame['is_learning']]
    by_state = learning.groupby(['asset', 'dominant_status'])['energy_kwh']
    own = by_state.quantile(p).where(by_state.count() >= STATE_RULE_MIN_HOURS)
    machine_level = learning.groupby('asset')['energy_kwh'].quantile(p)
    keys = pd.MultiIndex.from_frame(frame[['asset', 'dominant_status']])
    values = own.reindex(keys).to_numpy()
    return np.where(np.isnan(values), frame['asset'].map(machine_level).to_numpy(), values)


def run_step3(frame, checked, p):
    """Hours whose energy is above the machine's usual level for that state."""
    thresholds = pd.Series(state_rule_thresholds(frame, p), index=frame.index)
    rows = checked.copy()
    rows['rule_threshold_kwh'] = thresholds[frame.index[frame['is_checked']]].to_numpy()
    rows['rule_flagged'] = rows['energy_kwh'] > rows['rule_threshold_kwh']
    rows['above_rule_kwh'] = np.where(rows['rule_flagged'], rows['energy_kwh'] - rows['rule_threshold_kwh'], 0.0)

    table = rows.groupby('machine_label').agg(
        checked_hours=('energy_kwh', 'size'), flagged_hours=('rule_flagged', 'sum'),
        energy_above_kwh=('above_rule_kwh', 'sum'))
    table['flagged_hours_pct'] = table['flagged_hours'] / table['checked_hours'] * 100
    table = table.sort_values('energy_above_kwh', ascending=False)
    table.index.name = 'Machine'
    by_state = rows.groupby('state').agg(checked_hours=('energy_kwh', 'size'), flagged_hours=('rule_flagged', 'sum'),
                                         energy_above_kwh=('above_rule_kwh', 'sum')).sort_values('energy_above_kwh', ascending=False)
    return {'hours': rows, 'by_machine': table, 'by_state': by_state,
            'flagged_pct': rows['rule_flagged'].mean() * 100, 'percentile': p}
