# AuraGuard v2.0 — Imported Conversation Context & Research Synthesis

**Source Conversation:** `AuraGuard Verifiable Medical Telemetry` (`ede92ec0-7941-45bd-ac88-f388f6ec8b5e`, created `2026-12-10`, upgraded to v2.0 `2026-12-11`)  
**Workspace:** `c:\projects\AuraGuard`  
**Full 11-Page Visual Blueprint:** [AuraGuard_Rank1_Full_Blueprint.pdf](../AuraGuard_Rank1_Full_Blueprint.pdf)

> **Note:** Antigravity conversations bind `metadata.projectId` immutably at creation (`outside-of-project`), so the original chat thread could not be moved in the UI sidebar. This document preserves all decisions, scope boundaries, 2025–2026 standards mapping, and peer-reviewed research findings directly inside the `AuraGuard` project repository.

---

## 1. Strategic Ranking & Scope Decision (24 Team-Hour Budget)

- **Hackathon Context:** HackZ'26 — *Health, Privacy & MedTech Security*
- **Hard Team Constraint:** **3 members × 4 days × 2 hours/day = 24 person-hours total** (8 hours per member).
- **Candidate Comparison:**
  1. **Rank #1 (Selected): Scoped AuraGuard v2.0 (Core MVP)** — ~21–24 hrs feasibility. Delivers a live MIT-BIH ECG stream, 4-mode attack guard (with live Naive-ML vs. Crypto-Gate A/B proof), signed `InferenceReceipt` + `sbom_sha256` + HL7 FHIR `Provenance`, `AES-256-GCM` dual-wrapped vault with 15-min TTL patient-visible Break-Glass log, and pure-Python **IETF RFC 9901 SD-JWT VC** (`dc+sd-jwt` + `kb+jwt`) dynamic QR verification in ~25 LOC with zero extra VC/FHIR external dependencies.
  2. **Rank #2 (Deferred): Personal Health Vault + Forensic Canary PDFs (Option 3)** — ~35+ hrs; fragile security claim because WhatsApp/messengers strip PDF metadata/watermarks and modern viewers block tracking beacons.
  3. **Rank #3 (Deferred): Full Unscoped Spec** — ~50+ hrs; dual DL tiers, digest-only bandwidth routing, 2-of-3 Shamir key reconstruction, CP-ABE (`150–561 ms`), and ZKP range proofs risk half-working demos under an 8h/member limit.

### Explicit MVP vs. Stretch Boundaries
- **Core MVP (Build in 24 Hours):**
  - Subsystem 1: Local MIT-BIH (`mitdb/100`, `mitdb/119`, 360 Hz `MLII`) 5-second epoch batcher + `0.5–40 Hz` bandpass + `30–200 BPM` R–R plausibility guard + SHA-256 Merkle root + monotonic `seq` + 30s freshness + Ed25519 (`EdDSA`) signature + 4-mode `attack_sim.py`.
  - Subsystem 2: Edge HRV triage (`NORMAL` / `ARRHYTHMIA`) + pinned central `scikit-learn` RF classifier (`model_v1.joblib`) + canonical JSON `InferenceReceipt` pinning `waveform_hash`, `batch_merkle_root`, `model_hash`, `sbom_sha256`, and `attribution_indices` + `GET /api/v1/records/{id}/fhir` (HL7 FHIR R4 `DiagnosticReport` + `Provenance`).
  - Subsystem 3: Per-record 256-bit `DEK` under `AES-256-GCM` (12B nonce + AAD=`record_id`), dual-wrapped (`wrapped_dek_patient`, `wrapped_dek_emergency`), structured reason-coded Break-Glass with **15-minute TTL** and SHA-256 hash-chained `audit_log` visible in Patient Vault UI (`chain_valid: bool`).
  - Subsystem 4: Pure-Python IETF **RFC 9901 SD-JWT VC** (`dc+sd-jwt`) + Holder Key-Binding (`kb+jwt` over `nonce`, `aud`, `sd_hash`) + strict **RFC 8725 `alg in {"EdDSA"}`** allowlist + offline verification with zero issuer callback (`< 0.3 ms`).
- **Stretch / Production Roadmap (Slides or Day-3 Extra Time):**
  - 2-of-3 Custodian Shamir Secret Sharing over GF(256) for `K_recovery` (Day-3 stretch toggle if ahead of schedule).
  - Digest-only bandwidth optimization for routine epochs.
  - Hardware HSM / Secure Element (`K_device`) and Zero-Knowledge (`BBS+` / `zk-SNARK`) range proofs.

---

## 2. 2025–2026 Regulatory & Standards Baseline

| Standard / Regulation | Active Mandate | AuraGuard v2.0 Implementation |
| --- | --- | --- |
| **India DPDP Rules** (Notified Nov 14, 2025) | Late-2026 Consent Manager rollout; Rule 7 "without delay" + **72h** detailed breach notice; strict data minimization | Salted `_sd` disclosures withhold raw ECG/PII (`patient_name`, `abha_id`); Patient Vault surfaces every Break-Glass access |
| **CERT-In Sec. 70B & ABDM HIE-CM / FHIR** | **6-hour** cyber incident reporting & **180-day** local ICT log retention; ABDM HIE-CM consent + HL7 FHIR R4 (M1–M3) | Append-only SHA-256 hash-chained `audit_log` + `/api/v1/records/{id}/fhir` exporting FHIR `DiagnosticReport` & `Provenance` |
| **FDA Sec. 524B & HL7 AI Transparency on FHIR / SCITT** | Premarket **SBOM** + postmarket security management; AI `Provenance` tagging linking `Device` and model version | `InferenceReceipt` pins `model_hash` + `sbom_sha256` (`pip freeze` SHA-256) + `attribution_indices` + FHIR `Provenance` |
| **IETF RFC 9901, RFC 8725 & OpenID4VP 1.0** | Standardized Selective Disclosure JWT (`dc+sd-jwt`); JWT BCP prohibiting `alg:none` and key-confusion downgrades | ~25-LOC pure-Python `verify_sd_jwt_vp()` enforcing `alg == "EdDSA"` only, `_sd` digest checks, and single-use `nonce` |

---

## 3. Peer-Reviewed Research Evidence Base (9 Full-Text Papers)

Literature retrieved via `literature-search-arxiv` and `literature-search-europepmc` (see `.licenses/` for API terms and license notices):

1. **Ugwuabonyi & Perkins (2026)**, *IoMT-SecAlarmBench: A Semi-Synthetic Counterfactual Benchmark for Integrity Attacks in IoMT* — https://arxiv.org/abs/2608.26416v2  
   - Finding: 6 unsupervised detectors + HR/PTT coherence score only `0.49–0.55` AUROC against replay & rate-warp; joint replay suppresses `48%` of alarms; RF fails events (`F1 ≤ 0.02`).  
   - Impact: Drove 4-mode `attack_sim.py` (Replay `409`, Stealth FDI `422`, Rate-Warp/Stale `408`, and live `/api/v1/debug/ml-only` vs. `/api/v1/ingest` A/B bypass proof).
2. **Fujie & Suzuki (2026)**, *A Security Analysis of Verifiable Credential Verification Pipelines: Attack Surface Arising from JSON-LD/RDFC Canonicalization Compared with SD-JWT VC and mdoc* — https://arxiv.org/abs/2611.04461v2  
   - Finding: W3C VCDM JSON-LD/RDFC exposes pipelines to SSRF (`169.254.169.254`) and `278x–276,117x` Poison-Graph DoS (`1,196 B` → `13.5 s`), plus JWT algorithm confusion.  
   - Impact: Replaced custom QR JSON with RFC 9901 `dc+sd-jwt` + RFC 8725 strict `alg == "EdDSA"` allowlisting.
3. **Fujie & Suzuki (2026)**, *An Empirical Evaluation of Signing and Verification Performance of Verifiable Credential Formats: A Cross-Language Benchmark of SD-JWT VC, W3C VCDM, and mdoc* — https://arxiv.org/abs/2611.03493v2  
   - Finding: Benchmarks 5-of-20 `SD-JWT VC` verification at `0.298 ms` using ~10 LOC in pure Python.  
   - Impact: Validated zero-dependency pure-Python `sd_jwt_utils.py` inside the 24-hour budget.
4. **Nagarajan & Polachan (2026)**, *Design and Validation of a Wearable ECG Device with Optimized TinyML Models for On-Device Arrhythmia Detection and Multi-Class Beat Classification* — https://arxiv.org/abs/2611.28791v2  
   - Finding: 360 Hz 5-second ECG epochs (`1,800` samples) with `0.5–40 Hz` bandpass filtering and R–R plausibility bounds (`30–200 BPM`) catch detached leads and skipped `N-V-N` beat anomalies.  
   - Impact: Added bandpass preprocessing + `rr_plausibility` checks in `edge_sim/streamer.py` and ingest verification.
5. **Showrav et al. (2025)**, *EXGnet: a single-lead explainable-AI guided multiresolution network with train-only quantitative features for trustworthy ECG arrhythmia classification* — https://arxiv.org/abs/2506.12404v2  
   - Finding: Aligning R-peak HRV attribution markers to waveform regions improves clinical auditability.  
   - Impact: Embedded `attribution_indices` inside `InferenceReceipt` for Clinician Monitor overlays.
6. **Ohashi (2025)**, *Multiparty Selective Disclosure using Attribute-Based Encryption* — https://arxiv.org/abs/2505.09034v1  
   - Finding: Benchmarks CP-ABE policy operations at `150–561 ms` vs. `5–10 ms` SD-JWT.  
   - Impact: Validated keeping `<2 ms` `AES-256-GCM` dual-wrapped DEKs on the hot path.
7. **Jahed et al. (2026)**, *Cybersecurity-Related Standards for Connected Medical Devices in the European Union: Systematic Review* — https://europepmc.org/article/PMC/PMC13822793  
   - Finding: `81.8%` (18/22) of medical-device standards lack technical specificity; de-identification (`50%`) and emergency break-glass (`55%`) are the weakest controls.  
   - Impact: Prioritized structured triage reason codes + 15-min TTL Break-Glass + salted SD-JWT disclosures.
8. **Parrish (2026)**, *A Portable, Patient-Possessed Health Record: Architecture for Care Coordination as an Alternative to Centralized Data Aggregation* — https://europepmc.org/article/PMC/PMC13415448  
   - Finding: Centralized verification callbacks create patient surveillance trails.  
   - Impact: Enforced offline QR verification (zero issuer callback) and patient-visible Break-Glass logs.
9. **Kilitci & Calayır (2026)**, *Digital Pathology Archives as Long-Term Clinical Memory: A Self-Sovereign Identity-Based Governance Model* — https://europepmc.org/article/PMC/PMC13606638  
   - Finding: Combines off-chain encrypted clinical archives with immutable hash-chained audit logs and dynamic consent.  
   - Impact: Reinforced encrypted SQLite vault + SHA-256 `audit_log` architecture.

*(Note: Local cached copies of the 9 papers and the PDF generator script `generate_auraguard_pdf.py` remain stored in the originating conversation brain directory `C:\Users\chait\.gemini\antigravity\brain\ede92ec0-7941-45bd-ac88-f388f6ec8b5e\scratch\` to keep this repository free of large third-party binaries.)*
