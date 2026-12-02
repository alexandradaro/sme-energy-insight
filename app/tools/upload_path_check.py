"""Upload-path check (build task 11): Company A's and B's raw data through the upload path, compared with notebook 08.

Two runs per company:
- Comparable: checked period starts on the study's test date, notebook 04's shutdown dates typed in, and the
  company's own study detection settings. Remaining differences come from the upload path itself.
- Default: what a firm would get (standard split, inferred shutdowns, upload settings = Company B's).
Writes app/reports/upload_path_check.md and upload_path_check.csv. Run from the app folder:
    python tools/upload_path_check.py
"""
import sys
import time
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

APP = Path(__file__).resolve().parents[1]
ROOT = APP.parent
sys.path.insert(0, str(APP))

from sme_energy.config import STUDY                                                  # noqa: E402
from sme_energy.forecast import metrics, run_upload_forecast                         # noqa: E402
from sme_energy.prepare import analysis_frame, prepare_upload                        # noqa: E402
from sme_energy.template import UploadSettings, apply_mapping, suggest_mapping, validate   # noqa: E402
from sme_energy.upload_steps import run_upload_steps                                 # noqa: E402

TZ = 'Europe/Rome'
A_STATES = {1.0: 'Manual production', 2.0: 'Automatic production', 3.0: 'Alarm'}
SUBSET_TO_MAIN_ASSET = {0: 5, 1: 3, 2: 2}
B_REASONS = {'loading_time': 'Loading', 'tooling_time': 'Tooling', 'maintenance_time': 'Maintenance',
             'support_time': 'Support (repair)'}
TEST_START = {'A': date(2022, 7, 1), 'B': date(2022, 9, 1)}
SHUTDOWNS_04 = {'A': [(date(2021, 8, 7), date(2021, 8, 22)), (date(2021, 12, 25), date(2022, 1, 9)),
                      (date(2022, 8, 5), date(2022, 8, 22))],
                'B': [(date(2022, 8, 6), date(2022, 8, 21))]}
FORECAST_DIRS = {'A': '05_company_A', 'B': '06_company_B'}


def template_a():
    raw = pd.read_csv(ROOT / 'company_A.csv')
    ts = pd.to_datetime(raw['ts'], utc=True)
    raw = raw[(ts.dt.second == 0) & (ts.dt.minute % 5 == 0)]          # regular 5-minute records, as notebook 04
    labels = pd.read_csv(ROOT / 'company_A_labelled_subset.csv')
    labels['asset'] = labels['asset'].map(SUBSET_TO_MAIN_ASSET)
    raw = raw.merge(labels[['ts', 'asset', 'product']], on=['ts', 'asset'], how='left')
    return pd.DataFrame({'timestamp': raw['ts'], 'machine': 'Machine ' + raw['asset'].astype(str),
                         'power_kw': raw['power_avg'], 'state': raw['status'].map(A_STATES), 'items': raw['items'],
                         'cycle_time': raw['cycle_time'],
                         'product': np.where(raw['product'].notna(), 'Product ' + raw['product'].astype('Int64').astype(str), None)})


def template_b():
    raw = pd.read_csv(ROOT / 'company_B.csv')
    times = raw[list(B_REASONS)]
    reason = times.idxmax(axis=1).map(B_REASONS).where(times.sum(axis=1) > 0)
    reason = reason.where(reason.notna() | (raw['alarm_time'] <= 0), 'Alarm, no single reason recorded')
    return pd.DataFrame({'timestamp': raw['ts'], 'machine': 'Machine ' + raw['asset'].astype(str),
                         'power_kw': raw['power_avg'], 'state': raw['status'], 'stop_reason': reason})


def settings_for(company, comparable):
    base = dict(timezone=TZ, country='IT')
    if company == 'B':
        base.update(working_pattern='shifts', shift_start_hour=8, shift_end_hour=17)
    if comparable:
        base.update(check_start=TEST_START[company], planned_shutdowns=SHUTDOWNS_04[company])
    return UploadSettings(**base)


def detection_for(company, comparable):
    if not comparable:
        return None
    cfg = STUDY[company]
    return {'q': cfg['q'], 'k': cfg['k'], 'xgb': cfg['xgb'], 'state_rule_percentile': cfg['state_rule_percentile']}


def run(company, raw, comparable):
    settings = settings_for(company, comparable)
    t0 = time.time()
    report = validate(raw, settings)
    mapping = suggest_mapping(report.state_labels)
    grid, summary = prepare_upload(apply_mapping(report.data, mapping), report, settings, mapping)
    frame = analysis_frame(grid, settings)
    res = run_upload_steps(grid, frame, summary, settings, mapping, report.steps, detection_for(company, comparable))
    forecast = run_upload_forecast(grid, settings, summary)
    print(f"  Company {company}, {'comparable' if comparable else 'default'} run: {time.time() - t0:.0f} s", flush=True)
    return {'report': report, 'summary': summary, 'res': res, 'forecast': forecast, 'settings': settings}


def study_figures(company):
    r08 = ROOT / 'results' / '08_decision_support'
    flags = pd.read_parquet(r08 / 'test_hours_with_flags.parquet')
    flags = flags[flags['Company'] == company]
    ranking = pd.read_csv(r08 / f'machine_ranking_{company}.csv')
    idle = pd.read_csv(r08 / 'non_production_energy.csv')
    events = pd.read_csv(ROOT / 'results' / '07_detection' / 'test_events_main_detector.csv')
    fc = pd.read_csv(ROOT / 'results' / FORECAST_DIRS[company] / 'test_metrics.csv').set_index(['Model', 'Feature set'])
    return {
        'checked hours': len(flags),
        'hours flagged (%)': flags['flagged'].mean() * 100,
        'events': int((events['Company'] == company).sum()),
        'candidate excess (kWh)': ranking['candidate_excess_kwh'].sum(),
        'top machines': ', '.join(ranking.loc[ranking['candidate_excess_kwh'] > 0, 'Machine'].astype(str).head(3)),
        'idle above best level (kWh)': idle.loc[idle['Company'] == company, 'Above best level (kWh)'].sum(),
        'forecast MAE (kWh)': fc.loc[('XGBoost', 'Full'), 'MAE'],
        'persistence MAE (kWh)': fc.loc[('Persistence', '-'), 'MAE'],
        'flag keys': set(zip(flags.loc[flags['flagged'], 'asset'].astype(int),
                             pd.to_datetime(flags.loc[flags['flagged'], 'hour_local'], utc=True))),
    }


def upload_figures(out):
    res, summary = out['res'], out['summary']
    checked = res['checked']
    step4 = res.get('step4')
    ranking = res['step5'].get('ranking') if 'step5' in res else None
    fc = metrics(out['forecast']['predictions']) if out['forecast'] else None
    flagged = checked[checked['flagged']] if step4 else checked.iloc[0:0]
    return {
        'checked hours': len(checked),
        'hours flagged (%)': checked['flagged'].mean() * 100 if step4 else np.nan,
        'events': len(step4['events']) if step4 else 0,
        'candidate excess (kWh)': checked['candidate_excess_kwh'].sum() if step4 else np.nan,
        'top machines': (', '.join(ranking.loc[ranking['candidate_excess_kwh'] > 0].index.str.replace('Machine ', '')[:3])
                         if ranking is not None else '-'),
        'idle above best level (kWh)': res['step2']['summary']['Above best level (kWh)'] if 'step2' in res else np.nan,
        'forecast MAE (kWh)': fc.loc['XGBoost forecast', 'MAE (kWh)'] if fc is not None else np.nan,
        'persistence MAE (kWh)': fc.loc['Persistence', 'MAE (kWh)'] if fc is not None else np.nan,
        'readings removed as impossible': len(summary['excluded']),
        'inconsistent machine-months': ', '.join(f"{a.replace('Machine ', 'M')} {m}" for a, m in
                                                 res['step1']['inconsistent_months']) or 'none',
        'shutdowns': '; '.join(f"{a:%d %b %Y}–{b:%d %b %Y}" for a, b in summary['shutdowns']) or 'none',
        'checked months': ', '.join(summary['check_months']),
        'pooled thresholds': int(step4['thresholds']['Pooled threshold used'].sum()) if step4 else 0,
        'flag keys': set(zip(flagged['asset'].str.replace('Machine ', '').astype(int),
                             pd.to_datetime(flagged['hour_utc'], utc=True))),
    }


def overlap(a, b):
    if not a and not b:
        return np.nan
    return len(a & b) / len(a | b) * 100


def main():
    rows, notes = [], []
    for company, build in [('A', template_a), ('B', template_b)]:
        print(f"Company {company}: building the upload file from the raw data", flush=True)
        raw = build()
        study = study_figures(company)
        for comparable in (True, False):
            up = upload_figures(run(company, raw, comparable))
            label = 'Comparable run' if comparable else 'Default run'
            for name in ['checked hours', 'hours flagged (%)', 'events', 'candidate excess (kWh)', 'top machines',
                         'idle above best level (kWh)', 'forecast MAE (kWh)', 'persistence MAE (kWh)']:
                rows.append({'Company': company, 'Run': label, 'Measure': name, 'Notebooks 05-08': study[name],
                             'Upload path': up[name]})
            rows.append({'Company': company, 'Run': label, 'Measure': 'flagged hours in common (Jaccard, %)',
                         'Notebooks 05-08': 100.0, 'Upload path': overlap(study['flag keys'], up['flag keys'])})
            for name in ['readings removed as impossible', 'inconsistent machine-months', 'shutdowns', 'checked months',
                         'pooled thresholds']:
                notes.append({'Company': company, 'Run': label, 'Measure': name, 'Upload path': up[name]})

    table, notes = pd.DataFrame(rows), pd.DataFrame(notes)
    out_dir = APP / 'reports'
    out_dir.mkdir(exist_ok=True)
    pd.concat([table, notes]).to_csv(out_dir / 'upload_path_check.csv', index=False)

    def fmt(value):
        if isinstance(value, (float, np.floating)):
            return '–' if np.isnan(value) else f"{value:,.3f}" if abs(value) < 10 else f"{value:,.1f}"
        return str(value)

    lines = ['# Upload-path check', '',
             "Company A's and B's raw data were fed through the app's upload path and compared with notebooks 05 to 08.",
             '', '- **Comparable run:** checked period starts on the study test date (A: 1 Jul 2022; B: 1 Sep 2022); '
             "notebook 04's shutdown dates typed in; each company's study detection settings "
             '(A: q = 0.99, k = 1, 300 trees, state rule 0.975; B: q = 0.90, k = 3, 600 trees, state rule 0.99).',
             "- **Default run:** what a firm would get: standard split, inferred shutdowns, upload settings (Company B's).",
             '', 'The upload path learns from every month before the checked period (the study used only the training '
             'period, not validation, to fit), builds its own monthly out-of-fold windows, and uses general rules '
             '(DESIGN_DECISIONS.md), so results are not expected to match exactly.', '']
    for company in 'AB':
        lines += [f'## Company {company}', '', '| Measure | Notebooks 05–08 | Upload path, comparable | Upload path, default |',
                  '|---|---|---|---|']
        part = table[table['Company'] == company]
        for measure in part['Measure'].unique():
            c = part[(part['Measure'] == measure) & (part['Run'] == 'Comparable run')].iloc[0]
            d = part[(part['Measure'] == measure) & (part['Run'] == 'Default run')].iloc[0]
            lines.append(f"| {measure} | {fmt(c['Notebooks 05-08'])} | {fmt(c['Upload path'])} | {fmt(d['Upload path'])} |")
        lines += ['', '| Upload path | Comparable | Default |', '|---|---|---|']
        part = notes[notes['Company'] == company]
        for measure in part['Measure'].unique():
            c = part[(part['Measure'] == measure) & (part['Run'] == 'Comparable run')].iloc[0]['Upload path']
            d = part[(part['Measure'] == measure) & (part['Run'] == 'Default run')].iloc[0]['Upload path']
            lines.append(f"| {measure} | {c} | {d} |")
        lines.append('')
    findings = out_dir / 'upload_path_check_findings.md'      # written by hand after reading the results
    if findings.exists():
        lines += ['', findings.read_text(encoding='utf-8')]
    (out_dir / 'upload_path_check.md').write_text('\n'.join(lines), encoding='utf-8')
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
