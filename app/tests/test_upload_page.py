"""Smoke test: the upload page runs on both example files without errors (Streamlit AppTest, no browser)."""
import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

EXAMPLES = ['Company A example (about 7 months, 24/7)',
            'Company B example (about 5.5 months, weekday shifts 08:00 to 17:00)']


@pytest.mark.parametrize('example', EXAMPLES)
def test_upload_page_with_example(example):
    at = AppTest.from_file(str(APP / 'views' / 'upload.py'), default_timeout=120)
    at.run()
    assert not at.exception
    at.radio[0].set_value(example).run()
    assert not at.exception, at.exception
    assert not at.error, [e.value for e in at.error]
    metrics = {m.label: m.value for m in at.metric}
    assert metrics['Months of data'] in ('6.9', '5.5')
    assert any('ready for the analysis steps' in s.value for s in at.success)
    assert 'upload_data' in at.session_state and 'is_non_production' in at.session_state['upload_data']
    assert len(at.session_state['upload_frame']) > 10000
    assert at.session_state['upload_summary']['shutdowns']


def test_upload_page_waits_for_file():
    at = AppTest.from_file(str(APP / 'views' / 'upload.py'), default_timeout=60)
    at.run()
    assert not at.exception and not at.error
    assert 'upload_report' not in at.session_state


def test_shift_fields_only_for_shift_plants():
    at = AppTest.from_file(str(APP / 'views' / 'upload.py'), default_timeout=120)
    at.run()
    labels = lambda: [n.label for n in at.number_input] + [m.label for m in at.multiselect]
    assert 'First working hour' not in labels() and 'Working days' not in labels()      # 24/7 is the default
    pattern = next(r for r in at.radio if r.label == 'Working pattern')
    pattern.set_value('shifts').run()
    assert 'First working hour' in labels() and 'Working days' in labels()
