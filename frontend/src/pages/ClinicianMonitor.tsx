import { useEffect, useState } from 'react'
import { Pause, Play, RefreshCw, Sparkles } from 'lucide-react'
import { AttackBypassPanel } from '../components/AttackBypassPanel'
import { EcgWaveformPanel } from '../components/EcgWaveformPanel'
import { IntegrityBanner } from '../components/IntegrityBanner'
import { ProvenanceInspector } from '../components/ProvenanceInspector'
import type {
  AttackMode,
  BlockedAttackAlert,
  FhirBundle,
  VerifiedEpochRecord,
} from '../types/auraguard'

interface ClinicianMonitorProps {
  records: VerifiedEpochRecord[]
  selectedRecordId: string
  onSelectRecordId: (id: string) => void
  activeAlert: BlockedAttackAlert | null
  onDismissAlert: () => void
  blockedAlerts: BlockedAttackAlert[]
  onTriggerAttack: (mode: AttackMode) => void
  isStreaming: boolean
  onToggleStreaming: () => void
  demoSource: 'mitdb/100' | 'mitdb/119'
  onChangeDemoSource: (src: 'mitdb/100' | 'mitdb/119') => void
  onStepEpoch: (discrepancyTest?: boolean) => void
  liveFhirByRecord: Record<string, FhirBundle>
  onEnsureFhirLoaded: (recordId: string) => void
  onOpenVault: () => void
  connectionMode: 'DEMO_SIM' | 'LIVE_WS'
}

export function ClinicianMonitor({
  records,
  selectedRecordId,
  onSelectRecordId,
  activeAlert,
  onDismissAlert,
  blockedAlerts,
  onTriggerAttack,
  isStreaming,
  onToggleStreaming,
  demoSource,
  onChangeDemoSource,
  onStepEpoch,
  liveFhirByRecord,
  onEnsureFhirLoaded,
  onOpenVault,
  connectionMode,
}: ClinicianMonitorProps) {
  const [focusedSampleIdx, setFocusedSampleIdx] = useState<number | null>(null)

  const latestRecord = records[records.length - 1] ?? null
  const inspectedRecord =
    records.find((r) => r.record_id === selectedRecordId) ?? latestRecord

  useEffect(() => {
    if (connectionMode === 'LIVE_WS' && inspectedRecord) {
      onEnsureFhirLoaded(inspectedRecord.record_id)
    }
  }, [connectionMode, inspectedRecord, onEnsureFhirLoaded])

  const latestNaiveComparison =
    blockedAlerts.find((a) => a.naive_ml_comparison)?.naive_ml_comparison ?? null

  if (!inspectedRecord) {
    return (
      <div className="space-y-4">
        <IntegrityBanner
          latestRecord={null}
          activeAlert={activeAlert}
          onDismissAlert={onDismissAlert}
        />
        <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-6 text-center">
          <p className="text-sm font-medium text-slate-200">
            Waiting for first verified 5-second ECG epoch...
          </p>
          <p className="mt-2 font-mono text-xs text-slate-400">
            Start streamer:{' '}
            <code className="rounded bg-slate-950 px-2 py-1 text-teal-300">
              python -m edge_sim.streamer --base-url http://127.0.0.1:8000 --switch-after 2
            </code>
          </p>
        </div>
        <AttackBypassPanel
          onTriggerAttack={onTriggerAttack}
          latestNaiveComparison={latestNaiveComparison}
          blockedCount={blockedAlerts.length}
        />
      </div>
    )
  }

  return (
    <div className="space-y-4">
      {/* Stream Simulation / Live Controls Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/60 px-4 py-2.5">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="font-semibold text-slate-200">Telemetry Stream:</span>
          {connectionMode === 'DEMO_SIM' ? (
            <div className="inline-flex rounded-lg border border-slate-700 bg-slate-950 p-0.5">
              <button
                type="button"
                onClick={() => onChangeDemoSource('mitdb/100')}
                className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
                  demoSource === 'mitdb/100'
                    ? 'bg-teal-600 text-white'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                mitdb/100 (Normal)
              </button>
              <button
                type="button"
                onClick={() => onChangeDemoSource('mitdb/119')}
                className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
                  demoSource === 'mitdb/119'
                    ? 'bg-amber-600 text-white'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                mitdb/119 (Arrhythmia)
              </button>
            </div>
          ) : (
            <span className="rounded-md border border-emerald-500/40 bg-emerald-950/40 px-2.5 py-1 font-mono text-xs text-emerald-200">
              Live FastAPI Backend (:8000)
            </span>
          )}
          <span className="font-mono text-[11px] text-slate-400">
            Source: {connectionMode === 'LIVE_WS' ? 'WS /ws/dashboard' : 'Local MIT-BIH Sim'}
          </span>
        </div>

        {connectionMode === 'DEMO_SIM' && (
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={onToggleStreaming}
              className="inline-flex min-h-[36px] items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-100 transition hover:bg-slate-700"
            >
              {isStreaming ? (
                <>
                  <Pause className="h-3.5 w-3.5 text-amber-300" aria-hidden="true" />
                  Pause 5s Stream
                </>
              ) : (
                <>
                  <Play className="h-3.5 w-3.5 text-emerald-300" aria-hidden="true" />
                  Resume 5s Stream
                </>
              )}
            </button>

            <button
              type="button"
              onClick={() => onStepEpoch(false)}
              className="inline-flex min-h-[36px] items-center gap-1.5 rounded-lg border border-teal-500/40 bg-teal-950/60 px-3 py-1.5 text-xs font-medium text-teal-200 transition hover:bg-teal-900/60"
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              Emit Next Epoch
            </button>

            <button
              type="button"
              onClick={() => onStepEpoch(true)}
              className="inline-flex min-h-[36px] items-center gap-1.5 rounded-lg border border-amber-500/40 bg-amber-950/50 px-3 py-1.5 text-xs font-medium text-amber-200 transition hover:bg-amber-900/50"
            >
              <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
              Test Tier Discrepancy
            </button>
          </div>
        )}
      </div>

      {/* Integrity Banner */}
      <IntegrityBanner
        latestRecord={latestRecord}
        activeAlert={activeAlert}
        onDismissAlert={onDismissAlert}
      />

      {/* Primary Waveform Strip */}
      <EcgWaveformPanel
        record={inspectedRecord}
        focusedSampleIdx={focusedSampleIdx}
        onOpenVaultToDecrypt={onOpenVault}
      />

      {/* Two-Column Lower Grid: Left (Attack Guard + Epoch Feed), Right (Receipt & FHIR Inspector) */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <div className="space-y-4 lg:col-span-6">
          <AttackBypassPanel
            onTriggerAttack={onTriggerAttack}
            latestNaiveComparison={latestNaiveComparison}
            blockedCount={blockedAlerts.length}
          />

          {/* Verified Epoch Feed */}
          <section
            aria-label="Verified 5-Second Telemetry Epochs"
            className="rounded-xl border border-slate-800 bg-slate-900/75 p-4 shadow-sm"
          >
            <div className="mb-2.5 flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-100">
                Verified Epoch Chain ({records.length} Stored)
              </h2>
              <span className="text-[11px] text-slate-400">
                Click any epoch to inspect receipt &amp; FHIR
              </span>
            </div>

            <div className="max-h-[245px] space-y-1.5 overflow-y-auto pr-1">
              {[...records].reverse().map((rec) => {
                const selected = rec.record_id === inspectedRecord.record_id
                const isArr = rec.receipt.prediction === 'ARRHYTHMIA_SUSPECTED'
                const seqNum = rec.packet?.seq ?? rec.receipt.seq
                const bpmText = rec.packet ? `${rec.packet.edge_triage.estimated_bpm} BPM` : 'AES-GCM Encrypted'
                return (
                  <button
                    key={rec.record_id}
                    type="button"
                    onClick={() => {
                      onSelectRecordId(rec.record_id)
                      setFocusedSampleIdx(null)
                    }}
                    className={`flex w-full items-center justify-between rounded-lg border px-3 py-2 text-left text-xs transition ${
                      selected
                        ? 'border-teal-400 bg-teal-950/50'
                        : 'border-slate-800 bg-slate-950/70 hover:border-slate-700'
                    }`}
                  >
                    <div className="flex items-center gap-2.5">
                      <span className="font-mono font-bold text-slate-200">
                        #{seqNum}
                      </span>
                      <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-slate-300">
                        {rec.source_record}
                      </span>
                      <span className="font-mono text-slate-300 tabular-nums">
                        {bpmText}
                      </span>
                    </div>

                    <div className="flex items-center gap-2">
                      {rec.receipt.edge_consistency === 'DISCREPANCY' && (
                        <span className="rounded bg-amber-500/20 px-1.5 py-0.5 font-mono text-[10px] text-amber-300">
                          DISCREPANCY
                        </span>
                      )}
                      <span
                        className={`rounded px-2 py-0.5 font-mono text-[10px] font-semibold ${
                          isArr
                            ? 'bg-amber-500/20 text-amber-300'
                            : 'bg-emerald-500/20 text-emerald-300'
                        }`}
                      >
                        {isArr ? 'ARRHYTHMIA' : 'NORMAL'}
                      </span>
                    </div>
                  </button>
                )
              })}
            </div>
          </section>
        </div>

        <div className="lg:col-span-6">
          <ProvenanceInspector
            recordId={inspectedRecord.record_id}
            receipt={inspectedRecord.receipt}
            liveFhirBundle={liveFhirByRecord[inspectedRecord.record_id] ?? null}
            focusedSampleIdx={focusedSampleIdx}
            onSelectSampleIdx={(idx) =>
              setFocusedSampleIdx((prev) => (prev === idx ? null : idx))
            }
          />
        </div>
      </div>
    </div>
  )
}
