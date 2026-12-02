"""Runs the five steps for a built-in example (Company A or B) with the study's settings."""
from .config import MIN_REPORTED_HOURS, STUDY
from .data import detection_features, load_grid, load_study, machine_labels
from .check import run_step1
from .rules import run_step2, run_step3
from .expected import run_step4
from .priorities import run_step5


def run_study(company, root=None):
    cfg = STUDY[company]
    grid = load_grid(company, root)
    frame = load_study(company, root)

    step1 = run_step1(grid, frame, cfg)
    step4 = run_step4(frame, detection_features(company, root), cfg, step1['inconsistent_months'])

    checked = step4['checked']
    checked['machine_label'] = machine_labels(checked, cfg['group_small_machines'], MIN_REPORTED_HOURS)
    weeks = (checked['hour_local'].max() - checked['hour_local'].min()).days / 7

    step2 = run_step2(frame, checked, weeks)
    step3 = run_step3(frame, checked, cfg['state_rule_percentile'])
    step5 = run_step5(checked, step2['table'], weeks, standby_check_for_idle=(company == 'B'))

    return {'company': company, 'config': cfg, 'frame': frame, 'weeks': weeks,
            'step1': step1, 'step2': step2, 'step3': step3, 'step4': step4, 'step5': step5}
