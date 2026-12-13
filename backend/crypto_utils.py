"""
AuraGuard v2.0 — Cryptography, Merkle, Vault Encryption & Audit Chain Utilities
Issues #1, #5, #6, #7:
- Canonical JSON serialization (RFC/Blueprint Section 5.2)
- 5x1s SHA-256 chunk hashing & binary Merkle root verification
- Ed25519 (EdDSA) key loading, deterministic dev bootstrap, and strict RFC 8725 alg == "EdDSA" checks
- Canonical InferenceReceipt SHA-256 signing & verification (K_service)
- AES-256-GCM dual-wrapped DEK vault encryption (12B nonce + AAD=record_id)
- 2-of-3 Shamir Secret Sharing over GF(256) for K_recovery emergency custodian reconstruction
- CERT-In 180d-ready SHA-256 hash-chained Break-Glass audit log hashing & verification
"""

from __future__ import annotations

import base64
import hashlib
import importlib.metadata
import json
import os
import secrets
import subprocess
import sys
from pathlib import Path
from typing import Any, Sequence

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.asymmetric.x25519 import (
    X25519PrivateKey,
    X25519PublicKey,
)
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_KEYS_DIR = REPO_ROOT / "keys"

KEY_ROLES = ("k_device", "k_service", "k_patient", "k_recovery")
CUSTODIAN_ROLES = ("CUSTODIAN_CLINICIAN", "CUSTODIAN_REGISTRAR", "CUSTODIAN_ADMIN")

EPOCH_SAMPLES = 1800
CHUNK_COUNT = 5
CHUNK_SIZE = 360
ALLOWED_JWS_ALGS = frozenset({"EdDSA"})
_CURVE25519_P = (1 << 255) - 19
_GF256_POLY = 0x11B


def b64u_enc(data: bytes) -> str:
    """Base64url encode without padding."""
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64u_dec(text: str) -> bytes:
    """Base64url decode with automatic padding."""
    padded = text + "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(padded.encode("ascii"))


def canonical_bytes(payload: dict[str, Any]) -> bytes:
    """Deterministic UTF-8 canonical JSON encoding matching Blueprint Section 5.2."""
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


# ---------------------------------------------------------------------------
# Key Management & SBOM Pinning
# ---------------------------------------------------------------------------


def deterministic_dev_ed25519(role: str) -> Ed25519PrivateKey:
    """Generate deterministic Ed25519 dev test keypair for a role (local hackathon dev only)."""
    seed = hashlib.sha256(f"auraguard-v2-dev-key:{role}".encode("utf-8")).digest()
    return Ed25519PrivateKey.from_private_bytes(seed)


def save_ed25519_keypair(priv_key: Ed25519PrivateKey, priv_path: Path, pub_path: Path) -> None:
    """Persist an Ed25519 keypair in PKCS8 / SubjectPublicKeyInfo PEM format."""
    priv_path.parent.mkdir(parents=True, exist_ok=True)
    priv_pem = priv_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    pub_pem = priv_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    priv_path.write_bytes(priv_pem)
    pub_path.write_bytes(pub_pem)


def load_ed25519_private_key(path: Path) -> Ed25519PrivateKey:
    key = serialization.load_pem_private_key(path.read_bytes(), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise TypeError(f"Expected Ed25519 private key in {path}")
    return key


def load_ed25519_public_key(path: Path) -> Ed25519PublicKey:
    key = serialization.load_pem_public_key(path.read_bytes())
    if not isinstance(key, Ed25519PublicKey):
        raise TypeError(f"Expected Ed25519 public key in {path}")
    return key


def public_key_to_okp_jwk(pub_key: Ed25519PublicKey) -> dict[str, str]:
    """Encode Ed25519 public key as RFC 8037 OKP JWK."""
    return {
        "kty": "OKP",
        "crv": "Ed25519",
        "x": b64u_enc(pub_key.public_bytes_raw()),
    }


def okp_jwk_to_public_key(jwk: dict[str, Any]) -> Ed25519PublicKey:
    """Decode RFC 8037 OKP Ed25519 JWK into Ed25519PublicKey."""
    if jwk.get("kty") != "OKP" or jwk.get("crv") != "Ed25519" or not isinstance(jwk.get("x"), str):
        raise ValueError("Invalid OKP Ed25519 JWK")
    raw = b64u_dec(jwk["x"])
    if len(raw) != 32:
        raise ValueError("Ed25519 public key must be 32 bytes")
    return Ed25519PublicKey.from_public_bytes(raw)


def compute_sbom_sha256(requirements_path: Path | None = None) -> tuple[str, list[str]]:
    """
    Compute FDA Sec. 524B pinned SBOM SHA-256 over `pip freeze` (or importlib.metadata fallback).
    Returns (hex_digest, sorted_package_lines).
    """
    lines: list[str] = []
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "pip", "freeze"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            lines = sorted(
                line.strip()
                for line in proc.stdout.splitlines()
                if line.strip() and not line.strip().startswith("#")
            )
    except Exception:
        lines = []

    if not lines:
        lines = sorted(
            {
                f"{dist.metadata['Name']}=={dist.version}"
                for dist in importlib.metadata.distributions()
                if dist.metadata.get("Name")
            }
        )

    if not lines and requirements_path and requirements_path.exists():
        lines = sorted(
            line.strip()
            for line in requirements_path.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.strip().startswith("#")
        )

    digest = hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()
    return digest, lines


def ensure_all_keys(
    keys_dir: Path = DEFAULT_KEYS_DIR,
    *,
    force: bool = False,
    deterministic: bool = True,
) -> dict[str, tuple[Ed25519PrivateKey, Ed25519PublicKey]]:
    """Ensure K_device, K_service, K_patient, K_recovery PEMs, shares, and SBOM manifest exist."""
    keys_dir.mkdir(parents=True, exist_ok=True)
    result: dict[str, tuple[Ed25519PrivateKey, Ed25519PublicKey]] = {}

    for role in KEY_ROLES:
        priv_path = keys_dir / f"{role}_priv.pem"
        pub_path = keys_dir / f"{role}_pub.pem"

        if not force and priv_path.exists():
            priv = load_ed25519_private_key(priv_path)
            pub = priv.public_key()
            if not pub_path.exists():
                save_ed25519_keypair(priv, priv_path, pub_path)
        else:
            priv = deterministic_dev_ed25519(role) if deterministic else Ed25519PrivateKey.generate()
            pub = priv.public_key()
            save_ed25519_keypair(priv, priv_path, pub_path)

        result[role] = (priv, pub)

    # Ensure 2-of-3 Shamir custodian shares exist for K_recovery
    shares_path = keys_dir / "k_recovery_shares.json"
    k_rec_priv = result["k_recovery"][0]
    if force or not shares_path.exists():
        shares = split_secret_2of3(k_rec_priv.private_bytes_raw())
        shares_payload = {
            "threshold": 2,
            "total": 3,
            "algorithm": "shamir-gf256",
            "shares": [
                {"custodian": CUSTODIAN_ROLES[i], **shares[i]}
                for i in range(3)
            ],
        }
        shares_path.write_text(json.dumps(shares_payload, indent=2), encoding="utf-8")

    # Ensure SBOM manifest exists
    sbom_path = keys_dir / "sbom_manifest.json"
    sbom_txt_path = keys_dir / "sbom_sha256.txt"
    if force or not sbom_path.exists():
        req_path = REPO_ROOT / "backend" / "requirements.txt"
        sbom_digest, packages = compute_sbom_sha256(req_path)
        manifest = {
            "standard": "FDA-Sec-524B-SBOM",
            "sbom_sha256": sbom_digest,
            "package_count": len(packages),
            "packages": packages,
        }
        sbom_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        sbom_txt_path.write_text(f"{sbom_digest}\n", encoding="utf-8")

    return result


def load_sbom_sha256(keys_dir: Path = DEFAULT_KEYS_DIR) -> str:
    """Read pinned sbom_sha256 from keys/sbom_manifest.json or compute dynamically."""
    manifest_path = keys_dir / "sbom_manifest.json"
    if manifest_path.exists():
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        digest = data.get("sbom_sha256", "")
        if isinstance(digest, str) and len(digest) == 64:
            return digest
    digest, _ = compute_sbom_sha256(REPO_ROOT / "backend" / "requirements.txt")
    return digest


# ---------------------------------------------------------------------------
# Strict RFC 8725 JWS + Epoch Telemetry Verification
# ---------------------------------------------------------------------------


def sign_jws_eddsa(
    header: dict[str, Any],
    payload: dict[str, Any],
    priv_key: Ed25519PrivateKey,
) -> str:
    """Create compact JWS signed strictly with alg='EdDSA'."""
    hdr = {**header, "alg": "EdDSA"}
    hdr_b64 = b64u_enc(canonical_bytes(hdr))
    body_b64 = b64u_enc(canonical_bytes(payload))
    signing_input = f"{hdr_b64}.{body_b64}".encode("ascii")
    sig_b64 = b64u_enc(priv_key.sign(signing_input))
    return f"{hdr_b64}.{body_b64}.{sig_b64}"


def verify_jws_eddsa_only(
    compact_jws: str,
    pub_key: Ed25519PublicKey,
    expected_typ: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """
    Verify compact JWS enforcing RFC 8725 strict allowlist: alg == 'EdDSA'.
    Rejects alg:none, HS256, RS256, etc. BEFORE signature checking.
    """
    parts = compact_jws.split(".")
    if len(parts) != 3:
        raise ValueError("INVALID_SIGNATURE: Malformed compact JWS")
    hdr_b64, body_b64, sig_b64 = parts

    try:
        hdr = json.loads(b64u_dec(hdr_b64))
    except Exception as exc:
        raise ValueError("INVALID_SIGNATURE: Unreadable JWS header") from exc

    if not isinstance(hdr, dict) or hdr.get("alg") not in ALLOWED_JWS_ALGS:
        raise ValueError(f"ALG_NOT_ALLOWED: Expected alg='EdDSA', got {hdr.get('alg')!r}")

    if expected_typ is not None and hdr.get("typ") != expected_typ:
        raise ValueError(f"ALG_NOT_ALLOWED: Expected typ={expected_typ!r}, got {hdr.get('typ')!r}")

    if not sig_b64:
        raise ValueError("INVALID_SIGNATURE: Empty JWS signature")

    signing_input = f"{hdr_b64}.{body_b64}".encode("ascii")
    try:
        sig_bytes = b64u_dec(sig_b64)
        pub_key.verify(sig_bytes, signing_input)
    except Exception as exc:
        raise ValueError("INVALID_SIGNATURE: Ed25519 verification failed") from exc

    try:
        body = json.loads(b64u_dec(body_b64))
    except Exception as exc:
        raise ValueError("INVALID_SIGNATURE: Unreadable JWS payload") from exc

    if not isinstance(body, dict):
        raise ValueError("INVALID_SIGNATURE: JWS payload must be JSON object")
    return hdr, body


def compute_chunk_hashes(samples: Sequence[float]) -> list[str]:
    """Split 1,800 samples (5s @ 360Hz) into five 1-second (360-sample) SHA-256 hex digests."""
    if len(samples) != EPOCH_SAMPLES:
        raise ValueError(f"Expected {EPOCH_SAMPLES} samples, got {len(samples)}")
    hashes_out: list[str] = []
    for i in range(CHUNK_COUNT):
        chunk = [round(float(v), 4) for v in samples[i * CHUNK_SIZE : (i + 1) * CHUNK_SIZE]]
        chunk_bytes = json.dumps(chunk, separators=(",", ":")).encode("utf-8")
        hashes_out.append(hashlib.sha256(chunk_bytes).hexdigest())
    return hashes_out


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


def verify_merkle(
    samples: Sequence[float],
    chunk_hashes: Sequence[str],
    batch_merkle_root: str,
) -> bool:
    """Recompute 5x1s chunk hashes and Merkle root from raw samples and verify exact match."""
    if len(samples) != EPOCH_SAMPLES or len(chunk_hashes) != CHUNK_COUNT:
        return False
    try:
        expected_chunks = compute_chunk_hashes(samples)
        if list(chunk_hashes) != expected_chunks:
            return False
        return compute_merkle_root(expected_chunks) == batch_merkle_root
    except Exception:
        return False


def build_epoch_signing_header(packet: dict[str, Any]) -> dict[str, Any]:
    """Extract the 5 canonical header fields signed by K_device (Blueprint Contract 1)."""
    return {
        "device_id": packet["device_id"],
        "session_id": packet["session_id"],
        "seq": packet["seq"],
        "timestamp_utc": packet["timestamp_utc"],
        "batch_merkle_root": packet["batch_merkle_root"],
    }


def verify_epoch_signature(packet: dict[str, Any], pub_key: Ed25519PublicKey) -> bool:
    """Verify Ed25519 signature over canonical epoch header."""
    sig_hex = packet.get("signature", "")
    if not isinstance(sig_hex, str) or not sig_hex:
        return False
    try:
        sig_bytes = bytes.fromhex(sig_hex)
        msg = canonical_bytes(build_epoch_signing_header(packet))
        pub_key.verify(sig_bytes, msg)
        return True
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Inference Receipt Signing & Verification (K_service)
# ---------------------------------------------------------------------------


def issue_receipt(core_fields: dict[str, Any], k_service_priv: Ed25519PrivateKey) -> dict[str, Any]:
    """Compute canonical SHA-256 receipt_hash and sign with K_service (Blueprint Section 5.2)."""
    digest_hex = hashlib.sha256(canonical_bytes(core_fields)).hexdigest()
    sig_hex = k_service_priv.sign(bytes.fromhex(digest_hex)).hex()
    return {
        **core_fields,
        "receipt_hash": digest_hex,
        "service_signature": sig_hex,
    }


def verify_receipt_signature(receipt: dict[str, Any], k_service_pub: Ed25519PublicKey) -> bool:
    """Verify InferenceReceipt receipt_hash and K_service Ed25519 signature."""
    core_fields = {
        k: v for k, v in receipt.items() if k not in {"receipt_hash", "service_signature"}
    }
    expected_digest = hashlib.sha256(canonical_bytes(core_fields)).hexdigest()
    if receipt.get("receipt_hash") != expected_digest:
        return False
    try:
        sig_bytes = bytes.fromhex(receipt.get("service_signature", ""))
        k_service_pub.verify(sig_bytes, bytes.fromhex(expected_digest))
        return True
    except Exception:
        return False


# ---------------------------------------------------------------------------
# AES-256-GCM Dual-Wrapped DEK Vault Encryption
# ---------------------------------------------------------------------------


def _ed25519_priv_to_x25519(priv: Ed25519PrivateKey) -> X25519PrivateKey:
    seed = priv.private_bytes_raw()
    h = bytearray(hashlib.sha512(seed).digest()[:32])
    h[0] &= 248
    h[31] &= 127
    h[31] |= 64
    return X25519PrivateKey.from_private_bytes(bytes(h))


def _ed25519_pub_to_x25519(pub: Ed25519PublicKey) -> X25519PublicKey:
    ed_bytes = pub.public_bytes_raw()
    y = int.from_bytes(ed_bytes, "little") & ((1 << 255) - 1)
    denom = (1 - y) % _CURVE25519_P
    u = ((1 + y) * pow(denom, _CURVE25519_P - 2, _CURVE25519_P)) % _CURVE25519_P
    return X25519PublicKey.from_public_bytes(u.to_bytes(32, "little"))


def wrap_dek(dek: bytes, recipient_ed_pub: Ed25519PublicKey) -> bytes:
    """Wrap a 32-byte symmetric DEK under an Ed25519 public key via X25519 ECDH + AES-256-GCM."""
    eph = X25519PrivateKey.generate()
    eph_pub_bytes = eph.public_key().public_bytes_raw()
    shared = eph.exchange(_ed25519_pub_to_x25519(recipient_ed_pub))
    kek = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=eph_pub_bytes,
        info=b"auraguard-dek-wrap-v2",
    ).derive(shared)
    nonce = os.urandom(12)
    ct = AESGCM(kek).encrypt(nonce, dek, associated_data=b"auraguard-dek-wrap")
    return eph_pub_bytes + nonce + ct


def unwrap_dek(wrapped_blob: bytes, recipient_ed_priv: Ed25519PrivateKey) -> bytes:
    """Unwrap a DEK encrypted via wrap_dek using the recipient Ed25519 private key."""
    if len(wrapped_blob) < 44:
        raise ValueError("Invalid wrapped DEK blob")
    eph_pub_bytes = wrapped_blob[:32]
    nonce = wrapped_blob[32:44]
    ct = wrapped_blob[44:]
    x_priv = _ed25519_priv_to_x25519(recipient_ed_priv)
    shared = x_priv.exchange(X25519PublicKey.from_public_bytes(eph_pub_bytes))
    kek = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=eph_pub_bytes,
        info=b"auraguard-dek-wrap-v2",
    ).derive(shared)
    return AESGCM(kek).decrypt(nonce, ct, associated_data=b"auraguard-dek-wrap")


def encrypt_vault_payload(
    record_id: str,
    payload: dict[str, Any],
    k_patient_pub: Ed25519PublicKey,
    k_recovery_pub: Ed25519PublicKey,
) -> dict[str, bytes]:
    """
    Encrypt sensitive telemetry payload with fresh 256-bit DEK under AES-256-GCM
    (12B nonce + AAD=record_id), dual-wrapped for K_patient and K_recovery.
    """
    dek = os.urandom(32)
    nonce_gcm = os.urandom(12)
    plaintext = canonical_bytes(payload)
    ciphertext = AESGCM(dek).encrypt(nonce_gcm, plaintext, associated_data=record_id.encode("utf-8"))
    return {
        "nonce_gcm": nonce_gcm,
        "ciphertext": ciphertext,
        "wrapped_dek_patient": wrap_dek(dek, k_patient_pub),
        "wrapped_dek_emergency": wrap_dek(dek, k_recovery_pub),
    }


def decrypt_vault_payload(
    record_id: str,
    nonce_gcm: bytes,
    ciphertext: bytes,
    wrapped_dek: bytes,
    recipient_priv: Ed25519PrivateKey,
) -> dict[str, Any]:
    """Unwrap DEK and decrypt AES-256-GCM vault ciphertext using AAD=record_id."""
    dek = unwrap_dek(wrapped_dek, recipient_priv)
    plaintext = AESGCM(dek).decrypt(nonce_gcm, ciphertext, associated_data=record_id.encode("utf-8"))
    return json.loads(plaintext.decode("utf-8"))


# ---------------------------------------------------------------------------
# 2-of-3 Shamir Secret Sharing over GF(256) (Day-3 Stretch for K_recovery)
# ---------------------------------------------------------------------------


def _gf256_mul(a: int, b: int) -> int:
    res = 0
    for _ in range(8):
        if b & 1:
            res ^= a
        hi = a & 0x80
        a = (a << 1) & 0xFF
        if hi:
            a ^= _GF256_POLY & 0xFF
        b >>= 1
    return res


def _gf256_inv(a: int) -> int:
    if a == 0:
        raise ZeroDivisionError("Cannot invert 0 in GF(256)")
    # Fermat's Little Theorem in GF(2^8): a^254 == a^-1
    res = 1
    base = a
    exp = 254
    while exp:
        if exp & 1:
            res = _gf256_mul(res, base)
        base = _gf256_mul(base, base)
        exp >>= 1
    return res


def split_secret_2of3(secret: bytes) -> list[dict[str, Any]]:
    """Split a secret byte string into 3 Shamir shares (threshold=2) over GF(256)."""
    coeffs = [secrets.randbelow(256) for _ in secret]
    shares: list[dict[str, Any]] = []
    for x in (1, 2, 3):
        y = bytes(secret[i] ^ _gf256_mul(coeffs[i], x) for i in range(len(secret)))
        shares.append({"x": x, "y_b64u": b64u_enc(y)})
    return shares


def reconstruct_secret_2of3(shares: Sequence[dict[str, Any]]) -> bytes:
    """Reconstruct secret from any 2 distinct Shamir shares over GF(256)."""
    if len(shares) < 2:
        raise ValueError("At least 2 custodian shares are required for 2-of-3 reconstruction")
    s1, s2 = shares[0], shares[1]
    x1, x2 = int(s1["x"]), int(s2["x"])
    if x1 == x2 or x1 <= 0 or x2 <= 0:
        raise ValueError("Custodian shares must have distinct positive x indices")
    y1, y2 = b64u_dec(s1["y_b64u"]), b64u_dec(s2["y_b64u"])
    if len(y1) != len(y2):
        raise ValueError("Share lengths do not match")

    denom_inv = _gf256_inv(x1 ^ x2)
    l1 = _gf256_mul(x2, denom_inv)
    l2 = _gf256_mul(x1, denom_inv)
    return bytes(_gf256_mul(y1[i], l1) ^ _gf256_mul(y2[i], l2) for i in range(len(y1)))


# ---------------------------------------------------------------------------
# CERT-In 180d SHA-256 Hash-Chained Audit Log Helpers
# ---------------------------------------------------------------------------


def compute_audit_entry_hash(
    prev_hash: str,
    timestamp_utc: str,
    record_id: str,
    actor_role: str,
    action: str,
    reason_code: str,
    ttl_sec: int,
) -> str:
    """Compute entry_hash = SHA256(prev_hash + '|' + canonical_payload)."""
    payload = canonical_bytes(
        {
            "timestamp_utc": timestamp_utc,
            "record_id": record_id,
            "actor_role": actor_role,
            "action": action,
            "reason_code": reason_code,
            "ttl_sec": ttl_sec,
        }
    )
    return hashlib.sha256(f"{prev_hash}|".encode("utf-8") + payload).hexdigest()


def verify_audit_chain(entries: Sequence[dict[str, Any]]) -> bool:
    """Verify hash-chain continuity and integrity from genesis ('0'*64) across all audit rows."""
    expected_prev = "0" * 64
    for entry in entries:
        if entry.get("prev_hash") != expected_prev:
            return False
        expected_hash = compute_audit_entry_hash(
            prev_hash=entry["prev_hash"],
            timestamp_utc=entry["timestamp_utc"],
            record_id=entry["record_id"],
            actor_role=entry["actor_role"],
            action=entry["action"],
            reason_code=entry["reason_code"],
            ttl_sec=int(entry["ttl_sec"]),
        )
        if entry.get("entry_hash") != expected_hash:
            return False
        expected_prev = expected_hash
    return True
