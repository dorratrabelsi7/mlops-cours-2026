# ADR-0003 — Garder le modèle v7 en production plutôt que promouvoir la v8

- **Statut :** accepté
- **Date :** 2026-12-25
- **Auteur(s) :** @dorratrabelsi7
- **Relu par :** personne (travail en solo)
- **Périmètre :** socle (Labs 6 et 8)
- **Liens :** `model-card/model-card.md`, `reports/fairness_baseline.txt`

## Contexte

La v7 vient de la démonstration de ré-entraînement du Lab 6 : `age`, `duration` et
`credit_amount` y étaient multipliés par 1,5. La v8 a donc été entraînée sur les données
d'origine, avec les mêmes réglages. Faut-il la mettre en production ?

## Options envisagées

Mesures sur les 200 demandes de `test.csv`, au seuil 0,3182 :

| Mesure | v7 (en production) | v8 (candidate) |
|---|---|---|
| ROC AUC | 0,803 | 0,809 |
| Coût métier (5 × FN + 1 × FP) | **105** | 108 |
| Refus des moins de 25 ans / des autres | 69 % / 56 % | 77 % / 60 % |
| Ratio d'acceptation (cible : 0,80) | **0,70** | 0,57 |
| Données d'entraînement | Déformées (× 1,5) | D'origine |

L'écart de coût n'est pas significatif (intervalle à 95 % : [-10 ; 12]). L'écart d'équité entre
les deux modèles ne l'est pas non plus ([-0,04 ; 0,13] sur l'écart de refus, 39 jeunes seulement).

## Décision

Nous gardons la v7. La v8 a de meilleures données d'entraînement, mais **aucune mesure ne montre
qu'elle décide mieux**, et l'équité, déjà insuffisante, serait plutôt moins bonne. Un changement
de production doit apporter une preuve. La v8 reste dans le registre, sous l'alias `challenger`.

## Conséquences

- **Positives :** pas de risque pris sans gain ; les audits du Lab 8 restent valables.
- **Négatives / dette acceptée :** le modèle servi sous-estime l'effet de trois variables ; les
  deux modèles ratent la règle des 4/5 pour l'âge, aucun ne convient à une décision réelle.
- **Vérification :** à rouvrir si l'alerte `ScoringPerformanceDegradation` se déclenche, ou avec
  un jeu de test plus grand.
