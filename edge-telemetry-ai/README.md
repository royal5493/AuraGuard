# Edge Telemetry & AI

## Core Responsibilities

- Load MIT-BIH ECG dataset and build a Python WebSocket streamer.
- Implement 5-second epoch batching, SHA-256 Merkle hashing, and Ed25519 signing.
- Build the **"Simulate Attack"** trigger (injects spoofed/replayed packets).
- Run lightweight ECG anomaly model and output the signed **Inference Receipt** JSON.

## Tech Stack

- Python 3.11+
- `wfdb` & `numpy`
- `websockets`
- `cryptography` (Ed25519 & SHA-256)
- `scikit-learn` / PyTorch (or ONNX)