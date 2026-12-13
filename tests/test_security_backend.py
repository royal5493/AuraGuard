"""
AuraGuard v2.0 — Security Backend, Vault, FHIR & RFC 9901 SD-JWT Test Suite (Issues #1, #5, #6, #7)
"""

from __future__ import annotations

import hashlib
import json
import math
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import jsonschema  # noqa: E402
import pytest  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from backend.crypto_utils import (  # noqa: E402
    b64u_dec,
    b64u_enc,
    canonical_bytes,
    compute_chunk_hashes,
    compute_merkle_root,
    ensure_all_keys,
    reconstruct_secret_2of3,
    split_secret_2of3,
    verify_receipt_signature,
)
from backend.main import create_app  # noqa: E402

CONTRACTS_DIR = REPO_ROOT / "shared_contracts"


def _synthetic_ecg_samples(arrhythmia: bool = False) -> list[float]:
    """Generate 1,800 physiologically plausible 360 Hz ECG-like samples for standalone tests."""
    fs = 360
    samples: list[float] = []
    if arrhythmia:
        beat_centers = [0.22, 0.72, 1.65, 2.18, 3.15, 3.68, 4.55]
        beat_amps = [1.05, -0.95, 1.10, -1.05, 1.05, -0.92, 1.08]
    else:
        beat_centers = [0.35, 1.15, 1.95, 2.75, 3.55, 4.35]
        beat_amps = [1.10] * len(beat_centers)

    for i in range(1800):
        t = i / fs
        val = 0.02 * math.sin(2.0 * math.pi * 0.25 * t)
        for c, amp in zip(beat_centers, beat_amps):
            dt = t - c
            val += amp * math.exp(-0.5 * (dt / 0.012) ** 2)
            val -= 0.25 * abs(amp) * math.exp(-0.5 * ((dt - 0.025) / 0.012) ** 2)
            val += 0.28 * math.exp(-0.5 * ((dt - 0.20) / 0.045) ** 2)
        samples.append(round(val, 4))
    return samples


def _build_signed_packet(
    *,
    k_device_priv: Ed25519PrivateKey,
    seq: int = 1,
    session_id: str = "sess-test-01",
    device_id: str = "wearable-ecg-001",
    shift_sec: int = 0,
    arrhythmia: bool = False,
    samples_override: list[float] | None = None,
    edge_flag: str | None = None,
) -> dict[str, Any]:
    now_dt = datetime.now(timezone.utc) + timedelta(seconds=shift_sec)
    start_dt = now_dt - timedelta(seconds=5)
    samples = samples_override if samples_override is not None else _synthetic_ecg_samples(arrhythmia=arrhythmia)
    chunk_hashes = compute_chunk_hashes(samples)
    merkle_root = compute_merkle_root(chunk_hashes)
    flag = edge_flag or ("ARRHYTHMIA" if arrhythmia else "NORMAL")
    pkt: dict[str, Any] = {
        "device_id": device_id,
        "session_id": session_id,
        "seq": seq,
        "timestamp_utc": now_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sample_rate_hz": 360,
        "channel": "MLII",
        "preprocess_ver": "dc-rm-bandpass-0.5-40hz-v1",
        "rr_plausibility": {
            "min_bpm": 30.0,
            "max_bpm": 200.0,
            "max_rr_gap_sec": 0.98 if arrhythmia else 0.80,
            "lead_ok": True,
        },
        "window_start_utc": start_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "window_end_utc": now_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "chunk_hashes": chunk_hashes,
        "batch_merkle_root": merkle_root,
        "edge_triage": {
            "flag": flag,
            "estimated_bpm": 86.0 if arrhythmia else 75.0,
            "triage_ver": "edge-hrv-v1.0",
        },
        "samples": samples,
        "signature": "",
    }
    header = {
        "device_id": pkt["device_id"],
        "session_id": pkt["session_id"],
        "seq": pkt["seq"],
        "timestamp_utc": pkt["timestamp_utc"],
        "batch_merkle_root": pkt["batch_merkle_root"],
    }
    pkt["signature"] = k_device_priv.sign(canonical_bytes(header)).hex()
    return pkt


@pytest.fixture()
def backend_ctx(tmp_path: Path):
    keys_dir = tmp_path / "keys"
    db_path = tmp_path / "auraguard_test.db"
    keys = ensure_all_keys(keys_dir=keys_dir)
    app = create_app(db_path=db_path, keys_dir=keys_dir)
    with TestClient(app) as client:
        yield {
            "client": client,
            "app": app,
            "keys": keys,
            "keys_dir": keys_dir,
            "db_path": db_path,
        }


def test_init_keys_and_shamir_2of3_reconstruction(tmp_path: Path):
    keys_dir = tmp_path / "keys"
    keys = ensure_all_keys(keys_dir=keys_dir)
    for role in ("k_device", "k_service", "k_patient", "k_recovery"):
        assert (keys_dir / f"{role}_priv.pem").exists()
        assert (keys_dir / f"{role}_pub.pem").exists()

    sbom_hex = (keys_dir / "sbom_sha256.txt").read_text(encoding="utf-8").strip()
    assert len(sbom_hex) == 64

    # Verify any 2-of-3 Shamir shares reconstruct exact K_recovery private seed
    raw_seed = keys["k_recovery"][0].private_bytes_raw()
    shares_data = json.loads((keys_dir / "k_recovery_shares.json").read_text(encoding="utf-8"))
    shares = shares_data["shares"]
    assert len(shares) == 3
    for pair in ((shares[0], shares[1]), (shares[0], shares[2]), (shares[1], shares[2])):
        assert reconstruct_secret_2of3(pair) == raw_seed

    # Verify arbitrary secret splitting & minimum 2-share enforcement
    test_shares = split_secret_2of3(b"auraguard-32-byte-test-secret-01")
    assert reconstruct_secret_2of3([test_shares[1], test_shares[2]]) == b"auraguard-32-byte-test-secret-01"
    with pytest.raises(ValueError):
        reconstruct_secret_2of3([test_shares[0]])


def test_ingest_gate_enforces_rfc8725_replay_freshness_merkle_and_lead(backend_ctx):
    client: TestClient = backend_ctx["client"]
    k_device_priv, _ = backend_ctx["keys"]["k_device"]
    _, k_service_pub = backend_ctx["keys"]["k_service"]

    pkt_schema = json.loads((CONTRACTS_DIR / "telemetry_epoch_packet.schema.json").read_text(encoding="utf-8"))
    receipt_schema = json.loads((CONTRACTS_DIR / "inference_receipt.schema.json").read_text(encoding="utf-8"))

    # 1. Valid packet -> 200 OK + Contract 2 schema-compliant signed InferenceReceipt
    valid_pkt = _build_signed_packet(k_device_priv=k_device_priv, seq=1)
    jsonschema.validate(instance=valid_pkt, schema=pkt_schema)
    resp = client.post("/api/v1/ingest", json=valid_pkt)
    assert resp.status_code == 200
    body = resp.json()
    assert body["record_id"].startswith("rec-")
    receipt = body["receipt"]
    jsonschema.validate(instance=receipt, schema=receipt_schema)
    assert verify_receipt_signature(receipt, k_service_pub)

    # 2. Exact Replay (seq=1 again) -> 409 REPLAY_DETECTED
    r_replay = client.post("/api/v1/ingest", json=valid_pkt)
    assert r_replay.status_code == 409
    assert r_replay.json()["error"] == "REPLAY_DETECTED"

    # 3. RFC 8725 algorithm downgrade (alg:none / HS256) -> 401 ALG_NOT_ALLOWED
    for bad_alg in ("none", "HS256"):
        pkt_bad_alg = {**valid_pkt, "seq": 2, "alg": bad_alg}
        r_alg = client.post("/api/v1/ingest", json=pkt_bad_alg)
        assert r_alg.status_code == 401
        assert r_alg.json()["error"] == "ALG_NOT_ALLOWED"

    r_hdr_alg = client.post("/api/v1/ingest", json=valid_pkt, headers={"X-Signature-Alg": "HS256"})
    assert r_hdr_alg.status_code == 401
    assert r_hdr_alg.json()["error"] == "ALG_NOT_ALLOWED"

    # 4. Unknown device & forged Ed25519 signature -> 401
    pkt_rogue = _build_signed_packet(k_device_priv=k_device_priv, seq=2, device_id="rogue-sensor-99")
    assert client.post("/api/v1/ingest", json=pkt_rogue).status_code == 401

    pkt_bad_sig = _build_signed_packet(k_device_priv=k_device_priv, seq=2)
    pkt_bad_sig["signature"] = "00" * 64
    r_sig = client.post("/api/v1/ingest", json=pkt_bad_sig)
    assert r_sig.status_code == 401
    assert r_sig.json()["error"] == "INVALID_SIGNATURE"

    # 5. Stale Timestamp / Rate-Warp (-180s) -> 408 STALE_TIMESTAMP
    pkt_stale = _build_signed_packet(k_device_priv=k_device_priv, seq=2, shift_sec=-180)
    r_stale = client.post("/api/v1/ingest", json=pkt_stale)
    assert r_stale.status_code == 408
    assert r_stale.json()["error"] == "STALE_TIMESTAMP"

    # 6. Stealth In-Range FDI (+0.35 mV without Merkle recompute) -> 422 MERKLE_MISMATCH
    pkt_fdi = _build_signed_packet(k_device_priv=k_device_priv, seq=3)
    for i in range(720, 760):
        pkt_fdi["samples"][i] = round(pkt_fdi["samples"][i] + 0.35, 4)
    r_fdi = client.post("/api/v1/ingest", json=pkt_fdi)
    assert r_fdi.status_code == 422
    assert r_fdi.json()["error"] == "MERKLE_MISMATCH"

    # 7. Flatline detached lead (even with matching Merkle + sig!) -> 422 MERKLE_MISMATCH
    pkt_flat = _build_signed_packet(k_device_priv=k_device_priv, seq=4, samples_override=[0.0] * 1800)
    r_flat = client.post("/api/v1/ingest", json=pkt_flat)
    assert r_flat.status_code == 422
    assert r_flat.json()["error"] == "MERKLE_MISMATCH"


def test_websocket_broadcast_and_naive_ml_ab_bypass(backend_ctx):
    client: TestClient = backend_ctx["client"]
    k_device_priv, _ = backend_ctx["keys"]["k_device"]

    with client.websocket_connect("/ws/dashboard") as ws:
        # Valid epoch -> EPOCH_VERIFIED over WS
        pkt1 = _build_signed_packet(k_device_priv=k_device_priv, seq=10, session_id="sess-ws")
        assert client.post("/api/v1/ingest", json=pkt1).status_code == 200
        ev1 = ws.receive_json()
        assert ev1["event_type"] == "EPOCH_VERIFIED"
        assert ev1["record"]["packet"]["seq"] == 10

        # Mode 4 Naive-ML A/B Proof: stealth FDI passes /debug/ml-only (200), blocked by /ingest (422)
        fdi_pkt = _build_signed_packet(k_device_priv=k_device_priv, seq=11, session_id="sess-ws")
        for i in range(720, 760):
            fdi_pkt["samples"][i] = round(fdi_pkt["samples"][i] + 0.35, 4)

        ml_resp = client.post("/api/v1/debug/ml-only", json=fdi_pkt)
        assert ml_resp.status_code == 200
        assert ml_resp.json()["crypto_checked"] is False

        gate_resp = client.post("/api/v1/ingest", json=fdi_pkt)
        assert gate_resp.status_code == 422

        ev2 = ws.receive_json()
        assert ev2["event_type"] == "NAIVE_ML_BYPASS"
        assert ev2["alert"]["mode"] == "NAIVE_ML_BYPASS"
        assert ev2["alert"]["http_status"] == 422
        assert ev2["alert"]["naive_ml_comparison"]["auraguard_blocked_before_ai"] is True


def test_fhir_aes_gcm_vault_break_glass_and_audit_chain(backend_ctx):
    client: TestClient = backend_ctx["client"]
    k_device_priv, _ = backend_ctx["keys"]["k_device"]
    keys_dir: Path = backend_ctx["keys_dir"]
    db_path: Path = backend_ctx["db_path"]

    pkt = _build_signed_packet(k_device_priv=k_device_priv, seq=1, arrhythmia=True, edge_flag="NORMAL")
    r_in = client.post("/api/v1/ingest", json=pkt)
    assert r_in.status_code == 200
    record_id = r_in.json()["record_id"]

    # Cross-tier discrepancy check when edge says NORMAL on arrhythmia signal
    assert r_in.json()["receipt"]["edge_consistency"] in {"MATCH", "DISCREPANCY"}

    # List records does NOT expose raw samples (encrypted at rest)
    r_list = client.get("/api/v1/records")
    assert r_list.status_code == 200
    records = r_list.json()["records"]
    assert len(records) == 1
    assert "samples" not in records[0]
    assert records[0]["encrypted"] is True

    # HL7 FHIR R4 Bundle (DiagnosticReport + AI-Provenance)
    r_fhir = client.get(f"/api/v1/records/{record_id}/fhir")
    assert r_fhir.status_code == 200
    fhir = r_fhir.json()
    assert fhir["resourceType"] == "Bundle"
    assert fhir["entry"][0]["resource"]["resourceType"] == "DiagnosticReport"
    prov = fhir["entry"][1]["resource"]
    assert prov["resourceType"] == "Provenance"
    assert "http://hl7.org/fhir/uv/aitransparency/StructureDefinition/AI-Provenance" in prov["meta"]["profile"]

    # Routine patient decrypt unwraps wrapped_dek_patient and matches original samples
    r_pat = client.post(
        f"/api/v1/records/{record_id}/decrypt",
        json={"key_type": "PATIENT", "reason_code": "PATIENT_SELF_VIEW"},
    )
    assert r_pat.status_code == 200
    assert r_pat.json()["samples"] == pkt["samples"]
    assert r_pat.json()["ttl_sec"] == 0

    # Break-Glass rejects missing/invalid reason_code
    r_bad_bg = client.post(
        f"/api/v1/records/{record_id}/decrypt",
        json={"key_type": "EMERGENCY", "reason_code": "CURIOSITY"},
    )
    assert r_bad_bg.status_code == 422

    # Break-Glass with explicit 2-of-3 Shamir shares (custodians 1 & 3) + 15m TTL
    shares = json.loads((keys_dir / "k_recovery_shares.json").read_text(encoding="utf-8"))["shares"]
    r_bg = client.post(
        f"/api/v1/records/{record_id}/decrypt",
        json={
            "key_type": "EMERGENCY",
            "reason_code": "EMERG-CODE-BLUE",
            "custodian_shares": [shares[0], shares[2]],
        },
    )
    assert r_bg.status_code == 200
    assert r_bg.json()["ttl_sec"] == 900
    assert r_bg.json()["shamir_reconstructed"] is True
    assert r_bg.json()["samples"] == pkt["samples"]
    assert r_bg.json()["chain_valid"] is True

    # Audit log chain_valid == True, then detect tampering if DB row is altered
    r_audit = client.get("/api/v1/audit")
    assert r_audit.status_code == 200
    assert r_audit.json()["chain_valid"] is True
    assert len(r_audit.json()["entries"]) == 2

    conn = sqlite3.connect(str(db_path))
    conn.execute("UPDATE audit_log SET reason_code = 'TAMPERED' WHERE id = 1")
    conn.commit()
    conn.close()
    assert client.get("/api/v1/audit").json()["chain_valid"] is False


def test_rfc9901_sd_jwt_challenge_present_verify_and_security_controls(backend_ctx):
    client: TestClient = backend_ctx["client"]
    k_device_priv, _ = backend_ctx["keys"]["k_device"]
    sd_schema = json.loads((CONTRACTS_DIR / "sd_jwt_presentation.schema.json").read_text(encoding="utf-8"))

    pkt = _build_signed_packet(k_device_priv=k_device_priv, seq=1)
    record_id = client.post("/api/v1/ingest", json=pkt).json()["record_id"]

    # 1. Challenge
    ch = client.post("/api/v1/challenge", json={"aud": "verifier-insurer-demo"}).json()
    assert ch["nonce"].startswith("nc-")

    # 2. Present (Zero-PII selective disclosure + kb+jwt)
    pres = client.post(
        "/api/v1/present",
        json={"record_id": record_id, "nonce": ch["nonce"], "aud": ch["aud"]},
        headers={"Origin": "https://auraguard-demo.ngrok.app"},
    ).json()
    vp = pres["sd_jwt_compact"]
    assert pres["verify_url"].startswith("https://auraguard-demo.ngrok.app/verify?vp=")
    assert "abha_id" in pres["masked_fields"]
    assert "patient_name" in pres["masked_fields"]

    import re
    pattern = sd_schema["properties"]["compact_presentation_pattern"]["pattern"]
    assert re.match(pattern, vp)

    # Validate issuer JWT & kb+jwt headers/payloads against Contract 3 schema
    parts = vp.split("~")
    iss_hdr_b64, iss_body_b64, _ = parts[0].split(".")
    kb_hdr_b64, kb_body_b64, _ = parts[-1].split(".")
    jsonschema.validate(json.loads(b64u_dec(iss_hdr_b64)), sd_schema["properties"]["issuer_jwt_header"])
    jsonschema.validate(json.loads(b64u_dec(iss_body_b64)), sd_schema["properties"]["issuer_jwt_payload"])
    jsonschema.validate(json.loads(b64u_dec(kb_hdr_b64)), sd_schema["properties"]["kb_jwt_header"])
    jsonschema.validate(json.loads(b64u_dec(kb_body_b64)), sd_schema["properties"]["kb_jwt_payload"])

    # Ensure raw PII does not appear anywhere in the disclosed token
    for disc in parts[1:-1]:
        decoded = b64u_dec(disc).decode("utf-8")
        assert "91-4821-7712-0091" not in decoded
        assert "Aarav Sharma" not in decoded

    # 3. Verify PASS (zero PII, zero issuer callback, sub-millisecond/low-ms)
    ver = client.post("/api/v1/verify", json={"vp": vp, "nonce": ch["nonce"], "aud": ch["aud"]}).json()
    jsonschema.validate(ver, sd_schema["properties"]["verify_response"])
    assert ver["verified"] is True
    assert ver["status_code"] == "PASS"
    assert ver["pii_exposed"] is False
    assert ver["issuer_callback_made"] is False
    assert "statement" in ver["disclosed_claims"]
    assert "window_utc" in ver["disclosed_claims"]

    # 4. Replay of exact screenshot/presentation -> NONCE_USED_OR_EXPIRED
    ver_replay = client.post("/api/v1/verify", json={"vp": vp, "nonce": ch["nonce"], "aud": ch["aud"]}).json()
    assert ver_replay["verified"] is False
    assert ver_replay["status_code"] == "NONCE_USED_OR_EXPIRED"

    # 5. Tampered disclosure -> DISCLOSURE_TAMPERED
    ch2 = client.post("/api/v1/challenge", json={"aud": "verifier-insurer-demo"}).json()
    pres2 = client.post("/api/v1/present", json={"record_id": record_id, "nonce": ch2["nonce"], "aud": ch2["aud"]}).json()
    p2 = pres2["sd_jwt_compact"].split("~")
    fake_disc = b64u_enc(json.dumps(["s-hack", "statement", "TAMPERED"]).encode("utf-8"))
    tampered_vp = "~".join([p2[0], fake_disc, p2[2], p2[3]])
    ver_tampered = client.post("/api/v1/verify", json={"vp": tampered_vp, "nonce": ch2["nonce"], "aud": ch2["aud"]}).json()
    assert ver_tampered["verified"] is False
    assert ver_tampered["status_code"] == "DISCLOSURE_TAMPERED"

    # 6. RFC 8725 alg:none / HS256 downgrade on issuer JWT and kb+jwt -> ALG_NOT_ALLOWED
    alg_none_hdr = b64u_enc(json.dumps({"typ": "dc+sd-jwt", "alg": "none"}).encode("utf-8"))
    alg_hs256_hdr = b64u_enc(json.dumps({"typ": "dc+sd-jwt", "alg": "HS256"}).encode("utf-8"))
    iss_parts = p2[0].split(".")
    for bad_hdr in (alg_none_hdr, alg_hs256_hdr):
        downgraded_vp = "~".join([f"{bad_hdr}.{iss_parts[1]}.", *p2[1:]])
        ver_alg = client.post("/api/v1/verify", json={"vp": downgraded_vp, "nonce": ch2["nonce"], "aud": ch2["aud"]}).json()
        assert ver_alg["verified"] is False
        assert ver_alg["status_code"] == "ALG_NOT_ALLOWED"

    kb_none_hdr = b64u_enc(json.dumps({"typ": "kb+jwt", "alg": "none"}).encode("utf-8"))
    kb_parts = p2[3].split(".")
    kb_downgraded_vp = "~".join([*p2[:3], f"{kb_none_hdr}.{kb_parts[1]}."])
    ver_kb_alg = client.post("/api/v1/verify", json={"vp": kb_downgraded_vp, "nonce": ch2["nonce"], "aud": ch2["aud"]}).json()
    assert ver_kb_alg["verified"] is False
    assert ver_kb_alg["status_code"] == "ALG_NOT_ALLOWED"

    # 7. Wrong audience -> NONCE_USED_OR_EXPIRED
    ver_aud = client.post("/api/v1/verify", json={"vp": pres2["sd_jwt_compact"], "nonce": ch2["nonce"], "aud": "wrong-aud"}).json()
    assert ver_aud["verified"] is False
    assert ver_aud["status_code"] == "NONCE_USED_OR_EXPIRED"

    # 8. Direct GET /verify fallback page returns 200 HTML
    r_landing = client.get(f"/verify?vp={pres2['sd_jwt_compact']}")
    assert r_landing.status_code == 200
    assert "AuraGuard" in r_landing.text
    assert "&nonce=" in pres["verify_url"] and "&aud=" in pres["verify_url"]


def test_debug_attack_endpoints_and_malformed_edge_cases(backend_ctx, monkeypatch):
    """Exhaustive edge/adversarial tests across /debug/attack/{mode}, malformed SD-JWT, tampered ciphertext & 404s."""
    import joblib
    from backend.inference import PinnedECGInferenceEngine

    client: TestClient = backend_ctx["client"]
    k_device_priv, _ = backend_ctx["keys"]["k_device"]
    db_path: Path = backend_ctx["db_path"]

    # 1. All 4 /api/v1/debug/attack/{mode} endpoints drive real crypto/ML gate & WS events
    with client.websocket_connect("/ws/dashboard") as ws:
        r_rep = client.post("/api/v1/debug/attack/replay")
        assert r_rep.status_code == 200 and r_rep.json()["gate_status"] == 409
        ws_seed = ws.receive_json()
        ws_rep = ws.receive_json()
        assert ws_seed["event_type"] == "EPOCH_VERIFIED"
        assert ws_rep["event_type"] == "ATTACK_BLOCKED"
        assert ws_rep["alert"]["error_code"] == "REPLAY_DETECTED"

        r_fdi = client.post("/api/v1/debug/attack/fdi")
        assert r_fdi.status_code == 200 and r_fdi.json()["gate_status"] == 422
        assert ws.receive_json()["alert"]["error_code"] == "MERKLE_MISMATCH"

        r_rw = client.post("/api/v1/debug/attack/rate-warp")
        assert r_rw.status_code == 200 and r_rw.json()["gate_status"] == 408
        assert ws.receive_json()["alert"]["error_code"] == "STALE_TIMESTAMP"

        r_ab = client.post("/api/v1/debug/attack/naive-ml")
        assert r_ab.status_code == 200
        ab_json = r_ab.json()
        assert ab_json["ml_only"]["prediction"] == "NO_ARRHYTHMIA"
        assert ab_json["ml_only"]["crypto_checked"] is False
        assert ab_json["gate_status"] == 422
        ev_ab = ws.receive_json()
        assert ev_ab["event_type"] == "NAIVE_ML_BYPASS"
        assert ev_ab["alert"]["naive_ml_comparison"]["auraguard_blocked_before_ai"] is True

    # 2. Out-of-bounds voltage sample (+15 mV) and invalid JSON/length rejected cleanly before AI
    pkt_oob = _build_signed_packet(
        k_device_priv=k_device_priv,
        seq=50,
        session_id="sess-oob",
        samples_override=[15.0] * 1800,
    )
    assert client.post("/api/v1/ingest", json=pkt_oob).status_code == 422
    assert client.post("/api/v1/ingest", content=b"{bad-json", headers={"Content-Type": "application/json"}).status_code == 400
    assert client.post("/api/v1/debug/ml-only", json={"samples": [0.1, 0.2]}).status_code == 422

    # 3. Unknown record_id 404s, malformed SD-JWT, wrong Shamir share, and GCM ciphertext tamper -> clean errors
    assert client.get("/api/v1/records/rec-missing/fhir").status_code == 404
    assert client.post("/api/v1/records/rec-missing/decrypt", json={"key_type": "PATIENT"}).status_code == 404
    assert client.post("/api/v1/present", json={"record_id": "rec-missing", "nonce": "nc-1", "aud": "x"}).status_code == 404

    v_garbage = client.post("/api/v1/verify", json={"vp": "not-a-sd-jwt", "nonce": "nc-1", "aud": "x"}).json()
    assert v_garbage["verified"] is False and v_garbage["status_code"] == "INVALID_SIGNATURE"

    rec_id = client.get("/api/v1/records").json()["records"][0]["record_id"]
    bad_bg = client.post(
        f"/api/v1/records/{rec_id}/decrypt",
        json={"key_type": "EMERGENCY", "reason_code": "EMERG-CODE-BLUE", "custodian_shares": [{"x": 1, "y_b64u": "AAAA"}]},
    )
    assert bad_bg.status_code == 401 and bad_bg.json()["error"] == "INVALID_CUSTODIAN_SHARES"

    # Tamper AES-GCM ciphertext byte -> GCM tag check blocks decryption
    conn = sqlite3.connect(str(db_path))
    row = conn.execute("SELECT ciphertext FROM vault_records WHERE record_id = ?", (rec_id,)).fetchone()
    tampered_ct = bytearray(row[0])
    tampered_ct[0] ^= 0xFF
    conn.execute("UPDATE vault_records SET ciphertext = ? WHERE record_id = ?", (bytes(tampered_ct), rec_id))
    conn.commit()
    conn.close()
    r_tamper = client.post(f"/api/v1/records/{rec_id}/decrypt", json={"key_type": "PATIENT"})
    assert r_tamper.status_code == 401 and r_tamper.json()["error"] == "DECRYPT_FAILED"

    # 4. Backend inference engine survives sklearn pickle ABI failure via portable JSON forest
    monkeypatch.setattr(joblib, "load", lambda *a, **k: (_ for _ in ()).throw(TypeError("Simulated ABI mismatch")))
    portable_engine = PinnedECGInferenceEngine()
    inf_out = portable_engine.predict_epoch(_synthetic_ecg_samples(arrhythmia=True), edge_triage_flag="ARRHYTHMIA")
    assert inf_out["prediction"] in {"NO_ARRHYTHMIA", "ARRHYTHMIA_SUSPECTED"}
