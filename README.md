# Scoring de crédit — Dorra Trabelsi

Une API qui estime le risque de non-remboursement d'une demande de crédit, avec toute la chaîne
MLOps autour : données versionnées, ré-entraînement, déploiement, surveillance et audit.
Projet pédagogique : **ne pas utiliser pour une vraie décision de crédit**.

## Organisation du binôme

Travail **en solo**, avec l'accord de l'enseignant. Repo unique :
<https://github.com/dorratrabelsi7/mlops-cours-2026>

## Projet en ligne

- **URL :** <https://scoring-api-617850111056.europe-west1.run.app/docs>
  (`POST /predict`, puis « Try it out »)
- **Fournisseur :** Google Cloud, service Cloud Run, région `europe-west1`
  ([ADR-0002](docs/adr/0002-heberger-api-sur-cloud-run.md))
- **Déployer :** `gcloud auth login`, puis `PROJECT_ID=mon-projet ./cloud/deploy.sh`
- **Mettre à jour le modèle :** la CI publie une nouvelle image, elle passe en production sur kind,
  puis la même commande la déploie en ligne ; détails dans [cloud/README.md](cloud/README.md)

Sans trafic, l'API s'éteint : la première requête peut prendre quelques secondes. Les données
saisies ne sont pas enregistrées.

## Démarrage rapide

Prérequis : Docker, kind, kubectl, helm, uv, git ; 16 Go de RAM conseillés.

```bash
git clone https://github.com/dorratrabelsi7/mlops-cours-2026.git && cd mlops-cours-2026
cp .env.example .env && make up && make pf      # cluster kind, S3, MLflow
set -a && . ./.env && set +a
uv sync && uv run dvc repro && uv run dvc push  # données, entraînement, évaluation
```

Essayer l'API sans cluster, avec l'image publiée :

```bash
docker run -d --rm --name scoring -p 8000:8000 \
  ghcr.io/dorratrabelsi7/mlops-cours-2026/scoring-api:2.1.15
uv run python packaging/sample_request.py |
  curl -s -X POST localhost:8000/predict -H "Content-Type: application/json" -d @-
docker stop scoring
```

Installer la suite : `make kfp`, `make kserve`, `make argocd`, `make monitoring`,
`make external-secrets`. Vérifier un lab : `make check-m5` (de `m0` à `m9`).
Avec 8 Go de RAM, `./tools/memoire.sh demo` ou `pipeline` choisit ce qui tourne. Les énoncés sont dans
[labs/](labs/README.md).

## Cas d'usage

Une banque veut repérer les demandes risquées. Accorder un crédit à un mauvais payeur coûte 5 fois
plus que refuser un bon payeur : le seuil de décision (0,318) suit ce coût, pas l'exactitude.

## Données

[Statlog German Credit](https://archive.ics.uci.edu/dataset/144/statlog+german+credit+data) (UCI,
CC BY 4.0) : 1 000 demandes de 1973-1975, 20 variables, 30 % de mauvais payeurs. 800 lignes servent
à l'entraînement, 200 au test. Limites et biais : [dataset card](docs/dataset-card.md).

## Architecture

```text
 DVC + S3 ──► Kubeflow Pipelines ──► MLflow ──► GitHub Actions ──► GHCR
 données      3 gates : données,     registre   tests, image       │
              drift, modèle          @champion                     ├──► Cloud Run (en ligne)
    ▲                                                              ▼
    │                                              Git ──► Argo CD ──► KServe (canary)
    │                                                                    │
    └── ré-entraînement ◄── alertes ◄── Prometheus, Grafana, Evidently ◄─┘
```

| Dossier | Contenu |
|---|---|
| `src/`, `pipelines/` | Entraînement, validation, ré-entraînement, GitOps |
| `packaging/`, `serving/`, `k8s/`, `cloud/` | API, KServe, manifests, déploiement en ligne |
| `monitoring/` | Alertes, tableaux de bord, drift, extension |
| `governance/`, `model-card/`, `rag/` | Équité et explicabilité, model card, assistant du Lab 9 |

Décisions : [index des ADR](docs/adr/README.md).

## Modèle et résultats

Régression logistique, `scoring-model` v7, mesurée sur les 200 demandes de test :

| Mesure | v7 | Tout refuser | Tout accepter |
|---|---|---|---|
| ROC AUC | **0,803** | 0,5 | 0,5 |
| Coût métier | **105** | 140 | 300 |

Le modèle en production n'est pas celui que `dvc repro` recrée. La v7 a appris sur un lot où trois
variables étaient multipliées par 1,5 (démonstration du Lab 6). `dvc repro` entraîne sur les données
d'origine et donne les métriques de la v8 : ROC AUC 0,809, coût 108. L'écart de coût n'est pas
significatif, donc la v7 est gardée.

Limite importante : les moins de 25 ans sont plus souvent refusés (69 % contre 56 %). Détails dans
la [model card](model-card/model-card.md) ; choix de cette version :
[ADR-0003](docs/adr/0003-garder-le-modele-v7-en-production.md).

## Extensions

**`drift-predictions`** (★★★), @dorratrabelsi7 : alerte quand les réponses du modèle changent, puis
confirmation avec les vrais résultats, reçus en retard.
[PR #25](https://github.com/dorratrabelsi7/mlops-cours-2026/pull/25) ·
[rapport](reports/drift-predictions/rapport.md) ·
[ADR-0001](docs/adr/0001-surveiller-les-predictions-sans-labels.md)

## Démo

- [Vidéo de démo](docs/demo.webm) (3 min 42), sous-titrée, sans son
- API en ligne : <https://scoring-api-617850111056.europe-west1.run.app/docs>
- Extension : une erreur d'unité dans les données déclenche la première alerte en 7 min 22 s ;
  les vrais résultats la confirment 9 min 55 s plus tard.
  [Capture du tableau de bord](reports/drift-predictions/dashboard-demo.png)

## Équipe

Dorra Trabelsi, [@dorratrabelsi7](https://github.com/dorratrabelsi7) ·
[journal de bord](docs/journal.md)

## Livrables

- [Rapport technique](docs/rapport.pdf)
- [Poster A1](docs/poster.pdf)
- [Slides de soutenance](docs/slides.pdf)
- [Fiche du jour J](docs/fiche-jour-j.md)
- Sources et génération des PDF : [docs/livrables/](docs/livrables/build.py)
