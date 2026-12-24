"""All predictors are observable by the end of the row's observation date."""
import numpy as np
import pandas as pd
from .data import CORE

def features(panel: pd.DataFrame, h: int=21) -> pd.DataFrame:
    if h < 1:
        raise ValueError("h must be positive")
    x = pd.DataFrame(index=panel.index)
    x["level_10y_pct"] = panel["10 Yr"]
    x["slope_10y_2y_bp"] = (panel["10 Yr"]-panel["2 Yr"])*100
    x["slope_10y_6m_bp"] = (panel["10 Yr"]-panel["6 Mo"])*100
    x["curvature_2_5_10_bp"] = (2*panel["5 Yr"]-panel["2 Yr"]-panel["10 Yr"])*100
    x["change_5d_bp"] = panel["10 Yr"].diff(5)*100
    x["change_21d_bp"] = panel["10 Yr"].diff(21)*100
    x["change_63d_bp"] = panel["10 Yr"].diff(63)*100
    daily = panel["10 Yr"].diff()*100
    x["vol_21d_bp"] = daily.rolling(21,min_periods=21).std(ddof=1)
    x["vol_63d_bp"] = daily.rolling(63,min_periods=63).std(ddof=1)
    # Regime threshold based only on trailing 252 observations of volatility.
    q = x["vol_21d_bp"].rolling(252,min_periods=126).quantile(.75)
    x["high_vol"] = np.where(q.isna(),np.nan,(x["vol_21d_bp"]>q).astype(float))
    # Calendar dates are retained for explicit purging, not inferred from row positions.
    x["target_end"] = pd.Series(panel.index,index=panel.index).shift(-h)
    x["target_bp"] = (panel["10 Yr"].shift(-h)-panel["10 Yr"])*100
    return x

PREDICTORS = ["level_10y_pct","slope_10y_2y_bp","slope_10y_6m_bp","curvature_2_5_10_bp",
              "change_5d_bp","change_21d_bp","change_63d_bp","vol_21d_bp","vol_63d_bp","high_vol"]
