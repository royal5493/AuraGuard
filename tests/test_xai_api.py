from fastapi.testclient import TestClient

from backend.main import create_app


def test_xai_api_datasets_explain_and_benchmark():
    app = create_app()
    client = TestClient(app)

    ds_resp = client.get("/api/v1/xai/datasets")
    assert ds_resp.status_code == 200
    datasets = ds_resp.json()["datasets"]
    ids = [d["dataset_id"] for d in datasets]
    assert {"causal_synthetic", "breast_cancer", "auraguard_ecg"}.issubset(set(ids))

    # Verify real preset sample_id resolution + shap_heavy mode + causal_graph schema
    exp_resp = client.post(
        "/api/v1/xai/explain",
        json={
            "dataset_id": "causal_synthetic",
            "sample_id": "high_risk_confounded",
            "noise_sigma": 0.08,
            "adversarial_eps": 0.15,
            "adaptive_mode": "shap_heavy",
        },
    )
    assert exp_resp.status_code == 200
    data = exp_resp.json()
    assert data["adaptive_weights"]["alpha_shap"] > 0.5
    assert len(data["features"]) == 6
    assert "stability_metrics" in data and "adversarial_robustness" in data
    cg = data["causal_graph"]
    assert isinstance(cg["nodes"], list) and all(isinstance(n["id"], str) for n in cg["nodes"])
    assert len(cg["edges"]) >= 4
    assert isinstance(cg["causal_assumptions"], str) and len(cg["causal_assumptions"]) > 10
    assert isinstance(cg["limitations"], str) and len(cg["limitations"]) > 10

    # Verify invalid dataset returns clean HTTP 400
    bad_resp = client.post("/api/v1/xai/explain", json={"dataset_id": "nonexistent_ds"})
    assert bad_resp.status_code == 400

    # Verify GET benchmark returns exact frontend XaiBenchmarkResponse fields
    bench_resp = client.get("/api/v1/xai/benchmark")
    assert bench_resp.status_code == 200
    bench = bench_resp.json()
    assert {"mean_stability_gain_pct", "causal_precision_at_3_pct", "adversarial_drift_reduction_pct", "benchmark_runtime_ms"}.issubset(
        bench["summary_kpis"].keys()
    )
    assert bench["datasets"] == ["causal_synthetic", "breast_cancer", "auraguard_ecg"]
    assert len(bench["methods"]) == 4
    first_row = bench["methods"][0]
    assert {
        "method",
        "local_fidelity_r2",
        "causal_precision_at_3",
        "spurious_suppression_pct",
        "noise_cosine",
        "noise_spearman",
        "lipschitz_constant",
        "adversarial_stability",
        "mean_uncertainty_width",
    }.issubset(first_row.keys())
