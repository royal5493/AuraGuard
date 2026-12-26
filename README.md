# AuraGuard & AuraGuard Sentinel (PS-06 Agentic SOC + Verifiable Telemetry)

**Active Event Target:** **GENISYS '27 — Problem Statement 06 (`Sentinel: Agentic SOC Analyst`)**, E-Summit '27, MNIT Jaipur  
**Original Base:** **AuraGuard v2.0** (Verifiable Medical Telemetry, Signed Clinical AI Receipts & RFC 9901 SD-JWT VC)

AuraGuard Sentinel combines a **5-agent least-privilege SOC investigation system** (`observe → plan → tool → verify → re-plan → HITL containment`) with AuraGuard's **cryptographic chain of custody** (`Ed25519` / RFC 8725 `alg == "EdDSA"`, CERT-In 180d SHA-256 hash-chained `audit_log`, `AES-256-GCM` dual-wrapped DEKs, and pure-Python **IETF RFC 9901 `SD-JWT VC`** Zero-PII QR proofs).

---

## AICUXORA 2027 PS-6 (Defense PS-02): Trustworthy, Causal & Uncertainty-Aware Explainable AI (`trust_xai/`)

![AuraGuard PS-6 Causal XAI Architecture](docs/architecture_ps6.png)

Additive PS-6 framework integrated cleanly atop AuraGuard's verified MIT-BIH arrhythmia classifier alongside standard clinical and causal benchmarks (`causal_synthetic`, `breast_cancer` WDBC, and `auraguard_ecg` MIT-BIH):

- **10-Slide Technical Deck & Live Script:** [`docs/AuraGuard_PS6_Trustworthy_XAI_Deck.pdf`](docs/AuraGuard_PS6_Trustworthy_XAI_Deck.pdf) (`10` slides) · [`docs/PS6_DEMO_SCRIPT_3MIN.md`](docs/PS6_DEMO_SCRIPT_3MIN.md)
- **Hybrid Attribution & Adaptive Weighting (`trust_xai/explainers.py`, `trust_xai/adaptive_hybrid.py`):** Exact Coalitional SHAP (`2^M` subsets for `M<=9`, antithetic constrained Kernel SHAP for `M>9`) combined with Huber-IRLS Robust LIME (`n=200`) using dynamically adapted weights `(alpha_shap, beta_lime, gamma_causal)` driven by local surrogate `R^2`, noise stability gap, split-conformal uncertainty, and spurious proxy load.
- **Causal Feature Analysis (`trust_xai/causal_analyzer.py`):** Regularized precision-matrix partial correlations + Pearl backdoor interventional `do(X_j)` attribution isolating true causal drivers from confounded proxies (`X3_confounder_proxy`, `hospital_site_proxy`, `sensor_clock_drift`), paired with explicit *Correlation ≠ Causation* scope limits.
- **Uncertainty, Noise Stability & Adversarial Robustness (`trust_xai/stability_adversarial.py`, `trust_xai/benchmark.py`):** Non-parametric bootstrap 90% attribution CIs + split-conformal prediction reliability (`HIGH`/`MEDIUM`/`LOW`), empirical Gaussian noise consistency (`Cosine`, `Spearman rho`, `Top-3 Jaccard`, scale-invariant Lipschitz `L_e`), and gradient-free PGD `L_inf` explanation-fooling probes.
- **Measured 3-Dataset Validation (`python -c "from trust_xai import run_ps6_benchmark; ..."`):**

| Method | Noise Cosine (`↑`) | Spearman `ρ` (`↑`) | Lipschitz `L_e` (`↓`) | Causal P@3 (`↑`) | Spurious Top-3 (`↓`) | Adv Shift (`↓`) | Unc Coverage |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Standalone LIME | `0.8797` | `0.6116` | `3.5561` | `0.7778` | `44.44%` | `38.57%` | `—` |
| Standalone SHAP | `0.9696` | `0.9070` | `1.6899` | `0.7037` | `83.33%` | `16.74%` | `—` |
| Fixed 50/50 Blend | `0.9466` | `0.7878` | `2.5892` | `0.7222` | `72.22%` | `27.65%` | `—` |
| **Adaptive CausalSHAP-LIME (Proposed)** | **`0.9820`** | **`0.9226`** | **`1.2394`** | **`1.0000`** | **`0.00%`** | **`11.64%`** | **`96.67%`** |

- **FastAPI & React Workbench (`backend/xai_router.py`, `frontend/src/pages/TrustXaiDesk.tsx`):** Mounted at `/api/v1/xai/{datasets,explain,benchmark}` and accessible in the UI via the **`Trustworthy XAI (PS-6)`** tab (`/?tab=xai`).

---

## GENISYS '27 PS-06 Milestones & Deliverables

- **Submission Deck (10-Slide Light Executive `.pptx`):** [`docs/AuraGuard_Sentinel_GENISYS27_Round1.pptx`](docs/AuraGuard_Sentinel_GENISYS27_Round1.pptx) (`420,007` bytes, full PS-06 & 100-point rubric coverage + `300 DPI` benchmark visual — *synced with Google Slides prior to portal upload before **21 Dec 2026, 1:29 PM IST**)*
- **Live Stage Playbook:** [`docs/GENISYS27_DEMO_SCRIPT.md`](docs/GENISYS27_DEMO_SCRIPT.md)
- **Design Specification:** [`docs/superpowers/specs/2026-12-16-genisys27-sentinel-design.md`](docs/superpowers/specs/2026-12-16-genisys27-sentinel-design.md)
- **Agentic SOC Engine (`sentinel_soc/`):**
  - `SentinelOrchestrator` + 5 specialised least-privilege agents (`TriageAgent`, `LogCorrelationAgent`, `IdentityContextAgent`, `ThreatIntelAgent`, `ResponseGovernorAgent`) + optional **`gemini-4-hydrogen`** (`x-goog-api-key` header) reasoning enrichment with deterministic offline fallback.
  - **Alert-Bench Empty-Query Guard (`arXiv:2612.08243v1`) & Negotiation/Injection Shield (`arXiv:2612.29325v1`):** Empty EDR responses force a compensating **`RE-PLAN`** instead of false dismissal, while `sanitize_untrusted_telemetry()` strips obfuscated Unicode/zero-width control characters and flags indirect prompt-injection attempts (`AML.T0051`) inside `<untrusted_alert>` boundaries.
  - **Mandatory HITL & RBAC Broker (`sentinel_soc/tools.py`):** Blocks unauthorized scope escalation (`CAPABILITY_DENIED`), binds every broker action via domain-separated length-committed SHA-256 **`tool_merkle_root`**, enforces single-use action-bound **`Ed25519` (`EdDSA`) HITL JWS tokens** (`jti` replay protection + SQLite WAL atomic CAS `409 CASE_ALREADY_FINALIZED`), and runs post-action `verify_containment_state()`.
  - **UI Workspace (`frontend/src/pages/SentinelSocDesk.tsx`):** Accessible via the **`Agentic SOC (GENISYS '27)`** tab (`/?live=1&tab=soc`), featuring scoped 5-agent roster, orchestrator plan DAG, reconstructed attack timeline, **`Test Prompt-Injection Shield`** interactive probe, copyable `SHA-256` & `tool_merkle_root` evidence ledger, `Ed25519` receipt JSON inspector/exporter, interactive `Recharts` benchmark comparison, and Zero-PII QR escalation.

---

## Team Assignments & Handover (`royal5493/AuraGuard`)

| Member | GitHub Handle | Email | Role & Scope |
| :--- | :--- | :--- | :--- |
| **Jaswanth** | `@royal5493` | `jaswanthroyal8121@gmail.com` | **Person 1:** `edge_sim/` Telemetry & `sentinel_soc/telemetry_store.py` / `benchmark.py` (Issues `#15`, `#16`, `#19`, `#20`) |
| **Tanvi Patibandla** | `@TanviPatibandla` | `TanviPatibandla.19@gmail.com` | **Person 2 (Original Spec — Handed Over 20 Dec):** Initial architecture spec for `sentinel_soc/` & HITL workflow (Issues `#15`, `#17`) |
| **Chaitanya Thurangi** | `@CHAITANYA-THURANGI` | `chaitanyathurangi001@gmail.com` | **Person 3 + Person 2 Completion (20 Dec):** `frontend/` (`SentinelSocDesk.tsx`, `ClinicianMonitor`, `PatientVault`, `ThirdPartyVerifier`), 10-Slide GENISYS '27 `.pptx`, AND completed/hardened `sentinel_soc/agents.py`, `tools.py`, `backend/db/store.py` WAL/CAS & `backend/main.py` security hardening (Issues `#15`, `#17`, `#18`, `#19`, `#20`) |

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
python -m pytest -v tests/test_edge_pipeline.py tests/test_security_backend.py tests/test_sentinel_soc.py tests/test_xai_engine.py tests/test_xai_api.py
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
