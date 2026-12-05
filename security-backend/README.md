# Security Backend & Vault

## Core Responsibilities

- Build the ingestion server that verifies incoming nonces/signatures and flags tamper alerts.
- Implement **AES-256-GCM** encrypted storage for records + an immutable Break-Glass access log.
- Build the **SD-JWT** (or signed claim) QR generator and the `/verify` endpoint for third parties.

## Tech Stack

- Python (FastAPI + Uvicorn) or Node.js (Express)
- SQLite
- `cryptography` / `pycryptodome` (AES-256-GCM)
- `sd-jwt`