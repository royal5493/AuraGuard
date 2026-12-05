# AuraGuard: Verifiable Medical Telemetry & Privacy-Preserving Health Provenance

**Track:** Health, Privacy & MedTech Security  
**Sprint Scope:** 10-Day Buildable Prototype (3-Person Team)

---

## Team Branches & Role Guides

Each role works in its own dedicated branch and module folder so all three streams can develop in parallel and merge cleanly into `main` without conflicts:

| Role | Dedicated Branch | Module Directory & Guide | Core Focus |
| :--- | :--- | :--- | :--- |
| **Master / Integration** | `main` | [`/README.md`](./README.md) | Architecture, Days 1–2 Shared JSON Contracts & 10-Day Sprint Plan |
| **Person 1: Edge Telemetry & AI** | `feature/edge-telemetry-ai` | [`edge-telemetry-ai/README.md`](./edge-telemetry-ai/README.md) *(on branch)* | MIT-BIH WebSocket streamer, 5s SHA-256 Merkle epochs, Ed25519 signing, Attack Simulator & AI Inference Receipts |
| **Person 2: Security Backend & Vault** | `feature/security-backend` | [`security-backend/README.md`](./security-backend/README.md) *(on branch)* | FastAPI signature/nonce verifier, Tamper Alerts, AES-256-GCM Vault, Break-Glass Audit Log & SD-JWT `/verify` API |
| **Person 3: Frontend UI & Pitch** | `feature/frontend-ui` | [`frontend-ui/README.md`](./frontend-ui/README.md) *(on branch)* | Clinician Live ECG + Attack/Receipt UI, Patient Vault + Zero-PII QR Generator, Third-Party Verifier & Pitch Deck |

---

## Problem Statement: The Broken Chain of Custody

Modern digital healthcare suffers from a **Broken Chain of Custody** across three critical stages:

1. **Unverified Edge Telemetry:** Continuous patient vitals (such as ECG streams) sent to remote clinical dashboards lack cryptographic integrity, leaving them vulnerable to packet injection and replay attacks that can mask emergencies or trigger false alarms.
2. **Unverifiable AI Diagnostics:** Clinical AI models output static diagnostic text without cryptographic proof linking the prediction back to the exact raw sensor data and model version used—creating a "black-box" audit gap in medical accountability.
3. **All-or-Nothing Data Over-Disclosure:** To prove a single health claim (e.g., cardiac fitness for insurance or sports), patients must hand over entire diagnostic files containing sensitive PII and raw biometrics, violating data minimization principles under India's **DPDP Act** and **ABDM** standards.

---

## System Architecture

```mermaid
flowchart LR
    subgraph L1["Layer 1: Edge Telemetry & Verifiable AI (Person 1)"]
        ECG["MIT-BIH ECG Stream\n(5s Epochs @ 360Hz)"] --> MERKLE["SHA-256 Merkle Root\n+ Seq Nonce + Ed25519 Sign"]
        ATK["Simulate Attack Trigger\n(Replay / Spoofed Packet)"] -.-> MERKLE
        MERKLE --> MODEL["Lightweight ECG\nAnomaly Model"]
        MODEL --> RECEIPT["Signed AI Inference Receipt\nHash(Window) + Hash(Model) + Pred"]
    end

    subgraph L2["Layer 2: Security Backend & Encrypted Vault (Person 2)"]
        VERIFY_INGEST["FastAPI Ingestion Verifier\n(Nonce & Ed25519 Check)"]
        VAULT["SQLite + AES-256-GCM\nEnvelope Encrypted Vault"]
        BG["Immutable Break-Glass\nEmergency Access Log"]
        SDJWT["SD-JWT Issuer &\nPublic /verify Endpoint"]
        VERIFY_INGEST -->|Valid| VAULT
        VAULT --- BG
        VAULT --> SDJWT
    end

    subgraph L3["Layer 3: Clinical, Patient & Verifier UI (Person 3)"]
        CLIN["Clinician Dashboard\nLive ECG + Tamper Banner + Receipt"]
        PAT["Patient Vault UI\nRecords + Break-Glass + Zero-PII QR"]
        VER["3rd-Party Smartphone Verifier\nQR Scan -> Pass / Fail"]
    end

    MERKLE ==>|WebSocket| VERIFY_INGEST
    RECEIPT ==>|WebSocket / REST| VERIFY_INGEST
    VERIFY_INGEST ==>|Live Stream / Tamper Alert| CLIN
    VAULT <--> PAT
    PAT -->|QR Code| VER
    VER <-->|POST /api/verify| SDJWT
```

---

## Refined Objectives

1. **Tamper-Evident Edge Telemetry:**
   - Stream simulated live ECG data (from the **MIT-BIH Arrhythmia Database**) in 5-second batches ("epochs").
   - Hash each epoch into a **SHA-256 Merkle root** with a sequential nonce and sign it using **Ed25519** to detect and block replay or data-injection attacks in real time.
2. **Verifiable AI Inference Receipts:**
   - Run a lightweight anomaly-detection model on incoming verified ECG windows to flag irregularities (e.g., arrhythmia).
   - Automatically generate a digitally signed JSON **Inference Receipt** binding `Hash(Raw ECG Window)` + `Hash(Model Version)` + `Anomaly Timestamp & Beat Indices` + `Prediction`, giving clinicians an immutable audit trail.
3. **Encrypted Vault & Zero-PII Selective Disclosure:**
   - Store diagnostic records using **AES-256-GCM envelope encryption**, paired with an audited **Break-Glass** emergency access log.
   - Enable patients to generate **QR-verifiable Selective Disclosure proofs (SD-JWT)** that cryptographically prove specific boolean/tier claims (e.g., *"Cardiac Risk: Tier 1"* or *"Sinus Rhythm: Normal"*) to third-party verifiers without exposing raw waveforms or personal identifiers.

---

## Days 1–2 Shared JSON Data Contracts

Locking these three schemas first lets all three teammates build independently with mock payloads during Days 3–6.

### 1. Epoch Telemetry Packet (`Edge -> Backend -> Clinician UI`)

```json
{
  "packet_type": "epoch_telemetry",
  "epoch_id": "ep_00042",
  "patient_pseudo_id": "pt_mitbih_100",
  "record_id": "100",
  "sequence_nonce": 42,
  "timestamp_start_utc": "2026-12-06T10:15:00Z",
  "timestamp_end_utc": "2026-12-06T10:15:05Z",
  "sampling_rate_hz": 360,
  "samples_mv": [-0.145, -0.145, -0.150, "... (1800 samples for 5s window)"],
  "merkle_root_sha256": "8f434346648f6b96df89dda901c5176b10a6d83961dd3c1ac88b59b2dc327aa4",
  "device_pubkey_id": "edge-node-01",
  "ed25519_signature": "base64url_encoded_64byte_signature",
  "attack_simulation": {
    "is_simulated_attack": false,
    "mode": null
  }
}
```

### 2. Verifiable AI Inference Receipt (`AI Engine -> Backend -> Clinician & Vault`)

```json
{
  "packet_type": "ai_inference_receipt",
  "receipt_id": "rcpt_00042",
  "epoch_id": "ep_00042",
  "sequence_nonce": 42,
  "raw_ecg_window_sha256": "8f434346648f6b96df89dda901c5176b10a6d83961dd3c1ac88b59b2dc327aa4",
  "model_id": "mitbih-arrhythmia-1dcnn-v1",
  "model_weights_sha256": "3a7bd3e2360a3d29eea436fcfb7e44c735d117c42d1c1835420b6b9942dd4f1b",
  "prediction": {
    "sinus_rhythm_normal": false,
    "label": "PVC_ARRHYTHMIA_DETECTED",
    "cardiac_risk_tier": "Tier 2",
    "confidence": 0.94,
    "heart_rate_bpm": 84,
    "anomaly_timestamp_utc": "2026-12-06T10:15:03.210Z",
    "anomaly_beat_indices": [412, 1158]
  },
  "ai_signer_pubkey_id": "ai-engine-01",
  "ed25519_signature": "base64url_encoded_64byte_signature"
}
```

### 3. Zero-PII SD-JWT Verification Payload (`Patient Vault -> QR -> /api/verify`)

**QR Payload / Request to `POST /api/verify`:**
```json
{
  "sd_jwt_presentation": "eyJhbGciOiJFZERTQSJ9...~WyJzYWx0MSIsInNpbnVzX3JoeXRobV9ub3JtYWwiLHRydWVd~WyJzYWx0MiIsImNhcmRpYWNfcmlza190aWVyIiwiVGllciAxIl0~"
}
```

**Verifier Response from `POST /api/verify`:**
```json
{
  "verified": true,
  "issuer": "did:web:auraguard.local",
  "issued_at": "2026-12-06T10:20:00Z",
  "expires_at": "2026-12-07T10:20:00Z",
  "receipt_anchor_sha256": "9c1185a5c5e9fc54612808977ee8f548b2258d31",
  "disclosed_claims": {
    "sinus_rhythm_normal": true,
    "cardiac_risk_tier": "Tier 1"
  },
  "pii_exposed": false,
  "raw_waveform_exposed": false
}
```

---

## 3-Person Work Split & Tech Stack

| Role | Core Responsibilities | Suggested Tech Stack |
| :--- | :--- | :--- |
| **Person 1: Edge Telemetry & AI** | • Load MIT-BIH ECG dataset (`wfdb`) and build Python WebSocket streamer.<br>• Implement 5s epoch batching, SHA-256 Merkle hashing & Ed25519 signing.<br>• Build **"Simulate Attack"** trigger (spoofed / replayed packets).<br>• Run lightweight ECG anomaly model & emit signed **Inference Receipt** JSON. | Python 3.11+, `wfdb`, `numpy`, `websockets`, `cryptography` (Ed25519), `scikit-learn` / `torch` |
| **Person 2: Security Backend & Vault** | • Build FastAPI ingestion server verifying nonces/signatures & raising Tamper Alerts.<br>• Implement **AES-256-GCM** envelope-encrypted SQLite storage + immutable Break-Glass log.<br>• Build **SD-JWT** Zero-PII QR issuer and `/api/verify` endpoint for third parties. | Python 3.11+, FastAPI, Uvicorn, SQLite, `cryptography` / `pycryptodome`, `sd-jwt` |
| **Person 3: Frontend UI & Pitch** | • **Clinician View:** Live ECG waveform chart, "Trigger Attack" button, Tamper Alert banner & AI Receipt inspector.<br>• **Patient Vault View:** Record list, Break-Glass audit log & "Generate Zero-PII QR" modal.<br>• **Verifier View:** Smartphone QR scanner/uploader showing instant cryptographic Pass/Fail.<br>• Architecture diagram, 8–10 slide pitch deck & 2-min backup demo video. | Node.js 18+, React (Vite) / Next.js, Tailwind CSS, Recharts / Chart.js, `qrcode.react`, `html5-qrcode` |

---

## 10-Day Sprint Plan

- **Days 1–2 (Contract First):** Lock exact JSON schemas for (1) Epoch Telemetry Packet, (2) AI Inference Receipt, and (3) SD-JWT Verification Payload. Generate shared Ed25519 test keypairs and mock fixtures.
- **Days 3–6 (Core Build):**
  - *Person 1:* Finish MIT-BIH ECG streamer, Merkle + Ed25519 signing, Attack Simulator, and AI Inference Receipt generator.
  - *Person 2:* Finish FastAPI signature/nonce verifier, AES-256-GCM SQLite vault, Break-Glass log, and SD-JWT `/api/verify` endpoints.
  - *Person 3:* Build Clinician Dashboard, Patient Vault View, and Third-Party QR Verifier screens against mock JSON data.
- **Days 7–8 (Integration):** Connect live WebSocket stream (`Edge -> Backend -> Frontend`) and wire Vault + SD-JWT endpoints end-to-end. Merge `feature/*` branches into `main`.
- **Day 9 (Stress Test & Attack Demo):** Stress-test the **"Simulate Replay/Injection Attack"** flow and test live smartphone QR scanning over a mobile hotspot / tunnel (`Cloudflare Tunnel` or `ngrok`). Record the 2-minute backup video.
- **Day 10 (Pitch & Stage Prep):** Finalize the 8–10 slide pitch deck, System Architecture diagram, and 3-minute live stage script on primary + backup laptops.

---

## Quick Git & Task Onboarding for Contributors

Once added as repository collaborators (`Settings -> Collaborators`), teammates can claim their pre-populated tasks under **Issues** and **Milestones**:

- **Filter Tasks by Role Label:**
  - `role: person-1-edge-ai` — Edge Telemetry, Merkle/Ed25519 Signing & AI Inference Receipts
  - `role: person-2-security-backend` — FastAPI Verifier, AES-256-GCM Vault, Break-Glass & SD-JWT
  - `role: person-3-frontend-pitch` — Clinician UI, Patient Vault UI, QR Scanner & Pitch Deck
  - `role: all-team` — Days 1–2 Contracts, Days 7–8 Integration & Day 9–10 Stage Rehearsal
- **Track Sprint Velocity via Milestones:**
  1. `Days 1-2: Contract First (Schemas & Keys)`
  2. `Days 3-6: Core Parallel Build`
  3. `Days 7-8: End-to-End Integration`
  4. `Day 9: Stress Test & Attack Demo`
  5. `Day 10: Pitch & Backup Video`

```bash
# Clone the repository
git clone https://github.com/royal5493/AuraGuard.git
cd AuraGuard

# Switch to your dedicated branch:
git checkout feature/edge-telemetry-ai   # Person 1 (see edge-telemetry-ai/README.md)
git checkout feature/security-backend    # Person 2 (see security-backend/README.md)
git checkout feature/frontend-ui         # Person 3 (see frontend-ui/README.md)
```
