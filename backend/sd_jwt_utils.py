"""
AuraGuard v2.0 — ~25-LOC Pure-Python IETF RFC 9901 SD-JWT VC + kb+jwt (Issue #7)
Zero external VC/JSON-LD libraries (`hashlib`, `base64`, `json` + `cryptography` Ed25519 only).
Enforces RFC 8725 strict `alg == "EdDSA"` allowlist, `_sd` salted SHA-256 disclosures,
`kb+jwt` (`nonce`, `aud`, `sd_hash`), and offline zero-issuer-callback verification.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import time
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from backend.crypto_utils import (
    b64u_dec,
    b64u_enc,
    okp_jwk_to_public_key,
    public_key_to_okp_jwk,
    sign_jws_eddsa,
    verify_jws_eddsa_only,
)

ISSUER_ID = "auraguard-node-1"
VCT_URI = "https://auraguard.local/CardiacEligibility"
SOC_VCT_URI = "https://auraguard.local/SocIncidentAttestation"
PII_MASKED_CLAIMS = ("patient_name", "abha_id", "raw_waveform_ref", "confidence")
SOC_MASKED_CLAIMS = ("affected_user", "internal_ip", "host_fqdn", "raw_siem_ref")
ALL_PROTECTED_MASKED_CLAIMS = PII_MASKED_CLAIMS + SOC_MASKED_CLAIMS


def _encode_disclosure(claim_name: str, claim_value: Any) -> tuple[str, str]:
    salt = secrets.token_hex(16)
    disc_b64 = b64u_enc(json.dumps([salt, claim_name, claim_value], separators=(",", ":")).encode("utf-8"))
    digest = b64u_enc(hashlib.sha256(disc_b64.encode("ascii")).digest())
    return disc_b64, digest


def issue_sd_jwt_vc(
    *,
    record_id: str,
    receipt: dict[str, Any],
    k_service_priv: Ed25519PrivateKey,
    k_patient_pub: Ed25519PublicKey,
    patient_name: str = "Aarav Sharma",
    abha_id: str = "91-4821-7712-0091",
) -> str:
    """Issue a cnf-bound RFC 9901 dc+sd-jwt VC with PII fields masked in salted _sd digests."""
    statement = "NO_ARRHYTHMIA_DETECTED" if receipt["prediction"] == "NO_ARRHYTHMIA" else "ARRHYTHMIA_REVIEW_REQUIRED"
    window_utc = f"{receipt['window_start_utc']}..{receipt['window_end_utc']}"
    claims = [
        ("statement", statement),
        ("window_utc", window_utc),
        ("patient_name", patient_name),
        ("abha_id", abha_id),
        ("raw_waveform_ref", f"vault://{record_id}"),
        ("confidence", receipt["confidence"]),
    ]
    encoded = [_encode_disclosure(k, v) for k, v in claims]
    issuer_payload = {
        "iss": ISSUER_ID,
        "vct": VCT_URI,
        "_sd_alg": "sha-256",
        "_sd": [digest for _, digest in encoded],
        "model_ver": receipt["model_ver"],
        "cnf": {"jwk": public_key_to_okp_jwk(k_patient_pub)},
    }
    issuer_jwt = sign_jws_eddsa({"typ": "dc+sd-jwt"}, issuer_payload, k_service_priv)
    return "~".join([issuer_jwt, *(disc for disc, _ in encoded), ""])


def create_sd_jwt_presentation(
    *,
    sd_jwt_vc: str,
    k_patient_priv: Ed25519PrivateKey,
    nonce: str,
    aud: str,
    disclose_keys: tuple[str, ...] = ("statement", "window_utc"),
) -> dict[str, Any]:
    """Strip PII disclosures, keep only requested claims, and sign kb+jwt with K_patient."""
    parts = [p for p in sd_jwt_vc.split("~") if p]
    issuer_jwt, all_disclosures = parts[0], parts[1:]
    body = json.loads(b64u_dec(issuer_jwt.split(".")[1]))
    selected, disclosed_fields = [], {"model_ver": body["model_ver"]}
    for d in all_disclosures:
        _salt, key, val = json.loads(b64u_dec(d))
        if key in disclose_keys:
            selected.append(d)
            disclosed_fields[key] = val
    sd_prefix = "~".join([issuer_jwt, *selected]) + "~"
    sd_hash = b64u_enc(hashlib.sha256(sd_prefix.encode("ascii")).digest())
    kb_jwt = sign_jws_eddsa(
        {"typ": "kb+jwt"},
        {"nonce": nonce, "aud": aud, "iat": int(time.time()), "sd_hash": sd_hash},
        k_patient_priv,
    )
    return {
        "sd_jwt_compact": f"{sd_prefix}{kb_jwt}",
        "masked_fields": (
            list(SOC_MASKED_CLAIMS)
            if body.get("vct") == SOC_VCT_URI
            else list(PII_MASKED_CLAIMS)
        ),
        "disclosed_fields": disclosed_fields,
    }


def issue_soc_incident_sd_jwt(
    *,
    case_id: str,
    verdict: str,
    status: str,
    window_start_utc: str,
    window_end_utc: str,
    host_id: str,
    user_id: str,
    src_ip: str,
    k_service_priv: Ed25519PrivateKey,
    k_patient_pub: Ed25519PublicKey,
) -> str:
    """Issue a cnf-bound RFC 9901 SD-JWT VC proving CERT-In SOC containment with zero internal PII."""
    statement = f"{verdict} ({status})"
    claims = [
        ("statement", statement),
        ("window_utc", f"{window_start_utc}..{window_end_utc}"),
        ("affected_user", user_id),
        ("internal_ip", src_ip),
        ("host_fqdn", host_id),
        ("raw_siem_ref", f"soc-vault://{case_id}"),
    ]
    encoded = [_encode_disclosure(k, v) for k, v in claims]
    issuer_payload = {
        "iss": ISSUER_ID,
        "vct": SOC_VCT_URI,
        "_sd_alg": "sha-256",
        "_sd": [digest for _, digest in encoded],
        "model_ver": "auraguard-sentinel-v1.0",
        "cnf": {"jwk": public_key_to_okp_jwk(k_patient_pub)},
    }
    issuer_jwt = sign_jws_eddsa({"typ": "dc+sd-jwt"}, issuer_payload, k_service_priv)
    return "~".join([issuer_jwt, *(disc for disc, _ in encoded), ""])


def verify_sd_jwt_vp(
    vp: str,
    k_service_pub: Ed25519PublicKey,
    expected_nonce: str,
    expected_aud: str,
) -> dict[str, Any]:
    """~25-LOC Pure-Python IETF RFC 9901 + RFC 8725 EdDSA-only verifier (0 issuer callback)."""
    *disclosures, kb_jwt = vp.strip().split("~")
    issuer_jwt, disclosed_raw = disclosures[0], [d for d in disclosures[1:] if d]
    _, body = verify_jws_eddsa_only(issuer_jwt, k_service_pub, expected_typ="dc+sd-jwt")
    sd_set = set(body.get("_sd", []))
    revealed: dict[str, Any] = {}
    for d in disclosed_raw:
        if b64u_enc(hashlib.sha256(d.encode("ascii")).digest()) not in sd_set:
            raise ValueError("DISCLOSURE_TAMPERED: Disclosure digest missing from _sd")
        _salt, k, v = json.loads(b64u_dec(d))
        if k in ALL_PROTECTED_MASKED_CLAIMS:
            raise ValueError("DISCLOSURE_TAMPERED: PII claim cannot be exposed in Zero-PII QR")
        revealed[k] = v
    k_patient_pub = okp_jwk_to_public_key(body["cnf"]["jwk"])
    _, kb = verify_jws_eddsa_only(kb_jwt, k_patient_pub, expected_typ="kb+jwt")
    expected_sd_hash = b64u_enc(hashlib.sha256(("~".join(disclosures) + "~").encode("ascii")).digest())
    if kb.get("sd_hash") != expected_sd_hash:
        raise ValueError("DISCLOSURE_TAMPERED: kb+jwt sd_hash mismatch")
    if kb.get("nonce") != expected_nonce or kb.get("aud") != expected_aud:
        raise ValueError("NONCE_USED_OR_EXPIRED: kb+jwt nonce or aud mismatch")
    return {**revealed, "model_ver": body["model_ver"], "iss": body["iss"]}
