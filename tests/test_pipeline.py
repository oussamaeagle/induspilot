import sqlite3
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from etl import build_db, failure_events, load_raw  # noqa: E402
from features import FEATURES, add_features, xy  # noqa: E402


def test_load_raw_shape_and_lot():
    df = load_raw()
    assert len(df) == 10_000
    assert df["lot"].min() == 1 and df["lot"].max() == 20
    assert df["machine_failure"].sum() == 339


def test_no_target_leakage():
    X, _ = xy(load_raw())
    assert not {"twf", "hdf", "pwf", "osf", "rnf", "machine_failure"} & set(X.columns)
    assert list(X.columns) == FEATURES


def test_engineered_features():
    row = pd.DataFrame([{
        "quality_code": "M", "air_temp_k": 300.0, "process_temp_k": 310.0,
        "rot_speed_rpm": 1500, "torque_nm": 40.0, "tool_wear_min": 100, "machine_failure": 0,
    }])
    f = add_features(row).iloc[0]
    assert f["delta_temp_k"] == 10.0
    assert abs(f["power_w"] - 40 * 1500 * 2 * 3.14159265 / 60) < 0.01
    assert f["strain_min_nm"] == 4000.0
    assert f["quality_ord"] == 1


def test_failure_events_long_format():
    df = pd.DataFrame({"udi": [1, 2], "twf": [1, 0], "hdf": [1, 0], "pwf": [0, 0], "osf": [0, 1], "rnf": [0, 0]})
    ev = failure_events(df)
    assert ev.to_dict("records") == [
        {"udi": 1, "mode_code": "HDF"}, {"udi": 1, "mode_code": "TWF"}, {"udi": 2, "mode_code": "OSF"},
    ]


def test_kpi_views(tmp_path):
    db = tmp_path / "t.db"
    build_db(load_raw(), db)
    with sqlite3.connect(db) as con:
        g = pd.read_sql("SELECT * FROM v_kpi_global", con).iloc[0]
        q = pd.read_sql("SELECT * FROM v_kpi_by_quality", con)
    assert g["n_cycles"] == 10_000 and g["n_failures"] == 339
    assert q["n_cycles"].sum() == 10_000
