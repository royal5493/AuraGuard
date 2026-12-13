import { useMemo, useState } from 'react'
import { Activity, Eye, Grid, Lock, ZoomIn } from 'lucide-react'
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceArea,
  ReferenceDot,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { VerifiedEpochRecord } from '../types/auraguard'

interface EcgWaveformPanelProps {
  record: VerifiedEpochRecord
  focusedSampleIdx: number | null
  onOpenVaultToDecrypt?: () => void
}

interface EcgDataPoint {
  sampleIdx: number
  timeSec: number
  mv: number
}

function downsamplePreservingPeaks(
  samples: number[],
  startIdx: number,
  endIdx: number,
  attributionSet: Set<number>,
  targetPoints = 600,
): EcgDataPoint[] {
  const span = Math.max(1, endIdx - startIdx)
  if (span <= targetPoints) {
    const pts: EcgDataPoint[] = []
    for (let i = startIdx; i < endIdx; i++) {
      pts.push({
        sampleIdx: i,
        timeSec: Number((i / 360).toFixed(3)),
        mv: samples[i],
      })
    }
    return pts
  }

  const bucketSize = Math.ceil(span / targetPoints)
  const out: EcgDataPoint[] = []
  for (let bStart = startIdx; bStart < endIdx; bStart += bucketSize) {
    const bEnd = Math.min(endIdx, bStart + bucketSize)
    let minIdx = bStart
    let maxIdx = bStart
    const attrInBucket: number[] = []

    for (let i = bStart; i < bEnd; i++) {
      if (samples[i] < samples[minIdx]) minIdx = i
      if (samples[i] > samples[maxIdx]) maxIdx = i
      if (attributionSet.has(i)) attrInBucket.push(i)
    }

    const chosen = new Set<number>([minIdx, maxIdx, ...attrInBucket])
    const sorted = Array.from(chosen).sort((a, b) => a - b)
    for (const idx of sorted) {
      out.push({
        sampleIdx: idx,
        timeSec: Number((idx / 360).toFixed(3)),
        mv: samples[idx],
      })
    }
  }
  return out
}

export function EcgWaveformPanel({
  record,
  focusedSampleIdx,
  onOpenVaultToDecrypt,
}: EcgWaveformPanelProps) {
  const [paperMode, setPaperMode] = useState(false)
  const [showXai, setShowXai] = useState(true)
  const [zoomHalf, setZoomHalf] = useState<'FULL_5S' | 'FIRST_2_5S' | 'SECOND_2_5S'>('FULL_5S')
  const [gainScale, setGainScale] = useState<'10MM' | '20MM'>('10MM')

  const { packet, receipt, rmssd_ms, source_record } = record
  const samples = packet?.samples ?? []
  const attributionSet = useMemo(
    () => new Set(receipt.attribution_indices),
    [receipt.attribution_indices],
  )

  const [startIdx, endIdx] = useMemo(() => {
    if (samples.length === 0) return [0, 1800]
    if (zoomHalf === 'FIRST_2_5S') return [0, 900]
    if (zoomHalf === 'SECOND_2_5S') return [900, 1800]
    return [0, samples.length]
  }, [zoomHalf, samples.length])

  const chartData = useMemo(() => {
    if (samples.length === 0) return []
    return downsamplePreservingPeaks(samples, startIdx, endIdx, attributionSet, 640)
  }, [samples, startIdx, endIdx, attributionSet])

  const visibleAttributions = useMemo(() => {
    if (samples.length === 0) return []
    return receipt.attribution_indices
      .filter((idx) => idx >= startIdx && idx < endIdx)
      .map((idx) => ({
        idx,
        timeSec: Number((idx / 360).toFixed(3)),
        mv: samples[idx] ?? 0,
      }))
  }, [receipt.attribution_indices, startIdx, endIdx, samples])

  const yDomain: [number, number] = gainScale === '20MM' ? [-0.85, 1.15] : [-1.1, 1.5]
  const strokeColor = paperMode
    ? '#0f172a'
    : receipt.prediction === 'ARRHYTHMIA_SUSPECTED'
      ? '#f59e0b'
      : '#2dd4bf'

  if (!packet || samples.length === 0) {
    return (
      <section
        aria-label="Encrypted ECG Telemetry Record"
        className="rounded-xl border border-slate-800 bg-slate-900/75 p-6 shadow-sm"
      >
        <div className="flex flex-col items-center justify-center gap-3 py-8 text-center">
          <div className="rounded-xl bg-teal-500/15 p-3 text-teal-300">
            <Lock className="h-6 w-6" aria-hidden="true" />
          </div>
          <div>
            <h2 className="text-sm font-semibold text-slate-100">
              Raw ECG Waveform Encrypted at Rest ({record.record_id} · AES-256-GCM)
            </h2>
            <p className="mt-1 max-w-lg text-xs text-slate-400">
              This stored epoch was fetched from SQLite (<code className="font-mono">GET /api/v1/records</code>).
              Signed AI provenance and HL7 FHIR metadata are visible below, while raw waveforms stay
              encrypted until unwrapped via Patient DEK or Break-Glass emergency recovery.
            </p>
          </div>
          {onOpenVaultToDecrypt && (
            <button
              type="button"
              onClick={onOpenVaultToDecrypt}
              className="inline-flex min-h-[38px] items-center gap-1.5 rounded-lg bg-teal-600 px-4 py-2 text-xs font-semibold text-white transition hover:bg-teal-500"
            >
              <Lock className="h-3.5 w-3.5" aria-hidden="true" />
              Open Patient Vault to Unwrap Waveform
            </button>
          )}
        </div>
      </section>
    )
  }

  return (
    <section
      aria-label="Live Lead MLII ECG Telemetry Strip"
      className="rounded-xl border border-slate-800 bg-slate-900/75 p-4 shadow-sm"
    >
      {/* Clinical Strip Toolbar */}
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <Activity className="h-4 w-4 text-teal-400" aria-hidden="true" />
            <h2 className="text-sm font-semibold text-slate-100">
              Live ECG Strip — Lead {packet.channel} ({packet.sample_rate_hz} Hz)
            </h2>
            <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-xs text-slate-300">
              {source_record}
            </span>
            <span
              className={`rounded px-2 py-0.5 font-mono text-xs font-semibold ${
                receipt.prediction === 'ARRHYTHMIA_SUSPECTED'
                  ? 'bg-amber-500/20 text-amber-300'
                  : 'bg-teal-500/20 text-teal-300'
              }`}
            >
              {receipt.prediction} ({Math.round(receipt.confidence * 100)}%)
            </span>
          </div>
          <p className="mt-1 font-mono text-xs text-slate-400">
            Sweep: {zoomHalf === 'FULL_5S' ? '25 mm/s (5.0s window)' : '50 mm/s (2.5s zoom)'} ·
            Gain: {gainScale === '10MM' ? '10 mm/mV' : '20 mm/mV'} · Cal: 1 mV / 200 ms · R–R{' '}
            {packet.rr_plausibility.min_bpm}–{packet.rr_plausibility.max_bpm} BPM
          </p>
        </div>

        {/* Interactive Display Controls */}
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() =>
              setZoomHalf((prev) =>
                prev === 'FULL_5S'
                  ? 'FIRST_2_5S'
                  : prev === 'FIRST_2_5S'
                    ? 'SECOND_2_5S'
                    : 'FULL_5S',
              )
            }
            className="inline-flex min-h-[36px] items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-700"
          >
            <ZoomIn className="h-3.5 w-3.5 text-teal-400" aria-hidden="true" />
            {zoomHalf === 'FULL_5S'
              ? '25 mm/s (5s)'
              : zoomHalf === 'FIRST_2_5S'
                ? '50 mm/s (0–2.5s)'
                : '50 mm/s (2.5–5s)'}
          </button>

          <button
            type="button"
            onClick={() => setGainScale((g) => (g === '10MM' ? '20MM' : '10MM'))}
            className="inline-flex min-h-[36px] items-center rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-700"
          >
            Gain: {gainScale === '10MM' ? '10 mm/mV' : '20 mm/mV'}
          </button>

          <button
            type="button"
            aria-pressed={showXai}
            onClick={() => setShowXai((v) => !v)}
            className={`inline-flex min-h-[36px] items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition ${
              showXai
                ? 'border-teal-500/60 bg-teal-950/60 text-teal-200'
                : 'border-slate-700 bg-slate-800 text-slate-300'
            }`}
          >
            <Eye className="h-3.5 w-3.5" aria-hidden="true" />
            XAI Markers ({visibleAttributions.length})
          </button>

          <button
            type="button"
            aria-pressed={paperMode}
            onClick={() => setPaperMode((v) => !v)}
            className={`inline-flex min-h-[36px] items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition ${
              paperMode
                ? 'border-rose-400 bg-rose-50 text-rose-900'
                : 'border-slate-700 bg-slate-800 text-slate-300'
            }`}
          >
            <Grid className="h-3.5 w-3.5" aria-hidden="true" />
            {paperMode ? 'Paper Grid' : 'Dark Telemetry'}
          </button>
        </div>
      </div>

      {/* KPI Metric Strip */}
      <div className="mb-3 grid grid-cols-2 gap-2.5 sm:grid-cols-4">
        <div className="rounded-lg border border-slate-800 bg-slate-950/70 px-3 py-2">
          <div className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
            Heart Rate
          </div>
          <div className="mt-0.5 font-mono text-lg font-bold tabular-nums text-slate-100">
            {packet.edge_triage.estimated_bpm}{' '}
            <span className="text-xs font-normal text-slate-400">BPM</span>
          </div>
        </div>
        <div className="rounded-lg border border-slate-800 bg-slate-950/70 px-3 py-2">
          <div className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
            HRV (RMSSD)
          </div>
          <div className="mt-0.5 font-mono text-lg font-bold tabular-nums text-slate-100">
            {(rmssd_ms ?? 0).toFixed(1)}{' '}
            <span className="text-xs font-normal text-slate-400">ms</span>
          </div>
        </div>
        <div className="rounded-lg border border-slate-800 bg-slate-950/70 px-3 py-2">
          <div className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
            Max R–R Gap
          </div>
          <div className="mt-0.5 font-mono text-lg font-bold tabular-nums text-slate-100">
            {packet.rr_plausibility.max_rr_gap_sec.toFixed(2)}{' '}
            <span className="text-xs font-normal text-slate-400">sec</span>
          </div>
        </div>
        <div className="rounded-lg border border-slate-800 bg-slate-950/70 px-3 py-2">
          <div className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
            Cross-Tier Check
          </div>
          <div
            className={`mt-0.5 font-mono text-sm font-bold ${
              receipt.edge_consistency === 'MATCH' ? 'text-emerald-400' : 'text-amber-300'
            }`}
          >
            {receipt.edge_consistency} ({packet.edge_triage.flag})
          </div>
        </div>
      </div>

      {/* Recharts Waveform Canvas */}
      <div
        className={`relative h-[270px] w-full overflow-hidden rounded-lg border ${
          paperMode ? 'ecg-grid-paper border-rose-300' : 'ecg-grid-dark border-slate-800'
        }`}
      >
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={chartData} margin={{ top: 14, right: 16, left: -10, bottom: 8 }}>
            <CartesianGrid
              stroke={paperMode ? 'rgba(220,38,38,0.18)' : 'rgba(148,163,184,0.12)'}
              strokeDasharray="2 2"
            />
            <XAxis
              dataKey="timeSec"
              type="number"
              domain={[
                Number((startIdx / 360).toFixed(2)),
                Number((endIdx / 360).toFixed(2)),
              ]}
              tickFormatter={(v: number) => `${v.toFixed(1)}s`}
              stroke={paperMode ? '#7f1d1d' : '#64748b'}
              fontSize={11}
            />
            <YAxis
              domain={yDomain}
              tickFormatter={(v: number) => `${v.toFixed(1)}`}
              stroke={paperMode ? '#7f1d1d' : '#64748b'}
              fontSize={11}
              width={44}
            />
            <Tooltip
              contentStyle={{
                backgroundColor: '#0f172a',
                borderColor: '#334155',
                borderRadius: '0.5rem',
                fontSize: '12px',
                color: '#f8fafc',
              }}
              formatter={(value) => [`${Number(value).toFixed(3)} mV`, 'Lead MLII']}
              labelFormatter={(label) => `t = ${Number(label).toFixed(3)} s`}
            />

            {showXai &&
              visibleAttributions.map((pt) => (
                <ReferenceArea
                  key={`area-${pt.idx}`}
                  x1={Math.max(startIdx / 360, pt.timeSec - 0.14)}
                  x2={Math.min(endIdx / 360, pt.timeSec + 0.14)}
                  fill={receipt.prediction === 'ARRHYTHMIA_SUSPECTED' ? '#f59e0b' : '#14b8a6'}
                  fillOpacity={0.14}
                />
              ))}

            <Line
              type="monotone"
              dataKey="mv"
              stroke={strokeColor}
              strokeWidth={1.85}
              dot={false}
              isAnimationActive={false}
            />

            {showXai &&
              visibleAttributions.map((pt) => {
                const isFocused = focusedSampleIdx === pt.idx
                return (
                  <ReferenceDot
                    key={`dot-${pt.idx}`}
                    x={pt.timeSec}
                    y={pt.mv}
                    r={isFocused ? 7 : 4.5}
                    fill={
                      isFocused
                        ? '#f43f5e'
                        : receipt.prediction === 'ARRHYTHMIA_SUSPECTED'
                          ? '#fbbf24'
                          : '#2dd4bf'
                    }
                    stroke="#020617"
                    strokeWidth={1.5}
                    label={
                      isFocused
                        ? {
                            value: `idx ${pt.idx}`,
                            position: 'top',
                            fill: '#fda4af',
                            fontSize: 10,
                          }
                        : undefined
                    }
                  />
                )
              })}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </section>
  )
}
