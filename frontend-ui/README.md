# Person 3: Frontend UI, Live Demo & Pitch (`feature/frontend-ui`)

**Module Path:** `frontend-ui/`  
**Branch:** `feature/frontend-ui`  
**GitHub Task Label:** `role: person-3-frontend-pitch`

---

## Core Mission

Build **Layer 3 (Clinician Dashboard, Patient Encrypted Vault UI & Third-Party QR Verifier Portal)** and lead the **System Architecture visual, 8–10 slide Pitch Deck, and 3-minute Live Demo** so judges experience cryptographic medical provenance visually in seconds.

---

## Core Responsibilities (3 Screens + Pitch)

1. **Screen 1 — Clinician Live Telemetry & Receipt View (`/clinician`):**
   - **Live Scrolling ECG Chart:** Render incoming 5-second verified ECG epochs smoothly (`Recharts` or `Chart.js`) with heart-rate & arrhythmia markers.
   - **Attack Simulation Controls:** Prominent **"Simulate Replay Attack"** and **"Simulate Packet Injection"** buttons triggering the edge attack simulator.
   - **Real-Time Tamper Alert Banner:** High-contrast red security alert banner displaying rejected `sequence_nonce` / failed `Ed25519` or `Merkle` checks in real time.
   - **Verifiable AI Receipt Inspector:** Side panel displaying `raw_ecg_window_sha256`, `model_weights_sha256`, anomaly beat indices, prediction confidence, and cryptographic signature badge (`VERIFIED`).
2. **Screen 2 — Patient Vault & Selective Disclosure View (`/patient`):**
   - **AES-256-GCM Encrypted Record List:** Display stored diagnostic summaries alongside encryption metadata (`AES-256-GCM`, wrapped DEK status).
   - **Break-Glass Emergency Audit Log:** Show chronological emergency access entries with clinician ID, justification, timestamp, and hash-chain integrity badge (plus a demo "Trigger Emergency Break-Glass" modal).
   - **"Generate Zero-PII QR" Modal (`qrcode.react`):** Let the patient toggle selective boolean/tier claims (e.g., `[x] Sinus Rhythm: Normal`, `[x] Cardiac Risk: Tier 1`) while explicitly showing that *Name, ABHA ID, and Raw ECG Waveform* remain **Hidden / Undisclosed** under DPDP Act & ABDM data minimization.
3. **Screen 3 — Third-Party Verifier Portal (`/verify`):**
   - Mobile-responsive page with live camera QR scanner (`html5-qrcode`) + paste/upload fallback.
   - Calls `POST /api/verify` and renders an unmistakable **CRYPTOGRAPHICALLY VERIFIED (PASS)** or **TAMPERED / INVALID (FAIL)** card showing only the disclosed claims.
4. **Pitch & Demo Deliverables:**
   - 1-page System Architecture Diagram (Excalidraw / Eraser.io).
   - 8–10 slide Pitch Deck + 3-minute live stage script.
   - 2-minute screen-recorded backup demo video (recorded on Day 9).

---

## Suggested Folder Layout

```text
frontend-ui/
├── README.md
├── package.json
└── src/
    ├── mocks/               # Days 3-6 mock JSON epochs, AI receipts & SD-JWT responses
    ├── services/
    │   ├── wsClient.ts      # Live WebSocket client (/ws/clinician) + mock fallback toggle
    │   └── apiClient.ts     # Vault, Break-Glass & SD-JWT REST calls
    ├── components/
    │   ├── EcgWaveformChart.tsx
    │   ├── TamperAlertBanner.tsx
    │   ├── AiReceiptInspector.tsx
    │   ├── BreakGlassAuditTable.tsx
    │   └── ZeroPiiQrModal.tsx
    └── pages/
        ├── ClinicianView.tsx
        ├── PatientVaultView.tsx
        └── VerifierView.tsx
```

---

## Local Environment Setup

```bash
# Scaffold React + TypeScript + Vite inside frontend-ui/
npm create vite@latest frontend-ui -- --template react-ts
cd frontend-ui
npm install
npm install tailwindcss @tailwindcss/vite recharts qrcode.react html5-qrcode lucide-react react-router-dom
npm run dev -- --host 0.0.0.0
```

> **Tip for Day 9 Smartphone QR Demo:** Run Vite and FastAPI with `--host 0.0.0.0` on your mobile hotspot (or expose via Cloudflare Tunnel / `ngrok`) so scanning the QR code on a judge's or teammate's phone opens `/verify` directly!

---

## 3-Minute Stage Demo Script Blueprint

1. **0:00 – 0:45 (Tamper-Evident Telemetry):** Show live MIT-BIH ECG streaming on Clinician View with green `Ed25519 + Merkle Verified` badges. Click **"Simulate Packet Injection / Replay Attack"** -> instant red **Tamper Alert Banner** blocks the spoofed epoch.
2. **0:45 – 1:30 (Verifiable AI Receipt):** Click an arrhythmia event -> open the **AI Inference Receipt Inspector** proving exact `Hash(Raw ECG Window)` + `Hash(Model Weights)` + `Ed25519 Signature`.
3. **1:30 – 2:30 (Encrypted Vault, Break-Glass & Zero-PII QR):** Switch to **Patient Vault**, show AES-256-GCM records + hash-chained Break-Glass log, then click **"Generate Zero-PII QR"** selecting only `"Cardiac Risk: Tier 1"`.
4. **2:30 – 3:00 (Live Smartphone Verification):** Scan the QR code live with a phone camera -> show instant **Cryptographic PASS** on `/verify` with `PII Exposed: False`.

---

## Sprint Task Checklist

- [ ] **Days 1–2 (Contracts & Mock Fixtures):**
  - [ ] Lock JSON schemas with Person 1 & Person 2 and save sample payloads under `src/mocks/`.
- [ ] **Days 3–4 (Clinician View & Patient Vault View):**
  - [ ] Build `ClinicianView` (live ECG chart, attack buttons, Tamper Alert banner, AI Receipt inspector) with mock stream mode.
  - [ ] Build `PatientVaultView` (record list, Break-Glass audit log, Zero-PII QR modal).
- [ ] **Days 5–6 (Verifier View & Architecture Visual):**
  - [ ] Build mobile-first `VerifierView` with `html5-qrcode` camera scanner + token paste fallback.
  - [ ] Draft 1-page Architecture Diagram (Excalidraw / Eraser.io).
- [ ] **Days 7–8 (Live Backend Integration):**
  - [ ] Connect `/ws/clinician` and REST endpoints to Person 2's FastAPI server while keeping a mock-mode toggle as stage backup.
- [ ] **Days 9–10 (Phone Test, Backup Video & Pitch Deck):**
  - [ ] Test smartphone QR scan over mobile hotspot, record 2-minute backup video, and finalize 8–10 slide Pitch Deck.
