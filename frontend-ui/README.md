# Person 3 — Frontend UI & Pitch (`feature/frontend-ui`)

**Assigned Owner:** `@CHAITANYA-THURANGI` (`chaitanyathurangi001@gmail.com`)  
**Time Budget:** 4 Days × 2 Hours/Day (8 Hours Total)  
**Assigned GitHub Issues:** `#1` (Contracts), `#13` (Clinician Monitor — **Completed Day 2**), `#14` (Patient Vault), `#8` (Mobile Verifier `/verify`), `#9` (Day 3 E2E), `#10` (Day 4 QA & Video), `#11` (Pitch Deck & 3-Min Demo Script)  
**Full Blueprint:** [`../AuraGuard_Rank1_Full_Blueprint.pdf`](../AuraGuard_Rank1_Full_Blueprint.pdf)

---

## Day 1 & Day 2 Implementation Status (Completed)

1. **Frozen Shared Contracts (`shared_contracts/`):**
   - `telemetry_epoch_packet.schema.json` (Contract 1)
   - `inference_receipt.schema.json` (Contract 2)
   - `sd_jwt_presentation.schema.json` (Contract 3 — IETF RFC 9901 `dc+sd-jwt` + `kb+jwt`)
   - `api_endpoints.md` (Full REST & WebSocket reference)
2. **React + Vite + TypeScript + Tailwind CSS v4 App (`frontend/`):**
   - **Clinician Monitor (`src/pages/ClinicianMonitor.tsx` + `EcgWaveformPanel.tsx`, `IntegrityBanner.tsx`, `AttackBypassPanel.tsx`, `ProvenanceInspector.tsx`):**
     - Clinical `25 mm/s` / `50 mm/s` sweep & `10 / 20 mm/mV` gain controls with `Dark Telemetry` and `Paper Grid` modes (`Cornerstone.js` ECG display conventions).
     - `Recharts` v3 Lead `MLII` (`360 Hz`) waveform with peak-preserving downsampling and interactive XAI R-peak `attribution_indices` markers (`EXGnet` `arXiv:2506.12404v2`, `PMC13474504`, `arXiv:2607.24035`).
     - Dynamic `MERKLE & EdDSA VERIFIED` vs. `409 / 422 / 408` Integrity Banner + 4-mode `attack_sim` & **Naive-ML (`/api/v1/debug/ml-only`) vs. AuraGuard Tier 2 A/B Bypass Proof** (`IoMT-SecAlarmBench` `arXiv:2608.26416v2`).
     - **Inference Receipt Inspector** (`model_hash`, FDA Sec. 524B `sbom_sha256`, `batch_merkle_root`, `service_signature`) + **HL7 FHIR R4 `DiagnosticReport` & AI Transparency on FHIR `AI-Provenance`** bundle exporter (`src/utils/fhirBuilder.ts`, `PMC13658271`, `PMC13766531`).
   - **Patient Vault (`src/pages/PatientVault.tsx`) & Verifier (`src/pages/ThirdPartyVerifier.tsx`):**
     - Interactive mock-backed Day-1/2 shells including `AES-256-GCM` record cards, 15m TTL reason-coded Break-Glass audit chain, `QRCodeSVG` RFC 9901 QR modal, `html5-qrcode` camera scanner + paste fallback, and Web Crypto SHA-256 SD-JWT / `kb+jwt` replay verification (`NONCE_USED_OR_EXPIRED`).

---

## Run Locally (`frontend/`)

```bash
cd frontend
npm install
npm run dev      # http://localhost:5173 (Demo Sim works standalone; toggle Live WS when backend :8000 is running)
npm run build    # TypeScript check + production bundle
```

---

## Remaining Day 3 & Day 4 Checklist

- **Day 3 (Hrs 5–6):** Wire `PatientVault.tsx` (`#14`) & `ThirdPartyVerifier.tsx` (`#8`) to Tanvi's live `/api/v1/records`, `/decrypt`, `/audit`, `/challenge`, `/present`, `/verify` endpoints and run E2E localhost integration (`#9`).
- **Day 4 (Hrs 7–8):** Hotspot smartphone QR test (`#10`), finalize 8-slide deck & 3-minute stage script (`#11`), and record 2-minute backup MP4 video.
