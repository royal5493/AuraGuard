"""
Pure NumPy/SciPy/scikit-learn explainers & uncertainty estimators for PS-6:
- Exact Coalitional SHAP (2^M subsets for M <= 9; antithetic paired Kernel SHAP for M > 9)
- Weighted Ridge Local LIME (Gaussian perturbations + exponential RBF kernel)
- Robust Huber-like IRLS Ridge LIME
- Bootstrap Attribution CI (90% CI + std_err) & Split-Conformal + Entropy Uncertainty
"""

from __future__ import annotations

import math
from typing import Any, Callable

import numpy as np


def _evaluate_coalition_grid(
    predict_fn: Callable[[np.ndarray], np.ndarray],
    x: np.ndarray,
    background: np.ndarray,
    masks: np.ndarray,
) -> np.ndarray:
    """Evaluate predict_fn across all (S, K) masked coalition-background combinations."""
    s_count, m = masks.shape
    k_bg = background.shape[0]
    grid = np.broadcast_to(background[None, :, :], (s_count, k_bg, m)).copy()
    x_broad = np.broadcast_to(x[None, None, :], (s_count, k_bg, m))
    mask_broad = np.broadcast_to(masks[:, None, :], (s_count, k_bg, m))
    grid[mask_broad] = x_broad[mask_broad]
    preds = np.asarray(predict_fn(grid.reshape(s_count * k_bg, m)), dtype=np.float64)
    return preds.reshape(s_count, k_bg)


def shapley_from_coalition_values(v: np.ndarray, m: int) -> np.ndarray:
    """Exact combinatorial Shapley attribution from 2^M bitmask-indexed coalition values."""
    phi = np.zeros(m, dtype=np.float64)
    fact_m = math.factorial(m)
    weights = np.array([math.factorial(k) * math.factorial(m - k - 1) / fact_m for k in range(m)], dtype=np.float64)

    all_s = np.arange(1 << m, dtype=np.int64)
    popcounts = np.zeros(1 << m, dtype=np.int64)
    for bit in range(m):
        popcounts += (all_s >> bit) & 1

    for j in range(m):
        bit_j = 1 << j
        s_without = all_s[(all_s & bit_j) == 0]
        s_with = s_without | bit_j
        w = weights[popcounts[s_without]]
        phi[j] = float(np.sum(w * (v[s_with] - v[s_without])))
    return phi


def _compute_antithetic_kernel_shap(
    predict_fn: Callable[[np.ndarray], np.ndarray],
    x: np.ndarray,
    background: np.ndarray,
    rng: np.random.Generator,
    n_samples: int = 256,
) -> dict[str, Any]:
    """Antithetic paired Kernel SHAP with constrained WLS preserving exact efficiency sum(phi)+v0=f(x)."""
    m = len(x)
    half = max(m + 2, n_samples // 2)
    masks_half = np.zeros((half, m), dtype=bool)
    sizes = rng.integers(1, m, size=half)
    for i, s_size in enumerate(sizes):
        chosen = rng.choice(m, size=int(s_size), replace=False)
        masks_half[i, chosen] = True

    masks = np.vstack([masks_half, ~masks_half])
    all_masks = np.vstack([np.zeros((1, m), dtype=bool), np.ones((1, m), dtype=bool), masks])
    pred_grid = _evaluate_coalition_grid(predict_fn, x, background, all_masks)
    v_all = np.mean(pred_grid, axis=1)

    base_value = float(v_all[0])
    pred_x = float(v_all[1])
    v_sub = v_all[2:]

    k_sizes = np.sum(masks, axis=1)
    comb_vals = np.array([math.comb(m, int(k)) for k in k_sizes], dtype=np.float64)
    shapley_w = (m - 1.0) / np.maximum(comb_vals * k_sizes * (m - k_sizes), 1e-12)

    # Constrained WLS enforcing sum(phi) == pred_x - base_value via feature elimination
    target = v_sub - base_value
    z = masks.astype(np.float64)
    diff = pred_x - base_value

    z_last = z[:, -1:]
    z_reduced = z[:, :-1] - z_last
    y_reduced = target - diff * z_last[:, 0]

    sw = np.sqrt(shapley_w)[:, None]
    zw = z_reduced * sw
    yw = y_reduced * np.sqrt(shapley_w)
    ridge = 1e-8 * np.eye(m - 1, dtype=np.float64)
    phi_reduced = np.linalg.solve(zw.T @ zw + ridge, zw.T @ yw)
    phi_last = diff - float(np.sum(phi_reduced))
    phi = np.append(phi_reduced, phi_last)

    return {
        "phi": phi,
        "base_value": base_value,
        "prediction": pred_x,
        "method": "antithetic_kernel_shap",
        "coalition_grid": pred_grid,
    }


def compute_exact_shap(
    predict_fn: Callable[[np.ndarray], np.ndarray],
    x: np.ndarray,
    background: np.ndarray,
    rng: np.random.Generator | None = None,
    n_samples: int = 256,
) -> dict[str, Any]:
    """
    Compute Exact Coalitional Shapley values for M <= 9 across all 2^M coalitions,
    falling back to antithetic paired Kernel SHAP for M > 9.
    Guarantees the Shapley efficiency property: sum(phi) + base_value == f(x).
    """
    x_arr = np.asarray(x, dtype=np.float64)
    bg_arr = np.atleast_2d(np.asarray(background, dtype=np.float64))
    m = x_arr.shape[0]
    if rng is None:
        rng = np.random.default_rng(42)

    if m > 9:
        return _compute_antithetic_kernel_shap(predict_fn, x_arr, bg_arr, rng=rng, n_samples=n_samples)

    n_subsets = 1 << m
    ints = np.arange(n_subsets, dtype=np.int64)[:, None]
    bits = np.arange(m, dtype=np.int64)[None, :]
    masks = ((ints >> bits) & 1).astype(bool)

    pred_grid = _evaluate_coalition_grid(predict_fn, x_arr, bg_arr, masks)
    v = np.mean(pred_grid, axis=1)
    phi = shapley_from_coalition_values(v, m)
    return {
        "phi": phi,
        "base_value": float(v[0]),
        "prediction": float(v[-1]),
        "method": "exact_shap",
        "coalition_grid": pred_grid,
    }


def _weighted_ridge_fit(
    U: np.ndarray,
    y: np.ndarray,
    weights: np.ndarray,
    ridge_alpha: float,
) -> tuple[np.ndarray, float, float]:
    """Solve weighted Ridge regression and return (coef, intercept, weighted_r2)."""
    w = np.maximum(weights, 1e-12)
    w_norm = w / np.sum(w)

    u_mean = np.sum(w_norm[:, None] * U, axis=0)
    y_mean = float(np.sum(w_norm * y))

    u_c = U - u_mean
    y_c = y - y_mean
    sw = np.sqrt(w)[:, None]
    u_w = u_c * sw
    y_w = y_c * np.sqrt(w)

    m = U.shape[1]
    gram = u_w.T @ u_w + ridge_alpha * np.eye(m, dtype=np.float64)
    coef = np.linalg.solve(gram, u_w.T @ y_w)
    intercept = y_mean - float(u_mean @ coef)

    preds = intercept + U @ coef
    ss_res = float(np.sum(w * (y - preds) ** 2))
    ss_tot = float(np.sum(w * (y - y_mean) ** 2))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 1e-12 else 1.0
    r2 = float(np.clip(r2, 0.0, 1.0))
    return coef, intercept, r2


def _format_lime_attribution(
    coef: np.ndarray,
    x: np.ndarray,
    feature_stds: np.ndarray,
    baseline: np.ndarray | None,
) -> np.ndarray:
    """Convert Ridge slopes into L1-normalized attribution (baseline-aligned when baseline is given)."""
    if baseline is not None:
        z_x = (x - baseline) / np.maximum(feature_stds, 1e-6)
        directional = coef * z_x
        if float(np.sum(np.abs(directional))) > 1e-8:
            return directional / float(np.sum(np.abs(directional)))
    denom = float(np.sum(np.abs(coef)))
    if denom <= 1e-12:
        return np.zeros_like(coef)
    return coef / denom


def compute_lime_attribution(
    predict_fn: Callable[[np.ndarray], np.ndarray],
    x: np.ndarray,
    feature_stds: np.ndarray,
    rng: np.random.Generator | None = None,
    n_samples: int = 240,
    kernel_width: float | None = None,
    ridge_alpha: float = 0.25,
    perturbation_scale: float = 0.30,
    baseline: np.ndarray | None = None,
) -> dict[str, Any]:
    """
    Weighted Ridge Local LIME using Gaussian neighborhood perturbations,
    exponential RBF kernel, and standardized Ridge regression.
    """
    x_arr = np.asarray(x, dtype=np.float64)
    stds = np.maximum(np.asarray(feature_stds, dtype=np.float64), 1e-6)
    m = x_arr.shape[0]
    if rng is None:
        rng = np.random.default_rng(42)
    if kernel_width is None:
        kernel_width = 0.65 * math.sqrt(m)

    U = rng.normal(0.0, perturbation_scale, size=(n_samples, m))
    U[0] = 0.0
    X_pert = x_arr[None, :] + U * stds[None, :]
    y_pert = np.asarray(predict_fn(X_pert), dtype=np.float64)

    dists = np.linalg.norm(U, axis=1)
    rbf_weights = np.exp(-(dists ** 2) / max(kernel_width ** 2, 1e-8))
    coef, intercept, r2 = _weighted_ridge_fit(U, y_pert, rbf_weights, ridge_alpha=ridge_alpha)
    attr = _format_lime_attribution(coef, x_arr, stds, baseline=baseline)

    return {
        "attribution": attr,
        "raw_coef": coef,
        "intercept": float(intercept),
        "r2": float(r2),
        "U": U,
        "y_pert": y_pert,
        "weights": rbf_weights,
    }


def compute_robust_lime(
    predict_fn: Callable[[np.ndarray], np.ndarray],
    x: np.ndarray,
    feature_stds: np.ndarray,
    rng: np.random.Generator | None = None,
    n_samples: int = 240,
    kernel_width: float | None = None,
    ridge_alpha: float = 2.5,
    perturbation_scale: float = 0.70,
    max_iter: int = 6,
    huber_k: float = 1.345,
    baseline: np.ndarray | None = None,
) -> dict[str, Any]:
    """
    Robust Huber-like Iterative Reweighted Ridge LIME (IRLS) dampening tree-boundary
    step outliers for stabilized local linear attribution.
    """
    x_arr = np.asarray(x, dtype=np.float64)
    stds = np.maximum(np.asarray(feature_stds, dtype=np.float64), 1e-6)
    m = x_arr.shape[0]
    if rng is None:
        rng = np.random.default_rng(42)
    if kernel_width is None:
        kernel_width = 0.95 * math.sqrt(m)

    U = rng.normal(0.0, perturbation_scale, size=(n_samples, m))
    U[0] = 0.0
    X_pert = x_arr[None, :] + U * stds[None, :]
    y_pert = np.asarray(predict_fn(X_pert), dtype=np.float64)

    dists = np.linalg.norm(U, axis=1)
    rbf_weights = np.exp(-(dists ** 2) / max(kernel_width ** 2, 1e-8))
    eff_weights = rbf_weights.copy()

    coef = np.zeros(m, dtype=np.float64)
    intercept = float(y_pert[0])
    for _ in range(max_iter):
        coef, intercept, _ = _weighted_ridge_fit(U, y_pert, eff_weights, ridge_alpha=ridge_alpha)
        resid = y_pert - (intercept + U @ coef)
        mad_scale = max(1.4826 * float(np.median(np.abs(resid))), 1e-3)
        thresh = huber_k * mad_scale
        abs_r = np.abs(resid)
        huber_psi = np.where(abs_r <= thresh, 1.0, thresh / np.maximum(abs_r, 1e-8))
        eff_weights = rbf_weights * huber_psi

    # Report weighted R2 under original RBF weights for faithful local comparison
    preds = intercept + U @ coef
    w_norm = rbf_weights / np.sum(rbf_weights)
    y_mean = float(np.sum(w_norm * y_pert))
    ss_res = float(np.sum(rbf_weights * (y_pert - preds) ** 2))
    ss_tot = float(np.sum(rbf_weights * (y_pert - y_mean) ** 2))
    r2 = float(np.clip(1.0 - ss_res / ss_tot if ss_tot > 1e-12 else 1.0, 0.0, 1.0))

    attr = _format_lime_attribution(coef, x_arr, stds, baseline=baseline)
    return {
        "attribution": attr,
        "raw_coef": coef,
        "intercept": float(intercept),
        "r2": r2,
        "U": U,
        "y_pert": y_pert,
        "weights": eff_weights,
    }


def compute_prediction_uncertainty(
    prediction_prob: float,
    calibration_scores: np.ndarray | None = None,
    alpha: float = 0.10,
) -> dict[str, Any]:
    """
    Compute split-conformal ambiguity + binary Shannon entropy uncertainty and
    reliability tier ("HIGH" | "MEDIUM" | "LOW").
    """
    p1 = float(np.clip(prediction_prob, 1e-6, 1.0 - 1e-6))
    p0 = 1.0 - p1
    entropy = -(p1 * math.log2(p1) + p0 * math.log2(p0))

    if calibration_scores is not None and len(calibration_scores) > 0:
        cal = np.asarray(calibration_scores, dtype=np.float64)
        n = len(cal)
        p_val_1 = (1.0 + float(np.sum(cal >= (1.0 - p1)))) / (n + 1.0)
        p_val_0 = (1.0 + float(np.sum(cal >= (1.0 - p0)))) / (n + 1.0)
        q_level = min(1.0, math.ceil((n + 1) * (1.0 - alpha)) / n)
        q_thresh = float(np.quantile(cal, q_level))
        in_set_1 = (1.0 - p1) <= q_thresh
        in_set_0 = (1.0 - p0) <= q_thresh
        set_size = int(in_set_1) + int(in_set_0)
        p_other = min(p_val_0, p_val_1)
        p_top = max(p_val_0, p_val_1, 1e-6)
        conformal_ambiguity = 0.55 * min(1.0, p_other / p_top) + 0.45 * (1.0 if set_size == 2 else 0.0)
        conformal_uncertainty = float(np.clip(0.55 * entropy + 0.45 * conformal_ambiguity, 0.0, 1.0))
    else:
        set_size = 2 if max(p1, p0) < 0.70 else 1
        conformal_uncertainty = float(np.clip(entropy, 0.0, 1.0))

    if conformal_uncertainty < 0.30:
        tier = "HIGH"
    elif conformal_uncertainty < 0.55:
        tier = "MEDIUM"
    else:
        tier = "LOW"

    return {
        "conformal_uncertainty": conformal_uncertainty,
        "entropy": float(entropy),
        "conformal_set_size": set_size,
        "reliability_tier": tier,
    }


def compute_bootstrap_uncertainty(
    n_features: int,
    n_background: int,
    sample_attribution_fn: Callable[[np.ndarray, np.random.Generator], np.ndarray],
    rng: np.random.Generator | None = None,
    n_bootstrap: int = 24,
    prediction_prob: float = 0.5,
    calibration_scores: np.ndarray | None = None,
) -> dict[str, Any]:
    """
    Non-parametric bootstrap attribution uncertainty (90% CI bounds & std_err)
    combined with split-conformal prediction uncertainty.
    """
    if rng is None:
        rng = np.random.default_rng(42)
    b_runs = max(4, int(n_bootstrap))
    samples = np.zeros((b_runs, n_features), dtype=np.float64)
    for b in range(b_runs):
        bg_idx = rng.integers(0, max(1, n_background), size=max(1, n_background))
        samples[b] = np.asarray(sample_attribution_fn(bg_idx, rng), dtype=np.float64)

    ci_low = np.percentile(samples, 5.0, axis=0)
    ci_high = np.percentile(samples, 95.0, axis=0)
    std_err = np.std(samples, axis=0, ddof=1)
    pred_unc = compute_prediction_uncertainty(prediction_prob, calibration_scores=calibration_scores)

    return {
        "ci_low": ci_low,
        "ci_high": ci_high,
        "std_err": std_err,
        "bootstrap_samples": samples,
        "conformal_uncertainty": pred_unc["conformal_uncertainty"],
        "reliability_tier": pred_unc["reliability_tier"],
        "conformal_set_size": pred_unc["conformal_set_size"],
    }
