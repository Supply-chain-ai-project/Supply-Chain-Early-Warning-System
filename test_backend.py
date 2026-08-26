"""
Automated tests for the Supply Chain Early-Warning System.
Run by CI on every push. Also runnable locally with:  pytest test_backend.py -v

These tests validate the core prediction pipeline WITHOUT requiring an
Anthropic API key, so CI runs free and fast. LLM agent endpoints are
tested for importability and structure only.
"""

import os
import pytest
import pandas as pd
import joblib


# ---------------------------------------------------------
# Model artifact tests
# ---------------------------------------------------------
def test_model_artifacts_exist():
    """The trained model and its feature list must be present."""
    assert os.path.exists("risk_model.pkl"), "risk_model.pkl missing"
    assert os.path.exists("model_features.pkl"), "model_features.pkl missing"


def test_model_loads():
    """The saved model should deserialize correctly."""
    model = joblib.load("risk_model.pkl")
    features = joblib.load("model_features.pkl")
    assert model is not None
    assert isinstance(features, list)
    assert len(features) > 0


# ---------------------------------------------------------
# Prediction pipeline tests
# ---------------------------------------------------------
def test_scoring_returns_valid_output():
    """score_frame must return well-formed risk assessments."""
    from predict_risk import score_frame

    df = pd.read_csv("data/dataco_supply_chain.csv", encoding="latin-1")
    sample = df.sample(5, random_state=42)
    results = score_frame(sample)

    assert len(results) == 5
    for r in results:
        assert 0.0 <= r["risk_probability"] <= 1.0, "probability out of range"
        assert r["risk_level"] in ("HIGH", "MEDIUM", "LOW"), "invalid risk tier"
        assert isinstance(r["top_reasons"], list)


def test_risk_tiers_match_thresholds():
    """Risk tier labels must be consistent with their probability thresholds."""
    from predict_risk import score_frame

    df = pd.read_csv("data/dataco_supply_chain.csv", encoding="latin-1")
    results = score_frame(df.sample(30, random_state=7))

    for r in results:
        p, level = r["risk_probability"], r["risk_level"]
        if level == "HIGH":
            assert p >= 0.60
        elif level == "MEDIUM":
            assert 0.45 <= p < 0.60
        else:
            assert p < 0.45


def test_model_discriminates_shipping_modes():
    """
    Regression test on the core finding: First Class shipments (95% late in
    the data) must score higher average risk than Standard Class (38% late).
    If this fails, the model or encoding pipeline has broken.
    """
    from predict_risk import score_frame

    df = pd.read_csv("data/dataco_supply_chain.csv", encoding="latin-1")
    first = df[df["Shipping Mode"] == "First Class"].sample(20, random_state=1)
    standard = df[df["Shipping Mode"] == "Standard Class"].sample(20, random_state=1)

    first_avg = sum(r["risk_probability"] for r in score_frame(first)) / 20
    standard_avg = sum(r["risk_probability"] for r in score_frame(standard)) / 20

    assert first_avg > standard_avg, (
        f"Model fails to discriminate: First Class {first_avg:.3f} "
        f"should exceed Standard Class {standard_avg:.3f}"
    )


def test_no_leakage_columns_in_features():
    """
    Critical methodological test: post-shipment columns must never appear
    in the model's feature set. This protects the paper's central claim.
    """
    features = joblib.load("model_features.pkl")
    leakage_terms = ["Days for shipping (real)", "Delivery Status", "Order Status"]

    for feat in features:
        for leak in leakage_terms:
            assert not feat.startswith(leak), f"LEAKAGE DETECTED: {feat}"


# ---------------------------------------------------------
# Backend API tests
# ---------------------------------------------------------
def test_backend_imports():
    """The FastAPI app must import without error."""
    os.environ.setdefault("ANTHROPIC_API_KEY", "test-key-for-ci")
    import main
    assert main.app is not None


def test_scan_endpoint():
    """The /scan endpoint must return a valid summary and shipment list."""
    os.environ.setdefault("ANTHROPIC_API_KEY", "test-key-for-ci")
    from fastapi.testclient import TestClient
    import main

    client = TestClient(main.app)
    res = client.post("/scan", json={"n_shipments": 8, "seed": 1})
    assert res.status_code == 200

    data = res.json()
    assert data["summary"]["scanned"] == 8
    assert len(data["shipments"]) == 8
    # results must be sorted highest-risk first
    probs = [s["risk_probability"] for s in data["shipments"]]
    assert probs == sorted(probs, reverse=True)


def test_health_endpoint():
    """The root health endpoint must respond."""
    os.environ.setdefault("ANTHROPIC_API_KEY", "test-key-for-ci")
    from fastapi.testclient import TestClient
    import main

    client = TestClient(main.app)
    res = client.get("/")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_dashboard_filtering():
    """Dashboard filtering by risk level must return only matching tiers."""
    os.environ.setdefault("ANTHROPIC_API_KEY", "test-key-for-ci")
    from fastapi.testclient import TestClient
    import main

    client = TestClient(main.app)
    res = client.post("/dashboard", json={"risk_levels": ["HIGH"], "page": 1, "page_size": 10})
    assert res.status_code == 200

    for order in res.json()["orders"]:
        assert order["risk_level"] == "HIGH"
