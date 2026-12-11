"""ETL : CSV AI4I 2020 -> base SQLite en étoile (data/processed/induspilot.db) + vues KPI.

Usage :
    python src/etl.py
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "ai4i2020.csv"
DB = ROOT / "data" / "processed" / "induspilot.db"
SQL = ROOT / "sql"
LOT_SIZE = 500

QUALITY = [("L", "Basse", 0.5), ("M", "Moyenne", 0.3), ("H", "Haute", 0.2)]
FAILURE_MODES = [
    ("TWF", "Usure outil", "Outil remplacé ou cassé entre 200 et 240 min d'usure"),
    ("HDF", "Dissipation thermique", "Écart process-air < 8,6 K et vitesse < 1 380 tr/min"),
    ("PWF", "Puissance", "Puissance hors de la plage 3 500 – 9 000 W"),
    ("OSF", "Surcontrainte", "Usure × couple au-delà du seuil (11 000 à 13 000 min·Nm selon la qualité)"),
    ("RNF", "Aléatoire", "Panne aléatoire (0,1 %), indépendante des paramètres"),
]
RENAME = {
    "UDI": "udi",
    "Product ID": "product_id",
    "Type": "quality_code",
    "Air temperature [K]": "air_temp_k",
    "Process temperature [K]": "process_temp_k",
    "Rotational speed [rpm]": "rot_speed_rpm",
    "Torque [Nm]": "torque_nm",
    "Tool wear [min]": "tool_wear_min",
    "Machine failure": "machine_failure",
    "TWF": "twf", "HDF": "hdf", "PWF": "pwf", "OSF": "osf", "RNF": "rnf",
}
MODE_COLS = ["twf", "hdf", "pwf", "osf", "rnf"]


def load_raw(path: Path = RAW) -> pd.DataFrame:
    df = pd.read_csv(path, encoding="utf-8-sig").rename(columns=RENAME)
    missing = set(RENAME.values()) - set(df.columns)
    if missing:
        raise ValueError(f"Colonnes manquantes : {missing}")
    if df.isna().any().any():
        raise ValueError("Valeurs manquantes inattendues dans le CSV")
    df["lot"] = (df["udi"] - 1) // LOT_SIZE + 1
    return df


def failure_events(df: pd.DataFrame) -> pd.DataFrame:
    long = df.melt(id_vars="udi", value_vars=MODE_COLS, var_name="mode_code", value_name="flag")
    long = long[long["flag"] == 1].drop(columns="flag")
    long["mode_code"] = long["mode_code"].str.upper()
    return long.sort_values(["udi", "mode_code"]).reset_index(drop=True)


def build_db(df: pd.DataFrame, db_path: Path = DB) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as con:
        con.executescript((SQL / "schema.sql").read_text(encoding="utf-8"))
        con.executemany("INSERT INTO dim_quality VALUES (?,?,?)", QUALITY)
        con.executemany("INSERT INTO dim_failure_mode VALUES (?,?,?)", FAILURE_MODES)
        cols = ["udi", "product_id", "quality_code", "lot", "air_temp_k", "process_temp_k",
                "rot_speed_rpm", "torque_nm", "tool_wear_min", "machine_failure", *MODE_COLS]
        df[cols].to_sql("fact_cycle", con, if_exists="append", index=False)
        failure_events(df).to_sql("fact_failure_event", con, if_exists="append", index=False)
        con.executescript((SQL / "kpi_views.sql").read_text(encoding="utf-8"))


def main() -> None:
    df = load_raw()
    build_db(df)
    with sqlite3.connect(DB) as con:
        print(pd.read_sql("SELECT * FROM v_kpi_global", con).to_string(index=False))
        print(pd.read_sql("SELECT * FROM v_kpi_by_quality", con).to_string(index=False))
        print(pd.read_sql("SELECT * FROM v_failure_modes", con).to_string(index=False))
    print(f"Base créée : {DB}")


if __name__ == "__main__":
    main()
