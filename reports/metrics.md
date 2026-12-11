# Résultats du modèle de prédiction des pannes

Jeu de test : 2000 cycles dont 68 pannes (jamais vus à l'entraînement).

## Comparaison des modèles (validation croisée 5 plis sur le train)

| Modèle | PR-AUC | Rappel | Précision | F1 |
|---|---:|---:|---:|---:|
| Régression logistique | 0.453 | 0.424 | 0.523 | 0.468 |
| Random Forest (retenu) | 0.893 | 0.845 | 0.912 | 0.877 |
| Gradient Boosting (HGB) | 0.873 | 0.816 | 0.909 | 0.860 |

## Test : Random Forest

PR-AUC = 0.873 · ROC-AUC = 0.971

| Point de fonctionnement | Seuil | Rappel | Précision | F1 | Pannes détectées | Fausses alertes |
|---|---:|---:|---:|---:|---:|---:|
| F1 max | 0.417 | 0.824 | 0.933 | 0.875 | 56/68 | 4 |
| Rappel ≥ 90 % | 0.100 | 0.912 | 0.446 | 0.599 | 62/68 | 77 |
| Règle métier « usure ≥ 200 min » | – | 0.382 | – | 0.214 | – | – |

## Rappel par mode de panne (test, seuil F1 max)

| Mode | Pannes | Rappel |
|---|---:|---:|
| TWF | 10 | 0.10 |
| HDF | 29 | 0.97 |
| PWF | 13 | 1.00 |
| OSF | 16 | 1.00 |
| RNF | 4 | 0.00 |
