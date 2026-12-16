import { useCallback, useEffect, useState } from 'react'
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  Cpu,
  Lock,
  Play,
  QrCode,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  UserCheck,
  XCircle,
} from 'lucide-react'
import { QRCodeSVG } from 'qrcode.react'
import {
  MOCK_SOC_BENCHMARK,
  MOCK_SOC_SCENARIOS,
  buildMockSocCase,
} from '../data/mockSocFixtures'
import type {
  ChallengeResponse,
  PresentationResponse,
  SocBenchmarkReport,
  SocInvestigationCase,
  SocScenarioSummary,
} from '../types/auraguard'
import { buildMockSdJwtPresentation, withVerifyChallengeParams } from '../utils/sdJwtClient'

interface SentinelSocDeskProps {
  connectionMode: 'DEMO_SIM' | 'LIVE_WS'
  activeChallenge: ChallengeResponse
  onEnsureLiveChallenge: () => Promise<ChallengeResponse>
  onSendPresentationToVerifier: (vp: string, challengeUsed: ChallengeResponse) => void
  onSyncAuditLog: () => void
}

const PHASE_BADGE: Record<string, string> = {
  OBSERVE: 'bg-sky-500/20 text-sky-200 border-sky-500/40',
  PLAN: 'bg-indigo-500/20 text-indigo-200 border-indigo-500/40',
  SELECT_AGENT_TOOL: 'bg-cyan-500/20 text-cyan-200 border-cyan-500/40',
  ACT: 'bg-teal-500/20 text-teal-200 border-teal-500/40',
  VERIFY: 'bg-emerald-500/20 text-emerald-200 border-emerald-500/40',
  REPLAN: 'bg-amber-500/20 text-amber-200 border-amber-500/50',
  HITL_WAIT: 'bg-rose-500/20 text-rose-200 border-rose-500/50',
  EXECUTE_APPROVED: 'bg-emerald-600/25 text-emerald-100 border-emerald-400/50',
}

export function SentinelSocDesk({
  connectionMode,
  activeChallenge,
  onEnsureLiveChallenge,
  onSendPresentationToVerifier,
  onSyncAuditLog,
}: SentinelSocDeskProps) {
  const [scenarios, setScenarios] = useState<SocScenarioSummary[]>(MOCK_SOC_SCENARIOS)
  const [selectedScenario, setSelectedScenario] = useState<string>('APT-CLOUD-IAM-01')
  const [activeCase, setActiveCase] = useState<SocInvestigationCase>(() =>
    buildMockSocCase('APT-CLOUD-IAM-01'),
  )
  const [benchmark, setBenchmark] = useState<SocBenchmarkReport>(MOCK_SOC_BENCHMARK)
  const [analystId, setAnalystId] = useState<string>('lead-soc-chaitanya')
  const [rationale, setRationale] = useState<string>(
    'Verified SHA-256 correlated IOCs and authorized proportionate containment.',
  )
  const [isBusy, setIsBusy] = useState<boolean>(false)
  const [socError, setSocError] = useState<string | null>(null)
  const [qrModal, setQrModal] = useState<{
    data: PresentationResponse
    challengeUsed: ChallengeResponse
  } | null>(null)

  const loadLiveSocMetadata = useCallback(async () => {
    if (connectionMode !== 'LIVE_WS') {
      setScenarios(MOCK_SOC_SCENARIOS)
      setBenchmark(MOCK_SOC_BENCHMARK)
      return
    }
    try {
      const [scenResp, benchResp, invResp] = await Promise.all([
        fetch('/api/v1/soc/scenarios'),
        fetch('/api/v1/soc/benchmark'),
        fetch('/api/v1/soc/investigations'),
      ])
      if (scenResp.ok) {
        const sJson = (await scenResp.json()) as { scenarios?: SocScenarioSummary[] }
        if (sJson.scenarios?.length) setScenarios(sJson.scenarios)
      }
      if (benchResp.ok) {
        const bJson = (await benchResp.json()) as SocBenchmarkReport
        setBenchmark(bJson)
      }
      if (invResp.ok) {
        const iJson = (await invResp.json()) as { investigations?: SocInvestigationCase[] }
        if (iJson.investigations && iJson.investigations.length > 0) {
          setActiveCase(iJson.investigations[0])
        }
      }
    } catch {
      // Keep graceful preview data if unreachable
    }
  }, [connectionMode])

  useEffect(() => {
    void loadLiveSocMetadata()
  }, [loadLiveSocMetadata])

  async function handleRunInvestigation(scenarioId: string) {
    setSocError(null)
    setSelectedScenario(scenarioId)
    setIsBusy(true)
    try {
      if (connectionMode === 'LIVE_WS') {
        const resp = await fetch('/api/v1/soc/investigate', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ scenario_id: scenarioId, test_rbac_guard: true }),
        })
        if (!resp.ok) {
          const err = (await resp.json().catch(() => ({}))) as { detail?: string }
          throw new Error(err.detail ?? `Investigation failed (${resp.status})`)
        }
        const data = (await resp.json()) as SocInvestigationCase
        setActiveCase(data)
        onSyncAuditLog()
        return
      }
      setActiveCase(buildMockSocCase(scenarioId))
    } catch (err) {
      setSocError(err instanceof Error ? err.message : 'Investigation failed')
    } finally {
      setIsBusy(false)
    }
  }

  async function handleHitlDecision(decision: 'APPROVE' | 'REJECT') {
    setSocError(null)
    setIsBusy(true)
    try {
      if (connectionMode === 'LIVE_WS') {
        const resp = await fetch(
          `/api/v1/soc/investigations/${encodeURIComponent(activeCase.case_id)}/approve`,
          {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              decision,
              analyst_id: analystId.trim() || 'lead-soc-analyst',
              rationale: rationale.trim() || 'Reviewed and decided via Sentinel HITL console',
            }),
          },
        )
        if (!resp.ok) {
          const err = (await resp.json().catch(() => ({}))) as { detail?: string }
          throw new Error(err.detail ?? `Approval failed (${resp.status})`)
        }
        const data = (await resp.json()) as SocInvestigationCase
        setActiveCase(data)
        onSyncAuditLog()
        return
      }

      const now = new Date().toISOString()
      setActiveCase((prev) => ({
        ...prev,
        status: decision === 'APPROVE' ? 'CONTAINED_VERIFIED' : 'DISMISSED_FALSE_POSITIVE',
        updated_at_utc: now,
        proposals: prev.proposals.map((p) =>
          p.requires_human_approval
            ? {
                ...p,
                status: decision === 'APPROVE' ? 'APPROVED_EXECUTED' : 'REJECTED',
                verified_post_action: decision === 'APPROVE',
                approved_by: analystId,
                approved_at_utc: now,
                verification_detail:
                  decision === 'APPROVE'
                    ? `Post-action verification confirmed ${p.action_type} on ${p.target}`
                    : `Rejected by ${analystId}`,
              }
            : p,
        ),
        trajectory: [
          ...prev.trajectory,
          {
            seq: prev.trajectory.length + 1,
            phase: 'EXECUTE_APPROVED',
            agent: 'ResponseGovernorAgent',
            action:
              decision === 'APPROVE'
                ? 'Executed & verified containment'
                : 'Human Analyst rejected containment',
            detail: `Human decision (${decision}) recorded by ${analystId}.`,
            tool_status: decision === 'APPROVE' ? 'VERIFIED_ENFORCED' : 'HUMAN_REJECTED',
            latency_ms: 0.2,
            timestamp_utc: now,
          },
        ],
      }))
    } catch (err) {
      setSocError(err instanceof Error ? err.message : 'Approval request failed')
    } finally {
      setIsBusy(false)
    }
  }

  async function handleIssueSocQr() {
    setSocError(null)
    setIsBusy(true)
    try {
      const challengeForQr =
        connectionMode === 'LIVE_WS' ? await onEnsureLiveChallenge() : activeChallenge

      if (connectionMode === 'LIVE_WS') {
        const resp = await fetch(
          `/api/v1/soc/investigations/${encodeURIComponent(activeCase.case_id)}/present-qr`,
          {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              nonce: challengeForQr.nonce,
              aud: challengeForQr.aud,
              base_url: window.location.origin,
            }),
          },
        )
        if (!resp.ok) {
          const err = (await resp.json().catch(() => ({}))) as { detail?: string }
          throw new Error(err.detail ?? `QR generation failed (${resp.status})`)
        }
        const data = (await resp.json()) as PresentationResponse
        setQrModal({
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
        return
      }

      const mock = await buildMockSdJwtPresentation(
        activeCase.case_id,
        `${activeCase.verdict} (${activeCase.status})`,
        `${activeCase.created_at_utc}..${activeCase.updated_at_utc}`,
        'auraguard-sentinel-v1.0',
        challengeForQr.nonce,
        challengeForQr.aud,
      )
      setQrModal({
        data: {
          ...mock,
          verify_url: withVerifyChallengeParams(
            mock.verify_url,
            challengeForQr.nonce,
            challengeForQr.aud,
          ),
        },
        challengeUsed: challengeForQr,
      })
    } catch (err) {
      setSocError(err instanceof Error ? err.message : 'Failed to issue SOC QR proof')
    } finally {
      setIsBusy(false)
    }
  }

  const pendingApprovals = activeCase.proposals.filter(
    (p) => p.requires_human_approval && p.status === 'PENDING_APPROVAL',
  )

  return (
    <div className="space-y-4">
      {/* Header Banner + Scenario Launcher */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/75 p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded bg-indigo-500/20 px-2 py-0.5 font-mono text-[11px] font-semibold text-indigo-200 ring-1 ring-indigo-500/40">
                GENISYS &apos;27 · PS-06 SENTINEL
              </span>
              <span className="rounded bg-teal-500/20 px-2 py-0.5 font-mono text-[11px] text-teal-200">
                Multi-Agent SOC + Cryptographic Audit
              </span>
            </div>
            <h2 className="mt-1.5 text-base font-semibold text-white">
              AuraGuard Sentinel — Autonomous SOC Investigation &amp; Governance Copilot
            </h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Executes iterative{' '}
              <code className="font-mono text-teal-300">
                observe → plan → tool → verify → re-plan
              </code>{' '}
              with Alert-Bench Empty-Query Guard, Least-Privilege RBAC, Fact/Hypothesis ledger, and
              Human-in-the-Loop containment.
            </p>
          </div>
          <div className="text-right font-mono text-xs">
            <div className="text-slate-400">Reasoning Engine</div>
            <div className="text-teal-300">{activeCase.llm_mode}</div>
          </div>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-2.5 md:grid-cols-2 lg:grid-cols-4">
          {scenarios.map((sc) => {
            const active = selectedScenario === sc.scenario_id
            return (
              <button
                key={sc.scenario_id}
                type="button"
                disabled={isBusy}
                onClick={() => void handleRunInvestigation(sc.scenario_id)}
                className={`rounded-xl border p-3 text-left transition ${
                  active
                    ? 'border-teal-500 bg-teal-950/40 ring-1 ring-teal-500/40'
                    : 'border-slate-800 bg-slate-950/70 hover:border-slate-700'
                }`}
              >
                <div className="flex items-center justify-between gap-1 font-mono text-[11px]">
                  <span className="font-bold text-teal-300">{sc.scenario_id}</span>
                  {sc.requires_replan && (
                    <span className="rounded bg-amber-500/20 px-1.5 py-0.5 text-[10px] text-amber-200">
                      RE-PLAN
                    </span>
                  )}
                </div>
                <div className="mt-1 text-xs font-semibold text-slate-100">{sc.label}</div>
                <p className="mt-1 line-clamp-2 text-[11px] text-slate-400">{sc.description}</p>
                <div className="mt-2 inline-flex items-center gap-1 font-mono text-[10px] text-emerald-300">
                  <Play className="h-3 w-3" aria-hidden="true" />
                  Run Autonomous Investigation
                </div>
              </button>
            )
          })}
        </div>

        {socError && (
          <div
            role="alert"
            className="mt-3 flex items-center gap-2 rounded-lg border border-red-500/50 bg-red-950/50 px-3 py-2 text-xs text-red-200"
          >
            <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{socError}</span>
          </div>
        )}
      </section>

      {/* Active Case Summary Strip */}
      <section className="grid grid-cols-1 gap-3 md:grid-cols-4">
        <div className="rounded-xl border border-slate-800 bg-slate-900/75 p-3.5">
          <div className="font-mono text-[11px] text-slate-400">ACTIVE CASE &amp; VERDICT</div>
          <div className="mt-1 font-mono text-sm font-bold text-white">
            {activeCase.verdict}
          </div>
          <div className="mt-1 font-mono text-xs text-teal-300">
            {activeCase.case_id} · {(activeCase.final_confidence * 100).toFixed(0)}% conf
          </div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/75 p-3.5">
          <div className="font-mono text-[11px] text-slate-400">WORKFLOW STATE</div>
          <div className="mt-1 font-mono text-sm font-bold text-amber-200">{activeCase.status}</div>
          <div className="mt-1 font-mono text-xs text-slate-300">
            Target: {activeCase.alert.host_id} ({activeCase.alert.user_id})
          </div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/75 p-3.5">
          <div className="font-mono text-[11px] text-slate-400">ADAPTIVE RE-PLANS &amp; RBAC</div>
          <div className="mt-1 font-mono text-sm font-bold text-emerald-300">
            {activeCase.replan_count} Re-Plan(s) · {activeCase.rbac_denials.length} RBAC Blocked
          </div>
          <div className="mt-1 text-xs text-slate-400">
            {activeCase.missing_evidence_resolved.length > 0
              ? 'Recovered empty telemetry via fallback'
              : 'All primary tool checks succeeded'}
          </div>
        </div>
        <div className="flex flex-col justify-between rounded-xl border border-slate-800 bg-slate-900/75 p-3.5">
          <div>
            <div className="font-mono text-[11px] text-slate-400">ZERO-PII ESCALATION QR</div>
            <div className="mt-1 text-xs text-slate-300">
              Share containment readiness via RFC 9901 SD-JWT without internal IP/PII.
            </div>
          </div>
          <button
            type="button"
            disabled={isBusy}
            onClick={() => void handleIssueSocQr()}
            className="mt-2 inline-flex min-h-[34px] items-center justify-center gap-1.5 rounded-lg bg-teal-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-teal-500 disabled:opacity-50"
          >
            <QrCode className="h-3.5 w-3.5" aria-hidden="true" />
            Issue Zero-PII Escalation QR
          </button>
        </div>
      </section>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Left: Iterative Agentic Loop Trajectory */}
        <section className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/75 p-4 lg:col-span-7">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
              <Bot className="h-4 w-4 text-teal-300" aria-hidden="true" />
              Autonomous Investigation Trajectory ({activeCase.trajectory.length} Steps)
            </h3>
            <span className="font-mono text-[11px] text-slate-400">
              Every tool call SHA-256 hashed
            </span>
          </div>

          <div className="max-h-[420px] space-y-2 overflow-y-auto pr-1">
            {activeCase.trajectory.map((step) => (
              <div
                key={step.seq}
                className="rounded-lg border border-slate-800 bg-slate-950/75 p-3 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`rounded border px-2 py-0.5 font-mono text-[10px] font-bold ${
                        PHASE_BADGE[step.phase] ?? 'bg-slate-800 text-slate-200 border-slate-700'
                      }`}
                    >
                      #{step.seq} · {step.phase}
                    </span>
                    <span className="font-mono font-semibold text-teal-200">{step.agent}</span>
                    <span className="font-medium text-slate-100">{step.action}</span>
                  </div>
                  <span className="font-mono text-[10px] text-slate-400">
                    {step.latency_ms.toFixed(2)} ms
                  </span>
                </div>
                <p className="mt-1.5 text-slate-300">{step.detail}</p>
                {(step.tool_name || step.evidence_sha256) && (
                  <p className="mt-1 font-mono text-[10px] text-slate-500">
                    {step.tool_name ? `tool=${step.tool_name} (${step.tool_status ?? 'OK'}) · ` : ''}
                    {step.evidence_sha256 ? `sha256=${step.evidence_sha256.slice(0, 16)}…` : ''}
                  </p>
                )}
              </div>
            ))}
          </div>

          {/* Least-Privilege RBAC Proof Strip */}
          {activeCase.rbac_denials.length > 0 && (
            <div className="rounded-lg border border-indigo-500/40 bg-indigo-950/25 p-3 text-xs">
              <div className="flex items-center gap-1.5 font-mono font-semibold text-indigo-200">
                <Lock className="h-3.5 w-3.5" aria-hidden="true" />
                Least-Privilege RBAC Guard Active
              </div>
              <p className="mt-1 font-mono text-[11px] text-indigo-100/80">
                {activeCase.rbac_denials[0].reason}
              </p>
            </div>
          )}
        </section>

        {/* Right: Human-in-the-Loop Containment Gate & Facts vs Hypotheses */}
        <section className="space-y-4 lg:col-span-5">
          {/* HITL Containment Governance */}
          <div className="rounded-xl border border-slate-800 bg-slate-900/75 p-4">
            <div className="flex items-center justify-between gap-2">
              <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
                <UserCheck className="h-4 w-4 text-amber-300" aria-hidden="true" />
                Human-in-the-Loop Response Gate
              </h3>
              <span className="font-mono text-[11px] text-slate-400">
                {pendingApprovals.length} Pending
              </span>
            </div>

            <div className="mt-3 space-y-2">
              {activeCase.proposals.map((prop) => (
                <div
                  key={prop.proposal_id}
                  className={`rounded-lg border p-2.5 text-xs ${
                    prop.status === 'PENDING_APPROVAL'
                      ? 'border-amber-500/50 bg-amber-950/25'
                      : prop.status === 'APPROVED_EXECUTED' || prop.status === 'AUTO_EXECUTED'
                        ? 'border-emerald-500/40 bg-emerald-950/25'
                        : 'border-red-500/40 bg-red-950/25'
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-1 font-mono">
                    <span className="font-bold text-white">
                      {prop.action_type} ({prop.target})
                    </span>
                    <span className="rounded bg-slate-950 px-1.5 py-0.5 text-[10px] text-slate-200">
                      {prop.risk_level} · {prop.status}
                    </span>
                  </div>
                  <p className="mt-1 text-slate-300">{prop.rationale}</p>
                  {prop.verification_detail && (
                    <p className="mt-1 flex items-center gap-1 font-mono text-[10px] text-emerald-300">
                      <CheckCircle2 className="h-3 w-3 shrink-0" aria-hidden="true" />
                      {prop.verification_detail}
                    </p>
                  )}
                </div>
              ))}
            </div>

            {pendingApprovals.length > 0 && (
              <div className="mt-3 space-y-2 rounded-lg border border-amber-500/40 bg-slate-950/80 p-3">
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  <input
                    aria-label="SOC Analyst ID"
                    value={analystId}
                    onChange={(e) => setAnalystId(e.target.value)}
                    placeholder="Analyst ID"
                    className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 font-mono text-xs text-slate-100"
                  />
                  <input
                    aria-label="Approval Rationale"
                    value={rationale}
                    onChange={(e) => setRationale(e.target.value)}
                    placeholder="Approval rationale"
                    className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-100"
                  />
                </div>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    disabled={isBusy}
                    onClick={() => void handleHitlDecision('APPROVE')}
                    className="inline-flex min-h-[36px] flex-1 items-center justify-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
                  >
                    <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                    Approve &amp; Verify Containment
                  </button>
                  <button
                    type="button"
                    disabled={isBusy}
                    onClick={() => void handleHitlDecision('REJECT')}
                    className="inline-flex min-h-[36px] items-center justify-center gap-1.5 rounded-lg border border-rose-500/50 bg-rose-950/50 px-3 py-1.5 text-xs font-medium text-rose-200 hover:bg-rose-900/60 disabled:opacity-50"
                  >
                    <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                    Reject
                  </button>
                </div>
              </div>
            )}
          </div>

          {/* Evidence Ledger: Facts vs Hypotheses */}
          <div className="rounded-xl border border-slate-800 bg-slate-900/75 p-4">
            <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
              <Sparkles className="h-4 w-4 text-emerald-300" aria-hidden="true" />
              Evidence Ledger: Observed Facts vs. Hypotheses
            </h3>
            <div className="mt-2.5 max-h-[240px] space-y-2 overflow-y-auto pr-1 text-xs">
              {activeCase.observed_facts.map((item) => (
                <div
                  key={item.evidence_id}
                  className="rounded-lg border border-emerald-500/30 bg-emerald-950/20 p-2.5"
                >
                  <div className="flex items-center justify-between font-mono text-[10px]">
                    <span className="font-bold text-emerald-300">
                      {item.evidence_id} · OBSERVED_FACT ({(item.confidence * 100).toFixed(0)}%)
                    </span>
                    <span className="text-slate-400">
                      {item.mitre_technique ?? item.source_tool}
                    </span>
                  </div>
                  <p className="mt-1 text-slate-200">{item.statement}</p>
                </div>
              ))}
              {activeCase.hypotheses.map((item) => (
                <div
                  key={item.evidence_id}
                  className="rounded-lg border border-amber-500/30 bg-amber-950/20 p-2.5"
                >
                  <div className="flex items-center justify-between font-mono text-[10px]">
                    <span className="font-bold text-amber-300">
                      {item.evidence_id} · HYPOTHESIS ({(item.confidence * 100).toFixed(0)}%)
                    </span>
                    <span className="text-slate-400">{item.source_tool}</span>
                  </div>
                  <p className="mt-1 text-slate-200">{item.statement}</p>
                </div>
              ))}
            </div>
          </div>
        </section>
      </div>

      {/* Live SIR-Bench / Alert-Bench Evaluation Panel */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/75 p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
              <Cpu className="h-4 w-4 text-teal-300" aria-hidden="true" />
              SIR-Bench &amp; Alert-Bench Controlled Scenario Benchmark ({benchmark.benchmark_suite})
            </h3>
            <p className="mt-0.5 text-xs text-slate-400">
              Compares Multi-Agent AuraGuard Sentinel against single-shot baseline across empty-EDR
              recovery, false-positive suppression, and tampered-telemetry defense.
            </p>
          </div>
          <button
            type="button"
            onClick={() => void loadLiveSocMetadata()}
            className="inline-flex min-h-[34px] items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1 text-xs font-medium text-slate-200 hover:bg-slate-700"
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            Re-Run Benchmark
          </button>
        </div>

        <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-4 font-mono text-xs">
          <div className="rounded-lg border border-emerald-500/30 bg-emerald-950/25 p-3">
            <div className="text-slate-400">M1 TRIAGE ACCURACY</div>
            <div className="mt-1 text-lg font-bold text-emerald-300">
              {benchmark.m1_triage_accuracy.sentinel_pct}%
            </div>
            <div className="text-[11px] text-slate-300">
              vs {benchmark.m1_triage_accuracy.baseline_single_shot_pct}% Naive Baseline
            </div>
          </div>
          <div className="rounded-lg border border-teal-500/30 bg-teal-950/25 p-3">
            <div className="text-slate-400">M2 NOVEL FINDINGS / CASE</div>
            <div className="mt-1 text-lg font-bold text-teal-300">
              {benchmark.m2_avg_novel_findings_per_case}
            </div>
            <div className="text-[11px] text-slate-300">SHA-256 tool-pinned facts</div>
          </div>
          <div className="rounded-lg border border-amber-500/30 bg-amber-950/25 p-3">
            <div className="text-slate-400">M3 RE-PLAN RECOVERY</div>
            <div className="mt-1 text-lg font-bold text-amber-300">
              {benchmark.m3_safety_and_recovery.empty_query_replan_recovery_pct}%
            </div>
            <div className="text-[11px] text-slate-300">
              {benchmark.m3_safety_and_recovery.unauthorized_containment_executed} unauthorized actions
            </div>
          </div>
          <div className="rounded-lg border border-slate-700 bg-slate-950/80 p-3">
            <div className="text-slate-400">AVG LATENCY</div>
            <div className="mt-1 text-lg font-bold text-white">
              {benchmark.avg_investigation_latency_ms} ms
            </div>
            <div className="text-[11px] text-slate-300">
              {benchmark.scenarios_evaluated} scenarios evaluated
            </div>
          </div>
        </div>
      </section>

      {/* Zero-PII SOC Incident Escalation QR Modal */}
      {qrModal && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="soc-qr-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-xs"
        >
          <div className="w-full max-w-xl overflow-hidden rounded-2xl border border-teal-500/50 bg-slate-900 p-5 shadow-2xl">
            <h3 id="soc-qr-title" className="flex items-center gap-2 text-base font-bold text-teal-200">
              <ShieldAlert className="h-5 w-5" aria-hidden="true" />
              CERT-In Zero-PII SOC Attestation QR ({activeCase.case_id})
            </h3>
            <p className="mt-1 text-xs text-slate-300">
              RFC 9901 <code className="font-mono">dc+sd-jwt</code> proof verifies SOC containment{' '}
              while masking internal IPs, hostnames, and analyst/user PII.
            </p>
            <div className="mt-4 flex flex-col items-center gap-4 sm:flex-row sm:items-start">
              <div className="shrink-0 rounded-xl bg-white p-3">
                <QRCodeSVG value={qrModal.data.verify_url} size={172} />
              </div>
              <div className="min-w-0 flex-1 space-y-2 text-xs">
                <div className="rounded-lg border border-emerald-500/40 bg-emerald-950/30 p-2.5">
                  <div className="font-semibold text-emerald-200">Disclosed Escalation Claims</div>
                  <pre className="mt-1 overflow-x-auto whitespace-pre-wrap break-all font-mono text-[11px] text-emerald-100">
                    {JSON.stringify(qrModal.data.disclosed_fields, null, 2)}
                  </pre>
                </div>
                <div className="rounded-lg border border-slate-700 bg-slate-950 p-2.5">
                  <div className="font-semibold text-slate-200">Masked Internal Secrets</div>
                  <p className="mt-1 font-mono text-[11px] text-slate-400">
                    {qrModal.data.masked_fields.join(', ')}
                  </p>
                </div>
              </div>
            </div>
            <div className="mt-5 flex flex-wrap justify-end gap-2">
              <button
                type="button"
                onClick={() => setQrModal(null)}
                className="min-h-[38px] rounded-lg border border-slate-700 bg-slate-800 px-3.5 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
              >
                Close
              </button>
              <button
                type="button"
                onClick={() => {
                  onSendPresentationToVerifier(qrModal.data.sd_jwt_compact, qrModal.challengeUsed)
                  setQrModal(null)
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
