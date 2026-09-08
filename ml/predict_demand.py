"""
Load the trained demand model and predict pickup demand for each of
Convoy's 6 zones, for the current hour and day of week.

predict_current_demand() is the reusable entry point -- imported directly
by ../main.py's GET /predictions endpoint. Running this file standalone
just prints the same result.

Usage:
    .venv/bin/python predict_demand.py
"""
import os
from datetime import datetime

import pandas as pd
import xgboost as xgb

from zones import CONVOY_ZONES, ZONE_TO_ID

MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "model.json")

_model = None


def _get_model():
    global _model
    if _model is None:
        _model = xgb.XGBRegressor()
        _model.load_model(MODEL_PATH)
    return _model


def predict_current_demand(hour_of_day=None, day_of_week=None):
    """Return {zone_name: predicted_pickup_count} for the given hour/day,
    defaulting to right now."""
    now = datetime.now()
    if hour_of_day is None:
        hour_of_day = now.hour
    if day_of_week is None:
        day_of_week = now.weekday()

    rows = pd.DataFrame(
        {
            "zone_id": [ZONE_TO_ID[z] for z in CONVOY_ZONES],
            "hour_of_day": hour_of_day,
            "day_of_week": day_of_week,
        }
    )
    predictions = _get_model().predict(rows)
    return {zone: float(pred) for zone, pred in zip(CONVOY_ZONES, predictions)}


def main():
    now = datetime.now()
    demand = predict_current_demand()
    print(f"Predicted demand -- hour {now.hour}, day_of_week {now.weekday()} "
          f"({now.strftime('%A')}):")
    for zone, pred in demand.items():
        print(f"  {zone:<16} {pred:.1f}")


if __name__ == "__main__":
    main()
