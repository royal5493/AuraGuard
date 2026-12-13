"""
AuraGuard v2.0 — Deterministic Dev Keypair & FDA Sec. 524B SBOM Bootstrapper (Issues #1 & #5)

Generates Ed25519 test keypairs under `keys/`:
  - k_device_priv.pem   / k_device_pub.pem   (Edge Wearable)
  - k_service_priv.pem  / k_service_pub.pem  (Central Inference & SD-JWT Issuer)
  - k_patient_priv.pem  / k_patient_pub.pem  (Patient Vault Holder)
  - k_recovery_priv.pem / k_recovery_pub.pem (Emergency Break-Glass Recovery)
  - k_recovery_shares.json                   (2-of-3 Shamir shares over GF(256))
  - sbom_manifest.json / sbom_sha256.txt     (FDA Sec. 524B pinned SBOM digest)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.crypto_utils import DEFAULT_KEYS_DIR, ensure_all_keys, load_sbom_sha256  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate AuraGuard v2.0 Ed25519 keypairs and FDA Sec. 524B sbom_sha256."
    )
    parser.add_argument(
        "--keys-dir",
        type=Path,
        default=DEFAULT_KEYS_DIR,
        help="Target directory for PEM keypairs and SBOM manifest (default: keys/).",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing PEM keys, Shamir shares, and SBOM manifest.",
    )
    parser.add_argument(
        "--random",
        action="store_true",
        help="Use fresh OS entropy instead of deterministic hackathon dev keys.",
    )
    args = parser.parse_args()

    keys = ensure_all_keys(
        keys_dir=args.keys_dir,
        force=args.force,
        deterministic=not args.random,
    )
    sbom_sha256 = load_sbom_sha256(args.keys_dir)
    manifest = json.loads((args.keys_dir / "sbom_manifest.json").read_text(encoding="utf-8"))

    print(f"[AuraGuard init_keys] Keys directory: {args.keys_dir}")
    for role, (_priv, pub) in keys.items():
        pub_hex = pub.public_bytes_raw().hex()[:16]
        print(f"  - {role}: pub={pub_hex}... ({role}_priv.pem, {role}_pub.pem)")
    print(f"  - k_recovery 2-of-3 Shamir shares: {args.keys_dir / 'k_recovery_shares.json'}")
    print(
        f"  - FDA Sec. 524B sbom_sha256: {sbom_sha256} "
        f"({manifest['package_count']} packages)"
    )


if __name__ == "__main__":
    main()
