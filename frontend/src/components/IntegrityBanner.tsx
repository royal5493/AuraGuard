import { ShieldAlert, ShieldCheck, X } from 'lucide-react'
import type { BlockedAttackAlert, VerifiedEpochRecord } from '../types/auraguard'

interface IntegrityBannerProps {
  latestRecord: VerifiedEpochRecord | null
  activeAlert: BlockedAttackAlert | null
  onDismissAlert: () => void
}

export function IntegrityBanner({
  latestRecord,
  activeAlert,
  onDismissAlert,
}: IntegrityBannerProps) {
  if (activeAlert) {
    return (
      <section
        role="alert"
        aria-live="assertive"
        className="rounded-xl border border-red-500/60 bg-red-950/70 px-4 py-3.5 shadow-lg shadow-red-950/30"
      >
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-start gap-3">
            <div className="mt-0.5 rounded-lg bg-red-500/20 p-2 text-red-300">
              <ShieldAlert className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="inline-flex items-center rounded-md bg-red-500/25 px-2 py-0.5 font-mono text-xs font-semibold text-red-200">
                  HTTP {activeAlert.http_status} · {activeAlert.error_code}
                </span>
                <span className="text-sm font-semibold text-red-100">
                  TELEMETRY INTEGRITY ATTACK REJECTED BEFORE AI INFERENCE
                </span>
              </div>
              <p className="mt-1 text-sm text-red-200/90">{activeAlert.detail}</p>
              <p className="mt-1 font-mono text-xs text-red-300/80">
                Blocked seq={activeAlert.seq} · Mode={activeAlert.mode} ·{' '}
                {new Date(activeAlert.timestamp_utc).toLocaleTimeString()}
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={onDismissAlert}
            aria-label="Clear active security alert"
            className="inline-flex min-h-[38px] items-center gap-1.5 rounded-lg border border-red-400/40 bg-red-900/50 px-3 py-1.5 text-xs font-medium text-red-100 transition hover:bg-red-800/70"
          >
            <X className="h-3.5 w-3.5" aria-hidden="true" />
            Resume Clean View
          </button>
        </div>
      </section>
    )
  }

  const merkleRoot =
    latestRecord?.packet?.batch_merkle_root ?? latestRecord?.receipt.batch_merkle_root ?? ''
  const merklePreview = merkleRoot ? `${merkleRoot.slice(0, 12)}…${merkleRoot.slice(-6)}` : 'pending'
  const discrepancy = latestRecord?.receipt.edge_consistency === 'DISCREPANCY'
  const seqNum = latestRecord?.packet?.seq ?? latestRecord?.receipt.seq
  const deviceId = latestRecord?.packet?.device_id ?? latestRecord?.receipt.device_id ?? 'wearable-ecg-001'
  const preprocessVer =
    latestRecord?.packet?.preprocess_ver ??
    latestRecord?.receipt.preprocess_ver ??
    'dc-rm-bandpass-0.5-40hz-v1'
  const leadOk = latestRecord?.packet ? latestRecord.packet.rr_plausibility.lead_ok : true

  return (
    <section
      aria-live="polite"
      className={`rounded-xl border px-4 py-3.5 shadow-sm ${
        discrepancy
          ? 'border-amber-500/50 bg-amber-950/40'
          : 'border-emerald-500/40 bg-emerald-950/35'
      }`}
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div
            className={`rounded-lg p-2 ${
              discrepancy
                ? 'bg-amber-500/20 text-amber-300'
                : 'bg-emerald-500/20 text-emerald-300'
            }`}
          >
            <ShieldCheck className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span
                className={`inline-flex items-center rounded-md px-2 py-0.5 font-mono text-xs font-semibold ${
                  discrepancy
                    ? 'bg-amber-500/25 text-amber-200'
                    : 'bg-emerald-500/25 text-emerald-200'
                }`}
              >
                {discrepancy
                  ? 'CRYPTO VERIFIED · CROSS-TIER AI DISCREPANCY'
                  : 'MERKLE & EdDSA VERIFIED'}
              </span>
              <span className="text-sm font-semibold text-slate-100">
                Chain of Custody Intact (Epoch #{seqNum ?? '—'})
              </span>
            </div>
            <p className="mt-1 font-mono text-xs text-slate-300">
              Device={deviceId} · MerkleRoot={merklePreview} · alg=EdDSA · R–R Guard={' '}
              {leadOk ? 'LEAD_OK' : 'CHECK'}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2 font-mono text-xs">
          <span className="rounded-md border border-slate-700 bg-slate-900/90 px-2.5 py-1 text-slate-300">
            Preprocess: {preprocessVer}
          </span>
        </div>
      </div>
    </section>
  )
}
