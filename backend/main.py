"""
AuraGuard v2.0 — FastAPI Security Backend, Vault & RFC 9901 Verifier (Issues #5, #6, #7)

Endpoints (shared_contracts/api_endpoints.md):
  GET  /health
  POST /api/v1/ingest
  POST /api/v1/debug/ml-only
  WS   /ws/dashboard
  GET  /api/v1/records
  GET  /api/v1/records/{record_id}/fhir
  POST /api/v1/records/{record_id}/decrypt
  GET  /api/v1/audit
  POST /api/v1/challenge
  POST /api/v1/present
  POST /api/v1/verify
"""

from __future__ import annotations

import json
import math
import os
import secrets
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from backend.crypto_utils import (
    DEFAULT_KEYS_DIR,
    EPOCH_SAMPLES,
    REPO_ROOT,
    b64u_dec,
    canonical_bytes,
    compute_chunk_hashes,
    compute_merkle_root,
    decrypt_vault_payload,
    encrypt_vault_payload,
    ensure_all_keys,
    load_sbom_sha256,
    reconstruct_secret_2of3,
    verify_epoch_signature,
    verify_merkle,
)
from backend.db.store import DEFAULT_DB_PATH, VaultStore, parse_utc_iso, utc_now_iso
from backend.fhir_mapper import build_fhir_bundle
from backend.inference import PREPROCESS_VER, PinnedECGInferenceEngine, verify_server_rr_plausibility
from backend.sd_jwt_utils import (
    create_sd_jwt_presentation,
    issue_sd_jwt_vc,
    issue_soc_incident_sd_jwt,
    verify_sd_jwt_vp,
)
from sentinel_soc.agents import SentinelOrchestrator
from sentinel_soc.benchmark import run_sir_alert_benchmark
from sentinel_soc.models import InvestigationCase
from sentinel_soc.telemetry_store import AUTHORIZED_SOURCES, SocTelemetryStore
from sentinel_soc.tools import CaseDecisionConflictError
from backend.xai_router import xai_router

FRESHNESS_WINDOW_SEC = 30.0
BREAK_GLASS_TTL_SEC = 900
DEFAULT_ALLOWED_DEVICES = frozenset({"wearable-ecg-001"})
VALID_TRIAGE_PREFIX = "EMERG-"
VALID_TRIAGE_CODES = frozenset({"EMERG-CODE-BLUE", "EMERG-ED-TRIAGE", "EMERG-CARDIAC-ARREST"})


class DecryptRequest(BaseModel):
    key_type: Literal["PATIENT", "EMERGENCY"]
    reason_code: str = Field(default="PATIENT_SELF_VIEW")
    custodian_shares: list[dict[str, Any]] | None = None


class ChallengeRequest(BaseModel):
    aud: str = Field(default="verifier-insurer-demo", min_length=1)


class PresentRequest(BaseModel):
    record_id: str = Field(min_length=1)
    nonce: str = Field(min_length=1)
    aud: str = Field(default="verifier-insurer-demo", min_length=1)
    base_url: str | None = None


class VerifyRequest(BaseModel):
    vp: str = Field(min_length=1)
    nonce: str = Field(min_length=1)
    aud: str = Field(default="verifier-insurer-demo", min_length=1)


class SocInvestigateRequest(BaseModel):
    scenario_id: str = Field(default="APT-CLOUD-IAM-01", min_length=1)
    test_rbac_guard: bool = True
    untrusted_log_note: str | None = Field(default=None, max_length=500)


class SocApprovalRequest(BaseModel):
    decision: Literal["APPROVE", "REJECT"]
    analyst_id: str = Field(default="analyst-l2-soc", min_length=1)
    rationale: str = Field(default="Verified correlation facts and approved proportionate containment.", min_length=1)


class SocPresentQrRequest(BaseModel):
    nonce: str = Field(min_length=1)
    aud: str = Field(default="verifier-insurer-demo", min_length=1)
    base_url: str | None = None


class DashboardConnectionManager:
    """Tracks live Clinician Monitor WebSocket subscribers."""

    def __init__(self) -> None:
        self.connections: list[WebSocket] = []

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.connections.append(ws)

    def disconnect(self, ws: WebSocket) -> None:
        if ws in self.connections:
            self.connections.remove(ws)

    async def broadcast(self, message: dict[str, Any]) -> None:
        stale: list[WebSocket] = []
        payload = json.dumps(message)
        for ws in list(self.connections):
            try:
                await ws.send_text(payload)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self.disconnect(ws)


def _allowed_devices() -> frozenset[str]:
    extra = os.environ.get("AURAGUARD_ALLOWED_DEVICES", "")
    extras = {item.strip() for item in extra.split(",") if item.strip()}
    return DEFAULT_ALLOWED_DEVICES | extras


def _extract_incoming_alg(request: Request, body: dict[str, Any]) -> str | None:
    header_alg = request.headers.get("X-Signature-Alg") or request.headers.get("x-signature-alg")
    if header_alg is not None:
        return header_alg
    if "alg" in body:
        return str(body["alg"])
    sig = body.get("signature")
    if isinstance(sig, str) and sig.count(".") == 2:
        try:
            hdr = json.loads(b64u_dec(sig.split(".")[0]))
            if isinstance(hdr, dict) and "alg" in hdr:
                return str(hdr["alg"])
        except Exception:
            return "INVALID"
    return "EdDSA"


def _build_debug_baseline_packet(
    *,
    k_device_priv: Ed25519PrivateKey,
    session_id: str,
    seq: int,
    shift_sec: int = 0,
) -> dict[str, Any]:
    """Build a valid signed 75 BPM normal TelemetryEpochPacket for live debug attack demos."""
    fs = 360
    beat_centers = [0.35, 1.15, 1.95, 2.75, 3.55, 4.35]
    samples: list[float] = []
    for i in range(EPOCH_SAMPLES):
        t = i / fs
        val = 0.02 * math.sin(2.0 * math.pi * 0.25 * t)
        for c in beat_centers:
            dt = t - c
            val += 1.10 * math.exp(-0.5 * (dt / 0.012) ** 2)
            val -= 0.275 * math.exp(-0.5 * ((dt - 0.025) / 0.012) ** 2)
            val += 0.28 * math.exp(-0.5 * ((dt - 0.20) / 0.045) ** 2)
        samples.append(round(val, 4))

    end_dt = datetime.now(timezone.utc) + timedelta(seconds=shift_sec)
    start_dt = end_dt - timedelta(seconds=5)
    chunk_hashes = compute_chunk_hashes(samples)
    merkle_root = compute_merkle_root(chunk_hashes)
    pkt: dict[str, Any] = {
        "device_id": "wearable-ecg-001",
        "session_id": session_id,
        "seq": seq,
        "timestamp_utc": utc_now_iso(end_dt),
        "sample_rate_hz": fs,
        "channel": "MLII",
        "preprocess_ver": PREPROCESS_VER,
        "rr_plausibility": {
            "min_bpm": 30.0,
            "max_bpm": 200.0,
            "max_rr_gap_sec": 0.80,
            "lead_ok": True,
        },
        "window_start_utc": utc_now_iso(start_dt),
        "window_end_utc": utc_now_iso(end_dt),
        "chunk_hashes": chunk_hashes,
        "batch_merkle_root": merkle_root,
        "edge_triage": {
            "flag": "NORMAL",
            "estimated_bpm": 75.0,
            "triage_ver": "edge-hrv-v1.0",
        },
        "samples": samples,
        "signature": "",
    }
    pkt["signature"] = _sign_debug_packet(pkt, k_device_priv)
    return pkt


def _sign_debug_packet(pkt: dict[str, Any], k_device_priv: Ed25519PrivateKey) -> str:
    header = {
        "device_id": pkt["device_id"],
        "session_id": pkt["session_id"],
        "seq": pkt["seq"],
        "timestamp_utc": pkt["timestamp_utc"],
        "batch_merkle_root": pkt["batch_merkle_root"],
    }
    return k_device_priv.sign(canonical_bytes(header)).hex()


def _error_mode_for_code(error_code: str) -> str:
    if error_code == "REPLAY_DETECTED":
        return "EXACT_REPLAY"
    if error_code == "STALE_TIMESTAMP":
        return "RATE_WARP"
    return "STEALTH_FDI"


def create_app(
    *,
    db_path: Path | None = None,
    keys_dir: Path | None = None,
    model_path: Path | None = None,
) -> FastAPI:
    resolved_keys_dir = keys_dir or Path(os.environ.get("AURAGUARD_KEYS_DIR", str(DEFAULT_KEYS_DIR)))
    resolved_db_path = db_path or Path(os.environ.get("AURAGUARD_DB_PATH", str(DEFAULT_DB_PATH)))

    keys = ensure_all_keys(keys_dir=resolved_keys_dir)
    sbom_sha256 = load_sbom_sha256(resolved_keys_dir)
    store = VaultStore(resolved_db_path)
    engine = PinnedECGInferenceEngine(model_path=model_path)
    ws_manager = DashboardConnectionManager()
    k_service_priv_init, _ = keys["k_service"]
    soc_telemetry = SocTelemetryStore()
    soc_orchestrator = SentinelOrchestrator(
        store=soc_telemetry,
        k_service_priv=k_service_priv_init,
        sbom_sha256=sbom_sha256,
    )

    # Recent /debug/ml-only observations keyed by (session_id, seq) and merkle root for A/B correlation
    recent_naive_evals: dict[str, dict[str, Any]] = {}

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        store.ensure_open()
        try:
            yield
        finally:
            store.close()

    app = FastAPI(
        title="AuraGuard v2.0 Security Backend",
        version="2.0.0",
        description="Tamper-evident medical telemetry gate, signed AI receipts, AES-256-GCM vault & RFC 9901 SD-JWT VC.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def security_headers_middleware(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("X-Frame-Options", "DENY")
        return response

    app.state.store = store
    app.state.engine = engine
    app.state.keys = keys
    app.state.keys_dir = resolved_keys_dir
    app.state.sbom_sha256 = sbom_sha256
    app.state.ws_manager = ws_manager

    async def _reject_ingest(
        *,
        status_code: int,
        error_code: str,
        detail: str,
        body: dict[str, Any],
    ) -> JSONResponse:
        seq = int(body["seq"]) if isinstance(body.get("seq"), int) else 0
        sess = str(body.get("session_id", ""))
        merkle = str(body.get("batch_merkle_root", ""))
        now_ts = time.time()

        naive_obs = recent_naive_evals.pop(f"{sess}:{seq}", None) or recent_naive_evals.pop(merkle, None)
        if naive_obs and (now_ts - naive_obs["ts"]) <= 30.0:
            event_type = "NAIVE_ML_BYPASS"
            alert: dict[str, Any] = {
                "id": f"atk-{uuid.uuid4().hex[:8]}",
                "timestamp_utc": utc_now_iso(),
                "mode": "NAIVE_ML_BYPASS",
                "http_status": status_code,
                "error_code": error_code,
                "seq": seq,
                "detail": detail,
                "naive_ml_comparison": {
                    "naive_endpoint": "/api/v1/debug/ml-only",
                    "naive_prediction": naive_obs["prediction"],
                    "naive_confidence": naive_obs["confidence"],
                    "auraguard_gate": f"HTTP {status_code} {error_code}",
                    "auraguard_blocked_before_ai": True,
                },
            }
        else:
            event_type = "ATTACK_BLOCKED"
            alert = {
                "id": f"atk-{uuid.uuid4().hex[:8]}",
                "timestamp_utc": utc_now_iso(),
                "mode": _error_mode_for_code(error_code),
                "http_status": status_code,
                "error_code": error_code,
                "seq": seq,
                "detail": detail,
            }

        await ws_manager.broadcast({"event_type": event_type, "alert": alert})
        return JSONResponse(status_code=status_code, content={"error": error_code, "detail": detail})

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "service": "auraguard-backend",
            "model_ver": engine.model_ver,
            "model_hash": engine.model_hash,
            "sbom_sha256": sbom_sha256,
        }

    @app.websocket("/ws/dashboard")
    async def ws_dashboard(ws: WebSocket) -> None:
        await ws_manager.connect(ws)
        try:
            while True:
                await ws.receive_text()
        except WebSocketDisconnect:
            ws_manager.disconnect(ws)
        except Exception:
            ws_manager.disconnect(ws)

    async def _evaluate_ml_only(body: dict[str, Any]) -> JSONResponse:
        samples = body.get("samples")
        if not isinstance(samples, list) or len(samples) != EPOCH_SAMPLES:
            return JSONResponse(
                status_code=422,
                content={"error": "INVALID_SAMPLES", "detail": f"Expected {EPOCH_SAMPLES} numeric samples"},
            )
        edge_flag = None
        if isinstance(body.get("edge_triage"), dict):
            edge_flag = body["edge_triage"].get("flag")
        res = engine.predict_epoch(samples, edge_triage_flag=edge_flag)

        obs = {"prediction": res["prediction"], "confidence": res["confidence"], "ts": time.time()}
        if "session_id" in body and "seq" in body:
            recent_naive_evals[f"{body['session_id']}:{body['seq']}"] = obs
        if isinstance(body.get("batch_merkle_root"), str):
            recent_naive_evals[body["batch_merkle_root"]] = obs

        return JSONResponse(
            status_code=200,
            content={
                "prediction": res["prediction"],
                "confidence": res["confidence"],
                "crypto_checked": False,
            },
        )

    @app.post("/api/v1/debug/ml-only")
    async def debug_ml_only(request: Request) -> JSONResponse:
        """Intentionally bypasses Tier 2 cryptographic checks to demonstrate IoMT-SecAlarmBench A/B proof."""
        try:
            body = await request.json()
        except Exception:
            return JSONResponse(status_code=400, content={"error": "INVALID_JSON", "detail": "Malformed JSON body"})
        if not isinstance(body, dict):
            return JSONResponse(status_code=400, content={"error": "INVALID_JSON", "detail": "Expected JSON object"})
        return await _evaluate_ml_only(body)

    async def _evaluate_ingest(body: dict[str, Any], alg: str | None) -> JSONResponse:
        # 1. Strict RFC 8725 alg == "EdDSA" check (rejects alg:none, HS256, etc.)
        if alg != "EdDSA":
            return await _reject_ingest(
                status_code=401,
                error_code="ALG_NOT_ALLOWED",
                detail=f"RFC 8725 strict allowlist rejected alg={alg!r}; only 'EdDSA' is permitted.",
                body=body,
            )

        # 2. Device identity check
        device_id = body.get("device_id")
        if not isinstance(device_id, str) or device_id not in _allowed_devices():
            return await _reject_ingest(
                status_code=401,
                error_code="UNKNOWN_DEVICE",
                detail=f"Device {device_id!r} is not enrolled in AuraGuard device registry.",
                body=body,
            )

        # 3. Ed25519 signature check over canonical header (K_device)
        required_header = ("device_id", "session_id", "seq", "timestamp_utc", "batch_merkle_root", "signature")
        if any(k not in body for k in required_header):
            return await _reject_ingest(
                status_code=401,
                error_code="INVALID_SIGNATURE",
                detail="Missing required TelemetryEpochPacket header or signature field.",
                body=body,
            )

        _, k_device_pub = keys["k_device"]
        if not verify_epoch_signature(body, k_device_pub):
            return await _reject_ingest(
                status_code=401,
                error_code="INVALID_SIGNATURE",
                detail="K_device Ed25519 signature verification failed over canonical epoch header.",
                body=body,
            )

        # 4. Monotonic seq replay guard (409 REPLAY_DETECTED)
        session_id = str(body["session_id"])
        try:
            seq = int(body["seq"])
        except (TypeError, ValueError):
            return await _reject_ingest(
                status_code=422,
                error_code="MERKLE_MISMATCH",
                detail="Invalid integer seq counter.",
                body=body,
            )
        if seq < 0 or seq <= store.get_last_seq(session_id):
            last_seq = store.get_last_seq(session_id)
            return await _reject_ingest(
                status_code=409,
                error_code="REPLAY_DETECTED",
                detail=f"Incoming seq={seq} <= last_seq={last_seq} for session {session_id}. Replay rejected before AI.",
                body=body,
            )

        # 5. Freshness window check <= 30s (408 STALE_TIMESTAMP)
        try:
            pkt_ts = parse_utc_iso(str(body["timestamp_utc"]))
        except Exception:
            return await _reject_ingest(
                status_code=408,
                error_code="STALE_TIMESTAMP",
                detail="Unparseable timestamp_utc.",
                body=body,
            )
        skew_sec = abs((datetime.now(timezone.utc) - pkt_ts).total_seconds())
        if skew_sec > FRESHNESS_WINDOW_SEC:
            return await _reject_ingest(
                status_code=408,
                error_code="STALE_TIMESTAMP",
                detail=f"Packet timestamp skew {skew_sec:.1f}s exceeds 30s freshness window (rate-warp / delayed replay blocked).",
                body=body,
            )

        # 6. Sample bounds, 5x1s SHA-256 Merkle root & R-R plausibility guard (422 MERKLE_MISMATCH)
        samples = body.get("samples")
        chunk_hashes = body.get("chunk_hashes")
        batch_merkle_root = body.get("batch_merkle_root")
        rr_plausibility = body.get("rr_plausibility")
        edge_triage = body.get("edge_triage")

        if (
            body.get("sample_rate_hz") != 360
            or body.get("channel") != "MLII"
            or body.get("preprocess_ver") != PREPROCESS_VER
            or not isinstance(samples, list)
            or len(samples) != EPOCH_SAMPLES
            or not isinstance(chunk_hashes, list)
            or len(chunk_hashes) != 5
            or not isinstance(batch_merkle_root, str)
            or not isinstance(rr_plausibility, dict)
            or not isinstance(edge_triage, dict)
        ):
            return await _reject_ingest(
                status_code=422,
                error_code="MERKLE_MISMATCH",
                detail="Packet failed Contract 1 TelemetryEpochPacket structural/sample bounds.",
                body=body,
            )

        try:
            numeric_samples = [float(x) for x in samples]
        except (TypeError, ValueError):
            return await _reject_ingest(
                status_code=422,
                error_code="MERKLE_MISMATCH",
                detail="Non-numeric ECG sample encountered.",
                body=body,
            )
        if not all(math.isfinite(x) and -10.0 <= x <= 10.0 for x in numeric_samples):
            return await _reject_ingest(
                status_code=422,
                error_code="MERKLE_MISMATCH",
                detail="ECG sample values out of physiological bounds [-10.0, 10.0] mV.",
                body=body,
            )

        if not verify_merkle(numeric_samples, chunk_hashes, batch_merkle_root):
            return await _reject_ingest(
                status_code=422,
                error_code="MERKLE_MISMATCH",
                detail="Recomputed 5x1s SHA-256 leaf hashes / batch_merkle_root mismatch (Stealth FDI detected before AI).",
                body=body,
            )

        server_rr = verify_server_rr_plausibility(numeric_samples)
        if not rr_plausibility.get("lead_ok", False) or not server_rr["lead_ok"]:
            return await _reject_ingest(
                status_code=422,
                error_code="MERKLE_MISMATCH",
                detail="R-R plausibility / lead-integrity guard failed (flatline, detached lead, or implausible beat gap).",
                body=body,
            )

        # 7. Gate passed — update monotonic seq, run central RF inference & sign receipt
        store.upsert_session_seq(session_id, device_id, seq)

        inf_res = engine.predict_epoch(numeric_samples, edge_triage_flag=edge_triage.get("flag"))
        record_id = store.next_record_id(seq)
        k_service_priv, _ = keys["k_service"]
        _, k_patient_pub = keys["k_patient"]
        _, k_recovery_pub = keys["k_recovery"]

        receipt = engine.build_signed_receipt(
            packet=body,
            inference_result=inf_res,
            sbom_sha256=sbom_sha256,
            k_service_priv=k_service_priv,
            inference_id=f"inf-{seq:04d}-{uuid.uuid4().hex[:4]}",
        )
        source_record = "mitdb/119" if receipt["prediction"] == "ARRHYTHMIA_SUSPECTED" else "mitdb/100"
        rmssd_ms = inf_res["rmssd_ms"]

        # 8. Issue RFC 9901 dc+sd-jwt VC & encrypt raw waveform with AES-256-GCM dual-wrapped DEK
        sd_jwt_vc = issue_sd_jwt_vc(
            record_id=record_id,
            receipt=receipt,
            k_service_priv=k_service_priv,
            k_patient_pub=k_patient_pub,
        )
        vault_blob = encrypt_vault_payload(
            record_id=record_id,
            payload={
                "record_id": record_id,
                "source_record": source_record,
                "rmssd_ms": rmssd_ms,
                "packet": body,
                "patient_name": "Aarav Sharma",
                "abha_id": "91-4821-7712-0091",
            },
            k_patient_pub=k_patient_pub,
            k_recovery_pub=k_recovery_pub,
        )

        created_at = str(body["timestamp_utc"])
        store.save_vault_record(
            record_id=record_id,
            device_id=device_id,
            session_id=session_id,
            seq=seq,
            nonce_gcm=vault_blob["nonce_gcm"],
            ciphertext=vault_blob["ciphertext"],
            wrapped_dek_patient=vault_blob["wrapped_dek_patient"],
            wrapped_dek_emergency=vault_blob["wrapped_dek_emergency"],
            receipt=receipt,
            sd_jwt_vc=sd_jwt_vc,
            created_at=created_at,
        )

        verified_record = {
            "record_id": record_id,
            "source_record": source_record,
            "packet": body,
            "receipt": receipt,
            "rmssd_ms": rmssd_ms,
            "sd_jwt_vc": sd_jwt_vc,
            "created_at": created_at,
        }
        await ws_manager.broadcast({"event_type": "EPOCH_VERIFIED", "record": verified_record})

        return JSONResponse(
            status_code=200,
            content={
                "record_id": record_id,
                "prediction": receipt["prediction"],
                "receipt": receipt,
                "sd_jwt_vc": sd_jwt_vc,
            },
        )

    @app.post("/api/v1/ingest")
    async def ingest_epoch(request: Request) -> JSONResponse:
        try:
            body = await request.json()
        except Exception:
            return JSONResponse(status_code=400, content={"error": "INVALID_JSON", "detail": "Malformed JSON body"})
        if not isinstance(body, dict):
            return JSONResponse(status_code=400, content={"error": "INVALID_JSON", "detail": "Expected JSON object"})
        return await _evaluate_ingest(body, _extract_incoming_alg(request, body))

    @app.post("/api/v1/debug/attack/{mode}")
    async def debug_trigger_attack(mode: Literal["replay", "fdi", "rate-warp", "naive-ml"]) -> JSONResponse:
        """
        Execute an authentic device-signed attack simulation through the real /debug/ml-only and /ingest pipeline
        so the Clinician Monitor dashboard can demonstrate all 4 IoMT-SecAlarmBench modes live without weakening /ingest.
        """
        k_device_priv, _ = keys["k_device"]
        debug_session = "sess-live-attack-demo"
        last_seq = store.get_last_seq(debug_session)
        if last_seq < 1:
            seed_pkt = _build_debug_baseline_packet(k_device_priv=k_device_priv, session_id=debug_session, seq=1)
            await _evaluate_ingest(seed_pkt, "EdDSA")
            last_seq = store.get_last_seq(debug_session)

        ml_only_json: dict[str, Any] | None = None
        if mode == "replay":
            pkt = _build_debug_baseline_packet(k_device_priv=k_device_priv, session_id=debug_session, seq=last_seq)
        elif mode == "rate-warp":
            pkt = _build_debug_baseline_packet(
                k_device_priv=k_device_priv, session_id=debug_session, seq=last_seq + 1, shift_sec=-180
            )
        else:
            pkt = _build_debug_baseline_packet(k_device_priv=k_device_priv, session_id=debug_session, seq=last_seq + 1)
            for idx in range(720, 760):
                pkt["samples"][idx] = round(float(pkt["samples"][idx]) + 0.35, 4)
            pkt["signature"] = _sign_debug_packet(pkt, k_device_priv)
            if mode == "naive-ml":
                ml_resp = await _evaluate_ml_only(pkt)
                ml_only_json = json.loads(ml_resp.body.decode("utf-8"))

        gate_resp = await _evaluate_ingest(pkt, "EdDSA")
        gate_body = json.loads(gate_resp.body.decode("utf-8"))
        return JSONResponse(
            status_code=200,
            content={
                "mode": mode,
                "ml_only": ml_only_json,
                "gate_status": gate_resp.status_code,
                "gate_body": gate_body,
            },
        )

    @app.get("/api/v1/records")
    def list_records() -> dict[str, Any]:
        records = store.list_vault_records()
        out = []
        for rec in records:
            receipt = rec["receipt"]
            source_record = "mitdb/119" if receipt["prediction"] == "ARRHYTHMIA_SUSPECTED" else "mitdb/100"
            out.append(
                {
                    "record_id": rec["record_id"],
                    "device_id": rec["device_id"],
                    "session_id": rec["session_id"],
                    "seq": rec["seq"],
                    "source_record": source_record,
                    "prediction": receipt["prediction"],
                    "receipt": receipt,
                    "sd_jwt_vc": rec["sd_jwt_vc"],
                    "created_at": rec["created_at"],
                    "encrypted": True,
                    "encryption_alg": "AES-256-GCM",
                    "dek_wrapped_for": ["K_patient", "K_recovery"],
                }
            )
        return {"records": out}

    @app.get("/api/v1/records/{record_id}/fhir")
    def get_record_fhir(record_id: str) -> JSONResponse:
        rec = store.get_vault_record(record_id)
        if rec is None:
            return JSONResponse(status_code=404, content={"error": "NOT_FOUND", "detail": f"Record {record_id} not found"})
        return JSONResponse(status_code=200, content=build_fhir_bundle(record_id, rec["receipt"]))

    @app.post("/api/v1/records/{record_id}/decrypt")
    def decrypt_record(record_id: str, req: DecryptRequest) -> JSONResponse:
        rec = store.get_vault_record(record_id)
        if rec is None:
            return JSONResponse(status_code=404, content={"error": "NOT_FOUND", "detail": f"Record {record_id} not found"})

        shamir_reconstructed = False
        if req.key_type == "PATIENT":
            k_patient_priv, _ = keys["k_patient"]
            try:
                decrypted = decrypt_vault_payload(
                    record_id=record_id,
                    nonce_gcm=rec["nonce_gcm"],
                    ciphertext=rec["ciphertext"],
                    wrapped_dek=rec["wrapped_dek_patient"],
                    recipient_priv=k_patient_priv,
                )
            except Exception as exc:
                return JSONResponse(
                    status_code=401,
                    content={"error": "DECRYPT_FAILED", "detail": f"Patient DEK unwrap failed: {exc}"},
                )
            actor_role = "PATIENT"
            action = "ROUTINE_DECRYPT"
            reason_code = req.reason_code.strip() or "PATIENT_SELF_VIEW"
            ttl_sec = 0
            expires_at_utc = None
        else:
            reason_code = req.reason_code.strip()
            if not reason_code or (
                reason_code not in VALID_TRIAGE_CODES and not reason_code.startswith(VALID_TRIAGE_PREFIX)
            ):
                return JSONResponse(
                    status_code=422,
                    content={
                        "error": "INVALID_REASON_CODE",
                        "detail": "Break-Glass emergency unlock requires structured triage reason_code (e.g. EMERG-CODE-BLUE / EMERG-ED-TRIAGE).",
                    },
                )

            if req.custodian_shares is not None:
                try:
                    raw_seed = reconstruct_secret_2of3(req.custodian_shares)
                    recovery_priv = Ed25519PrivateKey.from_private_bytes(raw_seed)
                    shamir_reconstructed = True
                except Exception as exc:
                    return JSONResponse(
                        status_code=401,
                        content={"error": "INVALID_CUSTODIAN_SHARES", "detail": str(exc)},
                    )
            else:
                shares_file = resolved_keys_dir / "k_recovery_shares.json"
                if shares_file.exists():
                    shares_data = json.loads(shares_file.read_text(encoding="utf-8"))
                    raw_seed = reconstruct_secret_2of3(shares_data["shares"][:2])
                    recovery_priv = Ed25519PrivateKey.from_private_bytes(raw_seed)
                    shamir_reconstructed = True
                else:
                    recovery_priv, _ = keys["k_recovery"]

            try:
                decrypted = decrypt_vault_payload(
                    record_id=record_id,
                    nonce_gcm=rec["nonce_gcm"],
                    ciphertext=rec["ciphertext"],
                    wrapped_dek=rec["wrapped_dek_emergency"],
                    recipient_priv=recovery_priv,
                )
            except Exception as exc:
                return JSONResponse(
                    status_code=401,
                    content={"error": "DECRYPT_FAILED", "detail": f"Emergency DEK unwrap failed: {exc}"},
                )
            actor_role = "EMERGENCY_CLINICIAN"
            action = "BREAK_GLASS_DECRYPT"
            ttl_sec = BREAK_GLASS_TTL_SEC
            expires_at_utc = utc_now_iso(datetime.now(timezone.utc) + timedelta(seconds=ttl_sec))

        audit_entry = store.append_audit_entry(
            record_id=record_id,
            actor_role=actor_role,
            action=action,
            reason_code=reason_code,
            ttl_sec=ttl_sec,
        )
        _, chain_valid = store.list_audit_entries()

        return JSONResponse(
            status_code=200,
            content={
                "record_id": record_id,
                "samples": decrypted["packet"]["samples"],
                "packet": decrypted["packet"],
                "ttl_sec": ttl_sec,
                "expires_at_utc": expires_at_utc,
                "audit_entry": audit_entry,
                "chain_valid": chain_valid,
                "shamir_reconstructed": shamir_reconstructed,
            },
        )

    @app.get("/api/v1/audit")
    def get_audit_log() -> dict[str, Any]:
        entries, chain_valid = store.list_audit_entries()
        return {"entries": entries, "chain_valid": chain_valid}

    @app.post("/api/v1/challenge")
    def create_challenge(req: ChallengeRequest) -> dict[str, Any]:
        nonce = f"nc-{secrets.token_hex(12)}"
        return store.create_challenge(nonce=nonce, aud=req.aud, ttl_seconds=60)

    @app.post("/api/v1/present")
    def create_presentation(req: PresentRequest, request: Request) -> JSONResponse:
        rec = store.get_vault_record(req.record_id)
        if rec is None:
            return JSONResponse(status_code=404, content={"error": "NOT_FOUND", "detail": f"Record {req.record_id} not found"})

        k_patient_priv, _ = keys["k_patient"]
        pres = create_sd_jwt_presentation(
            sd_jwt_vc=rec["sd_jwt_vc"],
            k_patient_priv=k_patient_priv,
            nonce=req.nonce,
            aud=req.aud,
        )
        origin = req.base_url.rstrip("/") if req.base_url else ""
        if not origin:
            origin = (request.headers.get("origin") or "").rstrip("/")
        if not origin:
            proto = request.headers.get("x-forwarded-proto") or request.url.scheme or "http"
            host = request.headers.get("x-forwarded-host") or request.headers.get("host") or "localhost:5173"
            origin = f"{proto}://{host}"
        verify_url = (
            f"{origin}/verify?vp={quote(pres['sd_jwt_compact'], safe='')}"
            f"&nonce={quote(req.nonce, safe='')}&aud={quote(req.aud, safe='')}"
        )

        return JSONResponse(
            status_code=200,
            content={
                "sd_jwt_compact": pres["sd_jwt_compact"],
                "verify_url": verify_url,
                "masked_fields": pres["masked_fields"],
                "disclosed_fields": pres["disclosed_fields"],
            },
        )

    @app.post("/api/v1/verify")
    def verify_presentation(req: VerifyRequest) -> JSONResponse:
        t0 = time.perf_counter()
        _, k_service_pub = keys["k_service"]

        def _resp(
            *,
            verified: bool,
            status_code: str,
            disclosed_claims: dict[str, Any],
            model_ver: str,
            iss: str,
        ) -> JSONResponse:
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            return JSONResponse(
                status_code=200,
                content={
                    "verified": verified,
                    "status_code": status_code,
                    "disclosed_claims": disclosed_claims,
                    "model_ver": model_ver,
                    "iss": iss,
                    "pii_exposed": False,
                    "issuer_callback_made": False,
                    "verify_latency_ms": latency_ms,
                },
            )

        try:
            claims = verify_sd_jwt_vp(
                req.vp,
                k_service_pub=k_service_pub,
                expected_nonce=req.nonce,
                expected_aud=req.aud,
            )
        except ValueError as exc:
            msg = str(exc)
            if msg.startswith("ALG_NOT_ALLOWED"):
                code = "ALG_NOT_ALLOWED"
            elif msg.startswith("DISCLOSURE_TAMPERED"):
                code = "DISCLOSURE_TAMPERED"
            elif msg.startswith("NONCE_USED_OR_EXPIRED"):
                code = "NONCE_USED_OR_EXPIRED"
            else:
                code = "INVALID_SIGNATURE"
            return _resp(verified=False, status_code=code, disclosed_claims={}, model_ver="unknown", iss="unknown")
        except Exception:
            return _resp(
                verified=False,
                status_code="INVALID_SIGNATURE",
                disclosed_claims={},
                model_ver="unknown",
                iss="unknown",
            )

        if not store.consume_challenge(req.nonce, req.aud):
            return _resp(
                verified=False,
                status_code="NONCE_USED_OR_EXPIRED",
                disclosed_claims={},
                model_ver=str(claims.get("model_ver", "unknown")),
                iss=str(claims.get("iss", "unknown")),
            )

        model_ver = str(claims.pop("model_ver", engine.model_ver))
        iss = str(claims.pop("iss", "auraguard-node-1"))
        return _resp(
            verified=True,
            status_code="PASS",
            disclosed_claims=claims,
            model_ver=model_ver,
            iss=iss,
        )

    @app.get("/verify", response_class=HTMLResponse)
    def verify_landing_page(vp: str = "") -> str:
        """Fallback landing view when smartphone QR hits backend port directly."""
        escaped_vp = vp.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        return (
            "<!doctype html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<title>AuraGuard RFC 9901 Verifier</title>"
            "<style>body{font-family:system-ui,sans-serif;background:#060d14;color:#e2e8f0;padding:24px;max-width:720px;margin:auto}"
            "code{background:#0f172a;padding:4px 8px;border-radius:6px;word-break:break-all;display:block;margin-top:8px}</style></head>"
            "<body><h1>AuraGuard v2.0 — RFC 9901 Zero-PII Verifier</h1>"
            "<p>Open this <code>/verify?vp=...</code> URL via the Vite frontend (:5173) or POST <code>{vp, nonce, aud}</code> to <code>/api/v1/verify</code>.</p>"
            f"<code>{escaped_vp}</code></body></html>"
        )

    # ------------------------------------------------------------------
    # GENISYS '27 (PS-06 Sentinel) — Agentic SOC Analyst APIs
    # ------------------------------------------------------------------

    def _resolve_origin(request: Request, explicit_base: str | None) -> str:
        origin = explicit_base.rstrip("/") if explicit_base else ""
        if not origin:
            origin = (request.headers.get("origin") or "").rstrip("/")
        if not origin:
            proto = request.headers.get("x-forwarded-proto") or request.url.scheme or "http"
            host = request.headers.get("x-forwarded-host") or request.headers.get("host") or "localhost:5173"
            origin = f"{proto}://{host}"
        return origin

    @app.get("/api/v1/soc/scenarios")
    def list_soc_scenarios() -> dict[str, Any]:
        return {
            "scenarios": soc_telemetry.list_scenarios(),
            "authorized_sources": AUTHORIZED_SOURCES,
        }

    @app.get("/api/v1/soc/investigations")
    def list_soc_investigations() -> dict[str, Any]:
        return {"investigations": store.list_soc_investigations()}

    @app.get("/api/v1/soc/investigations/{case_id}")
    def get_soc_investigation(case_id: str) -> JSONResponse:
        found = store.get_soc_investigation(case_id)
        if found is None:
            return JSONResponse(status_code=404, content={"error": "NOT_FOUND", "detail": f"Case {case_id} not found"})
        return JSONResponse(status_code=200, content=found)

    @app.post("/api/v1/soc/investigate")
    async def run_soc_investigation(req: SocInvestigateRequest) -> JSONResponse:
        if req.scenario_id not in soc_telemetry.scenarios:
            return JSONResponse(
                status_code=404,
                content={"error": "NOT_FOUND", "detail": f"Unknown SOC scenario: {req.scenario_id}"},
            )
        case = soc_orchestrator.investigate(
            req.scenario_id,
            test_rbac_guard=req.test_rbac_guard,
            untrusted_log_note=req.untrusted_log_note,
        )

        inj_tag = f" inj={len(case.prompt_injection_flags)}" if case.prompt_injection_flags else ""
        audit_row = store.append_audit_entry(
            record_id=case.case_id,
            actor_role="SENTINEL_ORCHESTRATOR",
            action="SOC_INVESTIGATE",
            reason_code=f"{case.verdict} (replan={case.replan_count}{inj_tag})",
            ttl_sec=0,
        )
        case.audit_entry_ids.append(audit_row["id"])
        case_dict = case.model_dump()
        store.save_soc_investigation(case_dict)
        await ws_manager.broadcast({"event_type": "SOC_CASE_UPDATED", "case": case_dict})
        return JSONResponse(status_code=200, content=case_dict)

    @app.post("/api/v1/soc/investigations/{case_id}/approve")
    async def approve_soc_containment(case_id: str, req: SocApprovalRequest) -> JSONResponse:
        claim_status, existing = store.claim_soc_investigation_for_decision(case_id)
        if claim_status == "NOT_FOUND" or existing is None:
            return JSONResponse(status_code=404, content={"error": "NOT_FOUND", "detail": f"Case {case_id} not found"})
        if claim_status == "CONFLICT":
            return JSONResponse(
                status_code=409,
                content={
                    "error": "CASE_ALREADY_FINALIZED",
                    "detail": f"Case '{case_id}' is already finalized ({existing.get('status')}) with no pending approvals.",
                },
            )
        case_obj = InvestigationCase.model_validate(existing)
        try:
            updated = soc_orchestrator.apply_human_decision(
                case=case_obj,
                decision=req.decision,
                analyst_id=req.analyst_id,
                rationale=req.rationale,
            )
            case_dict = updated.model_dump()
            _, chain_valid = store.finalize_soc_decision_with_audit(
                case_dict=case_dict,
                actor_role=f"HUMAN_ANALYST:{req.analyst_id}",
                action="HITL_CONTAINMENT_APPROVED" if req.decision == "APPROVE" else "HITL_CONTAINMENT_REJECTED",
                reason_code=req.rationale[:80],
            )
        except CaseDecisionConflictError as exc:
            store.restore_soc_investigation_status(existing)
            return JSONResponse(
                status_code=409,
                content={"error": "CASE_ALREADY_FINALIZED", "detail": str(exc)},
            )
        except Exception:
            store.restore_soc_investigation_status(existing)
            raise
        await ws_manager.broadcast({"event_type": "SOC_CASE_UPDATED", "case": case_dict})
        return JSONResponse(status_code=200, content={**case_dict, "audit_chain_valid": chain_valid})

    @app.post("/api/v1/soc/investigations/{case_id}/present-qr")
    def present_soc_incident_qr(case_id: str, req: SocPresentQrRequest, request: Request) -> JSONResponse:
        existing = store.get_soc_investigation(case_id)
        if existing is None:
            return JSONResponse(status_code=404, content={"error": "NOT_FOUND", "detail": f"Case {case_id} not found"})
        k_service_priv, _ = keys["k_service"]
        k_patient_priv, k_patient_pub = keys["k_patient"]
        alert = existing["alert"]
        sd_vc = issue_soc_incident_sd_jwt(
            case_id=case_id,
            verdict=existing["verdict"],
            status=existing["status"],
            window_start_utc=existing["created_at_utc"],
            window_end_utc=existing["updated_at_utc"],
            host_id=alert["host_id"],
            user_id=alert["user_id"],
            src_ip=alert["src_ip"],
            k_service_priv=k_service_priv,
            k_patient_pub=k_patient_pub,
        )
        pres = create_sd_jwt_presentation(
            sd_jwt_vc=sd_vc,
            k_patient_priv=k_patient_priv,
            nonce=req.nonce,
            aud=req.aud,
        )
        origin = _resolve_origin(request, req.base_url)
        verify_url = (
            f"{origin}/verify?vp={quote(pres['sd_jwt_compact'], safe='')}"
            f"&nonce={quote(req.nonce, safe='')}&aud={quote(req.aud, safe='')}"
        )
        existing["sd_jwt_vc"] = pres["sd_jwt_compact"]
        existing["verify_url"] = verify_url
        store.save_soc_investigation(existing)
        return JSONResponse(
            status_code=200,
            content={
                "sd_jwt_compact": pres["sd_jwt_compact"],
                "verify_url": verify_url,
                "masked_fields": pres["masked_fields"],
                "disclosed_fields": pres["disclosed_fields"],
            },
        )

    @app.get("/api/v1/soc/benchmark")
    def get_soc_benchmark() -> dict[str, Any]:
        k_service_priv, _ = keys["k_service"]
        return run_sir_alert_benchmark(k_service_priv=k_service_priv, sbom_sha256=sbom_sha256)

    app.include_router(xai_router)

    return app


app = create_app()
