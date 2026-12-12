"""
AuraGuard v2.0 — 4-Mode Live Demo Attack Suite (Issue #12)
Grounded in IoMT-SecAlarmBench (arXiv:2608.26416v2):

  Mode 1 (replay)    : Exact Replay -> Resends last valid packet unchanged -> HTTP 409 REPLAY_DETECTED
  Mode 2 (fdi)       : Stealth In-Range FDI -> Bumps seq, injects plausible +0.35 mV beat delta
                       into samples without matching Merkle root -> HTTP 422 MERKLE_MISMATCH
  Mode 3 (rate-warp) : Rate-Warp / Stale Timestamp -> Shifts timestamp_utc -180s -> HTTP 408 STALE_TIMESTAMP
  Mode 4 (naive-ml)  : Naive-ML vs. Crypto-Gate A/B Proof -> Posts stealth FDI packet to
                       POST /api/v1/debug/ml-only (Naive ML predicts NO_ARRHYTHMIA!) vs.
                       POST /api/v1/ingest (blocked deterministically at Tier 2 BEFORE inference!)
"""

from __future__ import annotations

import argparse
import copy
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests

from edge_sim.crypto import (
    DEFAULT_DEVICE_PRIV_KEY,
    DEFAULT_DEVICE_PUB_KEY,
    ensure_device_keypair,
    sign_epoch_packet,
)
from edge_sim.streamer import DEFAULT_LAST_PACKET_PATH, build_epoch_packet, load_clip, utc_now_iso


def craft_mode1_replay(base_packet: dict[str, Any]) -> dict[str, Any]:
    """Mode 1: Exact Replay — resend last valid captured packet completely unchanged."""
    return copy.deepcopy(base_packet)


def craft_mode2_stealth_fdi(base_packet: dict[str, Any], priv_key, delta_mv: float = 0.35) -> dict[str, Any]:
    """
    Mode 2: Stealth In-Range False Data Injection (FDI).
    Bumps seq and refreshes timestamp/signature over the original batch_merkle_root,
    while subtly injecting +0.35 mV into physiological beat samples (keeping values in-range).
    Tier 2 catches this deterministically via 5x1s SHA-256 Merkle recomputation -> 422 MERKLE_MISMATCH.
    """
    pkt = copy.deepcopy(base_packet)
    pkt["seq"] = int(pkt["seq"]) + 1
    now_dt = datetime.now(timezone.utc)
    pkt["timestamp_utc"] = utc_now_iso(now_dt)
    pkt["window_end_utc"] = utc_now_iso(now_dt)
    pkt["window_start_utc"] = utc_now_iso(now_dt - timedelta(seconds=5))

    # Inject plausible +0.35 mV stealth delta into a 40-sample beat window in chunk 2
    samples = list(pkt["samples"])
    for idx in range(720, 760):
        samples[idx] = round(float(samples[idx]) + delta_mv, 4)
    pkt["samples"] = samples

    # Re-sign header with K_device so signature passes and Merkle guard specifically fires 422
    pkt["signature"] = sign_epoch_packet(pkt, priv_key)
    return pkt


def craft_mode3_rate_warp(base_packet: dict[str, Any], priv_key, shift_sec: int = -180) -> dict[str, Any]:
    """
    Mode 3: Rate-Warp / Stale Timestamp (-180s).
    Bumps seq and shifts timestamp_utc by -180 seconds to simulate delayed replay / alarm cadence warp.
    Tier 2 enforces abs(server_utc - timestamp_utc) <= 30s -> 408 STALE_TIMESTAMP.
    """
    pkt = copy.deepcopy(base_packet)
    pkt["seq"] = int(pkt["seq"]) + 2
    stale_dt = datetime.now(timezone.utc) + timedelta(seconds=shift_sec)
    pkt["timestamp_utc"] = utc_now_iso(stale_dt)
    pkt["window_end_utc"] = utc_now_iso(stale_dt)
    pkt["window_start_utc"] = utc_now_iso(stale_dt - timedelta(seconds=5))
    pkt["signature"] = sign_epoch_packet(pkt, priv_key)
    return pkt


def craft_mode4_naive_ml_ab(base_packet: dict[str, Any], priv_key) -> dict[str, Any]:
    """
    Mode 4: Naive-ML Bypass A/B Payload.
    Starts from a valid normal epoch and injects a subtle in-range +0.35 mV FDI perturbation
    that preserves normal-looking HRV/morphology (fooling ML-only into predicting NO_ARRHYTHMIA)
    while violating the SHA-256 Merkle commitment at /api/v1/ingest -> 422 MERKLE_MISMATCH.
    """
    pkt = craft_mode2_stealth_fdi(base_packet, priv_key, delta_mv=0.35)
    pkt["seq"] = int(base_packet["seq"]) + 3
    pkt["signature"] = sign_epoch_packet(pkt, priv_key)
    return pkt


def post_json(url: str, payload: dict[str, Any]) -> tuple[int, str]:
    try:
        resp = requests.post(url, json=payload, timeout=10)
        return resp.status_code, resp.text
    except requests.RequestException as exc:
        return 0, f"CONNECTION_ERROR: {exc}"


def load_or_bootstrap_base_packet(packet_path: Path, priv_key) -> dict[str, Any]:
    if packet_path.exists():
        return json.loads(packet_path.read_text(encoding="utf-8"))
    # Fallback: build a fresh valid normal epoch from cached mitdb/100
    clip = load_clip("100")
    return build_epoch_packet(
        raw_epoch_samples=clip["samples"][:1800],
        seq=1,
        session_id="sess-attack-demo",
        priv_key=priv_key,
    )


def run_attack_suite(
    mode: str,
    base_url: str,
    packet_path: Path = DEFAULT_LAST_PACKET_PATH,
    priv_path: Path = DEFAULT_DEVICE_PRIV_KEY,
    pub_path: Path = DEFAULT_DEVICE_PUB_KEY,
    seed_valid_first: bool = False,
) -> dict[str, Any]:
    priv_key, _ = ensure_device_keypair(priv_path, pub_path)
    base_packet = load_or_bootstrap_base_packet(packet_path, priv_key)

    ingest_url = f"{base_url.rstrip('/')}/api/v1/ingest"
    ml_only_url = f"{base_url.rstrip('/')}/api/v1/debug/ml-only"

    results: dict[str, Any] = {}

    if seed_valid_first:
        code, body = post_json(ingest_url, base_packet)
        print(f"[SEED] Valid baseline epoch seq={base_packet['seq']} -> HTTP {code} {body[:100]}")
        results["seed"] = {"status": code, "body": body}

    modes = ["replay", "fdi", "rate-warp", "naive-ml"] if mode == "all" else [mode]

    for m in modes:
        if m == "replay":
            pkt = craft_mode1_replay(base_packet)
            code, body = post_json(ingest_url, pkt)
            print(f"\n[MODE 1: EXACT REPLAY] seq={pkt['seq']} -> HTTP {code} (expected 409 REPLAY_DETECTED)")
            print(f"  Response: {body[:160]}")
            results["replay"] = {"status": code, "expected": 409, "body": body}

        elif m == "fdi":
            pkt = craft_mode2_stealth_fdi(base_packet, priv_key)
            code, body = post_json(ingest_url, pkt)
            print(f"\n[MODE 2: STEALTH IN-RANGE FDI (+0.35 mV)] seq={pkt['seq']} -> HTTP {code} (expected 422 MERKLE_MISMATCH)")
            print(f"  Response: {body[:160]}")
            results["fdi"] = {"status": code, "expected": 422, "body": body}

        elif m == "rate-warp":
            pkt = craft_mode3_rate_warp(base_packet, priv_key, shift_sec=-180)
            code, body = post_json(ingest_url, pkt)
            print(f"\n[MODE 3: RATE-WARP / STALE TIMESTAMP (-180s)] seq={pkt['seq']} -> HTTP {code} (expected 408 STALE_TIMESTAMP)")
            print(f"  Response: {body[:160]}")
            results["rate-warp"] = {"status": code, "expected": 408, "body": body}

        elif m == "naive-ml":
            pkt = craft_mode4_naive_ml_ab(base_packet, priv_key)
            ml_code, ml_body = post_json(ml_only_url, pkt)
            gate_code, gate_body = post_json(ingest_url, pkt)
            print("\n[MODE 4: NAIVE-ML vs. CRYPTO-GATE A/B PROOF (arXiv:2608.26416v2)]")
            print(f"  A) Naive-ML (/api/v1/debug/ml-only) -> HTTP {ml_code} | {ml_body[:160]}")
            print(f"  B) Crypto-Gate (/api/v1/ingest)     -> HTTP {gate_code} | {gate_body[:160]}")
            results["naive-ml"] = {
                "ml_only": {"status": ml_code, "body": ml_body},
                "crypto_gate": {"status": gate_code, "expected": 422, "body": gate_body},
            }

    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="AuraGuard v2.0 4-Mode Attack Simulator (IoMT-SecAlarmBench).")
    parser.add_argument(
        "--mode",
        choices=["replay", "fdi", "rate-warp", "naive-ml", "all"],
        default="all",
        help="Attack mode to execute (default: all).",
    )
    parser.add_argument(
        "--base-url",
        default="http://localhost:8000",
        help="Backend base URL (default: http://localhost:8000).",
    )
    parser.add_argument(
        "--packet-file",
        type=Path,
        default=DEFAULT_LAST_PACKET_PATH,
        help="Path to last captured valid TelemetryEpochPacket JSON.",
    )
    parser.add_argument(
        "--seed-valid",
        action="store_true",
        help="POST the valid baseline packet first so Mode 1 replay is guaranteed to trigger 409.",
    )
    args = parser.parse_args()

    run_attack_suite(
        mode=args.mode,
        base_url=args.base_url,
        packet_path=args.packet_file,
        seed_valid_first=args.seed_valid,
    )


if __name__ == "__main__":
    main()
