"""Surveille ce que le modèle répond, puis ce qu'il vaut (extension drift-predictions).

À chaque exécution :
1. archive sur S3 les prédictions journalisées par l'API (Loki -> JSONL, sans doublon) ;
2. drift des prédictions : PSI (Evidently) du score et de la décision, sur deux fenêtres
   glissantes, contre les réponses du même modèle sur ses données d'entraînement ;
3. performance réelle : jointure par prediction_id avec les vrais résultats DÉJÀ disponibles,
   puis métrique primaire et coût métier par demande, contre le jeu de test ;
4. métriques poussées au Pushgateway, rapport JSON sur S3.

La référence dépend de la version du modèle : voir publish_reference.py.
Configuration par variables d'environnement (valeurs par défaut = CronJob du cluster).
"""

import json
import os
import time
from datetime import UTC, datetime, timedelta
from urllib.parse import urlparse

import httpx
import numpy as np
import pandas as pd
from calc_drift import LOKI_QUERY, LOKI_URL, MODEL_NAME, PUSHGATEWAY_URL, cfg, s3_client
from evidently import DataDefinition, Dataset, Report
from evidently.metrics import ValueDrift
from prometheus_client import CollectorRegistry, Gauge, push_to_gateway
from sklearn.metrics import get_scorer

env = os.environ.get
STORE_URI = env("PREDICTIONS_URI", "s3://monitoring/predictions")
LABELS_URI = env("LABELS_URI", "s3://monitoring/ground-truth")
REFERENCE_URI = env("PREDICTION_REFERENCE_URI", "s3://monitoring/prediction-reference")
RESULTS_URI = env("PREDICTION_REPORTS_URI", "s3://monitoring/prediction-reports")
PUSH_JOB = env("PREDICTION_PUSH_JOB", "scoring-predictions")

# Fenêtres glissantes : la courte réagit vite, la longue confirme
WINDOWS = {
    "short": int(env("SHORT_WINDOW_MINUTES", "10")),
    "long": int(env("LONG_WINDOW_MINUTES", "60")),
}
MIN_PREDICTIONS = int(env("MIN_PREDICTIONS", "300"))  # en dessous, le PSI est trop bruité
PREDICTION_PSI = float(env("PREDICTION_PSI_THRESHOLD", "0.15"))
# Performance : les N dernières demandes dont le vrai résultat est connu
LABELED_ROWS = int(env("LABELED_ROWS", "1000"))
MIN_LABELED = int(env("MIN_LABELED", "300"))
LABEL_LOOKBACK_HOURS = int(env("LABEL_LOOKBACK_HOURS", "24"))
COST_MARGIN = float(env("COST_MARGIN", "0.05"))  # hausse du coût tolérée avant alerte
BOOTSTRAP = 1000
PAGE = 5000  # max_entries_limit_per_query de Loki

SIGNALS = {"score": "probability", "decision": "prediction"}


# --- Stockage S3 (JSONL) --------------------------------------------------------------------
def split_uri(uri: str) -> tuple[str, str]:
    u = urlparse(uri)
    return u.netloc, u.path.strip("/")


def put_object(uri: str, body: str) -> None:
    bucket, key = split_uri(uri)
    s3_client().put_object(Bucket=bucket, Key=key, Body=body.encode("utf-8"))


def read_jsonl(uri: str, days: list[str]) -> pd.DataFrame:
    """Toutes les lignes des partitions date=AAAA-MM-JJ demandées."""
    s3 = s3_client()
    bucket, prefix = split_uri(uri)
    rows: list[dict] = []
    for day in days:
        pages = s3.get_paginator("list_objects_v2").paginate(
            Bucket=bucket, Prefix=f"{prefix}/date={day}/"
        )
        for page in pages:
            for item in page.get("Contents", []):
                body = s3.get_object(Bucket=bucket, Key=item["Key"])["Body"].read()
                rows += [json.loads(line) for line in body.decode("utf-8").splitlines() if line]
    return pd.DataFrame(rows)


def write_jsonl(uri: str, df: pd.DataFrame, stamp: str) -> int:
    """Une partition par jour de prédiction ; un fichier par exécution."""
    if df.empty:
        return 0
    for day, part in df.groupby(df["predicted_at"].str[:10]):
        lines = "\n".join(json.dumps(r, ensure_ascii=False) for r in part.to_dict("records"))
        put_object(f"{uri}/date={day}/{stamp}.jsonl", lines + "\n")
    return len(df)


def days_back(now: datetime, hours: int) -> list[str]:
    first = (now - timedelta(hours=hours)).date()
    return [str(first + timedelta(days=i)) for i in range((now.date() - first).days + 1)]


# --- 1. Archivage ---------------------------------------------------------------------------
def fetch_events(minutes: int) -> pd.DataFrame:
    """Prédictions journalisées dans Loki, de la plus récente à la plus ancienne, par pages."""
    end = time.time_ns()
    start = end - minutes * 60 * 10**9
    events: dict[str, dict] = {}
    with httpx.Client(base_url=LOKI_URL, timeout=30.0) as client:
        while True:
            r = client.get(
                "/loki/api/v1/query_range",
                params={"query": LOKI_QUERY, "start": start, "end": end, "limit": PAGE,
                        "direction": "backward"},
            )  # fmt: skip
            r.raise_for_status()
            entries = [v for s in r.json()["data"]["result"] for v in s["values"]]
            before = len(events)
            for _, line in entries:
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                # Sans identifiant (API antérieure à l'extension) : jointure impossible
                if event.get("event") == "prediction" and event.get("prediction_id"):
                    events[event["prediction_id"]] = event
            if len(entries) < PAGE or len(events) == before:
                break
            # +1 : « end » est exclu ; les lignes du même instant sont relues, sans doublon
            end = min(int(ts) for ts, _ in entries) + 1
    return pd.DataFrame(list(events.values()))


def new_events(events: pd.DataFrame, archive: pd.DataFrame) -> pd.DataFrame:
    """Les prédictions absentes de l'archive : relancer le job n'écrit rien deux fois."""
    if events.empty or archive.empty:
        return events
    return events[~events["prediction_id"].isin(archive["prediction_id"])]


def merge_archive(archive: pd.DataFrame, fresh: pd.DataFrame) -> pd.DataFrame:
    parts = [d for d in (archive, fresh) if not d.empty]
    if not parts:
        return pd.DataFrame(columns=["prediction_id", "predicted_at", "model_version"])
    df = pd.concat(parts, ignore_index=True).drop_duplicates("prediction_id")
    df["predicted_at"] = pd.to_datetime(df["predicted_at"], utc=True, format="ISO8601")
    return df.sort_values("predicted_at", ignore_index=True)


# --- 2. Drift des prédictions ---------------------------------------------------------------
def prediction_drift(reference: pd.DataFrame, current: pd.DataFrame) -> dict[str, float]:
    """PSI du score (numérique) et de la décision (catégorielle)."""
    columns = list(SIGNALS.values())
    definition = DataDefinition(
        numerical_columns=["probability"], categorical_columns=["prediction"]
    )

    def dataset(df: pd.DataFrame) -> Dataset:
        data = df[columns].astype({"probability": float}).reset_index(drop=True)
        data["prediction"] = data["prediction"].astype(int).astype(str)
        return Dataset.from_pandas(data, data_definition=definition)

    report = Report([ValueDrift(column=c, method="psi") for c in columns])
    metrics = report.run(dataset(current), dataset(reference)).dict()["metrics"]
    values = {m["config"]["column"]: float(m["value"]) for m in metrics}
    return {signal: values[column] for signal, column in SIGNALS.items()}


# --- 3. Performance réelle ------------------------------------------------------------------
def join_labels(predictions: pd.DataFrame, labels: pd.DataFrame, now: datetime) -> pd.DataFrame:
    """Prédictions dont le vrai résultat est DÉJÀ connu : jamais un label « du futur »."""
    if predictions.empty or labels.empty:
        return pd.DataFrame(columns=[*predictions.columns, "label"])
    available = pd.to_datetime(labels["available_at"], utc=True, format="ISO8601") <= now
    known = labels.loc[available, ["prediction_id", "label"]].drop_duplicates(
        "prediction_id", keep="last"
    )
    return predictions.merge(known, on="prediction_id", how="inner", validate="one_to_one")


def cost_per_request(labels, decisions) -> float:
    return float(cfg.business_cost(labels, decisions)) / len(labels)


def performance(joined: pd.DataFrame) -> dict[str, float]:
    """Métrique primaire et coût métier par demande, avec intervalle bootstrap à 95 %."""
    y = joined["label"].astype(int).to_numpy()
    d = joined["prediction"].astype(int).to_numpy()
    rng = np.random.default_rng(0)
    samples = (rng.integers(0, len(y), len(y)) for _ in range(BOOTSTRAP))
    costs = [cost_per_request(y[i], d[i]) for i in samples]
    out = {
        "cost": cost_per_request(y, d),
        "cost_low": float(np.quantile(costs, 0.025)),
        "cost_high": float(np.quantile(costs, 0.975)),
        "positive_label_rate": float(y.mean()),
    }
    if 0 < y.sum() < len(y):  # une métrique de classement demande les deux classes
        out["primary"] = primary_metric(y, joined["probability"].astype(float), d)
    return out


def primary_metric(y, proba, decisions) -> float:
    """Métrique primaire de dataset.yaml, sur les scores si elle s'y prête, sinon les décisions."""
    scorer = get_scorer(cfg.primary_metric)
    on_scores = "predict_proba" in str(scorer._response_method)
    return float(scorer._score_func(y, proba if on_scores else decisions))


def is_degraded(perf: dict[str, float], baseline_cost: float) -> bool:
    """Dégradation avérée : même la borne basse du coût dépasse la référence + marge."""
    return perf["cost_low"] > baseline_cost * (1 + COST_MARGIN)


# --- 4. Publication -------------------------------------------------------------------------
def load_reference(version: str) -> tuple[pd.DataFrame, dict] | None:
    """Référence publiée pour CETTE version du modèle, ou None."""
    s3 = s3_client()
    bucket, prefix = split_uri(f"{REFERENCE_URI}/{MODEL_NAME}/v{version}.json")
    try:
        body = s3.get_object(Bucket=bucket, Key=prefix)["Body"].read()
    except s3.exceptions.NoSuchKey:
        return None
    data = json.loads(body)
    return pd.DataFrame(data["predictions"]), data["baseline"]


def push(result: dict) -> None:
    registry = CollectorRegistry()
    version = result["model_version"]

    def gauge(name: str, doc: str, values: list[tuple[dict, float]]) -> None:
        if values:
            names = ["model", "version", *values[0][0]]
            g = Gauge(name, doc, names, registry=registry)
            for labels, value in values:
                g.labels(model=MODEL_NAME, version=version, **labels).set(value)

    windows = result["windows"]
    drift = [
        ({"window": w, "signal": s}, v)
        for w, info in windows.items()
        for s, v in info.get("psi", {}).items()
    ]
    gauge("ml_prediction_drift_score", "PSI des réponses du modèle", drift)
    gauge(
        "ml_prediction_drift_detected",
        "1 si le PSI dépasse le seuil",
        [(labels, int(v > PREDICTION_PSI)) for labels, v in drift],
    )
    gauge("ml_prediction_drift_threshold", "Seuil de PSI", [({}, PREDICTION_PSI)])
    gauge(
        "ml_prediction_window_rows",
        "Prédictions analysées",
        [({"window": w}, info["rows"]) for w, info in windows.items()],
    )
    gauge(
        "ml_prediction_positive_rate",
        "Taux de décisions positives",
        [({"window": w}, i["positive_rate"]) for w, i in windows.items() if "positive_rate" in i],
    )
    gauge(
        "ml_prediction_reference_missing",
        "1 si aucune référence n'est publiée pour la version servie",
        [({}, int(result["reference_missing"]))],
    )
    gauge("ml_performance_labeled_rows", "Demandes au résultat connu", [({}, result["labeled"])])
    if "coverage" in result:
        gauge("ml_ground_truth_coverage", "Part au résultat connu", [({}, result["coverage"])])
    if "label_age_seconds" in result:
        gauge(
            "ml_ground_truth_age_seconds",
            "Âge de la dernière demande au résultat connu",
            [({}, result["label_age_seconds"])],
        )
    base = result.get("baseline")
    if base:
        gauge(
            "ml_prediction_reference_positive_rate",
            "Taux de décisions positives de référence",
            [({}, base["positive_rate"])],
        )
        gauge("ml_performance_reference_cost", "Coût de référence", [({}, base["cost"])])
        gauge("ml_performance_reference_primary", "Métrique de référence", [({}, base["primary"])])
    perf = result.get("performance")
    if perf:
        gauge("ml_performance_cost", "Coût métier réel par demande", [({}, perf["cost"])])
        gauge("ml_performance_cost_low", "Borne basse (IC 95 %)", [({}, perf["cost_low"])])
        gauge("ml_performance_cost_high", "Borne haute (IC 95 %)", [({}, perf["cost_high"])])
        if "primary" in perf:
            gauge("ml_performance_primary", "Métrique primaire réelle", [({}, perf["primary"])])
        gauge("ml_performance_degraded", "1 si dégradation avérée", [({}, int(perf["degraded"]))])
    # PUT : une métrique devenue incalculable disparaît, son alerte s'éteint
    push_to_gateway(PUSHGATEWAY_URL, job=PUSH_JOB, registry=registry)


def analyse(
    predictions: pd.DataFrame,
    labels: pd.DataFrame,
    reference: tuple[pd.DataFrame, dict] | None,
    now: datetime,
) -> dict:
    """Tout le calcul, sans réseau : une version de modèle à la fois."""
    version = str(predictions["model_version"].iloc[-1])  # la plus récemment servie
    current = predictions[predictions["model_version"].astype(str) == version]
    result: dict = {
        "generated_at": now.isoformat(timespec="seconds"),
        "model": MODEL_NAME,
        "model_version": version,
        "reference_missing": reference is None,
        "windows": {},
    }
    if reference:
        result["baseline"] = reference[1]
    for name, minutes in WINDOWS.items():
        part = current[current["predicted_at"] >= now - timedelta(minutes=minutes)]
        info: dict = {"minutes": minutes, "rows": len(part)}
        if len(part):
            info["positive_rate"] = float(part["prediction"].astype(int).mean())
        if reference and len(part) >= MIN_PREDICTIONS:
            info["psi"] = prediction_drift(reference[0], part)
        result["windows"][name] = info

    joined = join_labels(current, labels, now).tail(LABELED_ROWS)
    result["labeled"] = len(joined)
    result["coverage"] = len(join_labels(current, labels, now)) / len(current)
    if len(joined):
        newest = joined["predicted_at"].max()
        result["label_age_seconds"] = (now - newest).total_seconds()
    if reference and len(joined) >= MIN_LABELED:
        perf = performance(joined)
        perf["degraded"] = is_degraded(perf, reference[1]["cost"])
        result["performance"] = perf
    return result


def main() -> int:
    now = datetime.now(UTC)
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    days = days_back(now, LABEL_LOOKBACK_HOURS)
    archive = read_jsonl(STORE_URI, days)
    fresh = new_events(fetch_events(WINDOWS["long"]), archive)
    print(f"Archivage : {write_jsonl(STORE_URI, fresh, stamp)} nouvelles prédictions")
    predictions = merge_archive(archive, fresh)
    predictions = predictions[
        predictions["predicted_at"] >= now - timedelta(hours=LABEL_LOOKBACK_HOURS)
    ]
    if predictions.empty:
        print("Aucune prédiction identifiée sur la période : rien à analyser.")
        # Publier quand même : sinon les valeurs du run précédent resteraient en alerte
        empty = {w: {"rows": 0} for w in WINDOWS}
        push({"model_version": "none", "windows": empty, "reference_missing": False, "labeled": 0})
        return 0
    version = str(predictions["model_version"].iloc[-1])
    reference = load_reference(version)
    if reference is None:
        print(f"Pas de référence pour la v{version} : lancez publish_reference.py")
    result = analyse(predictions, read_jsonl(LABELS_URI, days), reference, now)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if PUSHGATEWAY_URL:
        push(result)
    put_object(f"{RESULTS_URI}/{stamp}.json", json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
