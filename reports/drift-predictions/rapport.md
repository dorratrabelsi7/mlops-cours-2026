# Extension `drift-predictions` — page de rapport

**Problème.** Une banque ne sait que des mois après sa décision si un crédit est remboursé. Le
Lab 7 surveille les données reçues ; il ne dit ni si les réponses du modèle changent, ni si elles
sont encore bonnes.

**Solution.** Deux niveaux d'alerte, calculés toutes les 5 minutes par un seul CronJob :

```text
API /predict ──► log JSON (prediction_id, date, version, score, décision) ──► Loki
                                                                               │
vrais résultats, en retard ──► S3 ground-truth ──┐        job monitor_predictions
                                                 ▼                             ▼
                          jointure par identifiant ◄── S3 predictions (archive sans doublon)
                                     │                        │
                     2. performance réelle          1. drift des réponses (PSI Evidently)
                                     └──► Pushgateway ──► Prometheus ──► 2 alertes, Grafana
```

| | 1. `ScoringPredictionDrift` | 2. `ScoringPerformanceDegradation` |
|---|---|---|
| Question | Les réponses ont-elles changé ? | Le modèle est-il devenu mauvais ? |
| Vrais résultats | Inutiles | Nécessaires |
| Règle | PSI > 0,15, au moins 300 demandes en 10 min | Borne basse du coût > référence + 5 %, au moins 300 résultats |
| Suite | Enquête humaine | Retour arrière, ou ré-entraînement (`ct_trigger`) |

**Démonstration (24-25/12/2026, modèle v8, 5 requêtes/s).** Un client envoie les montants
multipliés par 10 (erreur d'unité). Les vrais résultats arrivent 8 minutes après chaque demande.

| Heure | Événement | Mesure |
|---|---|---|
| 23:50:21 | Trafic normal | PSI du score 0,04 ; refus 64 % |
| 23:55:31 | Début de l'erreur d'unité | — |
| **00:02:53** | **Alerte 1**, 7 min 22 s après le début | PSI du score 0,73 ; refus 78 % |
| **00:12:48** | **Alerte 2**, 9 min 55 s après la première | Coût 0,646 [0,619 ; 0,674] contre 0,540 |

![Tableau de bord de la démonstration](dashboard-demo.png)

**Fausses alertes (modèle v7, en production).** 200 fenêtres par cas, détail dans
[calibration.md](calibration.md). Avec 300 demandes et un PSI de 0,15 : 0 % de fausses alertes,
88,5 % de détection sur une dérive modérée (crédit × 2,5). Avec 100 demandes et un PSI de 0,1, le
trafic normal serait en alerte dans 62,5 % des cas. L'alerte 2 détecte mal une dérive modérée (1 à
3 %) : le coût y monte peu.

**Seuil corrigé.** La démonstration ci-dessus utilisait un seuil de 0,2, choisi avec la v8. Sur la
v7, il ne détectait que 48,5 % des dérives modérées : il est passé à 0,15. Le seuil est à recalibrer
à chaque changement de modèle.

**Compromis.** Voir [ADR-0001](../../docs/adr/0001-surveiller-les-predictions-sans-labels.md).

- Les vrais résultats sont **simulés** : ce sont ceux de `test.csv`, livrés en retard. L'erreur
  d'unité ne change pas le client, donc son vrai résultat reste valable.
- Le trafic et le coût de référence viennent des mêmes 200 demandes de test : en production, les
  fausses alertes seraient plus fréquentes.
- En réalité, seuls les crédits accordés ont un résultat connu : la mesure serait biaisée.
- Le déclenchement automatique du ré-entraînement est prêt (étiquette `ct_trigger`), mais n'a pas
  été joué pendant cette démonstration.

**Tests.** `uv run pytest tests/test_drift_predictions.py` : jointure, résultats futurs, manquants
ou en double, versions non mélangées, coût, ordre des deux alertes, manifestes.

**Rejouer.**

```bash
make pf   # S3 ; plus l'accès à l'API (SCORING_URL, ISVC_HOST)
uv run python monitoring/publish_reference.py
kubectl apply -f monitoring/scoring-alerts.yaml -f monitoring/predictions-cronjob.yaml
kubectl apply -k monitoring/dashboards
uv run python monitoring/traffic.py --rps 5 --duration 300 --save-labels /tmp/labels.csv
uv run python monitoring/simulate_labels.py /tmp/labels.csv --delay-minutes 8
uv run python monitoring/traffic.py --rps 5 --duration 180 --mode drift \
  --drift credit_amount=10 --save-labels /tmp/labels.csv   # puis simulate_labels, 4 fois
```
