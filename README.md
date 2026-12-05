# AuraGuard: Verifiable Medical Telemetry & Privacy-Preserving Health Provenance

**Track:** Health, Privacy & MedTech Security

---

## Problem Statement

Modern digital healthcare suffers from a **Broken Chain of Custody** across three critical stages:

1. **Unverified Edge Telemetry:** Continuous patient vitals (such as ECG streams) sent to remote clinical dashboards lack cryptographic integrity, leaving them vulnerable to packet injection and replay attacks that can mask emergencies or trigger false alarms.
2. **Unverifiable AI Diagnostics:** Clinical AI models output static diagnostic text without cryptographic proof linking the prediction back to the exact raw sensor data and model version used—creating a "black-box" audit gap in medical accountability.
3. **All-or-Nothing Data Over-Disclosure:** To prove a single health claim (e.g., cardiac fitness for insurance or sports), patients must hand over entire diagnostic files containing sensitive PII and raw biometrics, violating data minimization principles under India's **DPDP Act** and **ABDM** standards.

---

## Objectives

Build an end-to-end, cryptographically verifiable telemetry and EHR prototype across three integrated layers:

1. **Tamper-Evident Edge Telemetry:**
   - Stream simulated live ECG data (from the MIT-BIH Arrhythmia dataset) in 5-second batches ("epochs").
   - Hash each epoch into a **SHA-256 Merkle root** with a sequential nonce and sign it using **Ed25519** to detect and block replay or data-injection attacks in real time.

2. **Verifiable AI Inference Receipts:**
   - Run a lightweight anomaly-detection model on incoming verified ECG windows to flag irregularities (e.g., arrhythmia).
   - Automatically generate a digitally signed JSON **Inference Receipt** binding `Hash(Raw ECG Window)` + `Hash(Model Version)` + `Anomaly Timestamp & Beat Indices` + `Prediction`, giving clinicians an immutable audit trail.

3. **Encrypted Vault & Zero-PII Selective Disclosure:**
   - Store diagnostic records using **AES-256-GCM envelope encryption**, paired with an audited **Break-Glass** emergency access log.
   - Enable patients to generate **QR-verifiable Selective Disclosure proofs (SD-JWT)** that cryptographically prove specific boolean claims (e.g., *"Cardiac Risk: Tier 1"* or *"Sinus Rhythm: Normal"*) to third-party verifiers without exposing raw waveforms or personal identifiers.
