"""Tests de l'extension drift-predictions : aucun cluster, aucun réseau."""

import importlib.util
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 1, 15, 12, 0, tzinfo=UTC)


def load_script(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sys.path.insert(0, str(ROOT / "monitoring" / "evidently-job"))  # import de calc_drift
monitor = load_script(
    "monitor_predictions", ROOT / "monitoring" / "evidently-job" / "monitor_predictions.py"
)
simulate = load_script("simulate_labels", ROOT / "monitoring" / "simulate_labels.py")
cfg = monitor.cfg


def make_predictions(n: int, shift: float = 0.0, version: str = "1", seed: int = 0):
    """n demandes sur les 9 dernières minutes ; shift déplace les scores vers le haut."""
    rng = np.random.default_rng(seed)
    proba = np.clip(rng.beta(2, 3, n) + shift, 0, 1)
    ages = np.linspace(540, 1, n)
    return pd.DataFrame(
        {
            "prediction_id": [f"{version}-{seed}-{i}" for i in range(n)],
            "predicted_at": pd.to_datetime([NOW - timedelta(seconds=a) for a in ages], utc=True),
            "model_version": version,
            "probability": proba,
            "prediction": (proba >= 0.5).astype(int),
        }
    )


def make_labels(predictions: pd.DataFrame, labels, delay_minutes: float) -> pd.DataFrame:
    raw = predictions[["prediction_id", "predicted_at"]].assign(label=labels)
    raw["predicted_at"] = raw["predicted_at"].map(lambda t: t.isoformat())
    return simulate.delayed_labels(raw, delay_minutes)


def reference(cost: float = 0.3):
    base = {"primary": 0.8, "cost": cost, "positive_rate": 0.3}
    return make_predictions(2000, seed=99)[["probability", "prediction"]], base


# --- Drift des prédictions ------------------------------------------------------------------
def test_trafic_stable_sans_drift():
    psi = monitor.prediction_drift(reference()[0], make_predictions(1000, seed=1))
    assert set(psi) == {"score", "decision"}
    assert max(psi.values()) < monitor.PREDICTION_PSI


def test_scores_deplaces_detectes():
    psi = monitor.prediction_drift(reference()[0], make_predictions(1000, shift=0.3, seed=1))
    assert min(psi.values()) > monitor.PREDICTION_PSI


def test_trop_peu_de_predictions_pas_de_verdict():
    few = make_predictions(monitor.MIN_PREDICTIONS - 1, shift=0.3)
    result = monitor.analyse(few, pd.DataFrame(), reference(), NOW)
    assert "psi" not in result["windows"]["short"]


# --- Vérité terrain différée ----------------------------------------------------------------
def test_jointure_par_identifiant_et_non_par_position():
    p = make_predictions(50)
    truth = np.arange(50) % 2
    labels = make_labels(p, truth, 0).sample(frac=1, random_state=1)
    joined = monitor.join_labels(p, labels, NOW).set_index("prediction_id")["label"]
    assert joined.loc[p["prediction_id"]].tolist() == truth.tolist()


def test_un_resultat_futur_est_ignore():
    p = make_predictions(100)  # réparties sur les 9 dernières minutes
    labels = make_labels(p, 1, delay_minutes=5)
    joined = monitor.join_labels(p, labels, NOW)
    assert 0 < len(joined) < 100
    assert (joined["predicted_at"] <= NOW - timedelta(minutes=5)).all()
    assert monitor.join_labels(p, make_labels(p, 1, 60), NOW).empty


def test_resultats_manquants_et_en_double():
    p = make_predictions(1000)
    raw = p[["prediction_id", "predicted_at"]].assign(label=1)
    raw["predicted_at"] = raw["predicted_at"].map(lambda t: t.isoformat())
    partial = simulate.delayed_labels(raw, 0, missing_rate=0.4)
    joined = monitor.join_labels(p, pd.concat([partial, partial]), NOW)
    assert len(joined) == len(partial)
    assert 500 < len(joined) < 700


# --- Performance réelle ---------------------------------------------------------------------
def test_cout_par_demande_suit_la_matrice_de_couts():
    fn, fp = cfg.business_cost([1], [0]), cfg.business_cost([0], [1])
    assert monitor.cost_per_request(np.array([1, 0, 0, 1]), np.array([0, 1, 0, 1])) == (
        pytest.approx((fn + fp) / 4)
    )


def test_degradation_seulement_si_l_intervalle_depasse_la_marge():
    p = make_predictions(1000)
    good = p["prediction"].to_numpy()  # modèle parfait : coût nul
    ok = monitor.analyse(p, make_labels(p, good, 0), reference(), NOW)["performance"]
    assert ok["cost"] == 0 and not ok["degraded"] and ok["primary"] == pytest.approx(1)
    bad = monitor.analyse(p, make_labels(p, 1 - good, 0), reference(), NOW)["performance"]
    assert bad["degraded"] and bad["cost_low"] <= bad["cost"] <= bad["cost_high"]
    # Coût moyen au-dessus de la référence, mais intervalle qui la recouvre : pas d'alerte
    assert not monitor.is_degraded({"cost": 0.33, "cost_low": 0.29}, 0.3)


def test_drift_visible_avant_la_verite_terrain():
    """Le scénario de la démo : la première alerte précède la seconde."""
    p = make_predictions(1000, shift=0.3)
    labels = make_labels(p, 1 - p["prediction"].to_numpy(), delay_minutes=15)
    before = monitor.analyse(p, labels, reference(), NOW)
    assert before["windows"]["short"]["psi"]["score"] > monitor.PREDICTION_PSI
    assert before["labeled"] == 0 and "performance" not in before
    later = monitor.analyse(p, labels, reference(), NOW + timedelta(minutes=20))
    assert later["performance"]["degraded"]


def test_versions_de_modele_non_melangees():
    old, new = make_predictions(500, version="1"), make_predictions(400, version="2", seed=5)
    new["predicted_at"] += timedelta(milliseconds=500)
    both = pd.concat([old, new]).sort_values("predicted_at", ignore_index=True)
    result = monitor.analyse(both, pd.DataFrame(), reference(), NOW + timedelta(seconds=1))
    assert result["model_version"] == "2"
    assert result["windows"]["short"]["rows"] == 400


def test_reference_absente_signalee():
    result = monitor.analyse(make_predictions(500), pd.DataFrame(), None, NOW)
    assert result["reference_missing"] and "psi" not in result["windows"]["short"]


def test_archivage_sans_doublon():
    events = make_predictions(10)
    assert len(monitor.new_events(events, events.iloc[:6])) == 4
    assert len(monitor.merge_archive(events, events)) == 10


# --- API, manifestes ------------------------------------------------------------------------
def test_api_journalise_l_identifiant_renvoye(caplog):
    if "app.serve" in sys.modules:
        serve = sys.modules["app.serve"]
    else:
        if not (ROOT / "packaging" / "model" / "model.onnx").exists():
            pytest.skip("packaging/model/model.onnx absent")
        sys.path.insert(0, str(ROOT / "packaging"))
        serve = importlib.import_module("app.serve")
    from fastapi.testclient import TestClient

    row = {c: 1.0 for c in cfg.numeric} | {c: "inconnu" for c in cfg.categorical}
    serve.prediction_log.addHandler(caplog.handler)
    try:
        r = TestClient(serve.app).post("/predict", json={"instances": [row, row]})
    finally:
        serve.prediction_log.removeHandler(caplog.handler)
    ids = [p["prediction_id"] for p in r.json()["predictions"]]
    events = [json.loads(m) for m in caplog.messages if '"event":"prediction"' in m]
    assert len(set(ids)) == 2
    assert [e["prediction_id"] for e in events] == ids
    assert all(datetime.fromisoformat(e["predicted_at"]).tzinfo for e in events)


def test_alertes_distinctes_avec_runbook():
    rules = yaml.safe_load((ROOT / "monitoring" / "scoring-alerts.yaml").read_text("utf-8"))
    alerts = {r["alert"]: r for g in rules["spec"]["groups"] for r in g["rules"] if "alert" in r}
    drift = alerts["ScoringPredictionDrift"]
    perf = alerts["ScoringPerformanceDegradation"]
    # Seule la dégradation confirmée peut lancer un ré-entraînement
    assert "ct_trigger" not in drift["labels"]
    assert perf["labels"]["ct_trigger"] == "true"
    titles = (ROOT / "monitoring" / "runbooks.md").read_text("utf-8").lower()
    for name, rule in alerts.items():
        assert f"## {name.lower()}" in titles, name
        assert rule["annotations"]["runbook"].endswith("#" + name.lower())


def test_cronjob_lance_le_bon_script():
    job = yaml.safe_load((ROOT / "monitoring" / "predictions-cronjob.yaml").read_text("utf-8"))
    (container,) = job["spec"]["jobTemplate"]["spec"]["template"]["spec"]["containers"]
    assert (ROOT / container["command"][1]).exists()
    names = {e["name"] for e in container["env"]}
    source = (ROOT / container["command"][1]).read_text("utf-8")
    for name in names - {"AWS_ENDPOINT_URL", "AWS_DEFAULT_REGION", "AWS_ACCESS_KEY_ID",
                         "AWS_SECRET_ACCESS_KEY", "AWS_REQUEST_CHECKSUM_CALCULATION",
                         "LOKI_URL", "PUSHGATEWAY_URL"}:  # fmt: skip
        assert f'"{name}"' in source, name
