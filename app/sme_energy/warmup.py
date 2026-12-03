"""Warm-up when the app process starts: a tiny XGBoost fit and chart build in a background thread, once per process.

One-off start-up work (loading XGBoost's native library and thread pool, building the chart schema validator) is then
done before a user's first analysis instead of during it. It uses made-up numbers only, never uploaded data.
"""
import threading

_started = False
_lock = threading.Lock()
status = {'done': False, 'seconds': None}


def _work():
    import time
    started = time.time()
    import altair as alt
    import numpy as np
    import pandas as pd
    from .expected import make_model
    frame = pd.DataFrame({'asset': ['a', 'b'] * 200, 'x': np.random.default_rng(0).random(400)})
    make_model(['asset', 'x'], {'objective': 'reg:absoluteerror', 'max_depth': 2, 'n_estimators': 5}).fit(frame, frame['x'])
    alt.Chart(frame).mark_line().encode(x='x:Q', y='x:Q').to_dict()
    status.update(done=True, seconds=time.time() - started)


def start():
    """Start the warm-up once per process; later calls do nothing."""
    global _started
    with _lock:
        if _started:
            return
        _started = True
    threading.Thread(target=_work, name='sme-warmup', daemon=True).start()
