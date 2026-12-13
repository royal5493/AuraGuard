# Person 2 — Security Backend & VC (`feature/security-backend`)

**Assigned Owner:** `@TanviPatibandla` (`TanviPatibandla.19@gmail.com`)  
**Time Budget:** 4 Days × 2 Hours/Day (8 Hours Total)  
**Assigned GitHub Issues:** `#1` (Contracts), `#5` (`init_keys` + `/ingest` + `/ws/dashboard`), `#6` (`InferenceReceipt`, FHIR `Provenance`, `AES-256-GCM` Vault & 15m Break-Glass), `#7` (25-LOC Pure-Python IETF RFC 9901 `SD-JWT VC` + `kb+jwt`), `#9` (Day 3 E2E), `#10` (Day 4 QA/Demo)  
**Full Blueprint:** [`../AuraGuard_Rank1_Full_Blueprint.pdf`](../AuraGuard_Rank1_Full_Blueprint.pdf)

---

## Implementation Status (Days 1–3 Complete on `feature/security-backend`)

1. **Frozen Shared Contracts Sync (`shared_contracts/` — `#1`):**
   - Synced `telemetry_epoch_packet.schema.json`, `inference_receipt.schema.json`, `sd_jwt_presentation.schema.json`, and `api_endpoints.md`.
2. **Deterministic Key & FDA Sec. 524B SBOM Bootstrap (`scripts/init_keys.py` — `#1`, `#5`):**
   - Generates `Ed25519` test keypairs (`k_device`, `k_service`, `k_patient`, `k_recovery`) under `keys/*.pem`.
   - Generates **2-of-3 Shamir Secret Sharing** custodian shares over GF(256) (`keys/k_recovery_shares.json`) for `K_recovery` (`CUSTODIAN_CLINICIAN`, `CUSTODIAN_REGISTRAR`, `CUSTODIAN_ADMIN`).
   - Computes and pins `sbom_sha256` (`pip freeze` / package metadata SHA-256) in `keys/sbom_manifest.json` & `keys/sbom_sha256.txt`.
3. **FastAPI Tier 2 Crypto Gate, SQLite Vault & WebSocket (`backend/main.py`, `backend/db/schema.sql`, `backend/db/store.py` — `#5`):**
   - `POST /api/v1/ingest`: Enforces strict **RFC 8725 `alg == "EdDSA"`** (`401 ALG_NOT_ALLOWED`), device allowlist (`401 UNKNOWN_DEVICE`), `K_device` Ed25519 signature (`401 INVALID_SIGNATURE`), monotonic `seq` (`409 REPLAY_DETECTED`), `<= 30s` freshness (`408 STALE_TIMESTAMP`), and 5×1s SHA-256 Merkle + 30–200 BPM R–R plausibility guard (`422 MERKLE_MISMATCH`).
   - `WS /ws/dashboard`: Broadcasts `EPOCH_VERIFIED`, `ATTACK_BLOCKED`, and `NAIVE_ML_BYPASS` events in real time to `ClinicianMonitor.tsx`.
   - `POST /api/v1/debug/ml-only`: Naive ML bypass endpoint (`crypto_checked: false`) powering the live `IoMT-SecAlarmBench` (`arXiv:2608.26416v2`) A/B proof.
4. **Verifiable AI Receipts, HL7 FHIR Provenance & AES-256-GCM Dual-Wrapped Vault (`backend/inference.py`, `backend/fhir_mapper.py`, `backend/crypto_utils.py` — `#6`):**
   - Loads pinned `model_v1.joblib` (preferring `edge_sim/models/model_v1.joblib` when merged, else `backend/models/model_v1.joblib`), extracts the 6 HRV/morphological features, computes `EXGnet`-style `attribution_indices` (`arXiv:2506.12404v2`), checks `edge_consistency` (`MATCH` / `DISCREPANCY`), and signs canonical `InferenceReceipt` with `K_service`.
   - `GET /api/v1/records/{id}/fhir`: Exports ABDM-aligned HL7 FHIR R4 `Bundle` (`DiagnosticReport` + `AI-Provenance`).
   - Encrypts verified telemetry with a fresh 256-bit `DEK` under `AES-256-GCM` (12B nonce + `AAD=record_id`), dual-wrapped via X25519 ECDH + HKDF-SHA256 for `K_patient` and `K_recovery`.
   - `GET /api/v1/records`, `POST /api/v1/records/{id}/decrypt`, `GET /api/v1/audit`: Enforces structured Break-Glass triage `reason_code` (`EMERG-CODE-BLUE` / `EMERG-ED-TRIAGE` / `EMERG-CARDIAC-ARREST`), **15-minute TTL (`900s`)**, optional 2-of-3 Shamir share reconstruction, and CERT-In 180d SHA-256 hash-chained `audit_log` (`chain_valid: bool`).
5. **Pure-Python IETF RFC 9901 `SD-JWT VC` + `kb+jwt` (`backend/sd_jwt_utils.py` — `#7`):**
   - Zero external VC/JSON-LD libraries (`hashlib`, `base64`, `json` + `cryptography` only).
   - Powers `POST /api/v1/challenge` (60s single-use nonce), `POST /api/v1/present` (masks `patient_name`, `abha_id`, `raw_waveform_ref`, `confidence` in salted `_sd` digests, signs `kb+jwt` with `K_patient`), and `POST /api/v1/verify` (strict RFC 8725 `alg == "EdDSA"`, `_sd` digest validation, `sd_hash` + single-use nonce check, zero issuer callback).

---

## Run & Verify Locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt pytest httpx jsonschema

# 1. Generate dev keypairs, 2-of-3 Shamir shares & FDA Sec. 524B sbom_sha256
python scripts/init_keys.py

# 2. Run backend verification suite
pytest -v tests/test_security_backend.py

# 3. Start FastAPI server (port 8000; pairs with Vite proxy on :5173)
uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
```

### Day 4 Tunneling (for Smartphone QR Scan to `/verify?vp=...`)
```bash
# With Vite running on :5173 (proxies /api & /ws -> :8000):
ngrok http 5173
# or: cloudflared tunnel --url http://localhost:5173
```
