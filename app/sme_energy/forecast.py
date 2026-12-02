"""Forecast screen: next-hour forecast against actual energy, with persistence for comparison.

Built-in examples read the test-period predictions saved by notebooks 05 and 06 (nothing is refitted).
"""
import numpy as np
import pandas as pd

from .config import STUDY, project_root

MODEL_COLUMN = 'XGBoost | Full'
PERSISTENCE_COLUMN = 'Persistence | -'


def load_saved_predictions(company, root=None):
    root = root or project_root()
    return pd.read_parquet(root / 'results' / STUDY[company]['forecast_dir'] / 'test_predictions.parquet')


def metrics(predictions):
    """MAE and RMSE of the forecasting model and persistence over the saved test rows."""
    actual = predictions['energy_kwh'].to_numpy()
    rows = []
    for label, column in [('XGBoost forecast', MODEL_COLUMN), ('Persistence', PERSISTENCE_COLUMN)]:
        error = actual - predictions[column].to_numpy()
        rows.append({'Method': label, 'MAE (kWh)': np.abs(error).mean(), 'RMSE (kWh)': np.sqrt((error ** 2).mean())})
    table = pd.DataFrame(rows).set_index('Method')
    table.loc['XGBoost forecast', 'MAE change vs persistence (%)'] = (
        table.loc['XGBoost forecast', 'MAE (kWh)'] / table.loc['Persistence', 'MAE (kWh)'] - 1) * 100
    return table


def machine_series(predictions, machine):
    part = predictions[predictions['asset'] == machine].sort_values('hour_local')
    return part[['hour_local', 'energy_kwh', MODEL_COLUMN, PERSISTENCE_COLUMN]].rename(columns={
        'energy_kwh': 'Actual', MODEL_COLUMN: 'XGBoost forecast', PERSISTENCE_COLUMN: 'Persistence'})


# ---------------------------------------------------------------- uploads (build task 9)

from sklearn.compose import ColumnTransformer                      # noqa: E402
from sklearn.pipeline import Pipeline                              # noqa: E402
from sklearn.preprocessing import OneHotEncoder                    # noqa: E402
from xgboost import XGBRegressor                                   # noqa: E402

from .config import XGB_FIXED                                      # noqa: E402

# Notebooks 05 and 06 chose the same forecasting XGBoost for both companies (selected_configurations.json)
FORECAST_XGB = {'objective': 'reg:absoluteerror', 'max_depth': 6, 'n_estimators': 600}
FORECAST_TARGET_FORM = 'change'          # predict the change from the persistence value, then add it back
CALENDAR_24_7 = ['hour_of_day', 'day_of_week', 'is_weekend', 'is_public_holiday', 'is_shutdown']
CALENDAR_SHIFTS = ['hour_of_day', 'day_of_week', 'is_public_holiday', 'is_shutdown']


def forecast_features(grid, settings, state_columns):
    """Next-hour forecasting inputs from the hourly grid, following notebook 04.

    24/7 plants (Company A): energy 1, 2, 3, 24 and 168 hours earlier, the mean of the previous 24 hours (at least 18),
    and the previous hour's production variables; persistence = energy 1 hour earlier.
    Shift plants (Company B): on working days' shift hours, energy in the previous shift hour, the same hour on the
    previous working day and the mean of the previous shift's worth of hours (at least two thirds); the last observed
    energy on any day and the hours since it; the previous shift hour's production variables; first shift hour flag;
    persistence = last observed energy.
    Production variables: the state shares and, when given, items per minute (notebook 05/06 'full' feature set).
    Returns (grid with feature columns, feature list, persistence column).
    """
    grid = grid.sort_values(['asset', 'hour_utc']).reset_index(drop=True)
    production = list(state_columns) + [c for c in ('items_per_min',) if c in grid]
    if settings.working_pattern != 'shifts':
        group = grid.groupby('asset')['energy_kwh']
        lags = []
        for lag in (1, 2, 3, 24, 168):
            grid[f'energy_lag_{lag}h'] = group.shift(lag)
            lags.append(f'energy_lag_{lag}h')
        grid['energy_roll_mean_24h'] = group.transform(lambda s: s.shift(1).rolling(24, min_periods=18).mean())
        for column in production:
            grid[f'{column}_lag_1h'] = grid.groupby('asset')[column].shift(1)
        features = (['asset'] + lags + ['energy_roll_mean_24h'] + [f'{c}_lag_1h' for c in production] + CALENDAR_24_7)
        return grid, features, 'energy_lag_1h'

    window = settings.shift_end_hour - settings.shift_start_hour
    working = grid[grid['is_working_day'] == 1].copy()
    group = working.groupby('asset')['energy_kwh']
    working['energy_prev_window_hour'] = group.shift(1)
    working['energy_same_hour_prev_working_day'] = group.shift(window)
    working['energy_prev_window_mean'] = group.transform(
        lambda s: s.shift(1).rolling(window, min_periods=max(1, round(window * 2 / 3))).mean())
    sequence = ['energy_prev_window_hour', 'energy_same_hour_prev_working_day', 'energy_prev_window_mean']
    for column in production:
        working[f'{column}_prev_window_hour'] = working.groupby('asset')[column].shift(1)
        sequence.append(f'{column}_prev_window_hour')
    for column in sequence:
        grid[column] = working[column]          # aligned on the index; non-working days stay missing
    observed = grid['hour_utc'].where(grid['energy_kwh'].notna())
    grid['energy_last_observed'] = grid.groupby('asset')['energy_kwh'].transform(lambda s: s.shift(1).ffill())
    grid['hours_since_last_observed'] = ((grid['hour_utc'] - observed.groupby(grid['asset']).transform(
        lambda s: s.shift(1).ffill())) / pd.Timedelta('1h'))
    grid['is_first_window_hour'] = (grid['hour_of_day'] == settings.shift_start_hour).astype(int)
    features = (['asset', 'energy_last_observed', 'hours_since_last_observed'] + sequence + ['is_first_window_hour']
                + CALENDAR_SHIFTS)
    return grid, features, 'energy_last_observed'


def make_forecast_model(features):
    numeric = [f for f in features if f != 'asset']
    preprocess = ColumnTransformer([
        ('categorical', OneHotEncoder(handle_unknown='ignore', sparse_output=False), ['asset']),
        ('numeric', 'passthrough', numeric)])
    return Pipeline([('preprocess', preprocess), ('model', XGBRegressor(**XGB_FIXED, **FORECAST_XGB))])


def run_upload_forecast(grid, settings, summary):
    """Fit on the learning period, forecast the checked period (fixed settings, no tuning).

    Uses rows with a target and every forecasting input (shift plants: working days only), as notebooks 05 and 06.
    Returns predictions in the same columns as the saved study predictions, plus the feature list.
    """
    grid, features, persistence = forecast_features(grid, settings, summary['state_columns'])
    rows = grid['energy_kwh'].notna() & grid[features].notna().all(axis=1)
    if settings.working_pattern == 'shifts':
        rows &= grid['is_working_day'] == 1
    data = grid[rows]
    learn, check = data[data['is_learning']], data[data['is_checked']]
    if learn.empty or check.empty:
        return None
    model = make_forecast_model(features)
    model.fit(learn[features], learn['energy_kwh'] - learn[persistence])
    predicted = np.clip(model.predict(check[features]) + check[persistence].to_numpy(), 0, None)
    predictions = pd.DataFrame({'asset': check['asset'].to_numpy(), 'hour_utc': check['hour_utc'].to_numpy(),
                                'hour_local': check['hour_local'].to_numpy(), 'energy_kwh': check['energy_kwh'].to_numpy(),
                                PERSISTENCE_COLUMN: check[persistence].to_numpy(), MODEL_COLUMN: predicted})
    return {'predictions': predictions, 'features': features, 'persistence': persistence,
            'learning_rows': len(learn), 'checked_rows': len(check)}
