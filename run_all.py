"""Exécute tout le pipeline : ETL SQL -> entraînement/évaluation -> exports Power BI."""
import runpy
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent / "src"
sys.path.insert(0, str(SRC))
for step in ("etl", "train", "export_powerbi"):
    print(f"\n=== {step} ===")
    runpy.run_path(str(SRC / f"{step}.py"), run_name="__main__")
