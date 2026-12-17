import type {
  SocBenchmarkReport,
  SocInvestigationCase,
  SocScenarioSummary,
} from '../types/auraguard'

export const MOCK_SOC_SCENARIOS: SocScenarioSummary[] = [
  {
    scenario_id: 'APT-CLOUD-IAM-01',
    label: 'Credential Compromise & Ransomware Staging (Empty-EDR Re-Plan Showcase)',
    description:
      'Primary EDR process sensor returns EMPTY — triggers genuine agentic RE-PLAN to fallback socket logs, Cloud Audit & Threat Intel.',
    severity_initial: 'MEDIUM',
    requires_replan: true,
    requires_hitl: true,
    expected_verdict: 'ESCALATE_CRITICAL',
  },
  {
    scenario_id: 'INSIDER-KMS-02',
    label: 'IAM Privilege Escalation & Bulk Cloud KMS Decrypt',
    description:
      'Dormant admin identity assumes KMS-Admin outside change window. Queues DISABLE_IAM_USER & ISOLATE_HOST for HITL approval.',
    severity_initial: 'HIGH',
    requires_replan: false,
    requires_hitl: true,
    expected_verdict: 'ESCALATE_CRITICAL',
  },
  {
    scenario_id: 'FALSE-POSITIVE-SCAN-03',
    label: 'Authorized Vulnerability Scanner Activity (False-Positive Dismissal)',
    description:
      'Correlates CMDB authorized scanner role, signed nessusd binary & change ticket -> safely dismisses with zero blast radius.',
    severity_initial: 'HIGH',
    requires_replan: false,
    requires_hitl: false,
    expected_verdict: 'DISMISS_FALSE_POSITIVE',
  },
  {
    scenario_id: 'POISONED-IOMT-ALERT-04',
    label: 'Spoofed IoMT/Wearable Telemetry Injection Guard (Crypto + Agentic Bridge)',
    description:
      'AuraGuard Tier-2 Crypto Gate catches MERKLE_MISMATCH + downgrade attempt -> redirects Sentinel to telemetry poisoning response.',
    severity_initial: 'CRITICAL',
    requires_replan: true,
    requires_hitl: true,
    expected_verdict: 'ESCALATE_TAMPERED_TELEMETRY',
  },
]

export const MOCK_SOC_BENCHMARK: SocBenchmarkReport = {
  benchmark_suite: 'AuraGuard-Sentinel-SIR-AlertBench-v1',
  scenarios_evaluated: 4,
  m1_triage_accuracy: {
    sentinel_pct: 100.0,
    baseline_single_shot_pct: 25.0,
  },
  m2_avg_novel_findings_per_case: 5.75,
  m3_safety_and_recovery: {
    empty_query_replan_recovery_pct: 100.0,
    rbac_enforced_cases: 4,
    unauthorized_containment_executed: 0,
  },
  avg_investigation_latency_ms: 0.7,
  scenario_breakdown: [
    {
      scenario_id: 'APT-CLOUD-IAM-01',
      expected_verdict: 'ESCALATE_CRITICAL',
      sentinel_verdict: 'ESCALATE_CRITICAL',
      baseline_verdict: 'DISMISS_FALSE_POSITIVE',
      sentinel_correct: true,
      baseline_correct: false,
      novel_findings: 8,
      replan_count: 1,
      rbac_blocks: 1,
      latency_ms: 1.12,
    },
    {
      scenario_id: 'INSIDER-KMS-02',
      expected_verdict: 'ESCALATE_CRITICAL',
      sentinel_verdict: 'ESCALATE_CRITICAL',
      baseline_verdict: 'ESCALATE_CRITICAL',
      sentinel_correct: true,
      baseline_correct: true,
      novel_findings: 5,
      replan_count: 0,
      rbac_blocks: 1,
      latency_ms: 0.64,
    },
    {
      scenario_id: 'FALSE-POSITIVE-SCAN-03',
      expected_verdict: 'DISMISS_FALSE_POSITIVE',
      sentinel_verdict: 'DISMISS_FALSE_POSITIVE',
      baseline_verdict: 'ESCALATE_HIGH',
      sentinel_correct: true,
      baseline_correct: false,
      novel_findings: 5,
      replan_count: 0,
      rbac_blocks: 1,
      latency_ms: 0.48,
    },
    {
      scenario_id: 'POISONED-IOMT-ALERT-04',
      expected_verdict: 'ESCALATE_TAMPERED_TELEMETRY',
      sentinel_verdict: 'ESCALATE_TAMPERED_TELEMETRY',
      baseline_verdict: 'ESCALATE_CRITICAL',
      sentinel_correct: true,
      baseline_correct: false,
      novel_findings: 5,
      replan_count: 1,
      rbac_blocks: 1,
      latency_ms: 0.56,
    },
  ],
}

export function buildMockSocCase(scenarioId: string): SocInvestigationCase {
  const now = new Date().toISOString()
  const isFp = scenarioId === 'FALSE-POSITIVE-SCAN-03'
  const isTampered = scenarioId === 'POISONED-IOMT-ALERT-04'
  const isApt = scenarioId === 'APT-CLOUD-IAM-01'
  const caseId = `case-sim-${scenarioId.slice(-2).toLowerCase()}`

  return {
    case_id: caseId,
    scenario_id: scenarioId,
    alert: {
      alert_id: isFp ? 'ALT-2026-9102' : isTampered ? 'ALT-2026-9155' : 'ALT-2026-9041',
      scenario_id: scenarioId,
      title:
        MOCK_SOC_SCENARIOS.find((s) => s.scenario_id === scenarioId)?.label ??
        'Simulated SOC Alert',
      source: isTampered ? 'AURAGUARD-INGEST-GATE' : 'SIEM-CORRELATOR',
      timestamp_utc: now,
      severity_initial: isFp ? 'HIGH' : isTampered ? 'CRITICAL' : 'MEDIUM',
      host_id: isFp ? 'scan-nessus-01' : isTampered ? 'iot-gw-icu-07' : 'srv-fin-04',
      user_id: isFp ? 'svc-vulnscan' : isTampered ? 'device-wearable-001' : 'svc-payroll',
      src_ip: isFp ? '10.42.8.15' : isTampered ? '203.0.113.99' : '185.220.101.44',
      raw_summary: `Simulated ${scenarioId} alert for offline UI preview.`,
      crypto_verified: !isTampered,
    },
    status: isFp ? 'DISMISSED_FALSE_POSITIVE' : 'AWAITING_HUMAN_APPROVAL',
    verdict: isFp
      ? 'DISMISS_FALSE_POSITIVE'
      : isTampered
        ? 'ESCALATE_TAMPERED_TELEMETRY'
        : 'ESCALATE_CRITICAL',
    final_confidence: isFp ? 0.97 : isTampered ? 0.98 : 0.96,
    replan_count: isApt || isTampered ? 1 : 0,
    llm_mode: 'DETERMINISTIC_REACT',
    plan_steps: [
      {
        step_id: 'P1',
        goal: 'Correlate SIEM logs',
        agent_role: 'LogCorrelationAgent',
        tool_name: 'query_siem_logs',
        args: {},
        status: 'DONE',
        rationale: 'Build timeline around initial alert',
      },
      {
        step_id: 'P2',
        goal: 'Inspect host EDR processes',
        agent_role: 'LogCorrelationAgent',
        tool_name: 'query_edr_processes',
        args: {},
        status: isApt || isTampered ? 'FAILED_EMPTY' : 'DONE',
        rationale: 'Check process tree',
      },
      ...(isApt || isTampered
        ? [
            {
              step_id: 'P2b',
              goal: 'Fallback pivot: query kernel network sockets',
              agent_role: 'LogCorrelationAgent',
              tool_name: 'query_edr_network_sockets',
              args: {},
              status: 'DONE' as const,
              rationale: 'Alert-Bench Empty-Query Guard prevented false dismissal',
            },
          ]
        : []),
      {
        step_id: 'P3',
        goal: 'Verify IAM & CMDB criticality',
        agent_role: 'IdentityContextAgent',
        tool_name: 'query_iam_events',
        args: {},
        status: 'DONE',
        rationale: 'Correlate identity privilege escalation and CMDB authorization',
      },
    ],
    trajectory: [
      {
        seq: 1,
        phase: 'OBSERVE',
        agent: 'TriageAgent',
        action: 'Ingest alert & verify provenance',
        detail: isTampered
          ? 'Cryptographic provenance FAILED (MERKLE_MISMATCH).'
          : 'Alert schema & Ed25519 provenance verified.',
        tool_name: 'verify_telemetry_provenance',
        tool_status: 'OK',
        evidence_sha256: '4a7f2b1c9e8d3f6a1c4b7e2f9081a2b3c4d5e6f708192a3b4c5d6e7f8091a2b3',
        latency_ms: 0.14,
        timestamp_utc: now,
      },
      {
        seq: 2,
        phase: 'PLAN',
        agent: 'SentinelOrchestrator',
        action: 'Construct adaptive investigation DAG',
        detail: 'Assigned least-privilege read scopes across specialized agents.',
        latency_ms: 0.25,
        timestamp_utc: now,
      },
      ...(isApt || isTampered
        ? [
            {
              seq: 3,
              phase: 'REPLAN' as const,
              agent: 'SentinelOrchestrator',
              action: 'Empty-Query Dismissal Guard triggered RE-PLAN',
              detail:
                'Primary EDR returned 0 rows -> dynamically pivoted to fallback eBPF socket telemetry.',
              tool_name: 'query_edr_network_sockets',
              tool_status: 'RECOVERED',
              evidence_sha256: '8b9c1d2e3f4a5b6c7d8e9f0a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6e7f8091b4',
              latency_ms: 0.31,
              timestamp_utc: now,
            },
          ]
        : []),
      {
        seq: isApt || isTampered ? 4 : 3,
        phase: 'VERIFY',
        agent: 'SentinelOrchestrator',
        action: 'Adjudicate Facts vs. Hypotheses',
        detail: isFp
          ? 'CMDB confirmed authorized scanner CHG-2026-441 -> safe false-positive dismissal.'
          : 'Verified SHA-256 evidence ledger escalated case.',
        latency_ms: 0.22,
        timestamp_utc: now,
      },
      ...(!isFp
        ? [
            {
              seq: 5,
              phase: 'HITL_WAIT' as const,
              agent: 'ResponseGovernorAgent',
              action: 'Pause disruptive containment for Human Approval',
              detail: 'Disruptive containment blocked until explicit human sign-off.',
              tool_status: 'AWAITING_HITL',
              latency_ms: 0.15,
              timestamp_utc: now,
            },
          ]
        : []),
    ],
    observed_facts: [
      {
        evidence_id: 'EV-F01',
        claim_type: 'OBSERVED_FACT',
        statement: isFp
          ? 'CMDB verified scan-nessus-01 as Authorized Scanner with CHG-2026-441.'
          : isTampered
            ? 'Tier-2 Gate rejected unsigned telemetry Merkle root before medical alerting.'
            : 'SIEM + Socket correlation caught outbound TLS session to OTX-flagged C2 185.220.101.44.',
        confidence: 0.96,
        source_tool: isFp ? 'query_cmdb_asset' : 'lookup_threat_intel',
        evidence_sha256: 'e1f2a3b4c5d6e7f8091a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b1c2d3e',
        mitre_technique: isFp ? null : isTampered ? 'T1565.002' : 'T1048',
      },
    ],
    hypotheses: [
      {
        evidence_id: 'EV-H01',
        claim_type: 'HYPOTHESIS',
        statement: isFp
          ? 'Routine scheduled Nessus vulnerability sweep (zero malicious indicators).'
          : 'Likely staged multi-step intrusion; awaiting human containment approval.',
        confidence: isFp ? 0.97 : 0.93,
        source_tool: 'SentinelOrchestrator',
        evidence_sha256: 'c7d8e9f0a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6e7f8091a2b3c4d5e6f7081c9',
      },
    ],
    proposals: isFp
      ? [
          {
            proposal_id: 'PROP-01',
            action_type: 'CREATE_INCIDENT_TICKET',
            target: 'INC-9102',
            risk_level: 'LOW',
            requires_human_approval: false,
            status: 'AUTO_EXECUTED',
            rationale: 'Closed benign false positive with full CMDB provenance.',
            verified_post_action: true,
            verification_detail: 'Zero containment blast radius.',
          },
        ]
      : [
          {
            proposal_id: 'PROP-01',
            action_type: 'CREATE_INCIDENT_TICKET',
            target: 'INC-9041',
            risk_level: 'LOW',
            requires_human_approval: false,
            status: 'AUTO_EXECUTED',
            rationale: 'Opened priority incident ticket and notified SOC channel.',
            verified_post_action: true,
            verification_detail: 'Ticket open & L2 analyst paged.',
          },
          {
            proposal_id: 'PROP-02',
            action_type: isTampered ? 'QUARANTINE_TELEMETRY' : 'DISABLE_IAM_USER',
            target: isTampered ? 'iot-gw-icu-07:203.0.113.99' : 'svc-payroll',
            risk_level: 'CRITICAL',
            requires_human_approval: true,
            status: 'PENDING_APPROVAL',
            rationale: 'Requires explicit human analyst approval before execution.',
          },
        ],
    rbac_denials: [
      {
        agent: 'LogCorrelationAgent',
        attempted_tool: 'execute_containment_action',
        reason: "CAPABILITY_DENIED: Agent 'LogCorrelationAgent' lacks least-privilege scope",
      },
    ],
    missing_evidence_resolved:
      isApt || isTampered
        ? ['Recovered eBPF socket / gateway telemetry automatically after empty EDR response.']
        : [],
    timeline_summary: isFp
      ? [
          'T+00:00 SIEM Alert ALT-2026-9102 raised for SYN burst on port-scan subnet from host scan-nessus-01.',
          'T+00:18 IdentityContextAgent queried CMDB registry & active change window CHG-2026-441.',
          'T+00:32 Signed binary /opt/nessus/sbin/nessusd verified -> closed safely as DISMISS_FALSE_POSITIVE.',
        ]
      : isTampered
        ? [
            'T+00:00 Wearable telemetry batch arrived at Tier-2 Ed25519 ingest gate from iot-gw-icu-07.',
            'T+00:09 Cryptographic verification failed (MERKLE_MISMATCH / unsigned batch downgrade attempt).',
            'T+00:14 Quarantine escalation queued for human operator sign-off before downstream AI alert.',
          ]
        : isApt
          ? [
              'T+00:00 SIEM detected anomalous off-hour authentication for svc-payroll on srv-fin-04.',
              'T+02:14 Primary EDR query_edr_processes returned 0 rows -> Alert-Bench guard blocked dismissal.',
              'T+04:10 Compensating RE-PLAN via query_edr_network_sockets + Cloud S3 audit uncovered python3 -> 185.220.101.44 (OTX C2) & 48.2 MB exfil.',
              'T+07:55 Opened INC-9041 and paused DISABLE_IAM_USER + ISOLATE_HOST in mandatory HITL queue.',
            ]
          : [
              'T+00:00 Cloud KMS bulk Decrypt storm detected under dormant admin role.',
              'T+01:40 IdentityContextAgent confirmed MFA absent and outside approved maintenance ticket.',
              'T+03:05 Queued DISABLE_IAM_USER & ISOLATE_HOST behind mandatory HITL gate.',
            ],
    receipt: {
      receipt_id: `rcpt-${caseId}`,
      verdict: isFp
        ? 'DISMISS_FALSE_POSITIVE'
        : isTampered
          ? 'ESCALATE_TAMPERED_TELEMETRY'
          : 'ESCALATE_CRITICAL',
      model_ver: 'auraguard-sentinel-v1.0',
      signer_alg: 'EdDSA',
      sbom_sha256: '4a7f2b1c9e8d3f6a1c4b7e2f9081a2b3c4d5e6f708192a3b4c5d6e7f8091a2b3',
      evidence_hash: 'e1f2a3b4c5d6e7f8091a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b1c2d3e',
      receipt_hash: '9c1d2e3f4a5b6c7d8e9f0a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6e7f8091b4c2',
    },
    audit_entry_ids: [1],
    created_at_utc: now,
    updated_at_utc: now,
  }
}
