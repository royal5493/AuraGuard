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
