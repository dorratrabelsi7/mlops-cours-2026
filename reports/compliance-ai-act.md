# Rapport de conformité — AI Act et RGPD — `scoring-model` v7

Travail individuel (`dorratrabelsi7`) · Date : 2026-12-24 · Système : API `scoring-api:2.1.11`,
InferenceService `scoring-model`, namespace `scoring` (cluster local kind)

## 1. Classification du risque

- **Usage pédagogique (réel aujourd'hui)** : le système n'est ni mis sur le marché ni utilisé
  pour une décision. Aucune obligation de l'AI Act ne s'applique en pratique.
- **Usage visé (octroi de crédit)** : **haut risque**. L'annexe III, point 5 b), vise les systèmes
  qui évaluent la solvabilité des personnes physiques ou établissent leur score de crédit, sauf
  détection de fraude.

| Texte | Échéance | État au 24/12/2026 |
|---|---|---|
| AI Act, interdictions (art. 5) | 2 février 2025 | applicable |
| AI Act, transparence (art. 50) | 2 août 2026 | applicable |
| AI Act, haut risque de l'annexe III | 2 décembre 2027, reporté par le règlement (UE) 2026/1744 | pas encore applicable |
| RGPD, dont art. 22 | 25 mai 2018 | applicable |
| Directive (UE) 2023/2225, crédit aux consommateurs | 20 novembre 2026 | applicable, selon la transposition nationale |

Le report de l'AI Act ne donne donc pas de délai pour tout : le RGPD et la directive crédit
imposent déjà intervention humaine et explication.

## 2. Checklist AI Act

| Obligation (système à haut risque) | Comment le projet y répond | Preuve |
|---|---|---|
| Gestion des risques (art. 9) | Partiel : risques d'équité et de sécurité mesurés, seuils d'alerte ; pas de processus formel | `model-card/model-card.md`, `monitoring/runbooks.md` |
| Données et gouvernance des données (art. 10) | Partiel : données versionnées et validées ; représentativité insuffisante, champion entraîné sur un lot altéré | `dvc.lock`, `gx/`, Model Card § 6 |
| Documentation technique (art. 11) | Oui, à l'échelle du prototype | Model Card, `docs/dataset-card.md` |
| Journalisation (art. 12) | Partiel : chaque prédiction est journalisée (version, score, entrées), mais 72 h seulement | Loki, `packaging/app/serve.py`, `infra/monitoring/values-loki.yaml` |
| Transparence (art. 13) | Partiel : seuil, limites et usages interdits documentés ; explications produites hors ligne | Model Card § 2 et 9, `reports/explanations_local.md` |
| Contrôle humain (art. 14) | Non : aucune interface de revue ni procédure de recours | écart, § 4 |
| Exactitude, robustesse, cybersécurité (art. 15) | Partiel : tests, canary, suivi de dérive, scans, moindre privilège | `tests/`, `reports/rapport-m7.md`, `reports/trivy_*.txt`, `k8s/rbac-scoring.yaml` |

## 3. Preuves produites

| Fichier | Ce qu'il prouve |
|---|---|
| `reports/trivy_full.txt`, `reports/trivy_critical.txt` | vulnérabilités de l'image du Lab 4 |
| `reports/trivy_distroless.txt`, `packaging/Dockerfile.distroless` | image durcie : 21 HIGH au lieu de 53 |
| `reports/modelscan_pickle.{txt,json}`, `reports/modelscan_onnx.txt` | pickle piégé détecté ; ONNX non exécutable |
| `reports/fairness_baseline.{txt,json}` | disparités par attribut sensible, au seuil réel |
| `reports/fairness_mitigated.{txt,json}` | cinq stratégies comparées et test de proxy |
| `reports/shap_*.png`, `reports/shap_importance.json` | influence de chaque variable |
| `reports/explanations_local.md` | motifs de trois décisions et test contrefactuel |
| `model-card/model-card.md` | usage prévu, limites, décision d'atténuation |
| `k8s/rbac-scoring.yaml` | identité minimale de l'API |
| `k8s/mlflow-creds-source.yaml` | secrets synchronisés, aucune valeur dans Git |

## 4. Écarts identifiés

**Mesurés**

- Le champion v7 a appris sur des données artificiellement multipliées par 1,5 (`age`,
  `duration`, `credit_amount`). La gate de promotion ne l'a pas vu.
- Le ratio d'acceptation est sous 0,8 pour les trois attributs sensibles.
- Sur un cas limite, changer un seul attribut sensible fait refuser le crédit.
- Trois groupes comptent moins de 30 personnes : l'équité n'y est pas démontrable.
- 53 vulnérabilités HIGH dans l'image du Lab 4, encore 21 dans l'image durcie, qui n'est pas
  déployée en production.

**Non prouvables automatiquement**

- Contrôle humain effectif, formation des analystes, traitement des contestations.
- Comité d'éthique et validation de la décision d'atténuation par un responsable.
- Conservation de la documentation technique pendant 10 ans.
- Base légale du traitement et information des personnes ; les demandes journalisées sont des
  données personnelles.

## 5. Recommandations

1. **Tout de suite** : ré-entraîner sur les données d'origine et évaluer champion et challenger
   sur un même jeu de test fixe.
2. Ajouter une gate d'équité à la promotion, avec des intervalles de confiance.
3. Retirer `personal_status` et `foreign_worker`, ou justifier leur usage par écrit ; contrôler
   ensuite les proxies.
4. Mettre en place une revue humaine de tout refus, une explication remise au demandeur et une
   voie de recours.
5. Avant un usage réel : AIPD (RGPD, art. 35), analyse d'impact sur les droits fondamentaux
   (AI Act, art. 27), enregistrement dans la base de l'UE, audit annuel.
6. Déployer l'image durcie par la CI et bloquer toute vulnérabilité CRITICAL corrigeable.
7. Collecter des données récentes, représentatives, avec des groupes assez grands.

## Sources

- Règlement (UE) 2024/1689 (AI Act) : <https://eur-lex.europa.eu/eli/reg/2024/1689/oj>
- Règlement (UE) 2026/1744 (Digital Omnibus) : <https://eur-lex.europa.eu/eli/reg/2026/1744/oj> ;
  synthèse : <https://www.whitecase.com/insight-alert/eu-ai-omnibus-enters-force-amending-ai-act>
- RGPD, règlement (UE) 2016/679 : <https://eur-lex.europa.eu/eli/reg/2016/679/oj>
- Directive (UE) 2023/2225, art. 18 : <https://eur-lex.europa.eu/eli/dir/2023/2225/oj>
- CJUE, 7 décembre 2023, C-634/21 (SCHUFA) : <https://eur-lex.europa.eu/eli/C/2024/913/oj/eng>
- CJUE, 27 février 2025, C-203/22 (Dun & Bradstreet Austria) :
  <https://curia.europa.eu/jcms/upload/docs/application/pdf/2025-02/cp250022en.pdf>
- Mitchell et al. (2019), *Model Cards for Model Reporting* ; Grömping (2019), *South German Credit
  Data* (UCI 522)

Dates vérifiées en ligne le 24/12/2026 ; ce document n'est pas un avis juridique.
