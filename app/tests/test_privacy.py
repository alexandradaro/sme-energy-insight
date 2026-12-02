"""Privacy rule: uploaded data stay in the session. The app code never caches across sessions, writes files or logs data.

Checks the code itself (not comments or docstrings): no st.cache_data / st.cache_resource, no to_csv/to_parquet/
to_excel with a file path, no open() for writing, no print() or logging. (tools/make_examples.py is not app code.)
"""
import ast
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
APP_CODE = sorted(APP.glob('views/*.py')) + sorted(APP.glob('sme_energy/*.py')) + [APP / 'streamlit_app.py']


def problems_in(path):
    found = []
    for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
        if isinstance(node, ast.Attribute) and node.attr in ('cache_data', 'cache_resource'):
            found.append(f"{node.lineno}: st.{node.attr}")
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.attr if isinstance(func, ast.Attribute) else getattr(func, 'id', '')
        if name in ('to_csv', 'to_parquet', 'to_excel') and (node.args or any(k.arg in ('path_or_buf', 'path', 'excel_writer')
                                                                          for k in node.keywords)):
            found.append(f"{node.lineno}: {name} to a file")
        if name == 'open':
            modes = [a.value for a in node.args[1:2] if isinstance(a, ast.Constant)]
            modes += [k.value.value for k in node.keywords if k.arg == 'mode' and isinstance(k.value, ast.Constant)]
            if any(set(str(m)) & set('wax+') for m in modes):
                found.append(f"{node.lineno}: open for writing")
        if name == 'print' or (isinstance(func, ast.Attribute) and getattr(func.value, 'id', '') == 'logging'):
            found.append(f"{node.lineno}: {name}()")
    return [f"{path.relative_to(APP)}:{p}" for p in found]


def test_no_cache_writes_or_logging_in_app_code():
    problems = [p for path in APP_CODE for p in problems_in(path)]
    assert not problems, problems


def test_checker_catches_violations(tmp_path):
    bad = tmp_path / 'bad.py'
    bad.write_text("import streamlit as st\n@st.cache_data\ndef f(df):\n    df.to_csv('x.csv')\n    print(df)\n"
                   "    open('y', 'w')\n", encoding='utf-8')
    original = APP
    try:
        globals()['APP'] = tmp_path
        assert len(problems_in(bad)) == 4
    finally:
        globals()['APP'] = original
