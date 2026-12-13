"""
AuraGuard v2.0 — Central Pinned Random Forest Inference & Signed InferenceReceipt (Issue #6)
Grounds predictions in:
- Pinned scikit-learn model (model_v1.joblib) + SHA-256 model_hash + FDA Sec. 524B sbom_sha256
- 6 Blueprint HRV/morphological features matching edge_sim/signal_processing.py
- EXGnet-inspired R-peak attribution_indices (arXiv:2506.12404v2)
- Cross-tier consistency check (edge_triage vs. central prediction -> MATCH / DISCREPANCY)
- Canonical SHA-256 InferenceReceipt signed by K_service (Ed25519)
"""

from __future__ import annotations

import hashlib
import json
import os
import uuid
import warnings
from pathlib import Path
from typing import Any, Sequence

import joblib
import numpy as np
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scipy.signal import find_peaks

from backend.crypto_utils import REPO_ROOT, issue_receipt

SAMPLE_RATE_HZ = 360
EPOCH_SAMPLES = 1800
PREPROCESS_VER = "dc-rm-bandpass-0.5-40hz-v1"
MODEL_VER = "auraguard-rf-v1.0"

MIN_BPM = 30.0
MAX_BPM = 200.0
MAX_RR_GAP_SEC = 2.0
FLATLINE_STD_MIN = 0.015

FEATURE_ORDER = ["mean", "std", "max_amp", "qrs_count", "rmssd", "zero_crossings"]
LABEL_MAP = {0: "NO_ARRHYTHMIA", 1: "ARRHYTHMIA_SUSPECTED"}


def resolve_model_path(explicit_path: Path | None = None) -> Path:
    """Resolve pinned model_v1.joblib preferring edge_sim/models when merged, else backend/models."""
    if explicit_path is not None:
        return explicit_path
    env_path = os.environ.get("AURAGUARD_MODEL_PATH")
    if env_path:
        return Path(env_path)
    edge_model = REPO_ROOT / "edge_sim" / "models" / "model_v1.joblib"
    if edge_model.exists():
        return edge_model
    return Path(__file__).resolve().parent / "models" / "model_v1.joblib"


def compute_file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def compute_waveform_hash(samples: Sequence[float]) -> str:
    normalized = [round(float(v), 4) for v in samples]
    raw = json.dumps(normalized, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def detect_r_peaks(samples: Sequence[float], fs: int = SAMPLE_RATE_HZ) -> list[int]:
    """Detect QRS/R-peaks on 360 Hz Lead MLII ECG (matching edge_sim/signal_processing.py)."""
    sig = np.asarray(samples, dtype=np.float64)
    if sig.size < 10 or float(np.std(sig)) < FLATLINE_STD_MIN:
        return []
    abs_sig = np.abs(sig)
    min_distance = int(0.25 * fs)
    height_thresh = max(0.25, float(np.mean(abs_sig) + 1.5 * np.std(abs_sig)))
    prom_thresh = max(0.18, 0.9 * float(np.std(abs_sig)))
    peaks, _ = find_peaks(abs_sig, distance=min_distance, height=height_thresh, prominence=prom_thresh)
    return [int(p) for p in peaks]


def verify_server_rr_plausibility(
    samples: Sequence[float],
    fs: int = SAMPLE_RATE_HZ,
) -> dict[str, Any]:
    """Server-side independent 30-200 BPM R-R plausibility check (arXiv:2611.28791v2)."""
    sig = np.asarray(samples, dtype=np.float64)
    r_peaks = detect_r_peaks(samples, fs=fs)
    sig_std = float(np.std(sig)) if sig.size else 0.0
    if sig_std < FLATLINE_STD_MIN or len(r_peaks) < 2:
        return {
            "min_bpm": MIN_BPM,
            "max_bpm": MAX_BPM,
            "max_rr_gap_sec": round(float(len(samples)) / fs, 3),
            "lead_ok": False,
        }
    rr_sec = np.diff(np.asarray(r_peaks, dtype=np.float64)) / fs
    max_gap = float(np.max(rr_sec))
    edge_gap = max(float(r_peaks[0]) / fs, float(len(samples) - 1 - r_peaks[-1]) / fs)
    effective_max_gap = max(max_gap, edge_gap)
    mean_rr = float(np.mean(rr_sec))
    est_bpm = 60.0 / mean_rr if mean_rr > 0 else 0.0
    lead_ok = bool(
        MIN_BPM <= est_bpm <= MAX_BPM
        and effective_max_gap <= MAX_RR_GAP_SEC
        and sig_std >= FLATLINE_STD_MIN
    )
    return {
        "min_bpm": MIN_BPM,
        "max_bpm": MAX_BPM,
        "max_rr_gap_sec": round(effective_max_gap, 3),
        "lead_ok": lead_ok,
    }


def extract_features(
    samples: Sequence[float],
    r_peaks: Sequence[int] | None = None,
    fs: int = SAMPLE_RATE_HZ,
) -> dict[str, float]:
    """Extract the 6 Blueprint HRV/morphological features for pinned Random Forest."""
    sig = np.asarray(samples, dtype=np.float64)
    if r_peaks is None:
        r_peaks = detect_r_peaks(samples, fs=fs)
    mean_val = float(np.mean(sig))
    std_val = float(np.std(sig))
    max_amp = float(np.max(np.abs(sig)))
    qrs_count = float(len(r_peaks))
    if len(r_peaks) >= 3:
        rr_sec = np.diff(np.asarray(r_peaks, dtype=np.float64)) / fs
        rmssd = float(np.sqrt(np.mean(np.diff(rr_sec) ** 2)))
    else:
        rmssd = 0.0
    zero_crossings = float(np.sum(np.diff(np.signbit(sig - mean_val))))
    return {
        "mean": round(mean_val, 6),
        "std": round(std_val, 6),
        "max_amp": round(max_amp, 6),
        "qrs_count": qrs_count,
        "rmssd": round(rmssd, 6),
        "zero_crossings": zero_crossings,
    }


def compute_attribution_indices(
    samples: Sequence[float],
    r_peaks: Sequence[int] | None = None,
    fs: int = SAMPLE_RATE_HZ,
    top_k: int = 4,
) -> list[int]:
    """EXGnet-inspired R-peak attribution (arXiv:2506.12404v2)."""
    sig = np.asarray(samples, dtype=np.float64)
    if r_peaks is None:
        r_peaks = detect_r_peaks(samples, fs=fs)
    if not r_peaks:
        return []
    if len(r_peaks) <= top_k:
        return sorted(int(p) for p in r_peaks if 0 <= p < EPOCH_SAMPLES)

    peaks_arr = np.asarray(r_peaks, dtype=int)
    rr_sec = np.diff(peaks_arr.astype(np.float64)) / fs
    med_rr = float(np.median(rr_sec)) if rr_sec.size else 0.8
    amps = np.abs(sig[peaks_arr])
    med_amp = float(np.median(amps)) if amps.size else 1.0
    std_amp = float(np.std(amps)) + 1e-6

    scores: list[tuple[float, int]] = []
    for i, idx in enumerate(peaks_arr):
        rr_devs = []
        if i > 0:
            rr_devs.append(abs(rr_sec[i - 1] - med_rr) / max(med_rr, 1e-3))
        if i < len(rr_sec):
            rr_devs.append(abs(rr_sec[i] - med_rr) / max(med_rr, 1e-3))
        rr_score = max(rr_devs) if rr_devs else 0.0
        amp_score = abs(float(amps[i]) - med_amp) / std_amp
        scores.append((rr_score * 2.0 + amp_score, int(idx)))

    scores.sort(key=lambda x: x[0], reverse=True)
    return sorted(idx for _, idx in scores[:top_k] if 0 <= idx < EPOCH_SAMPLES)


class PortableRandomForestModel:
    """Version-independent pure-JSON decision forest evaluator fallback."""

    def __init__(self, forest_spec: dict[str, Any]) -> None:
        self.classes_ = np.asarray(forest_spec["classes"], dtype=int)
        self.trees = forest_spec["trees"]

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        n_classes = len(self.classes_)
        rows = np.asarray(X, dtype=np.float64)
        out = np.zeros((rows.shape[0], n_classes), dtype=np.float64)
        n_trees = float(len(self.trees))
        for r_idx, row in enumerate(rows):
            probs = np.zeros(n_classes, dtype=np.float64)
            for t in self.trees:
                node = 0
                left = t["children_left"]
                right = t["children_right"]
                feat = t["feature"]
                thresh = t["threshold"]
                while left[node] != right[node]:
                    node = left[node] if float(row[feat[node]]) <= thresh[node] else right[node]
                counts = np.asarray(t["value"][node], dtype=np.float64)
                total = float(np.sum(counts))
                if total > 0:
                    probs += counts / total
            out[r_idx] = probs / n_trees
        return out


def load_pinned_rf_model(model_path: Path) -> Any:
    """Load joblib RandomForest, falling back cleanly to portable JSON forest on sklearn ABI mismatch."""
    forest_json = model_path.with_name(f"{model_path.stem}_forest.json")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            return joblib.load(model_path)
    except Exception:
        if forest_json.exists():
            return PortableRandomForestModel(json.loads(forest_json.read_text(encoding="utf-8")))
        return joblib.load(model_path)


class PinnedECGInferenceEngine:
    """Loads pinned model_v1.joblib, runs inference + attribution, and signs InferenceReceipt."""

    def __init__(self, model_path: Path | None = None) -> None:
        self.model_path = resolve_model_path(model_path)
        if not self.model_path.exists():
            raise FileNotFoundError(f"Pinned RF model not found at {self.model_path}")
        self.model_hash = compute_file_sha256(self.model_path)
        self.model_ver = MODEL_VER
        self.clf = load_pinned_rf_model(self.model_path)

    def predict_epoch(
        self,
        samples: Sequence[float],
        edge_triage_flag: str | None = None,
        fs: int = SAMPLE_RATE_HZ,
    ) -> dict[str, Any]:
        r_peaks = detect_r_peaks(samples, fs=fs)
        feat = extract_features(samples, r_peaks=r_peaks, fs=fs)
        vec = np.asarray([[float(feat[k]) for k in FEATURE_ORDER]], dtype=np.float64)
        proba = self.clf.predict_proba(vec)[0]
        pred_cls = int(np.argmax(proba))
        prediction = LABEL_MAP[pred_cls]
        confidence = round(float(proba[pred_cls]), 4)
        attribution_indices = compute_attribution_indices(samples, r_peaks=r_peaks, fs=fs, top_k=4)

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
            "rmssd_ms": round(feat["rmssd"] * 1000.0, 2),
        }

    def build_signed_receipt(
        self,
        *,
        packet: dict[str, Any],
        inference_result: dict[str, Any],
        sbom_sha256: str,
        k_service_priv: Ed25519PrivateKey,
        inference_id: str | None = None,
    ) -> dict[str, Any]:
        inf_id = inference_id or f"inf-{int(packet['seq']):04d}-{uuid.uuid4().hex[:6]}"
        core_fields = {
            "inference_id": inf_id,
            "device_id": packet["device_id"],
            "session_id": packet["session_id"],
            "seq": int(packet["seq"]),
            "batch_merkle_root": packet["batch_merkle_root"],
            "waveform_hash": compute_waveform_hash(packet["samples"]),
            "preprocess_ver": packet["preprocess_ver"],
            "model_hash": inference_result["model_hash"],
            "model_ver": inference_result["model_ver"],
            "sbom_sha256": sbom_sha256,
            "prediction": inference_result["prediction"],
            "confidence": inference_result["confidence"],
            "edge_consistency": inference_result["edge_consistency"],
            "attribution_indices": inference_result["attribution_indices"],
            "fhir_provenance_id": f"prov-{inf_id}",
            "window_start_utc": packet["window_start_utc"],
            "window_end_utc": packet["window_end_utc"],
            "timestamp_utc": packet["timestamp_utc"],
        }
        return issue_receipt(core_fields, k_service_priv)
