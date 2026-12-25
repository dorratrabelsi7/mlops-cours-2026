# Journal de bord

**Équipe :** @dorratrabelsi7 (Dorra Trabelsi), en solo avec l'accord de l'enseignant
**Repo :** https://github.com/dorratrabelsi7/mlops-cours-2026
**Dataset :** german-credit (fil rouge)
**Extension :** @dorratrabelsi7 → ext/drift-predictions
([déclaration](https://github.com/mlops-itbs-2026/mlops-cours-2026/issues/11))

> Journal rédigé le 25 décembre 2026 à partir de l'historique Git, des PR et des rapports de lab.
> Les dates sont celles des commits ; S1, S2… numérotent les sessions de travail.

## S1 — 2026-11-03 — Labs 0 et 1 : installation, données et suivi des runs

- **Fait :** cluster et outils (#1), données versionnées avec DVC, entraînement suivi dans MLflow,
  recherche de réglages (22 runs).
- **Bloqué / appris :** script de vérification non exécutable, corrigé (#2).
- **Prochaine étape :** feature store et fin du Lab 1.

## S2 — 2026-11-09 — Lab 1 : feature store et reproductibilité

- **Fait :** Feast (`scoring_v1`), instructions pour tout reproduire (#3).
- **Prochaine étape :** orchestrer l'entraînement.

## S3 — 2026-11-10 — Lab 2 : pipelines Kubeflow et Airflow

- **Fait :** le même pipeline dans les deux outils, rapport de comparaison (#4).
- **Prochaine étape :** arrêter le pipeline quand les données sont mauvaises.

## S4 — 2026-11-17 — Labs 3 et 4 : gates de validation et image de l'API

- **Fait :** contrat Great Expectations, détection de drift, validation du modèle (#5) ; API FastAPI
  avec le modèle ONNX (#6).
- **Bloqué / appris :** image de 535 Mo, ramenée à 402 Mo en retirant des dépendances inutiles.
- **Prochaine étape :** servir l'API sur Kubernetes.

## S5 — 2026-11-19 — Labs 5 et 6 : KServe, CI/CD et ré-entraînement

- **Fait :** autoscaling, canary et test de charge (#10) ; CI GitHub Actions, Argo CD et
  ré-entraînement automatique (#13, #14, #15).
- **Bloqué / appris :** à plus de 500 utilisateurs, le débit ne monte plus : chaque pod est limité par
  son CPU.
- **Prochaine étape :** surveiller l'API.

## S6 — 2026-12-03 — Lab 7 : métriques de l'API

- **Fait :** métriques Prometheus et journal des prédictions (#20), mise en production par canary.
- **Prochaine étape :** tableaux de bord, alertes et drift.

## S7 — 2026-12-23 — Labs 0 à 7 : revalidation et monitoring

- **Fait :** corrections des Labs 0 à 6 (#21) ; Prometheus, Grafana, alertes et job de drift.
- **Bloqué / appris :** la numérotation du registre MLflow est repartie de v1 : le rapport du Lab 6 (novembre) parle
  des modèles v13 à v15, alors que le modèle en production aujourd'hui est la v7.
- **Prochaine étape :** terminer le Lab 7.

## S8 — 2026-12-24 — Labs 7, 8 et 9 : drift, gouvernance et RAG

- **Fait :** Lab 7 (#22), audit d'équité et de sécurité (#23), assistant RAG évalué avec Ragas (#24),
  extension `drift-predictions` (#25).
- **Bloqué / appris :** 8 Go de RAM ne suffisent pas pour tout lancer ensemble : il a fallu suspendre
  des services pendant le Lab 9. L'audit montre que le modèle en production a appris sur des données
  déformées par la démonstration du Lab 6.
- **Prochaine étape :** démonstration de l'extension et déploiement cloud.

## S9 — 2026-12-25 — Lab 10 : extension, cloud et documents

- **Fait :** démonstration de l'extension : première alerte 7 min 22 s après le début de la dérive ;
  API en ligne sur Cloud Run (#26) ; ADR-0001 à 0003, dataset card et README ; rapport et poster
  (#29), slides et vidéo. Pipeline rejoué depuis un clone neuf : mêmes données, mêmes métriques.
- **Bloqué / appris :** le modèle v8, entraîné sur les bonnes données, ne décide pas mieux que la v7 :
  pas de promotion (ADR-0003).
- **Corrigé :** le seuil de l'alerte précoce avait été choisi avec la v8 ; sur la v7 il ne détectait que
  48,5 % des dérives modérées. Passé de 0,2 à 0,15 : 88,5 %, toujours sans fausse alerte sur 200 tirages.
- **Prochaine étape :** répétitions pour la soutenance du 9 janvier 2027.
