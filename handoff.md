# AuraGuard — Session Handoff

## 01 The goal
Build the upgraded **Rank #1 Scoped AuraGuard v2.0** prototype for HackZ'26 (Health, Privacy & MedTech Security) within a strict **3-member × 4-day × 2-hour/day (24 team-hour)** budget — modernized to 2025–2026 standards (**India DPDP Rules Nov 2025**, **CERT-In Sec. 70B 6h/180d**, **ABDM HIE-CM + HL7 FHIR R4**, **FDA Sec. 524B SBOM**, **HL7 AI Transparency on FHIR**, and **IETF RFC 9901 SD-JWT + RFC 8725 + OpenID4VP 1.0**) and grounded in 9 peer-reviewed arXiv and Europe PMC studies, without adding extra external libraries.

## 02 Where things stand
- Completed standards, threat-landscape, and peer-reviewed literature synthesis (6 arXiv full-text PDFs + 3 Europe PMC articles) in the originating planning session (`ede92ec0-7941-45bd-ac88-f388f6ec8b5e`).
- Migrated all project deliverables (`AuraGuard_Rank1_Full_Blueprint.pdf`, `.licenses/`, `docs/conversation_summary.md`, `README.md`, and `handoff.md`) into the active project workspace `c:\projects\AuraGuard`.
- Application source code (`scripts/`, `edge_sim/`, `backend/`, `frontend/`) has not yet been scaffolded; ready to begin **Day 1 (Hours 1–2)**.

## 03 Files involved
- `c:\projects\AuraGuard\AuraGuard_Rank1_Full_Blueprint.pdf` — Complete 11-page AuraGuard v2.0 architecture, 2026 standards mapping, 9-paper evidence matrix, pure-Python RFC 9901 SD-JWT VC contract, FHIR Provenance API, 4-day 24-hour sprint plan, 3-minute stage demo with Naive-ML bypass A/B proof, and judge defense sheet.
- `c:\projects\AuraGuard\docs\conversation_summary.md` — Distilled decisions, strategic ranking rationale, 2025–2026 regulatory matrix, and 9-paper research bibliography from the prior chat.
- `c:\projects\AuraGuard\README.md` — Project overview, architecture summary, planned monorepo layout, and literature citations.
- `c:\projects\AuraGuard\.licenses\` — Attribution/license notices (`literature_search_arxiv_LICENSE.txt`, `literature_search_europepmc_LICENSE.txt`).
- `c:\projects\AuraGuard\handoff.md` — Session continuity document.

## 04 What changed
- Brought all artifacts and distilled research/design context from `AuraGuard Verifiable Medical Telemetry` (`ede92ec0-7941-45bd-ac88-f388f6ec8b5e`) into `c:\projects\AuraGuard`:
  - Copied the upgraded 11-page `AuraGuard_Rank1_Full_Blueprint.pdf` (v2.0) and `.licenses/` notices.
  - Created `docs/conversation_summary.md` and `README.md` capturing all v2.0 upgrades across Subsystems 1–4, 2025–2026 regulatory alignment, and the 9 cited arXiv / Europe PMC papers.
  - Updated `handoff.md` paths from the temporary scratch directory to `c:\projects\AuraGuard`.

## 05 What failed + why
- Moving the original Antigravity chat thread (`ede92ec0-7941-45bd-ac88-f388f6ec8b5e`) directly into this project's sidebar is not supported by Antigravity (`metadata.projectId` is immutable at creation as `"outside-of-project"`, and `ConversationService/UpdateConversation` only updates `annotations`). Resolved by migrating all outputs and conversation context into `c:\projects\AuraGuard` and continuing from this project thread.

## 06 Next step
Execute **Day 1 (Hours 1–2)** of Section 9 in `AuraGuard_Rank1_Full_Blueprint.pdf` inside `c:\projects\AuraGuard`:
1. Lock Contracts 1–3 (`TelemetryEpochPacket`, `InferenceReceipt`, RFC 9901 `dc+sd-jwt` + `kb+jwt`) in `shared_contracts/`.
2. Scaffold `scripts/init_keys.py` (`Ed25519` keypairs + `sbom_sha256`) and `scripts/extract_mitbih.py` (`mitdb/100` & `mitdb/119` local JSON clips).
3. Build `edge_sim/streamer.py` (0.5–40 Hz filter, R–R guard, 5s Merkle + EdDSA) and `backend/main.py` (`POST /api/v1/ingest` enforcing `EdDSA`-only, `seq`, 30s freshness, Merkle & R–R plausibility) + `frontend/` 3-tab scaffold until Gate 1 passes (`200 OK` vs `409 REPLAY_DETECTED` / `401`).
