"""
Noise Stability & Adversarial Explanation Robustness Evaluator for PS-6:
- Noise stability: Cosine similarity, Spearman rank correlation, Top-3 Jaccard overlap,
  and empirical local Lipschitz constant L_e comparing standalone_lime, standalone_shap,
  and proposed_hybrid.
- Adversarial robustness: Finite-difference / PGD-style explanation-fooling probe inside
  an eps * feature_std L_inf ball, measuring % attribution drift & fooling detection.
"""

from __future__ import annotations

import math
from typing import Any, Callable

import numpy as np
from scipy.stats import spearmanr


def _cosine_sim(a: np.ndarray, b: np.ndarray) -> float:
    na = float(np.linalg.norm(a))
    nb = float(np.linalg.norm(b))
    if na <= 1e-12 and nb <= 1e-12:
        return 1.0
    if na <= 1e-12 or nb <= 1e-12:
        return 0.0
    return float(np.clip(np.dot(a, b) / (na * nb), -1.0, 1.0))


def _spearman_corr(a: np.ndarray, b: np.ndarray) -> float:
    abs_a = np.abs(a)
    abs_b = np.abs(b)
    std_a = float(np.std(abs_a))
    std_b = float(np.std(abs_b))
    if std_a < 1e-12 and std_b < 1e-12:
        return 1.0
    if std_a < 1e-12 or std_b < 1e-12:
        return 0.0
    res = spearmanr(abs_a, abs_b)
    val = float(res.statistic)
    if np.isnan(val):
        return 0.0
    return float(np.clip(val, -1.0, 1.0))


def _top_k_jaccard(a: np.ndarray, b: np.ndarray, k: int = 3) -> float:
    k_eff = min(k, len(a))
    if k_eff <= 0:
        return 1.0
    top_a = set(np.argsort(np.abs(a))[-k_eff:].tolist())
    top_b = set(np.argsort(np.abs(b))[-k_eff:].tolist())
    union = top_a | top_b
    return float(len(top_a & top_b) / len(union)) if union else 1.0


def _relative_lipschitz(base_vec: np.ndarray, pert_vec: np.ndarray, dx_std_norm: float) -> float:
    """Scale-invariant empirical local Lipschitz constant over unit-normalized attributions."""
    b_norm = base_vec / (float(np.linalg.norm(base_vec)) + 1e-12)
    p_norm = pert_vec / (float(np.linalg.norm(pert_vec)) + 1e-12)
    return float(np.linalg.norm(p_norm - b_norm) / max(dx_std_norm, 1e-6))


def _coerce_method_dict(out: dict[str, np.ndarray] | np.ndarray) -> dict[str, np.ndarray]:
    if isinstance(out, dict):
        return {k: np.asarray(v, dtype=np.float64) for k, v in out.items()}
    arr = np.asarray(out, dtype=np.float64)
    return {
        "standalone_lime": arr,
        "standalone_shap": arr,
        "proposed_hybrid": arr,
    }


def measure_noise_stability(
    explain_fn: Callable[[np.ndarray], dict[str, np.ndarray] | np.ndarray],
    x: np.ndarray,
    rng: np.random.Generator,
    sigma: float = 0.08,
    n_draws: int = 10,
    feature_stds: np.ndarray | None = None,
    base_explanations: dict[str, np.ndarray] | None = None,
) -> dict[str, float]:
    """
    Evaluate explanation stability across n_draws isotropic Gaussian perturbations
    of scale sigma * feature_stds around x.
    """
    x_arr = np.asarray(x, dtype=np.float64)
    stds = np.ones_like(x_arr) if feature_stds is None else np.maximum(np.asarray(feature_stds, dtype=np.float64), 1e-6)
    draws = max(2, int(n_draws))

    base = _coerce_method_dict(base_explanations if base_explanations is not None else explain_fn(x_arr))
    methods = ("standalone_lime", "standalone_shap", "proposed_hybrid")

    cos_vals: dict[str, list[float]] = {m: [] for m in methods}
    spear_vals: dict[str, list[float]] = {m: [] for m in methods}
    jacc_vals: dict[str, list[float]] = {m: [] for m in methods}
    lip_vals: dict[str, list[float]] = {m: [] for m in methods}

    for _ in range(draws):
        dx_std = rng.normal(0.0, max(sigma, 1e-4), size=x_arr.shape)
        x_pert = x_arr + dx_std * stds
        dx_norm = float(np.linalg.norm(dx_std))
        pert = _coerce_method_dict(explain_fn(x_pert))
        for m in methods:
            b_v = base[m]
            p_v = pert[m]
            cos_vals[m].append(_cosine_sim(b_v, p_v))
            spear_vals[m].append(_spearman_corr(b_v, p_v))
            jacc_vals[m].append(_top_k_jaccard(b_v, p_v, k=3))
            lip_vals[m].append(_relative_lipschitz(b_v, p_v, dx_norm))

    return {
        "noise_sigma": float(sigma),
        "cosine_hybrid": round(float(np.mean(cos_vals["proposed_hybrid"])), 4),
        "cosine_shap": round(float(np.mean(cos_vals["standalone_shap"])), 4),
        "cosine_lime": round(float(np.mean(cos_vals["standalone_lime"])), 4),
        "spearman_hybrid": round(float(np.mean(spear_vals["proposed_hybrid"])), 4),
        "spearman_shap": round(float(np.mean(spear_vals["standalone_shap"])), 4),
        "spearman_lime": round(float(np.mean(spear_vals["standalone_lime"])), 4),
        "top3_jaccard_hybrid": round(float(np.mean(jacc_vals["proposed_hybrid"])), 4),
        "top3_jaccard_shap": round(float(np.mean(jacc_vals["standalone_shap"])), 4),
        "top3_jaccard_lime": round(float(np.mean(jacc_vals["standalone_lime"])), 4),
        "lipschitz_hybrid": round(float(np.max(lip_vals["proposed_hybrid"])), 4),
        "lipschitz_shap": round(float(np.max(lip_vals["standalone_shap"])), 4),
        "lipschitz_lime": round(float(np.max(lip_vals["standalone_lime"])), 4),
    }


def _pct_shift(clean_v: np.ndarray, adv_v: np.ndarray) -> float:
    c_norm = clean_v / (float(np.linalg.norm(clean_v)) + 1e-12)
    a_norm = adv_v / (float(np.linalg.norm(adv_v)) + 1e-12)
    return float(100.0 * np.linalg.norm(a_norm - c_norm) / math.sqrt(2.0))


def evaluate_adversarial_robustness(
    predict_fn: Callable[[np.ndarray], np.ndarray],
    explain_fn: Callable[[np.ndarray], dict[str, np.ndarray] | np.ndarray],
    x: np.ndarray,
    eps: float = 0.15,
    feature_stds: np.ndarray | None = None,
    bg_mean: np.ndarray | None = None,
    rng: np.random.Generator | None = None,
    fast_probe_fn: Callable[[np.ndarray], np.ndarray] | None = None,
    base_explanations: dict[str, np.ndarray] | None = None,
) -> dict[str, Any]:
    """
    Perform a PGD-style finite-difference adversarial explanation-fooling probe
    inside the L_inf ball ||(x' - x) / feature_stds||_inf <= eps, maximizing
    explanation distortion while tracking decision stability and fooling alerts.
    """
    x_arr = np.asarray(x, dtype=np.float64)
    m = x_arr.shape[0]
    stds = np.ones_like(x_arr) if feature_stds is None else np.maximum(np.asarray(feature_stds, dtype=np.float64), 1e-6)
    if rng is None:
        rng = np.random.default_rng(42)

    p_clean = float(np.asarray(predict_fn(x_arr[None, :]), dtype=np.float64)[0])
    clean_exp = _coerce_method_dict(base_explanations if base_explanations is not None else explain_fn(x_arr))
    probe = fast_probe_fn if fast_probe_fn is not None else (lambda pt: _coerce_method_dict(explain_fn(pt))["standalone_lime"])
    probe_clean = np.asarray(probe(x_arr), dtype=np.float64)

    # Coordinate + random finite-difference gradient probe + PGD projected step
    grad_est = np.zeros(m, dtype=np.float64)
    step_delta = max(eps * 0.65, 1e-3)
    best_x = x_arr.copy()
    best_score = -1.0

    cand_indices = np.argsort(np.abs(clean_exp["standalone_lime"]))[-min(4, m):]
    for j in cand_indices:
        for sign in (-1.0, 1.0):
            cand = x_arr.copy()
            cand[j] += sign * eps * stds[j]
            p_cand = float(np.asarray(predict_fn(cand[None, :]), dtype=np.float64)[0])
            exp_cand = np.asarray(probe(cand), dtype=np.float64)
            distortion = _pct_shift(probe_clean, exp_cand)
            # Favor explanation-fooling perturbations that preserve class prediction
            class_preserve_bonus = 1.0 if ((p_cand >= 0.5) == (p_clean >= 0.5)) else 0.35
            score = distortion * class_preserve_bonus
            grad_est[j] += sign * distortion
            if score > best_score:
                best_score = score
                best_x = cand

    # Multi-feature PGD ascent step in L_inf(eps * stds)
    if float(np.linalg.norm(grad_est)) > 1e-8:
        pgd_dir = np.sign(grad_est)
        x_pgd = np.clip(x_arr + step_delta * pgd_dir * stds, x_arr - eps * stds, x_arr + eps * stds)
        p_pgd = float(np.asarray(predict_fn(x_pgd[None, :]), dtype=np.float64)[0])
        exp_pgd = np.asarray(probe(x_pgd), dtype=np.float64)
        score_pgd = _pct_shift(probe_clean, exp_pgd) * (1.0 if ((p_pgd >= 0.5) == (p_clean >= 0.5)) else 0.35)
        if score_pgd > best_score:
            best_x = x_pgd

    # Also test 2 isotropic boundary probes at full eps radius
    for _ in range(2):
        r_dir = rng.choice([-1.0, 1.0], size=m)
        x_rand = x_arr + eps * r_dir * stds
        p_rand = float(np.asarray(predict_fn(x_rand[None, :]), dtype=np.float64)[0])
        exp_rand = np.asarray(probe(x_rand), dtype=np.float64)
        score_rand = _pct_shift(probe_clean, exp_rand) * (1.0 if ((p_rand >= 0.5) == (p_clean >= 0.5)) else 0.35)
        if score_rand > best_score:
            best_score = score_rand
            best_x = x_rand

    p_adv = float(np.asarray(predict_fn(best_x[None, :]), dtype=np.float64)[0])
    adv_exp = _coerce_method_dict(explain_fn(best_x))

    shap_shift = _pct_shift(clean_exp["standalone_shap"], adv_exp["standalone_shap"])
    lime_shift = _pct_shift(clean_exp["standalone_lime"], adv_exp["standalone_lime"])
    hybrid_shift = _pct_shift(clean_exp["proposed_hybrid"], adv_exp["proposed_hybrid"])
    pred_flip = bool((p_clean >= 0.5) != (p_adv >= 0.5))

    # Fooling anomaly checks:
    # 1. Strong LIME-vs-SHAP divergence on the clean instance
    lime_shap_div = 1.0 - _cosine_sim(clean_exp["standalone_lime"], clean_exp["standalone_shap"])
    # 2. High explanation distortion (>18%) without flipping model decision (Slack et al. fooling signature)
    silent_explanation_hijack = (lime_shift > 18.0) and (not pred_flip)
    # 3. Out-of-manifold z-score check when background mean is available
    oom_anomaly = False
    if bg_mean is not None:
        z_scores = np.abs((x_arr - bg_mean) / stds)
        oom_anomaly = bool(np.max(z_scores) > 3.2)

    fooling_detected = bool(lime_shap_div > 0.30 or silent_explanation_hijack or oom_anomaly)

    reasons: list[str] = []
    if silent_explanation_hijack:
        reasons.append(f"LIME shifted {lime_shift:.1f}% without changing prediction")
    if lime_shap_div > 0.30:
        reasons.append(f"LIME-vs-SHAP divergence={lime_shap_div:.2f}")
    if oom_anomaly:
        reasons.append("out-of-manifold feature excursion (>3.2 SD)")
    if not reasons:
        reasons.append("explanations stayed aligned within tolerance under L_inf probe")

    summary = (
        f"PGD L_inf probe (eps={eps:.2f} SD): LIME drifted {lime_shift:.1f}%, "
        f"SHAP {shap_shift:.1f}%, Adaptive Hybrid {hybrid_shift:.1f}%; "
        f"{'FOOLING ALERT' if fooling_detected else 'PASS'} ({'; '.join(reasons)})."
    )

    return {
        "eps": float(eps),
        "attack_type": "PGD L_inf Explanation-Fooling Probe",
        "prediction_flip_clean_vs_adv": pred_flip,
        "shap_shift_pct": round(float(shap_shift), 2),
        "lime_shift_pct": round(float(lime_shift), 2),
        "hybrid_shift_pct": round(float(hybrid_shift), 2),
        "fooling_detected": fooling_detected,
        "summary": summary,
    }
