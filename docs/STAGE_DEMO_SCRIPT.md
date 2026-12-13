# AuraGuard v2.0 — 3-Minute Live Stage Demo & Judge Defense Playbook (Issues #10, #11)

**Target Timing:** `3:00` total across 4 crisp live beats + `2:00` backup screen-recorded video ready locally.  
**Team Roles:**
- **Person 1 — Jaswanth (`@royal5493`):** Runs `edge_sim/streamer.py` (`mitdb/100` → `119`) & `edge_sim/attack_sim.py` (4 attack modes) in Terminal 2.
- **Person 2 — Tanvi (`@TanviPatibandla`):** Runs FastAPI backend (`uvicorn backend.main:app --port 8000`) in Terminal 1 & verifies hotspot/`ngrok` tunnel.
- **Person 3 — Chaitanya (`@CHAITANYA-THURANGI`):** Drives Pitch Deck + Clinician Monitor, Patient Vault, and smartphone/laptop Third-Party Verifier (`http://localhost:5173/?live=1`).

---

## Pre-Stage 5-Minute Checklist

1. Connect **demo laptop + smartphone** to your **own mobile hotspot** (never rely on venue Wi-Fi).
2. Confirm offline MIT-BIH clips exist locally (`edge_sim/data/mitdb_100.json`, `edge_sim/data/mitdb_119.json`) and verify once:
   ```powershell
   python scripts/run_e2e_demo.py --offline-check
   ```
3. Start Backend (Terminal 1) and Frontend (Terminal 2):
   ```powershell
   # Terminal 1 (Backend :8000)
   python scripts/init_keys.py
   uvicorn backend.main:app --host 0.0.0.0 --port 8000

   # Terminal 2 (Frontend :5173 — proxies /api and /ws to :8000)
   cd frontend
   npm run dev -- --host 0.0.0.0 --port 5173
   ```
4. Expose Frontend (`:5173`) for real smartphone QR scanning (Terminal 3):
   ```powershell
   ngrok http 5173
   # Open the https://<subdomain>.ngrok-free.app/?live=1 URL on laptop so QR codes embed the public HTTPS host!
   ```
5. Keep the **2-minute backup MP4 screen recording** open in a media player tab on your second workspace as an instant fallback.

---

## Timed 3-Minute Choreography

### Beat 1 (`0:00 – 0:40`) — Authenticated ECG Stream & Clinical Calibration
- **Presenter (Chaitanya + Jaswanth):**
  - Open Clinician Monitor (`?live=1` connected to `WS /ws/dashboard`).
  - Jaswanth runs:
    ```powershell
    python -m edge_sim.streamer --base-url http://127.0.0.1:8000 --switch-after 2
    ```
  - **On Screen:** Lead `MLII` (`360 Hz`, `25 mm/s`, `10 mm/mV`) scrolls cleanly. Point out the green **`MERKLE & EdDSA VERIFIED`** banner, `0.5–40 Hz` bandpass + `30–200 BPM` R–R Plausibility Gate, and automatic transition from `mitdb/100` (Normal Sinus) to `mitdb/119` (`ARRHYTHMIA_SUSPECTED`) with highlighted R-peak `attribution_indices`.
  - **Key Line:** *"Every 5-second ECG window is Merkle-hashed across 1-second chunks and signed with device Ed25519 keys before leaving the wearable."*

### Beat 2 (`0:40 – 1:30`) — Naive-ML Bypass vs. AuraGuard Crypto Gate (`IoMT-SecAlarmBench`)
- **Presenter (Jaswanth + Chaitanya):**
  - Jaswanth runs (or Chaitanya clicks **`4. Naive-ML A/B Proof`** on Clinician Monitor):
    ```powershell
    python -m edge_sim.attack_sim --mode all --base-url http://127.0.0.1:8000
    ```
  - **On Screen:**
    1. Left A/B card: `POST /api/v1/debug/ml-only` (no crypto gate) **accepts** the stealth `+0.35 mV` FDI perturbation as `NO_ARRHYTHMIA` (confirming `IoMT-SecAlarmBench` `arXiv:2608.26416v2`'s `0.49–0.55` AUROC finding).
    2. Right A/B card & Red Banner: AuraGuard's `/api/v1/ingest` deterministically blocks `HTTP 422 MERKLE_MISMATCH`, `HTTP 409 REPLAY_DETECTED`, and `HTTP 408 STALE_TIMESTAMP` **before inference runs**.
  - **Key Line:** *"AI anomaly detection alone can't spot forged vitals — cryptographic chain-of-custody stops stealth injection before it ever reaches the clinical classifier."*

### Beat 3 (`1:30 – 2:15`) — Verifiable AI Receipt, HL7 FHIR Provenance & 15m Break-Glass
- **Presenter (Chaitanya + Tanvi):**
  - Click the flagged `mitdb/119` epoch → show **`InferenceReceipt`** (`model_hash`, FDA Sec. 524B `sbom_sha256`, `batch_merkle_root`, `attribution_indices`, `service_signature`).
  - Switch inspector sub-tab to **`HL7 FHIR Provenance`** → show ABDM-ready `DiagnosticReport` + `AI-Provenance` (`AIAST`).
  - Switch to **Patient Vault** → show raw waveforms encrypted at rest (`AES-256-GCM`) → trigger **`Break-Glass (15m TTL)`** (`EMERG-CODE-BLUE`) → highlight the new entry appended to the patient-visible SHA-256 audit chain (`chain_valid: true` + `2-of-3 Shamir Reconstructed` if shares are generated).
  - **Key Line:** *"Emergency clinicians get 15-minute audited access without master-key sprawl, and the patient sees every unwrap in a tamper-evident CERT-In 180-day audit chain."*

### Beat 4 (`2:15 – 3:00`) — Pure-Python IETF RFC 9901 SD-JWT Zero-PII QR & Anti-Replay
- **Presenter (Chaitanya):**
  - In **Patient Vault**, click **`Generate Zero-PII SD-JWT QR`** → point out masked `_sd` fields (`patient_name`, `abha_id`, `raw_ecg_waveform`, `confidence`) vs. disclosed claim (`NO_ARRHYTHMIA_DETECTED` + evaluated window + `model_ver`).
  - Scan the QR with a smartphone camera (or click **`Open in Verifier Tab`** → **`Verify Presentation`**) → instant **`VERIFIED PASS`** (`< 1 ms`, `PII Exposed: false`, `Issuer Callback: false`).
  - **Re-scan / Click Verify a Second Time** → instant **`REJECTED · NONCE_USED_OR_EXPIRED`** proving screenshot replay fails!
  - **Key Line:** *"We prove cardiac eligibility in under 1 millisecond with zero PII, zero issuer surveillance callbacks, and deterministic screenshot-replay defense."*

---

## Tough Judge Q&A Cheat Sheet

1. **Why RFC 9901 SD-JWT VC instead of JSON-LD W3C VCDM?**  
   Fujie & Suzuki (`arXiv:2611.04461v2`, `2611.03493v2`) showed JSON-LD/RDFC introduces SSRF (`169.254.169.254`) and up to `276,117x` Poison-Graph DoS (`1,196 B` → `13.5 s`), while pure-Python RFC 9901 `SD-JWT VC` (`dc+sd-jwt` + `kb+jwt`) verifies in `<1 ms` with strict RFC 8725 `alg == "EdDSA"` allowlisting.
2. **Why not use ML anomaly detection alone to catch spoofed ECGs?**  
   `IoMT-SecAlarmBench` (`arXiv:2608.26416v2`) proved across 123k+ attacks that ML detectors alone score `0.49–0.55` AUROC against replay/rate-warp and replay suppresses `48%` of alarms.
3. **Does the Inference Receipt prove medical correctness, and is SD-JWT true ZKP?**  
   We state both honestly: the receipt proves **pipeline & model/SBOM provenance** (not autonomous clinical truth), and we implement **RFC 9901 salted selective disclosure + `kb+jwt`** (leaving ZKP range proofs like `BBS+` for the production roadmap).
4. **How does this fit India's DPDP Rules (Nov 2025), CERT-In, and ABDM?**  
   Salted disclosures minimize PII per DPDP; the SHA-256 hash-chained log meets CERT-In 180-day audit retention; `/api/v1/records/{id}/fhir` exports valid HL7 FHIR R4 `DiagnosticReport` + `AI-Provenance` aligned with ABDM HIE-CM.
5. **What if the wearable's private key is extracted?**  
   Prototype uses simulated software Ed25519 keys (`keys/*.pem`); production places `K_device` inside a hardware-backed Secure Element / TPM enclave.
