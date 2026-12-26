"""
Strict TDD verification suite for AuraGuard PS-6 Trustworthy, Causal and
Uncertainty-Aware Explainable AI (`trust_xai/`).

Covers:
1. Dataset catalog, deterministic SCM, Breast Cancer train-only proxy injection,
   and AuraGuard ECG integration.
2. Exact Coalitional SHAP (efficiency axiom for M<=9 and M>9 antithetic fallback).
3. Weighted Ridge LIME and Robust Huber-IRLS LIME fidelity & stability.
4. Bootstrap feature CI & split-conformal uncertainty reliability tiers.
5. Causal DAG + Partial Correlation Matrix + Interventional do(X_j) separation
   of causal drivers from spurious proxies + explicit scope limitations.
6. Noise stability (Cosine, Spearman, Top-3 Jaccard, Lipschitz) & PGD-style
   adversarial robustness probing.
7. End-to-end `explain_instance` JSON schema & `run_ps6_benchmark` KPI assertions.
"""

from __future__ import annotations

import json
import numpy as np
import pytest


def test_public_exports_and_dataset_catalog():
    from trust_xai import explain_instance, list_datasets, run_ps6_benchmark

    assert callable(explain_instance)
    assert callable(list_datasets)
    assert callable(run_ps6_benchmark)

    catalog = list_datasets()
    assert isinstance(catalog, list)
    assert len(catalog) == 3

    by_id = {d["dataset_id"]: d for d in catalog}
    assert set(by_id.keys()) == {"causal_synthetic", "breast_cancer", "auraguard_ecg"}

    assert by_id["causal_synthetic"]["feature_names"] == [
        "X0_true_risk",
        "X1_dose_load",
        "X2_temporal_lag",
        "X3_confounder_proxy",
        "X4_noise_sensor",
        "X5_batch_drift",
    ]
    assert len(by_id["breast_cancer"]["feature_names"]) == 8
    assert "hospital_site_proxy" in by_id["breast_cancer"]["feature_names"]
    assert by_id["auraguard_ecg"]["feature_names"] == [
        "mean",
        "std",
        "max_amp",
        "qrs_count",
        "rmssd",
        "zero_crossings",
        "sensor_clock_drift",
    ]

    for ds in catalog:
        assert ds["name"]
        assert ds["description"]
        assert len(ds["sample_presets"]) >= 2
        for preset in ds["sample_presets"]:
            assert set(preset.keys()) >= {"sample_id", "label", "features"}
            assert list(preset["features"].keys()) == ds["feature_names"]


def test_exact_shap_efficiency_and_antithetic_fallback():
    from trust_xai.explainers import compute_exact_shap

    rng = np.random.default_rng(123)
    bg = rng.normal(0.0, 1.0, size=(32, 6))
    x = np.array([1.8, -1.2, 0.9, 0.0, 0.5, -0.4], dtype=np.float64)

    def nonlinear_fn(X: np.ndarray) -> np.ndarray:
        logits = 1.5 * X[:, 0] - 0.8 * X[:, 1] + 0.6 * X[:, 0] * X[:, 2]
        return 1.0 / (1.0 + np.exp(-logits))

    res = compute_exact_shap(nonlinear_fn, x, bg)
    phi = res["phi"]
    assert phi.shape == (6,)
    assert res["method"] == "exact_shap"
    # Efficiency axiom: sum(phi) + base_value == f(x)
    assert abs(float(np.sum(phi)) + res["base_value"] - res["prediction"]) < 1e-6
    # Irrelevant features 3, 4, 5 must have zero Shapley value
    assert np.allclose(phi[3:], 0.0, atol=1e-7)
    # Active features 0, 1 must be non-trivial with expected signs
    assert phi[0] > 0.05
    assert phi[1] > 0.05  # x[1]=-1.2 with negative weight -0.8 pushes prediction up

    # Test M > 9 antithetic paired Kernel SHAP fallback
    bg_large = rng.normal(0.0, 1.0, size=(24, 11))
    x_large = np.ones(11, dtype=np.float64)

    def linear_large(X: np.ndarray) -> np.ndarray:
        logits = 1.2 * X[:, 0] - 0.9 * X[:, 1] + 0.4 * X[:, 2]
        return 1.0 / (1.0 + np.exp(-logits))

    res_large = compute_exact_shap(linear_large, x_large, bg_large, rng=rng, n_samples=256)
    assert res_large["phi"].shape == (11,)
    assert res_large["method"] == "antithetic_kernel_shap"
    assert abs(float(np.sum(res_large["phi"])) + res_large["base_value"] - res_large["prediction"]) < 1e-4
    assert res_large["phi"][0] > 0.0
    assert res_large["phi"][1] < 0.0


def test_lime_and_robust_lime_fidelity_and_outlier_resistance():
    from trust_xai.explainers import compute_lime_attribution, compute_robust_lime

    rng = np.random.default_rng(7)
    x = np.array([1.0, -0.5, 0.2, 0.0, 0.1], dtype=np.float64)
    stds = np.ones(5, dtype=np.float64)

    def smooth_fn(X: np.ndarray) -> np.ndarray:
        logits = 2.0 * X[:, 0] - 1.5 * X[:, 1] + 0.5 * X[:, 2]
        return 1.0 / (1.0 + np.exp(-logits))

    lime_res = compute_lime_attribution(smooth_fn, x, stds, rng=np.random.default_rng(9))
    attr = lime_res["attribution"]
    assert attr.shape == (5,)
    assert np.isclose(np.sum(np.abs(attr)), 1.0, atol=1e-6)
    assert lime_res["r2"] > 0.80
    assert attr[0] > 0.0
    assert attr[1] < 0.0
    assert abs(attr[0]) > abs(attr[3])

    # Step/spike glitch test: Robust Huber-LIME resists isolated boundary spikes better
    def glitchy_fn(X: np.ndarray) -> np.ndarray:
        base = smooth_fn(X)
        spike_mask = (np.abs(X[:, 3]) > 0.85) & (np.abs(X[:, 4]) > 0.6)
        return np.where(spike_mask, 1.0 - base, base)

    r_res = compute_robust_lime(glitchy_fn, x, stds, rng=np.random.default_rng(9))
    assert r_res["attribution"].shape == (5,)
    assert np.isclose(np.sum(np.abs(r_res["attribution"])), 1.0, atol=1e-6)
    assert abs(r_res["attribution"][0]) > abs(r_res["attribution"][3])


def test_bootstrap_and_conformal_uncertainty_tiers():
    from trust_xai.explainers import compute_bootstrap_uncertainty

    rng = np.random.default_rng(42)
    cal_scores = np.linspace(0.01, 0.35, 100)

    def dummy_samples_fn(idx: np.ndarray, draw_rng: np.random.Generator) -> np.ndarray:
        base = np.array([0.30, -0.20, 0.15, 0.02])
        return base + draw_rng.normal(0.0, 0.03, size=4)

    high_conf = compute_bootstrap_uncertainty(
        n_features=4,
        n_background=32,
        sample_attribution_fn=dummy_samples_fn,
        rng=rng,
        n_bootstrap=24,
        prediction_prob=0.96,
        calibration_scores=cal_scores,
    )
    assert high_conf["ci_low"].shape == (4,)
    assert high_conf["ci_high"].shape == (4,)
    assert np.all(high_conf["ci_low"] <= high_conf["ci_high"])
    assert np.all(high_conf["std_err"] > 0.0)
    assert 0.0 <= high_conf["conformal_uncertainty"] <= 1.0
    assert high_conf["reliability_tier"] == "HIGH"

    low_conf = compute_bootstrap_uncertainty(
        n_features=4,
        n_background=32,
        sample_attribution_fn=dummy_samples_fn,
        rng=rng,
        n_bootstrap=24,
        prediction_prob=0.51,
        calibration_scores=cal_scores,
    )
    assert low_conf["conformal_uncertainty"] > high_conf["conformal_uncertainty"]
    assert low_conf["reliability_tier"] in {"MEDIUM", "LOW"}
    assert low_conf["conformal_uncertainty"] >= 0.55
    assert low_conf["reliability_tier"] == "LOW"


def test_causal_analyzer_separates_drivers_from_spurious_proxies():
    from trust_xai.causal_analyzer import analyze_causal_structure
    from trust_xai.datasets import get_dataset_bundle
    from trust_xai.explainers import compute_exact_shap

    for ds_id, expected_causal, expected_spurious in [
        ("causal_synthetic", {"X0_true_risk", "X1_dose_load", "X2_temporal_lag"}, {"X3_confounder_proxy"}),
        ("breast_cancer", None, {"hospital_site_proxy"}),
        ("auraguard_ecg", {"mean", "std", "max_amp", "qrs_count", "rmssd", "zero_crossings"}, {"sensor_clock_drift"}),
    ]:
        bundle = get_dataset_bundle(ds_id)
        x = bundle.X_eval[0]
        obs_shap = compute_exact_shap(bundle.predict_proba_pos, x, bundle.X_background)["phi"]

        out = analyze_causal_structure(
            x=x,
            predict_fn=bundle.predict_proba_pos,
            bundle=bundle,
            obs_attribution=obs_shap,
        )

        pcorr = out["partial_corr_matrix"]
        assert pcorr.shape == (len(bundle.feature_names) + 1, len(bundle.feature_names) + 1)
        assert np.allclose(pcorr, pcorr.T, atol=1e-6)
        assert np.allclose(np.diag(pcorr), 1.0, atol=1e-6)
        assert np.all((pcorr >= -1.0001) & (pcorr <= 1.0001))

        graph = out["causal_graph"]
        assert "correlation" in graph["limitations"].lower()
        assert len(graph["causal_assumptions"]) > 20
        assert len(graph["edges"]) >= 3

        by_name = {bundle.feature_names[i]: i for i in range(len(bundle.feature_names))}
        flagged_spurious = {
            bundle.feature_names[i]
            for i, flag in enumerate(out["is_spurious_proxy"])
            if flag
        }
        assert flagged_spurious == expected_spurious
        for sp in expected_spurious:
            idx = by_name[sp]
            assert out["is_spurious_proxy"][idx] is True
            assert out["is_causal_driver"][idx] is False
            assert abs(out["causal_effects"][idx]) < 1e-6

        if expected_causal is not None:
            causal_driver_count = sum(1 for c in expected_causal if out["is_causal_driver"][by_name[c]])
            assert causal_driver_count >= 2


def test_noise_stability_and_adversarial_robustness():
    from trust_xai.datasets import get_dataset_bundle
    from trust_xai.explainers import compute_exact_shap, compute_lime_attribution, compute_robust_lime
    from trust_xai.stability_adversarial import evaluate_adversarial_robustness, measure_noise_stability

    bundle = get_dataset_bundle("causal_synthetic")
    x = bundle.X_eval[0]
    rng = np.random.default_rng(42)

    def explain_bundle_fn(x_pt: np.ndarray) -> dict[str, np.ndarray]:
        shap_phi = compute_exact_shap(bundle.predict_proba_pos, x_pt, bundle.X_background[:16])["phi"]
        lime_attr = compute_lime_attribution(
            bundle.predict_proba_pos,
            x_pt,
            bundle.feature_stds,
            rng=np.random.default_rng(11),
            n_samples=160,
            kernel_width=0.45 * np.sqrt(len(x_pt)),
            ridge_alpha=0.15,
            baseline=bundle.bg_mean,
        )["attribution"]
        robust_attr = compute_robust_lime(
            bundle.predict_proba_pos,
            x_pt,
            bundle.feature_stds,
            rng=np.random.default_rng(11),
            n_samples=160,
            baseline=bundle.bg_mean,
        )["attribution"]
        scale = max(float(np.sum(np.abs(shap_phi))), 0.2)
        hybrid = 0.55 * shap_phi + 0.45 * (robust_attr * scale)
        return {
            "standalone_lime": lime_attr,
            "standalone_shap": shap_phi,
            "proposed_hybrid": hybrid,
        }

    stab = measure_noise_stability(
        explain_bundle_fn,
        x,
        rng=rng,
        sigma=0.08,
        n_draws=10,
        feature_stds=bundle.feature_stds,
    )
    assert -1.0 <= stab["cosine_lime"] <= 1.0
    assert -1.0 <= stab["cosine_hybrid"] <= 1.0
    assert stab["cosine_hybrid"] >= stab["cosine_lime"]
    assert stab["lipschitz_hybrid"] <= stab["lipschitz_lime"]
    assert 0.0 <= stab["top3_jaccard_hybrid"] <= 1.0

    adv = evaluate_adversarial_robustness(
        predict_fn=bundle.predict_proba_pos,
        explain_fn=explain_bundle_fn,
        x=x,
        eps=0.15,
        feature_stds=bundle.feature_stds,
        bg_mean=bundle.bg_mean,
        rng=rng,
    )
    assert adv["eps"] == pytest.approx(0.15)
    assert isinstance(adv["prediction_flip_clean_vs_adv"], bool)
    assert isinstance(adv["fooling_detected"], bool)
    assert adv["shap_shift_pct"] >= 0.0
    assert adv["lime_shift_pct"] >= 0.0
    assert adv["hybrid_shift_pct"] >= 0.0
    assert adv["hybrid_shift_pct"] <= adv["lime_shift_pct"] + 1e-6


def test_explain_instance_end_to_end_all_datasets_and_json_contract():
    from trust_xai import explain_instance, list_datasets

    required_top_keys = {
        "dataset_id",
        "model_name",
        "prediction_label",
        "prediction_prob",
        "conformal_uncertainty",
        "reliability_tier",
        "adaptive_weights",
        "features",
        "causal_graph",
        "stability_metrics",
        "adversarial_robustness",
        "latency_ms",
    }
    required_feat_keys = {
        "name",
        "value",
        "shap_score",
        "lime_score",
        "hybrid_score",
        "causal_effect",
        "is_causal_driver",
        "is_spurious_proxy",
        "ci_low",
        "ci_high",
        "std_err",
    }
    required_stab_keys = {
        "noise_sigma",
        "cosine_hybrid",
        "cosine_shap",
        "cosine_lime",
        "spearman_hybrid",
        "spearman_shap",
        "spearman_lime",
        "top3_jaccard_hybrid",
        "top3_jaccard_lime",
        "lipschitz_hybrid",
        "lipschitz_lime",
    }
    required_adv_keys = {
        "eps",
        "attack_type",
        "prediction_flip_clean_vs_adv",
        "shap_shift_pct",
        "lime_shift_pct",
        "hybrid_shift_pct",
        "fooling_detected",
        "summary",
    }

    catalog = {d["dataset_id"]: d for d in list_datasets()}

    for ds_id, ds_info in catalog.items():
        res = explain_instance(dataset_id=ds_id, sample_index=0)
        # Must be strictly JSON-serializable
        dumped = json.dumps(res)
        assert len(dumped) > 100

        assert required_top_keys.issubset(res.keys())
        assert res["dataset_id"] == ds_id
        assert 0.0 <= res["prediction_prob"] <= 1.0
        assert 0.0 <= res["conformal_uncertainty"] <= 1.0
        assert res["reliability_tier"] in {"HIGH", "MEDIUM", "LOW"}
        assert res["latency_ms"] > 0.0

        aw = res["adaptive_weights"]
        assert set(aw.keys()) >= {"alpha_shap", "beta_lime", "gamma_causal", "local_r2", "adaptation_reason"}
        assert np.isclose(aw["alpha_shap"] + aw["beta_lime"] + aw["gamma_causal"], 1.0, atol=1e-5)

        assert len(res["features"]) == len(ds_info["feature_names"])
        for feat in res["features"]:
            assert required_feat_keys.issubset(feat.keys())
            assert feat["ci_low"] <= feat["ci_high"]

        # Exact SHAP efficiency check when base_value is exposed
        if "base_value" in res:
            shap_sum = sum(f["shap_score"] for f in res["features"])
            assert abs(shap_sum + res["base_value"] - res["prediction_prob"]) < 1e-4

        cg = res["causal_graph"]
        assert set(cg.keys()) >= {"nodes", "edges", "causal_assumptions", "limitations"}
        assert isinstance(cg["causal_assumptions"], str) and len(cg["causal_assumptions"]) > 20
        assert isinstance(cg["limitations"], str) and "correlation" in cg["limitations"].lower()

        assert required_stab_keys.issubset(res["stability_metrics"].keys())
        assert required_adv_keys.issubset(res["adversarial_robustness"].keys())

    # Verify custom features override works cleanly & AuraGuard ECG benign vs arrhythmia presets
    ecg_presets = {p["sample_id"]: p for p in catalog["auraguard_ecg"]["sample_presets"]}
    benign_key = next(k for k in ecg_presets if "normal" in k.lower() or "benign" in k.lower())
    arr_key = next(k for k in ecg_presets if "arrhythmia" in k.lower())

    res_benign = explain_instance(dataset_id="auraguard_ecg", features=ecg_presets[benign_key]["features"])
    res_arr = explain_instance(dataset_id="auraguard_ecg", features=ecg_presets[arr_key]["features"])
    assert res_benign["prediction_label"] == "NO_ARRHYTHMIA"
    assert res_arr["prediction_label"] == "ARRHYTHMIA_SUSPECTED"
    assert res_arr["prediction_prob"] > res_benign["prediction_prob"]


def test_ps6_benchmark_proves_proposed_superiority():
    from trust_xai import run_ps6_benchmark

    bench = run_ps6_benchmark()
    dumped = json.dumps(bench)
    assert len(dumped) > 100

    assert set(bench.keys()) >= {"summary_kpis", "methods", "datasets"}
    assert len(bench["datasets"]) == 3

    by_method = {m["method"]: m for m in bench["methods"]}
    expected_methods = {
        "Standalone LIME",
        "Standalone SHAP",
        "Fixed 50/50 Blend",
        "Adaptive CausalSHAP-LIME (Proposed)",
    }
    assert set(by_method.keys()) == expected_methods

    lime_m = by_method["Standalone LIME"]
    shap_m = by_method["Standalone SHAP"]
    blend_m = by_method["Fixed 50/50 Blend"]
    prop_m = by_method["Adaptive CausalSHAP-LIME (Proposed)"]

    # Proposed must beat Standalone LIME on noise stability and Lipschitz smoothness
    assert prop_m["cosine_stability"] > lime_m["cosine_stability"]
    assert prop_m["spearman_stability"] > lime_m["spearman_stability"]
    assert prop_m["top3_jaccard"] >= lime_m["top3_jaccard"]
    assert prop_m["lipschitz_constant"] < lime_m["lipschitz_constant"]

    # Proposed must beat naive baselines on causal precision@3 (spurious proxy suppression)
    assert prop_m["causal_precision_at_3"] > lime_m["causal_precision_at_3"]
    assert prop_m["causal_precision_at_3"] > shap_m["causal_precision_at_3"]
    assert prop_m["causal_precision_at_3"] > blend_m["causal_precision_at_3"]
    assert prop_m["spurious_top3_rate"] < lime_m["spurious_top3_rate"]
    assert prop_m["spurious_top3_rate"] < shap_m["spurious_top3_rate"]

    # Proposed quantifies uncertainty coverage cleanly
    assert 0.50 <= prop_m["uncertainty_coverage"] <= 1.0
