#!/usr/bin/env bash
# Vérifie l'API en ligne : santé, version du modèle, prédiction, page /docs.
#   ./cloud/verify.sh https://url-du-service
set -euo pipefail
cd "$(dirname "$0")/.."
URL="${1:?Usage : ./cloud/verify.sh URL}"
URL="${URL%/}"
EXPECTED="$(python3 -c 'import json; print(json.load(open("packaging/model/metadata.json"))["model_version"])')"

curl -fsS --retry 5 --retry-delay 3 --retry-all-errors "$URL/health"
echo
SERVED="$(curl -fsS "$URL/metadata" | python3 -c 'import json, sys; print(json.load(sys.stdin)["model"]["model_version"])')"
[ "$SERVED" = "$EXPECTED" ] || { echo "Modèle v$SERVED en ligne, v$EXPECTED attendu" >&2; exit 1; }
echo "Modèle en ligne : v$SERVED"
uv run --quiet python packaging/sample_request.py |
  curl -fsS -X POST "$URL/predict" -H "Content-Type: application/json" -d @-
echo
curl -fsS -o /dev/null "$URL/docs"
echo "OK : $URL/docs"
