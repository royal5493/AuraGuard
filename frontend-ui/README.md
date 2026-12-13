# Person 3 — Frontend UI, Live Integration & Pitch (`@CHAITANYA-THURANGI`)

**Branch:** `feature/frontend-ui`  
**Owner:** Chaitanya Thurangi (`@CHAITANYA-THURANGI`, `chaitanyathurangi001@gmail.com`)  
**Status:** Person 3 Deliverables Complete (Issues `#1`, `#8`, `#11`, `#13`, `#14`; Frontend half of `#9` verified E2E)

---

## Implemented Components & Pages

1. **Clinician Monitor (`frontend/src/pages/ClinicianMonitor.tsx`, `#13`):**
   - Clinical-grade Lead `MLII` (`360 Hz`, `25 mm/s`, `10 mm/mV`) waveform monitor (`EcgWaveformPanel.tsx`) with `EXGnet`-style `attribution_indices` markers.
   - Integrity banner (`IntegrityBanner.tsx`) displaying Merkle & Ed25519 verification state, bandpass & R–R plausibility gate, and live encrypted-at-rest state when raw samples are wrapped (`AES-256-GCM`) until unwrapped in Patient Vault.
   - `InspectorPanel.tsx` inspecting signed `InferenceReceipt` (`model_hash`, FDA Sec. 524B `sbom_sha256`, `batch_merkle_root`, `service_signature`), live `GET /api/v1/records/{id}/fhir` HL7 FHIR R4 `AI-Provenance` bundle, and side-by-side Naive-ML (`/api/v1/debug/ml-only`) vs. AuraGuard Crypto-Gate (`/api/v1/ingest`) A/B proof.

2. **Patient Vault (`frontend/src/pages/PatientVault.tsx`, `#14`):**
   - Encrypted-at-rest (`AES-256-GCM`) telemetry record list with `PATIENT` DEK unwrap and reason-coded **15-minute TTL Break-Glass (`EMERGENCY`)** decryption (`EMERG-CODE-BLUE`, `2-of-3 Shamir Reconstructed` badge), decrypted sample count, and direct jump to Clinician ECG strip.
   - Live CERT-In 180-day tamper-evident SHA-256 hash-chained `audit_log` (`chain_valid: bool`).
   - One-click RFC 9901 `SD-JWT VC` zero-PII QR generation (`POST /api/v1/present`), masking PII and raw waveforms inside salted `_sd` digests and embedding `nonce` + `aud` into `?vp=...` for direct cross-device smartphone verification.

3. **Third-Party Verifier (`frontend/src/pages/ThirdPartyVerifier.tsx`, `#8`):**
   - Mobile-friendly `/verify?vp=...` route with auto-verify on mount, `POST /api/v1/challenge` single-use nonce issuance, and `POST /api/v1/verify` cryptographic proof verification (`EdDSA` + `kb+jwt` holder binding + anti-replay `NONCE_USED_OR_EXPIRED`).
   - Camera QR scanner (`html5-qrcode`) plus manual paste/load fallback and built-in **RFC 8725 `alg:none` downgrade attack test** (`ALG_NOT_ALLOWED`).

4. **Pitch Deck & Live Stage Playbook (`#11`):**
   - **8-Slide HackZ'26 Pitch Deck (Google Slides):** [AuraGuard v2.0 - HackZ26 Pitch Deck](https://docs.google.com/presentation/d/1nSBfVfCNl0GWx_66h0rEscns_xSyqe0IueOe1YYNlTk/edit) (dark/light 16:9 hierarchy, peer-reviewed 2025–2026 citations, architecture & key hierarchy, regulatory matrix, 3-min stage choreography, and roadmap — visually verified across all 8 exported thumbnails).
   - **Stage Script & Judge Defense:** [`docs/STAGE_DEMO_SCRIPT.md`](../docs/STAGE_DEMO_SCRIPT.md).

---

## Running Frontend Locally

### Standalone UI (Offline Demo Engine Mode)
```powershell
cd frontend
npm install
npm run dev
# Opens http://localhost:5173
```

### Live Full-Stack Mode (with FastAPI Backend on `:8000` & Edge Streamer)
`frontend/vite.config.ts` proxies `/api`, `/ws`, and `/health` to `http://127.0.0.1:8000`.

```powershell
# Terminal 1 (from merged repo root or integrated workspace)
python -m scripts.init_keys
# Note: if your Python scikit-learn version differs from peer-committed model_v1.joblib
# (e.g. 1.9.1 vs 1.10.0), rebuild the Random Forest artifact locally first:
# python -m scripts.train_rf_model
uvicorn backend.main:app --host 0.0.0.0 --port 8000

# Terminal 2 (Frontend with LAN/hotspot access)
cd frontend
npm run dev -- --host 0.0.0.0 --port 5173
# Open http://localhost:5173/?live=1

# Terminal 3 (Edge ECG stream mitdb/100 -> mitdb/119 + attacks)
python -m edge_sim.streamer --base-url http://127.0.0.1:8000 --switch-after 2
```

### Production Build Check
```powershell
cd frontend
npm run build   # runs `tsc -b && vite build`
```

---

## Remaining Team-Wide Integration & Day-4 Rehearsal (`#9`, `#10`)
1. Merge `feature/edge-telemetry-ai`, `feature/security-backend`, and `feature/frontend-ui` into `main` on `royal5493/AuraGuard`.
2. Run a team rehearsal on mobile hotspot + `ngrok http 5173`, scan a generated QR on a physical smartphone, and verify replay rejection (`NONCE_USED_OR_EXPIRED`).
3. Record the 2-minute backup stage MP4 video as safety fallback.
