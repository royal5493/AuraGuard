"""
Adaptive CausalSHAP-LIME Hybrid Explainer & Public `explain_instance` Entrypoint
for AuraGuard PS-6 Trustworthy Explainable AI.
"""

from __future__ import annotations

import time
from typing import Any

import numpy as np

from trust_xai.causal_analyzer import analyze_causal_structure, compute_interventional_effects
from trust_xai.datasets import DatasetBundle, get_dataset_bundle
from trust_xai.explainers import (
    _weighted_ridge_fit,
    compute_bootstrap_uncertainty,
    compute_exact_shap,
    compute_lime_attribution,
    compute_prediction_uncertainty,
    compute_robust_lime,
    shapley_from_coalition_values,
)
from trust_xai.stability_adversarial import (
    _cosine_sim,
    evaluate_adversarial_robustness,
    measure_noise_stability,
)


def _resolve_instance(
    bundle: DatasetBundle,
    sample_index: int | None,
    features: dict[str, float] | None,
) -> np.ndarray:
    if features is not None:
        missing = [name for name in bundle.feature_names if name not in features]
        if missing:
            raise ValueError(f"Missing required features for '{bundle.dataset_id}': {missing}")
        return np.array([float(features[name]) for name in bundle.feature_names], dtype=np.float64)

    idx = 0 if sample_index is None else int(sample_index)
    if idx < 0 or idx >= len(bundle.X_eval):
        raise ValueError(f"sample_index {idx} out of range [0, {len(bundle.X_eval) - 1}] for '{bundle.dataset_id}'.")
    return bundle.X_eval[idx].copy()


def _blend_hybrid_scores(
    shap_phi: np.ndarray,
    robust_lime_attr: np.ndarray,
    causal_effects: np.ndarray,
    causal_mask: np.ndarray,
    is_spurious_proxy: list[bool],
    alpha: float,
    beta: float,
    gamma: float,
) -> np.ndarray:
    """
    Combine Exact SHAP, Robust Huber-LIME, and Interventional Causal Effects on a
    consistent probability-margin scale with causal-graph spurious-proxy suppression.
    """
    shap_scale = max(float(np.sum(np.abs(shap_phi))), 0.15)
    lime_scaled = robust_lime_attr * shap_scale
    blended = alpha * shap_phi + beta * lime_scaled + gamma * causal_effects

    if gamma > 0.0:
        spurious_gate = max(0.05, 1.0 - 2.6 * gamma)
        noise_gate = max(0.25, 1.0 - 1.2 * gamma)
        gates = np.ones_like(blended)
        for j in range(len(blended)):
            if is_spurious_proxy[j]:
                gates[j] = spurious_gate
            elif not causal_mask[j]:
                gates[j] = noise_gate
        blended = blended * gates

    return blended


def _compute_adaptive_weights(
    local_r2: float,
    stability_gap: float,
    epistemic_uncertainty: float,
    spurious_pressure: float,
    adaptive_mode: str,
) -> tuple[float, float, float, str]:
    """Compute normalized (alpha_shap, beta_lime, gamma_causal) + human-readable rationale."""
    if adaptive_mode == "fixed":
        return 0.50, 0.50, 0.00, "Fixed 50/50 observational SHAP+LIME blend (no causal regularization)."
    if adaptive_mode == "balanced":
        return 0.34, 0.33, 0.33, "Balanced uniform weighting across SHAP, Robust LIME, and Causal intervention."
    if adaptive_mode == "causal_heavy":
        return 0.35, 0.15, 0.50, "Causal-heavy mode prioritizing interventional drivers over local surrogate slopes."
    if adaptive_mode == "shap_heavy":
        return 0.68, 0.12, 0.20, "SHAP-heavy mode emphasizing coalitional Shapley stability with light causal regularization."
    if adaptive_mode == "lime_heavy":
        return 0.15, 0.65, 0.20, "LIME-heavy mode prioritizing local linear boundary fidelity alongside causal gating."

    # Default "auto" dynamic adaptation driven by fidelity, stability gap, uncertainty, and proxy load
    raw_beta = 0.28 * (0.35 + 0.65 * local_r2) * max(0.22, 1.0 - 1.8 * stability_gap)
    raw_gamma = 0.28 + 0.22 * spurious_pressure + 0.12 * epistemic_uncertainty
    raw_alpha = 0.44 + 0.20 * stability_gap + 0.10 * (1.0 - local_r2)

    total = raw_alpha + raw_beta + raw_gamma
    alpha = round(raw_alpha / total, 4)
    beta = round(raw_beta / total, 4)
    gamma = round(max(0.0, 1.0 - alpha - beta), 4)

    reason = (
        f"Auto-adapted from local LIME R^2={local_r2:.2f}, noise stability gap={stability_gap:.2f}, "
        f"epistemic uncertainty={epistemic_uncertainty:.2f}, and spurious proxy pressure={spurious_pressure:.2f}: "
        f"assigned alpha_shap={alpha:.2f}, beta_lime={beta:.2f}, gamma_causal={gamma:.2f}."
    )
    return alpha, beta, gamma, reason


def explain_instance(
    dataset_id: str = "causal_synthetic",
    sample_index: int | None = 0,
    features: dict[str, float] | None = None,
    noise_sigma: float = 0.08,
    adversarial_eps: float = 0.15,
    bootstrap_runs: int = 24,
    adaptive_mode: str = "auto",
) -> dict[str, Any]:
    """
    Generate a full PS-6 Trustworthy, Causal, and Uncertainty-Aware XAI explanation
    for a single instance from one of the 3 benchmark suites (or custom feature dict).
    """
    t0 = time.perf_counter()
    bundle = get_dataset_bundle(dataset_id)
    x = _resolve_instance(bundle, sample_index=sample_index, features=features)
    m = len(bundle.feature_names)

    pred_prob = float(np.clip(bundle.predict_proba_pos(x[None, :])[0], 0.0, 1.0))
    pred_label = bundle.label_names[1] if pred_prob >= 0.5 else bundle.label_names[0]

    # 1. Exact Coalitional SHAP + Standalone LIME + Robust Huber-LIME
    shap_res = compute_exact_shap(bundle.predict_proba_pos, x, bundle.X_background)
    shap_phi = shap_res["phi"]

    lime_res = compute_lime_attribution(
        bundle.predict_proba_pos,
        x,
        bundle.feature_stds,
        rng=np.random.default_rng(17),
        n_samples=140,
        kernel_width=0.42 * np.sqrt(m),
        ridge_alpha=0.12,
        perturbation_scale=0.55,
        baseline=bundle.bg_mean,
    )
    lime_attr = lime_res["attribution"]

    robust_res = compute_robust_lime(
        bundle.predict_proba_pos,
        x,
        bundle.feature_stds,
        rng=np.random.default_rng(17),
        n_samples=200,
        kernel_width=0.95 * np.sqrt(m),
        ridge_alpha=2.5,
        baseline=bundle.bg_mean,
    )
    robust_attr = robust_res["attribution"]

    # 2. Causal DAG, Precision Partial Correlations, & Interventional Effects
    causal_res = analyze_causal_structure(
        x=x,
        predict_fn=bundle.predict_proba_pos,
        bundle=bundle,
        obs_attribution=shap_phi,
    )
    causal_effects = causal_res["causal_effects"]
    causal_mask = causal_res["causal_mask"]
    is_causal_driver = causal_res["is_causal_driver"]
    is_spurious_proxy = causal_res["is_spurious_proxy"]

    # 3. Prediction uncertainty & preliminary stability gap for adaptive weighting
    pred_unc = compute_prediction_uncertainty(pred_prob, calibration_scores=bundle.calibration_scores)
    spurious_indices = [j for j, flag in enumerate(is_spurious_proxy) if flag]
    total_shap_l1 = max(float(np.sum(np.abs(shap_phi))), 1e-8)
    spurious_pressure = float(sum(abs(shap_phi[j]) for j in spurious_indices) / total_shap_l1)

    prelim_rng = np.random.default_rng(901)
    prelim_cos_shap: list[float] = []
    prelim_cos_lime: list[float] = []
    for k in range(4):
        dx_std = prelim_rng.normal(0.0, max(noise_sigma, 1e-4), size=x.shape)
        x_p = x + dx_std * bundle.feature_stds
        s_p = compute_exact_shap(bundle.predict_proba_pos, x_p, bundle.X_background[:14])["phi"]
        l_p = compute_lime_attribution(
            bundle.predict_proba_pos,
            x_p,
            bundle.feature_stds,
            rng=np.random.default_rng(200 + k),
            n_samples=120,
            kernel_width=0.42 * np.sqrt(m),
            ridge_alpha=0.12,
            baseline=bundle.bg_mean,
        )["attribution"]
        prelim_cos_shap.append(_cosine_sim(shap_phi, s_p))
        prelim_cos_lime.append(_cosine_sim(lime_attr, l_p))

    stability_gap = max(0.0, float(np.mean(prelim_cos_shap)) - float(np.mean(prelim_cos_lime)))
    alpha_shap, beta_lime, gamma_causal, adaptation_reason = _compute_adaptive_weights(
        local_r2=lime_res["r2"],
        stability_gap=stability_gap,
        epistemic_uncertainty=pred_unc["conformal_uncertainty"],
        spurious_pressure=spurious_pressure,
        adaptive_mode=adaptive_mode,
    )

    hybrid_scores = _blend_hybrid_scores(
        shap_phi=shap_phi,
        robust_lime_attr=robust_attr,
        causal_effects=causal_effects,
        causal_mask=causal_mask,
        is_spurious_proxy=is_spurious_proxy,
        alpha=alpha_shap,
        beta=beta_lime,
        gamma=gamma_causal,
    )

    # 4. Fast vectorized Bootstrap Uncertainty Quantification (24 resamples)
    coalition_grid = shap_res["coalition_grid"]
    int_grid = causal_res["interventional_grid"]
    U_rob = robust_res["U"]
    y_rob = robust_res["y_pert"]
    w_rob = robust_res["weights"]
    n_rob = len(y_rob)
    k_bg = coalition_grid.shape[1]

    def _bootstrap_draw(bg_idx: np.ndarray, draw_rng: np.random.Generator) -> np.ndarray:
        v_boot = np.mean(coalition_grid[:, bg_idx], axis=1)
        phi_b = shapley_from_coalition_values(v_boot, m)
        c_base = float(np.mean(bundle.predict_proba_pos(bundle.X_background[bg_idx])))
        causal_b = np.where(causal_mask, np.mean(int_grid[:, bg_idx], axis=1) - c_base, 0.0)

        p_idx = draw_rng.integers(0, n_rob, size=n_rob)
        coef_b, _, _ = _weighted_ridge_fit(U_rob[p_idx], y_rob[p_idx], w_rob[p_idx], ridge_alpha=2.5)
        z_x = (x - bundle.bg_mean) / np.maximum(bundle.feature_stds, 1e-6)
        dir_b = coef_b * z_x
        denom_b = float(np.sum(np.abs(dir_b)))
        lime_b = dir_b / denom_b if denom_b > 1e-8 else (coef_b / max(float(np.sum(np.abs(coef_b))), 1e-12))

        return _blend_hybrid_scores(
            shap_phi=phi_b,
            robust_lime_attr=lime_b,
            causal_effects=causal_b,
            causal_mask=causal_mask,
            is_spurious_proxy=is_spurious_proxy,
            alpha=alpha_shap,
            beta=beta_lime,
            gamma=gamma_causal,
        )

    boot_res = compute_bootstrap_uncertainty(
        n_features=m,
        n_background=k_bg,
        sample_attribution_fn=_bootstrap_draw,
        rng=np.random.default_rng(77),
        n_bootstrap=bootstrap_runs,
        prediction_prob=pred_prob,
        calibration_scores=bundle.calibration_scores,
    )
    ci_low = np.minimum(boot_res["ci_low"], hybrid_scores)
    ci_high = np.maximum(boot_res["ci_high"], hybrid_scores)
    std_err = boot_res["std_err"]

    # 5. Noise Stability & Adversarial Robustness Evaluation
    eval_counter = [0]

    def _explain_all(x_pt: np.ndarray) -> dict[str, np.ndarray]:
        eval_counter[0] += 1
        seed_val = 5000 + eval_counter[0]
        s_pt = compute_exact_shap(bundle.predict_proba_pos, x_pt, bundle.X_background[:16])["phi"]
        l_pt = compute_lime_attribution(
            bundle.predict_proba_pos,
            x_pt,
            bundle.feature_stds,
            rng=np.random.default_rng(seed_val),
            n_samples=120,
            kernel_width=0.42 * np.sqrt(m),
            ridge_alpha=0.12,
            baseline=bundle.bg_mean,
        )["attribution"]
        rl_pt = compute_robust_lime(
            bundle.predict_proba_pos,
            x_pt,
            bundle.feature_stds,
            rng=np.random.default_rng(seed_val),
            n_samples=160,
            kernel_width=0.95 * np.sqrt(m),
            ridge_alpha=2.5,
            baseline=bundle.bg_mean,
        )["attribution"]
        ce_pt, _ = compute_interventional_effects(
            x=x_pt,
            predict_fn=bundle.predict_proba_pos,
            background=bundle.X_background[:16],
            causal_mask=causal_mask,
        )
        h_pt = _blend_hybrid_scores(
            shap_phi=s_pt,
            robust_lime_attr=rl_pt,
            causal_effects=ce_pt,
            causal_mask=causal_mask,
            is_spurious_proxy=is_spurious_proxy,
            alpha=alpha_shap,
            beta=beta_lime,
            gamma=gamma_causal,
        )
        return {
            "standalone_lime": l_pt,
            "standalone_shap": s_pt,
            "proposed_hybrid": h_pt,
        }

    base_bundle_exp = {
        "standalone_lime": lime_attr,
        "standalone_shap": shap_phi,
        "proposed_hybrid": hybrid_scores,
    }

    stability_metrics = measure_noise_stability(
        explain_fn=_explain_all,
        x=x,
        rng=np.random.default_rng(1234),
        sigma=noise_sigma,
        n_draws=10,
        feature_stds=bundle.feature_stds,
        base_explanations=base_bundle_exp,
    )

    def _fast_lime_probe(pt: np.ndarray) -> np.ndarray:
        eval_counter[0] += 1
        return compute_lime_attribution(
            bundle.predict_proba_pos,
            pt,
            bundle.feature_stds,
            rng=np.random.default_rng(9000 + eval_counter[0]),
            n_samples=120,
            kernel_width=0.42 * np.sqrt(m),
            ridge_alpha=0.12,
            baseline=bundle.bg_mean,
        )["attribution"]

    adversarial_robustness = evaluate_adversarial_robustness(
        predict_fn=bundle.predict_proba_pos,
        explain_fn=_explain_all,
        x=x,
        eps=adversarial_eps,
        feature_stds=bundle.feature_stds,
        bg_mean=bundle.bg_mean,
        rng=np.random.default_rng(5678),
        fast_probe_fn=_fast_lime_probe,
        base_explanations=base_bundle_exp,
    )

    feature_rows: list[dict[str, Any]] = []
    for j, name in enumerate(bundle.feature_names):
        feature_rows.append(
            {
                "name": str(name),
                "value": round(float(x[j]), 6),
                "shap_score": round(float(shap_phi[j]), 6),
                "lime_score": round(float(lime_attr[j]), 6),
                "hybrid_score": round(float(hybrid_scores[j]), 6),
                "causal_effect": round(float(causal_effects[j]), 6),
                "is_causal_driver": bool(is_causal_driver[j]),
                "is_spurious_proxy": bool(is_spurious_proxy[j]),
                "ci_low": round(float(ci_low[j]), 6),
                "ci_high": round(float(ci_high[j]), 6),
                "std_err": round(float(std_err[j]), 6),
            }
        )

    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    return {
        "dataset_id": bundle.dataset_id,
        "model_name": bundle.model_name,
        "prediction_label": str(pred_label),
        "prediction_prob": round(float(pred_prob), 6),
        "base_value": round(float(shap_res["base_value"]), 6),
        "conformal_uncertainty": round(float(boot_res["conformal_uncertainty"]), 4),
        "reliability_tier": str(boot_res["reliability_tier"]),
        "adaptive_weights": {
            "alpha_shap": float(alpha_shap),
            "beta_lime": float(beta_lime),
            "gamma_causal": float(gamma_causal),
            "local_r2": round(float(lime_res["r2"]), 4),
            "adaptation_reason": adaptation_reason,
        },
        "features": feature_rows,
        "causal_graph": causal_res["causal_graph"],
        "stability_metrics": stability_metrics,
        "adversarial_robustness": adversarial_robustness,
        "latency_ms": float(latency_ms),
    }
