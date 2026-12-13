import type {
  AttackMode,
  BlockedAttackAlert,
  InferenceReceipt,
  TelemetryEpochPacket,
  VerifiedEpochRecord,
} from '../types/auraguard'

const SAMPLE_RATE = 360
const EPOCH_SAMPLES = 1800

function pseudoHashHex(seed: string): string {
  // Deterministic 64-hex-char fingerprint for offline mock mode (live backend computes real SHA-256)
  let h1 = 0x811c9dc5
  let h2 = 0x9e3779b9
  let out = ''
  for (let block = 0; block < 8; block++) {
    let a = h1 ^ (block * 0x45d9f3b)
    let b = h2 ^ (block * 0x27d4eb2f)
    for (let i = 0; i < seed.length; i++) {
      const c = seed.charCodeAt(i)
      a = Math.imul(a ^ c, 0x01000193)
      b = Math.imul(b ^ (c + block), 0x85ebca6b)
    }
    h1 = a >>> 0
    h2 = b >>> 0
    out += h1.toString(16).padStart(8, '0')
  }
  return out
}

function gaussian(t: number, center: number, width: number, amp: number): number {
  const z = (t - center) / width
  return amp * Math.exp(-0.5 * z * z)
}

function synthNormalBeat(phaseSec: number): number {
  // Normal Lead MLII P-QRS-T complex in mV
  return (
    gaussian(phaseSec, 0.16, 0.028, 0.13) + // P wave
    gaussian(phaseSec, 0.255, 0.009, -0.14) + // Q dip
    gaussian(phaseSec, 0.28, 0.011, 1.12) + // R peak
    gaussian(phaseSec, 0.305, 0.01, -0.28) + // S trough
    gaussian(phaseSec, 0.48, 0.045, 0.29) // T wave
  )
}

function synthPvcBeat(phaseSec: number): number {
  // Wide bizarre premature ventricular contraction (mitdb/119 bigeminy style)
  return (
    gaussian(phaseSec, 0.14, 0.022, 0.78) +
    gaussian(phaseSec, 0.20, 0.028, -0.82) +
    gaussian(phaseSec, 0.36, 0.055, 0.38)
  )
}

export function generateEcgEpoch(
  seq: number,
  sourceRecord: 'mitdb/100' | 'mitdb/119',
  referenceTimeMs = Date.now(),
  options?: { discrepancyOverride?: boolean },
): VerifiedEpochRecord {
  const isArrhythmia = sourceRecord === 'mitdb/119'
  const bpm = isArrhythmia ? 84 + ((seq % 3) - 1) * 2 : 72 + ((seq % 3) - 1)
  const rrSec = 60 / bpm
  const samples: number[] = new Array(EPOCH_SAMPLES)
  const rPeaks: number[] = []

  // Build realistic beat schedule across 5.0 seconds
  const beatStarts: Array<{ startSec: number; isPvc: boolean }> = []
  let tCursor = 0.06
  let beatIdx = 0
  while (tCursor < 4.72) {
    const isPvc = isArrhythmia && beatIdx % 2 === 1
    beatStarts.push({ startSec: tCursor, isPvc })
    const rOffset = isPvc ? 0.14 : 0.28
    const rSample = Math.round((tCursor + rOffset) * SAMPLE_RATE)
    if (rSample >= 0 && rSample < EPOCH_SAMPLES) {
      rPeaks.push(rSample)
    }
    const step = isPvc ? rrSec * 1.28 : isArrhythmia ? rrSec * 0.72 : rrSec
    tCursor += step
    beatIdx += 1
  }

  for (let i = 0; i < EPOCH_SAMPLES; i++) {
    const t = i / SAMPLE_RATE
    // Subtle 0.25 Hz respiratory baseline wander + deterministic micro-noise
    let val = 0.025 * Math.sin(2 * Math.PI * 0.25 * t + seq * 0.7)
    val += 0.008 * Math.sin(2 * Math.PI * 17.3 * t + i * 0.13)
    for (const beat of beatStarts) {
      const local = t - beat.startSec
      if (local >= 0 && local <= 0.65) {
        val += beat.isPvc ? synthPvcBeat(local) : synthNormalBeat(local)
      }
    }
    samples[i] = Number(val.toFixed(4))
  }

  const windowEnd = new Date(referenceTimeMs)
  const windowStart = new Date(referenceTimeMs - 5000)
  const chunkHashes = [0, 1, 2, 3, 4].map((c) =>
    pseudoHashHex(`chunk-${seq}-${sourceRecord}-${c}-${samples[c * 360]}`),
  )
  const batchMerkleRoot = pseudoHashHex(`merkle-${chunkHashes.join(':')}`)
  const waveformHash = pseudoHashHex(`wave-${seq}-${sourceRecord}-${samples[0]}-${samples[1799]}`)

  const maxRrGapSec = isArrhythmia ? Number((rrSec * 1.28).toFixed(2)) : Number(rrSec.toFixed(2))
  const edgeFlag = options?.discrepancyOverride
    ? 'NORMAL'
    : isArrhythmia
      ? 'ARRHYTHMIA'
      : 'NORMAL'

  const packet: TelemetryEpochPacket = {
    device_id: 'wearable-ecg-001',
    session_id: 'sess-20261211-a1b2',
    seq,
    timestamp_utc: windowEnd.toISOString(),
    sample_rate_hz: 360,
    channel: 'MLII',
    preprocess_ver: 'dc-rm-bandpass-0.5-40hz-v1',
    rr_plausibility: {
      min_bpm: 30,
      max_bpm: 200,
      max_rr_gap_sec: maxRrGapSec,
      lead_ok: true,
    },
    window_start_utc: windowStart.toISOString(),
    window_end_utc: windowEnd.toISOString(),
    chunk_hashes: chunkHashes,
    batch_merkle_root: batchMerkleRoot,
    edge_triage: {
      flag: edgeFlag,
      estimated_bpm: bpm,
      triage_ver: 'edge-hrv-v1.0',
    },
    samples,
    signature: pseudoHashHex(`ed25519-dev-sig-${seq}-${batchMerkleRoot}`) +
      pseudoHashHex(`ed25519-dev-sig2-${seq}`),
  }

  const centralPrediction = isArrhythmia ? 'ARRHYTHMIA_SUSPECTED' : 'NO_ARRHYTHMIA'
  const attributionIndices = isArrhythmia
    ? rPeaks.filter((_, idx) => idx % 2 === 1)
    : rPeaks.slice(0, 3)

  const modelHash = '9d42f81b3e0a7c45f901b2387d1a8b6c30e19fa841c7d89f2e1650b9c43a81e2'
  const sbomSha256 = 'a17c91f0d32be84f60c453129a7b82f9d304e21a668fb940c8b4475a18b92074'
  const inferenceId = `inf-${seq.toString().padStart(4, '0')}-${sourceRecord.replace('mitdb/', '')}`
  const receiptHash = pseudoHashHex(
    `${inferenceId}:${batchMerkleRoot}:${waveformHash}:${modelHash}:${sbomSha256}:${centralPrediction}`,
  )

  const receipt: InferenceReceipt = {
    inference_id: inferenceId,
    device_id: packet.device_id,
    session_id: packet.session_id,
    seq,
    batch_merkle_root: batchMerkleRoot,
    waveform_hash: waveformHash,
    preprocess_ver: packet.preprocess_ver,
    model_hash: modelHash,
    model_ver: 'auraguard-rf-v1.0',
    sbom_sha256: sbomSha256,
    prediction: centralPrediction,
    confidence: isArrhythmia ? 0.94 : 0.97,
    edge_consistency: options?.discrepancyOverride ? 'DISCREPANCY' : 'MATCH',
    attribution_indices: attributionIndices,
    fhir_provenance_id: `prov-${inferenceId}`,
    window_start_utc: packet.window_start_utc,
    window_end_utc: packet.window_end_utc,
    timestamp_utc: packet.timestamp_utc,
    receipt_hash: receiptHash,
    service_signature:
      pseudoHashHex(`k-service-sig1-${receiptHash}`) +
      pseudoHashHex(`k-service-sig2-${receiptHash}`),
  }

  const rmssdMs = isArrhythmia ? 118.4 : 34.2
  const sampleVc =
    `eyJ0eXAiOiJkYytzZC1qd3QiLCJhbGciOiJFZERTQSJ9.` +
    `eyJpc3MiOiJhdXJhZ3VhcmQtbm9kZS0xIiwidmN0IjoiaHR0cHM6Ly9hdXJhZ3VhcmQubG9jYWwvQ2FyZGlhY0VsaWdpYmlsaXR5IiwiX3NkX2FsZyI6InNoYS0yNTYiLCJfc2QiOlsiZElGY2sxIiwiZElGY2syIiwiZElGY2szIl0sIm1vZGVsX3ZlciI6ImF1cmFndWFyZC1yZi12MS4wIiwiY25mIjp7Imp3ayI6eyJrdHkiOiJPS1AiLCJjcnYiOiJFZDI1NTE5IiwieCI6ImRlbW9fcGF0aWVudF9wdWJrZXlfZWRkc2EifX19.` +
    `${receiptHash.slice(0, 44)}~` +
    `WyJzYWx0MSIsInN0YXRlbWVudCIsIk5PX0FSUkhZVEhNSUFfREVURUNURUQiXQ~` +
    `WyJzYWx0MiIsIndpbmRvd191dGMiLCIyMDI2LTEyLTExVDE4OjIwOjAwWi0wNVoiXQ~` +
    `eyJ0eXAiOiJrYitqd3QiLCJhbGciOiJFZERTQSJ9.eyJub25jZSI6ImRlbW8iLCJhdWQiOiJ2ZXJpZmllci0xIiwiaWF0IjoxNzk3MDEzMjA1LCJzZF9oYXNoIjoiZGVtb19zZF9oYXNoIn0.${batchMerkleRoot.slice(0, 44)}`

  return {
    record_id: `rec-${seq.toString().padStart(4, '0')}`,
    source_record: sourceRecord,
    packet,
    receipt,
    rmssd_ms: rmssdMs,
    sd_jwt_vc: sampleVc,
    created_at: packet.timestamp_utc,
  }
}

export function buildSimulatedAttack(
  mode: AttackMode,
  lastSeq: number,
): BlockedAttackAlert {
  const now = new Date().toISOString()
  switch (mode) {
    case 'EXACT_REPLAY':
      return {
        id: `atk-${Date.now()}`,
        timestamp_utc: now,
        mode,
        http_status: 409,
        error_code: 'REPLAY_DETECTED',
        seq: Math.max(1, lastSeq - 1),
        detail: `Incoming packet seq=${Math.max(1, lastSeq - 1)} <= last_seq=${lastSeq}. Monotonic replay gate blocked duplicate frame before AI pipeline.`,
      }
    case 'STEALTH_FDI':
      return {
        id: `atk-${Date.now()}`,
        timestamp_utc: now,
        mode,
        http_status: 422,
        error_code: 'MERKLE_MISMATCH',
        seq: lastSeq + 1,
        detail:
          'Stealth +0.35 mV in-range R-wave perturbation injected into chunk[2]; recomputed SHA-256 leaf failed batch_merkle_root verification.',
      }
    case 'RATE_WARP':
      return {
        id: `atk-${Date.now()}`,
        timestamp_utc: now,
        mode,
        http_status: 408,
        error_code: 'STALE_TIMESTAMP',
        seq: lastSeq + 1,
        detail:
          'Timestamp skewed -180s outside 30s server freshness window (IoMT-SecAlarmBench rate-warp alarm suppression attack rejected).',
      }
    case 'NAIVE_ML_BYPASS':
      return {
        id: `atk-${Date.now()}`,
        timestamp_utc: now,
        mode,
        http_status: 422,
        error_code: 'MERKLE_MISMATCH',
        seq: lastSeq + 1,
        detail:
          'Stealth FDI packet bypassed naive ML endpoint (/api/v1/debug/ml-only) as NORMAL, while AuraGuard Tier 2 Crypto Gate deterministically rejected it.',
        naive_ml_comparison: {
          naive_endpoint: '/api/v1/debug/ml-only',
          naive_prediction: 'NO_ARRHYTHMIA',
          naive_confidence: 0.87,
          auraguard_gate: 'HTTP 422 MERKLE_MISMATCH + EdDSA Check',
          auraguard_blocked_before_ai: true,
        },
      }
  }
}
