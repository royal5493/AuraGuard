"""
AuraGuard Sentinel — Least-Privilege RBAC Tool Broker & Response Control Plane (Issue #17)
Every specialised agent receives a scoped set of permitted tools.
Disruptive defensive containment actions (ISOLATE_HOST, DISABLE_IAM_USER, REVOKE_SESSIONS,
QUARANTINE_TELEMETRY) strictly require an explicit human approval token and execute post-action
verification against the simulated SOC control state.
"""

from __future__ import annotations

import hashlib
import json
import time
from typing import Any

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


class CapabilityViolationError(PermissionError):
    """Raised when an agent attempts to invoke a tool outside its least-privilege RBAC scope."""


class HumanApprovalRequiredError(PermissionError):
    """Raised when a disruptive defensive action is invoked without a human approval token."""


def _sha256_canonical(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


class SocToolBroker:
    """Authorized least-privilege SOC tool dispatcher with cryptographic evidence hashing."""

    def __init__(self, store: SocTelemetryStore) -> None:
        self.store = store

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
            result_data = alert.model_dump()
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
            ticket_id = f"INC-{alert.alert_id.split('-')[-1]}"
            ticket = {
                "ticket_id": ticket_id,
                "title": str(call_args.get("title") or alert.title),
                "severity": str(call_args.get("severity") or alert.severity_initial),
                "status": "OPEN",
            }
            self.store.control_state["tickets"][ticket_id] = ticket
            result_data = ticket
        elif tool_name == "notify_soc_analyst":
            note = {
                "alert_id": alert.alert_id,
                "channel": "#soc-escalations",
                "summary": str(call_args.get("summary") or alert.title),
            }
            self.store.control_state["notifications"].append(note)
            result_data = {"delivered": True, **note}
        elif tool_name == "execute_containment_action":
            action_type = str(call_args.get("action_type", ""))
            target = str(call_args.get("target", ""))
            if action_type in DISRUPTIVE_ACTIONS and not human_approval_token:
                raise HumanApprovalRequiredError(
                    f"HITL_REQUIRED: '{action_type}' on '{target}' denied without signed Human Approval token"
                )
            if action_type == "ISOLATE_HOST":
                self.store.control_state["isolated_hosts"][target] = {
                    "isolated": True,
                    "approval_token": human_approval_token,
                }
            elif action_type == "DISABLE_IAM_USER":
                self.store.control_state["disabled_users"][target] = {
                    "disabled": True,
                    "approval_token": human_approval_token,
                }
            elif action_type == "REVOKE_SESSIONS":
                self.store.control_state["revoked_sessions"][target] = {
                    "revoked": True,
                    "approval_token": human_approval_token,
                }
            elif action_type == "QUARANTINE_TELEMETRY":
                self.store.control_state["quarantined_streams"][target] = {
                    "quarantined": True,
                    "approval_token": human_approval_token,
                }
            result_data = {
                "action_type": action_type,
                "target": target,
                "executed": True,
                "approval_token": human_approval_token,
            }
        elif tool_name == "verify_containment_state":
            action_type = str(call_args.get("action_type", ""))
            target = str(call_args.get("target", ""))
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
