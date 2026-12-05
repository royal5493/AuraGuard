# Person 1: Edge Telemetry & Verifiable AI (`feature/edge-telemetry-ai`)

**Module Path:** `edge-telemetry-ai/`  
**Branch:** `feature/edge-telemetry-ai`  
**GitHub Task Label:** `role: person-1-edge-ai`

---

## Core Mission

Build **Layer 1 (Tamper-Evident Edge Telemetry)** and **Layer 2a (Verifiable AI Inference Receipts)** so every 5-second ECG epoch streamed from the simulated bedside monitor is cryptographically bound to a sequential nonce, SHA-256 Merkle root, Ed25519 device signature, and a signed AI Inference Receipt linking raw data + model version + diagnostic output.

---

## Core Responsibilities

1. **MIT-BIH Live ECG WebSocket Streamer:**
   - Load records from the **MIT-BIH Arrhythmia Database** via `wfdb` (cache 2–3 records locally such as `100`, `106`, `119` so live demos never depend on venue Wi-Fi).
   - Stream simulated real-time 5-second epochs (`360 Hz × 5s = 1,800 samples`) over `websockets` to Person 2's FastAPI ingestion endpoint.
2. **SHA-256 Merkle Root, Nonce & Ed25519 Signing:**
   - Chunk or sample-hash each 5-second ECG window into a **SHA-256 Merkle root**.
   - Bind `epoch_id + sequence_nonce + timestamp + merkle_root_sha256` and sign with an **Ed25519** private key (`cryptography.hazmat.primitives.asymmetric.ed25519`).
3. **"Simulate Attack" Trigger (Replay & Packet Injection):**
   - Expose a live control hook (WebSocket command or local REST flag triggered from Clinician UI) supporting two attack modes:
     - **Replay Attack:** Re-send a previously valid signed epoch with a stale `sequence_nonce`.
     - **Packet Injection / Spoof Attack:** Mutate ECG samples (e.g., flatten arrhythmia into normal sinus or spike false alarm) after signing so Merkle/Ed25519 verification fails on the backend.
4. **Lightweight Anomaly Model & Signed AI Inference Receipt:**
   - Run a fast arrhythmia classifier (`scikit-learn`, `PyTorch` 1D-CNN, or R-peak + HRV anomaly detector) on verified 5-second ECG windows.
   - Compute `SHA-256` digest of the serialized model file (`model_weights_sha256`).
   - Output a digitally signed JSON **AI Inference Receipt** binding `raw_ecg_window_sha256` + `model_weights_sha256` + `anomaly_beat_indices` + `prediction`.

---

## Suggested Folder Layout

```text
edge-telemetry-ai/
├── README.md
├── requirements.txt
├── data_cache/              # Cached MIT-BIH records (100, 106, 119) for offline reliability
├── keys/                    # Dev/Demo Ed25519 public keys (keep *.pem/*.key out of git)
├── models/
│   ├── train_detector.py    # Train/export lightweight MIT-BIH beat/window classifier
│   └── ecg_detector_v1.pkl  # Saved model artifact hashed for Inference Receipts
└── src/
    ├── cache_mitbih.py      # One-time downloader for local MIT-BIH records
    ├── merkle_signer.py     # SHA-256 Merkle tree builder + Ed25519 epoch signer
    ├── anomaly_engine.py    # Inference runner + signed AI Inference Receipt builder
    ├── attack_simulator.py  # Replay & payload-tampering injector
    └── streamer.py          # Async WebSocket client streaming 5s epochs to backend
```

---

## Local Environment Setup

```bash
cd edge-telemetry-ai
python -m venv .venv

# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install wfdb numpy websockets cryptography scikit-learn scipy
```

### Quick MIT-BIH Local Cache Snippet

```python
import wfdb

# Pulls directly from PhysioNet; save locally for offline hackathon demos
record = wfdb.rdrecord("100", pn_dir="mitdb/1.0.0")
annotation = wfdb.rdann("100", "atr", pn_dir="mitdb/1.0.0")
print(f"Loaded {record.record_name}: {record.sig_len} samples @ {record.fs} Hz")
```

---

## Sprint Task Checklist

- [ ] **Days 1–2 (Contracts & Keys):**
  - [ ] Lock `epoch_telemetry` and `ai_inference_receipt` JSON schemas with Person 2 & Person 3 (see root [`README.md`](../README.md)).
  - [ ] Generate Ed25519 keypairs for `edge-node-01` and `ai-engine-01`; share public keys + sample signed mock JSON files.
- [ ] **Days 3–4 (Edge Streamer & Crypto):**
  - [ ] Cache MIT-BIH records (`100` normal-dominant, `106` / `119` PVC arrhythmia) locally.
  - [ ] Implement 5-second epoch slicing, SHA-256 Merkle root computation, sequential `nonce`, and Ed25519 signing.
  - [ ] Build `attack_simulator.py` supporting `REPLAY_NONCE` and `TAMPER_SAMPLES` triggers.
- [ ] **Days 5–6 (AI Model & Inference Receipt):**
  - [ ] Train/configure lightweight arrhythmia detector and freeze model file (`model_weights_sha256`).
  - [ ] Generate and sign JSON **AI Inference Receipts** with beat indices, heart rate, and risk tier.
- [ ] **Days 7–8 (Integration):**
  - [ ] Connect live WebSocket stream to Person 2's FastAPI ingestion server and verify clean pass-through to Person 3's Clinician chart.
- [ ] **Days 9–10 (Attack Stress Test & Demo):**
  - [ ] Verify instant Tamper Alert banner on replay/injection attacks without crashing the stream loop.
