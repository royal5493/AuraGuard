"""
AuraGuard v2.0 — Pinned RF Model Inference & EXGnet-Style Attribution Helper (Issue #4)
Loads edge_sim/models/model_v1.joblib, computes its SHA-256 model_hash, extracts the
6 Blueprint HRV/morphological features, predicts NO_ARRHYTHMIA / ARRHYTHMIA_SUSPECTED,
and outputs EXGnet-inspired R-peak attribution_indices + edge_consistency.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Sequence

import joblib
import numpy as np

from edge_sim.signal_processing import (
    SAMPLE_RATE_HZ,
    compute_attribution_indices,
    detect_r_peaks,
    extract_features,
    features_to_vector,
)

DEFAULT_MODEL_PATH = Path(__file__).resolve().parent / "models" / "model_v1.joblib"
MODEL_VER = "auraguard-rf-v1.0"

# Class 0 = NO_ARRHYTHMIA, Class 1 = ARRHYTHMIA_SUSPECTED
LABEL_MAP = {0: "NO_ARRHYTHMIA", 1: "ARRHYTHMIA_SUSPECTED"}


def compute_file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class PinnedECGClassifier:
    """Wrapper around pinned scikit-learn RandomForestClassifier (model_v1.joblib)."""

    def __init__(self, model_path: Path = DEFAULT_MODEL_PATH) -> None:
        if not model_path.exists():
            raise FileNotFoundError(
                f"Pinned RF model not found at {model_path}. Run `python scripts/train_rf_model.py` first."
            )
        self.model_path = model_path
        self.model_hash = compute_file_sha256(model_path)
        self.model_ver = MODEL_VER
        self.clf = joblib.load(model_path)

    def predict_epoch(
        self,
        filtered_samples: Sequence[float],
        edge_triage_flag: str | None = None,
        fs: int = SAMPLE_RATE_HZ,
    ) -> dict[str, Any]:
        """Run pinned RF inference + EXGnet-style R-peak attribution on a 5s ECG epoch."""
        r_peaks = detect_r_peaks(filtered_samples, fs=fs)
        feat = extract_features(filtered_samples, r_peaks=r_peaks, fs=fs)
        vec = np.asarray([features_to_vector(feat)], dtype=np.float64)

        proba = self.clf.predict_proba(vec)[0]
        pred_cls = int(np.argmax(proba))
        prediction = LABEL_MAP[pred_cls]
        confidence = round(float(proba[pred_cls]), 4)
        attribution_indices = compute_attribution_indices(filtered_samples, r_peaks=r_peaks, fs=fs, top_k=4)

        edge_consistency = "MATCH"
        if edge_triage_flag is not None:
            edge_is_arr = edge_triage_flag == "ARRHYTHMIA"
            central_is_arr = prediction == "ARRHYTHMIA_SUSPECTED"
            if edge_triage_flag == "LEAD_FAULT" or edge_is_arr != central_is_arr:
                edge_consistency = "DISCREPANCY"

        return {
            "prediction": prediction,
            "confidence": confidence,
            "edge_consistency": edge_consistency,
            "attribution_indices": attribution_indices,
            "model_hash": self.model_hash,
            "model_ver": self.model_ver,
            "features": feat,
        }
