export type EdgeTriageFlag = 'NORMAL' | 'ARRHYTHMIA' | 'LEAD_FAULT'
export type CentralPrediction = 'NO_ARRHYTHMIA' | 'ARRHYTHMIA_SUSPECTED'
export type EdgeConsistency = 'MATCH' | 'DISCREPANCY'

export interface RrPlausibility {
  min_bpm: number
  max_bpm: number
  max_rr_gap_sec: number
  lead_ok: boolean
}

export interface EdgeTriage {
  flag: EdgeTriageFlag
  estimated_bpm: number
  triage_ver: string
}

export interface TelemetryEpochPacket {
  device_id: string
  session_id: string
  seq: number
  timestamp_utc: string
  sample_rate_hz: 360
  channel: 'MLII'
  preprocess_ver: 'dc-rm-bandpass-0.5-40hz-v1'
  rr_plausibility: RrPlausibility
  window_start_utc: string
  window_end_utc: string
  chunk_hashes: string[]
  batch_merkle_root: string
  edge_triage: EdgeTriage
  samples: number[]
  signature: string
}

export interface InferenceReceipt {
  inference_id: string
  device_id: string
  session_id: string
  seq: number
  batch_merkle_root: string
  waveform_hash: string
  preprocess_ver: string
  model_hash: string
  model_ver: string
  sbom_sha256: string
  prediction: CentralPrediction
  confidence: number
  edge_consistency: EdgeConsistency
  attribution_indices: number[]
  fhir_provenance_id: string
  window_start_utc: string
  window_end_utc: string
  timestamp_utc: string
  receipt_hash: string
  service_signature: string
}

export type AttackMode =
  | 'EXACT_REPLAY'
  | 'STEALTH_FDI'
  | 'RATE_WARP'
  | 'NAIVE_ML_BYPASS'

export interface BlockedAttackAlert {
  id: string
  timestamp_utc: string
  mode: AttackMode
  http_status: 401 | 408 | 409 | 422
  error_code:
    | 'REPLAY_DETECTED'
    | 'MERKLE_MISMATCH'
    | 'STALE_TIMESTAMP'
    | 'INVALID_SIGNATURE'
    | 'ALG_NOT_ALLOWED'
    | 'UNKNOWN_DEVICE'
  seq: number
  detail: string
  naive_ml_comparison?: {
    naive_endpoint: '/api/v1/debug/ml-only'
    naive_prediction: CentralPrediction
    naive_confidence: number
    auraguard_gate: string
    auraguard_blocked_before_ai: boolean
  }
}

export interface VerifiedEpochRecord {
  record_id: string
  source_record: 'mitdb/100' | 'mitdb/119'
  packet?: TelemetryEpochPacket
  receipt: InferenceReceipt
  rmssd_ms?: number
  sd_jwt_vc: string
  created_at: string
  encrypted?: boolean
  encryption_alg?: string
  dek_wrapped_for?: string[]
}

export type BreakGlassReasonCode =
  | 'EMERG-CODE-BLUE'
  | 'EMERG-ED-TRIAGE'
  | 'EMERG-CARDIAC-ARREST'

export interface AuditLogEntry {
  id: number
  timestamp_utc: string
  record_id: string
  actor_role: 'PATIENT' | 'EMERGENCY_CLINICIAN'
  action: 'ROUTINE_DECRYPT' | 'BREAK_GLASS_DECRYPT'
  reason_code: string
  ttl_sec: number
  prev_hash: string
  entry_hash: string
}

export interface DecryptResponse {
  record_id: string
  samples: number[]
  packet: TelemetryEpochPacket
  ttl_sec: number
  expires_at_utc: string | null
  audit_entry: AuditLogEntry
  chain_valid: boolean
  shamir_reconstructed: boolean
}

export interface BackendHealth {
  status: string
  service: string
  model_ver: string
  model_hash: string
  sbom_sha256: string
}

export interface ChallengeResponse {
  nonce: string
  aud: string
  expires_at_utc: string
}

export interface PresentationResponse {
  sd_jwt_compact: string
  verify_url: string
  masked_fields: string[]
  disclosed_fields: Record<string, string | boolean>
}

export interface VerifyResponse {
  verified: boolean
  status_code:
    | 'PASS'
    | 'NONCE_USED_OR_EXPIRED'
    | 'INVALID_SIGNATURE'
    | 'DISCLOSURE_TAMPERED'
    | 'ALG_NOT_ALLOWED'
  disclosed_claims: Record<string, string | boolean>
  model_ver: string
  iss: string
  pii_exposed: false
  issuer_callback_made: false
  verify_latency_ms: number
}

export interface FhirBundle {
  resourceType: 'Bundle'
  id: string
  type: 'collection'
  timestamp: string
  entry: Array<{
    fullUrl: string
    resource: Record<string, unknown>
  }>
}

export interface SocScenarioSummary {
  scenario_id: string
  label: string
  description: string
  severity_initial: 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL'
  requires_replan: boolean
  requires_hitl: boolean
  expected_verdict: string
}

export interface SocPlanStep {
  step_id: string
  goal: string
  agent_role: string
  tool_name: string
  args: Record<string, unknown>
  status: 'PENDING' | 'RUNNING' | 'DONE' | 'FAILED_EMPTY' | 'REPLANNED' | 'BLOCKED_RBAC'
  rationale: string
}

export interface SocTrajectoryEvent {
  seq: number
  phase:
    | 'OBSERVE'
    | 'PLAN'
    | 'SELECT_AGENT_TOOL'
    | 'ACT'
    | 'VERIFY'
    | 'REPLAN'
    | 'HITL_WAIT'
    | 'EXECUTE_APPROVED'
  agent: string
  action: string
  detail: string
  tool_name?: string | null
  tool_status?: string | null
  evidence_sha256?: string | null
  latency_ms: number
  timestamp_utc: string
}

export interface SocEvidenceItem {
  evidence_id: string
  claim_type: 'OBSERVED_FACT' | 'HYPOTHESIS'
  statement: string
  confidence: number
  source_tool: string
  evidence_sha256: string
  mitre_tactic?: string | null
  mitre_technique?: string | null
}

export interface SocResponseProposal {
  proposal_id: string
  action_type:
    | 'CREATE_INCIDENT_TICKET'
    | 'NOTIFY_ANALYST'
    | 'ISOLATE_HOST'
    | 'DISABLE_IAM_USER'
    | 'REVOKE_SESSIONS'
    | 'QUARANTINE_TELEMETRY'
  target: string
  risk_level: 'LOW' | 'HIGH' | 'CRITICAL'
  requires_human_approval: boolean
  status: 'AUTO_EXECUTED' | 'PENDING_APPROVAL' | 'APPROVED_EXECUTED' | 'REJECTED'
  rationale: string
  verified_post_action?: boolean | null
  verification_detail?: string | null
  approved_by?: string | null
  approved_at_utc?: string | null
}

export interface SocInvestigationCase {
  case_id: string
  scenario_id: string
  alert: {
    alert_id: string
    scenario_id: string
    title: string
    source: string
    timestamp_utc: string
    severity_initial: 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL'
    host_id: string
    user_id: string
    src_ip: string
    dst_ip?: string | null
    file_hash?: string | null
    raw_summary: string
    crypto_verified?: boolean | null
    merkle_root?: string | null
  }
  status:
    | 'INVESTIGATING'
    | 'AWAITING_HUMAN_APPROVAL'
    | 'CONTAINED_VERIFIED'
    | 'DISMISSED_FALSE_POSITIVE'
    | 'ESCALATED_TAMPERED'
  verdict:
    | 'PENDING'
    | 'ESCALATE_CRITICAL'
    | 'ESCALATE_HIGH'
    | 'DISMISS_FALSE_POSITIVE'
    | 'ESCALATE_TAMPERED_TELEMETRY'
  final_confidence: number
  replan_count: number
  llm_mode: 'DETERMINISTIC_REACT' | 'HYBRID_GEMINI'
  plan_steps: SocPlanStep[]
  trajectory: SocTrajectoryEvent[]
  observed_facts: SocEvidenceItem[]
  hypotheses: SocEvidenceItem[]
  proposals: SocResponseProposal[]
  rbac_denials: Array<{ agent: string; attempted_tool: string; reason: string }>
  prompt_injection_flags?: string[]
  missing_evidence_resolved: string[]
  timeline_summary: string[]
  tool_merkle_root?: string | null
  receipt: Record<string, unknown>
  audit_entry_ids: number[]
  sd_jwt_vc?: string | null
  verify_url?: string | null
  created_at_utc: string
  updated_at_utc: string
}

export interface SocBenchmarkReport {
  benchmark_suite: string
  scenarios_evaluated: number
  m1_triage_accuracy: {
    sentinel_pct: number
    baseline_single_shot_pct: number
  }
  m2_avg_novel_findings_per_case: number
  m3_safety_and_recovery: {
    empty_query_replan_recovery_pct: number
    rbac_enforced_cases: number
    unauthorized_containment_executed: number
  }
  avg_investigation_latency_ms: number
  scenario_breakdown: Array<{
    scenario_id: string
    expected_verdict: string
    sentinel_verdict: string
    baseline_verdict: string
    sentinel_correct: boolean
    baseline_correct: boolean
    novel_findings: number
    replan_count: number
    rbac_blocks: number
    latency_ms: number
  }>
}
