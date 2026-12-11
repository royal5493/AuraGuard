# Person 2 — Security Backend & VC (`feature/security-backend`)

**Assigned Owner:** `@TanviPatibandla` (`TanviPatibandla.19@gmail.com`)  
**Time Budget:** 4 Days × 2 Hours/Day (8 Hours Total)  
**Assigned GitHub Issues:** `#1` (Contracts), `#5` (`init_keys` + `/ingest` + `/ws/dashboard`), `#6` (`InferenceReceipt`, FHIR `Provenance`, `AES-256-GCM` Vault & 15m Break-Glass), `#7` (25-LOC Pure-Python IETF RFC 9901 `SD-JWT VC` + `kb+jwt`), `#9` (Day 3 E2E), `#10` (Day 4 QA/Demo)  
**Full Blueprint:** [`../AuraGuard_Rank1_Full_Blueprint.pdf`](../AuraGuard_Rank1_Full_Blueprint.pdf)

---

## Core Deliverables (AuraGuard v2.0)

- **`scripts/init_keys.py`:** Deterministically generate test `Ed25519` keypairs (`K_device`, `K_service`, `K_patient`, `K_recovery`) under `keys/*.pem` + compute pinned `sbom_sha256` (`pip freeze` SHA-256 for FDA Sec. 524B alignment).
- **`backend/main.py` & `backend/db/schema.sql`:**
  - `POST /api/v1/ingest`: Enforces strict **RFC 8725 `alg == "EdDSA"`** allowlist (rejects `alg:none` / `HS256` with `401`), `K_device` Ed25519 signature (`401`), monotonic `seq` (`409 REPLAY_DETECTED`), `<= 30s` freshness (`408 STALE_TIMESTAMP`), and `batch_merkle_root` + 1,800-sample / R–R lead plausibility (`422 MERKLE_MISMATCH`). Broadcasts valid epochs & blocked attack alerts over `WS /ws/dashboard`.
  - `POST /api/v1/debug/ml-only`: Naive ML bypass endpoint running the classifier *without* the Tier 2 crypto gate to prove `IoMT-SecAlarmBench` (`arXiv:2608.26416v2`) vulnerability live on stage.
- **`backend/inference.py` & `backend/fhir_mapper.py`:**
  - Runs pinned `model_v1.joblib`, compares against `edge_triage` (`MATCH` / `DISCREPANCY`), embeds `attribution_indices` (`arXiv:2506.12404v2`), `model_hash`, and `sbom_sha256`, and signs canonical JSON `InferenceReceipt` with `K_service`.
  - `GET /api/v1/records/{id}/fhir` (~30 LOC): Exports ABDM-aligned HL7 FHIR R4 `DiagnosticReport` + AI-tagged `Provenance` JSON bundle.
- **`backend/crypto_utils.py` (Vault & 15m TTL Break-Glass):**
  - Encrypts each verified record with a fresh 256-bit `DEK` under `AES-256-GCM` (12B nonce + `AAD=record_id`), stored dual-wrapped (`wrapped_dek_patient`, `wrapped_dek_emergency`).
  - `POST /api/v1/records/{id}/decrypt` + `GET /api/v1/audit`: Break-Glass unlocks enforce structured triage `reason_code` (`EMERG-CODE-BLUE` / `EMERG-ED-TRIAGE`), **15-minute TTL**, and CERT-In 180-day-ready SHA-256 hash-chained `audit_log` (`chain_valid: bool`).
- **`backend/sd_jwt_utils.py` (~25-LOC Pure-Python IETF RFC 9901 `SD-JWT VC` + `kb+jwt`):**
  - Uses only Python built-ins (`hashlib`, `base64`, `json`) + `cryptography` — **zero external VC/JSON-LD libraries** (`0.298 ms` verify, immune to JSON-LD SSRF & `276,117x` DoS, `arXiv:2611.04461v2` / `2611.03493v2`).
  - Powers `POST /api/v1/challenge` (60s single-use nonce), `POST /api/v1/present` (`dc+sd-jwt` + `kb+jwt`), and `POST /api/v1/verify` (strict `EdDSA`, `_sd` digest matching, `sd_hash` + `nonce` + `aud` check, zero issuer callback).

---

## 4-Day Sprint Checklist (2 Hours/Day)

- **Day 1 (Hrs 1–2):** 30m team sync to freeze Contracts 1–3 (`#1`). Write `scripts/init_keys.py`, SQLite `schema.sql`, and FastAPI `POST /api/v1/ingest` + `WS /ws/dashboard` (`#5`). Pass Gate 1 (`200 OK` vs `409` / `401`).
- **Day 2 (Hrs 3–4):** Wire `inference.py` (`sbom_sha256`, `attribution_indices`), `fhir_mapper.py`, `/debug/ml-only`, `AES-256-GCM` vault, and 15m Break-Glass hash-chain (`/audit`) (`#6`). Pass Gate 2.
- **Day 3 (Hrs 5–6):** Implement ~25-LOC `sd_jwt_utils.py` (`dc+sd-jwt` + `kb+jwt`) + `/challenge`, `/present`, `/verify` (`#7`, `#9`). *(Stretch only if ahead: 2-of-3 Shamir toggle.)* Pass Gate 3.
- **Day 4 (Hrs 7–8):** Expose demo via `ngrok` / Cloudflare Tunnel on mobile hotspot and verify phone QR scan (`#10`).

---

## Tech Stack & Install Command (Zero Extra VC/FHIR Packages)

```bash
pip install fastapi "uvicorn[standard]" cryptography pydantic
```
