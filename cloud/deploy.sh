#!/usr/bin/env bash
# Déploie l'API de scoring sur Google Cloud Run (Lab 10), avec l'image publiée par la CI.
#   PROJECT_ID=mon-projet ./cloud/deploy.sh [tag]
# Sans tag : l'image de la production (k8s/overlays/prod), donc le modèle @champion.
# Pré-requis : gcloud auth login ; facturation active sur le projet ; image GHCR publique.
set -euo pipefail
cd "$(dirname "$0")/.."

PROJECT_ID="${PROJECT_ID:?Donnez le projet Google Cloud : PROJECT_ID=... ./cloud/deploy.sh}"
REGION="${REGION:-europe-west1}"
SERVICE="${SERVICE:-scoring-api}"
ACCOUNT="scoring-api-run"
OVERLAY=k8s/overlays/prod/kustomization.yaml

field() { sed -nE "s/^ *$1: *\"?([^\" #]+)\"?.*/\1/p" "$OVERLAY" | head -1; }
IMAGE="$(field newName)"
TAG="${1:-$(field newTag)}"
[ -n "$IMAGE" ] && [ -n "$TAG" ] || { echo "Image introuvable dans $OVERLAY" >&2; exit 1; }

g() { gcloud --project "$PROJECT_ID" --quiet "$@"; }

echo "Déploiement de ${IMAGE}:${TAG} sur ${SERVICE} (${PROJECT_ID}, ${REGION})"
g services enable run.googleapis.com iam.googleapis.com

# Identité dédiée, sans aucun rôle : l'API n'appelle aucun service Google
EMAIL="${ACCOUNT}@${PROJECT_ID}.iam.gserviceaccount.com"
if ! g iam service-accounts describe "$EMAIL" >/dev/null 2>&1; then
  g iam service-accounts create "$ACCOUNT" --display-name "API de scoring (aucun rôle)"
  for _ in $(seq 1 12); do  # la création met quelques secondes à être visible
    g iam service-accounts describe "$EMAIL" >/dev/null 2>&1 && break
    sleep 5
  done
fi

# Coût minimal : zéro instance sans trafic, une au maximum, CPU facturé pendant les requêtes.
# LOG_PREDICTIONS=false : l'URL est publique, on n'enregistre pas ce que les visiteurs saisissent.
g run deploy "$SERVICE" \
  --image "${IMAGE}:${TAG}" \
  --region "$REGION" \
  --port 8000 \
  --cpu 1 --memory 512Mi --concurrency 40 --timeout 30 \
  --min-instances 0 --max-instances 1 --cpu-throttling \
  --service-account "$EMAIL" \
  --set-env-vars "LOG_PREDICTIONS=false,MAX_BATCH=100" \
  --startup-probe "httpGet.path=/health,httpGet.port=8000,periodSeconds=2,failureThreshold=30" \
  --allow-unauthenticated

URL="$(g run services describe "$SERVICE" --region "$REGION" --format 'value(status.url)')"
./cloud/verify.sh "$URL"
