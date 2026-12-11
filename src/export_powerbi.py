"""Exporte le modèle en étoile + les prédictions en CSV pour Power BI (powerbi/data/),
et génère un aperçu statique du tableau de bord (reports/figures/dashboard_preview.png).

Usage :
    python src/export_powerbi.py      (après etl.py et train.py)
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import matplotlib
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "processed" / "induspilot.db"
PRED = ROOT / "data" / "processed" / "predictions.csv"
OUT = ROOT / "powerbi" / "data"
FIG = ROOT / "reports" / "figures"

BLUE, ORANGE, AQUA, RED = "#257de0", "#f47230", "#00b894", "#dc3c3d"
INK, INK2, GRID, PLANE = "#191919", "#666666", "#e6e6e6", "#f9f9f9"


def export() -> dict[str, pd.DataFrame]:
    with sqlite3.connect(DB) as con:
        tables = {
            "fact_cycle": pd.read_sql("SELECT * FROM fact_cycle", con),
            "fact_failure_event": pd.read_sql("SELECT * FROM fact_failure_event", con),
            "dim_quality": pd.read_sql("SELECT * FROM dim_quality", con),
            "dim_failure_mode": pd.read_sql("SELECT * FROM dim_failure_mode", con),
            "v_failure_by_wear": pd.read_sql("SELECT * FROM v_failure_by_wear", con),
        }
    pred = pd.read_csv(PRED)
    fact = tables["fact_cycle"].merge(pred, on="udi", how="left")
    fact["delta_temp_k"] = (fact["process_temp_k"] - fact["air_temp_k"]).round(2)
    fact["power_w"] = (fact["torque_nm"] * fact["rot_speed_rpm"] * 2 * 3.14159265 / 60).round(0)
    fact["strain_min_nm"] = (fact["tool_wear_min"] * fact["torque_nm"]).round(1)
    fact["risk_band"] = pd.cut(fact["risk_score"], [-0.01, 0.1, 0.4, 1.0], labels=["Faible", "Surveillance", "Critique"])
    tables["fact_cycle"] = fact

    metrics = json.loads((ROOT / "reports" / "metrics.json").read_text(encoding="utf-8"))
    rows = []
    for op_key, label in (("operating_point_f1", "F1 max"), ("operating_point_recall90", "Rappel >= 90 %")):
        op = metrics["test"][op_key]
        rows.append({"operating_point": label, **op})
    tables["model_metrics"] = pd.DataFrame(rows)

    OUT.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8")
        print(f"{name:20s} {len(df):6d} lignes -> powerbi/data/{name}.csv")
    return tables


def tile(ax, value: str, label: str, sub: str = "") -> None:
    ax.axis("off")
    ax.add_patch(plt.Rectangle((0, 0), 1, 1, transform=ax.transAxes, color="white", ec=GRID))
    ax.text(0.06, 0.62, value, fontsize=22, color=INK, transform=ax.transAxes, weight="bold")
    ax.text(0.06, 0.32, label, fontsize=10, color=INK2, transform=ax.transAxes)
    if sub:
        ax.text(0.06, 0.12, sub, fontsize=8, color=INK2, transform=ax.transAxes)


def clean(ax, title: str) -> None:
    ax.set_title(title, loc="left", fontsize=11, color=INK, pad=8)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GRID)
    ax.tick_params(colors=INK2, labelsize=8.5)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.set_facecolor("white")


def preview(t: dict[str, pd.DataFrame]) -> None:
    fact, ev, modes, wear = t["fact_cycle"], t["fact_failure_event"], t["dim_failure_mode"], t["v_failure_by_wear"]
    m = t["model_metrics"].set_index("operating_point")

    fig = plt.figure(figsize=(15, 8.6), dpi=130, facecolor=PLANE)
    gs = fig.add_gridspec(3, 4, height_ratios=[0.55, 1.6, 1.6], hspace=0.55, wspace=0.42,
                          left=0.035, right=0.985, top=0.9, bottom=0.07)
    fig.text(0.04, 0.955, "IndusPilot – Performance industrielle & maintenance prédictive", fontsize=16, color=INK,
             weight="bold")
    fig.text(0.04, 0.925, "Aperçu généré en Python de la page « Vue d'ensemble » du rapport Power BI · "
             "AI4I 2020, 10 000 cycles", fontsize=9.5, color=INK2)

    n, nf = len(fact), int(fact["machine_failure"].sum())
    f1 = m.loc["F1 max"]
    tile(fig.add_subplot(gs[0, 0]), f"{n:,}".replace(",", " "), "Cycles mesurés")
    tile(fig.add_subplot(gs[0, 1]), f"{nf}", "Pannes machine", f"taux {100 * nf / n:.2f} %")
    tile(fig.add_subplot(gs[0, 2]), f"{f1['recall']:.0%}", "Rappel modèle (test)", f"seuil {f1['threshold']:.2f}")
    tile(fig.add_subplot(gs[0, 3]), f"{f1['f1']:.2f}", "F1 modèle (test)", f"précision {f1['precision']:.0%}")

    # Taux de panne par qualité
    ax = fig.add_subplot(gs[1, 0])
    q = fact.groupby("quality_code")["machine_failure"].mean().reindex(["L", "M", "H"]) * 100
    bars = ax.bar(["Basse (L)", "Moyenne (M)", "Haute (H)"], q.values, color=BLUE, width=0.55)
    ax.bar_label(bars, fmt="%.2f %%", fontsize=8.5, color=INK, padding=2)
    ax.set_ylim(0, q.max() * 1.25)
    clean(ax, "Taux de panne par qualité produit (%)")

    # Pannes par mode
    ax = fig.add_subplot(gs[1, 1])
    cnt = ev["mode_code"].value_counts().reindex(modes["mode_code"]).fillna(0).sort_values()
    lbl = modes.set_index("mode_code")["mode_label"]
    bars = ax.barh([f"{lbl[c]}\n({c})" for c in cnt.index], cnt.values, color=BLUE, height=0.6)
    ax.bar_label(bars, fontsize=8.5, color=INK, padding=2)
    ax.grid(axis="y", visible=False)
    clean(ax, "Pannes par mode")
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.grid(axis="y", visible=False)

    # Taux de panne par tranche d'usure
    ax = fig.add_subplot(gs[1, 2:])
    colors = [RED if s >= 200 else BLUE for s in wear["wear_bin_start_min"]]
    bars = ax.bar(wear["wear_bin_start_min"].astype(str) + "–" + (wear["wear_bin_start_min"] + 29).astype(str),
                  wear["failure_rate_pct"], color=colors, width=0.65)
    ax.bar_label(bars, fmt="%.1f", fontsize=8, color=INK, padding=2)
    ax.set_xlabel("Usure outil (min)", color=INK2, fontsize=9)
    ax.set_ylim(0, wear["failure_rate_pct"].max() * 1.2)
    clean(ax, "Taux de panne par tranche d'usure outil (%) – en rouge : zone ≥ 200 min")

    # Couple vs vitesse
    ax = fig.add_subplot(gs[2, :2])
    ok = fact[fact["machine_failure"] == 0]
    ko = fact[fact["machine_failure"] == 1]
    ax.scatter(ok["rot_speed_rpm"], ok["torque_nm"], s=4, color="#b6d5f8", label="Cycle sans panne", linewidths=0)
    ax.scatter(ko["rot_speed_rpm"], ko["torque_nm"], s=16, color=RED, label="Panne", edgecolor="white", linewidths=0.6)
    ax.set_xlabel("Vitesse de rotation (tr/min)", color=INK2, fontsize=9)
    ax.set_ylabel("Couple (Nm)", color=INK2, fontsize=9)
    ax.legend(frameon=False, fontsize=8.5, loc="upper right")
    clean(ax, "Enveloppe de fonctionnement : couple vs vitesse")

    # Cycles par niveau de risque (test)
    ax = fig.add_subplot(gs[2, 2])
    test = fact[fact["split"] == "test"]
    band = test.groupby("risk_band", observed=False)["machine_failure"].agg(["count", "sum"])
    bars = ax.bar(band.index.astype(str), band["count"], color=[BLUE, ORANGE, RED], width=0.55)
    for b, (c, s) in zip(bars, band.values):
        ax.text(b.get_x() + b.get_width() / 2, b.get_height(), f"{c} cycles\n{s} pannes", ha="center",
                va="bottom", fontsize=8, color=INK)
    ax.set_yscale("log")
    ax.set_ylim(1, band["count"].max() * 8)
    clean(ax, "Jeu de test par niveau de risque (log)")

    # Rappel par mode
    ax = fig.add_subplot(gs[2, 3])
    metrics = json.loads((ROOT / "reports" / "metrics.json").read_text(encoding="utf-8"))
    rbm = metrics["test"]["recall_by_mode"]
    keys = list(rbm)
    vals = [rbm[k]["recall"] * 100 for k in keys]
    bars = ax.bar(keys, vals, color=BLUE, width=0.55)
    ax.bar_label(bars, labels=[f"{v:.0f} %\nn={rbm[k]['n']}" for k, v in zip(keys, vals)], fontsize=7.5,
                 color=INK, padding=2)
    ax.set_ylim(0, 130)
    ax.set_yticks([0, 25, 50, 75, 100])
    clean(ax, "Rappel du modèle par mode (test, %)")

    FIG.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG / "dashboard_preview.png", facecolor=PLANE)
    plt.close(fig)
    print("Aperçu -> reports/figures/dashboard_preview.png")


if __name__ == "__main__":
    preview(export())
