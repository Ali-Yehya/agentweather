"""Fill gaps with past values only, by one rule for the backfill and for live runs.

The rule looks at each missing hour on its own:
1. If there was a real value in the last 3 hours, carry the latest one forward.
2. Otherwise, use the real value from the same hour yesterday.
3. Otherwise, it stays missing.

So hours 1 to 3 of a gap get rule 1, hours 4 to 24 get rule 2, and later hours stay missing. The
rule never asks how long the gap will turn out to be, because a live run can't know that.
"""

import pandas as pd

from agentweather.pipeline.fuse import POLLUTANTS, WEATHER_COLUMNS

CARRY_HOURS = 3
LOOKBACK_HOURS = 24  # how much earlier data a window needs to get the same result as full history
METRICS = ["aqi", "uv_index", *WEATHER_COLUMNS, *POLLUTANTS]


def impute(fused: pd.DataFrame) -> pd.DataFrame:
    """Fill each metric and add a column that says which values were filled."""
    steps = fused["event_time"].diff().dropna()
    if not steps.eq(pd.Timedelta(hours=1)).all():
        raise ValueError("the table needs a row for every hour, in order")

    filled = fused.copy()
    for metric in METRICS:
        real = fused[metric]
        filled[metric] = real.ffill(limit=CARRY_HOURS).fillna(real.shift(LOOKBACK_HOURS))
        filled[f"{metric}_was_imputed"] = real.isna() & filled[metric].notna()
    return filled
