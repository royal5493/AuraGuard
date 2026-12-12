"""
AuraGuard v2.0 — ECG Signal Processing, R-R Plausibility Guard & Feature Extraction (Issues #2 & #4)
Grounded in:
- arXiv:2611.28791v2 (360 Hz 5s ECG, 0.5-40 Hz bandpass + DC removal, 30-200 BPM R-R plausibility guard)
- arXiv:2506.12404v2 (EXGnet-inspired R-peak attribution_indices)
"""

from __future__ import annotations

from typing import Any, Sequence

import numpy as np
from scipy.signal import butter, filtfilt, find_peaks

SAMPLE_RATE_HZ = 360
EPOCH_SAMPLES = 1800
PREPROCESS_VER = "dc-rm-bandpass-0.5-40hz-v1"
TRIAGE_VER = "edge-hrv-v1.0"

MIN_BPM = 30.0
MAX_BPM = 200.0
MAX_RR_GAP_SEC = 2.0
FLATLINE_STD_MIN = 0.015  # mV threshold for detached/flatline lead


def preprocess_ecg(
    raw_samples: Sequence[float],
    fs: int = SAMPLE_RATE_HZ,
    lowcut: float = 0.5,
    highcut: float = 40.0,
    order: int = 4,
) -> list[float]:
    """Remove DC offset and apply zero-phase 0.5-40 Hz Butterworth bandpass filter."""
    sig = np.asarray(raw_samples, dtype=np.float64)
    if sig.size == 0:
        return []
    # DC offset removal
    sig = sig - np.mean(sig)
    # Zero-phase Butterworth bandpass
    nyq = 0.5 * fs
    b, a = butter(order, [lowcut / nyq, highcut / nyq], btype="band")
    if sig.size > 3 * max(len(a), len(b)):
        filtered = filtfilt(b, a, sig)
    else:
        filtered = sig
    return [round(float(x), 4) for x in filtered]


def detect_r_peaks(samples: Sequence[float], fs: int = SAMPLE_RATE_HZ) -> list[int]:
    """
    Lightweight R-peak detector for 360 Hz single-lead MLII ECG.
    Uses adaptive prominence + refractory period (250 ms = 90 samples, <= 240 BPM)
    to handle both normal sinus beats and inverted/wide PVC complexes (mitdb/119).
    """
    sig = np.asarray(samples, dtype=np.float64)
    if sig.size < 10 or float(np.std(sig)) < FLATLINE_STD_MIN:
        return []

    # Use absolute energy envelope for robust detection of both positive and negative PVCs
    abs_sig = np.abs(sig)
    min_distance = int(0.25 * fs)  # 250 ms refractory window (90 samples)
    height_thresh = max(0.25, float(np.mean(abs_sig) + 1.5 * np.std(abs_sig)))
    prom_thresh = max(0.18, 0.9 * float(np.std(abs_sig)))

    peaks, _ = find_peaks(
        abs_sig,
        distance=min_distance,
        height=height_thresh,
        prominence=prom_thresh,
    )
    return [int(p) for p in peaks]


def check_rr_plausibility(
    samples: Sequence[float],
    r_peaks: Sequence[int] | None = None,
    fs: int = SAMPLE_RATE_HZ,
) -> dict[str, Any]:
    """
    30-200 BPM R-R plausibility guard (arXiv:2611.28791v2).
    Catches flatlines, detached leads, and skipped N-V-N beat gaps (> 2.0s).
    Returns schema-compliant rr_plausibility dict.
    """
    sig = np.asarray(samples, dtype=np.float64)
    if r_peaks is None:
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
    # Also check leading/trailing silent gaps for detached lead at window edges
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
    """
    Extract the 6 Blueprint HRV/morphological features for pinned Random Forest:
    [mean, std, max_amp, qrs_count, rmssd, zero_crossings]
    """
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

    # Zero-crossings around mean
    centered = sig - mean_val
    zero_crossings = float(np.sum(np.diff(np.signbit(centered))))

    return {
        "mean": round(mean_val, 6),
        "std": round(std_val, 6),
        "max_amp": round(max_amp, 6),
        "qrs_count": qrs_count,
        "rmssd": round(rmssd, 6),
        "zero_crossings": zero_crossings,
    }


FEATURE_ORDER = ["mean", "std", "max_amp", "qrs_count", "rmssd", "zero_crossings"]


def features_to_vector(feat: dict[str, float]) -> list[float]:
    return [float(feat[k]) for k in FEATURE_ORDER]


def compute_edge_triage(
    samples: Sequence[float],
    r_peaks: Sequence[int] | None = None,
    rr_plausibility: dict[str, Any] | None = None,
    fs: int = SAMPLE_RATE_HZ,
) -> dict[str, Any]:
    """
    Lightweight edge HRV triage producing schema-compliant edge_triage dict:
    { flag: "NORMAL" | "ARRHYTHMIA" | "LEAD_FAULT", estimated_bpm, triage_ver }
    """
    if r_peaks is None:
        r_peaks = detect_r_peaks(samples, fs=fs)
    if rr_plausibility is None:
        rr_plausibility = check_rr_plausibility(samples, r_peaks=r_peaks, fs=fs)

    if not rr_plausibility["lead_ok"]:
        return {
            "flag": "LEAD_FAULT",
            "estimated_bpm": 0.0,
            "triage_ver": TRIAGE_VER,
        }

    rr_sec = np.diff(np.asarray(r_peaks, dtype=np.float64)) / fs
    est_bpm = round(60.0 / float(np.mean(rr_sec)), 1)
    rmssd = float(np.sqrt(np.mean(np.diff(rr_sec) ** 2))) if len(rr_sec) >= 2 else 0.0

    # Irregularity / arrhythmia heuristics: elevated RMSSD (> 0.12s) or ectopic R-R ratio
    rr_cv = float(np.std(rr_sec) / np.mean(rr_sec)) if len(rr_sec) >= 2 else 0.0
    is_arrhythmia = bool(rmssd > 0.12 or rr_cv > 0.15 or est_bpm < 50.0 or est_bpm > 110.0)

    return {
        "flag": "ARRHYTHMIA" if is_arrhythmia else "NORMAL",
        "estimated_bpm": est_bpm,
        "triage_ver": TRIAGE_VER,
    }


def compute_attribution_indices(
    samples: Sequence[float],
    r_peaks: Sequence[int] | None = None,
    fs: int = SAMPLE_RATE_HZ,
    top_k: int = 4,
) -> list[int]:
    """
    EXGnet-inspired beat attribution (arXiv:2506.12404v2).
    Ranks detected R-peaks by combined local R-R irregularity + amplitude deviation from median,
    returning sorted top_k sample indices (within 0..1799) driving the diagnostic decision.
    """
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

    # Per-beat irregularity score: deviation from median R-R + amplitude outlierness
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
    top_indices = sorted(idx for _, idx in scores[:top_k] if 0 <= idx < EPOCH_SAMPLES)
    return top_indices
