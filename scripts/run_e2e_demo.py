"""
AuraGuard v2.0 — End-to-End Integration & Live Demo Runner (Issues #9, #10)
Verifies offline resilience, timed 100 -> 119 ECG streaming, 4-mode attack cueing
against the FastAPI backend (/api/v1/ingest, /api/v1/debug/ml-only), HL7 FHIR R4
Provenance export, and RFC 9901 SD-JWT VC zero-PII QR verification + anti-replay.

Usage:
    python scripts/run_e2e_demo.py --base-url http://localhost:8000
    python scripts/run_e2e_demo.py --offline-check
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from edge_sim.attack_sim import (
    craft_mode1_replay,
    craft_mode2_stealth_fdi,
    craft_mode3_rate_warp,
    craft_mode4_naive_ml_ab,
    run_attack_suite,
)
from edge_sim.crypto import ensure_device_keypair, sign_epoch_packet, verify_epoch_signature, verify_merkle
from edge_sim.inference_helper import PinnedECGClassifier
from edge_sim.streamer import DEFAULT_LAST_PACKET_PATH, build_epoch_packet, iter_epoch_slices, load_clip


def run_offline_qa() -> dict[str, Any]:
    """Verify zero-Wi-Fi offline readiness and measure local edge pipeline timings."""
    t0 = time.perf_counter()
    priv_key, pub_key = ensure_device_keypair()
    clip_100 = load_clip("100")
    clip_119 = load_clip("119")
    clf = PinnedECGClassifier()

    t_pkt = time.perf_counter()
    pkt_norm = build_epoch_packet(clip_100["samples"][:1800], seq=1, session_id="sess-offline-qa", priv_key=priv_key)
    pkt_arr = build_epoch_packet(clip_119["samples"][:1800], seq=2, session_id="sess-offline-qa", priv_key=priv_key)
    epoch_ms = round((time.perf_counter() - t_pkt) * 1000.0 / 2.0, 2)

    assert verify_merkle(pkt_norm["samples"], pkt_norm["chunk_hashes"], pkt_norm["batch_merkle_root"])
    assert verify_epoch_signature(pkt_norm, pub_key)
    assert verify_merkle(pkt_arr["samples"], pkt_arr["chunk_hashes"], pkt_arr["batch_merkle_root"])
    assert verify_epoch_signature(pkt_arr, pub_key)

    t_inf = time.perf_counter()
    res_norm = clf.predict_epoch(pkt_norm["samples"], edge_triage_flag=pkt_norm["edge_triage"]["flag"])
    res_arr = clf.predict_epoch(pkt_arr["samples"], edge_triage_flag=pkt_arr["edge_triage"]["flag"])
    infer_ms = round((time.perf_counter() - t_inf) * 1000.0 / 2.0, 2)

    assert res_norm["prediction"] == "NO_ARRHYTHMIA"
    assert res_arr["prediction"] == "ARRHYTHMIA_SUSPECTED"

    # Verify all 4 attack payloads craft cleanly offline
    m1 = craft_mode1_replay(pkt_norm)
    m2 = craft_mode2_stealth_fdi(pkt_norm, priv_key)
    m3 = craft_mode3_rate_warp(pkt_norm, priv_key)
    m4 = craft_mode4_naive_ml_ab(pkt_norm, priv_key)
    assert m1["seq"] == pkt_norm["seq"]
    assert not verify_merkle(m2["samples"], m2["chunk_hashes"], m2["batch_merkle_root"])
    assert verify_epoch_signature(m3, pub_key)
    assert not verify_merkle(m4["samples"], m4["chunk_hashes"], m4["batch_merkle_root"])

    total_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    summary = {
        "offline_ready": True,
        "clips_verified": ["mitdb_100.json", "mitdb_119.json"],
        "model_ver": clf.model_ver,
        "model_hash": clf.model_hash,
        "avg_epoch_build_sign_ms": epoch_ms,
        "avg_rf_inference_ms": infer_ms,
        "total_qa_ms": total_ms,
    }
    print(f"[OFFLINE QA PASSED] {json.dumps(summary)}")
    return summary


def run_rehearsal(base_url: str, switch_after: int = 2, total_epochs: int = 4) -> dict[str, Any]:
    t_start = time.perf_counter()
    base = base_url.rstrip("/")
    priv_key, _ = ensure_device_keypair()

    # 1. Health check
    health_resp = requests.get(f"{base}/health", timeout=10)
    health_resp.raise_for_status()
    health = health_resp.json()
    print(
        f"[1/5 HEALTH] status={health.get('status')} model={health.get('model_ver')} "
        f"model_hash={str(health.get('model_hash', ''))[:12]}... "
        f"sbom={str(health.get('sbom_sha256', ''))[:12]}..."
    )

    # 2. Live 100 -> 119 switch stream
    session_id = f"sess-e2e-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6]}"
    normal_epochs = iter_epoch_slices(load_clip("100")["samples"])
    arrhythmia_epochs = iter_epoch_slices(load_clip("119")["samples"])

    print(f"\n[2/5 LIVE STREAM] session={session_id} (mitdb/100 x{switch_after} -> mitdb/119 x{total_epochs - switch_after})")
    record_ids: list[str] = []
    normal_packet: dict[str, Any] | None = None

    for idx in range(total_epochs):
        seq = idx + 1
        if idx < switch_after:
            src = "100"
            raw_slice = normal_epochs[idx % len(normal_epochs)]
        else:
            if idx == switch_after:
                print("  >>> Switching live telemetry: mitdb/100 (NORMAL) -> mitdb/119 (ARRHYTHMIA)")
            src = "119"
            raw_slice = arrhythmia_epochs[(idx - switch_after) % len(arrhythmia_epochs)]

        pkt = build_epoch_packet(
            raw_epoch_samples=raw_slice,
            seq=seq,
            session_id=session_id,
            priv_key=priv_key,
        )
        resp = requests.post(f"{base}/api/v1/ingest", json=pkt, timeout=10)
        assert resp.status_code == 200, f"Expected 200 OK on seq={seq}, got {resp.status_code}: {resp.text}"
        data = resp.json()
        receipt = data["receipt"]
        record_ids.append(data["record_id"])

        if src == "100" and normal_packet is None:
            normal_packet = pkt

        print(
            f"  [200 OK] seq={seq:02d} src=mitdb/{src} record_id={data['record_id']} "
            f"edge={pkt['edge_triage']['flag']} central={receipt['prediction']} "
            f"conf={receipt['confidence']} consistency={receipt['edge_consistency']} "
            f"attr={receipt['attribution_indices']}"
        )

    assert normal_packet is not None

    # 3. 4-Mode Attack Suite
    print("\n[3/5 4-MODE ATTACK SUITE]")
    attack_pkt = dict(normal_packet)
    attack_pkt["seq"] = total_epochs  # Mode 1 resends seq=4 (<= 4 -> 409); Modes 2-4 use seq=5,6,7
    attack_pkt["signature"] = sign_epoch_packet(attack_pkt, priv_key)
    DEFAULT_LAST_PACKET_PATH.parent.mkdir(parents=True, exist_ok=True)
    DEFAULT_LAST_PACKET_PATH.write_text(json.dumps(attack_pkt), encoding="utf-8")

    attack_results = run_attack_suite(
        mode="all",
        base_url=base,
        packet_path=DEFAULT_LAST_PACKET_PATH,
        seed_valid_first=False,
    )
    assert attack_results["replay"]["status"] == 409
    assert attack_results["fdi"]["status"] == 422
    assert attack_results["rate-warp"]["status"] == 408
    assert attack_results["naive-ml"]["ml_only"]["status"] == 200
    ml_json = json.loads(attack_results["naive-ml"]["ml_only"]["body"])
    assert ml_json["crypto_checked"] is False
    assert ml_json["prediction"] == "NO_ARRHYTHMIA"
    assert attack_results["naive-ml"]["crypto_gate"]["status"] == 422

    # 4. FHIR R4 Provenance check
    print("\n[4/5 FHIR R4 PROVENANCE & VAULT CHECK]")
    target_rec = record_ids[0]
    fhir_resp = requests.get(f"{base}/api/v1/records/{target_rec}/fhir", timeout=10)
    assert fhir_resp.status_code == 200, f"FHIR failed: {fhir_resp.status_code} {fhir_resp.text}"
    fhir_bundle = fhir_resp.json()
    resource_types = [e["resource"]["resourceType"] for e in fhir_bundle.get("entry", [])]
    print(f"  [200 OK] GET /api/v1/records/{target_rec}/fhir -> Bundle entries={resource_types}")

    # 5. RFC 9901 SD-JWT VC Zero-PII QR + Anti-Replay check
    print("\n[5/5 RFC 9901 SD-JWT VC ZERO-PII QR & ANTI-REPLAY]")
    ch_resp = requests.post(f"{base}/api/v1/challenge", json={"aud": "verifier-demo"}, timeout=10)
    assert ch_resp.status_code == 200
    ch = ch_resp.json()

    pres_resp = requests.post(
        f"{base}/api/v1/present",
        json={"record_id": target_rec, "nonce": ch["nonce"], "aud": ch["aud"]},
        timeout=10,
    )
    assert pres_resp.status_code == 200
    pres = pres_resp.json()

    ver1 = requests.post(
        f"{base}/api/v1/verify",
        json={"vp": pres["sd_jwt_compact"], "nonce": ch["nonce"], "aud": ch["aud"]},
        timeout=10,
    ).json()
    assert ver1["verified"] is True and ver1["status_code"] == "PASS"
    assert ver1["pii_exposed"] is False and ver1["issuer_callback_made"] is False

    ver2 = requests.post(
        f"{base}/api/v1/verify",
        json={"vp": pres["sd_jwt_compact"], "nonce": ch["nonce"], "aud": ch["aud"]},
        timeout=10,
    ).json()
    assert ver2["verified"] is False and ver2["status_code"] == "NONCE_USED_OR_EXPIRED"

    elapsed_sec = round(time.perf_counter() - t_start, 2)
    print(
        f"  [PASS] First QR verify: status={ver1['status_code']} pii_exposed={ver1['pii_exposed']} "
        f"issuer_callback={ver1['issuer_callback_made']} latency={ver1.get('verify_latency_ms')}ms"
    )
    print(f"  [BLOCKED] Screenshot replay verify: status={ver2['status_code']} verified={ver2['verified']}")
    print(f"\n=== END-TO-END DEMO REHEARSAL PASSED ({elapsed_sec}s) ===")

    return {
        "health": health,
        "record_ids": record_ids,
        "attack_results": attack_results,
        "fhir_resources": resource_types,
        "sd_jwt_first": ver1,
        "sd_jwt_replay": ver2,
        "elapsed_sec": elapsed_sec,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="AuraGuard v2.0 E2E Demo Runner & Offline QA (Issues #9, #10).")
    parser.add_argument("--base-url", default="http://localhost:8000", help="Backend base URL.")
    parser.add_argument("--switch-after", type=int, default=2, help="Normal (100) epochs before switching to 119.")
    parser.add_argument("--total-epochs", type=int, default=4, help="Total epochs to stream.")
    parser.add_argument("--offline-check", action="store_true", help="Run zero-network offline QA check only.")
    args = parser.parse_args()

    if args.offline_check:
        run_offline_qa()
    else:
        run_offline_qa()
        print("")
        run_rehearsal(args.base_url, switch_after=args.switch_after, total_epochs=args.total_epochs)


if __name__ == "__main__":
    main()
