# Fiche du jour J

## Avant d'entrer (30 minutes)

```bash
cd ~/projects/mlops-cours-2026 && set -a && . ./.env && set +a
make pf && ./tools/memoire.sh demo          # S3, MLflow, surveillance ; Kubeflow éteint
./cloud/verify.sh https://scoring-api-617850111056.europe-west1.run.app   # réveille l'API en ligne
export ISVC_HOST=$(kubectl get isvc scoring-model -n scoring -o jsonpath='{.status.url}' | cut -d/ -f3)
uv run python monitoring/traffic.py --host-header "$ISVC_HOST" --rps 5 --duration 600   # remplit Grafana
make pf-monitoring                          # autre terminal : Grafana sur http://localhost:3000
```

Onglets : poster, API en ligne `/docs`, PR #25, Grafana `scoring-overview` et `scoring-predictions`.

## Démo du socle (5 minutes)

1. **Le changement** : PR #25, puis les commits `gitops(staging)` et `gitops(prod): canary 10%`.
2. **Le service** : une prédiction depuis `/docs`, puis `/version`.
3. **La surveillance** : le trafic dans `scoring-overview`.

## Extension (5 minutes)

La première alerte met environ 7 minutes : **lancer la dérive avant d'entrer**, ou montrer la capture.
Cette commande dégrade volontairement les données envoyées à la production locale :

```bash
uv run python monitoring/traffic.py --host-header "$ISVC_HOST" --rps 5 --duration 720 \
  --mode drift --drift credit_amount=10 --save-labels /tmp/labels.csv
uv run python monitoring/simulate_labels.py /tmp/labels.csv --delay-minutes 0
```

Trois phrases à dire : on n'attend pas les vrais résultats pour réagir ; la première alerte demande
une enquête, pas un ré-entraînement ; la seconde seule prouve que le modèle coûte plus cher.

## Défi (4 minutes) : dire à voix haute observer, supposer, vérifier, corriger, revérifier

| Famille | Regarder d'abord | Correction habituelle |
|---|---|---|
| Données invalides | `uv run dvc status`, message de la gate `validate-data` | `uv run dvc checkout`, corriger la source |
| Drift | Grafana : quelle variable, depuis quand ? | Corriger la source ; ré-entraîner si le changement est réel |
| Service muet | `kubectl -n scoring get pods`, puis `describe pod` et `get events` | Rétablir par un commit ; Argo CD l'applique |
| Déploiement bloqué | `kubectl get applications.argoproj.io -n argocd`, onglet Actions, tag d'image | `git revert` du commit fautif |
| Modèle dégradé | Alias dans MLflow, `/version`, `scoring-predictions` | `uv run python -m pipelines.gitops rollback --push` |
| Secret manquant | `kubectl get externalsecret -A`, `CreateContainerConfigError` | Rétablir la source ; External Secrets recrée le Secret |

Fiches détaillées : [runbooks](../monitoring/runbooks.md).

## Si le cluster tombe

Vidéo de 3 min 42 : [demo.webm](demo.webm), à garder aussi sur une clé USB. L'API en ligne ne dépend
pas du PC.
