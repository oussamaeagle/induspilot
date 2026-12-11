"""Construction des variables explicatives.

Les colonnes de mode de panne (TWF, HDF, PWF, OSF, RNF) sont exclues : elles sont
connues seulement après la panne et provoqueraient une fuite de cible.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

QUALITY_ORDER = {"L": 0, "M": 1, "H": 2}
BASE_FEATURES = ["air_temp_k", "process_temp_k", "rot_speed_rpm", "torque_nm", "tool_wear_min"]
ENGINEERED = ["delta_temp_k", "power_w", "strain_min_nm"]
FEATURES = ["quality_ord", *BASE_FEATURES, *ENGINEERED]
TARGET = "machine_failure"


def add_features(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["quality_ord"] = out["quality_code"].map(QUALITY_ORDER)
    out["delta_temp_k"] = out["process_temp_k"] - out["air_temp_k"]
    out["power_w"] = out["torque_nm"] * out["rot_speed_rpm"] * 2 * np.pi / 60
    out["strain_min_nm"] = out["tool_wear_min"] * out["torque_nm"]
    return out


def xy(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    feats = add_features(df)
    return feats[FEATURES], feats[TARGET]
