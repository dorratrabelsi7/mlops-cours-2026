"""Simule l'arrivée EN RETARD des vrais résultats (extension drift-predictions).

En vrai, une banque sait seulement des mois plus tard si un crédit est remboursé. Ici, le
fichier écrit par `traffic.py --save-labels` contient la vraie classe de chaque demande. Ce
script la dépose sur S3 avec une date de disponibilité = date de la prédiction + délai : le job
de surveillance ignore un résultat tant que cette date n'est pas passée.
    uv run python monitoring/simulate_labels.py labels.csv --delay-minutes 15
--missing-rate retire une part des résultats (dossiers jamais clos).
"""

import argparse
import os
import uuid

import numpy as np
import pandas as pd

LABELS_URI = os.getenv("LABELS_URI", "s3://monitoring/ground-truth")


def delayed_labels(
    df: pd.DataFrame, delay_minutes: float, missing_rate: float = 0.0, seed: int = 42
) -> pd.DataFrame:
    if not 0 <= missing_rate < 1:
        raise ValueError("missing_rate doit être dans [0, 1[")
    out = df[["prediction_id", "predicted_at", "label"]].copy()
    predicted_at = pd.to_datetime(out["predicted_at"], utc=True, format="ISO8601")
    available = predicted_at + pd.to_timedelta(delay_minutes, unit="min")
    out["available_at"] = available.map(lambda t: t.isoformat(timespec="milliseconds"))
    out["label"] = out["label"].astype(int)
    keep = np.random.default_rng(seed).random(len(out)) >= missing_rate
    return out[keep].reset_index(drop=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("labels", help="CSV écrit par traffic.py --save-labels")
    parser.add_argument("--delay-minutes", type=float, default=15.0)
    parser.add_argument("--missing-rate", type=float, default=0.0)
    args = parser.parse_args()

    import boto3

    df = delayed_labels(pd.read_csv(args.labels), args.delay_minutes, args.missing_rate)
    bucket, prefix = LABELS_URI.removeprefix("s3://").split("/", 1)
    s3 = boto3.client("s3")
    for day, part in df.groupby(df["predicted_at"].str[:10]):
        body = part.to_json(orient="records", lines=True, force_ascii=False)
        key = f"{prefix}/date={day}/{uuid.uuid4().hex}.jsonl"
        s3.put_object(Bucket=bucket, Key=key, Body=body.encode("utf-8"))
    print(
        f"{len(df)} résultats déposés dans {LABELS_URI}, "
        f"disponibles à partir de {df['available_at'].min()}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
