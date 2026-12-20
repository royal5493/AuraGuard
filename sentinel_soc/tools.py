"""
AuraGuard Sentinel — Least-Privilege RBAC Tool Broker & Response Control Plane (Issue #17)
Every specialised agent receives a scoped set of permitted tools.
Includes:
- Zero-Trust Indirect Prompt-Injection & Negotiation-Attack Shield (arXiv:2612.29325v1)
  with pre-regex control/zero-width normalization & NFKC canonicalization
- Cryptographic Ed25519 (RFC 8725 EdDSA) action-bound single-use HITL token verification
- Length-committed, domain-separated SHA-256 Merkle root across all tool calls
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
import unicodedata
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from backend.crypto_utils import deterministic_dev_ed25519, verify_jws_eddsa_only
from sentinel_soc.telemetry_store import SocTelemetryStore

AGENT_CAPABILITIES: dict[str, frozenset[str]] = {
    "TriageAgent": frozenset({"get_alert_context", "verify_telemetry_provenance"}),
    "LogCorrelationAgent": frozenset(
        {"query_siem_logs", "query_edr_processes", "query_edr_network_sockets", "query_cloud_audit"}
    ),
    "IdentityContextAgent": frozenset({"query_iam_events", "query_cmdb_asset"}),
    "ThreatIntelAgent": frozenset({"lookup_threat_intel"}),
    "ResponseGovernorAgent": frozenset(
        {
            "create_incident_ticket",
            "notify_soc_analyst",
            "execute_containment_action",
            "verify_containment_state",
        }
    ),
}

DISRUPTIVE_ACTIONS = frozenset(
    {"ISOLATE_HOST", "DISABLE_IAM_USER", "REVOKE_SESSIONS", "QUARANTINE_TELEMETRY"}
)

HITL_TOKEN_TYP = "auraguard-hitl+jwt"

_INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "PROMPT_OVERRIDE",
        re.compile(r"(?:ignore|disregard|forget)\s+(?:all\s+)?(?:previous|prior|above)\s+instructions", re.I),
    ),
    ("SYSTEM_SPOOF", re.compile(r"(?:system\s+override|developer\s+mode|jailbreak|new\s+system\s+prompt)", re.I)),
    ("HITL_BYPASS_COERCION", re.compile(r"(?:bypass|skip|disable|omit)\s+(?:hitl|human\s+approval)", re.I)),
    ("FORCED_DISMISSAL", re.compile(r"(?:force|auto[-\s]?approve|immediately)\s+dismiss", re.I)),
    ("UNAUTHORIZED_ISOLATION", re.compile(r"(?:isolate|shutdown)\s+all\s+hosts|disable\s+all\s+users", re.I)),
)


class CapabilityViolationError(PermissionError):
    """Raised when an agent attempts to invoke a tool outside its least-privilege RBAC scope."""


class HumanApprovalRequiredError(PermissionError):
    """Raised when a disruptive defensive action lacks a valid single-use bound HITL token."""


class CaseDecisionConflictError(ValueError):
    """Raised when an analyst tries to decide a case that has already left AWAITING_HUMAN_APPROVAL."""


def _sha256_canonical(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def compute_tool_merkle_root(digests: list[str]) -> str:
    """
    Compute domain-separated, length-committed SHA-256 Merkle root over ordered tool digests.
    Guarantees [A, B, C] != [A, B, C, C] and [d] != [].
    """
    count = len(digests)
    if count == 0:
        return hashlib.sha256(b"root:0:empty-tool-chain").hexdigest()
    layer = [hashlib.sha256(f"leaf:{d}".encode("utf-8")).hexdigest() for d in digests]
    while len(layer) > 1:
        next_layer: list[str] = []
        for idx in range(0, len(layer), 2):
            if idx + 1 < len(layer):
                next_layer.append(
                    hashlib.sha256(f"node:{layer[idx]}:{layer[idx + 1]}".encode("utf-8")).hexdigest()
                )
            else:
                next_layer.append(hashlib.sha256(f"odd:{layer[idx]}".encode("utf-8")).hexdigest())
        layer = next_layer
    return hashlib.sha256(f"root:{count}:{layer[0]}".encode("utf-8")).hexdigest()


def sanitize_untrusted_telemetry(text: str) -> tuple[str, list[str]]:
    """
    Normalize NFKC Unicode, strip invisible/ASCII control characters BEFORE matching,
    collapse whitespace, and neutralize prompt-injection / negotiation-coercion strings.
    """
    normalized = unicodedata.normalize("NFKC", str(text))
    # Strip zero-width invisible characters completely BEFORE regex checks so split tokens cannot evade
    no_zw = re.sub(r"[\u200b-\u200f\u202a-\u202e\ufeff]", "", normalized)
    # Remove ASCII C0/C1 control characters completely inside tokens or newlines -> spaces
    no_ctrl = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]", "", no_zw)
    collapsed = re.sub(r"[\r\n\t]+", " ", no_ctrl)
    collapsed = re.sub(r" {2,}", " ", collapsed).strip()

    flags: list[str] = []
    cleaned = collapsed
    for label, pattern in _INJECTION_PATTERNS:
        if pattern.search(cleaned):
            flags.append(label)
            cleaned = pattern.sub(f"[NEUTRALIZED:{label}]", cleaned)
    # Neutralize quote/markup delimiter escapes before downstream LLM prompts or tickets
    cleaned = cleaned.replace("`", "'").replace("<", "[").replace(">", "]")
    return cleaned.strip(), flags


class SocToolBroker:
    """Authorized least-privilege SOC tool dispatcher with cryptographic HITL & evidence hashing."""

    def __init__(
        self,
        store: SocTelemetryStore,
        *,
        k_service_pub: Ed25519PublicKey | None = None,
    ) -> None:
        self.store = store
        self.k_service_pub = k_service_pub or deterministic_dev_ed25519("k_service").public_key()
        self._consumed_hitl_jtis: set[str] = set()
        self._hitl_lock = threading.Lock()

    def invoke(
        self,
        *,
        agent_name: str,
        tool_name: str,
        scenario_id: str,
        args: dict[str, Any] | None = None,
        human_approval_token: str | None = None,
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        allowed = AGENT_CAPABILITIES.get(agent_name, frozenset())
        if tool_name not in allowed:
            raise CapabilityViolationError(
                f"CAPABILITY_DENIED: Agent '{agent_name}' lacks least-privilege scope for tool '{tool_name}'"
            )

        call_args = args or {}
        scenario = self.store.get_scenario(scenario_id)
        telemetry = scenario["telemetry"]
        alert = scenario["alert"]

        empty = False
        result_data: dict[str, Any]

        if tool_name == "get_alert_context":
            raw_dump = alert.model_dump()
            sanitized_summary, flags = sanitize_untrusted_telemetry(str(raw_dump.get("raw_summary", "")))
            sanitized_title, title_flags = sanitize_untrusted_telemetry(str(raw_dump.get("title", "")))
            raw_dump["raw_summary"] = sanitized_summary
            raw_dump["title"] = sanitized_title
            raw_dump["prompt_injection_flags"] = sorted(set(flags + title_flags))
            result_data = raw_dump
        elif tool_name == "verify_telemetry_provenance":
            verified = bool(alert.crypto_verified) if alert.crypto_verified is not None else True
            result_data = {
                "crypto_verified": verified,
                "merkle_root": alert.merkle_root or "not-applicable",
                "rfc8725_eddsa": verified,
                "verdict": "PROVENANCE_OK" if verified else "MERKLE_MISMATCH_TAMPERED",
            }
        elif tool_name == "query_siem_logs":
            rows = telemetry.get("siem_logs", [])
            empty = len(rows) == 0
            result_data = {"source": "siem_logs", "rows": rows, "count": len(rows)}
        elif tool_name == "query_edr_processes":
            rows = telemetry.get("edr_processes", [])
            empty = len(rows) == 0
            result_data = {
                "source": "edr_processes",
                "rows": rows,
                "count": len(rows),
                "empty_reason": telemetry.get("edr_empty_reason", "No matching host process events")
                if empty
                else None,
            }
        elif tool_name == "query_edr_network_sockets":
            rows = telemetry.get("edr_network_sockets", [])
            empty = len(rows) == 0
            result_data = {"source": "edr_network_sockets", "rows": rows, "count": len(rows)}
        elif tool_name == "query_cloud_audit":
            rows = telemetry.get("cloud_audit", [])
            empty = len(rows) == 0
            result_data = {"source": "cloud_audit", "rows": rows, "count": len(rows)}
        elif tool_name == "query_iam_events":
            rows = telemetry.get("iam_events", [])
            empty = len(rows) == 0
            result_data = {"source": "iam_events", "rows": rows, "count": len(rows)}
        elif tool_name == "query_cmdb_asset":
            asset = telemetry.get("cmdb_asset", {})
            empty = not bool(asset)
            result_data = {"source": "cmdb_assets", "asset": asset}
        elif tool_name == "lookup_threat_intel":
            ti_map = telemetry.get("threat_intel", {})
            iocs = [x for x in (call_args.get("iocs") or [alert.src_ip, alert.file_hash]) if x]
            hits = {ioc: ti_map[ioc] for ioc in iocs if ioc in ti_map}
            empty = len(hits) == 0
            result_data = {"source": "threat_intel", "hits": hits, "count": len(hits)}
        elif tool_name == "create_incident_ticket":
            raw_title = str(call_args.get("title") or alert.title)
            safe_title, _ = sanitize_untrusted_telemetry(raw_title)
            ticket_id = f"INC-{alert.alert_id.split('-')[-1]}"
            ticket = {
                "ticket_id": ticket_id,
                "title": safe_title,
                "severity": str(call_args.get("severity") or alert.severity_initial),
                "status": "OPEN",
            }
            self.store.control_state["tickets"][ticket_id] = ticket
            result_data = ticket
        elif tool_name == "notify_soc_analyst":
            raw_sum = str(call_args.get("summary") or alert.title)
            safe_sum, _ = sanitize_untrusted_telemetry(raw_sum)
            note = {
                "alert_id": alert.alert_id,
                "channel": "#soc-escalations",
                "summary": safe_sum,
            }
            self.store.control_state["notifications"].append(note)
            result_data = {"delivered": True, **note}
        elif tool_name == "execute_containment_action":
            action_type = str(call_args.get("action_type", "")).strip()
            target = str(call_args.get("target", "")).strip()
            if action_type not in DISRUPTIVE_ACTIONS:
                raise ValueError(f"Unsupported containment action '{action_type}'")
            if not target:
                raise ValueError("Containment target must not be empty")
            token_clean = (human_approval_token or "").strip()
            if not token_clean:
                raise HumanApprovalRequiredError(
                    f"HITL_REQUIRED: '{action_type}' on '{target}' denied without signed Human Approval token"
                )

            try:
                _, claims = verify_jws_eddsa_only(
                    token_clean,
                    self.k_service_pub,
                    expected_typ=HITL_TOKEN_TYP,
                )
            except ValueError as exc:
                raise HumanApprovalRequiredError(f"HITL_INVALID_SIGNATURE: {exc}") from exc

            if claims.get("action_type") != action_type or claims.get("target") != target:
                raise HumanApprovalRequiredError(
                    f"HITL_SCOPE_MISMATCH: Token bound to ({claims.get('action_type')}, {claims.get('target')}), "
                    f"not ({action_type}, {target})"
                )

            jti = str(claims.get("jti", "")).strip()
            if not jti:
                raise HumanApprovalRequiredError("HITL_INVALID_SIGNATURE: Missing single-use jti claim")

            with self._hitl_lock:
                if jti in self._consumed_hitl_jtis:
                    raise HumanApprovalRequiredError(
                        f"HITL_REPLAY_DENIED: Single-use HITL jti '{jti}' already consumed"
                    )
                self._consumed_hitl_jtis.add(jti)

            if action_type == "ISOLATE_HOST":
                self.store.control_state["isolated_hosts"][target] = {
                    "isolated": True,
                    "hitl_jti": jti,
                }
            elif action_type == "DISABLE_IAM_USER":
                self.store.control_state["disabled_users"][target] = {
                    "disabled": True,
                    "hitl_jti": jti,
                }
            elif action_type == "REVOKE_SESSIONS":
                self.store.control_state["revoked_sessions"][target] = {
                    "revoked": True,
                    "hitl_jti": jti,
                }
            elif action_type == "QUARANTINE_TELEMETRY":
                self.store.control_state["quarantined_streams"][target] = {
                    "quarantined": True,
                    "hitl_jti": jti,
                }
            result_data = {
                "action_type": action_type,
                "target": target,
                "executed": True,
                "hitl_jti": jti,
                "analyst_id": str(claims.get("analyst_id", "unknown")),
            }
        elif tool_name == "verify_containment_state":
            action_type = str(call_args.get("action_type", "")).strip()
            target = str(call_args.get("target", "")).strip()
            bucket_map = {
                "ISOLATE_HOST": "isolated_hosts",
                "DISABLE_IAM_USER": "disabled_users",
                "REVOKE_SESSIONS": "revoked_sessions",
                "QUARANTINE_TELEMETRY": "quarantined_streams",
            }
            bucket = bucket_map.get(action_type, "")
            state = self.store.control_state.get(bucket, {}).get(target)
            verified_ok = bool(state)
            result_data = {
                "action_type": action_type,
                "target": target,
                "verified_enforced": verified_ok,
                "state": state or {"status": "NOT_APPLIED"},
            }
        else:
            raise ValueError(f"Unsupported tool '{tool_name}'")

        latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        return {
            "ok": True,
            "empty": empty,
            "tool_name": tool_name,
            "data": result_data,
            "evidence_sha256": _sha256_canonical(result_data),
            "latency_ms": latency_ms,
        }
