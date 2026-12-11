# AuraGuard v2.0 — API & WebSocket Wire Reference

| Method & Path | Request Payload | Response / Status | Notes |
| --- | --- | --- | --- |
| `POST /api/v1/ingest` | `TelemetryEpochPacket` | `200 { record_id, receipt }` / `401` / `408` / `409` / `422` | Enforces `EdDSA`-only, `K_device` sig, `seq`, `<=30s` freshness, Merkle & R–R plausibility; pushes WS event |
| `POST /api/v1/debug/ml-only` | `TelemetryEpochPacket` | `200 { prediction, confidence, crypto_checked: false }` | Intentionally skips Tier 2 crypto gate to demonstrate `IoMT-SecAlarmBench` bypass live |
| `WS /ws/dashboard` | Subscribe | `{ event_type: "EPOCH_VERIFIED" \| "ATTACK_BLOCKED" \| "NAIVE_ML_BYPASS", ... }` | Drives Clinician Monitor ECG waveform, attribution markers, and red/green integrity banners |
| `GET /api/v1/records/{id}/fhir` | Path `id` | HL7 FHIR R4 `Bundle` (`DiagnosticReport` + `Provenance`) | Aligned with ABDM HIE-CM & HL7 AI Transparency on FHIR IG (`AIAST`) |
| `GET /api/v1/records` | — | `{ records: [...] }` | Lists encrypted vault records (`record_id`, `seq`, `prediction`, `receipt`, `sd_jwt_vc`, `created_at`) |
| `POST /api/v1/records/{id}/decrypt` | `{ key_type: "PATIENT" \| "EMERGENCY", reason_code }` | `{ samples, ttl_sec, expires_at_utc, audit_entry }` | Break-Glass enforces triage `reason_code` (`EMERG-CODE-BLUE` / `EMERG-ED-TRIAGE`), 15m TTL (`900s`) |
| `GET /api/v1/audit` | — | `{ entries: [...], chain_valid: boolean }` | CERT-In 180d-ready SHA-256 hash-chained Break-Glass audit log |
| `POST /api/v1/challenge` | `{ aud }` | `{ nonce, aud, expires_at_utc }` | Generates 60s single-use challenge nonce |
| `POST /api/v1/present` | `{ record_id, nonce, aud }` | `{ sd_jwt_compact, verify_url, masked_fields, disclosed_fields }` | Masks PII in `_sd`, attaches `kb+jwt`, builds `/verify?vp=...` |
| `POST /api/v1/verify` | `{ vp, nonce, aud }` | `{ verified, status_code, disclosed_claims, model_ver, iss, pii_exposed, issuer_callback_made }` | Pure-Python RFC 9901 + RFC 8725 `EdDSA`-only verification; zero issuer callback |
