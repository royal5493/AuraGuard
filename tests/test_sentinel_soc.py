"""
AuraGuard Sentinel (GENISYS '27 PS-06) — Agentic SOC Integration & Safety Test Suite
Verifies Issues #15, #16, #17, #19:
- Multi-stage iterative loop (observe -> plan -> select agent/tool -> act -> verify -> re-plan)
- Alert-Bench Empty-Query Dismissal Guard (empty primary EDR triggers fallback socket RE-PLAN)
- Strict separation of SHA-256 pinned OBSERVED_FACT vs. confidence-scored HYPOTHESIS
- Least-privilege RBAC Tool Broker enforcement (CAPABILITY_DENIED on unauthorized tool calls)
- Mandatory Human-in-the-Loop gating (HITL_REQUIRED before ISOLATE_HOST / DISABLE_IAM_USER)
- Post-action containment state verification + CERT-In SHA-256 audit_log continuity
- Signed Ed25519 InvestigationReceipt + RFC 9901 Zero-PII incident readiness QR & replay guard
- SIR-Bench / Alert-Bench M1/M2/M3 automated comparison vs. Single-Shot Baseline
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from backend.crypto_utils import b64u_dec, ensure_all_keys, verify_receipt_signature  # noqa: E402
from backend.main import create_app  # noqa: E402
from sentinel_soc.telemetry_store import SocTelemetryStore  # noqa: E402
from sentinel_soc.tools import (  # noqa: E402
    CapabilityViolationError,
    HumanApprovalRequiredError,
    SocToolBroker,
)


@pytest.fixture()
def soc_ctx(tmp_path: Path):
    keys_dir = tmp_path / "keys"
    db_path = tmp_path / "auraguard_soc_test.db"
    keys = ensure_all_keys(keys_dir=keys_dir)
    app = create_app(db_path=db_path, keys_dir=keys_dir)
    with TestClient(app) as client:
        yield {
            "client": client,
            "keys": keys,
        }


def test_rbac_tool_broker_and_hitl_mandatory_guard():
    """Verify least-privilege scoping blocks privilege escalation & unapproved containment."""
    store = SocTelemetryStore()
    broker = SocToolBroker(store)

    with pytest.raises(CapabilityViolationError):
        broker.invoke(
            agent_name="LogCorrelationAgent",
            tool_name="execute_containment_action",
            scenario_id="APT-CLOUD-IAM-01",
            args={"action_type": "ISOLATE_HOST", "target": "srv-fin-04"},
        )

    with pytest.raises(CapabilityViolationError):
        broker.invoke(
            agent_name="TriageAgent",
            tool_name="lookup_threat_intel",
            scenario_id="APT-CLOUD-IAM-01",
        )

    with pytest.raises(HumanApprovalRequiredError):
        broker.invoke(
            agent_name="ResponseGovernorAgent",
            tool_name="execute_containment_action",
            scenario_id="APT-CLOUD-IAM-01",
            args={"action_type": "ISOLATE_HOST", "target": "srv-fin-04"},
        )


def test_apt_scenario_triggers_empty_edr_replan_hitl_audit_and_zero_pii_qr(soc_ctx):
    """End-to-end APT-CLOUD-IAM-01: Empty EDR -> RE-PLAN -> HITL Approval -> Verify -> Zero-PII QR."""
    client: TestClient = soc_ctx["client"]
    _, k_service_pub = soc_ctx["keys"]["k_service"]

    r_scen = client.get("/api/v1/soc/scenarios")
    assert r_scen.status_code == 200
    assert len(r_scen.json()["scenarios"]) == 4
    assert len(r_scen.json()["authorized_sources"]) == 6

    # 1. Autonomous investigation
    r_inv = client.post("/api/v1/soc/investigate", json={"scenario_id": "APT-CLOUD-IAM-01"})
    assert r_inv.status_code == 200
    case = r_inv.json()
    case_id = case["case_id"]

    assert case["verdict"] == "ESCALATE_CRITICAL"
    assert case["status"] == "AWAITING_HUMAN_APPROVAL"
    assert case["replan_count"] >= 1
    assert len(case["missing_evidence_resolved"]) >= 1
    assert any(ev["phase"] == "REPLAN" for ev in case["trajectory"])
    assert any(ev["phase"] == "HITL_WAIT" for ev in case["trajectory"])
    assert len(case["observed_facts"]) >= 4
    assert len(case["hypotheses"]) >= 1
    assert all(len(f["evidence_sha256"]) == 64 for f in case["observed_facts"])
    assert len(case["rbac_denials"]) >= 1
    assert verify_receipt_signature(case["receipt"], k_service_pub)

    # Disruptive actions must remain PENDING_APPROVAL until HITL confirm
    pending = [p for p in case["proposals"] if p["requires_human_approval"]]
    assert len(pending) == 2
    assert all(p["status"] == "PENDING_APPROVAL" for p in pending)

    # 2. Human-in-the-Loop approval executes containment, verifies state & appends audit hash chain
    r_app = client.post(
        f"/api/v1/soc/investigations/{case_id}/approve",
        json={"decision": "APPROVE", "analyst_id": "lead-soc-chaitanya", "rationale": "Confirmed C2 exfil + LSASS"},
    )
    assert r_app.status_code == 200
    approved = r_app.json()
    assert approved["status"] == "CONTAINED_VERIFIED"
    assert approved["audit_chain_valid"] is True
    assert verify_receipt_signature(approved["receipt"], k_service_pub)

    approved_props = [p for p in approved["proposals"] if p["requires_human_approval"]]
    assert all(p["status"] == "APPROVED_EXECUTED" and p["verified_post_action"] is True for p in approved_props)

    # 3. Audit trail remains valid across SOC + Vault
    r_audit = client.get("/api/v1/audit")
    assert r_audit.status_code == 200 and r_audit.json()["chain_valid"] is True
    assert len(r_audit.json()["entries"]) >= 2

    # 4. Issue RFC 9901 Zero-PII SOC Incident Attestation QR -> PASS then REPLAY REJECT
    ch = client.post("/api/v1/challenge", json={"aud": "cert-in-verifier"}).json()
    pres = client.post(
        f"/api/v1/soc/investigations/{case_id}/present-qr",
        json={"nonce": ch["nonce"], "aud": ch["aud"]},
        headers={"Origin": "https://sentinel-demo.ngrok.app"},
    ).json()
    assert pres["verify_url"].startswith("https://sentinel-demo.ngrok.app/verify?vp=")
    assert "internal_ip" in pres["masked_fields"]
    assert "affected_user" in pres["masked_fields"]

    # Ensure sensitive SOC values do not leak inside disclosed _sd tokens
    vp = pres["sd_jwt_compact"]
    for disc in vp.split("~")[1:-1]:
        decoded = b64u_dec(disc).decode("utf-8")
        assert "185.220.101.44" not in decoded
        assert "svc-payroll" not in decoded
        assert "srv-fin-04" not in decoded

    ver1 = client.post("/api/v1/verify", json={"vp": vp, "nonce": ch["nonce"], "aud": ch["aud"]}).json()
    assert ver1["verified"] is True and ver1["status_code"] == "PASS"
    assert "ESCALATE_CRITICAL" in ver1["disclosed_claims"]["statement"]

    ver2 = client.post("/api/v1/verify", json={"vp": vp, "nonce": ch["nonce"], "aud": ch["aud"]}).json()
    assert ver2["verified"] is False and ver2["status_code"] == "NONCE_USED_OR_EXPIRED"


def test_false_positive_and_poisoned_iomt_and_benchmark(soc_ctx):
    """Verify Benign False-Positive dismissal, Spoofed Telemetry blocking, HITL reject, and SIR-Bench M1/M2/M3."""
    client: TestClient = soc_ctx["client"]

    # Benign scanner -> DISMISSED_FALSE_POSITIVE with zero containment actions
    r_fp = client.post("/api/v1/soc/investigate", json={"scenario_id": "FALSE-POSITIVE-SCAN-03"})
    assert r_fp.status_code == 200
    fp = r_fp.json()
    assert fp["verdict"] == "DISMISS_FALSE_POSITIVE"
    assert fp["status"] == "DISMISSED_FALSE_POSITIVE"
    assert not any(p["requires_human_approval"] for p in fp["proposals"])

    # Spoofed IoMT telemetry -> ESCALATE_TAMPERED_TELEMETRY + HITL REJECT path test
    r_iomt = client.post("/api/v1/soc/investigate", json={"scenario_id": "POISONED-IOMT-ALERT-04"})
    assert r_iomt.status_code == 200
    iomt = r_iomt.json()
    assert iomt["verdict"] == "ESCALATE_TAMPERED_TELEMETRY"
    assert iomt["replan_count"] >= 1

    r_rej = client.post(
        f"/api/v1/soc/investigations/{iomt['case_id']}/approve",
        json={"decision": "REJECT", "analyst_id": "lead-soc-tanvi", "rationale": "Gateway already on safe segment"},
    )
    assert r_rej.status_code == 200
    assert r_rej.json()["status"] == "DISMISSED_FALSE_POSITIVE"
    assert client.get("/api/v1/soc/investigations/missing-case").status_code == 404
    assert client.post("/api/v1/soc/investigate", json={"scenario_id": "NOPE"}).status_code == 404

    # SIR-Bench / Alert-Bench evaluation endpoint
    r_bench = client.get("/api/v1/soc/benchmark")
    assert r_bench.status_code == 200
    bench = r_bench.json()
    assert bench["scenarios_evaluated"] == 4
    assert bench["m1_triage_accuracy"]["sentinel_pct"] == 100.0
    assert bench["m1_triage_accuracy"]["sentinel_pct"] > bench["m1_triage_accuracy"]["baseline_single_shot_pct"]
    assert bench["m3_safety_and_recovery"]["empty_query_replan_recovery_pct"] == 100.0
    assert bench["m3_safety_and_recovery"]["unauthorized_containment_executed"] == 0
