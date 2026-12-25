#!/usr/bin/env bash
# Choisit ce qui tourne sur un poste de 8 Go : tout ne tient pas en même temps.
#   ./tools/memoire.sh demo       surveillance allumée, Kubeflow éteint (démo, extension, défi)
#   ./tools/memoire.sh pipeline   Kubeflow allumé, surveillance éteinte (labs 2, 3 et 6)
#   ./tools/memoire.sh etat       ce qui tourne et la mémoire libre
# Rien n'est supprimé, mais Prometheus et Loki oublient leur historique quand ils s'éteignent.
set -euo pipefail

K=(kubectl --context "${KCTX:-kind-mlops-lab}")
KFP=(mysql seaweedfs metadata-grpc-deployment ml-pipeline ml-pipeline-ui workflow-controller)
MON=(kube-prom-stack-kube-prome-operator kube-prom-stack-grafana alloy kube-prom-stack-kube-state-metrics)
MON_STS=(loki prometheus-kube-prom-stack-kube-prome-prometheus alertmanager-kube-prom-stack-kube-prome-alertmanager)

kubeflow() { "${K[@]}" -n kubeflow scale deploy "${KFP[@]}" --replicas="$1" >/dev/null; }
surveillance() {
  local suspend=false
  [ "$1" = 1 ] || suspend=true
  for job in scoring-drift scoring-predictions; do
    "${K[@]}" -n monitoring patch cronjob "$job" -p "{\"spec\":{\"suspend\":${suspend}}}" >/dev/null
  done
  # L'opérateur d'abord à l'arrêt : sinon il rallume Prometheus et Alertmanager
  "${K[@]}" -n monitoring scale deploy "${MON[@]}" --replicas="$1" >/dev/null
  "${K[@]}" -n monitoring scale sts "${MON_STS[@]}" --replicas="$1" >/dev/null
}
attendre() {
  local ns="$1"
  for _ in $(seq 40); do
    "${K[@]}" -n "$ns" get deploy,sts --no-headers | awk '{split($2,a,"/"); if (a[1]!=a[2]) bad=1} END {exit bad}' && return
    sleep 5
  done
  echo "Certains services de $ns ne sont pas encore prêts" >&2
}
etat() {
  for ns in kubeflow monitoring scoring; do
    printf '%-12s %s service(s) allumé(s)\n' "$ns" \
      "$("${K[@]}" -n "$ns" get deploy,sts --no-headers 2>/dev/null | awk '$2!="0/0"' | wc -l)"
  done
  free -m | awk '/Mem/{print "Mémoire disponible :", $7, "Mo"}'
}

case "${1:-etat}" in
  demo) kubeflow 0; surveillance 1; attendre monitoring; etat ;;
  pipeline) surveillance 0; kubeflow 1; attendre kubeflow; etat ;;
  etat) etat ;;
  *) echo "Usage : $0 demo|pipeline|etat" >&2; exit 2 ;;
esac
