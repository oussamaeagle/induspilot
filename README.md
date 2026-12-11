# IndusPilot – performance industrielle et prédiction des pannes

Tableau de bord des performances d'une ligne de production et modèle de maintenance prédictive, construits sur le jeu de données public **AI4I 2020 Predictive Maintenance** (UCI, 10 000 cycles machine, 3,39 % de pannes).

**Stack :** Python (pandas, scikit-learn), SQL (SQLite, modèle en étoile et vues KPI), Power BI (DAX, thème), pytest.

![Aperçu du tableau de bord](reports/figures/dashboard_preview.png)

## Résultats

Évaluation sur un jeu de test de **2 000 cycles (68 pannes)**, mis de côté avant tout entraînement ou réglage.

| Point de fonctionnement | Rappel | Précision | F1 | Pannes détectées | Fausses alertes |
|---|---:|---:|---:|---:|---:|
| **Seuil F1 max** | **0,82** | 0,93 | **0,875** | 56 / 68 | 4 |
| **Seuil « rappel ≥ 90 % »** (priorité maintenance) | **0,91** | 0,45 | 0,60 | 62 / 68 | 77 |
| Règle métier « usure outil ≥ 200 min » | 0,38 | – | 0,21 | – | – |

PR-AUC = 0,873 · ROC-AUC = 0,971. Détail complet : [`reports/metrics.md`](reports/metrics.md).

Le seuil est un choix métier : le premier minimise les fausses alertes, le second rate moins d'une panne sur dix au prix d'environ 7 % des cycles signalés pour inspection (139 sur 2 000).

**Lecture par mode de panne :** les pannes physiques (dissipation thermique, puissance, surcontrainte) sont détectées à 97–100 %. Les pannes d'usure outil (TWF) restent difficiles (1 sur 10), car dans ce jeu de données leur instant est tiré au hasard entre 200 et 240 min d'usure. Les pannes aléatoires (RNF) ne sont pas prévisibles par construction.

<p float="left">
  <img src="reports/figures/pr_curve.png" width="48%" />
  <img src="reports/figures/feature_importance.png" width="48%" />
</p>

## Démarche

1. **SQL** ([`sql/`](sql/)) : modèle en étoile (`fact_cycle`, `fact_failure_event`, `dim_quality`, `dim_failure_mode`) et vues KPI : taux de panne global, par qualité, par lot et par tranche d'usure, répartition des modes, liste de cycles à surveiller.
2. **Variables** ([`src/features.py`](src/features.py)) : grandeurs physiques dérivées des mécanismes de panne : écart de température process-air, puissance mécanique (couple × vitesse angulaire) et contrainte (usure × couple). Les indicateurs de mode de panne sont exclus pour éviter toute fuite de la cible.
3. **Modèle** ([`src/train.py`](src/train.py)) : comparaison en validation croisée stratifiée (5 plis) d'une régression logistique, d'une Random Forest et d'un Gradient Boosting, tous pondérés pour le déséquilibre des classes. Les seuils sont choisis sur les prédictions hors-pli du train, puis le jeu de test est évalué une seule fois.
4. **Power BI** ([`powerbi/`](powerbi/)) : tables exportées avec le score de risque de chaque cycle, mesures DAX (taux de panne, MTBF, rappel, précision, F1 recalculés dans le rapport), thème et guide de construction des 3 pages (vue d'ensemble, suivi par lot, maintenance prédictive).

## Lancer le projet

```bash
pip install -r requirements.txt
python run_all.py        # ETL SQL -> entraînement/évaluation -> exports Power BI + figures
pytest -q                # tests du pipeline (fuite de cible, variables, vues SQL)
```

Puis suivre [`powerbi/README.md`](powerbi/README.md) pour assembler le rapport dans Power BI Desktop.

## Structure

```
data/raw/ai4i2020.csv          jeu de données source (UCI, CC BY 4.0)
sql/schema.sql                 modèle en étoile
sql/kpi_views.sql              vues KPI
src/etl.py                     CSV -> SQLite
src/features.py                variables physiques
src/train.py                   comparaison de modèles, seuils, évaluation, figures
src/export_powerbi.py          exports CSV pour Power BI + aperçu du tableau de bord
powerbi/                       données, mesures DAX, thème, guide
reports/                       métriques et figures
tests/                         tests pytest
```

## Limites

- AI4I 2020 est un jeu de données **synthétique** qui reproduit des mécanismes de panne réalistes. Les performances sur des données réelles de capteurs seraient plus faibles et demanderaient des séries temporelles (tendances, dérives) que ce jeu n'a pas.
- Le « lot » est un regroupement de 500 cycles consécutifs, dérivé de l'identifiant ; le jeu ne contient pas d'horodatage.

## Source des données

S. Matzka, *Explainable Artificial Intelligence for Predictive Maintenance Applications*, AI4I 2020. UCI Machine Learning Repository, [doi:10.24432/C5HS5C](https://doi.org/10.24432/C5HS5C), licence CC BY 4.0.
