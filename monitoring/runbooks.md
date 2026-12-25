# Runbooks — service de scoring

Une section par alerte de `monitoring/scoring-alerts.yaml`. Chaque section répond à trois
questions : qu'est-ce que ça veut dire, comment confirmer, que faire. Les commandes supposent
les port-forwards du Lab 7 (Prometheus :9090, Grafana :3000) et `make pf`.

## ScoringHighLatency

**Signification** : la latence P95 de `/predict` dépasse 200 ms depuis 5 minutes.

**Confirmer** : dashboard `scoring-overview`, rangée « SLO », panneau P95 ; comparer avec le
RPS et le CPU des pods (rangée « Infra »).

```promql
histogram_quantile(0.95, sum by (revision, le) (rate(ml_inference_latency_seconds_bucket{namespace="scoring"}[5m])))
```

**Agir** :
- Une seule révision lente (canary) : `uv run python monitoring/canary_analysis.py`, puis
  rollback si la décision le demande.
- Toutes les révisions lentes et CPU saturé : vérifier que l'autoscaler a ajouté des pods
  (`kubectl get kpa -n scoring`), augmenter `maxReplicas` ou la limite CPU par un commit.
- Lots très gros (`/predict` avec des centaines d'instances) : voir le client, `MAX_BATCH`.

## ScoringErrorBudgetBurn

**Signification** : le budget d'erreur du SLO de disponibilité (99,5 % de requêtes sans 5xx)
se consomme 14,4 fois (fenêtre 1 h) ou 6 fois (fenêtre 6 h) trop vite. Critique.

**Confirmer** :

```promql
sum by (revision, code) (rate(http_requests_total{namespace="scoring",handler="/predict"}[5m]))
```

Logs dans Grafana (Explore, source Loki) :
`{namespace="scoring", container="kserve-container"} |= "Error"`.

**Agir** :
- Erreurs sur la seule révision canary : rollback immédiat
  (`uv run python -m pipelines.gitops rollback --push`).
- Erreurs partout après un déploiement : revenir à l'image précédente par un commit.
- Pods qui redémarrent (`kubectl get pods -n scoring`) : `kubectl describe pod`, OOMKilled ?

## ScoringDataDrift

**Signification** : le job Evidently (CronJob `scoring-drift`) mesure, sur la dernière heure
de demandes, une distribution d'au moins une variable trop éloignée des données
d'entraînement (PSI > 0,25). La valeur de l'alerte est la part de variables en dérive.

**Confirmer** :
- Dashboard, rangée « Drift » : quelles variables, depuis quand.
- Rapport HTML du dernier run : `aws-lab s3 ls s3://monitoring/drift-reports/`.
- Logs du job : `kubectl logs -n monitoring -l job-name=<dernier job>`.

**Agir** :
- Vérifier d'abord la qualité des données (bug d'un client, changement d'unité) : un drift
  n'est pas toujours un changement de population.
- Changement réel de population : déclencher le ré-entraînement continu (Lab 6), puis
  suivre le canary du nouveau modèle (`monitoring/canary_analysis.py`).
- Faux positif répété : trop peu de demandes (`ml_drift_current_rows`) ou seuil trop bas.

## ScoringPositiveRateShift

**Signification** : le taux de décisions positives (ici : refus de crédit) des 5 dernières
minutes s'écarte de plus de 10 points de celui des 6 dernières heures.

**Confirmer** : dashboard, rangée « Modèle » : taux de refus global et par groupe sensible.
Le score moyen a-t-il bougé aussi ? Si oui : changement des demandes (voir le drift) ; si non :
changement de seuil ou de version (comparer `ml_model_info` par révision).

**Agir** : drift → voir `ScoringDataDrift` ; nouvelle version → analyse du canary ; écart
concentré sur un groupe sensible → prévenir le responsable conformité (Lab 8).

## ScoringNoReplicaAvailable

**Signification** : aucun pod de l'InferenceService `scoring-model` n'est prêt en production.

**Confirmer** : `kubectl get isvc,revisions,pods -n scoring` ; état de l'application Argo CD
`scoring-prod`.

**Agir** : `kubectl describe pod` (image introuvable, sonde en échec, OOMKilled) ; corriger par
un commit (image, ressources) et laisser Argo CD synchroniser.

## ScoringDriftJobStale

**Signification** : le job de drift n'a rien publié dans le Pushgateway depuis 45 minutes :
le drift n'est plus surveillé.

**Confirmer** : `kubectl get cronjob,jobs -n monitoring` ; logs du dernier pod du job.

**Agir** : causes fréquentes : image absente du registry, Secret `s3-credentials` manquant
dans `monitoring`, Loki ou Pushgateway injoignable, ConfigMap `scoring-drift-reference`
absente. Relancer à la main : `kubectl create job --from=cronjob/scoring-drift manual-$(date +%s) -n monitoring`.

## ScoringPredictionDrift

**Signification** : sur les 10 dernières minutes, la distribution des scores ou des décisions
s'écarte de la référence du modèle (PSI > 0,15). C'est un signal **précoce** : on ne sait pas
encore si le modèle se trompe plus.

**Confirmer** :
- Dashboard `scoring-predictions`, partie 1 : score, décision, ou les deux ? La
  fenêtre d'une heure confirme-t-elle ?
- Dashboard `scoring-overview`, rangée « Drift » : une variable d'entrée a-t-elle bougé en même temps ?
- Dernier rapport : `aws-lab s3 ls s3://monitoring/prediction-reports/`.

**Agir** :
- Une variable a changé brutalement d'échelle : chercher un bug chez un client (unité, devise)
  et le corriger. Ne pas ré-entraîner sur ces données.
- Changement réel de population : suivre la performance réelle dès que les résultats arrivent.
- Décisions à fort enjeu en attendant : faire relire les refus par un humain.

## ScoringPerformanceDegradation

**Signification** : sur les dernières demandes au résultat connu, le coût métier par demande
dépasse la référence de plus de 5 %, borne basse de l'intervalle à 95 % comprise. Critique.

**Confirmer** :
- Dashboard `scoring-predictions`, partie 2 : `ml_performance_cost` contre `ml_performance_reference_cost` ; métrique primaire à côté.
- `ml_performance_labeled_rows` et `ml_ground_truth_coverage` : assez de résultats, et pas
  seulement ceux d'une partie des clients ?

**Agir** :
- Données corrompues : corriger la source, puis revoir les décisions rendues entre-temps.
- Mauvaise version déployée : `uv run python -m pipelines.gitops rollback --push`.
- Vrai changement : ré-entraînement (Lab 6) sur des données récentes et étiquetées. L'alerte
  porte `ct_trigger: "true"` : le webhook du Lab 6 peut le lancer, la gate garde le dernier mot.

## ScoringPredictionReferenceMissing

**Signification** : la version servie n'a pas de référence ; drift des prédictions et
performance ne sont pas évalués.

**Agir** : `make pf`, puis `uv run python monitoring/publish_reference.py` avec le modèle servi.

## ScoringPredictionJobStale

**Signification** : le CronJob `scoring-predictions` n'a rien publié depuis 20 minutes. Une
absence d'alerte ne veut alors plus rien dire.

**Confirmer** : `kubectl get cronjob,jobs -n monitoring`, puis les logs du dernier job
(`kubectl logs -n monitoring -l app=scoring-predictions --tail=50`).

**Agir** : job suspendu, image absente du registry local, S3 ou Loki injoignable, mémoire (1 Gi).

## Argo CD : scoring-staging reste « Progressing »

**Signification** : l'API de staging marche, mais elle s'est endormie juste après un déploiement
et KServe garde l'état « modèle en attente ».

**Confirmer** : `kubectl get isvc scoring-model -n scoring-staging -o jsonpath='{.status.modelStatus}'`
affiche `InProgress` alors que `READY` vaut `True`.

**Agir** : réveiller l'API avec une requête, puis demander à KServe de relire son état :
`kubectl annotate isvc scoring-model -n scoring-staging mlops/reveil="$(date +%s)" --overwrite`.
