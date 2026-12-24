# Model Card — `scoring-model` v7 (aide à la décision de crédit à la consommation)

Travail individuel (`dorratrabelsi7`) · Dataset : `german-credit` · Date : 2026-12-24 ·
Statut : prototype pédagogique, ne décide d'aucun crédit réel

> Format : Mitchell et al., *Model Cards for Model Reporting* (FAT* 2019), sections 1 à 9,
> complétées par la sécurité de la chaîne (section 10) et le cadre réglementaire (section 11).
> Sources : `reports/fairness_baseline.json`, `reports/fairness_mitigated.json`,
> `reports/shap_importance.json`, MLflow (run du champion).

## 1. Détails du modèle

- **Nom / version** : `scoring-model` v7, alias `@champion` ; run MLflow
  `77da75bfdabb4ca8b9000895f39dc25b`, produit par le pipeline KFP `7128bbbe` (23/12/2026).
- **Type** : Pipeline scikit-learn, prétraitement (standardisation des 7 variables numériques,
  one-hot des 13 catégorielles) puis régression logistique (`C=0.1`, `class_weight=balanced`,
  `random_state=42`).
- **Sortie et décision** : probabilité que le demandeur soit mauvais payeur (`bad`). Demande
  refusée si P(`bad`) ≥ **0,3182**, seuil qui minimise le coût métier (accorder à un mauvais
  payeur coûte 5, refuser un bon payeur coûte 1).
- **Artefacts** : skops dans le Registry MLflow, ONNX (opset 17) pour l'API, image
  `ghcr.io/dorratrabelsi7/mlops-cours-2026/scoring-api:2.1.11`.
- **Traçabilité** : données par DVC (`dvc.lock`) et artefact MLflow du lot de ré-entraînement,
  paramètres et métriques dans MLflow, déploiements par commits (Argo CD).
- **Auteurs / contact / licence / citation** : `dorratrabelsi7`, via les issues du dépôt GitHub.
  Données sous CC BY 4.0 : Hofmann, H. (1994), *Statlog (German Credit Data)*, UCI,
  <https://doi.org/10.24432/C5NC77>.

## 2. Usage prévu

- **Usage primaire** : exercice de MLOps ; au mieux, une aide à un analyste crédit qui reste
  maître de la décision.
- **Utilisateurs visés** : étudiants et enseignants du cours.
- **Usages interdits (hors périmètre)** :
  - refuser ou accorder automatiquement un crédit, sans examen humain ;
  - fixer un taux, un plafond ou une garantie à partir du score ;
  - l'appliquer à une autre population (autre pays, demandeurs actuels) ;
  - utiliser l'âge, le statut personnel ou la nationalité pour cibler ou exclure un groupe ;
  - le réutiliser pour l'assurance, le logement ou l'emploi.

## 3. Facteurs

- **Attributs sensibles** (section `sensitive` de `dataset.yaml`) : `age` (`<25` / `>=25`),
  `personal_status` (statut marital et sexe), `foreign_worker`.
- **Le modèle les utilise-t-il directement ?** Oui, les trois sont des variables d'entrée.
- **Proxies** : même sans la colonne, le groupe se devine à partir des autres variables.

| Attribut retiré | AUC du test de proxy | Variables les plus révélatrices |
|---|---|---|
| `age` | 0,77 | housing (0,69), personal_status (0,67), employment (0,63) |
| `personal_status` | 0,71 | age (0,64), housing (0,61), employment (0,61) |
| `foreign_worker` | 0,78 | duration (0,77), property_magnitude (0,67), purpose (0,67) |

- **Facteurs d'environnement** : montants en Deutsche Mark des années 1970 ; inflation, droit du
  crédit et comportements de remboursement ont changé.

## 4. Métriques

### Performance globale (jeu de test, seuil 0,3182)

| Mesure | Champion v7 | Tout refuser | Tout accepter |
|---|---|---|---|
| ROC AUC | 0,803 | 0,5 | 0,5 |
| Rappel (mauvais payeurs refusés) | 0,867 | 1 | 0 |
| Précision | 0,444 | 0,300 | — |
| F1 | 0,588 | 0,462 | 0 |
| Accuracy | 0,635 | 0,300 | 0,700 |
| Taux de refus | 58,5 % | 100 % | 0 % |
| Coût métier | **105** | 140 | 300 |

Matrice de confusion : 75 bons payeurs acceptés, 65 refusés à tort, 52 mauvais payeurs refusés,
8 acceptés. L'accuracy est inférieure à « tout accepter » : c'est voulu, le seuil optimise le
coût métier.

Le run MLflow affiche d'autres valeurs (ROC AUC 0,809, coût 108) : elles ont été mesurées sur le
lot modifié du ré-entraînement (section 6), pas sur ce jeu de test.

### Performance par groupe

Refus = P(`bad`) ≥ seuil. TPR : mauvais payeurs refusés. FPR : **bons** payeurs refusés à tort.

#### age

| Groupe | n | Défaut réel | Refus [IC 95 %] | TPR | FPR | Coût/demande |
|---|---|---|---|---|---|---|
| <25 | 39 | 49% | 69% [55% ; 83%] | 89% | 50% | 0.51 |
| >=25 | 161 | 25% | 56% [47% ; 63%] | 85% | 46% | 0.53 |

#### personal_status

| Groupe | n | Défaut réel | Refus [IC 95 %] | TPR | FPR | Coût/demande |
|---|---|---|---|---|---|---|
| female div/dep/mar | 61 | 33% | 70% [57% ; 80%] | 95% | 59% | 0.48 |
| male div/sep | 9 | 33% | 67% [33% ; 100%] | 100% | 50% | 0.33 |
| male mar/wid | 12 | 25% | 58% [25% ; 88%] | 67% | 56% | 0.83 |
| male single | 118 | 29% | 52% [42% ; 60%] | 82% | 39% | 0.53 |

#### foreign_worker

| Groupe | n | Défaut réel | Refus [IC 95 %] | TPR | FPR | Coût/demande |
|---|---|---|---|---|---|---|
| no | 6 | 17% | 33% [0% ; 84%] | 100% | 20% | 0.17 |
| yes | 194 | 30% | 59% [51% ; 66%] | 86% | 47% | 0.54 |

### Indicateurs d'équité

| Attribut | Écart de parité (refus) | Ratio d'acceptation (règle des 4/5) | Écart equalized odds |
|---|---|---|---|
| `age` | 0,133 | 0,70 (< 0,8) | 0,042 |
| `personal_status` | 0,188 | 0,61 (< 0,8) | 0,333 (petits groupes) |
| `foreign_worker` | 0,259 | 0,61 (< 0,8) | 0,274 (petit groupe) |

## 5. Données d'évaluation

- 200 demandes (20 % du jeu), tirage stratifié sur la cible, `random_state=42` : 140 `good`,
  60 `bad`. Elles n'ont pas servi à l'entraînement.
- **Limites** : trois groupes comptent moins de 30 demandes (`male div/sep` 9, `male mar/wid` 12,
  `foreign_worker = no` 6). Leurs taux ne permettent aucune conclusion. Même pour l'âge, les
  intervalles se chevauchent (39 jeunes).
- Le seuil est choisi et évalué sur ce type de petit échantillon : le coût réel est incertain.

## 6. Données d'entraînement

- **Source** : Statlog German Credit (UCI 144), 1 000 demandes **accordées** par une banque
  allemande en 1973-1975, publiées en 1994, licence CC BY 4.0 ; 800 lignes d'entraînement.
- **Écart majeur propre à la v7.** Ce champion vient de la démonstration de ré-entraînement
  continu (Lab 6) : `age`, `duration` et `credit_amount` y étaient **multipliés par 1,5** pour
  simuler une dérive. Le standardiseur du modèle le confirme : âge moyen appris 53,0 ans contre
  35,3 dans les vraies données, durée 31,2 mois contre 20,8. Le modèle en production sous-estime
  donc l'effet de ces trois variables sur les demandes normales.
- **Représentativité** : aucune information sur les demandes refusées à l'époque (biais de
  sélection) ; `bad` est surreprésenté (30 %) ; population sans rapport avec celle de 2026.
- **Qualité des attributs sensibles** : la version corrigée (UCI 522, Grömping 2019) signale des
  erreurs de codage ; le sexe ne peut pas être déduit de façon fiable de `personal_status`.

## 7. Analyse quantitative

**Disparités.** Les moins de 25 ans sont plus refusés (69 % contre 56 %). Une partie de l'écart
suit le risque observé (49 % de défauts contre 25 %) ; à risque réel égal, l'écart est faible
(FPR 50 % contre 46 %). Pour `personal_status`, l'écart le plus net entre groupes assez grands
concerne les bons payeurs : 59 % de refus à tort pour `female div/dep/mar` contre 39 % pour
`male single`.

**Atténuation** (`reports/fairness_mitigated.txt`, attribut `age`) :

| Stratégie | Données d'entraînement | Coût | Écart de parité | Ratio d'acceptation | Écart EO | Attribut en production |
|---|---|---|---|---|---|---|
| Champion v7 | lot × 1,5 | 105 | 0,133 | 0,70 | 0,042 | oui |
| ThresholdOptimizer, objectif accuracy | modèle v7 | 248 | 0,040 | 0,96 | 0,037 | oui |
| ThresholdOptimizer, objectif coût | modèle v7 | 120 | 0,013 | 0,97 | 0,117 | oui |
| Référence : même modèle ré-entraîné | origine | 108 | 0,173 | 0,57 | 0,094 | oui |
| Sans la colonne `age` | origine | 111 | 0,154 | 0,60 | 0,094 | non |
| ExponentiatedGradient, objectif coût | origine | 116 | 0,065 | 0,83 | 0,118 | non |

Les variantes ré-entraînées utilisent les données d'origine : elles se comparent à la ligne
« Référence » (calculée à part), pas au champion v7.

- **Retirer `age` ne suffit pas** : l'écart de parité passe seulement de 0,173 à 0,154, car
  d'autres variables trahissent l'âge (AUC 0,77).
- **ThresholdOptimizer** égalise les refus, mais son objectif par défaut fait plus que doubler le
  coût. Réglé sur le coût, il coûte +14 %, augmente l'écart equalized odds en test et applique
  un seuil différent selon l'âge, difficile à défendre en droit.
- **ExponentiatedGradient** ramène le ratio au-dessus de 0,8 pour +7 % par rapport à la référence,
  sans utiliser l'âge en production ; mais l'écart equalized odds ne baisse pas en test et ses
  décisions sont en partie aléatoires.
- **Décision** : aucune atténuation déployée dans ce prototype. Critère retenu : l'égalité des
  refus à tort (FPR), car la question est « un bon payeur a-t-il la même chance quel que soit son
  groupe ? ». Priorité : ré-entraîner sur les données d'origine, puis tester une contrainte à
  l'entraînement avec davantage de données.

**Explicabilité (SHAP).** Variables les plus influentes : `checking_status` (0,534),
`savings_status` (0,278), `installment_commitment` (0,253), `credit_history` (0,247), `purpose`
(0,230). Attributs sensibles : `personal_status` 6e, `foreign_worker` 16e, `age` 17e sur 20.

Trois cas (`reports/explanations_local.md`) :

- **Refus net** (demande 230, P = 0,884) : compte à découvert, autres crédits en cours, aucun
  bien connu. Changer un attribut sensible ne change pas la décision.
- **Accord net** (demande 160, P = 0,032) : pas de compte courant, mensualité faible, épargne.
- **Cas limite** (demande 807, P = 0,318, accordée de justesse) : avoir moins de 25 ans, **ou** un
  autre statut personnel, **ou** être travailleur étranger suffirait à faire refuser le crédit.
  C'est un traitement différencié direct.

## 8. Considérations éthiques

- **Biais historiques** : le modèle reproduit les décisions et la société des années 1970.
- **Discrimination directe** : trois attributs protégés sont des entrées du modèle et peuvent
  renverser une décision limite.
- **Discrimination indirecte** : logement et emploi trahissent l'âge ; supprimer une colonne ne
  protège pas.
- **Coût social** : 46 % des bons payeurs du test sont refusés. La matrice de coûts ne compte que
  le point de vue de la banque, pas le préjudice du demandeur.

## 9. Mises en garde et recommandations

- Ne pas utiliser la v7 pour une décision réelle, ni conclure sur les groupes de moins de
  30 personnes.
- Ne pas présenter SHAP comme une causalité : il décrit le modèle, pas la réalité.
- Avant tout usage réel : ré-entraîner sur des données non altérées, récentes et
  représentatives ; retirer ou justifier chaque attribut sensible ; organiser une revue humaine
  et un recours ; suivre l'équité en production.
- Ajouter à la gate de promotion une comparaison sur un jeu de test **fixe** : la v7 a été promue
  sur son propre lot modifié, ce qui a masqué le problème.

## 10. Sécurité de la chaîne

- **Image** (`reports/trivy_critical.txt`, 24/12/2026) : `scoring-api:1.0.0` contient 53
  vulnérabilités HIGH et aucune CRITICAL, toutes dans les paquets Debian et sans correctif
  publié. Aucune HIGH/CRITICAL dans les paquets Python.
- **Image durcie** : `scoring-api:distroless` (base `dhi.io/python:3.12-debian13`, Python 3.12.16, UID
  65532, sans shell) passe à **21 HIGH et 0 CRITICAL**, soit 60 % de moins
  (`reports/trivy_distroless.txt`) : 20 dans les paquets Debian et 1 dans `setuptools` 70.3.0
  (CVE-2025-47273), corrigeable en 78.1.1. L'API y répond `healthy` et rend la même probabilité
  que l'image d'origine sur la requête de test. Elle n'est pas plus légère (454 Mo sur disque
  contre 402) et n'est **pas encore déployée** : la production utilise l'image de la CI.
- **ModelScan** : le pickle piégé est détecté (1 CRITICAL, `posix.system`, code retour 1), le
  pickle sain passe (0). ONNX renvoie 3 : le format est ignoré, « aucun problème » ne veut pas
  dire « analysé ». Une CI doit donc échouer sur les codes 1 et 2, pas 3.
- **skops** (Registry) : seul type hors liste de confiance, `numpy.dtype`, autorisé
  explicitement.
- **RBAC** : `scoring-sa` ne peut lire qu'un seul Secret nommé, sans jeton d'API monté
  (`create pods` : no, `list secrets` : no).
- **Secrets** : `s3-credentials` est synchronisé par External Secrets Operator ; aucune valeur
  dans Git. Supprimé, il est recréé automatiquement (vérifié).

## 11. Cadre réglementaire

- **AI Act** : utilisé pour de vrais crédits, ce système serait **à haut risque** (règlement (UE)
  2024/1689, annexe III, point 5 b). Obligations applicables au 2 décembre 2027, après le report
  du règlement (UE) 2026/1744. Usage pédagogique : rien n'est mis sur le marché.
- **RGPD, art. 22** : un score déterminant pour l'octroi est déjà une décision automatisée
  (CJUE, C-634/21). Intervention humaine et explication compréhensible sont dues.
- Détail, preuves et écarts : `reports/compliance-ai-act.md`.
