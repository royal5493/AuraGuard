# Person 3 — Frontend UI & Pitch (`feature/frontend-ui`)

**Assigned Owner:** `@CHAITANYA-THURANGI` (`chaitanyathurangi001@gmail.com`)  
**Time Budget:** 4 Days × 2 Hours/Day (8 Hours Total)  
**Assigned GitHub Issues:** `#1` (Contracts), `#13` (Clinician Monitor), `#14` (Patient Vault), `#8` (Mobile Verifier `/verify`), `#9` (Day 3 E2E), `#10` (Day 4 QA & Video), `#11` (Pitch Deck & 3-Min Demo Script)  
**Full Blueprint:** [`../AuraGuard_Rank1_Full_Blueprint.pdf`](../AuraGuard_Rank1_Full_Blueprint.pdf)

---

## Core Deliverables (AuraGuard v2.0)

Build a React (Vite) + Tailwind CSS 3-tab application (`frontend/src/pages/`):

1. **`ClinicianMonitor.tsx` (`#13`):**
   - Live scrolling ECG waveform chart (`Recharts`) fed by `WS /ws/dashboard`.
   - Highlighted suspect R-peak markers from `attribution_indices` (`EXGnet`-style evidence).
   - Real-time Green/Red **Integrity Banner** (`Merkle & EdDSA Verified` vs. `409 REPLAY / 422 MERKLE / 408 STALE REJECTED`) + **Naive-ML Bypass A/B Card** showing `POST /api/v1/debug/ml-only` returning `NORMAL` while AuraGuard Tier 2 blocks the same packet.
   - **Inference Receipt Inspector** (`model_hash`, `sbom_sha256`, `batch_merkle_root`, `service_signature`) + **HL7 FHIR Provenance** drawer (`GET /api/v1/records/{id}/fhir`).
2. **`PatientVault.tsx` (`#14`):**
   - Encrypted diagnostic record list (`AES-256-GCM` status + linked receipt hashes).
   - **Break-Glass Emergency Unlock** form with structured triage `reason_code` (`EMERG-CODE-BLUE` / `EMERG-ED-TRIAGE`), **15-minute TTL** indicator, and patient-visible SHA-256 hash-chained **Audit Log** (`chain_valid: true/false`).
   - **Zero-PII SD-JWT QR Modal** (`qrcode.react`) calling `POST /api/v1/present` to generate `https://<host>/verify?vp=<sd_jwt_compact>` showing which PII fields (`patient_name`, `abha_id`, raw waveform) stay masked in `_sd`.
3. **`ThirdPartyVerifier.tsx` (`/verify`, `#8`):**
   - Mobile-friendly `/verify?vp=...` route so scanning the QR with any smartphone camera launches verification immediately (with `html5-qrcode` + 1-click **"Paste / Simulate Scan"** fallback).
   - Calls `POST /api/v1/challenge` and `POST /api/v1/verify` to display instant **PASS** (`NO_ARRHYTHMIA_DETECTED`, evaluated window, `model_ver`, zero PII, zero issuer callback) or **FAIL** (`REPLAY_REJECTED` on screenshot reuse).
4. **Pitch & Demo Readiness (`#10`, `#11`):**
   - 8-slide Pitch Deck citing India DPDP Rules (Nov 2025), CERT-In Sec. 70B, ABDM HL7 FHIR, FDA Sec. 524B, IETF RFC 9901, and `IoMT-SecAlarmBench`.
   - Timed 3-minute stage choreography + 2-minute local backup MP4 demo recording.

---

## 4-Day Sprint Checklist (2 Hours/Day)

- **Day 1 (Hrs 1–2):** 30m team sync to freeze Contracts 1–3 (`#1`). Scaffold React + Vite + Tailwind 3-tab shell rendered from static mock JSON/SD-JWT fixtures.
- **Day 2 (Hrs 3–4):** Build **Clinician Monitor** (`Recharts` live ECG, `attribution_indices` markers, Integrity Banner, Receipt & FHIR Provenance view) (`#13`).
- **Day 3 (Hrs 5–6):** Build **Patient Vault** (encrypted list, Break-Glass 15m TTL + audit chain, dynamic SD-JWT QR) (`#14`) & **Third-Party Verifier** (`/verify?vp=...`, nonce/aud, PASS/FAIL + paste fallback) (`#8`) and connect all live endpoints (`#9`).
- **Day 4 (Hrs 7–8):** UI polish, finalize 8-slide deck + 3-min stage script (`#11`), test smartphone hotspot QR scan (`#10`), run 3 timed rehearsals, and record 2-min backup MP4.

---

## Tech Stack & Install Command

```bash
npm install recharts qrcode.react html5-qrcode lucide-react
```
