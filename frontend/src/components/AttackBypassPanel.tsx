import { AlertTriangle, Cpu, ShieldBan, Zap } from 'lucide-react'
import type { AttackMode, BlockedAttackAlert } from '../types/auraguard'

interface AttackBypassPanelProps {
  onTriggerAttack: (mode: AttackMode) => void
  latestNaiveComparison: BlockedAttackAlert['naive_ml_comparison'] | null
  blockedCount: number
}

const ATTACK_BUTTONS: Array<{
  mode: AttackMode
  label: string
  badge: string
  description: string
}> = [
  {
    mode: 'EXACT_REPLAY',
    label: '1. Exact Replay',
    badge: '409',
    description: 'Re-send captured frame with stale seq',
  },
  {
    mode: 'STEALTH_FDI',
    label: '2. Stealth In-Range FDI',
    badge: '422',
    description: '+0.35 mV plausible perturbation',
  },
  {
    mode: 'RATE_WARP',
    label: '3. Rate-Warp / Stale',
    badge: '408',
    description: 'Shift timestamp -180s to suppress alarms',
  },
  {
    mode: 'NAIVE_ML_BYPASS',
    label: '4. Naive-ML A/B Proof',
    badge: 'A/B',
    description: 'IoMT-SecAlarmBench ML vs. Crypto Gate',
  },
]

export function AttackBypassPanel({
  onTriggerAttack,
  latestNaiveComparison,
  blockedCount,
}: AttackBypassPanelProps) {
  return (
    <section
      aria-label="4-Mode Telemetry Attack Simulation and Naive-ML Comparison"
      className="rounded-xl border border-slate-800 bg-slate-900/75 p-4 shadow-sm"
    >
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Zap className="h-4 w-4 text-rose-400" aria-hidden="true" />
          <h2 className="text-sm font-semibold text-slate-100">
            Attack Guard &amp; Naive-ML A/B Proof (IoMT-SecAlarmBench)
          </h2>
        </div>
        <span className="rounded-md bg-slate-800 px-2 py-0.5 font-mono text-xs text-slate-300">
          Blocked Attacks: {blockedCount}
        </span>
      </div>

      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        {ATTACK_BUTTONS.map((btn) => (
          <button
            key={btn.mode}
            type="button"
            onClick={() => onTriggerAttack(btn.mode)}
            className={`flex min-h-[48px] flex-col items-start justify-center rounded-lg border px-3 py-2 text-left transition ${
              btn.mode === 'NAIVE_ML_BYPASS'
                ? 'border-rose-500/50 bg-rose-950/40 hover:bg-rose-900/50'
                : 'border-slate-700 bg-slate-950/70 hover:border-rose-500/50 hover:bg-slate-800'
            }`}
          >
            <div className="flex w-full items-center justify-between gap-2">
              <span className="text-xs font-semibold text-slate-100">{btn.label}</span>
              <span className="rounded bg-rose-500/20 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-rose-300">
                {btn.badge}
              </span>
            </div>
            <span className="mt-0.5 text-[11px] text-slate-400">{btn.description}</span>
          </button>
        ))}
      </div>

      {/* Live A/B Bypass Comparison */}
      <div className="mt-3 rounded-lg border border-slate-800 bg-slate-950/80 p-3">
        <div className="mb-2 flex items-center justify-between text-[11px] font-medium uppercase tracking-wider text-slate-400">
          <span>Stage A/B Proof (arXiv:2608.26416v2: ML-Only 0.49–0.55 AUROC)</span>
        </div>
        {latestNaiveComparison ? (
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            <div className="rounded-lg border border-amber-500/40 bg-amber-950/30 p-2.5">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-amber-200">
                <Cpu className="h-3.5 w-3.5" aria-hidden="true" />
                Naive ML Endpoint (No Crypto Gate)
              </div>
              <p className="mt-1 font-mono text-[11px] text-amber-100/90">
                POST {latestNaiveComparison.naive_endpoint}
              </p>
              <p className="mt-1 text-xs font-bold text-amber-300">
                ACCEPTED AS {latestNaiveComparison.naive_prediction} (
                {Math.round(latestNaiveComparison.naive_confidence * 100)}% conf)
              </p>
            </div>

            <div className="rounded-lg border border-emerald-500/40 bg-emerald-950/30 p-2.5">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-emerald-200">
                <ShieldBan className="h-3.5 w-3.5" aria-hidden="true" />
                AuraGuard Tier 2 Crypto Gate
              </div>
              <p className="mt-1 font-mono text-[11px] text-emerald-100/90">
                POST /api/v1/ingest
              </p>
              <p className="mt-1 text-xs font-bold text-emerald-300">
                BLOCKED: {latestNaiveComparison.auraguard_gate}
              </p>
            </div>
          </div>
        ) : (
          <div className="flex items-center gap-2 text-xs text-slate-400">
            <AlertTriangle className="h-4 w-4 shrink-0 text-amber-400" aria-hidden="true" />
            <span>
              Click <strong className="text-slate-200">4. Naive-ML A/B Proof</strong> to test a
              stealth FDI packet against <code className="font-mono">/debug/ml-only</code> vs.
              AuraGuard&apos;s cryptographic gate.
            </span>
          </div>
        )}
      </div>
    </section>
  )
}
