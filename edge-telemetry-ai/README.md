# Person 1 — Edge Telemetry & AI (`feature/edge-telemetry-ai`)

**Assigned Owner:** `@royal5493` (`jaswanthroyal8121@gmail.com`)  
**Time Budget:** 4 Days × 2 Hours/Day (8 Hours Total)  
**Assigned GitHub Issues:** `#1` (Contracts), `#2` (MIT-BIH + Filter/R–R Guard), `#3` (Merkle + EdDSA), `#4` (RF Model + Attribution), `#12` (4-Mode `attack_sim.py`), `#9` (Day 3 E2E), `#10` (Day 4 QA/Demo)  
**Full Blueprint:** [`../AuraGuard_Rank1_Full_Blueprint.pdf`](../AuraGuard_Rank1_Full_Blueprint.pdf)

---

## Core Deliverables (AuraGuard v2.0)

- **`scripts/extract_mitbih.py` & `edge_sim/data/`:** Pre-extract 60s normal (`mitdb/100`) and 60s arrhythmia (`mitdb/119`), Lead `MLII` at `360 Hz`, into local JSON clips on Day 1 (zero live PhysioNet dependency on demo day).
- **`edge_sim/streamer.py`:**
  - `0.5–40 Hz` bandpass + DC-offset removal (`preprocess_ver: "dc-rm-bandpass-0.5-40hz-v1"`).
  - `30–200 BPM` R–R plausibility guard (`max_rr_gap_sec <= 2.0`, `lead_ok`) catching flatlines, detached leads, and skipped `N-V-N` beats (`arXiv:2611.28791v2`).
  - Splits every **5-second epoch (1,800 floats)** into five 1-second chunks (`chunk_hashes`), computes `batch_merkle_root` (SHA-256), attaches monotonic `seq` + `timestamp_utc`, runs lightweight edge HRV triage (`NORMAL` / `ARRHYTHMIA`), signs with `K_device` (`Ed25519` / `EdDSA`), and POSTs `TelemetryEpochPacket` to `POST /api/v1/ingest`.
- **Lightweight RF Model & Attribution:** Train/save pinned `scikit-learn` Random Forest (`model_v1.joblib`) on 6 HRV/morphological features (mean, std, max amplitude, QRS count, RMSSD, zero-crossings) + export `EXGnet`-inspired `attribution_indices` (R-peak indices driving decisions, `arXiv:2506.12404v2`).
- **`edge_sim/attack_sim.py` (4 Live Demo Modes, `IoMT-SecAlarmBench` `arXiv:2608.26416v2`):**
  1. **Mode 1 — Exact Replay:** Resend last valid epoch unchanged → `HTTP 409 REPLAY_DETECTED`.
  2. **Mode 2 — Stealth In-Range FDI:** Bump `seq`, inject plausible `+0.35 mV` delta → `HTTP 422 MERKLE_MISMATCH`.
  3. **Mode 3 — Rate-Warp / Stale Timestamp:** Shift `timestamp_utc` `-180s` → `HTTP 408 STALE_TIMESTAMP`.
  4. **Mode 4 — Naive-ML vs. Crypto-Gate A/B Proof:** Post stealth FDI/replay directly to `POST /api/v1/debug/ml-only` (predicted `NORMAL`!) vs. `POST /api/v1/ingest` (deterministically blocked BEFORE inference).

---

## 4-Day Sprint Checklist (2 Hours/Day)

- **Day 1 (Hrs 1–2):** 30m team sync to freeze Contracts 1–3 (`#1`). Write `scripts/extract_mitbih.py` (`100` & `119` clips) + `edge_sim/streamer.py` (filter, R–R guard, 5s Merkle, `EdDSA` sign) (`#2`, `#3`). Pass Gate 1 (`200 OK` vs `409` / `401`).
- **Day 2 (Hrs 3–4):** Fit `model_v1.joblib` + edge HRV triage (`#4`), build 4-mode `edge_sim/attack_sim.py` (`#12`).
- **Day 3 (Hrs 5–6):** Connect live continuous streamer with `100` → `119` switch flag to backend and rehearse all 4 `attack_sim.py` modes (`#9`).
- **Day 4 (Hrs 7–8):** Verify offline demo resilience (no venue Wi-Fi needed), practice live `100` → `119` + `attack_sim.py` cueing (`#10`).

---

## Tech Stack & Install Command

```bash
pip install wfdb numpy scipy scikit-learn cryptography requests
```
