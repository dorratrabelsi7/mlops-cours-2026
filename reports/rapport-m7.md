# Rapport — Lab 7 : monitoring du modèle de scoring

Travail individuel · Fork : `dorratrabelsi7/mlops-cours-2026` · Dataset : german-credit ·
En production pendant les mesures : `scoring-api:2.1.11`, modèle v7, seuil 0,3182

## 1. Architecture déployée

    trafic --> Kourier --> scoring-model (révisions Knative, port 8000)
                             |-- /metrics <-- scrape 15 s (PodMonitor) -- Prometheus
                             |-- stdout (1 ligne JSON par demande) --> Alloy --> Loki (72 h)
    Loki (demandes, 60 min) + train.csv (DVC, S3)
        --> CronJob scoring-drift (*/15) --> Pushgateway --> Prometheus
                                         --> rapport HTML Evidently sur S3
    Prometheus --> règles scoring.alerts --> Alertmanager --> webhook Slack
    Prometheus + Loki --> Grafana (dashboard scoring-overview, versionné dans Git)
    calc_drift.py (poste) --> webhook CT (Lab 6) --> KFP --> Git --> Argo CD --> canary

- Le **PodMonitor** vise les pods, car les Services Knative n'exposent que le queue-proxy. Il
  ajoute le label `revision` à chaque série, ce qui rend possible l'analyse du canary.
- Le job de drift compare les **vraies demandes** journalisées à la référence désignée par DVC.
- Les notifications arrivent dans un récepteur HTTP du cluster (`slack-receiver`) qui remplace
  Slack ; son URL est lue dans le Secret `slack-webhook`, jamais dans Git.

## 2. Instrumentation et dashboard

| Métrique | Type | Labels | Question |
|---|---|---|---|
| `http_requests_total` | Counter | method, handler, code | Trafic et taux d'erreur ? |
| `ml_inference_latency_seconds` | Histogram | — | Le SLO de latence est-il tenu ? |
| `ml_predictions_total` | Counter | model, version, outcome | Combien de refus ? |
| `ml_prediction_score` | Histogram | — | La distribution des scores bouge-t-elle ? |
| `ml_predictions_by_group_total` | Counter | attribute, group, outcome | Les groupes sensibles sont-ils traités différemment ? |
| `ml_model_info` | Info | model, model_version, api_version, threshold | Quelle version sert ? |

Les labels ont des valeurs peu nombreuses et bornées (jamais d'identifiant ni de montant) ;
Prometheus ajoute `revision`, `isvc`, `pod` et `namespace`.

**Trafic normal** (20 req/s) : P95 ≈ 4,75 ms, 100 % de succès, environ 58 % de refus, score
médian 39,1 %, aucune variable en dérive.

![Dashboard en trafic normal](m7/dashboard-normal.png)

**Pendant le drift** (`age` × 0,6, `credit_amount` × 2,5) : le taux de refus monte à
environ 68 % et le score médian à 50,9 % ; 2 variables sont en dérive.

![Dashboard pendant le drift](m7/dashboard-drift.png)

La latence et le taux de succès restent parfaits pendant la dérive : un monitoring purement
technique n'aurait rien vu.

**Problème rencontré.** Avec la limite mémoire de 384 Mi, Grafana 13 restait collé à son
plafond, perdait environ un tiers de son temps à attendre de la mémoire et répondait 503
(`database: failing`). La limite est passée à 768 Mi dans `monitoring/values-monitoring.yaml`.

## 3. Alertes

| Alerte | Condition (PromQL) | Sévérité | Runbook |
|---|---|---|---|
| ScoringHighLatency | `scoring:latency_p95:5m > 0.2` pendant 5 min | warning | `runbooks.md#scoringhighlatency` |
| ScoringErrorBudgetBurn | taux de 5xx > 14,4 × 0,5 % sur 1 h et 5 min, ou > 6 × 0,5 % sur 6 h et 30 min, pendant 2 min | critical | `runbooks.md#scoringerrorbudgetburn` |
| ScoringDataDrift | `ml_drift_detected == 1` (valeur : `ml_drift_share`) pendant 5 min | warning | `runbooks.md#scoringdatadrift` |
| ScoringPositiveRateShift | écart du taux de refus 5 min / 6 h > 10 points, avec du trafic, pendant 5 min | warning | `runbooks.md#scoringpositiverateshift` |
| ScoringNoReplicaAvailable | réplicas disponibles < 1 pendant 2 min | critical | `runbooks.md#scoringnoreplicaavailable` |
| ScoringDriftJobStale | dernière publication du job > 45 min, pendant 5 min | warning | `runbooks.md#scoringdriftjobstale` |

Le routage se fait par sévérité : `#ml-alerts` pour les warnings, `#ml-alerts-critical` pour
les alertes critiques.

**Pourquoi un burn rate plutôt qu'un seuil brut ?** Un seuil brut sonne pour un pic de quelques
secondes sans conséquence, et reste muet devant une petite erreur qui dure. Le burn rate mesure
la vitesse à laquelle le budget d'erreur (0,5 % pour un SLO de 99,5 %) est consommé. La fenêtre
longue prouve que le problème est significatif, la courte qu'il est toujours en cours :
l'alerte se déclenche pour une vraie menace sur le SLO et s'éteint vite après la réparation.

## 4. Démo drift → alerte → ré-entraînement

Démo du 24 décembre 2026, heures locales (UTC+1).

| Horodatage | Événement |
|---|---|
| 15:48:43 | contrôle en trafic normal : 613 demandes, 0/20 variables en dérive, PSI max 0,126 |
| 15:52:39 | début du trafic dérivé (`age` × 0,6, `credit_amount` × 2,5) |
| 15:58:17 | job de drift : 5 000 demandes, 2/20 en dérive, PSI `age` 4,169 et `credit_amount` 1,459 |
| 16:03:54 | alerte ScoringDataDrift Firing (2 variables), notification reçue (`reports/m7/alertes-drift.log`) |
| 16:05:46 | fin du trafic : 15 376 demandes dérivées, 0 erreur |

Il s'écoule 11 min 15 s entre le début de la dérive et la notification, dont environ 5 min 30 s
d'accumulation de trafic avant de lancer le job et 5 min de `for:` dans la règle.

`ScoringPositiveRateShift` ne s'est **pas** déclenchée : le taux de refus n'a monté que d'environ
10 points, et sa référence « 6 heures » contenait surtout la dérive elle-même, faute
d'historique (le trafic avait commencé à 15:48). C'est l'alerte sur les entrées qui a détecté
la dérive.

**Ré-entraînement.** Il n'a pas été relancé pendant cette démo : KFP et Argo CD étaient arrêtés
pour libérer de la mémoire (8 Go pour tout WSL). Le maillon webhook → KFP → production a été
exécuté la veille, le 23 décembre, sur une dérive distincte (part de 0,15) :

| Horodatage (23/12) | Événement |
|---|---|
| 17:16:59 | run KFP `ct-pipeline-nwwv9` lancé (`7128bbbe-b90c-4c85-b5d0-e0cc54c8e347`) |
| 17:20:31 | run terminé, `Succeeded` |
| 17:20:45 | commit du modèle v7 (`31a361c`) |
| 17:23:22 | image 2.1.11 en staging (`bb9a0e5`) |
| 17:24:19 | canary 10 % (`be90fd2`) |
| 17:26:18 | promotion 100 % (`2a5d447`) |

La part de dérive de la démo du 24 décembre (0,10) atteint le seuil du webhook
(`CT_MIN_DRIFT_SHARE` = 0,1).

## 5. Analyse du canary

Analyse du 6 décembre 2026 (`reports/m7/canary-analysis.md`) : l'image du Lab 5
(`scoring-api:2.0.0`, sans métriques) est déployée volontairement à 10 %, comme une erreur de
release. Révision stable `00007` (API 2.1.10), canary `00008`.

| Garde-fou | Statut | Détail |
|---|---|---|
| observabilité | FAIL | canary non scrapé (`up=0`) : `/metrics` absent |
| volume | WAIT | stable 2 276 requêtes, canary 0 mesurée (minimum 100) |
| erreurs | WAIT | pas de mesure pour le canary |
| latence | WAIT | P95 du canary indisponible |
| scores | WAIT | histogramme du canary indisponible |
| décisions | WAIT | aucune décision mesurée sur le canary |

**Décision : ROLLBACK**, car un seul garde-fou en échec suffit : une version qu'on ne peut pas
observer ne peut pas être jugée. Elle a été appliquée par Git (`287b650`,
`gitops(prod): rollback 0% 2.0.0`), 2 s après l'analyse, puis la bonne version a été
redéployée (`4608d5a`).

La production est ensuite passée à l'image 2.1.11 (canary 10 % `be90fd2`, promotion `2a5d447`).
État final, `kubectl get isvc scoring-model -n scoring` :

    NAME            READY   PREV   LATEST   LATESTREADYREVISION
    scoring-model   True           100      scoring-model-predictor-00005

Les numéros de révision diffèrent de ceux de l'analyse : le cluster a été recréé entre-temps.

**Limite.** Le rapport archivé montre un rollback ; il ne contient pas d'analyse où les six
garde-fous passent. La promotion de 2.1.11 a eu lieu 2 minutes après le canary à 10 %, une
fenêtre trop courte pour détecter un petit écart du taux de refus.

## 6. Améliorations à prévoir

- **Ré-entraînement dans le cluster** : héberger le webhook CT dans kind et le faire appeler
  par Alertmanager (`ct_trigger="true"`), pour ne plus dépendre du poste.
- **Labels réels retardés** : le drift des entrées ne dit pas si le modèle se trompe. Joindre
  les remboursements constatés permettrait de suivre le ROC AUC et le coût métier réels.
- **Seuils et fenêtres** : passer `ScoringDataDrift` à 30 min en production, et recalibrer les
  fenêtres de burn rate sur un trafic réel.
- **Persistance** : Loki, Prometheus et Grafana sont éphémères ici ; il faut du stockage durable
  tout en gardant une rétention courte pour les journaux, qui sont des données personnelles.
- **Équité** : aucune alerte ne porte sur les écarts entre groupes sensibles, visibles seulement
  dans le dashboard (68,6 % de refus chez les moins de 25 ans contre 55,7 %, Lab 8).
