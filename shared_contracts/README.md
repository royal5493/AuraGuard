# AuraGuard v2.0 — Frozen Day-1 Contracts (`shared_contracts/`)

All three branches (`feature/edge-telemetry-ai`, `feature/security-backend`, `feature/frontend-ui`) develop in parallel against these frozen schemas from `AuraGuard_Rank1_Full_Blueprint.pdf` (Sections 7 & 8).

## Contract Files
1. [`telemetry_epoch_packet.schema.json`](telemetry_epoch_packet.schema.json) — Contract 1: Edge wearable 5s ECG epoch (`360 Hz`, 1,800 floats, `0.5–40 Hz` bandpass, `30–200 BPM` R–R guard, 5×1s Merkle leaves, `EdDSA` signature).
2. [`inference_receipt.schema.json`](inference_receipt.schema.json) — Contract 2: Central AI `InferenceReceipt` binding `waveform_hash`, `batch_merkle_root`, `model_hash`, FDA Sec. 524B `sbom_sha256`, `EXGnet`-style `attribution_indices`, and `fhir_provenance_id`.
3. [`sd_jwt_presentation.schema.json`](sd_jwt_presentation.schema.json) — Contract 3: IETF RFC 9901 `dc+sd-jwt` + `kb+jwt` presentation, `alg == "EdDSA"` (RFC 8725) verification payload, and challenge/present/verify contracts.
4. [`api_endpoints.md`](api_endpoints.md) — Exact REST & WebSocket contract table (`POST /api/v1/ingest`, `POST /api/v1/debug/ml-only`, `WS /ws/dashboard`, `GET /api/v1/records/{id}/fhir`, `POST /api/v1/records/{id}/decrypt`, `GET /api/v1/audit`, `POST /api/v1/challenge`, `POST /api/v1/present`, `POST /api/v1/verify`).
