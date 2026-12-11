import type { AuditLogEntry, VerifiedEpochRecord } from '../types/auraguard'
import { generateEcgEpoch } from '../utils/ecgSimulator'

export function createInitialSeedRecords(): VerifiedEpochRecord[] {
  const now = Date.now()
  return [
    generateEcgEpoch(11, 'mitdb/100', now - 15_000),
    generateEcgEpoch(12, 'mitdb/100', now - 10_000),
    generateEcgEpoch(13, 'mitdb/119', now - 5_000),
    generateEcgEpoch(14, 'mitdb/100', now),
  ]
}

export const INITIAL_AUDIT_LOG: AuditLogEntry[] = [
  {
    id: 1,
    timestamp_utc: new Date(Date.now() - 480_000).toISOString(),
    record_id: 'rec-0011',
    actor_role: 'PATIENT',
    action: 'ROUTINE_DECRYPT',
    reason_code: 'PATIENT_SELF_VIEW',
    ttl_sec: 0,
    prev_hash: '0000000000000000000000000000000000000000000000000000000000000000',
    entry_hash: '8e7a19f4c2301b9834d22e91f103d8ab2904fa18d71c6b21a539c12b90c3e710',
  },
  {
    id: 2,
    timestamp_utc: new Date(Date.now() - 120_000).toISOString(),
    record_id: 'rec-0013',
    actor_role: 'EMERGENCY_CLINICIAN',
    action: 'BREAK_GLASS_DECRYPT',
    reason_code: 'EMERG-ED-TRIAGE',
    ttl_sec: 900,
    prev_hash: '8e7a19f4c2301b9834d22e91f103d8ab2904fa18d71c6b21a539c12b90c3e710',
    entry_hash: '4b9c210e77a14f6c8a31d81e542a9d0b1e23fc9081b76e348a2019f44d01e8a5',
  },
]
