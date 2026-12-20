"""
AuraGuard Sentinel — Pydantic Contracts for PS-06 Agentic SOC Analyst (Issue #15)
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


SeverityLevel = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
ClaimType = Literal["OBSERVED_FACT", "HYPOTHESIS"]
TrajectoryPhase = Literal[
    "OBSERVE",
    "PLAN",
    "SELECT_AGENT_TOOL",
    "ACT",
    "VERIFY",
    "REPLAN",
    "HITL_WAIT",
    "EXECUTE_APPROVED",
]
VerdictType = Literal[
    "PENDING",
    "ESCALATE_CRITICAL",
    "ESCALATE_HIGH",
    "DISMISS_FALSE_POSITIVE",
    "ESCALATE_TAMPERED_TELEMETRY",
]
CaseStatus = Literal[
    "INVESTIGATING",
    "AWAITING_HUMAN_APPROVAL",
    "CONTAINED_VERIFIED",
    "DISMISSED_FALSE_POSITIVE",
    "ESCALATED_TAMPERED",
]
ProposalRisk = Literal["LOW", "HIGH", "CRITICAL"]
ProposalStatus = Literal[
    "AUTO_EXECUTED",
    "PENDING_APPROVAL",
    "APPROVED_EXECUTED",
    "REJECTED",
]


class SecurityAlert(BaseModel):
    alert_id: str
    scenario_id: str
    title: str
    source: str
    timestamp_utc: str
    severity_initial: SeverityLevel
    host_id: str
    user_id: str
    src_ip: str
    dst_ip: str | None = None
    file_hash: str | None = None
    raw_summary: str
    crypto_verified: bool | None = None
    merkle_root: str | None = None


class PlanStep(BaseModel):
    step_id: str
    goal: str
    agent_role: str
    tool_name: str
    args: dict[str, Any] = Field(default_factory=dict)
    status: Literal[
        "PENDING",
        "RUNNING",
        "DONE",
        "FAILED_EMPTY",
        "REPLANNED",
        "BLOCKED_RBAC",
    ] = "PENDING"
    rationale: str


class TrajectoryEvent(BaseModel):
    seq: int
    phase: TrajectoryPhase
    agent: str
    action: str
    detail: str
    tool_name: str | None = None
    tool_status: str | None = None
    evidence_sha256: str | None = None
    latency_ms: float = 0.0
    timestamp_utc: str


class EvidenceItem(BaseModel):
    evidence_id: str
    claim_type: ClaimType
    statement: str
    confidence: float
    source_tool: str
    evidence_sha256: str
    mitre_tactic: str | None = None
    mitre_technique: str | None = None


class ResponseActionProposal(BaseModel):
    proposal_id: str
    action_type: Literal[
        "CREATE_INCIDENT_TICKET",
        "NOTIFY_ANALYST",
        "ISOLATE_HOST",
        "DISABLE_IAM_USER",
        "REVOKE_SESSIONS",
        "QUARANTINE_TELEMETRY",
    ]
    target: str
    risk_level: ProposalRisk
    requires_human_approval: bool
    status: ProposalStatus
    rationale: str
    verified_post_action: bool | None = None
    verification_detail: str | None = None
    approved_by: str | None = None
    approved_at_utc: str | None = None


class InvestigationCase(BaseModel):
    case_id: str
    scenario_id: str
    alert: SecurityAlert
    status: CaseStatus
    verdict: VerdictType
    final_confidence: float
    replan_count: int
    llm_mode: Literal["DETERMINISTIC_REACT", "HYBRID_GEMINI"]
    plan_steps: list[PlanStep]
    trajectory: list[TrajectoryEvent]
    observed_facts: list[EvidenceItem]
    hypotheses: list[EvidenceItem]
    proposals: list[ResponseActionProposal]
    rbac_denials: list[dict[str, Any]] = Field(default_factory=list)
    prompt_injection_flags: list[str] = Field(default_factory=list)
    missing_evidence_resolved: list[str] = Field(default_factory=list)
    timeline_summary: list[str] = Field(default_factory=list)
    tool_digests: list[str] = Field(default_factory=list)
    tool_merkle_root: str | None = None
    receipt: dict[str, Any] = Field(default_factory=dict)
    audit_entry_ids: list[int] = Field(default_factory=list)
    sd_jwt_vc: str | None = None
    verify_url: str | None = None
    created_at_utc: str
    updated_at_utc: str
