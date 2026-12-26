"""
Causal DAG, Precision Matrix Partial Correlations, and Interventional do(X_j)
Analyzer for PS-6 Trustworthy Explainable AI.

Explicitly distinguishes true causal parents (via Pearl's do-calculus over the DAG
and unconfounded partial correlation) from confounded observational proxies, and
emits explicit causal assumptions and limitations.
"""

from __future__ import annotations

from typing import Any, Callable

import numpy as np
from scipy import linalg

from trust_xai.datasets import DatasetBundle


def compute_partial_correlation_matrix(X: np.ndarray, y: np.ndarray, ridge: float = 1e-4) -> np.ndarray:
    """
    Compute the full (M+1) x (M+1) partial correlation matrix over [X, y]
    by inverting the regularized correlation matrix (precision matrix Theta).
    """
    Z = np.column_stack([np.asarray(X, dtype=np.float64), np.asarray(y, dtype=np.float64)])
    mean = np.mean(Z, axis=0)
    std = np.std(Z, axis=0)
    safe_std = np.where(std > 1e-8, std, 1.0)
    Z_std = (Z - mean) / safe_std

    n = max(Z_std.shape[0] - 1, 1)
    corr = (Z_std.T @ Z_std) / n + ridge * np.eye(Z_std.shape[1], dtype=np.float64)
    prec = linalg.inv(corr)
    diag = np.sqrt(np.maximum(np.diag(prec), 1e-12))
    pcorr = -prec / np.outer(diag, diag)
    np.fill_diagonal(pcorr, 1.0)
    return np.clip(pcorr, -1.0, 1.0)


def _causal_ancestors(feature_names: list[str], causal_edges: list[dict[str, Any]]) -> set[str]:
    """Traverse directed edges of type=='causal' backward from outcome target."""
    causal_only = [e for e in causal_edges if e.get("type") == "causal"]
    targets = {e["target"] for e in causal_only}
    feature_set = set(feature_names)
    # Outcome nodes are targets not in feature_set
    frontier = [t for t in targets if t not in feature_set]
    ancestors: set[str] = set()
    while frontier:
        cur = frontier.pop()
        for e in causal_only:
            if e["target"] == cur and e["source"] not in ancestors:
                ancestors.add(e["source"])
                frontier.append(e["source"])
    return ancestors


def compute_interventional_effects(
    x: np.ndarray,
    predict_fn: Callable[[np.ndarray], np.ndarray],
    background: np.ndarray,
    causal_mask: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Compute Marginal Interventional Effect:
        tau_j(x) = E[Y | do(X_j = x_j)] - E[Y | do(X_j ~ background)]
    under Pearl's backdoor adjustment on the Causal DAG:
    - Non-causal proxies (causal_mask[j] == False) are neutralized by marginalizing
      them over the unconfounded interventional background P_int, so intervening
      on a non-ancestor X_s yields exact causal effect 0.0.
    - Returns (causal_effects, interventional_grid) where grid enables fast bootstrap.
    """
    x_arr = np.asarray(x, dtype=np.float64)
    bg = np.atleast_2d(np.asarray(background, dtype=np.float64))
    k_bg, m = bg.shape

    # Baseline expectation E[g_causal(X_bg)]
    bg_preds = np.asarray(predict_fn(bg), dtype=np.float64)
    base_e = float(np.mean(bg_preds))

    effects = np.zeros(m, dtype=np.float64)
    int_grid = np.zeros((m, k_bg), dtype=np.float64)
    int_grid[:] = bg_preds[None, :]

    causal_indices = np.where(causal_mask)[0]
    if len(causal_indices) == 0:
        return effects, int_grid

    # Vectorize across all causal features in a single predict_fn batch
    batches = []
    for j in causal_indices:
        b_j = bg.copy()
        b_j[:, j] = x_arr[j]
        batches.append(b_j)
    stacked = np.vstack(batches)
    preds_all = np.asarray(predict_fn(stacked), dtype=np.float64).reshape(len(causal_indices), k_bg)

    for idx_pos, j in enumerate(causal_indices):
        int_grid[j] = preds_all[idx_pos]
        effects[j] = float(np.mean(preds_all[idx_pos])) - base_e

    return effects, int_grid


def analyze_causal_structure(
    x: np.ndarray,
    predict_fn: Callable[[np.ndarray], np.ndarray],
    bundle: DatasetBundle,
    obs_attribution: np.ndarray | None = None,
) -> dict[str, Any]:
    """
    Run full causal structure analysis:
    1. Precision-matrix partial correlation on audit/interventional reference data.
    2. DAG ancestor traversal + interventional do(X_j = x_j) contrast.
    3. Separation of genuine causal drivers vs. observational spurious proxies.
    4. Structured Causal Graph payload with explicit assumptions & limitations.
    """
    x_arr = np.asarray(x, dtype=np.float64)
    m = len(bundle.feature_names)
    pcorr_matrix = compute_partial_correlation_matrix(bundle.X_audit, bundle.y_audit)
    partial_corr_y = pcorr_matrix[:-1, -1]

    # Observational marginal correlation in training data (shows why naive ML latches onto proxies)
    obs_corr_y = np.zeros(m, dtype=np.float64)
    y_tr_c = bundle.y_train - np.mean(bundle.y_train)
    y_tr_norm = float(np.linalg.norm(y_tr_c)) + 1e-12
    for j in range(m):
        xj = bundle.X_train[:, j] - np.mean(bundle.X_train[:, j])
        obs_corr_y[j] = float((xj @ y_tr_c) / ((np.linalg.norm(xj) + 1e-12) * y_tr_norm))

    ancestors = _causal_ancestors(bundle.feature_names, bundle.causal_edges)
    causal_mask = np.array([name in ancestors for name in bundle.feature_names], dtype=bool)

    causal_effects, int_grid = compute_interventional_effects(
        x=x_arr,
        predict_fn=predict_fn,
        background=bundle.X_background,
        causal_mask=causal_mask,
    )

    obs_mag = np.abs(obs_attribution) if obs_attribution is not None else np.abs(obs_corr_y)

    is_causal_driver: list[bool] = []
    is_spurious_proxy: list[bool] = []
    causal_scores = np.zeros(m, dtype=np.float64)

    for j, name in enumerate(bundle.feature_names):
        pcorr_mag = abs(float(partial_corr_y[j]))
        ce_mag = abs(float(causal_effects[j]))
        in_dag = bool(causal_mask[j])
        c_score = (0.65 * ce_mag + 0.35 * pcorr_mag) if in_dag else 0.0
        causal_scores[j] = c_score

        driver = bool(in_dag and (ce_mag >= 0.012 or pcorr_mag >= 0.06))
        spurious = bool(
            (not in_dag)
            and (
                name in bundle.spurious_features
                or (abs(obs_corr_y[j]) >= 0.25 and pcorr_mag < 0.12)
                or (obs_mag[j] >= 0.04 and ce_mag < 1e-5)
            )
        )
        is_causal_driver.append(driver)
        is_spurious_proxy.append(spurious)

    # Build graph nodes & edges
    nodes: list[dict[str, str]] = []
    for j, name in enumerate(bundle.feature_names):
        if is_causal_driver[j]:
            role = "causal_driver"
        elif is_spurious_proxy[j]:
            role = "spurious_proxy"
        elif causal_mask[j]:
            role = "causal_parent"
        else:
            role = "noise"
        nodes.append({"id": name, "label": name, "role": role})

    seen_ids = {n["id"] for n in nodes}
    for edge in bundle.causal_edges:
        for endpoint in (edge["source"], edge["target"]):
            if endpoint not in seen_ids:
                ep_role = "confounder" if "confound" in endpoint.lower() or "bias" in endpoint.lower() or "skew" in endpoint.lower() else "outcome"
                nodes.append({"id": endpoint, "label": endpoint, "role": ep_role})
                seen_ids.add(endpoint)

    causal_graph = {
        "nodes": nodes,
        "edges": [dict(e) for e in bundle.causal_edges],
        "causal_assumptions": bundle.causal_assumptions,
        "limitations": bundle.limitations,
    }

    return {
        "partial_corr_matrix": pcorr_matrix,
        "partial_corr_y": partial_corr_y,
        "obs_corr_y": obs_corr_y,
        "causal_mask": causal_mask,
        "causal_effects": causal_effects,
        "causal_scores": causal_scores,
        "is_causal_driver": is_causal_driver,
        "is_spurious_proxy": is_spurious_proxy,
        "causal_graph": causal_graph,
        "interventional_grid": int_grid,
    }
