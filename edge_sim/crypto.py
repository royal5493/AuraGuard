"""
AuraGuard v2.0 — Edge Cryptography Utilities (Issue #3)
Implements:
- Canonical JSON serialization (matching Blueprint Section 5.2 / backend/crypto_utils.py)
- 5x1s SHA-256 chunk hashing & deterministic binary SHA-256 Merkle root
- Ed25519 (EdDSA) key bootstrap, signing, and verification over TelemetryEpochPacket headers
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Sequence

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

DEFAULT_KEYS_DIR = Path(__file__).resolve().parent.parent / "keys"
DEFAULT_DEVICE_PRIV_KEY = DEFAULT_KEYS_DIR / "k_device_priv.pem"
DEFAULT_DEVICE_PUB_KEY = DEFAULT_KEYS_DIR / "k_device_pub.pem"

EPOCH_SAMPLES = 1800
CHUNK_COUNT = 5
CHUNK_SIZE = 360


def canonical_bytes(payload: dict[str, Any]) -> bytes:
    """Deterministic UTF-8 canonical JSON encoding matching Blueprint Section 5.2."""
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def compute_chunk_hashes(samples: Sequence[float]) -> list[str]:
    """Split 1,800 samples (5s @ 360Hz) into five 1-second (360-sample) SHA-256 hex digests."""
    if len(samples) != EPOCH_SAMPLES:
        raise ValueError(f"Expected {EPOCH_SAMPLES} samples, got {len(samples)}")
    hashes: list[str] = []
    for i in range(CHUNK_COUNT):
        chunk = [round(float(v), 4) for v in samples[i * CHUNK_SIZE : (i + 1) * CHUNK_SIZE]]
        chunk_bytes = json.dumps(chunk, separators=(",", ":")).encode("utf-8")
        hashes.append(hashlib.sha256(chunk_bytes).hexdigest())
    return hashes


def compute_merkle_root(chunk_hashes: Sequence[str]) -> str:
    """Compute binary SHA-256 Merkle root over 5 hex leaf hashes (duplicating odd tail leaf)."""
    if not chunk_hashes:
        raise ValueError("chunk_hashes must be non-empty")
    level = [bytes.fromhex(h) for h in chunk_hashes]
    while len(level) > 1:
        if len(level) % 2 == 1:
            level.append(level[-1])
        next_level: list[bytes] = []
        for i in range(0, len(level), 2):
            next_level.append(hashlib.sha256(level[i] + level[i + 1]).digest())
        level = next_level
    return level[0].hex()


def verify_merkle(samples: Sequence[float], chunk_hashes: Sequence[str], batch_merkle_root: str) -> bool:
    """Recompute 5x1s chunk hashes and Merkle root from raw samples and verify exact match."""
    if len(samples) != EPOCH_SAMPLES or len(chunk_hashes) != CHUNK_COUNT:
        return False
    expected_chunks = compute_chunk_hashes(samples)
    if list(chunk_hashes) != expected_chunks:
        return False
    return compute_merkle_root(expected_chunks) == batch_merkle_root


def build_signing_header(packet: dict[str, Any]) -> dict[str, Any]:
    """Extract the 5 canonical header fields signed by K_device (Blueprint Contract 1)."""
    return {
        "device_id": packet["device_id"],
        "session_id": packet["session_id"],
        "seq": packet["seq"],
        "timestamp_utc": packet["timestamp_utc"],
        "batch_merkle_root": packet["batch_merkle_root"],
    }


def sign_epoch_packet(packet: dict[str, Any], priv_key: Ed25519PrivateKey) -> str:
    """Sign canonical({device_id, session_id, seq, timestamp_utc, batch_merkle_root}) with Ed25519."""
    msg = canonical_bytes(build_signing_header(packet))
    return priv_key.sign(msg).hex()


def verify_epoch_signature(packet: dict[str, Any], pub_key: Ed25519PublicKey) -> bool:
    """Verify Ed25519 signature over canonical epoch header."""
    sig_hex = packet.get("signature", "")
    try:
        sig_bytes = bytes.fromhex(sig_hex)
        msg = canonical_bytes(build_signing_header(packet))
        pub_key.verify(sig_bytes, msg)
        return True
    except Exception:
        return False


def deterministic_dev_ed25519(role: str = "k_device") -> Ed25519PrivateKey:
    """Deterministic Ed25519 dev key matching backend/crypto_utils.py & scripts/init_keys.py."""
    seed = hashlib.sha256(f"auraguard-v2-dev-key:{role}".encode("utf-8")).digest()
    return Ed25519PrivateKey.from_private_bytes(seed)


def ensure_device_keypair(
    priv_path: Path = DEFAULT_DEVICE_PRIV_KEY,
    pub_path: Path = DEFAULT_DEVICE_PUB_KEY,
    *,
    deterministic: bool = True,
) -> tuple[Ed25519PrivateKey, Ed25519PublicKey]:
    """Load existing K_device Ed25519 keypair from PEM, or bootstrap matching backend dev key."""
    if priv_path.exists():
        priv_key = serialization.load_pem_private_key(priv_path.read_bytes(), password=None)
        if not isinstance(priv_key, Ed25519PrivateKey):
            raise TypeError(f"Expected Ed25519 private key in {priv_path}")
        return priv_key, priv_key.public_key()

    priv_path.parent.mkdir(parents=True, exist_ok=True)
    priv_key = deterministic_dev_ed25519("k_device") if deterministic else Ed25519PrivateKey.generate()
    pub_key = priv_key.public_key()

    priv_pem = priv_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    pub_pem = pub_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    priv_path.write_bytes(priv_pem)
    pub_path.write_bytes(pub_pem)
    return priv_key, pub_key
