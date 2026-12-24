"""Publie la référence des prédictions d'UNE version de modèle (extension drift-predictions).

La référence dit « voilà ce que répond ce modèle quand tout va bien » :
  - predictions : score et décision sur ses données d'entraînement (référence du drift) ;
  - baseline : métrique primaire, coût métier par demande et taux de décisions positives sur le
    jeu de test (référence de la performance réelle).
Elle est calculée avec le code et le fichier ONNX de l'API, puis rangée par version :
    s3://monitoring/prediction-reference/scoring-model/v<N>.json
À lancer à chaque nouveau modèle, avant sa mise en production (make pf pour S3) :
    uv run python monitoring/publish_reference.py [--output fichier.json]
MODEL_PATH permet de viser un autre export que packaging/model/model.onnx.
"""

import argparse
import json
import os
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "packaging")]
from app import serve  # noqa: E402

from src.train import compute_metrics  # noqa: E402

cfg = serve.cfg
BASE_URI = os.getenv("PREDICTION_REFERENCE_URI", "s3://monitoring/prediction-reference")


def scored(path: Path) -> tuple[pd.DataFrame, pd.Series]:
    """Réponses du modèle, par le même chemin que l'API, et vraies classes."""
    df = pd.read_csv(path)
    X = df[cfg.features].astype(object).where(df[cfg.features].notna(), None)
    proba = serve.score(X.to_dict("records"))
    out = pd.DataFrame({"probability": proba.astype(float).round(6)})
    out["prediction"] = (proba >= serve.THRESHOLD).astype(int)
    return out, cfg.encode_target(df[cfg.target])


def build_reference(train: Path, test: Path) -> dict:
    predictions, _ = scored(train)
    held_out, y = scored(test)
    metrics = compute_metrics(cfg, y, held_out["probability"], serve.THRESHOLD)
    return {
        "model": serve.MODEL_NAME,
        "model_version": serve.MODEL_VERSION,
        "threshold": serve.THRESHOLD,
        "baseline": {
            "primary_name": cfg.primary_metric,
            "primary": float(metrics[cfg.primary_metric]),
            "cost": float(metrics["business_cost"]) / len(y),
            "positive_rate": float(predictions["prediction"].mean()),
            "test_rows": len(y),
        },
        "predictions": predictions.to_dict("list"),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--train", type=Path, default=ROOT / "data/processed/train.csv")
    parser.add_argument("--test", type=Path, default=ROOT / "data/processed/test.csv")
    parser.add_argument("--output", type=Path, help="fichier local au lieu de S3")
    args = parser.parse_args()
    reference = build_reference(args.train, args.test)
    body = json.dumps(reference)
    if args.output:
        args.output.write_text(body, encoding="utf-8")
        target = str(args.output)
    else:
        import boto3

        target = f"{BASE_URI}/{reference['model']}/v{reference['model_version']}.json"
        bucket, key = target.removeprefix("s3://").split("/", 1)
        boto3.client("s3").put_object(Bucket=bucket, Key=key, Body=body.encode("utf-8"))
    print(f"Référence v{reference['model_version']} -> {target}\n{reference['baseline']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
