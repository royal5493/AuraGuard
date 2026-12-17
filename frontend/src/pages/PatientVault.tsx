import { useEffect, useState } from 'react'
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Clock,
  KeyRound,
  Lock,
  QrCode,
  ShieldAlert,
  Unlock,
} from 'lucide-react'
import { QRCodeSVG } from 'qrcode.react'
import type {
  AuditLogEntry,
  BreakGlassReasonCode,
  ChallengeResponse,
  DecryptResponse,
  PresentationResponse,
  VerifiedEpochRecord,
} from '../types/auraguard'
import { buildMockSdJwtPresentation, withVerifyChallengeParams } from '../utils/sdJwtClient'

interface PatientVaultProps {
  records: VerifiedEpochRecord[]
  auditLog: AuditLogEntry[]
  auditChainValid: boolean
  activeChallenge: ChallengeResponse
  onBreakGlassUnlock: (
    recordId: string,
    reasonCode: BreakGlassReasonCode,
  ) => Promise<DecryptResponse | null>
  onRoutineDecrypt: (recordId: string) => Promise<DecryptResponse | null>
  onSendPresentationToVerifier: (vp: string, challengeUsed: ChallengeResponse) => void
  onInspectDecryptedInClinician: (recordId: string) => void
  onEnsureLiveChallenge: () => Promise<ChallengeResponse>
  connectionMode: 'DEMO_SIM' | 'LIVE_WS'
}

const REASON_CODES: Array<{ code: BreakGlassReasonCode; label: string }> = [
  { code: 'EMERG-CODE-BLUE', label: 'EMERG-CODE-BLUE — Unresponsive Cardiac Arrest' },
  { code: 'EMERG-ED-TRIAGE', label: 'EMERG-ED-TRIAGE — Emergency Dept Acute Arrhythmia' },
  { code: 'EMERG-CARDIAC-ARREST', label: 'EMERG-CARDIAC-ARREST — ICU Telemetry Escalation' },
]

export function PatientVault({
  records,
  auditLog,
  auditChainValid,
  activeChallenge,
  onBreakGlassUnlock,
  onRoutineDecrypt,
  onSendPresentationToVerifier,
  onInspectDecryptedInClinician,
  onEnsureLiveChallenge,
  connectionMode,
}: PatientVaultProps) {
  const [unlockedMeta, setUnlockedMeta] = useState<
    Record<string, { label: string; sampleCount: number; shamir: boolean; expiresAt: string | null }>
  >({})
  const [breakGlassTarget, setBreakGlassTarget] = useState<string | null>(null)
  const [reasonCode, setReasonCode] = useState<BreakGlassReasonCode>('EMERG-CODE-BLUE')
  const [busyRecordId, setBusyRecordId] = useState<string | null>(null)
  const [vaultError, setVaultError] = useState<string | null>(null)
  const [copiedUrl, setCopiedUrl] = useState<boolean>(false)
  const [presentationModal, setPresentationModal] = useState<{
    recordId: string
    data: PresentationResponse
    challengeUsed: ChallengeResponse
  } | null>(null)

  useEffect(() => {
    if (!presentationModal && !breakGlassTarget) return
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        if (presentationModal) setPresentationModal(null)
        else if (breakGlassTarget) setBreakGlassTarget(null)
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [presentationModal, breakGlassTarget])

  async function handleGenerateQr(rec: VerifiedEpochRecord) {
    setVaultError(null)
    setCopiedUrl(false)
    setBusyRecordId(rec.record_id)
    try {
      const challengeForQr =
        connectionMode === 'LIVE_WS' ? await onEnsureLiveChallenge() : activeChallenge

      const statement =
        rec.receipt.prediction === 'NO_ARRHYTHMIA'
          ? 'NO_ARRHYTHMIA_DETECTED'
          : 'ARRHYTHMIA_REVIEW_REQUIRED'
      const windowStr = `${rec.receipt.window_start_utc.slice(11, 19)}–${rec.receipt.window_end_utc.slice(11, 19)} UTC`

      if (connectionMode === 'LIVE_WS') {
        const resp = await fetch('/api/v1/present', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            record_id: rec.record_id,
            nonce: challengeForQr.nonce,
            aud: challengeForQr.aud,
            base_url: window.location.origin,
          }),
        })
        if (!resp.ok) {
          const err = (await resp.json().catch(() => ({}))) as { detail?: string }
          throw new Error(err.detail ?? `POST /api/v1/present failed (${resp.status})`)
        }
        const data = (await resp.json()) as PresentationResponse
        const urlWithNonce = withVerifyChallengeParams(
          data.verify_url,
          challengeForQr.nonce,
          challengeForQr.aud,
        )
        setPresentationModal({
          recordId: rec.record_id,
          data: { ...data, verify_url: urlWithNonce },
          challengeUsed: challengeForQr,
        })
        return
      }

      const data = await buildMockSdJwtPresentation(
        rec.record_id,
        statement,
        windowStr,
        rec.receipt.model_ver,
        challengeForQr.nonce,
        challengeForQr.aud,
      )
      setPresentationModal({
        recordId: rec.record_id,
        data: {
          ...data,
          verify_url: withVerifyChallengeParams(
            data.verify_url,
            challengeForQr.nonce,
            challengeForQr.aud,
          ),
        },
        challengeUsed: challengeForQr,
      })
    } catch (err) {
      setVaultError(err instanceof Error ? err.message : 'Failed to create SD-JWT QR presentation')
    } finally {
      setBusyRecordId(null)
    }
  }

  async function confirmBreakGlass() {
    if (!breakGlassTarget) return
    const targetId = breakGlassTarget
    setVaultError(null)
    setBusyRecordId(targetId)
    setBreakGlassTarget(null)
    try {
      const res = await onBreakGlassUnlock(targetId, reasonCode)
      setUnlockedMeta((prev) => ({
        ...prev,
        [targetId]: {
          label: `15m Emergency TTL (${reasonCode})`,
          sampleCount: res?.samples?.length ?? 1800,
          shamir: res?.shamir_reconstructed ?? false,
          expiresAt: res?.expires_at_utc ?? new Date(Date.now() + 900_000).toISOString(),
        },
      }))
    } catch (err) {
      setVaultError(err instanceof Error ? err.message : 'Break-Glass emergency decrypt failed')
    } finally {
      setBusyRecordId(null)
    }
  }

  async function handleRoutinePatientDecrypt(recordId: string) {
    setVaultError(null)
    setBusyRecordId(recordId)
    try {
      const res = await onRoutineDecrypt(recordId)
      setUnlockedMeta((prev) => ({
        ...prev,
        [recordId]: {
          label: 'Patient DEK Unwrapped (Routine)',
          sampleCount: res?.samples?.length ?? 1800,
          shamir: false,
          expiresAt: null,
        },
      }))
    } catch (err) {
      setVaultError(err instanceof Error ? err.message : 'Patient DEK unwrap failed')
    } finally {
      setBusyRecordId(null)
    }
  }

  return (
    <div className="space-y-4">
      {/* Vault Summary Banner */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/75 p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-slate-100">
              Patient Health Vault (AES-256-GCM Dual-Wrapped DEK)
            </h2>
            <p className="mt-1 text-xs text-slate-400">
              Mode:{' '}
              <span className="font-mono text-teal-300">
                {connectionMode === 'LIVE_WS'
                  ? 'Live FastAPI Vault (/api/v1/records, /decrypt, /present, /audit)'
                  : 'Local Simulation Preview'}
              </span>
              . Every routine or emergency unwrap appends to the patient-visible SHA-256 audit
              chain.
            </p>
          </div>
          <div className="rounded-lg border border-teal-500/40 bg-teal-950/40 px-3 py-2 text-right font-mono text-xs">
            <div className="text-teal-200">Active Verifier Nonce</div>
            <div className="text-[11px] text-teal-300">
              {activeChallenge.nonce} · aud={activeChallenge.aud}
            </div>
          </div>
        </div>
        {vaultError && (
          <div
            role="alert"
            className="mt-3 flex items-center gap-2 rounded-lg border border-red-500/50 bg-red-950/50 px-3 py-2 text-xs text-red-200"
          >
            <AlertTriangle className="h-4 w-4 shrink-0 text-red-300" aria-hidden="true" />
            <span>{vaultError}</span>
          </div>
        )}
      </section>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Encrypted Records List */}
        <section
          aria-label="Encrypted Diagnostic Records"
          className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/75 p-4 lg:col-span-7"
        >
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-100">
              Encrypted Epochs ({records.length})
            </h3>
            <span className="font-mono text-[11px] text-slate-400">
              12B GCM Nonce + AAD=record_id
            </span>
          </div>

          <div className="max-h-[460px] space-y-2.5 overflow-y-auto pr-1">
            {[...records].reverse().map((rec) => {
              const unlocked = unlockedMeta[rec.record_id]
              const isNormal = rec.receipt.prediction === 'NO_ARRHYTHMIA'
              const seqNum = rec.packet?.seq ?? rec.receipt.seq
              const isBusy = busyRecordId === rec.record_id
              return (
                <article
                  key={rec.record_id}
                  className="rounded-xl border border-slate-800 bg-slate-950/75 p-3.5"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-sm font-bold text-slate-100">
                          {rec.record_id} (Epoch #{seqNum})
                        </span>
                        <span
                          className={`rounded px-2 py-0.5 font-mono text-[11px] font-semibold ${
                            isNormal
                              ? 'bg-emerald-500/20 text-emerald-300'
                              : 'bg-amber-500/20 text-amber-300'
                          }`}
                        >
                          {rec.receipt.prediction}
                        </span>
                        {unlocked ? (
                          <span className="inline-flex items-center gap-1 rounded bg-teal-500/20 px-2 py-0.5 font-mono text-[11px] text-teal-200">
                            <Unlock className="h-3 w-3" aria-hidden="true" />
                            {unlocked.label}
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 rounded bg-slate-800 px-2 py-0.5 font-mono text-[11px] text-slate-300">
                            <Lock className="h-3 w-3" aria-hidden="true" />
                            AES-256-GCM Encrypted
                          </span>
                        )}
                        {unlocked?.shamir && (
                          <span className="rounded bg-indigo-500/20 px-2 py-0.5 font-mono text-[10px] text-indigo-200">
                            2-of-3 Shamir Reconstructed
                          </span>
                        )}
                      </div>
                      <p className="mt-1 font-mono text-[11px] text-slate-400">
                        Receipt: {rec.receipt.receipt_hash.slice(0, 18)}… · DEK wrapped for{' '}
                        <span className="text-slate-300">K_patient</span> &amp;{' '}
                        <span className="text-slate-300">K_recovery</span>
                      </p>
                      {unlocked && (
                        <p className="mt-1 font-mono text-[11px] text-teal-300">
                          Decrypted {unlocked.sampleCount} Lead MLII samples (360 Hz)
                          {unlocked.expiresAt
                            ? ` · Emergency window ends ${new Date(unlocked.expiresAt).toLocaleTimeString()}`
                            : ''}
                        </p>
                      )}
                    </div>
                  </div>

                  <div className="mt-3 flex flex-wrap gap-2">
                    <button
                      type="button"
                      disabled={isBusy}
                      onClick={() => handleGenerateQr(rec)}
                      className="inline-flex min-h-[38px] items-center gap-1.5 rounded-lg bg-teal-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-teal-500 disabled:opacity-50"
                    >
                      <QrCode className="h-3.5 w-3.5" aria-hidden="true" />
                      Generate Zero-PII SD-JWT QR
                    </button>

                    <button
                      type="button"
                      disabled={isBusy}
                      onClick={() => handleRoutinePatientDecrypt(rec.record_id)}
                      className="inline-flex min-h-[38px] items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-700 disabled:opacity-50"
                    >
                      <KeyRound className="h-3.5 w-3.5 text-teal-300" aria-hidden="true" />
                      Patient Unwrap DEK
                    </button>

                    <button
                      type="button"
                      disabled={isBusy}
                      onClick={() => setBreakGlassTarget(rec.record_id)}
                      className="inline-flex min-h-[38px] items-center gap-1.5 rounded-lg border border-amber-500/50 bg-amber-950/50 px-3 py-1.5 text-xs font-medium text-amber-200 transition hover:bg-amber-900/60 disabled:opacity-50"
                    >
                      <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
                      Break-Glass (15m TTL)
                    </button>

                    {unlocked && (
                      <button
                        type="button"
                        onClick={() => onInspectDecryptedInClinician(rec.record_id)}
                        className="inline-flex min-h-[38px] items-center gap-1.5 rounded-lg border border-teal-500/50 bg-teal-950/50 px-3 py-1.5 text-xs font-medium text-teal-200 transition hover:bg-teal-900/60"
                      >
                        <Activity className="h-3.5 w-3.5" aria-hidden="true" />
                        View ECG Strip
                      </button>
                    )}
                  </div>
                </article>
              )
            })}
          </div>
        </section>

        {/* Patient-Visible SHA-256 Hash-Chained Audit Log */}
        <section
          aria-label="Patient-Visible Break-Glass Audit Chain"
          className="rounded-xl border border-slate-800 bg-slate-900/75 p-4 lg:col-span-5"
        >
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-slate-100">
              CERT-In 180d Audit Hash Chain
            </h3>
            <span
              className={`inline-flex items-center gap-1 rounded-md px-2 py-0.5 font-mono text-xs font-semibold ${
                auditChainValid
                  ? 'bg-emerald-500/20 text-emerald-300'
                  : 'bg-red-500/20 text-red-300'
              }`}
            >
              <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
              chain_valid: {String(auditChainValid)}
            </span>
          </div>

          <div className="max-h-[460px] space-y-2.5 overflow-y-auto pr-1">
            {auditLog.length === 0 ? (
              <div className="rounded-lg border border-dashed border-slate-700 bg-slate-950/60 p-6 text-center text-xs text-slate-400">
                No decrypt events logged yet. Click{' '}
                <strong className="text-slate-200">Patient Unwrap DEK</strong> or{' '}
                <strong className="text-slate-200">Break-Glass (15m TTL)</strong> to append to
                the SHA-256 hash chain.
              </div>
            ) : (
              [...auditLog].reverse().map((entry) => (
                <div
                  key={entry.id}
                  className={`rounded-lg border p-3 text-xs ${
                    entry.action === 'BREAK_GLASS_DECRYPT'
                      ? 'border-amber-500/40 bg-amber-950/25'
                      : 'border-slate-800 bg-slate-950/75'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono font-semibold text-slate-100">
                      #{entry.id} · {entry.action}
                    </span>
                    {entry.ttl_sec > 0 && (
                      <span className="inline-flex items-center gap-1 rounded bg-amber-500/20 px-1.5 py-0.5 font-mono text-[10px] text-amber-200">
                        <Clock className="h-3 w-3" aria-hidden="true" />
                        {Math.round(entry.ttl_sec / 60)}m TTL
                      </span>
                    )}
                  </div>
                  <p className="mt-1 text-slate-300">
                    Record <code className="font-mono">{entry.record_id}</code> · Role:{' '}
                    <code className="font-mono">{entry.actor_role}</code> · Reason:{' '}
                    <code className="font-mono text-amber-300">{entry.reason_code}</code>
                  </p>
                  <p className="mt-1 truncate font-mono text-[10px] text-slate-400">
                    prev={entry.prev_hash.slice(0, 14)}… → entry={entry.entry_hash.slice(0, 14)}…
                  </p>
                </div>
              ))
            )}
          </div>
        </section>
      </div>

      {/* Break-Glass Confirmation Modal */}
      {breakGlassTarget && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="break-glass-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-xs"
        >
          <div className="w-full max-w-md rounded-2xl border border-amber-500/50 bg-slate-900 p-5 shadow-2xl">
            <h3 id="break-glass-title" className="text-base font-bold text-amber-200">
              Authorize 15-Minute Break-Glass Recovery
            </h3>
            <p className="mt-1 text-xs text-slate-300">
              Unwrapping <code className="font-mono">wrapped_dek_emergency</code> for{' '}
              <strong className="text-white">{breakGlassTarget}</strong> appends an immutable
              SHA-256 entry visible to the patient.
            </p>

            <label
              htmlFor="reason-code-select"
              className="mt-4 block text-xs font-medium text-slate-200"
            >
              Structured Clinical Triage Reason Code
            </label>
            <select
              id="reason-code-select"
              value={reasonCode}
              onChange={(e) => setReasonCode(e.target.value as BreakGlassReasonCode)}
              className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
            >
              {REASON_CODES.map((item) => (
                <option key={item.code} value={item.code}>
                  {item.label}
                </option>
              ))}
            </select>

            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setBreakGlassTarget(null)}
                className="min-h-[38px] rounded-lg border border-slate-700 bg-slate-800 px-3.5 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => void confirmBreakGlass()}
                className="min-h-[38px] rounded-lg bg-amber-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-amber-500"
              >
                Confirm &amp; Log Access
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Zero-PII SD-JWT QR Modal */}
      {presentationModal && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="sdjwt-qr-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-xs"
        >
          <div className="w-full max-w-xl overflow-hidden rounded-2xl border border-teal-500/50 bg-slate-900 p-5 shadow-2xl">
            <h3 id="sdjwt-qr-title" className="text-base font-bold text-teal-200">
              IETF RFC 9901 Zero-PII QR ({presentationModal.recordId})
            </h3>
            <p className="mt-1 text-xs text-slate-300">
              Bound to verifier challenge{' '}
              <code className="font-mono">{presentationModal.challengeUsed.nonce}</code> via Holder{' '}
              <code className="font-mono">kb+jwt</code> (DPDP data minimization).
            </p>

            <div className="mt-4 flex flex-col items-center gap-4 sm:flex-row sm:items-start">
              <div className="shrink-0 rounded-xl bg-white p-3">
                <QRCodeSVG value={presentationModal.data.verify_url} size={172} />
              </div>
              <div className="min-w-0 w-full flex-1 space-y-2 text-xs">
                <div className="rounded-lg border border-emerald-500/40 bg-emerald-950/30 p-2.5">
                  <div className="font-semibold text-emerald-200">Disclosed Claims</div>
                  <pre className="mt-1 max-w-full overflow-x-auto whitespace-pre-wrap break-all font-mono text-[11px] text-emerald-100">
                    {JSON.stringify(presentationModal.data.disclosed_fields, null, 2)}
                  </pre>
                </div>
                <div className="rounded-lg border border-slate-700 bg-slate-950 p-2.5">
                  <div className="font-semibold text-slate-200">
                    Masked in <code className="font-mono">_sd</code> (Withheld)
                  </div>
                  <p className="mt-1 break-words font-mono text-[11px] text-slate-400">
                    {presentationModal.data.masked_fields.join(', ')}
                  </p>
                </div>
              </div>
            </div>

            <div className="mt-5 flex flex-wrap justify-end gap-2">
              <button
                type="button"
                onClick={() => setPresentationModal(null)}
                className="min-h-[38px] rounded-lg border border-slate-700 bg-slate-800 px-3.5 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
              >
                Close
              </button>
              <button
                type="button"
                onClick={() => {
                  void navigator.clipboard
                    ?.writeText(presentationModal.data.verify_url)
                    .then(() => setCopiedUrl(true))
                    .catch(() => {})
                }}
                className="min-h-[38px] rounded-lg border border-teal-500/50 bg-teal-950/50 px-3.5 py-1.5 text-xs font-medium text-teal-200 hover:bg-teal-900/60"
              >
                {copiedUrl ? 'Copied Verify URL!' : 'Copy Verify URL'}
              </button>
              <button
                type="button"
                onClick={() => {
                  onSendPresentationToVerifier(
                    presentationModal.data.sd_jwt_compact,
                    presentationModal.challengeUsed,
                  )
                  setPresentationModal(null)
                }}
                className="min-h-[38px] rounded-lg bg-teal-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-teal-500"
              >
                Open in Verifier Tab
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
