"""
AuraGuard v2.0 — Train Pinned Random Forest Classifier (Issue #4)
Trains a deterministic scikit-learn RandomForestClassifier on 6 HRV/morphological features
extracted from 5-second MIT-BIH epochs (mitdb/100 normal vs. mitdb/119 arrhythmia).

Saves:
- edge_sim/models/model_v1.joblib
- edge_sim/models/model_metadata.json (pinned model_hash, model_ver, CV metrics, feature importances)
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import joblib  # noqa: E402
import numpy as np  # noqa: E402
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report, f1_score
from sklearn.model_selection import StratifiedKFold, cross_val_score

from edge_sim.crypto import EPOCH_SAMPLES
from edge_sim.inference_helper import DEFAULT_MODEL_PATH, MODEL_VER, compute_file_sha256
from edge_sim.signal_processing import (
    FEATURE_ORDER,
    SAMPLE_RATE_HZ,
    detect_r_peaks,
    extract_features,
    features_to_vector,
    preprocess_ecg,
)

DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "edge_sim" / "data"
ARRHYTHMIA_SYMBOLS = {"V", "A", "L", "R", "F", "E", "J", "S", "a", "j", "e", "!"}


def build_dataset_from_clip(
    clip: dict[str, Any],
    default_label: int,
    stride_samples: int = 900,
) -> tuple[list[list[float]], list[int]]:
    """
    Slice clip into overlapping 5-second epochs (default 2.5s stride = 900 samples)
    and extract the 6 Blueprint HRV/morphological features.
    Uses PhysioNet beat annotations when available to label each epoch accurately.
    """
    raw = clip["samples"]
    ann_samples = clip.get("annotations", {}).get("sample", [])
    ann_symbols = clip.get("annotations", {}).get("symbol", [])

    X: list[list[float]] = []
    y: list[int] = []

    for start in range(0, len(raw) - EPOCH_SAMPLES + 1, stride_samples):
        end = start + EPOCH_SAMPLES
        filtered = preprocess_ecg(raw[start:end], fs=SAMPLE_RATE_HZ)
        r_peaks = detect_r_peaks(filtered, fs=SAMPLE_RATE_HZ)
        feat = extract_features(filtered, r_peaks=r_peaks, fs=SAMPLE_RATE_HZ)

        # Determine ground-truth label from PhysioNet beat annotations in [start, end)
        if ann_samples:
            window_syms = [
                sym
                for s, sym in zip(ann_samples, ann_symbols)
                if start <= s < end
            ]
            label = 1 if any(sym in ARRHYTHMIA_SYMBOLS for sym in window_syms) else 0
        else:
            label = default_label

        X.append(features_to_vector(feat))
        y.append(label)

    return X, y


def load_training_clip(record_id: str, data_dir: Path) -> dict[str, Any]:
    """Prefer extended *_train.json clip if present, else fall back to 60s mitdb_<id>.json."""
    train_path = data_dir / f"mitdb_{record_id}_train.json"
    demo_path = data_dir / f"mitdb_{record_id}.json"
    path = train_path if train_path.exists() else demo_path
    if not path.exists():
        raise FileNotFoundError(
            f"Missing MIT-BIH clip for record {record_id} in {data_dir}. "
            "Run `python scripts/extract_mitbih.py --train-sec 300` first."
        )
    return json.loads(path.read_text(encoding="utf-8"))


BACKEND_MODEL_DIR = Path(__file__).resolve().parent.parent / "backend" / "models"


def serialize_forest_json(clf: RandomForestClassifier) -> dict[str, Any]:
    """Serialize trained RandomForest trees into pure JSON so inference survives sklearn version upgrades."""
    trees = []
    for est in clf.estimators_:
        t = est.tree_
        trees.append(
            {
                "children_left": t.children_left.tolist(),
                "children_right": t.children_right.tolist(),
                "feature": t.feature.tolist(),
                "threshold": [round(float(x), 10) for x in t.threshold.tolist()],
                "value": t.value[:, 0, :].tolist(),
            }
        )
    return {
        "format": "auraguard-rf-forest-v1",
        "model_ver": MODEL_VER,
        "classes": [int(c) for c in clf.classes_.tolist()],
        "feature_order": FEATURE_ORDER,
        "trees": trees,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Train pinned Random Forest model_v1.joblib on MIT-BIH 100 & 119.")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--out-model", type=Path, default=DEFAULT_MODEL_PATH)
    parser.add_argument("--stride-sec", type=float, default=2.5, help="Sliding window stride in seconds.")
    parser.add_argument(
        "--no-sync-backend",
        action="store_true",
        help="Do not copy trained model artifacts to backend/models/.",
    )
    args = parser.parse_args()

    stride_samples = max(360, int(args.stride_sec * SAMPLE_RATE_HZ))
    clip_100 = load_training_clip("100", args.data_dir)
    clip_119 = load_training_clip("119", args.data_dir)

    X_100, y_100 = build_dataset_from_clip(clip_100, default_label=0, stride_samples=stride_samples)
    X_119, y_119 = build_dataset_from_clip(clip_119, default_label=1, stride_samples=stride_samples)

    X = np.asarray(X_100 + X_119, dtype=np.float64)
    y = np.asarray(y_100 + y_119, dtype=int)

    n_normal = int(np.sum(y == 0))
    n_arr = int(np.sum(y == 1))
    print(f"Dataset built: {len(y)} epochs (NO_ARRHYTHMIA={n_normal}, ARRHYTHMIA_SUSPECTED={n_arr})")

    clf = RandomForestClassifier(
        n_estimators=100,
        max_depth=6,
        min_samples_leaf=2,
        random_state=42,
        n_jobs=1,
    )

    n_splits = min(5, n_normal, n_arr)
    cv_scores = cross_val_score(
        clf,
        X,
        y,
        cv=StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=42),
        scoring="f1",
    )

    clf.fit(X, y)
    preds = clf.predict(X)
    train_acc = float(accuracy_score(y, preds))
    train_f1 = float(f1_score(y, preds))

    args.out_model.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(clf, args.out_model, compress=3)
    model_hash = compute_file_sha256(args.out_model)

    forest_path = args.out_model.with_name(f"{args.out_model.stem}_forest.json")
    forest_path.write_text(json.dumps(serialize_forest_json(clf), separators=(",", ":")), encoding="utf-8")
    forest_sha256 = compute_file_sha256(forest_path)

    importances = {
        name: round(float(imp), 4)
        for name, imp in zip(FEATURE_ORDER, clf.feature_importances_)
    }
    metadata: dict[str, Any] = {
        "model_ver": MODEL_VER,
        "model_file": str(args.out_model.name),
        "model_hash": model_hash,
        "forest_json_file": forest_path.name,
        "forest_json_sha256": forest_sha256,
        "trained_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "feature_order": FEATURE_ORDER,
        "feature_importances": importances,
        "dataset": {
            "total_epochs": int(len(y)),
            "no_arrhythmia_epochs": n_normal,
            "arrhythmia_epochs": n_arr,
        },
        "metrics": {
            "cv_f1_mean": round(float(np.mean(cv_scores)), 4),
            "cv_f1_std": round(float(np.std(cv_scores)), 4),
            "train_accuracy": round(train_acc, 4),
            "train_f1": round(train_f1, 4),
        },
    }
    meta_path = args.out_model.parent / "model_metadata.json"
    meta_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    if not args.no_sync_backend and BACKEND_MODEL_DIR.parent.exists() and args.out_model.parent.resolve() != BACKEND_MODEL_DIR.resolve():
        BACKEND_MODEL_DIR.mkdir(parents=True, exist_ok=True)
        for src in (args.out_model, forest_path, meta_path):
            (BACKEND_MODEL_DIR / src.name).write_bytes(src.read_bytes())

    print(f"\nSaved pinned model: {args.out_model}")
    print(f"SHA-256 model_hash: {model_hash}")
    print(f"{n_splits}-Fold CV F1: {metadata['metrics']['cv_f1_mean']} +/- {metadata['metrics']['cv_f1_std']}")
    print(f"Feature importances: {importances}")
    print("\nClassification Report (full fit):")
    print(classification_report(y, preds, target_names=["NO_ARRHYTHMIA", "ARRHYTHMIA_SUSPECTED"]))


if __name__ == "__main__":
    main()
