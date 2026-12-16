# AuraGuard Sentinel — GENISYS '27 (PS-06: Agentic SOC Analyst) Design Specification

**Date:** 2026-12-16  
**Hackathon:** GENISYS '27 (E-Summit '27, MNIT Jaipur)  
**Selected Problem Statement:** **PS-06 — Sentinel: An Agentic SOC Analyst for Autonomous Cybersecurity Investigation and Response** (Challenge Domain #3: *Cybersecurity & Responsible AI*)  
**Team Name:** Team AuraGuard (`@CHAITANYA-THURANGI`, `@royal5493`, `@TanviPatibandla`)  
**Timeline:**
- **17–19 Dec 2026 (Completed 2 Days Prior):** Full multi-agent backend, telemetry scenarios, RBAC broker, HITL approval workflows, SOC dashboard UI, and verified benchmark/unit/E2E tests.
- **20 Dec 2026 (1 Day Prior):** Finalize 10-slide `.pptx` (`docs/AuraGuard_Sentinel_GENISYS27_Round1.pptx`), polish demo rehearsal, and verify submission package.
- **Before 21 Dec 2026, 1:29 PM IST:** Submit Round 1 `.pptx` on the official E-Summit '27 portal (`https://esummit.ecellmnit.org.in/events/esummit27-genisys`).

---

## 1. Strategic Edge Over Standard Submissions
Most PS-06 participants wrap a single LLM prompt around static JSON logs. Grounded in recent peer-reviewed research (**Alert-Bench** `arXiv:2612.08243v1` NeurIPS '26 Workshop, **AgentSOC** `arXiv:2604.20134v1` IEEE ICAIC '26, and **SIR-Bench** `arXiv:2604.12040v1`), **AuraGuard Sentinel** solves three systemic agent failures and inherits AuraGuard's verifiable cryptography backbone:
1. **Fixes Alert-Bench Empty-Query Dismissal & Revision Flips:** Empty telemetry results trigger an explicit **`RE-PLAN`** step across alternate sensors instead of dismissing real attacks, while an **append-only Evidence Ledger** requires cryptographic tool hashes before updating case verdicts.
2. **Enforces Zero-Trust Least-Privilege & HITL Crypto Governance:** Agents execute strictly read-scoped tools (`CAPABILITY_DENIED` on escalation attempts); destructive containment (`isolate_host`, `disable_account`) cannot run without explicit **Human-in-the-Loop (HITL)** approval and automated post-action containment verification.
3. **Cryptographic Chain-of-Custody & Zero-PII CERT-In Escalation:** Reuses AuraGuard's `Ed25519` (`RFC 8725 alg == "EdDSA"`) signed receipts, CERT-In 180-day SHA-256 hash-chained `audit_log`, and pure-Python **IETF RFC 9901 `SD-JWT` + `kb+jwt`** incident QR proofs so external regulators verify containment without exposing internal IPs or employee PII.

---

## 2. Multi-Agent Architecture (`sentinel_soc/`)
- **Orchestrator (`SentinelOrchestrator`):** Drives iterative `observe → plan → select agent/tool → act → verify → re-plan` execution with shared case memory, dynamic gap detection, tool-failure recovery, and optional Gemini tool-planning enrichment (with deterministic analytical fallback for 100% offline stage reliability).
- **Specialised Agents (5):**
  1. `TriageAgent` (`scope: alert:read`): Normalizes raw SIEM/EDR/Cloud/IoT alerts, assigns initial MITRE ATT&CK hypotheses, validates alert cryptographic provenance.
  2. `LogCorrelationAgent` (`scope: logs:read`): Queries SIEM, EDR host process trees, and Cloud KMS/S3 audit trails to reconstruct cross-timestamp attack timelines.
  3. `IdentityContextAgent` (`scope: identity:read`): Checks IAM impossible-travel/privilege escalation events and CMDB asset criticality tiers.
  4. `ThreatIntelAgent` (`scope: intel:read`): Cross-checks IPs, file SHA-256s, and C2 infrastructure against threat feeds; classifies claims strictly as `OBSERVED_FACT` (SHA-256 tool-pinned) vs. `HYPOTHESIS`.
  5. `ResponseGovernorAgent` (`scope: response:propose`, `response:execute_with_hitl`): Creates low-risk tickets automatically, queues disruptive containment (`isolate_host`, `disable_account`, `revoke_sessions`) for **HITL Approval**, executes approved actions, and runs `verify_containment_state()`.

---

## 3. Team Task Assignment (Code Due 19 Dec · PPTX & Demo Due 20 Dec)
- **Chaitanya Thurangi (`@CHAITANYA-THURANGI`, `chaitanyathurangi001@gmail.com`) — Person 3 (Easy Role: PPTX Deck, SOC UI & Demo Script):**
  - 10-slide GENISYS '27 `.pptx` presentation matching exact rubric, `SentinelSocDesk.tsx` dashboard UI, and live demo playbook (`docs/GENISYS27_DEMO_SCRIPT.md`).
- **Jaswanth (`@royal5493`, `jaswanthroyal8121@gmail.com`) — Person 1 (Telemetry Simulation, Threat-Intel Feeds & SIR-Bench Evaluation):**
  - Correlated multi-source SOC telemetry store (`SIEM`, `EDR`, `Cloud`, `IAM`, `CMDB`, `Threat Intel`), 4 adversarial/benign investigation scenarios (including empty-query re-plan trigger & poisoned telemetry case), and SIR-Bench M1/M2/M3 evaluator.
- **Tanvi Patibandla (`@TanviPatibandla`, `TanviPatibandla.19@gmail.com`) — Person 2 (Orchestrator, RBAC Tool Broker, HITL APIs & Audit Chain):**
  - `SentinelOrchestrator`, 5 specialised agents, least-privilege capability broker, FastAPI `/api/v1/soc/*` endpoints, `Ed25519` `InvestigationReceipt`, SHA-256 `audit_log` logging, and RFC 9901 zero-PII incident QR integration.

---

## 4. Verification & Success Criteria
- **Zero regressions** on existing `test_edge_pipeline.py` & `test_security_backend.py` (`15/15` passing).
- **New `tests/test_sentinel_soc.py`** proving iterative loop (`RE-PLAN` on empty EDR source), Fact vs. Hypothesis distinction, RBAC enforcement (`CAPABILITY_DENIED`), HITL mandatory gating + post-action verification, baseline-vs-Sentinel SIR-Bench M1/M2/M3 superiority, SHA-256 `chain_valid: true`, and RFC 9901 zero-PII QR verification.
- **Frontend `tsc -b && vite build`** clean with live browser verification across desktop & mobile viewports, plus all 10 slide thumbnails inspected and `.pptx` exported cleanly.
