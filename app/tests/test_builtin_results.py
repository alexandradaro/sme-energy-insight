"""Saved built-in results (app/builtin/) must equal a fresh computation with the code the reproduction test checks."""
import sys
from pathlib import Path

import pandas as pd
import pytest

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from sme_energy.builtin import builtin_path, compute_study_results, load_study_results   # noqa: E402


@pytest.mark.parametrize('company', ['A', 'B'])
def test_saved_results_equal_fresh_computation(company):
    assert builtin_path(company).exists(), "run tools/build_builtin_results.py"
    saved, fresh = load_study_results(company), compute_study_results(company)
    pd.testing.assert_frame_equal(saved['checked'], fresh['checked'])
    pd.testing.assert_frame_equal(saved['step4']['events'], fresh['step4']['events'])
    pd.testing.assert_frame_equal(saved['step4']['thresholds'], fresh['step4']['thresholds'])
    pd.testing.assert_frame_equal(saved['step2']['table'], fresh['step2']['table'])
    pd.testing.assert_frame_equal(saved['step3']['by_machine'], fresh['step3']['by_machine'])
    for name in ('priority', 'ranking', 'recurring', 'coverage', 'heatmap'):
        pd.testing.assert_frame_equal(saved['step5'][name], fresh['step5'][name])
    pd.testing.assert_frame_equal(saved['step1']['coverage'], fresh['step1']['coverage'])
    assert saved['step5']['candidate_total_kwh'] == fresh['step5']['candidate_total_kwh']


def test_saved_totals_are_the_studys():
    assert round(load_study_results('A')['step5']['candidate_total_kwh']) == 429
    assert round(load_study_results('B')['step5']['candidate_total_kwh']) == 1684


# ---------------------------------------------------------------- choices kept across pages

def run_page(app_dir, name):
    import sys
    sys.path.insert(0, app_dir)
    from views import analysis
    getattr(analysis, name)()


def test_source_and_tariff_kept_in_session_values():
    """A choice made with the sidebar is stored in 'analysis_source' / 'tariff', which Streamlit keeps across pages,
    and the next page's sidebar starts from it."""
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_function(run_page, args=(str(APP), 'forecast_page'), default_timeout=120)
    at.session_state['analysis_source'] = 'B'
    at.run()
    at.sidebar.radio[0].set_value('A').run()
    at.sidebar.number_input[0].set_value(2.0).run()
    assert at.session_state['analysis_source'] == 'A' and at.session_state['tariff'] == 2.0

    nxt = AppTest.from_function(run_page, args=(str(APP), 'step5_page'), default_timeout=120)
    nxt.session_state['analysis_source'] = at.session_state['analysis_source']
    nxt.session_state['tariff'] = at.session_state['tariff']
    nxt.run()
    assert not nxt.exception, nxt.exception
    assert nxt.sidebar.radio[0].value == 'A' and nxt.sidebar.number_input[0].value == 2.0


def test_upload_wait_message():
    """The waiting message warns that the first analysis after the app was idle or restarted can take minutes (H3)."""
    from views.analysis import UPLOAD_WAIT_MESSAGE
    assert 'usually takes under a minute' in UPLOAD_WAIT_MESSAGE
    assert 'first analysis after the app has been idle or restarted can take a few minutes' in UPLOAD_WAIT_MESSAGE


# ---------------------------------------------------------------- processor threads and warm-up (3 December 2026)

def test_cpu_quota_parsing():
    from sme_energy.config import cgroup_cpu_limit
    assert cgroup_cpu_limit('200000 100000') == 2          # cgroup v2: 2 processors
    assert cgroup_cpu_limit('50000 100000') == 1           # half a processor still gets one thread
    assert cgroup_cpu_limit('max 100000') is None          # no limit
    assert cgroup_cpu_limit(None, '150000', '100000') == 2  # cgroup v1
    assert cgroup_cpu_limit(None, '-1', '100000') is None
    assert cgroup_cpu_limit(None, None, None) is None


def test_xgboost_threads_capped_at_4():
    from sme_energy.config import MAX_XGB_THREADS, XGB_FIXED, available_cpus
    assert MAX_XGB_THREADS == 4
    assert XGB_FIXED['n_jobs'] == min(available_cpus(), 4) >= 1


def test_warmup_runs_once_in_background():
    from sme_energy import warmup
    warmup.start()
    warmup.start()                                           # second call does nothing
    import threading
    threads = [t for t in threading.enumerate() if t.name == 'sme-warmup']
    assert len(threads) <= 1
    for t in threads:
        t.join(timeout=60)
    assert warmup.status['done']


def test_upload_time_caption_singular_for_one_thread(monkeypatch):
    """'1 processor thread', '4 processor threads' (author's request, 3 December 2026)."""
    import streamlit as st
    from views import analysis
    shown = []
    monkeypatch.setattr(st.sidebar, 'caption', lambda text: shown.append(text))
    for threads in (1, 4):
        monkeypatch.setattr(st, 'session_state', {'upload_seconds': 7.2, 'upload_threads': threads})
        analysis.show_upload_time('upload')
    assert shown == ['Analysis of your data took 7 seconds (1 processor thread).',
                     'Analysis of your data took 7 seconds (4 processor threads).']
