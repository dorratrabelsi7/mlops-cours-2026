"""Combien de fausses alertes, combien de dérives manquées ? (extension drift-predictions)

Rejoue hors ligne des fenêtres tirées de test.csv, avec le modèle de l'API : trafic normal
(toute alerte est fausse) et trafic déformé (toute absence d'alerte est un oubli).
    uv run python monitoring/calibrate_thresholds.py [--runs 200]
Écrit reports/drift-predictions/calibration.md.
MODEL_PATH permet de viser un autre export que packaging/model/model.onnx.
"""

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "monitoring"), str(ROOT / "monitoring/evidently-job")]
import monitor_predictions as monitor  # noqa: E402
import publish_reference as publish  # noqa: E402
import traffic  # noqa: E402

SCENARIOS = {
    "normal": {},
    "crédit × 2,5": {"credit_amount": "2.5"},
    "crédit × 10 (erreur d'unité)": {"credit_amount": "10"},
}
SIZES = (100, 300, 1000)
PSI_LEVELS = (0.1, 0.15, 0.2, 0.25)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs", type=int, default=200)
    args = parser.parse_args()
    cfg, serve = publish.cfg, publish.serve
    train, test = ROOT / "data/processed/train.csv", ROOT / "data/processed/test.csv"
    ref = publish.build_reference(train, test)
    reference, baseline = pd.DataFrame(ref["predictions"]), ref["baseline"]
    pool, truth = traffic.load_requests(cfg, test), traffic.load_labels(cfg, test)
    rng = np.random.default_rng(0)

    head = " | ".join(f"PSI > {level:g}" for level in PSI_LEVELS)
    lines = [
        f"# Calibration des alertes — modèle v{ref['model_version']}",
        "",
        f"{args.runs} fenêtres tirées avec remise de `test.csv` ({len(pool)} demandes). Part des",
        "fenêtres en alerte : fausses alertes pour le trafic normal, détections sinon.",
        "",
        f"| Trafic | Demandes | {head} | Performance dégradée | Coût moyen |",
        "|---|---|" + "---|" * (len(PSI_LEVELS) + 2),
    ]
    for name, spec in SCENARIOS.items():
        X = traffic.apply_drift(cfg, pool, spec)
        proba = serve.score(traffic.to_instances(X))
        answers = pd.DataFrame(
            {
                "probability": proba,
                "prediction": (proba >= serve.THRESHOLD).astype(int),
                "label": truth.to_numpy(),
            }
        )
        for n in SIZES:
            psi, degraded, costs = [], [], []
            for _ in range(args.runs):
                window = answers.iloc[rng.integers(0, len(answers), n)]
                psi.append(max(monitor.prediction_drift(reference, window).values()))
                perf = monitor.performance(window)
                degraded.append(monitor.is_degraded(perf, baseline["cost"]))
                costs.append(perf["cost"])
            rates = " | ".join(f"{np.mean(np.array(psi) > level):.1%}" for level in PSI_LEVELS)
            lines.append(
                f"| {name} | {n} | {rates} | {np.mean(degraded):.1%} | {np.mean(costs):.3f} |"
            )
            print(lines[-1], flush=True)
    lines += ["", f"Coût de référence : {baseline['cost']:.3f} par demande."]
    out = ROOT / "reports/drift-predictions/calibration.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
