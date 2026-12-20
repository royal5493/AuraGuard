# AuraGuard Sentinel — GENISYS '27 (PS-06) Live Demo & Round 1 Submission Playbook

**Event:** GENISYS '27 — World's Largest Agentic AI Hackathon (E-Summit '27, MNIT Jaipur)  
**Selected Problem Statement:** **PS-06 — Sentinel: An Agentic SOC Analyst for Autonomous Cybersecurity Investigation and Response** (Challenge Domain #3: *Cybersecurity & Responsible AI*)  
**Submission Deck:** [`AuraGuard_Sentinel_GENISYS27_Round1.pptx`](AuraGuard_Sentinel_GENISYS27_Round1.pptx) · [Google Slides Editable Deck](https://docs.google.com/presentation/d/1swO8ZMdMhqVW1CzYs5jX3zoHyjFRSg6-_HNuDyRwi-c/edit)

---

## Pre-Submission Checklist (Due 20 Dec 2026 — Ahead of 21 Dec 1:29 PM IST Cutoff)

1. Verify Slide 1 team/repo details in Google Slides (or [`AuraGuard_Sentinel_GENISYS27_Round1.pptx`](AuraGuard_Sentinel_GENISYS27_Round1.pptx)) — optionally append your College / University name alongside `MNIT Jaipur E-Summit '27 Round 1` on Slide 1 per organizer guidelines.
2. Confirm slide count is strictly **10 slides** (Round 1 rule: `7–10 slides`, `.ppt` / `.pptx`).
3. Upload the `.pptx` through the official portal (`https://esummit.ecellmnit.org.in/events/esummit27-genisys`) by **20 Dec 2026** (1 full day ahead of the **21 Dec 2026, 1:29 PM IST** deadline).

---

## Team Role Ownership (Updated 20 Dec Handover Ahead of Round 1 Cutoff)

| Member | GitHub | Email | Assigned Issues & Ownership |
| :--- | :--- | :--- | :--- |
| **Chaitanya Thurangi** *(Lead Completion)* | `@CHAITANYA-THURANGI` | `chaitanyathurangi001@gmail.com` | `#17`, `#18`, `#19`, `#20` — 10-Slide PPTX (`420,007` bytes), `SentinelSocDesk.tsx` UI, Demo Script, Round 1 Upload, PLUS completed & hardened `#17` backend/SOC core (`gemini-4-hydrogen`, Prompt-Injection Shield, Ed25519 HITL JWS, SQLite WAL + CAS `409`, Merkle receipt binding) |
| **Jaswanth** | `@royal5493` | `jaswanthroyal8121@gmail.com` | `#15`, `#16`, `#19`, `#20` — Multi-Source SOC Telemetry (`sentinel_soc/telemetry_store.py`), 4 Scenarios & `SIR-AlertBench` Evaluator |
| **Tanvi Patibandla** *(Handed Over 20 Dec)* | `@TanviPatibandla` | `TanviPatibandla.19@gmail.com` | `#15`, `#17` *(Initial spec contributor; implementation & Dec 20 security hardening completed by Chaitanya)* |

---

## Live 3-Minute Jury Walkthrough (Round 2 Ready)

Start live stack cleanly from repository root:
```powershell
# Terminal 1 (Backend :8000)
python scripts/init_keys.py
uvicorn backend.main:app --host 0.0.0.0 --port 8000

# Terminal 2 (Frontend :5173)
cd frontend
npm run dev -- --host 0.0.0.0 --port 5173
# Open http://127.0.0.1:5173/?live=1&tab=soc
```

### Beat 1 (`0:00 – 1:00`) — Adaptive Empty-Query `RE-PLAN` (`APT-CLOUD-IAM-01`)
- Click **`APT-CLOUD-IAM-01`** → wait `~1–5 ms` for autonomous multi-agent run.
- Highlight:
  1. `#5 · REPLAN`: Primary EDR returned empty (`0 rows`), so `SentinelOrchestrator` triggered the **Alert-Bench Dismissal Guard** and pivoted to `query_edr_network_sockets` + `Cloud Audit` + `Threat Intel`.
  2. Evidence Ledger strictly distinguishes **`OBSERVED_FACT`** (pinned to 64-char `SHA-256` tool output hashes) from **`HYPOTHESIS`**.
  3. **`Least-Privilege RBAC Guard Active`**: proves `LogCorrelationAgent` is physically blocked (`CAPABILITY_DENIED`) from containment actions.

### Beat 2 (`1:00 – 2:00`) — Mandatory Human-in-the-Loop Gate & Tamper-Evident Audit
- Inspect **`Human-in-the-Loop Response Gate`**: `CREATE_INCIDENT_TICKET` auto-ran (`LOW` risk), while **`DISABLE_IAM_USER (svc-payroll)`** and **`ISOLATE_HOST (srv-fin-04)`** pause in `PENDING_APPROVAL`.
- Click **`Approve & Verify Containment`** → status switches to `CONTAINED_VERIFIED`, `verify_containment_state()` confirms enforcement, and both events append into **Patient Vault → CERT-In 180d SHA-256 Audit Hash Chain** (`chain_valid: true`).

### Beat 3 (`2:00 – 3:00`) — False-Positive Dismissal, Spoofed Telemetry Guard & Zero-PII QR
- Click **`FALSE-POSITIVE-SCAN-03`** → `DISMISS_FALSE_POSITIVE` (`0` host lockouts, `97%` confidence).
- Click **`POISONED-IOMT-ALERT-04`** → AuraGuard Tier-2 `Ed25519` + Merkle gate blocks spoofed flood (`ESCALATE_TAMPERED_TELEMETRY`).
- Click **`Issue Zero-PII Escalation QR`** → **`Open in Verifier Tab`** → **`VERIFIED PASS`** (internal IPs/usernames withheld via RFC 9901 `_sd`) → re-click immediately returns **`REJECTED · NONCE_USED_OR_EXPIRED`**.
- **Bonus Jury Proof (`Prompt-Injection Shield`, `arXiv:2612.29325v1`):** Click **`Test Prompt-Injection Shield`** to inject an obfuscated adversarial log note against `FALSE-POSITIVE-SCAN-03`; confirm NFKC/zero-width normalization neutralizes the payload, flags `AML.T0051`, escalates cleanly to `ESCALATE_HIGH`, and binds all tool digests into **`tool_merkle_root`** inside the signed `Ed25519` receipt (while repeat `/approve` calls return **`409 CASE_ALREADY_FINALIZED`**).
