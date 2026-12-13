"""
AuraGuard v2.0 — Edge Telemetry & AI End-to-End Verification Suite
Verifies:
- Deterministic K_device Ed25519 key bootstrap matching backend/crypto_utils.py
- Contract 1 JSON Schema compliance (shared_contracts/telemetry_epoch_packet.schema.json)
- Offline MIT-BIH local JSON clips (100 normal & 119 arrhythmia) with zero network dependency
- 0.5-40 Hz filter + 30-200 BPM R-R plausibility guard (including flatline/detached lead fault)
- 5x1s SHA-256 Merkle root & Ed25519 (EdDSA) signing/verification
- Pinned RF model (model_v1.joblib) accuracy, model_hash, and EXGnet attribution_indices
- All 4 attack_sim.py modes against a Blueprint-compliant local mock Ingest + Naive-ML server
"""

from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import jsonschema
import pytest

from edge_sim.attack_sim import run_attack_suite
from edge_sim.crypto import (
    deterministic_dev_ed25519,
    ensure_device_keypair,
    verify_epoch_signature,
    verify_merkle,
)
from edge_sim.inference_helper import DEFAULT_MODEL_PATH, PinnedECGClassifier
from edge_sim.signal_processing import check_rr_plausibility, compute_edge_triage
from edge_sim.streamer import build_epoch_packet, load_clip

REPO_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = REPO_ROOT / "shared_contracts" / "telemetry_epoch_packet.schema.json"


def test_deterministic_dev_keypair_matches_backend(tmp_path):
    priv, pub = ensure_device_keypair(tmp_path / "k_device_priv.pem", tmp_path / "k_device_pub.pem")
    expected = deterministic_dev_ed25519("k_device")
    assert priv.private_bytes_raw() == expected.private_bytes_raw()
    assert pub.public_bytes_raw() == expected.public_key().public_bytes_raw()


def test_mitbih_local_clips_present_and_valid():
    for rec_id in ("100", "119"):
        clip = load_clip(rec_id)
        assert clip["sample_rate_hz"] == 360
        assert clip["channel"] == "MLII"
        assert clip["num_samples"] == 21600
        assert len(clip["samples"]) == 21600


def test_telemetry_packet_matches_frozen_contract1_schema(tmp_path):
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    priv, pub = ensure_device_keypair(tmp_path / "dev_priv.pem", tmp_path / "dev_pub.pem")

    for seq, rec_id in enumerate(("100", "119"), start=1):
        clip = load_clip(rec_id)
        pkt = build_epoch_packet(
            raw_epoch_samples=clip["samples"][:1800],
            seq=seq,
            session_id="sess-schema-test",
            priv_key=priv,
        )
        jsonschema.validate(instance=pkt, schema=schema)
        assert verify_merkle(pkt["samples"], pkt["chunk_hashes"], pkt["batch_merkle_root"])
        assert verify_epoch_signature(pkt, pub)
        assert pkt["rr_plausibility"]["lead_ok"] is True


def test_rr_plausibility_catches_flatline_detached_lead():
    flatline = [0.0] * 1800
    rr = check_rr_plausibility(flatline)
    assert rr["lead_ok"] is False
    triage = compute_edge_triage(flatline, rr_plausibility=rr)
    assert triage["flag"] == "LEAD_FAULT"


def test_pinned_rf_model_and_attribution():
    assert DEFAULT_MODEL_PATH.exists(), "Run scripts/train_rf_model.py first"
    clf = PinnedECGClassifier(DEFAULT_MODEL_PATH)
    assert len(clf.model_hash) == 64

    clip_100 = load_clip("100")
    clip_119 = load_clip("119")
    priv, _ = ensure_device_keypair()

    pkt_norm = build_epoch_packet(clip_100["samples"][:1800], seq=1, session_id="s1", priv_key=priv)
    pkt_arr = build_epoch_packet(clip_119["samples"][:1800], seq=2, session_id="s1", priv_key=priv)

    res_norm = clf.predict_epoch(pkt_norm["samples"], edge_triage_flag=pkt_norm["edge_triage"]["flag"])
    res_arr = clf.predict_epoch(pkt_arr["samples"], edge_triage_flag=pkt_arr["edge_triage"]["flag"])

    assert res_norm["prediction"] == "NO_ARRHYTHMIA"
    assert res_arr["prediction"] == "ARRHYTHMIA_SUSPECTED"
    assert len(res_arr["attribution_indices"]) >= 1
    assert all(0 <= idx <= 1799 for idx in res_arr["attribution_indices"])


def test_offline_resilience_no_external_network(monkeypatch):
    """Ensure local ECG clip loading, signing, RF inference & attack crafting require zero internet."""
    import requests as req_mod

    def _forbid_network(*args, **kwargs):
        raise AssertionError("Unexpected network call during offline demo pipeline")

    monkeypatch.setattr(req_mod, "get", _forbid_network)
    monkeypatch.setattr(req_mod, "post", _forbid_network)

    from scripts.run_e2e_demo import run_offline_qa

    summary = run_offline_qa()
    assert summary["offline_ready"] is True
    assert summary["avg_epoch_build_sign_ms"] < 500.0
    assert summary["avg_rf_inference_ms"] < 500.0


def test_gate1_and_4mode_attack_suite_end_to_end(tmp_path):
    """Spins up a Blueprint-compliant mock Ingest + Naive-ML server and verifies all 4 attack modes."""
    priv_path = tmp_path / "k_device_priv.pem"
    pub_path = tmp_path / "k_device_pub.pem"
    priv, pub = ensure_device_keypair(priv_path, pub_path)
    clf = PinnedECGClassifier(DEFAULT_MODEL_PATH)

    last_seq_by_session: dict[str, int] = {}

    class MockIngestHandler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def _send(self, code: int, payload: dict):
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length).decode("utf-8"))

            if self.path == "/api/v1/debug/ml-only":
                res = clf.predict_epoch(body["samples"])
                self._send(
                    200,
                    {
                        "prediction": res["prediction"],
                        "confidence": res["confidence"],
                        "crypto_checked": False,
                    },
                )
                return

            if self.path == "/api/v1/ingest":
                if body.get("device_id") != "wearable-ecg-001":
                    self._send(401, {"error": "UNKNOWN_DEVICE"})
                    return
                if not verify_epoch_signature(body, pub):
                    self._send(401, {"error": "INVALID_SIGNATURE"})
                    return
                sess = body["session_id"]
                seq = int(body["seq"])
                if seq <= last_seq_by_session.get(sess, -1):
                    self._send(409, {"error": "REPLAY_DETECTED"})
                    return
                pkt_ts = datetime.fromisoformat(body["timestamp_utc"].replace("Z", "+00:00"))
                if abs((datetime.now(timezone.utc) - pkt_ts).total_seconds()) > 30.0:
                    self._send(408, {"error": "STALE_TIMESTAMP"})
                    return
                if not verify_merkle(body["samples"], body["chunk_hashes"], body["batch_merkle_root"]):
                    self._send(422, {"error": "MERKLE_MISMATCH"})
                    return

                last_seq_by_session[sess] = seq
                res = clf.predict_epoch(body["samples"], edge_triage_flag=body["edge_triage"]["flag"])
                self._send(200, {"record_id": f"rec-{seq}", "prediction": res["prediction"]})
                return

            self._send(404, {"error": "NOT_FOUND"})

    server = HTTPServer(("127.0.0.1", 0), MockIngestHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        clip_100 = load_clip("100")
        base_pkt = build_epoch_packet(
            raw_epoch_samples=clip_100["samples"][:1800],
            seq=10,
            session_id="sess-e2e-gate",
            priv_key=priv,
        )
        pkt_file = tmp_path / "last_valid_packet.json"
        pkt_file.write_text(json.dumps(base_pkt), encoding="utf-8")

        results = run_attack_suite(
            mode="all",
            base_url=f"http://127.0.0.1:{port}",
            packet_path=pkt_file,
            priv_path=priv_path,
            pub_path=pub_path,
            seed_valid_first=True,
        )

        assert results["seed"]["status"] == 200
        assert results["replay"]["status"] == 409
        assert results["fdi"]["status"] == 422
        assert results["rate-warp"]["status"] == 408
        assert results["naive-ml"]["ml_only"]["status"] == 200
        ml_body = json.loads(results["naive-ml"]["ml_only"]["body"])
        assert ml_body["crypto_checked"] is False
        assert ml_body["prediction"] == "NO_ARRHYTHMIA"
        assert results["naive-ml"]["crypto_gate"]["status"] == 422
    finally:
        server.shutdown()
        server.server_close()


def test_portable_rf_json_fallback_and_backend_model_sync(monkeypatch):
    """Ensure inference survives sklearn pickle ABI mismatch via pure-JSON forest fallback."""
    import joblib
    import numpy as np

    backend_model = REPO_ROOT / "backend" / "models" / "model_v1.joblib"
    assert DEFAULT_MODEL_PATH.exists() and backend_model.exists()

    clf_native = PinnedECGClassifier(DEFAULT_MODEL_PATH)
    assert clf_native.model_hash == PinnedECGClassifier(backend_model).model_hash

    clip_119 = load_clip("119")
    priv, _ = ensure_device_keypair()
    pkt_arr = build_epoch_packet(clip_119["samples"][:1800], seq=1, session_id="s-port", priv_key=priv)
    native_res = clf_native.predict_epoch(pkt_arr["samples"], edge_triage_flag=pkt_arr["edge_triage"]["flag"])

    def _broken_unpickle(*args, **kwargs):
        raise TypeError("Simulated sklearn cross-version Tree.__cinit__ mismatch")

    monkeypatch.setattr(joblib, "load", _broken_unpickle)
    clf_portable = PinnedECGClassifier(DEFAULT_MODEL_PATH)
    portable_res = clf_portable.predict_epoch(pkt_arr["samples"], edge_triage_flag=pkt_arr["edge_triage"]["flag"])

    assert portable_res["prediction"] == native_res["prediction"]
    assert np.isclose(portable_res["confidence"], native_res["confidence"], atol=1e-4)
    assert portable_res["model_hash"] == native_res["model_hash"]


def test_streamer_cli_base_url_dry_run(tmp_path):
    """Verify streamer.py supports --base-url CLI flag documented in stage playbook."""
    import subprocess
    import sys

    out_last = tmp_path / "last_pkt.json"
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "edge_sim.streamer",
            "--dry-run",
            "--count",
            "2",
            "--switch-after",
            "1",
            "--interval",
            "0",
            "--base-url",
            "http://127.0.0.1:8000",
            "--save-last",
            str(out_last),
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "mitdb/100" in proc.stdout and "mitdb/119" in proc.stdout
    assert out_last.exists()
