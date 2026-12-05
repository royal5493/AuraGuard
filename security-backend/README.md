# Person 2: Security Backend & Encrypted Vault (`feature/security-backend`)

**Module Path:** `security-backend/`  
**Branch:** `feature/security-backend`  
**GitHub Task Label:** `role: person-2-security-backend`

---

## Core Mission

Build **Layer 2 (Cryptographic Ingestion Verifier, AES-256-GCM Encrypted Vault, Break-Glass Audit Log & SD-JWT Zero-PII Disclosure)**—serving as the security backbone connecting Person 1's Edge/AI stream to Person 3's Clinician, Patient, and Verifier interfaces while enforcing data minimization aligned with India's **DPDP Act** and **ABDM** principles.

---

## Core Responsibilities

1. **Real-Time Telemetry & Receipt Verifier (FastAPI + WebSockets):**
   - Ingest 5-second `epoch_telemetry` packets over WebSocket (`/ws/edge`).
   - Recompute the SHA-256 Merkle root, enforce strictly monotonic `sequence_nonce` per device (anti-replay), and verify the `Ed25519` signature (anti-injection/tamper).
   - Broadcast verified epochs + signed `ai_inference_receipt` objects to Clinician subscribers (`/ws/clinician`), or immediately emit a structured **Tamper Alert** event (`REPLAY_DETECTED` / `INVALID_SIGNATURE_OR_MERKLE`) without storing poisoned records.
2. **AES-256-GCM Envelope-Encrypted SQLite Vault:**
   - Encrypt diagnostic records and raw ECG windows using **AES-256-GCM envelope encryption** (unique 256-bit Data Encryption Key per record wrapped by a Vault Master Key, storing `ciphertext`, `iv/nonce`, `auth_tag`, and wrapped DEK in SQLite).
3. **Immutable Break-Glass Emergency Access Log:**
   - Provide an audited emergency decryption endpoint (`POST /api/vault/{record_id}/break-glass`) requiring clinician ID + clinical justification.
   - Record every access in an append-only, **SHA-256 hash-chained audit table** (`prev_log_hash -> entry_hash`) visible in the Patient Vault UI.
4. **Zero-PII Selective Disclosure (`SD-JWT`) & `/api/verify` Endpoint:**
   - Issue **SD-JWT** credentials (`sd-jwt` library) from verified diagnostic records containing selectively disclosable claims (e.g., `sinus_rhythm_normal`, `cardiac_risk_tier`) with **zero PII or raw ECG waveforms**.
   - Expose `POST /api/verify` (and `GET /api/verify?token=...` for mobile QR camera links) so third parties can cryptographically verify disclosed claims instantly.

---

## Suggested Folder Layout

```text
security-backend/
├── README.md
├── requirements.txt
└── app/
    ├── main.py              # FastAPI app, CORS, WebSocket & REST routes
    ├── config.py            # Trusted Ed25519 public keys & Vault Master Key loader
    ├── db.py                # SQLite schema (encrypted_records, break_glass_log, nonces)
    ├── verifier.py          # Merkle SHA-256 + Nonce + Ed25519 verification engine
    ├── vault_crypto.py      # AES-256-GCM envelope encryption / decryption
    ├── break_glass.py       # Hash-chained immutable emergency access logger
    └── sd_jwt_service.py    # SD-JWT issuer & Zero-PII /api/verify validator
```

---

## Local Environment Setup

```bash
cd security-backend
python -m venv .venv

# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install fastapi uvicorn[standard] websockets cryptography sd-jwt pydantic
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

---

## Planned API & WebSocket Surface

| Method / Protocol | Endpoint | Consumer | Purpose |
| :--- | :--- | :--- | :--- |
| `WS` | `/ws/edge` | Person 1 (Edge/AI) | Ingest signed 5s ECG epochs & AI Inference Receipts |
| `WS` | `/ws/clinician` | Person 3 (Clinician UI) | Push live verified waveforms, receipts & Tamper Alerts |
| `POST` | `/api/simulate-attack` | Person 3 (Clinician UI) | Forward replay/injection trigger to Edge streamer |
| `GET` | `/api/vault/records` | Person 3 (Patient UI) | List encrypted diagnostic record metadata & receipt hashes |
| `POST` | `/api/vault/{id}/break-glass` | Clinician / Patient UI | Decrypt record under emergency justification + append hash-chained log |
| `GET` | `/api/vault/audit-log` | Person 3 (Patient UI) | Fetch Break-Glass audit trail + chain integrity status |
| `POST` | `/api/sd-jwt/issue` | Person 3 (Patient UI) | Generate Zero-PII SD-JWT presentation string for selected claims |
| `POST` | `/api/verify` | Person 3 (Verifier UI) | Verify SD-JWT issuer signature & return only disclosed claims |

---

## Sprint Task Checklist

- [ ] **Days 1–2 (Contracts & Keys):**
  - [ ] Lock JSON schemas and REST/WS endpoints with Person 1 & Person 3 (see root [`README.md`](../README.md)).
  - [ ] Register trusted Ed25519 public keys for `edge-node-01`, `ai-engine-01`, and `auraguard-sdjwt-issuer`.
- [ ] **Days 3–4 (Ingestion Verifier & AES-256-GCM Vault):**
  - [ ] Implement `/ws/edge` & `/ws/clinician` with nonce tracking, Merkle check, Ed25519 verification, and Tamper Alert broadcast.
  - [ ] Implement SQLite schema and `vault_crypto.py` (AES-256-GCM envelope encryption).
- [ ] **Days 5–6 (Break-Glass Log & SD-JWT Endpoints):**
  - [ ] Implement hash-chained `break_glass_log` and integrity check endpoint.
  - [ ] Implement `sd-jwt` issuance and `/api/verify` Zero-PII verification endpoint.
- [ ] **Days 7–8 (Integration):**
  - [ ] Connect Person 1's live streamer and Person 3's React frontend against FastAPI (`0.0.0.0:8000`).
- [ ] **Days 9–10 (Mobile Hotspot / Tunnel QR Test):**
  - [ ] Bind backend on hotspot LAN IP or Cloudflare Tunnel / `ngrok` so a real smartphone camera can verify the Zero-PII QR live on stage.
