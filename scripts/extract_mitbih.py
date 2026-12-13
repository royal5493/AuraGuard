"""
AuraGuard v2.0 — MIT-BIH Local Clip Extractor (Issue #2)
Pre-extracts 60s normal (mitdb/100) and 60s arrhythmia (mitdb/119), Lead MLII at 360 Hz,
into local JSON clips under edge_sim/data/ so live demos have zero PhysioNet/Wi-Fi dependency.

Also supports extracting extended training clips (--train-sec) for fitting model_v1.joblib.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import wfdb

DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parent.parent / "edge_sim" / "data"
SAMPLE_RATE_HZ = 360
TARGET_CHANNEL = "MLII"

# Curated offsets in MIT-BIH where record 100 is clean normal sinus rhythm
# and record 119 has rich ventricular bigeminy / PVC arrhythmia episodes.
RECORD_CONFIGS: dict[str, dict[str, Any]] = {
    "100": {"label": "NORMAL", "start_sec": 0},
    "119": {"label": "ARRHYTHMIA", "start_sec": 0},
}


def extract_record(
    record_name: str,
    duration_sec: int = 60,
    start_sec: int = 0,
    pn_dir: str = "mitdb",
) -> dict[str, Any]:
    """Fetch a single-lead MLII segment and beat annotations from PhysioNet MIT-BIH."""
    sampfrom = start_sec * SAMPLE_RATE_HZ
    sampto = (start_sec + duration_sec) * SAMPLE_RATE_HZ

    record = wfdb.rdrecord(record_name, pn_dir=pn_dir, sampfrom=sampfrom, sampto=sampto)
    ann = wfdb.rdann(record_name, "atr", pn_dir=pn_dir, sampfrom=sampfrom, sampto=sampto)

    if TARGET_CHANNEL in record.sig_name:
        ch_idx = record.sig_name.index(TARGET_CHANNEL)
    else:
        ch_idx = 0

    raw_signal = record.p_signal[:, ch_idx]
    # Replace any NaN samples defensively via linear interpolation
    if np.isnan(raw_signal).any():
        nans = np.isnan(raw_signal)
        idx = np.arange(len(raw_signal))
        raw_signal[nans] = np.interp(idx[nans], idx[~nans], raw_signal[~nans])

    samples = [round(float(x), 4) for x in raw_signal]
    rel_ann_samples = [int(s - sampfrom) for s in ann.sample]
    ann_symbols = [str(sym) for sym in ann.symbol]

    cfg = RECORD_CONFIGS.get(record_name, {"label": "UNKNOWN"})
    return {
        "record_id": record_name,
        "label": cfg["label"],
        "channel": record.sig_name[ch_idx],
        "sample_rate_hz": int(record.fs),
        "start_sec": start_sec,
        "duration_sec": duration_sec,
        "num_samples": len(samples),
        "samples": samples,
        "annotations": {
            "sample": rel_ann_samples,
            "symbol": ann_symbols,
        },
    }


def save_clip(payload: dict[str, Any], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, separators=(",", ":"))


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Extract MIT-BIH 100 (normal) & 119 (arrhythmia) clips to local JSON."
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Output directory for JSON clips (default: edge_sim/data).",
    )
    parser.add_argument(
        "--duration-sec",
        type=int,
        default=60,
        help="Demo clip duration in seconds (default: 60s = 21,600 samples).",
    )
    parser.add_argument(
        "--train-sec",
        type=int,
        default=0,
        help="Optional extended clip duration in seconds for RF model training (e.g. 300).",
    )
    args = parser.parse_args()

    for rec_id, cfg in RECORD_CONFIGS.items():
        print(f"Fetching mitdb/{rec_id} ({cfg['label']}, {args.duration_sec}s @ {SAMPLE_RATE_HZ}Hz)...")
        clip = extract_record(rec_id, duration_sec=args.duration_sec, start_sec=cfg["start_sec"])
        out_file = args.out_dir / f"mitdb_{rec_id}.json"
        save_clip(clip, out_file)
        print(
            f"  Saved {out_file} ({clip['num_samples']} samples, "
            f"{len(clip['annotations']['symbol'])} annotations)"
        )

        if args.train_sec > 0:
            print(f"Fetching mitdb/{rec_id} training segment ({args.train_sec}s)...")
            train_clip = extract_record(rec_id, duration_sec=args.train_sec, start_sec=0)
            train_file = args.out_dir / f"mitdb_{rec_id}_train.json"
            save_clip(train_clip, train_file)
            print(f"  Saved {train_file} ({train_clip['num_samples']} samples)")


if __name__ == "__main__":
    main()
