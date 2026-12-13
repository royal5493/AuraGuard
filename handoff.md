# AuraGuard v2.0 — Session Handoff

## 01 The goal
Integrate all three team feature streams (`feature/edge-telemetry-ai`, `feature/security-backend`, `feature/frontend-ui`) into `main` on `https://github.com/royal5493/AuraGuard`, resolve cross-module and cross-version compatibility bugs, and verify the complete AuraGuard v2.0 full-stack system across unit tests, CLI pipelines, API security gates, WebSockets, and desktop/mobile browser E2E flows.

## 02 Where things stand
- **Merged all 3 feature branches into `main`** (`@CHAITANYA-THURANGI`, `@royal5493`, `@TanviPatibandla`) cleanly and fixed integration/compatibility defects across edge, backend, and frontend.
- **GitHub Issues:** Issues `#1`–`#9` and `#11`–`#14` (`13` of `14`) are **CLOSED**. Only **Issue `#10`** remains open for human physical rehearsal (scanning the QR from a real smartphone over mobile hotspot + `ngrok http 5173` and recording the 2-minute backup MP4 video).
- **Verified checks on `main`:**
  - `python -m pytest -v tests/test_edge_pipeline.py tests/test_security_backend.py`: **15/15 PASSED** (`test_edge_pipeline.py`: 9, `test_security_backend.py`: 6).
  - `python scripts/run_e2e_demo.py --base-url http://127.0.0.1:8000` (against live `uvicorn`): **PASSED** in `0.18s` (offline QA, `mitdb/100 -> 119` switch ingest, 4-mode attack suite, HL7 FHIR R4 bundle, RFC 9901 `SD-JWT` PASS + replay reject).
  - `python -m edge_sim.streamer --base-url http://127.0.0.1:8000` and `python -m edge_sim.attack_sim --mode all --base-url http://127.0.0.1:8000`: **PASSED**.
  - `npm run build` (`tsc -b && vite build` in `frontend/`): **PASSED** (`4.24s`).
  - Live Browser E2E (`http://127.0.0.1:5173/?live=1`, desktop `1440x900` + mobile `390x844` `/verify?vp=...` + offline Demo Engine): **0** `console.error`, **0** `pageerror`, **0** HTTP 5xx errors across all flows (4 live attack buttons, FHIR inspector, Patient Vault DEK unwrap, 15m TTL Break-Glass with 2-of-3 Shamir, decrypted XAI ECG strip, RFC 9901 QR PASS, replay reject, RFC 8725 `alg:none` reject).

## 03 Files involved
- `scripts/train_rf_model.py`, `edge_sim/inference_helper.py`, `backend/inference.py`, `edge_sim/models/model_v1.joblib`, `edge_sim/models/model_v1_forest.json`, `edge_sim/models/model_metadata.json`, `backend/models/*` — Portable pure-JSON decision-forest fallback + synced RF artifacts.
- `edge_sim/streamer.py` — Added `--base-url` CLI flag matching `docs/STAGE_DEMO_SCRIPT.md`.
- `backend/main.py` — Shared `_evaluate_ml_only` & `_evaluate_ingest` helpers, `POST /api/v1/debug/attack/{mode}`, and `&nonce=&aud=` embedded in `POST /api/v1/present` `verify_url`.
- `frontend/src/App.tsx`, `frontend/src/pages/ClinicianMonitor.tsx`, `frontend/src/pages/PatientVault.tsx`, `frontend/src/pages/ThirdPartyVerifier.tsx`, `frontend/src/utils/sdJwtClient.ts` — Live attack buttons wired via `/api/v1/debug/attack/{mode}`, URL-or-token `parseVerifierInput`, deduplicated `withVerifyChallengeParams`, Copy Verify URL action, and live onboarding panel.
- `tests/test_edge_pipeline.py`, `tests/test_security_backend.py` — Expanded coverage for portable RF fallback, model sync, streamer `--base-url`, `/debug/attack/{mode}`, WS events, malformed SD-JWT, wrong Shamir shares, GCM ciphertext tamper, and 404s.
- `.gitignore`, `README.md`, `handoff.md`

## 04 What changed
1. Resolved `handoff.md` merge cleanly across the three feature branches into `main`.
2. Fixed cross-version `scikit-learn` pickle crash (`Tree.__cinit__ TypeError`) by retraining `model_v1.joblib` for `1.9.1`, exporting `model_v1_forest.json`, syncing `edge_sim/models/` and `backend/models/`, and adding `PortableRandomForestModel` automatic JSON fallback in both `edge_sim/inference_helper.py` and `backend/inference.py`.
3. Fixed `scripts/train_rf_model.py` (`sys.path` for direct `python scripts/train_rf_model.py`) and `edge_sim/streamer.py` (`--base-url`).
4. Added `POST /api/v1/debug/attack/{mode}` in `backend/main.py` (using shared `_evaluate_ingest` / `_evaluate_ml_only` without weakening `/api/v1/ingest`) and updated `App.tsx` so all 4 Clinician Monitor attack buttons trigger authentic SQLite/crypto/WS gate events in `?live=1` mode.
5. Hardened QR URL & Verifier UX (`parseVerifierInput`, `withVerifyChallengeParams`, `Copy Verify URL`, clearer rejection explanations) and ignored runtime `edge_sim/data/last_valid_packet.json`.

## 05 What failed + why
- **Baseline clone `scikit-learn 1.9.1` crash on peer `1.10.0` pickle (`Fixed`):** Retrained + added pure-JSON `PortableRandomForestModel` fallback so future environments on different `scikit-learn` versions load seamlessly without pickle crashes.
- **Browser `POST /api/v1/ingest` attack simulation lacked `K_device` key (`Fixed`):** Added `POST /api/v1/debug/attack/{mode}` server-side simulator feeding the real ingest/ML gate while `/api/v1/ingest` stays strict.
- **`streamer.py --base-url` unrecognized CLI argument (`Fixed`):** Added `--base-url` override to `edge_sim/streamer.py`.
- **`src/App.tsx` TypeScript narrowing (`Fixed`):** Narrowed `gate_status` to `BlockedAttackAlert['http_status']` (`401 | 408 | 409 | 422`).
- **Remaining physical device & video work (Not automatable here):** `ngrok` is not installed locally and physical smartphone hotspot scanning + 2-minute stage MP4 capture require human hardware (`Issue #10`).

## 06 Next step
1. Install/run `ngrok http 5173` on the demo laptop connected to your mobile hotspot alongside `uvicorn backend.main:app --host 0.0.0.0 --port 8000` and `cd frontend && npm run dev -- --host 0.0.0.0 --port 5173`.
2. Scan the RFC 9901 QR with a physical smartphone camera (`VERIFIED PASS` then immediate replay `NONCE_USED_OR_EXPIRED`), record the 2-minute backup MP4 video per `docs/STAGE_DEMO_SCRIPT.md`, and close Issue `#10`.
