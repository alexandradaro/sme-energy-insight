"""Smoke test: the app and every page open without errors, and the guides show the author's text unchanged."""
import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

GUIDES = [('readiness', 'readiness.md'), ('getting_data', 'getting_data.md'),
          ('act_and_improve', 'act_and_improve.md'), ('about', 'about.md')]


def run_guide(app_dir, name):
    import sys
    sys.path.insert(0, app_dir)
    from views import guides
    getattr(guides, name)()


def test_app_opens_with_navigation():
    at = AppTest.from_file(str(APP / 'streamlit_app.py'), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    at.switch_page('views/upload.py').run()
    assert not at.exception, at.exception


@pytest.mark.parametrize('name, file_name', GUIDES)
def test_guide_page(name, file_name):
    at = AppTest.from_function(run_guide, args=(str(APP), name), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    path = APP / 'content' / file_name
    if path.exists():
        assert any(m.value.strip() == path.read_text(encoding='utf-8').strip() for m in at.markdown)
    else:
        assert at.info                      # placeholder until the file is supplied
    if name == 'getting_data':
        assert len(at.get('download_button')) == 3


# ---------------------------------------------------------------- Home readiness check

def test_starting_points_match_readiness_guide():
    from views.home import starting_points
    points = starting_points((APP / 'content' / 'readiness.md').read_text(encoding='utf-8'))
    assert len(points) == 4
    assert points[0].startswith('**No machine-level data:**')
    assert points[1].startswith('**Energy data only:**')
    assert points[2].startswith('**Energy and states:**')
    assert points[3].startswith('**Energy, states and production records:**')


@pytest.mark.parametrize('answers, expected', [
    ({'energy': 'No'}, 0),
    ({'energy': 'Yes', 'state': 'No'}, 1),
    ({'energy': 'Yes', 'state': 'Yes', 'production': 'No'}, 2),
    ({'energy': 'Yes', 'state': 'Yes', 'production': 'Yes'}, 3),
    ({'energy': 'Yes', 'state': 'No', 'production': 'Yes'}, 1),   # counts without states: add states first
    ({}, None), ({'energy': 'Yes'}, None), ({'energy': 'Yes', 'state': 'Yes'}, None),
])
def test_readiness_outcome(answers, expected):
    from views.home import outcome
    assert outcome(answers) == expected


def test_home_shows_starting_point_text():
    from views.home import starting_points
    points = starting_points((APP / 'content' / 'readiness.md').read_text(encoding='utf-8'))
    at = AppTest.from_file(str(APP / 'streamlit_app.py'), default_timeout=60)
    at.run()
    radios = {r.label: r for r in at.radio}
    radios[next(l for l in radios if l.startswith('Do you record electricity'))].set_value('Yes')
    radios[next(l for l in radios if l.startswith('Do you record what each machine'))].set_value('Yes')
    radios[next(l for l in radios if l.startswith('Do you record production counts'))].set_value('No')
    at.run()
    assert not at.exception, at.exception
    assert [s.value for s in at.success] == [points[2]]
