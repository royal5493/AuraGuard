"""
Deterministic benchmark datasets, Structural Causal Models (SCMs), and cached
predictors for AuraGuard PS-6 Trustworthy Explainable AI.

Suites:
1. "causal_synthetic": 600-sample nonlinear logistic SCM with latent confounder C
   generating X0_true_risk and spurious proxy X3_confounder_proxy.
2. "breast_cancer": Top 7 standardized Wisconsin Breast Cancer clinical features
   plus 1 train-split confounded hospital_site_proxy (zero causal effect).
3. "auraguard_ecg": AuraGuard MIT-BIH 6 HRV/morphological features integrated
   with backend/inference.py pinned RandomForest concepts + synthetic
   sensor_clock_drift confounder.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable

import numpy as np
from scipy.signal import butter, filtfilt
from sklearn.datasets import load_breast_cancer
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_selection import mutual_info_classif
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.inference import (  # noqa: E402
    FEATURE_ORDER as ECG_FEATURE_ORDER,
    detect_r_peaks,
    extract_features as extract_ecg_features,
    load_pinned_rf_model,
    resolve_model_path,
)

ARRHYTHMIA_SYMBOLS = {"V", "A", "L", "R", "F", "E", "J", "S", "a", "j", "e", "!"}


@dataclass(frozen=True)
class DatasetBundle:
    """Self-contained deterministic dataset, model, background, and causal spec."""

    dataset_id: str
    name: str
    description: str
    model_name: str
    feature_names: list[str]
    label_names: tuple[str, str]
    model: Any
    predict_proba_pos: Callable[[np.ndarray], np.ndarray]
    X_train: np.ndarray
    y_train: np.ndarray
    X_audit: np.ndarray
    y_audit: np.ndarray
    X_eval: np.ndarray
    y_eval: np.ndarray
    X_background: np.ndarray
    bg_mean: np.ndarray
    feature_stds: np.ndarray
    calibration_scores: np.ndarray
    causal_features: list[str]
    spurious_features: list[str]
    noise_features: list[str]
    causal_edges: list[dict[str, Any]]
    sample_presets: list[dict[str, Any]]
    causal_assumptions: str
    limitations: str


def _sigmoid(z: np.ndarray) -> np.ndarray:
    z_clipped = np.clip(z, -30.0, 30.0)
    return 1.0 / (1.0 + np.exp(-z_clipped))


def _preprocess_ecg_clip(raw_samples: list[float], fs: int = 360) -> np.ndarray:
    sig = np.asarray(raw_samples, dtype=np.float64)
    if sig.size == 0:
        return sig
    sig = sig - np.mean(sig)
    nyq = 0.5 * fs
    b, a = butter(4, [0.5 / nyq, 40.0 / nyq], btype="band")
    if sig.size > 3 * max(len(a), len(b)):
        return filtfilt(b, a, sig)
    return sig


def _select_background(X: np.ndarray, y: np.ndarray, k: int = 24, seed: int = 42) -> np.ndarray:
    """Select stratified representative background points for fast exact SHAP & interventions."""
    rng = np.random.default_rng(seed)
    idx0 = np.where(y == 0)[0]
    idx1 = np.where(y == 1)[0]
    k0 = min(len(idx0), k // 2)
    k1 = min(len(idx1), k - k0)
    chosen0 = rng.choice(idx0, size=k0, replace=False) if k0 > 0 else np.array([], dtype=int)
    chosen1 = rng.choice(idx1, size=k1, replace=False) if k1 > 0 else np.array([], dtype=int)
    chosen = np.concatenate([chosen0, chosen1])
    return X[chosen].copy()


def _calibration_scores(predict_fn: Callable[[np.ndarray], np.ndarray], X_cal: np.ndarray, y_cal: np.ndarray) -> np.ndarray:
    probs = np.clip(predict_fn(X_cal), 1e-6, 1.0 - 1e-6)
    p_true = np.where(y_cal == 1, probs, 1.0 - probs)
    return 1.0 - p_true


def _make_preset_dict(sample_id: str, label: str, feature_names: list[str], vec: np.ndarray) -> dict[str, Any]:
    return {
        "sample_id": sample_id,
        "label": label,
        "features": {name: round(float(val), 6) for name, val in zip(feature_names, vec)},
    }


def _build_causal_synthetic() -> DatasetBundle:
    rng = np.random.default_rng(42)
    n = 600
    c_latent = rng.normal(0.0, 1.0, size=n)
    x0 = 0.85 * c_latent + 0.52 * rng.normal(0.0, 1.0, size=n)
    x1 = rng.normal(0.0, 1.0, size=n)
    x2 = rng.normal(0.0, 1.0, size=n)
    x3 = 0.94 * c_latent + 0.25 * rng.normal(0.0, 1.0, size=n)
    x4 = rng.normal(0.0, 1.0, size=n)
    x5 = rng.normal(0.0, 1.0, size=n)

    X = np.column_stack([x0, x1, x2, x3, x4, x5])
    logits = 1.9 * x0 + 1.45 * x1 - 1.25 * np.tanh(1.1 * x2) + 0.45 * x0 * x1
    y = rng.binomial(1, _sigmoid(logits)).astype(int)

    feature_names = [
        "X0_true_risk",
        "X1_dose_load",
        "X2_temporal_lag",
        "X3_confounder_proxy",
        "X4_noise_sensor",
        "X5_batch_drift",
    ]

    X_train, y_train = X[:420], y[:420]
    X_cal, y_cal = X[420:510], y[420:510]
    X_test, y_test = X[510:], y[510:]

    clf = RandomForestClassifier(
        n_estimators=55,
        max_depth=6,
        max_features=2,
        min_samples_leaf=3,
        random_state=42,
        n_jobs=1,
    )
    clf.fit(X_train, y_train)

    def predict_pos(arr: np.ndarray) -> np.ndarray:
        pts = np.atleast_2d(np.asarray(arr, dtype=np.float64))
        return clf.predict_proba(pts)[:, 1]

    # Presets crafted cleanly to illustrate causal vs confounded proxy behavior
    p_high = np.array([1.75, 1.35, -1.25, 2.25, 0.15, -0.20], dtype=np.float64)
    p_low = np.array([-1.55, -1.20, 1.25, -2.05, -0.10, 0.25], dtype=np.float64)
    p_border = np.array([0.42, -0.32, 0.18, 2.10, 0.45, -0.40], dtype=np.float64)

    presets = [
        _make_preset_dict("high_risk_confounded", "HIGH_RISK", feature_names, p_high),
        _make_preset_dict("low_risk_confounded", "LOW_RISK", feature_names, p_low),
        _make_preset_dict("borderline_proxy_trap", "BORDERLINE", feature_names, p_border),
    ]

    X_presets = np.vstack([p_high, p_low, p_border])
    y_presets = np.array([1, 0, int(predict_pos(p_border)[0] >= 0.5)], dtype=int)
    X_eval = np.vstack([X_presets, X_test])
    y_eval = np.concatenate([y_presets, y_test])

    X_bg = _select_background(X_train, y_train, k=20, seed=42)
    cal_scores = _calibration_scores(predict_pos, X_cal, y_cal)

    causal_edges = [
        {"source": "X0_true_risk", "target": "Outcome_Y", "strength": 0.85, "type": "causal"},
        {"source": "X1_dose_load", "target": "Outcome_Y", "strength": 0.72, "type": "causal"},
        {"source": "X2_temporal_lag", "target": "Outcome_Y", "strength": -0.60, "type": "causal"},
        {"source": "Latent_Confounder_C", "target": "X0_true_risk", "strength": 0.85, "type": "confounding"},
        {"source": "Latent_Confounder_C", "target": "X3_confounder_proxy", "strength": 0.94, "type": "confounding"},
        {"source": "X3_confounder_proxy", "target": "Outcome_Y", "strength": 0.0, "type": "spurious"},
    ]

    return DatasetBundle(
        dataset_id="causal_synthetic",
        name="Synthetic Structural Causal Model (SCM)",
        description=(
            "600-sample non-linear logistic SCM where X0_true_risk, X1_dose_load, and "
            "X2_temporal_lag causally drive Y, while X3_confounder_proxy shares latent "
            "confounder C with X0_true_risk (zero effect under do(X3))."
        ),
        model_name="RandomForestClassifier (SCM Observational)",
        feature_names=feature_names,
        label_names=("LOW_RISK", "HIGH_RISK"),
        model=clf,
        predict_proba_pos=predict_pos,
        X_train=X_train,
        y_train=y_train,
        X_audit=X_train,
        y_audit=y_train,
        X_eval=X_eval,
        y_eval=y_eval,
        X_background=X_bg,
        bg_mean=np.mean(X_bg, axis=0),
        feature_stds=np.maximum(np.std(X_train, axis=0), 1e-6),
        calibration_scores=cal_scores,
        causal_features=["X0_true_risk", "X1_dose_load", "X2_temporal_lag"],
        spurious_features=["X3_confounder_proxy"],
        noise_features=["X4_noise_sensor", "X5_batch_drift"],
        causal_edges=causal_edges,
        sample_presets=presets,
        causal_assumptions=(
            "Assumes acyclic structural causal graph (DAG) with causal sufficiency among "
            "observed drivers {X0_true_risk, X1_dose_load, X2_temporal_lag}, latent confounder C "
            "acting as common cause of X0_true_risk and X3_confounder_proxy, and no feedback loops from Y."
        ),
        limitations=(
            "Observational correlation does not imply causation: X3_confounder_proxy correlates "
            "strongly with Outcome_Y via latent C, so observational SHAP/LIME assign it credit; "
            "interventional conclusions remain conditional on correct DAG specification."
        ),
    )


def _build_breast_cancer() -> DatasetBundle:
    raw = load_breast_cancer()
    # Orient y=1 as MALIGNANT (raw target 0) and y=0 as BENIGN (raw target 1)
    X_full = raw.data.astype(np.float64)
    y_full = (1 - raw.target).astype(int)
    raw_names = [str(n).replace(" ", "_") for n in raw.feature_names]

    X_tr_raw, X_rest_raw, y_train, y_rest = train_test_split(
        X_full, y_full, test_size=0.30, stratify=y_full, random_state=42
    )
    X_cal_raw, X_test_raw, y_cal, y_test = train_test_split(
        X_rest_raw, y_rest, test_size=0.50, stratify=y_rest, random_state=42
    )

    mi_scores = mutual_info_classif(X_tr_raw, y_train, random_state=42)
    top7_idx = np.argsort(mi_scores)[-7:][::-1]
    clinical_names = [raw_names[i] for i in top7_idx]

    scaler = StandardScaler()
    X_tr_7 = scaler.fit_transform(X_tr_raw[:, top7_idx])
    X_cal_7 = scaler.transform(X_cal_raw[:, top7_idx])
    X_test_7 = scaler.transform(X_test_raw[:, top7_idx])

    rng = np.random.default_rng(101)
    # Train-only confounder injection: hospital referral site correlates with label in train
    # without eclipsing all clinical tumor morphology features, while decoupled in deployment.
    proxy_train = 1.08 * (2.0 * y_train - 1.0) + 0.72 * rng.normal(0.0, 1.0, size=len(y_train))
    proxy_cal = rng.normal(0.0, 1.0, size=len(y_cal))
    proxy_test = rng.normal(0.0, 1.0, size=len(y_test))

    X_train = np.column_stack([X_tr_7, proxy_train])
    X_cal = np.column_stack([X_cal_7, proxy_cal])
    X_test = np.column_stack([X_test_7, proxy_test])
    feature_names = clinical_names + ["hospital_site_proxy"]

    clf = RandomForestClassifier(
        n_estimators=45,
        max_depth=5,
        max_features=3,
        min_samples_leaf=3,
        random_state=42,
        n_jobs=1,
    )
    clf.fit(X_train, y_train)

    def predict_pos(arr: np.ndarray) -> np.ndarray:
        pts = np.atleast_2d(np.asarray(arr, dtype=np.float64))
        return clf.predict_proba(pts)[:, 1]

    mal_idx = int(np.where(y_test == 1)[0][0])
    ben_idx = int(np.where(y_test == 0)[0][0])
    # Construct confounded presets where hospital_site_proxy is active in opposite/biasing direction
    p_mal = X_test[mal_idx].copy()
    p_mal[-1] = 1.85
    p_ben = X_test[ben_idx].copy()
    p_ben[-1] = -1.75
    p_bias_trap = X_test[ben_idx].copy()
    p_bias_trap[:-1] = 0.25 * p_mal[:-1] + 0.75 * p_ben[:-1]
    p_bias_trap[-1] = 2.15

    presets = [
        _make_preset_dict("malignant_site_confounded", "MALIGNANT", feature_names, p_mal),
        _make_preset_dict("benign_site_confounded", "BENIGN", feature_names, p_ben),
        _make_preset_dict("hospital_bias_borderline", "BORDERLINE", feature_names, p_bias_trap),
    ]

    # Inject strong proxy shifts on first few eval samples so spurious suppression is stressed realistically
    X_test_eval = X_test.copy()
    for i in range(min(len(X_test_eval), 12)):
        X_test_eval[i, -1] = 1.85 if y_test[i] == 1 else -1.85

    X_eval = np.vstack([p_mal, p_ben, p_bias_trap, X_test_eval])
    y_eval = np.concatenate([[1, 0, int(predict_pos(p_bias_trap)[0] >= 0.5)], y_test])

    # Unconfounded background over calibration/audit distribution
    X_bg = _select_background(X_cal, y_cal, k=20, seed=42)
    cal_scores = _calibration_scores(predict_pos, X_cal, y_cal)

    strengths = [0.84, 0.79, 0.74, 0.69, 0.62, 0.56, 0.48]
    causal_edges = [
        {"source": cname, "target": "Diagnosis_Y", "strength": st, "type": "causal"}
        for cname, st in zip(clinical_names, strengths)
    ] + [
        {"source": "Site_Referral_Bias", "target": "hospital_site_proxy", "strength": 0.92, "type": "confounding"},
        {"source": "hospital_site_proxy", "target": "Diagnosis_Y", "strength": 0.0, "type": "spurious"},
    ]

    return DatasetBundle(
        dataset_id="breast_cancer",
        name="Wisconsin Breast Cancer + Site Bias Proxy",
        description=(
            "Top 7 standardized Wisconsin Breast Cancer cellular morphology features plus "
            "1 deterministic spurious hospital_site_proxy correlated with label only in "
            "the retrospective training split."
        ),
        model_name="RandomForestClassifier (Site-Confounded)",
        feature_names=feature_names,
        label_names=("BENIGN", "MALIGNANT"),
        model=clf,
        predict_proba_pos=predict_pos,
        X_train=X_train,
        y_train=y_train,
        X_audit=X_cal,
        y_audit=y_cal,
        X_eval=X_eval,
        y_eval=y_eval,
        X_background=X_bg,
        bg_mean=np.mean(X_bg, axis=0),
        feature_stds=np.maximum(np.std(X_train, axis=0), 1e-6),
        calibration_scores=cal_scores,
        causal_features=clinical_names,
        spurious_features=["hospital_site_proxy"],
        noise_features=[],
        causal_edges=causal_edges,
        sample_presets=presets,
        causal_assumptions=(
            "Assumes biopsy morphological features causally reflect malignant tumor state, "
            "whereas hospital_site_proxy reflects retrospective clinic selection bias with "
            "no physical causal arrow to patient pathology."
        ),
        limitations=(
            "Observational training correlation does not equal causation: hospital_site_proxy "
            "achieves high training correlation via site referral confounding, yet under "
            "interventional deployment do(hospital_site_proxy) has zero causal effect on diagnosis."
        ),
    )


class _AuraGuardHybridECGModel:
    """Combines AuraGuard's pinned 6-feature RF with an observational 7-feature RF including clock drift."""

    def __init__(self, pinned_rf: Any, drift_rf: RandomForestClassifier, pinned_weight: float = 0.55) -> None:
        self.pinned_rf = pinned_rf
        self.drift_rf = drift_rf
        self.pinned_weight = float(pinned_weight)

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        pts = np.atleast_2d(np.asarray(X, dtype=np.float64))
        p_pinned = self.pinned_rf.predict_proba(pts[:, :6])
        p_drift = self.drift_rf.predict_proba(pts)
        return self.pinned_weight * p_pinned + (1.0 - self.pinned_weight) * p_drift


def _extract_mitbih_epochs() -> tuple[np.ndarray, np.ndarray]:
    data_dir = REPO_ROOT / "edge_sim" / "data"
    p100 = data_dir / "mitdb_100.json"
    p119 = data_dir / "mitdb_119.json"

    if p100.exists() and p119.exists():
        rows: list[list[float]] = []
        labels: list[int] = []
        for rec_path, default_lbl in ((p100, 0), (p119, 1)):
            clip = json.loads(rec_path.read_text(encoding="utf-8"))
            raw = clip["samples"]
            ann_s = clip.get("annotations", {}).get("sample", [])
            ann_sym = clip.get("annotations", {}).get("symbol", [])
            for start in range(0, len(raw) - 1800 + 1, 360):
                end = start + 1800
                filt = _preprocess_ecg_clip(raw[start:end], fs=360)
                r_peaks = detect_r_peaks(filt, fs=360)
                feat = extract_ecg_features(filt, r_peaks=r_peaks, fs=360)
                if ann_s:
                    win_syms = [sym for s, sym in zip(ann_s, ann_sym) if start <= s < end]
                    lbl = 1 if any(sym in ARRHYTHMIA_SYMBOLS for sym in win_syms) else 0
                else:
                    lbl = default_lbl
                rows.append([float(feat[k]) for k in ECG_FEATURE_ORDER])
                labels.append(lbl)
        return np.asarray(rows, dtype=np.float64), np.asarray(labels, dtype=int)

    # Deterministic fallback if mitdb clips are absent
    rng = np.random.default_rng(99)
    n_half = 56
    norm = np.column_stack([
        rng.normal(0.0, 0.005, n_half),
        rng.normal(0.16, 0.02, n_half),
        rng.normal(1.25, 0.12, n_half),
        rng.normal(6.0, 0.5, n_half),
        rng.normal(0.015, 0.008, n_half),
        rng.normal(38.0, 4.0, n_half),
    ])
    arr = np.column_stack([
        rng.normal(0.0, 0.008, n_half),
        rng.normal(0.45, 0.05, n_half),
        rng.normal(2.70, 0.25, n_half),
        rng.normal(6.2, 0.8, n_half),
        rng.normal(0.38, 0.07, n_half),
        rng.normal(46.0, 5.0, n_half),
    ])
    return np.vstack([norm, arr]), np.array([0] * n_half + [1] * n_half, dtype=int)


def _build_auraguard_ecg() -> DatasetBundle:
    X_ecg6, y_ecg = _extract_mitbih_epochs()
    pinned_rf = load_pinned_rf_model(resolve_model_path())

    X_tr6, X_rest6, y_train, y_rest = train_test_split(
        X_ecg6, y_ecg, test_size=0.40, stratify=y_ecg, random_state=42
    )
    X_cal6, X_test6, y_cal, y_test = train_test_split(
        X_rest6, y_rest, test_size=0.50, stratify=y_rest, random_state=42
    )

    rng = np.random.default_rng(2026)
    drift_train = 1.60 * (2.0 * y_train - 1.0) + 0.55 * rng.normal(0.0, 1.0, size=len(y_train))
    drift_cal = rng.normal(0.0, 1.0, size=len(y_cal))
    drift_test = rng.normal(0.0, 1.0, size=len(y_test))

    X_train = np.column_stack([X_tr6, drift_train])
    X_cal = np.column_stack([X_cal6, drift_cal])
    X_test = np.column_stack([X_test6, drift_test])

    feature_names = list(ECG_FEATURE_ORDER) + ["sensor_clock_drift"]

    drift_rf = RandomForestClassifier(
        n_estimators=45,
        max_depth=5,
        max_features=3,
        min_samples_leaf=2,
        random_state=42,
        n_jobs=1,
    )
    drift_rf.fit(X_train, y_train)
    hybrid_clf = _AuraGuardHybridECGModel(pinned_rf=pinned_rf, drift_rf=drift_rf, pinned_weight=0.55)

    def predict_pos(arr: np.ndarray) -> np.ndarray:
        pts = np.atleast_2d(np.asarray(arr, dtype=np.float64))
        return hybrid_clf.predict_proba(pts)[:, 1]

    # Pick clear normal (MIT-BIH 100) and arrhythmia (MIT-BIH 119) presets
    idx_norm = int(np.where(y_test == 0)[0][0])
    idx_arr = int(np.where(y_test == 1)[0][0])
    p_normal = X_test[idx_norm].copy()
    p_normal[-1] = -1.65
    p_arr = X_test[idx_arr].copy()
    p_arr[-1] = 1.85

    p_drift_trap = p_normal.copy()
    p_drift_trap[1] = 0.5 * (p_normal[1] + p_arr[1])
    p_drift_trap[4] = 0.35 * (p_normal[4] + p_arr[4])
    p_drift_trap[-1] = 2.25

    presets = [
        _make_preset_dict("mitbih_119_arrhythmia", "ARRHYTHMIA_SUSPECTED", feature_names, p_arr),
        _make_preset_dict("mitbih_100_normal", "NO_ARRHYTHMIA", feature_names, p_normal),
        _make_preset_dict("wearable_clock_drift_trap", "BORDERLINE", feature_names, p_drift_trap),
    ]

    X_test_eval = X_test.copy()
    for i in range(min(len(X_test_eval), 12)):
        X_test_eval[i, -1] = 1.85 if y_test[i] == 1 else -1.85

    X_eval = np.vstack([p_arr, p_normal, p_drift_trap, X_test_eval])
    y_eval = np.concatenate([[1, 0, int(predict_pos(p_drift_trap)[0] >= 0.5)], y_test])

    X_bg = _select_background(X_cal, y_cal, k=20, seed=42)
    cal_scores = _calibration_scores(predict_pos, X_cal, y_cal)

    causal_edges = [
        {"source": "rmssd", "target": "Arrhythmia_Y", "strength": 0.88, "type": "causal"},
        {"source": "std", "target": "Arrhythmia_Y", "strength": 0.78, "type": "causal"},
        {"source": "max_amp", "target": "Arrhythmia_Y", "strength": 0.74, "type": "causal"},
        {"source": "qrs_count", "target": "Arrhythmia_Y", "strength": 0.38, "type": "causal"},
        {"source": "zero_crossings", "target": "Arrhythmia_Y", "strength": 0.25, "type": "causal"},
        {"source": "mean", "target": "Arrhythmia_Y", "strength": 0.15, "type": "causal"},
        {"source": "Firmware_Clock_Skew", "target": "sensor_clock_drift", "strength": 0.90, "type": "confounding"},
        {"source": "sensor_clock_drift", "target": "Arrhythmia_Y", "strength": 0.0, "type": "spurious"},
    ]

    return DatasetBundle(
        dataset_id="auraguard_ecg",
        name="AuraGuard MIT-BIH ECG + Clock Drift Proxy",
        description=(
            "AuraGuard 6 HRV/morphological features extracted from MIT-BIH records 100 & 119 "
            "integrated with pinned RandomForest (model_v1.joblib) plus synthetic telemetry "
            "sensor_clock_drift confounder."
        ),
        model_name="AuraGuard Pinned RF + Drift Audit Ensemble",
        feature_names=feature_names,
        label_names=("NO_ARRHYTHMIA", "ARRHYTHMIA_SUSPECTED"),
        model=hybrid_clf,
        predict_proba_pos=predict_pos,
        X_train=X_train,
        y_train=y_train,
        X_audit=X_cal,
        y_audit=y_cal,
        X_eval=X_eval,
        y_eval=y_eval,
        X_background=X_bg,
        bg_mean=np.mean(X_bg, axis=0),
        feature_stds=np.maximum(np.std(X_train, axis=0), 1e-6),
        calibration_scores=cal_scores,
        causal_features=list(ECG_FEATURE_ORDER),
        spurious_features=["sensor_clock_drift"],
        noise_features=[],
        causal_edges=causal_edges,
        sample_presets=presets,
        causal_assumptions=(
            "Assumes cardiac electrophysiology generates HRV and morphological ECG features "
            "{rmssd, std, max_amp, qrs_count, zero_crossings, mean}, while sensor_clock_drift "
            "arises purely from wearable patch firmware skew and cannot cause arrhythmia."
        ),
        limitations=(
            "Observational correlation does not imply causation: sensor_clock_drift correlates "
            "with arrhythmia recordings during observational batch collection, causing naive "
            "explainers to attribute risk to device drift instead of physiological HRV markers."
        ),
    )


@lru_cache(maxsize=4)
def get_dataset_bundle(dataset_id: str) -> DatasetBundle:
    """Return cached deterministic DatasetBundle for one of the 3 benchmark suites."""
    builders = {
        "causal_synthetic": _build_causal_synthetic,
        "breast_cancer": _build_breast_cancer,
        "auraguard_ecg": _build_auraguard_ecg,
    }
    if dataset_id not in builders:
        raise ValueError(f"Unknown dataset_id '{dataset_id}'. Expected one of {list(builders.keys())}.")
    return builders[dataset_id]()


def list_datasets() -> list[dict[str, Any]]:
    """List available PS-6 XAI datasets, feature schemas, and sample presets."""
    out: list[dict[str, Any]] = []
    for ds_id in ("causal_synthetic", "breast_cancer", "auraguard_ecg"):
        b = get_dataset_bundle(ds_id)
        out.append(
            {
                "dataset_id": b.dataset_id,
                "name": b.name,
                "description": b.description,
                "feature_names": list(b.feature_names),
                "sample_presets": [dict(p) for p in b.sample_presets],
            }
        )
    return out
