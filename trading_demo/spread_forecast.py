"""Causal daily forecast of the Guangdong RT minus DA price spread.

The forecast is the equal-weight average of the median of the last 180
available spreads and the median for the target weekday within those same
observations. The weekday weight was chosen on an earlier validation slice;
the implementation never reads a target-day outcome.
"""

import numpy as np
import pandas as pd


MODEL_VERSION = "rolling-weekday-median-v1"
WINDOW = 180
WEEKDAY_WEIGHT = 0.5


def predict_spread(market_history, target_date):
    """Return a point forecast in CNY/MWh using only supplied history."""
    target = pd.Timestamp(target_date)
    available = market_history.loc[
        market_history["market_date"] < target,
        ["market_date", "realtime_gap"],
    ].dropna(subset=["realtime_gap"]).sort_values("market_date").tail(WINDOW)
    if len(available) < 30:
        raise ValueError("At least 30 published RT-DA spread observations are needed")
    overall = float(np.median(available["realtime_gap"]))
    same_weekday = available.loc[
        available["market_date"].dt.weekday == target.weekday(), "realtime_gap"
    ]
    weekday = float(np.median(same_weekday)) if len(same_weekday) >= 12 else overall
    point = (1.0 - WEEKDAY_WEIGHT) * overall + WEEKDAY_WEIGHT * weekday
    return {
        "pred_spread_cny_mwh": float(point),
        "overall_median_cny_mwh": overall,
        "weekday_median_cny_mwh": weekday,
        "sample_count": int(len(available)),
        "weekday_count": int(len(same_weekday)),
        "last_spread_date": available["market_date"].iloc[-1].date().isoformat(),
        "model_version": MODEL_VERSION,
    }
