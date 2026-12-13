# AuraGuard v2.0: Verifiable Medical Telemetry & Privacy-Preserving Health Provenance

**Track:** Health, Privacy & MedTech Security (HackZ'26)  
**Sprint Scope:** 3 Members × 4 Days × 2 Hours/Day (24 Team-Hours Total)

AuraGuard establishes an end-to-end, cryptographically verifiable chain of custody from simulated wearable ECG telemetry to explainable clinical AI receipts, encrypted patient storage, and zero-PII IETF RFC 9901 SD-JWT VC QR presentations.

---

## Team Assignments & Dedicated Branches

Each team member owns a dedicated feature branch and module guide so all three streams build in parallel against frozen Day-1 contracts and merge cleanly into `main`:

| Member | GitHub Handle | Email | Role & Branch | Module Guide & Scope |
| :--- | :--- | :--- | :--- | :--- |
| **Jaswanth** | `@royal5493` | `jaswanthroyal8121@gmail.com` | **Person 1: Edge Telemetry & AI**<br/>`feature/edge-telemetry-ai` *(merged into `main`)* | [`edge-telemetry-ai/README.md`](edge-telemetry-ai/README.md) — Local MIT-BIH clips (`100`, `119`), `0.5–40 Hz` filter + `30–200 BPM` R–R guard, 5s SHA-256 Merkle + `Ed25519` signer, RF model + portable JSON forest + `attribution_indices`, 4-mode `attack_sim.py`. |
| **Tanvi Patibandla** | `@TanviPatibandla` | `TanviPatibandla.19@gmail.com` | **Person 2: Security Backend & VC**<br/>`feature/security-backend` *(merged into `main`)* | [`security-backend/README.md`](security-backend/README.md) — `init_keys.py` (`Ed25519` + `sbom_sha256`), FastAPI `/ingest` guard + `/debug/*` + `/ws/dashboard`, `AES-256-GCM` dual DEK vault + 15m TTL Break-Glass hash chain, HL7 FHIR R4 `Provenance`, pure-Python IETF RFC 9901 `SD-JWT VC` + `kb+jwt`. |
| **Chaitanya Thurangi** | `@CHAITANYA-THURANGI` | `chaitanyathurangi001@gmail.com` | **Person 3: Frontend UI & Pitch**<br/>`feature/frontend-ui` *(merged into `main`)* | [`frontend-ui/README.md`](frontend-ui/README.md) — React (Vite) + Tailwind 3-tab app (`ClinicianMonitor`, `PatientVault`, `ThirdPartyVerifier`), live Recharts ECG + attribution markers, FHIR/Receipt inspector, Break-Glass UI, `/verify?vp=...` QR flow, [`docs/STAGE_DEMO_SCRIPT.md`](docs/STAGE_DEMO_SCRIPT.md) & Google Slides deck. |

---

## Problem Statement: 4 Broken Chain-of-Custody Interfaces

1. **Vulnerable Telemetry Streaming:** Continuous physiological streams (e.g., 360 Hz ECG) are vulnerable to replay, stealth false data injection (FDI), and rate-warp attacks that evade ML-only detectors (`0.49–0.55` AUROC in `IoMT-SecAlarmBench`).
2. **Unverified Clinical AI Inferences:** Static predictions lack cryptographic binding to raw signal digests, preprocessing versions, FDA Sec. 524B SBOM digests, and HL7 AI Transparency on FHIR `Provenance`.
3. **Excessive Data Disclosure:** Sharing full medical PDFs violates India's **DPDP Rules (Nov 2025)** and **ABDM** data minimization, while JSON-LD VCDM parsers expose SSRF and `276,117x` Poison-Graph DoS risks.
4. **The Privacy–Emergency Conflict:** `55%` of medical-device standards lack technical Break-Glass specs (`PMC13822793`); AuraGuard pairs `<2 ms` `AES-256-GCM` dual-wrapped DEKs with reason-coded, **15-minute TTL** Break-Glass access logged in a patient-visible SHA-256 hash chain.

---

## Core Architecture (4 Integrated Subsystems)

1. **Tamper-Evident Edge Telemetry (`edge_sim/` → `POST /api/v1/ingest`)**
   - Streams pre-extracted MIT-BIH (`mitdb/100` normal, `mitdb/119` arrhythmia, Lead `MLII` at `360 Hz`) in **5-second epochs (1,800 samples)** with `0.5–40 Hz` bandpass filtering and `30–200 BPM` R–R plausibility checks.
   - Commits five 1-second chunks into `batch_merkle_root` signed with `K_device` (`Ed25519` / `EdDSA`), enforcing monotonic `seq` and 30-second freshness (`401` / `408` / `409` / `422`).
   - 4-mode `attack_sim.py`: Exact Replay (`409`), Stealth In-Range FDI (`422`), Rate-Warp/Stale Timestamp (`408`), and **Naive-ML (`/api/v1/debug/ml-only`) vs. Crypto-Gate (`/api/v1/ingest`) A/B Bypass Proof**.

2. **Explainable Clinical AI Receipts, SBOM Pinning & HL7 FHIR Provenance (`backend/inference.py`, `backend/fhir_mapper.py`)**
   - Edge HRV triage + pinned central `scikit-learn` Random Forest (`model_v1.joblib`) cross-check (`MATCH` / `DISCREPANCY`).
   - `K_service` (`Ed25519`) signs canonical JSON `InferenceReceipt` binding `waveform_hash`, `batch_merkle_root`, `model_hash`, `sbom_sha256`, and `EXGnet`-style `attribution_indices`.
   - `GET /api/v1/records/{id}/fhir` exports an ABDM-aligned HL7 FHIR R4 `DiagnosticReport` + `Provenance` bundle.

3. **Dual-Wrapped Encrypted Vault & Patient-Visible Break-Glass (`backend/crypto_utils.py`, SQLite)**
   - Per-record 256-bit `DEK` under `AES-256-GCM` (12B nonce + `AAD=record_id`), dual-wrapped for patient and emergency recovery.
   - Break-Glass unlock requires a structured triage `reason_code`, grants a **15-minute TTL**, and appends to a CERT-In 180-day-ready SHA-256 hash-chained `audit_log` visible in Patient Vault (`chain_valid: bool`).

4. **Pure-Python IETF RFC 9901 `SD-JWT VC` + `kb+jwt` Zero-PII QR (`backend/sd_jwt_utils.py`)**
   - Implements genuine `dc+sd-jwt` + Holder Key-Binding (`kb+jwt` binding verifier `nonce`, `aud`, `sd_hash`) in ~25 lines of pure Python (`hashlib`, `base64`, `json`, `cryptography`) — zero external VC libraries (`<0.3 ms` verify).
   - Enforces strict **RFC 8725 `alg in {"EdDSA"}`** allowlisting and offline verification with zero issuer callback.

---

## 4-Day × 2-Hour Sprint Plan (24 Team-Hours)

| Sprint Day | Focus & Milestone | Acceptance Gate |
| :--- | :--- | :--- |
| **Day 1 (Hrs 1–2)** | Freeze Contracts 1–3, `init_keys.py` (`sbom_sha256` + Ed25519), MIT-BIH local clips, `streamer.py`, `POST /api/v1/ingest`, React 3-tab shell | Valid epoch → `200 OK`; replay → `409`; `alg:none`/`HS256` → `401` |
| **Day 2 (Hrs 3–4)** | Pinned RF + `attribution_indices`, 4-mode `attack_sim.py`, `/debug/ml-only`, 30-LOC `fhir_mapper.py`, `AES-256-GCM` + 15m Break-Glass, Clinician Monitor UI | Signed `InferenceReceipt` + FHIR JSON stored encrypted; `/audit` `chain_valid == True` |
| **Day 3 (Hrs 5–6)** | Live `100` → `119` switch stream, 25-LOC `sd_jwt_utils.py` (`/challenge`, `/present`, `/verify`), Patient Vault UI + Verifier View + E2E integration | End-to-end localhost: Naive-ML bypasses vs. Crypto-Gate blocks; RFC 9901 QR passes & rejects replay |
| **Day 4 (Hrs 7–8)** | Hotspot + `ngrok` smartphone QR test (`https://<host>/verify?vp=...`), 8-slide deck, 3-min stage rehearsal, 2-min backup MP4 | Clean 3-min live demo + backup video saved |

---

## Blueprint, Docs & Monorepo Layout

- **[AuraGuard_Rank1_Full_Blueprint.pdf](AuraGuard_Rank1_Full_Blueprint.pdf)** — Complete 11-page technical specification, frozen JSON/SD-JWT wire contracts, SQLite schema, API endpoints, sprint schedule, demo script, and judge Q&A sheet.
- **[docs/conversation_summary.md](docs/conversation_summary.md)** — Design decisions, 2025–2026 regulatory matrix, and 9-paper research synthesis.
- **[handoff.md](handoff.md)** — Session continuity tracker.

```text
auraguard/
├── scripts/        # init_keys.py (Ed25519 + sbom_sha256), extract_mitbih.py
├── edge_sim/       # Pre-extracted MIT-BIH JSON clips, streamer.py, 4-mode attack_sim.py
├── backend/        # FastAPI, crypto_utils.py, sd_jwt_utils.py, fhir_mapper.py, inference.py, SQLite
└── frontend/       # React (Vite) + Tailwind + Recharts + qrcode.react + html5-qrcode
```

---

## Quick Start on Merged `main`

```bash
git clone https://github.com/royal5493/AuraGuard.git
cd AuraGuard

# 1. Install backend & edge Python dependencies
pip install -r backend/requirements.txt -r edge_sim/requirements.txt

# 2. Initialize deterministic Ed25519 keys, 2-of-3 Shamir shares & FDA Sec. 524B sbom_sha256
python scripts/init_keys.py

# 3. Run integrated test suite & offline QA check
python -m pytest -v tests/test_edge_pipeline.py tests/test_security_backend.py
python scripts/run_e2e_demo.py --offline-check

# 4. Run full live stack (in separate terminals)
uvicorn backend.main:app --host 0.0.0.0 --port 8000
cd frontend && npm install && npm run dev -- --host 0.0.0.0 --port 5173
# Open http://localhost:5173/?live=1 and stream MIT-BIH 100 -> 119:
python -m edge_sim.streamer --base-url http://127.0.0.1:8000 --switch-after 2
```

---

## Literature Attribution & Licensing

Research foundations retrieved via `literature-search-arxiv` and `literature-search-europepmc` (see [`.licenses/`](.licenses/) for API terms and license notices):
- `arXiv:2608.26416v2` — https://arxiv.org/abs/2608.26416v2
- `arXiv:2611.04461v2` — https://arxiv.org/abs/2611.04461v2
- `arXiv:2611.03493v2` — https://arxiv.org/abs/2611.03493v2
- `arXiv:2611.28791v2` — https://arxiv.org/abs/2611.28791v2
- `arXiv:2506.12404v2` — https://arxiv.org/abs/2506.12404v2
- `arXiv:2505.09034v1` — https://arxiv.org/abs/2505.09034v1
- `PMC13822793` — https://europepmc.org/article/PMC/PMC13822793
- `PMC13415448` — https://europepmc.org/article/PMC/PMC13415448
- `PMC13606638` — https://europepmc.org/article/PMC/PMC13606638
