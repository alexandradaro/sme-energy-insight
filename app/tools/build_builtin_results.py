"""Compute the Company A and B step results once and save them in app/builtin/ (run on the author's computer).

Run from the app folder after any change to the analysis code:  python tools/build_builtin_results.py
Then run the tests: tests/test_builtin_results.py checks the saved files against a fresh computation.
"""
import pickle
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from sme_energy.builtin import BUILTIN_DIR, builtin_path, compute_study_results   # noqa: E402

if __name__ == '__main__':
    BUILTIN_DIR.mkdir(exist_ok=True)
    for company in ('A', 'B'):
        results = compute_study_results(company)
        with open(builtin_path(company), 'wb') as handle:
            pickle.dump(results, handle, protocol=pickle.HIGHEST_PROTOCOL)
        print(f"{builtin_path(company).name}: {builtin_path(company).stat().st_size / 1e6:.1f} MB, "
              f"candidate excess {results['step5']['candidate_total_kwh']:,.1f} kWh")
