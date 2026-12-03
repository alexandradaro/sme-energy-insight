"""Copy exactly the files for the public repository into a separate folder (default ~/sme-energy-insight).

Only listed files are copied: the app (without caches and without repo_files/), the 22 data files the app and its
tests read, the walkthrough and its screenshots (Walkthrough/ -> docs/), and the top-level README, LICENSE and
.gitignore from app/repo_files/. Notebooks, raw data, backups and
thesis files are never copied. Running it again replaces the copied files and keeps the folder's .git history.
Run from the app folder:  python tools/stage_repo.py [target folder]
"""
import shutil
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
PROJECT = APP.parent
TARGET = Path(sys.argv[1]).expanduser() if len(sys.argv) > 1 else Path.home() / 'sme-energy-insight'

DATA_FILES = [
    'prepared/company_A_hourly.parquet', 'prepared/company_B_hourly.parquet', 'prepared/feature_sets.json',
    'results/05_company_A/selected_configurations.json', 'results/05_company_A/test_metrics.csv',
    'results/05_company_A/test_predictions.parquet',
    'results/06_company_B/selected_configurations.json', 'results/06_company_B/test_metrics.csv',
    'results/06_company_B/test_predictions.parquet',
    'results/07_detection/chosen_detection_settings.csv', 'results/07_detection/expected_model_settings.csv',
    'results/07_detection/test_detection_by_combination.csv', 'results/07_detection/test_detection_summary.csv',
    'results/07_detection/test_events_main_detector.csv', 'results/07_detection/thresholds_by_machine.csv',
    'results/08_decision_support/explanation_coverage.csv', 'results/08_decision_support/machine_ranking_A.csv',
    'results/08_decision_support/machine_ranking_B.csv', 'results/08_decision_support/non_production_energy.csv',
    'results/08_decision_support/priority_list.csv', 'results/08_decision_support/recurring_patterns.csv',
    'results/08_decision_support/test_hours_with_flags.parquet',
]
WALKTHROUGH = PROJECT / 'Walkthrough'
SKIP_DIRS = {'__pycache__', '.pytest_cache', 'repo_files'}
SKIP_NAMES = {'.DS_Store'}


def app_files():
    for path in sorted(APP.rglob('*')):
        relative = path.relative_to(APP)
        if path.is_file() and not (set(relative.parts) & SKIP_DIRS) and path.name not in SKIP_NAMES:
            yield path, Path('app') / relative


def main():
    TARGET.mkdir(parents=True, exist_ok=True)
    for child in TARGET.iterdir():                     # clear earlier copies, keep the git history
        if child.name != '.git':
            shutil.rmtree(child) if child.is_dir() else child.unlink()
    copies = list(app_files()) + [(PROJECT / f, Path(f)) for f in DATA_FILES] + \
        [(APP / 'repo_files' / name, Path(name)) for name in ('README.md', 'LICENSE', '.gitignore')] + \
        [(WALKTHROUGH / 'walkthrough.md', Path('docs/walkthrough.md'))] + \
        [(f, Path('docs/screenshots') / f.name) for f in sorted((WALKTHROUGH / 'screenshots').glob('*.png'))]
    total = 0
    for source, relative in copies:
        destination = TARGET / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
        total += source.stat().st_size
    print(f"Copied {len(copies)} files ({total / 1e6:.1f} MB) to {TARGET}")


if __name__ == '__main__':
    main()
