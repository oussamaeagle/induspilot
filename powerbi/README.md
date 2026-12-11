# Rapport Power BI – guide de construction

Le pipeline Python produit toutes les données du rapport dans [`data/`](data/). Le fichier `.pbix` se construit dans Power BI Desktop en une trentaine de minutes à partir de ce guide. Un aperçu de la page principale est dans [`../reports/figures/dashboard_preview.png`](../reports/figures/dashboard_preview.png).

## 1. Charger les données

`Accueil > Obtenir les données > Texte/CSV`, puis charger les six fichiers de `powerbi/data/` :

| Table | Rôle | Clé |
|---|---|---|
| `fact_cycle` | Faits : 1 ligne par cycle, avec mesures capteurs, pannes, score de risque du modèle, `split` train/test | `udi` |
| `fact_failure_event` | Faits : 1 ligne par mode de panne déclenché | `udi`, `mode_code` |
| `dim_quality` | Dimension qualité produit (L / M / H) | `quality_code` |
| `dim_failure_mode` | Dimension mode de panne (TWF, HDF, PWF, OSF, RNF) | `mode_code` |
| `v_failure_by_wear` | Agrégat taux de panne par tranche d'usure outil | – |
| `model_metrics` | Métriques du modèle sur le jeu de test (2 points de fonctionnement) | – |

Dans Power Query, vérifier les types : `risk_score`, `torque_nm`, `*_temp_k` en nombre décimal (séparateur `.` → choisir les paramètres régionaux « Anglais (États-Unis) » si besoin).

## 2. Modèle (vue Modèle)

- `dim_quality[quality_code]` 1 → * `fact_cycle[quality_code]`
- `fact_cycle[udi]` 1 → * `fact_failure_event[udi]`
- `dim_failure_mode[mode_code]` 1 → * `fact_failure_event[mode_code]`

Créer une table vide `_Mesures` et y coller les mesures de [`measures.dax`](measures.dax).

## 3. Thème

`Affichage > Thèmes > Parcourir les thèmes` → [`induspilot_theme.json`](induspilot_theme.json) (palette testée pour le daltonisme).

## 4. Pages du rapport

**Page 1 – Vue d'ensemble**
- 4 cartes : `Cycles`, `Pannes`, `Taux de panne`, `MTBF (cycles)`
- Histogramme : `Taux de panne` par `dim_quality[quality_label]`
- Barres horizontales : `Événements de panne` par `dim_failure_mode[mode_label]`
- Histogramme : `v_failure_by_wear[failure_rate_pct]` par `wear_bin_start_min` (mise en forme conditionnelle rouge ≥ 200)
- Nuage de points : `rot_speed_rpm` × `torque_nm`, légende `machine_failure`
- Segments : qualité, lot

**Page 2 – Suivi par lot**
- Courbe : `Taux de panne` par `fact_cycle[lot]` (20 lots de 500 cycles)
- Courbe : moyenne `delta_temp_k` par lot
- Matrice : lot × mode de panne (`Événements de panne`)

**Page 3 – Maintenance prédictive**
- Cartes : `Rappel`, `Précision`, `F1`, `Rappel (mode rappel 90 %)` (filtre implicite `split = "test"` dans les mesures)
- Histogramme : `Cycles` par `risk_band` (Faible / Surveillance / Critique), filtre `split = test`
- Table « liste d'intervention » : cycles `risk_band = "Critique"` triés par `risk_score` décroissant, avec usure, couple, Δ température
- Table `model_metrics` (comparaison des deux seuils)

## 5. Contrôle

Avec aucun filtre : `Cycles` = 10 000, `Pannes` = 339, `Taux de panne` = 3,39 %. Sur la page 3, `Rappel` et `F1` doivent correspondre à `reports/metrics.md`.
