"""
AuraGuard v2.0 — Hardened Edge Telemetry Streamer (Issues #2 & #3)
Reads pre-extracted MIT-BIH JSON clips (mitdb/100 normal & mitdb/119 arrhythmia, 360 Hz MLII),
applies 0.5-40 Hz bandpass + DC removal, runs 30-200 BPM R-R plausibility guard,
computes 5x1s SHA-256 chunk_hashes + batch_merkle_root, runs edge HRV triage,
signs with K_device (Ed25519 / EdDSA), and POSTs TelemetryEpochPacket to /api/v1/ingest.
"""

from __future__ import annotations

import argparse
import json
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Sequence

import requests

from edge_sim.crypto import (
    DEFAULT_DEVICE_PRIV_KEY,
    DEFAULT_DEVICE_PUB_KEY,
    EPOCH_SAMPLES,
    compute_chunk_hashes,
    compute_merkle_root,
    ensure_device_keypair,
    sign_epoch_packet,
)
from edge_sim.signal_processing import (
    PREPROCESS_VER,
    SAMPLE_RATE_HZ,
    check_rr_plausibility,
    compute_edge_triage,
    detect_r_peaks,
    preprocess_ecg,
)

DEFAULT_DATA_DIR = Path(__file__).resolve().parent / "data"
DEFAULT_LAST_PACKET_PATH = DEFAULT_DATA_DIR / "last_valid_packet.json"


def utc_now_iso(dt: datetime | None = None) -> str:
    now = dt or datetime.now(timezone.utc)
    return now.strftime("%Y-%m-%dT%H:%M:%SZ")


def load_clip(record_id: str, data_dir: Path = DEFAULT_DATA_DIR) -> dict[str, Any]:
    clip_path = data_dir / f"mitdb_{record_id}.json"
    if not clip_path.exists():
        raise FileNotFoundError(
            f"Local MIT-BIH clip not found: {clip_path}. Run `python scripts/extract_mitbih.py` first."
        )
    with clip_path.open("r", encoding="utf-8") as f:
        return json.load(f)


def build_epoch_packet(
    raw_epoch_samples: Sequence[float],
    seq: int,
    session_id: str,
    priv_key,
    device_id: str = "wearable-ecg-001",
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Build and Ed25519-sign a Contract 1 TelemetryEpochPacket from 1,800 raw ECG samples."""
    if len(raw_epoch_samples) != EPOCH_SAMPLES:
        raise ValueError(f"Expected {EPOCH_SAMPLES} samples (5s @ 360Hz), got {len(raw_epoch_samples)}")

    filtered = preprocess_ecg(raw_epoch_samples, fs=SAMPLE_RATE_HZ)
    r_peaks = detect_r_peaks(filtered, fs=SAMPLE_RATE_HZ)
    rr_plaus = check_rr_plausibility(filtered, r_peaks=r_peaks, fs=SAMPLE_RATE_HZ)
    triage = compute_edge_triage(filtered, r_peaks=r_peaks, rr_plausibility=rr_plaus, fs=SAMPLE_RATE_HZ)

    chunk_hashes = compute_chunk_hashes(filtered)
    merkle_root = compute_merkle_root(chunk_hashes)

    end_dt = now_utc or datetime.now(timezone.utc)
    start_dt = end_dt - timedelta(seconds=5)

    packet: dict[str, Any] = {
        "device_id": device_id,
        "session_id": session_id,
        "seq": seq,
        "timestamp_utc": utc_now_iso(end_dt),
        "sample_rate_hz": SAMPLE_RATE_HZ,
        "channel": "MLII",
        "preprocess_ver": PREPROCESS_VER,
        "rr_plausibility": rr_plaus,
        "window_start_utc": utc_now_iso(start_dt),
        "window_end_utc": utc_now_iso(end_dt),
        "chunk_hashes": chunk_hashes,
        "batch_merkle_root": merkle_root,
        "edge_triage": triage,
        "samples": filtered,
        "signature": "",
    }
    packet["signature"] = sign_epoch_packet(packet, priv_key)
    return packet


def iter_epoch_slices(samples: Sequence[float]) -> list[list[float]]:
    n_epochs = len(samples) // EPOCH_SAMPLES
    return [list(samples[i * EPOCH_SAMPLES : (i + 1) * EPOCH_SAMPLES]) for i in range(n_epochs)]


def main() -> None:
    parser = argparse.ArgumentParser(description="AuraGuard v2.0 5-second ECG Edge Telemetry Streamer.")
    parser.add_argument(
        "--record",
        choices=["100", "119", "switch"],
        default="switch",
        help="Clip to stream: '100' (Normal), '119' (Arrhythmia), or 'switch' (100 -> 119 mid-demo).",
    )
    parser.add_argument(
        "--switch-after",
        type=int,
        default=3,
        help="In 'switch' mode, number of normal (100) epochs before switching to arrhythmia (119).",
    )
    parser.add_argument(
        "--endpoint",
        default="http://localhost:8000/api/v1/ingest",
        help="Ingest API endpoint URL.",
    )
    parser.add_argument(
        "--base-url",
        default="",
        help="Optional backend base URL (overrides --endpoint with <base-url>/api/v1/ingest).",
    )
    parser.add_argument("--device-id", default="wearable-ecg-001", help="Wearable device identifier.")
    parser.add_argument("--session-id", default="", help="Session ID (auto-generated if omitted).")
    parser.add_argument("--interval", type=float, default=5.0, help="Seconds between epochs (default: 5.0).")
    parser.add_argument("--count", type=int, default=6, help="Total epochs to send (0 = infinite loop).")
    parser.add_argument("--dry-run", action="store_true", help="Build & sign packets locally without POSTing.")
    parser.add_argument(
        "--save-last",
        type=Path,
        default=DEFAULT_LAST_PACKET_PATH,
        help="Path to save the latest valid signed packet for attack_sim.py.",
    )
    parser.add_argument(
        "--toggle-file",
        type=Path,
        default=None,
        help="Optional control file containing '100' or '119' to switch records live during demo.",
    )
    parser.add_argument("--priv-key", type=Path, default=DEFAULT_DEVICE_PRIV_KEY)
    parser.add_argument("--pub-key", type=Path, default=DEFAULT_DEVICE_PUB_KEY)
    args = parser.parse_args()

    priv_key, _ = ensure_device_keypair(args.priv_key, args.pub_key)
    endpoint = f"{args.base_url.rstrip('/')}/api/v1/ingest" if args.base_url else args.endpoint
    session_id = args.session_id or f"sess-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:4]}"

    normal_epochs = iter_epoch_slices(load_clip("100")["samples"])
    arrhythmia_epochs = iter_epoch_slices(load_clip("119")["samples"])

    print(
        f"[AuraGuard Streamer] device={args.device_id} session={session_id} "
        f"mode={args.record} switch_after={args.switch_after} dry_run={args.dry_run}"
    )

    seq = 1
    sent = 0
    while args.count == 0 or sent < args.count:
        active_record = args.record
        if args.toggle_file and args.toggle_file.exists():
            override = args.toggle_file.read_text(encoding="utf-8").strip()
            if override in ("100", "119"):
                active_record = override

        if active_record == "100":
            source_rec = "100"
            raw_slice = normal_epochs[(seq - 1) % len(normal_epochs)]
        elif active_record == "119":
            source_rec = "119"
            raw_slice = arrhythmia_epochs[(seq - 1) % len(arrhythmia_epochs)]
        else:
            if sent < args.switch_after:
                source_rec = "100"
                raw_slice = normal_epochs[sent % len(normal_epochs)]
            else:
                if sent == args.switch_after:
                    print(">>> [LIVE DEMO SWITCH] Transitioning stream: mitdb/100 (NORMAL) -> mitdb/119 (ARRHYTHMIA)")
                source_rec = "119"
                raw_slice = arrhythmia_epochs[(sent - args.switch_after) % len(arrhythmia_epochs)]

        packet = build_epoch_packet(
            raw_epoch_samples=raw_slice,
            seq=seq,
            session_id=session_id,
            priv_key=priv_key,
            device_id=args.device_id,
        )

        # Save latest valid signed packet for attack_sim.py
        if args.save_last:
            args.save_last.parent.mkdir(parents=True, exist_ok=True)
            args.save_last.write_text(json.dumps(packet), encoding="utf-8")

        triage = packet["edge_triage"]
        rr = packet["rr_plausibility"]
        summary = (
            f"seq={seq:02d} src=mitdb/{source_rec} triage={triage['flag']} "
            f"bpm={triage['estimated_bpm']} lead_ok={rr['lead_ok']} "
            f"merkle={packet['batch_merkle_root'][:12]}..."
        )

        if args.dry_run:
            print(f"[DRY-RUN] {summary} sig={packet['signature'][:16]}...")
        else:
            try:
                resp = requests.post(endpoint, json=packet, timeout=10)
                if resp.status_code == 200:
                    data = resp.json()
                    receipt = data.get("receipt", {})
                    print(
                        f"[POST 200 OK] {summary} -> record_id={data.get('record_id')} "
                        f"ai={receipt.get('prediction')} conf={receipt.get('confidence')} "
                        f"consistency={receipt.get('edge_consistency')} "
                        f"attr={receipt.get('attribution_indices')}"
                    )
                else:
                    print(f"[POST {resp.status_code}] {summary} -> {resp.text[:140]}")
            except requests.RequestException as exc:
                print(f"[ERROR] {summary} -> {exc}")

        seq += 1
        sent += 1
        if args.count == 0 or sent < args.count:
            time.sleep(max(0.0, args.interval))


if __name__ == "__main__":
    main()
