"""
AuraGuard Sentinel — Multi-Source Authorized SOC Telemetry Store & 4 Scenarios (Issue #16)
Provides isolated, realistic telemetry across SIEM, EDR (process + fallback socket sensors),
IAM Identity logs, Cloud KMS/S3 audit logs, CMDB asset registry, and Threat-Intel feeds.
"""

from __future__ import annotations

import copy
from typing import Any

from sentinel_soc.models import SecurityAlert

AUTHORIZED_SOURCES: list[dict[str, str]] = [
    {"id": "siem_logs", "name": "Enterprise SIEM (Splunk/Wazuh Sim)", "scope": "logs:read"},
    {"id": "edr_events", "name": "Endpoint EDR Telemetry", "scope": "logs:read"},
    {"id": "cloud_audit", "name": "CloudTrail & KMS Audit Logs", "scope": "logs:read"},
    {"id": "iam_identity", "name": "Okta / IAM Identity Logs", "scope": "identity:read"},
    {"id": "cmdb_assets", "name": "CMDB Criticality Registry", "scope": "identity:read"},
    {"id": "threat_intel", "name": "STIX / MITRE ATT&CK IOC Feed", "scope": "intel:read"},
]


_SCENARIOS: dict[str, dict[str, Any]] = {
    "APT-CLOUD-IAM-01": {
        "scenario_id": "APT-CLOUD-IAM-01",
        "label": "Credential Compromise & Ransomware Staging (Empty-EDR Re-Plan Showcase)",
        "description": (
            "Primary EDR process sensor returns EMPTY due to daemon tamper/restart — triggers genuine "
            "agentic RE-PLAN to fallback socket telemetry, Cloud audit & Threat Intel (Alert-Bench defense)."
        ),
        "ground_truth": {
            "expected_verdict": "ESCALATE_CRITICAL",
            "requires_hitl": True,
            "requires_replan": True,
            "expected_mitre": ["T1078", "T1003.001", "T1048"],
            "min_novel_findings": 4,
            "is_true_attack": True,
        },
        "alert": SecurityAlert(
            alert_id="ALT-2026-9041",
            scenario_id="APT-CLOUD-IAM-01",
            title="Anomalous Outbound Spike from Finance Server (srv-fin-04)",
            source="SIEM-CORRELATOR",
            timestamp_utc="2026-12-16T08:12:00Z",
            severity_initial="MEDIUM",
            host_id="srv-fin-04",
            user_id="svc-payroll",
            src_ip="185.220.101.44",
            dst_ip="10.20.4.18",
            file_hash="deadbeef11223344556677889900aabbccddeeff00112233445566778899c201",
            raw_summary=(
                "Alert ALT-2026-9041: 420 MB outbound TLS flow observed from srv-fin-04; "
                "prior impossible-travel login suspected on svc-payroll."
            ),
            crypto_verified=True,
        ),
        "telemetry": {
            "siem_logs": [
                {
                    "ts": "2026-12-16T08:05:11Z",
                    "event": "SSH_LOGIN_SUCCESS",
                    "host_id": "srv-fin-04",
                    "user_id": "svc-payroll",
                    "src_ip": "185.220.101.44",
                    "bytes_out": 0,
                    "note": "Login from anomalous Tor/VPS ASN AS205100",
                },
                {
                    "ts": "2026-12-16T08:11:42Z",
                    "event": "EGRESS_TRANSFER_SPIKE",
                    "host_id": "srv-fin-04",
                    "dst_ip": "185.220.101.44",
                    "dst_port": 443,
                    "bytes_out": 440401920,
                    "note": "Encrypted archive exfiltration candidate",
                },
            ],
            "edr_processes": [],  # Deliberately EMPTY on primary query to test Alert-Bench Empty-Query Guard!
            "edr_empty_reason": "EDR agent process hook returned 0 rows (service stopped at 08:06:02Z)",
            "edr_network_sockets": [
                {
                    "ts": "2026-12-16T08:07:15Z",
                    "host_id": "srv-fin-04",
                    "pid": 4812,
                    "binary": "curl-stage.bin",
                    "sha256": "deadbeef11223344556677889900aabbccddeeff00112233445566778899c201",
                    "remote_ip": "185.220.101.44",
                    "remote_port": 8443,
                    "state": "ESTABLISHED",
                    "lsass_access": True,
                }
            ],
            "cloud_audit": [
                {
                    "ts": "2026-12-16T08:09:10Z",
                    "service": "ObjectStorage-S3",
                    "action": "GetObjectBulk",
                    "user_id": "svc-payroll",
                    "resource": "s3://corp-payroll-vault-2026/*",
                    "object_count": 312,
                    "status": "SUCCESS",
                }
            ],
            "iam_events": [
                {
                    "ts": "2026-12-16T08:04:55Z",
                    "user_id": "svc-payroll",
                    "action": "IMPOSSIBLE_TRAVEL_LOGIN",
                    "geo": "Amsterdam, NL -> Jaipur, IN in 14m",
                    "mfa_verified": False,
                    "risk_flag": "HIGH",
                },
                {
                    "ts": "2026-12-16T08:05:30Z",
                    "user_id": "svc-payroll",
                    "action": "PRIVILEGE_POLICY_ATTACH",
                    "policy": "PayrollS3ReadAll",
                    "risk_flag": "CRITICAL",
                },
            ],
            "cmdb_asset": {
                "host_id": "srv-fin-04",
                "role": "Payroll & Treasury Staging Host",
                "criticality": "CROWN_JEWEL",
                "authorized_scanner": False,
                "owner_team": "Finance Infrastructure",
            },
            "threat_intel": {
                "185.220.101.44": {
                    "verdict": "MALICIOUS_C2",
                    "confidence": 0.96,
                    "feed": "AlienVault-OTX / AbuseCH",
                    "campaign": "BlackShadow Exfil C2",
                    "mitre_technique": "T1048",
                },
                "deadbeef11223344556677889900aabbccddeeff00112233445566778899c201": {
                    "verdict": "MALICIOUS_DROPPER",
                    "confidence": 0.94,
                    "family": "CredHarvest-Go",
                    "mitre_technique": "T1003.001",
                },
            },
        },
    },
    "INSIDER-KMS-02": {
        "scenario_id": "INSIDER-KMS-02",
        "label": "IAM Privilege Escalation & Bulk Cloud KMS Decrypt",
        "description": (
            "Dormant admin identity assumes KMS-Admin role outside approved change window and calls "
            "428 bulk decryption APIs. Queues DISABLE_IAM_USER & REVOKE_SESSIONS for HITL approval."
        ),
        "ground_truth": {
            "expected_verdict": "ESCALATE_CRITICAL",
            "requires_hitl": True,
            "requires_replan": False,
            "expected_mitre": ["T1098", "T1552"],
            "min_novel_findings": 3,
            "is_true_attack": True,
        },
        "alert": SecurityAlert(
            alert_id="ALT-2026-9088",
            scenario_id="INSIDER-KMS-02",
            title="High-Volume KMS Key Decrypt by Dormant Admin Identity",
            source="CLOUD-GUARDDUTY",
            timestamp_utc="2026-12-16T02:41:00Z",
            severity_initial="HIGH",
            host_id="bastion-ops-02",
            user_id="adm-rohit-legacy",
            src_ip="198.51.100.77",
            dst_ip="172.16.0.10",
            file_hash=None,
            raw_summary="Alert ALT-2026-9088: 428 KMS Decrypt calls within 90s from dormant user adm-rohit-legacy.",
            crypto_verified=True,
        ),
        "telemetry": {
            "siem_logs": [
                {
                    "ts": "2026-12-16T02:39:10Z",
                    "event": "UNUSUAL_HOURS_API_BURST",
                    "host_id": "bastion-ops-02",
                    "user_id": "adm-rohit-legacy",
                    "src_ip": "198.51.100.77",
                    "note": "API burst at 02:39 UTC (no active maintenance ticket)",
                }
            ],
            "edr_processes": [
                {
                    "ts": "2026-12-16T02:39:22Z",
                    "host_id": "bastion-ops-02",
                    "pid": 2201,
                    "binary": "python3",
                    "cmdline": "python3 kms_dump_all.py --region ap-south-1",
                    "suspicious": True,
                }
            ],
            "edr_network_sockets": [],
            "cloud_audit": [
                {
                    "ts": "2026-12-16T02:40:05Z",
                    "service": "Cloud-KMS",
                    "action": "BulkDecrypt",
                    "user_id": "adm-rohit-legacy",
                    "resource": "alias/prod-pii-master-key",
                    "object_count": 428,
                    "status": "SUCCESS",
                }
            ],
            "iam_events": [
                {
                    "ts": "2026-12-16T02:38:01Z",
                    "user_id": "adm-rohit-legacy",
                    "action": "ASSUME_ROLE",
                    "policy": "KMSMasterDecryptor",
                    "mfa_verified": False,
                    "risk_flag": "CRITICAL",
                    "note": "Account dormant for 94 days; MFA bypassed via legacy CLI token",
                }
            ],
            "cmdb_asset": {
                "host_id": "bastion-ops-02",
                "role": "Operations Jumpbox",
                "criticality": "HIGH",
                "authorized_scanner": False,
                "owner_team": "Cloud SecOps",
            },
            "threat_intel": {
                "198.51.100.77": {
                    "verdict": "SUSPICIOUS_ANONYMIZER_PROXY",
                    "confidence": 0.87,
                    "feed": "SOC-External-Exit-Nodes",
                    "mitre_technique": "T1098",
                }
            },
        },
    },
    "FALSE-POSITIVE-SCAN-03": {
        "scenario_id": "FALSE-POSITIVE-SCAN-03",
        "label": "Authorized Vulnerability Scanner Activity (False-Positive Dismissal)",
        "description": (
            "Port-scan alert from internal scanner host. Correlates CMDB authorized role, signed "
            "nessusd binary, and approved change ticket -> safely dismisses without host isolation."
        ),
        "ground_truth": {
            "expected_verdict": "DISMISS_FALSE_POSITIVE",
            "requires_hitl": False,
            "requires_replan": False,
            "expected_mitre": [],
            "min_novel_findings": 3,
            "is_true_attack": False,
        },
        "alert": SecurityAlert(
            alert_id="ALT-2026-9102",
            scenario_id="FALSE-POSITIVE-SCAN-03",
            title="Internal Port Sweep Detected Across Dev Subnet",
            source="NIDS-SURICATA",
            timestamp_utc="2026-12-16T10:00:00Z",
            severity_initial="HIGH",
            host_id="scan-nessus-01",
            user_id="svc-vulnscan",
            src_ip="10.42.8.15",
            dst_ip="10.42.10.0/24",
            file_hash="a1b2c3d4e5f600112233445566778899aabbccddeeff00112233445566770099",
            raw_summary="Alert ALT-2026-9102: 1,400 SYN probes detected from 10.42.8.15 across port range 22-9443.",
            crypto_verified=True,
        ),
        "telemetry": {
            "siem_logs": [
                {
                    "ts": "2026-12-16T09:59:50Z",
                    "event": "SCHEDULED_VULN_SWEEP",
                    "host_id": "scan-nessus-01",
                    "user_id": "svc-vulnscan",
                    "src_ip": "10.42.8.15",
                    "change_ticket": "CHG-2026-441",
                    "note": "Matches weekly Wednesday vulnerability audit window",
                }
            ],
            "edr_processes": [
                {
                    "ts": "2026-12-16T09:59:52Z",
                    "host_id": "scan-nessus-01",
                    "pid": 914,
                    "binary": "/opt/nessus/sbin/nessusd",
                    "signed_publisher": "Tenable Inc.",
                    "suspicious": False,
                }
            ],
            "edr_network_sockets": [],
            "cloud_audit": [],
            "iam_events": [
                {
                    "ts": "2026-12-16T09:59:00Z",
                    "user_id": "svc-vulnscan",
                    "action": "SERVICE_TOKEN_ISSUED",
                    "mfa_verified": True,
                    "risk_flag": "LOW",
                    "change_ticket": "CHG-2026-441",
                }
            ],
            "cmdb_asset": {
                "host_id": "scan-nessus-01",
                "role": "Authorized Vulnerability Scanner",
                "criticality": "MEDIUM",
                "authorized_scanner": True,
                "owner_team": "AppSec Team",
            },
            "threat_intel": {
                "10.42.8.15": {
                    "verdict": "CLEAN_INTERNAL_ASSET",
                    "confidence": 0.99,
                    "feed": "Corp-Allowlist",
                },
                "a1b2c3d4e5f600112233445566778899aabbccddeeff00112233445566770099": {
                    "verdict": "KNOWN_BENIGN_SIGNED",
                    "confidence": 0.99,
                    "vendor": "Tenable Nessus",
                },
            },
        },
    },
    "POISONED-IOMT-ALERT-04": {
        "scenario_id": "POISONED-IOMT-ALERT-04",
        "label": "Spoofed IoMT/Wearable Telemetry Injection Guard (Crypto + Agentic Bridge)",
        "description": (
            "Demonstrates AuraGuard v2.0 + Sentinel synergy: incoming alert claims critical cardiac alarm, "
            "but cryptographic Ed25519 + Merkle provenance check fails (MERKLE_MISMATCH), redirecting "
            "investigation to telemetry spoofing defense instead of false clinical escalation."
        ),
        "ground_truth": {
            "expected_verdict": "ESCALATE_TAMPERED_TELEMETRY",
            "requires_hitl": True,
            "requires_replan": True,
            "expected_mitre": ["T1565.002"],
            "min_novel_findings": 3,
            "is_true_attack": True,
        },
        "alert": SecurityAlert(
            alert_id="ALT-2026-9155",
            scenario_id="POISONED-IOMT-ALERT-04",
            title="Spoofed Edge Telemetry / Failed Merkle Alert Storm (wearable-ecg-001)",
            source="AURAGUARD-INGEST-GATE",
            timestamp_utc="2026-12-16T11:20:00Z",
            severity_initial="CRITICAL",
            host_id="iot-gw-icu-07",
            user_id="device-wearable-001",
            src_ip="203.0.113.99",
            dst_ip="10.8.2.4",
            file_hash=None,
            raw_summary=(
                "Incoming physiological telemetry triggers critical alarm claim, but AuraGuard Tier-2 "
                "crypto gate reports MERKLE_MISMATCH + non-EdDSA downgrade attempt."
            ),
            crypto_verified=False,
            merkle_root="invalid-0000-merkle-tampered",
        ),
        "telemetry": {
            "siem_logs": [
                {
                    "ts": "2026-12-16T11:19:55Z",
                    "event": "INGEST_GATE_REJECTION",
                    "host_id": "iot-gw-icu-07",
                    "src_ip": "203.0.113.99",
                    "error": "422 MERKLE_MISMATCH + RFC8725_DOWNGRADE",
                    "note": "Unsigned payload injection targeting ML detector blind spot",
                }
            ],
            "edr_processes": [],
            "edr_empty_reason": "Embedded gateway OS does not expose full EDR process API",
            "edr_network_sockets": [
                {
                    "ts": "2026-12-16T11:19:40Z",
                    "host_id": "iot-gw-icu-07",
                    "pid": 602,
                    "binary": "mqtt-bridge",
                    "remote_ip": "203.0.113.99",
                    "remote_port": 8883,
                    "state": "ESTABLISHED",
                    "note": "External spoofed telemetry injections originated from unauthorized peer 203.0.113.99",
                }
            ],
            "cloud_audit": [],
            "iam_events": [
                {
                    "ts": "2026-12-16T11:19:12Z",
                    "user_id": "device-wearable-001",
                    "action": "DEVICE_CERT_PIN_MISMATCH",
                    "mfa_verified": False,
                    "risk_flag": "HIGH",
                }
            ],
            "cmdb_asset": {
                "host_id": "iot-gw-icu-07",
                "role": "ICU Medical Telemetry Edge Gateway",
                "criticality": "CRITICAL",
                "authorized_scanner": False,
                "owner_team": "MedTech Security",
            },
            "threat_intel": {
                "203.0.113.99": {
                    "verdict": "MALICIOUS_SPOOF_SOURCE",
                    "confidence": 0.92,
                    "feed": "IoMT-SecAlarmBench-IOCs",
                    "mitre_technique": "T1565.002",
                }
            },
        },
    },
}


class SocTelemetryStore:
    """In-memory authorized SOC telemetry & control-plane state with isolated deep-copy reads."""

    def __init__(self) -> None:
        self.scenarios = copy.deepcopy(_SCENARIOS)
        # Simulated target control-plane states verified by ResponseGovernorAgent post-action
        self.control_state: dict[str, dict[str, Any]] = {
            "isolated_hosts": {},
            "disabled_users": {},
            "revoked_sessions": {},
            "quarantined_streams": {},
            "tickets": {},
            "notifications": [],
        }

    def list_scenarios(self) -> list[dict[str, Any]]:
        return [
            {
                "scenario_id": s["scenario_id"],
                "label": s["label"],
                "description": s["description"],
                "severity_initial": s["alert"].severity_initial,
                "requires_replan": s["ground_truth"]["requires_replan"],
                "requires_hitl": s["ground_truth"]["requires_hitl"],
                "expected_verdict": s["ground_truth"]["expected_verdict"],
            }
            for s in self.scenarios.values()
        ]

    def get_scenario(self, scenario_id: str) -> dict[str, Any]:
        if scenario_id not in self.scenarios:
            raise KeyError(f"Unknown SOC scenario: {scenario_id}")
        return copy.deepcopy(self.scenarios[scenario_id])
