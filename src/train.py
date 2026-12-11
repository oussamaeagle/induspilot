"""Entraînement et évaluation du modèle de prédiction des pannes.

Protocole :
1. Découpage stratifié 80 / 20 (le jeu de test n'est utilisé qu'à la fin).
2. Comparaison de 3 modèles en validation croisée stratifiée (5 plis) sur le train.
3. Choix du seuil de décision sur les probabilités hors-pli du train :
   - seuil « F1 max » ;
   - seuil « rappel ≥ 90 % » (priorité maintenance : ne pas rater de panne).
4. Ré-entraînement sur tout le train, évaluation unique sur le test.

Sorties : reports/metrics.json, reports/metrics.md, reports/figures/*.png,
          models/failure_model.joblib, data/processed/predictions.csv

Usage :
    python src/train.py
"""
from __future__ import annotations

import json
from pathlib import Path

import joblib
import matplotlib
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_predict, train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from etl import MODE_COLS, load_raw
from features import FEATURES, xy

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
FIG = REPORTS / "figures"
MODELS = ROOT / "models"
SEED = 42
RECALL_TARGET = 0.90

# Palette (validée daltonisme) – voir README
BLUE, ORANGE, AQUA, RED, INK, INK2, GRID = "#257de0", "#f47230", "#00b894", "#dc3c3d", "#191919", "#666666", "#e6e6e6"


def candidates() -> dict:
    return {
        "Régression logistique": make_pipeline(
            StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=2000, random_state=SEED)
        ),
        "Random Forest": RandomForestClassifier(
            n_estimators=400, min_samples_leaf=2, class_weight="balanced_subsample", n_jobs=-1, random_state=SEED
        ),
        "Gradient Boosting (HGB)": HistGradientBoostingClassifier(
            learning_rate=0.08, max_iter=400, max_leaf_nodes=31, l2_regularization=1.0,
            class_weight="balanced", random_state=SEED,
        ),
    }


def best_f1_threshold(y: np.ndarray, p: np.ndarray) -> float:
    prec, rec, thr = precision_recall_curve(y, p)
    f1 = 2 * prec[:-1] * rec[:-1] / np.clip(prec[:-1] + rec[:-1], 1e-12, None)
    return float(thr[int(np.argmax(f1))])


def recall_threshold(y: np.ndarray, p: np.ndarray, target: float) -> float:
    """Plus haut seuil qui garde un rappel >= target (donc la meilleure précision possible)."""
    _, rec, thr = precision_recall_curve(y, p)
    ok = np.where(rec[:-1] >= target)[0]
    return float(thr[ok[-1]]) if len(ok) else float(thr[0])


def scores(y: np.ndarray, p: np.ndarray, thr: float) -> dict:
    pred = (p >= thr).astype(int)
    tn, fp, fn, tp = confusion_matrix(y, pred).ravel()
    return {
        "threshold": round(thr, 4),
        "recall": round(recall_score(y, pred), 4),
        "precision": round(precision_score(y, pred, zero_division=0), 4),
        "f1": round(f1_score(y, pred), 4),
        "tp": int(tp), "fp": int(fp), "fn": int(fn), "tn": int(tn),
    }


def style(ax, title: str) -> None:
    ax.set_title(title, loc="left", fontsize=12, color=INK, pad=10)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GRID)
    ax.tick_params(colors=INK2, labelsize=9)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def main() -> None:
    FIG.mkdir(parents=True, exist_ok=True)
    MODELS.mkdir(exist_ok=True)

    raw = load_raw()
    X, y = xy(raw)
    idx_tr, idx_te = train_test_split(raw.index, test_size=0.2, stratify=y, random_state=SEED)
    X_tr, X_te, y_tr, y_te = X.loc[idx_tr], X.loc[idx_te], y.loc[idx_tr].values, y.loc[idx_te].values
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=SEED)

    # 1) Comparaison des modèles en validation croisée
    cv_results, oof = {}, {}
    for name, model in candidates().items():
        p = cross_val_predict(model, X_tr, y_tr, cv=cv, method="predict_proba")[:, 1]
        oof[name] = p
        thr = best_f1_threshold(y_tr, p)
        cv_results[name] = {"pr_auc": round(average_precision_score(y_tr, p), 4), **scores(y_tr, p, thr)}
        print(f"[CV] {name:26s} PR-AUC={cv_results[name]['pr_auc']:.3f}  F1={cv_results[name]['f1']:.3f}  "
              f"rappel={cv_results[name]['recall']:.3f}")

    best_name = max(cv_results, key=lambda n: cv_results[n]["f1"])
    thr_f1 = best_f1_threshold(y_tr, oof[best_name])
    thr_rec = recall_threshold(y_tr, oof[best_name], RECALL_TARGET)
    print(f"Modèle retenu : {best_name} | seuil F1={thr_f1:.3f} | seuil rappel>={RECALL_TARGET:.0%}={thr_rec:.3f}")

    # 2) Ré-entraînement sur tout le train, évaluation unique sur le test
    model = clone(candidates()[best_name]).fit(X_tr, y_tr)
    p_te = model.predict_proba(X_te)[:, 1]
    test = {
        "pr_auc": round(average_precision_score(y_te, p_te), 4),
        "roc_auc": round(roc_auc_score(y_te, p_te), 4),
        "operating_point_f1": scores(y_te, p_te, thr_f1),
        "operating_point_recall90": scores(y_te, p_te, thr_rec),
    }

    # Rappel par mode de panne (sur le test, seuil F1)
    pred_te = p_te >= thr_f1
    modes_te = raw.loc[idx_te, MODE_COLS]
    by_mode = {}
    for m in MODE_COLS:
        mask = modes_te[m].values == 1
        if mask.sum():
            by_mode[m.upper()] = {"n": int(mask.sum()), "recall": round(float(pred_te[mask].mean()), 4)}
    test["recall_by_mode"] = by_mode

    # Baseline naïve : règle « usure outil >= 200 min »
    base_pred = (X_te["tool_wear_min"].values >= 200).astype(int)
    test["baseline_rule_wear200"] = {
        "recall": round(recall_score(y_te, base_pred), 4),
        "f1": round(f1_score(y_te, base_pred), 4),
    }

    metrics = {
        "dataset": "AI4I 2020 Predictive Maintenance (UCI, 10 000 cycles, 3,39 % de pannes)",
        "split": {"train": int(len(y_tr)), "test": int(len(y_te)), "test_failures": int(y_te.sum())},
        "features": FEATURES,
        "cv_comparison": cv_results,
        "selected_model": best_name,
        "test": test,
    }
    (REPORTS / "metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")
    joblib.dump({"model": model, "features": FEATURES, "threshold_f1": thr_f1, "threshold_recall90": thr_rec},
                MODELS / "failure_model.joblib")

    # 3) Prédictions pour Power BI : hors-pli pour le train, modèle final pour le test
    risk = pd.Series(index=raw.index, dtype=float)
    risk.loc[idx_tr] = oof[best_name]
    risk.loc[idx_te] = p_te
    pred_df = pd.DataFrame({
        "udi": raw["udi"],
        "split": np.where(raw.index.isin(idx_te), "test", "train"),
        "risk_score": risk.round(4),
        "predicted_failure": (risk >= thr_f1).astype(int),
        "alert_recall90": (risk >= thr_rec).astype(int),
    })
    pred_df.to_csv(ROOT / "data" / "processed" / "predictions.csv", index=False)

    write_markdown(metrics)
    plot_figures(model, X_te, y_te, p_te, thr_f1, thr_rec, cv_results, best_name)
    print(json.dumps(test, indent=2, ensure_ascii=False))


def write_markdown(m: dict) -> None:
    t = m["test"]
    f1p, r90 = t["operating_point_f1"], t["operating_point_recall90"]
    lines = [
        "# Résultats du modèle de prédiction des pannes",
        "",
        f"Jeu de test : {m['split']['test']} cycles dont {m['split']['test_failures']} pannes (jamais vus à l'entraînement).",
        "",
        "## Comparaison des modèles (validation croisée 5 plis sur le train)",
        "",
        "| Modèle | PR-AUC | Rappel | Précision | F1 |",
        "|---|---:|---:|---:|---:|",
    ]
    for name, r in m["cv_comparison"].items():
        flag = " (retenu)" if name == m["selected_model"] else ""
        lines.append(f"| {name}{flag} | {r['pr_auc']:.3f} | {r['recall']:.3f} | {r['precision']:.3f} | {r['f1']:.3f} |")
    lines += [
        "",
        f"## Test : {m['selected_model']}",
        "",
        f"PR-AUC = {t['pr_auc']:.3f} · ROC-AUC = {t['roc_auc']:.3f}",
        "",
        "| Point de fonctionnement | Seuil | Rappel | Précision | F1 | Pannes détectées | Fausses alertes |",
        "|---|---:|---:|---:|---:|---:|---:|",
        f"| F1 max | {f1p['threshold']:.3f} | {f1p['recall']:.3f} | {f1p['precision']:.3f} | {f1p['f1']:.3f} | "
        f"{f1p['tp']}/{f1p['tp'] + f1p['fn']} | {f1p['fp']} |",
        f"| Rappel ≥ 90 % | {r90['threshold']:.3f} | {r90['recall']:.3f} | {r90['precision']:.3f} | {r90['f1']:.3f} | "
        f"{r90['tp']}/{r90['tp'] + r90['fn']} | {r90['fp']} |",
        f"| Règle métier « usure ≥ 200 min » | – | {t['baseline_rule_wear200']['recall']:.3f} | – | "
        f"{t['baseline_rule_wear200']['f1']:.3f} | – | – |",
        "",
        "## Rappel par mode de panne (test, seuil F1 max)",
        "",
        "| Mode | Pannes | Rappel |",
        "|---|---:|---:|",
    ]
    for mode, r in t["recall_by_mode"].items():
        lines.append(f"| {mode} | {r['n']} | {r['recall']:.2f} |")
    lines.append("")
    (REPORTS / "metrics.md").write_text("\n".join(lines), encoding="utf-8")


def plot_figures(model, X_te, y_te, p_te, thr_f1, thr_rec, cv_results, best_name) -> None:
    # Courbe précision-rappel avec les deux points de fonctionnement
    prec, rec, _ = precision_recall_curve(y_te, p_te)
    fig, ax = plt.subplots(figsize=(6.4, 4.4), dpi=150)
    ax.plot(rec, prec, color=BLUE, linewidth=2)
    for thr, label, color in ((thr_f1, "F1 max", INK), (thr_rec, "rappel ≥ 90 %", ORANGE)):
        s = scores(y_te, p_te, thr)
        ax.scatter([s["recall"]], [s["precision"]], s=60, color=color, edgecolor="white", linewidth=2, zorder=3)
        ax.annotate(f"{label}\nR={s['recall']:.2f}  P={s['precision']:.2f}", (s["recall"], s["precision"]),
                    xytext=(-110, -38), textcoords="offset points", fontsize=8.5, color=INK)
    ax.set_xlabel("Rappel", color=INK2)
    ax.set_ylabel("Précision", color=INK2)
    ax.set_xlim(0, 1.02)
    ax.set_ylim(0, 1.05)
    style(ax, f"Courbe précision-rappel (test) – {best_name}")
    fig.tight_layout()
    fig.savefig(FIG / "pr_curve.png")
    plt.close(fig)

    # Matrice de confusion au seuil F1
    cm = confusion_matrix(y_te, (p_te >= thr_f1).astype(int))
    fig, ax = plt.subplots(figsize=(4.6, 4.0), dpi=150)
    ax.imshow(cm, cmap="Blues", norm=matplotlib.colors.LogNorm(vmin=1, vmax=cm.max()))
    labels = [["Vrai négatif", "Fausse alerte"], ["Panne manquée", "Panne détectée"]]
    for i in range(2):
        for j in range(2):
            dark = cm[i, j] > 100
            ax.text(j, i, f"{cm[i, j]}\n{labels[i][j]}", ha="center", va="center", fontsize=9,
                    color="white" if dark else INK)
    ax.set_xticks([0, 1], ["Prédit : OK", "Prédit : panne"])
    ax.set_yticks([0, 1], ["Réel : OK", "Réel : panne"])
    ax.tick_params(colors=INK2, labelsize=9, length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_title("Matrice de confusion (test, seuil F1 max)", loc="left", fontsize=11, color=INK)
    fig.tight_layout()
    fig.savefig(FIG / "confusion_matrix.png")
    plt.close(fig)

    # Importance des variables par permutation (F1 sur le test)
    from sklearn.inspection import permutation_importance

    class _Thr:
        def __init__(self, m, t):
            self.m, self.t = m, t

        def fit(self, *a):
            return self

        def predict(self, X):
            return (self.m.predict_proba(X)[:, 1] >= self.t).astype(int)

    imp = permutation_importance(_Thr(model, thr_f1), X_te, y_te, scoring="f1", n_repeats=10, random_state=SEED)
    order = np.argsort(imp.importances_mean)
    fig, ax = plt.subplots(figsize=(6.4, 4.2), dpi=150)
    ax.barh(np.array(X_te.columns)[order], imp.importances_mean[order], color=BLUE, height=0.6)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    style(ax, "Importance des variables (baisse de F1 par permutation)")
    ax.grid(axis="y", visible=False)
    fig.tight_layout()
    fig.savefig(FIG / "feature_importance.png")
    plt.close(fig)


if __name__ == "__main__":
    main()
