# ADR-0001 — Alerter tôt sur les prédictions, n'agir que sur la vérité terrain

- **Statut :** accepté
- **Date :** 2026-12-24
- **Auteur(s) :** @dorratrabelsi7
- **Relu par :** personne (travail en solo)
- **Périmètre :** extension ext/drift-predictions
- **Liens :** déclaration [#11](https://github.com/mlops-itbs-2026/mlops-cours-2026/issues/11),
  mesures : `reports/drift-predictions/calibration.md`

## Contexte

Le Lab 7 surveille les variables reçues par le modèle. Il ne dit pas si les réponses changent, ni
si elles sont encore bonnes. En crédit, le vrai résultat (remboursé ou non) n'est connu que des
mois après la décision. Il faut donc choisir ce qu'on surveille en attendant, et à partir de quand
on croit les vrais résultats. Contraintes : 8 Go de RAM, aucun service permanent en plus, et un
faux négatif qui coûte 5 fois un faux positif.

## Options envisagées

| Option | Avantages | Inconvénients |
|---|---|---|
| Drift des variables seul (Lab 7) | Déjà en place | Une variable peut dériver sans effet sur les décisions |
| Performance réelle seule | Mesure ce qui compte | Alerte beaucoup trop tard |
| Drift des prédictions, qui lance le ré-entraînement | Rapide, automatique | Ré-entraîne sans étiquettes, parfois sur des données corrompues |
| **Deux niveaux : prédictions puis performance** | Précoce et fiable | Deux alertes à régler et à expliquer |

## Décision

Nous utilisons deux alertes, avec deux rôles différents.

1. **`ScoringPredictionDrift` (warning)** : PSI du score ou de la décision > 0,15 sur 10 minutes,
   avec au moins 300 demandes. Elle demande une **enquête**, jamais un ré-entraînement.
2. **`ScoringPerformanceDegradation` (critical)** : coût métier réel par demande au-dessus de la
   référence de plus de 5 %, **borne basse de l'intervalle à 95 % comprise**, avec au moins 300
   résultats connus. Elle seule porte `ct_trigger`, donc peut lancer le ré-entraînement du Lab 6.

Seuils choisis sur 200 tirages par cas, avec le modèle en production (v7) :

| Réglage | Fausses alertes (trafic normal) | Détection (crédit × 2,5) |
|---|---|---|
| 100 demandes, PSI > 0,1 | 62,5 % | 95,5 % |
| 300 demandes, PSI > 0,1 | 3,5 % | 99 % |
| **300 demandes, PSI > 0,15** | **0 %** | **88,5 %** |
| 300 demandes, PSI > 0,2 | 0 % | 48,5 % |

Le seuil était d'abord de 0,2, choisi avec la v8 (91 % de détection). La même mesure sur la v7 ne
donne que 48,5 % : **le seuil dépend du modèle, il est à recalibrer à chaque promotion**.

La référence est propre à chaque version de modèle : comparer les réponses d'un nouveau modèle à
celles de l'ancien déclencherait une alerte à chaque déploiement.

## Conséquences

- **Positives :** une dérive est visible en quelques minutes ; la cause la plus fréquente, un bug de
  données, n'entraîne pas un nouveau modèle.
- **Négatives / dette acceptée :**
  - une dérive qui change la réalité sans changer les scores reste invisible jusqu'aux résultats ;
  - en vrai, on ne connaît le résultat que des crédits **accordés** : la performance mesurée serait
    biaisée. Ici, les résultats simulés existent pour toutes les demandes ;
  - pendant un canary, seule la version la plus récente est analysée ;
  - les demandes archivées sur S3 sont des données personnelles : une durée de conservation est à
    fixer avant tout usage réel.
- **Vérification :** `tests/test_drift_predictions.py`, `monitoring/calibrate_thresholds.py` et
  l'alerte `ScoringPredictionJobStale`. À rouvrir si les fausses alertes dépassent une par semaine.
