# AuraGuard v2.0 — Session Handoff

## 01 The goal
Build and deliver **AuraGuard v2.0** (`https://github.com/royal5493/AuraGuard`), an end-to-end verifiable medical telemetry, explainable clinical AI receipt (`HL7 FHIR R4` + `sbom_sha256`), dual-wrapped `AES-256-GCM` Break-Glass vault, and zero-PII IETF RFC 9901 `SD-JWT VC` QR platform for HackZ'26. Complete all remaining work assigned to **Person 3 (`@CHAITANYA-THURANGI`, `chaitanyathurangi001@gmail.com`)** on branch `feature/frontend-ui` — Issues `#8`, `#14`, `#11`, live full-stack E2E wiring (`#9`), and QA documentation (`#10`) — while keeping peer branches merge-clean.

## 02 Where things stand
- **Person 3 (`@CHAITANYA-THURANGI`) deliverables on `feature/frontend-ui` are complete and verified:**
  - **Issue `#1` (Contracts) & Issue `#13` (Clinician Monitor):** Closed/shipped.
  - **Issue `#14` (Patient Vault):** Wired `AES-256-GCM` record listing, Patient DEK unwrap, 15m TTL Break-Glass (`EMERGENCY`, `2-of-3 Shamir Reconstructed`), live CERT-In SHA-256 hash-chained `audit_log` (`chain_valid`), and RFC 9901 SD-JWT QR generation (`POST /api/v1/present`) embedding `nonce` and `aud` in `?vp=...`.
  - **Issue `#8` (Third-Party Verifier):** Wired mobile-friendly `/verify?vp=...` route with auto-verify on mount, `POST /api/v1/challenge`, `POST /api/v1/verify` (strict `EdDSA` + single-use nonce anti-replay `NONCE_USED_OR_EXPIRED`), camera scanner + paste fallback, and RFC 8725 `Test RFC 8725 alg:none Attack` (`ALG_NOT_ALLOWED`).
  - **Issue `#9` (Full-Stack E2E Integration — Frontend & Verification):** Verified end-to-end against `origin/feature/security-backend` (`5478c4a`) and `origin/feature/edge-telemetry-ai` (`0359994`) in an isolated scratch test harness (12/12 pytests, `scripts/run_e2e_demo.py`, and headless browser E2E against `uvicorn` + `vite` at `http://127.0.0.1:5173/?live=1` with zero console errors). Production build `npm run build` (`tsc -b && vite build`) passes cleanly (`4.52s`, exit `0`).
  - **Issue `#11` (Pitch Deck & Demo Script):** Created 8-slide Google Slides deck [`AuraGuard v2.0 - HackZ26 Pitch Deck`](https://docs.google.com/presentation/d/1nSBfVfCNl0GWx_66h0rEscns_xSyqe0IueOe1YYNlTk/edit) (all 8 slide thumbnails exported and visually verified, including Slide 3 title overlap fix) and timed 3-minute live stage choreography + Q&A playbook in `docs/STAGE_DEMO_SCRIPT.md`.
- **Workspace hygiene:** `backend/`, `edge_sim/`, `keys/`, `*.db`, `node_modules/`, and `dist/` are excluded/unmodified on `feature/frontend-ui` so merging all three team branches into `main` stays conflict-free.

## 03 Files involved
- **Frontend UI & Proxy (updated on `feature/frontend-ui`):**
  - `frontend/vite.config.ts` (added `/health` proxy alongside `/api` and `/ws`)
  - `frontend/src/types/auraguard.ts` (optional `packet` for encrypted SQLite records, `DecryptResponse`, `BackendHealth`, `UNKNOWN_DEVICE`)
  - `frontend/src/utils/sdJwtClient.ts` (`extractKbJwtParams`, `buildAlgNoneDowngradeToken`)
  - `frontend/src/components/IntegrityBanner.tsx`, `frontend/src/components/EcgWaveformPanel.tsx`
  - `frontend/src/pages/ClinicianMonitor.tsx`, `frontend/src/pages/PatientVault.tsx`, `frontend/src/pages/ThirdPartyVerifier.tsx`
  - `frontend/src/App.tsx`
- **Pitch, Stage Script & Docs:**
  - `docs/STAGE_DEMO_SCRIPT.md`
  - `frontend-ui/README.md`
  - `handoff.md`
  - Google Slides Deck ID: `1nSBfVfCNl0GWx_66h0rEscns_xSyqe0IueOe1YYNlTk`

## 04 What changed
- Replaced Day 1-2 standalone mock wiring on `PatientVault.tsx`, `ThirdPartyVerifier.tsx`, `ClinicianMonitor.tsx`, and `App.tsx` with live FastAPI/WebSocket API integration while retaining offline Demo Engine mode fallback when `?live=1` is off or backend is offline.
- Added `/health` proxy in `frontend/vite.config.ts` and JSON content-type resilience in `frontend/src/App.tsx`.
- Extracted `nonce` and `aud` from `kb+jwt` inside `sdJwtClient.ts` (`extractKbJwtParams`) and appended them to `/verify?vp=...` QR URLs so cross-device smartphone scans deterministically exercise single-use `consume_challenge` and replay rejection.
- Created `docs/STAGE_DEMO_SCRIPT.md` and built + visually audited all 8 slides of the HackZ'26 Google Slides deck (`slide_3.png` title `"Why Existing Defenses Fail (2025-26)"` shortened to eliminate overlap with stat cards).
- Verified `npm run build` (`tsc -b && vite build`), `pytest` (`12 passed`), `scripts.run_e2e_demo`, and full-stack live browser E2E (`final_step_47.png`).

## 05 What failed + why
- **Initial Slide 3 title overlap (Fixed):** `"Why Existing Defenses Fail (2025-2026 Evidence)"` wrapped onto two lines and collided with the top stat cards (`slide_3.png`); shortened via `gslides mutate update-text` to `"Why Existing Defenses Fail (2025-26)"` and visually confirmed clean single-line layout.
- **`/health` HTML fallback during first E2E check (Fixed):** Vite dev server only proxied `/api` and `/ws`, returning `index.html` for `/health`; added `/health` proxy rule in `frontend/vite.config.ts`.
- **`scikit-learn` pickle mismatch in peer `model_v1.joblib` (Documented for team):** Peer branches committed `model_v1.joblib` pickled under `scikit-learn 1.10.0`, which raises `TypeError` on `scikit-learn 1.9.1`. Running `python -m scripts.train_rf_model` rebuilds the artifact cleanly for the host environment (98% fit accuracy, 0.9333 CV F1). Left `backend/` and `edge_sim/` untouched on `feature/frontend-ui` to preserve branch boundaries.
- **Browser `4. Naive-ML A/B Proof` signature note (Expected):** Triggering raw `/api/v1/ingest` directly from browser JS returns `HTTP 401 INVALID_SIGNATURE` because browser UI holds no `K_device` Ed25519 private key; live `edge_sim/attack_sim.py` produces the full `422 MERKLE_MISMATCH` / `409 REPLAY_DETECTED` / `408 STALE_TIMESTAMP` rejections alongside `200 NO_ARRHYTHMIA` from `/api/v1/debug/ml-only`.

## 06 Next step
1. Merge `feature/edge-telemetry-ai`, `feature/security-backend`, and `feature/frontend-ui` into `main` on `royal5493/AuraGuard` (and ensure any environment running `scikit-learn != 1.10.0` runs `python -m scripts.train_rf_model` or aligns `scikit-learn==1.10.0`).
2. Team Day-4 live stage rehearsal (`Issue #9`, `Issue #10`): start `uvicorn backend.main:app --host 0.0.0.0 --port 8000`, `cd frontend && npm run dev -- --host 0.0.0.0 --port 5173`, `ngrok http 5173`, scan a Patient Vault RFC 9901 QR from a physical smartphone on mobile hotspot, confirm pass + replay rejection, and save the 2-minute backup MP4 video.
