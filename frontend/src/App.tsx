import { useCallback, useEffect, useRef, useState } from 'react'
import { Activity, Bot, BrainCircuit, Lock, QrCode, Radio, ShieldCheck } from 'lucide-react'
import { INITIAL_AUDIT_LOG, createInitialSeedRecords } from './data/mockFixtures'
import { ClinicianMonitor } from './pages/ClinicianMonitor'
import { PatientVault } from './pages/PatientVault'
import { SentinelSocDesk } from './pages/SentinelSocDesk'
import { ThirdPartyVerifier } from './pages/ThirdPartyVerifier'
import { TrustXaiDesk } from './pages/TrustXaiDesk'
import type {
  AttackMode,
  AuditLogEntry,
  BackendHealth,
  BlockedAttackAlert,
  BreakGlassReasonCode,
  ChallengeResponse,
  DecryptResponse,
  FhirBundle,
  VerifiedEpochRecord,
} from './types/auraguard'
import { buildSimulatedAttack, generateEcgEpoch } from './utils/ecgSimulator'
import { createMockChallenge } from './utils/sdJwtClient'

type ActiveTab = 'clinician' | 'soc' | 'xai' | 'vault' | 'verifier'

function getInitialRouteState(): { tab: ActiveTab; vpParam: string; liveRequested: boolean } {
  const params = new URLSearchParams(window.location.search)
  const vpParam = params.get('vp') ?? ''
  const tabParam = params.get('tab')
  const pathIsVerify = window.location.pathname.toLowerCase().includes('/verify')
  const tab: ActiveTab =
    vpParam || pathIsVerify || tabParam === 'verifier'
      ? 'verifier'
      : tabParam === 'soc'
        ? 'soc'
        : tabParam === 'xai'
          ? 'xai'
          : tabParam === 'vault'
            ? 'vault'
            : 'clinician'
  return { tab, vpParam, liveRequested: params.get('live') === '1' || Boolean(vpParam) }
}

const TAB_TITLES: Record<ActiveTab, string> = {
  soc: "Agentic SOC (GENISYS '27) — AuraGuard Sentinel",
  xai: 'Trustworthy Causal XAI (PS-6) — AuraGuard',
  clinician: 'Clinician Monitor — AuraGuard Sentinel',
  vault: 'Patient Vault — AuraGuard Sentinel',
  verifier: 'Zero-PII Verifier — AuraGuard Sentinel',
}

export function App() {
  const initialRoute = getInitialRouteState()
  const [activeTab, setActiveTab] = useState<ActiveTab>(initialRoute.tab)

  useEffect(() => {
    document.title = TAB_TITLES[activeTab]
  }, [activeTab])
  const [records, setRecords] = useState<VerifiedEpochRecord[]>(() =>
    initialRoute.liveRequested ? [] : createInitialSeedRecords(),
  )
  const [selectedRecordId, setSelectedRecordId] = useState<string>('rec-0014')
  const [activeAlert, setActiveAlert] = useState<BlockedAttackAlert | null>(null)
  const [blockedAlerts, setBlockedAlerts] = useState<BlockedAttackAlert[]>([])
  const [auditLog, setAuditLog] = useState<AuditLogEntry[]>(
    initialRoute.liveRequested ? [] : INITIAL_AUDIT_LOG,
  )
  const [auditChainValid, setAuditChainValid] = useState<boolean>(true)
  const [challenge, setChallenge] = useState<ChallengeResponse>(() => createMockChallenge())
  const [verifierInitialVp, setVerifierInitialVp] = useState<string>(initialRoute.vpParam)

  const [isStreaming, setIsStreaming] = useState<boolean>(false)
  const [demoSource, setDemoSource] = useState<'mitdb/100' | 'mitdb/119'>('mitdb/100')
  const [connectionMode, setConnectionMode] = useState<'DEMO_SIM' | 'LIVE_WS'>(
    initialRoute.liveRequested ? 'LIVE_WS' : 'DEMO_SIM',
  )
  const [liveStatusMsg, setLiveStatusMsg] = useState<string>('Local MIT-BIH Sim Ready')
  const [liveFhirByRecord, setLiveFhirByRecord] = useState<Record<string, FhirBundle>>({})

  const nextSeqRef = useRef<number>(15)
  const wsRef = useRef<WebSocket | null>(null)
  const fetchedFhirIdsRef = useRef<Set<string>>(new Set())

  const refreshLiveChallenge = useCallback(async (): Promise<ChallengeResponse> => {
    if (connectionMode !== 'LIVE_WS') {
      const next = createMockChallenge()
      setChallenge(next)
      return next
    }
    const resp = await fetch('/api/v1/challenge', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ aud: 'verifier-insurer-demo' }),
    })
    if (!resp.ok) {
      throw new Error(`POST /api/v1/challenge failed (${resp.status})`)
    }
    const next = (await resp.json()) as ChallengeResponse
    setChallenge(next)
    return next
  }, [connectionMode])

  const ensureFhirLoaded = useCallback(
    async (recordId: string) => {
      if (connectionMode !== 'LIVE_WS' || fetchedFhirIdsRef.current.has(recordId)) return
      fetchedFhirIdsRef.current.add(recordId)
      try {
        const resp = await fetch(`/api/v1/records/${encodeURIComponent(recordId)}/fhir`)
        if (resp.ok) {
          const bundle = (await resp.json()) as FhirBundle
          setLiveFhirByRecord((prev) => ({ ...prev, [recordId]: bundle }))
        }
      } catch {
        fetchedFhirIdsRef.current.delete(recordId)
      }
    },
    [connectionMode],
  )

  const syncAuditSnapshot = useCallback(async () => {
    if (connectionMode !== 'LIVE_WS') return
    try {
      const auditResp = await fetch('/api/v1/audit')
      if (auditResp.ok) {
        const auditJson = (await auditResp.json()) as {
          entries?: AuditLogEntry[]
          chain_valid?: boolean
        }
        setAuditLog(auditJson.entries ?? [])
        setAuditChainValid(auditJson.chain_valid ?? true)
      }
    } catch {
      // Ignore transient poll errors
    }
  }, [connectionMode])

  const stepDemoEpoch = useCallback(
    (discrepancyTest = false) => {
      const seq = nextSeqRef.current
      nextSeqRef.current += 1
      const sourceToUse = discrepancyTest ? 'mitdb/119' : demoSource
      const nextRec = generateEcgEpoch(seq, sourceToUse, Date.now(), {
        discrepancyOverride: discrepancyTest,
      })
      setRecords((prev) => [...prev.slice(-19), nextRec])
      setSelectedRecordId(nextRec.record_id)
      setActiveAlert(null)
    },
    [demoSource],
  )

  // Periodic 5-second local demo stream when enabled in Demo mode
  useEffect(() => {
    if (!isStreaming || connectionMode !== 'DEMO_SIM') return
    const timer = window.setInterval(() => {
      stepDemoEpoch(false)
    }, 5000)
    return () => window.clearInterval(timer)
  }, [isStreaming, connectionMode, stepDemoEpoch])

  // Live Backend Sync + WebSocket (activated on demand or via ?live=1 / ?vp=...)
  useEffect(() => {
    if (connectionMode !== 'LIVE_WS') {
      if (wsRef.current) {
        wsRef.current.close()
        wsRef.current = null
      }
      setLiveStatusMsg('Local MIT-BIH Sim Ready')
      return
    }

    let cancelled = false

    async function syncSnapshotAndConnectWs() {
      setLiveStatusMsg('Checking FastAPI Backend (:8000)…')
      try {
        const [healthResp, recResp, auditResp] = await Promise.all([
          fetch('/health'),
          fetch('/api/v1/records'),
          fetch('/api/v1/audit'),
        ])
        if (!recResp.ok) throw new Error('Backend /api/v1/records check failed')

        let modelVer = 'auraguard-rf-v1.0'
        const healthCt = healthResp.headers.get('content-type') ?? ''
        if (healthResp.ok && healthCt.includes('application/json')) {
          const health = (await healthResp.json()) as BackendHealth
          modelVer = health.model_ver
        }
        if (cancelled) return

        const recJson = (await recResp.json()) as { records?: VerifiedEpochRecord[] }
        const remoteRecords = recJson.records ?? []
        setRecords((prev) => {
          const packetById = new Map<string, VerifiedEpochRecord['packet']>()
          for (const p of prev) {
            if (p.packet) packetById.set(p.record_id, p.packet)
          }
          return remoteRecords.map((r) => ({
            ...r,
            packet: packetById.get(r.record_id) ?? r.packet,
          }))
        })
        if (remoteRecords.length > 0) {
          setSelectedRecordId(remoteRecords[remoteRecords.length - 1].record_id)
        }

        if (auditResp.ok && !cancelled) {
          const auditJson = (await auditResp.json()) as {
            entries?: AuditLogEntry[]
            chain_valid?: boolean
          }
          setAuditLog(auditJson.entries ?? [])
          setAuditChainValid(auditJson.chain_valid ?? true)
        }

        if (!cancelled) {
          await refreshLiveChallenge().catch(() => {})
        }

        if (cancelled) return

        const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
        const ws = new WebSocket(`${proto}//${window.location.host}/ws/dashboard`)
        wsRef.current = ws
        setLiveStatusMsg(`Live (${modelVer}) · Connecting WS…`)

        ws.onopen = () => {
          if (!cancelled) {
            setLiveStatusMsg(`Live Backend Connected (${modelVer})`)
          }
        }

        ws.onmessage = (evt) => {
          try {
            const msg = JSON.parse(evt.data as string) as {
              event_type?: string
              record?: VerifiedEpochRecord
              alert?: BlockedAttackAlert
            }
            if (msg.event_type === 'EPOCH_VERIFIED' && msg.record) {
              const rec = msg.record
              setRecords((prev) => {
                const filtered = prev.filter((r) => r.record_id !== rec.record_id)
                return [...filtered.slice(-19), rec]
              })
              setSelectedRecordId(rec.record_id)
              setActiveAlert(null)
            } else if (
              (msg.event_type === 'ATTACK_BLOCKED' || msg.event_type === 'NAIVE_ML_BYPASS') &&
              msg.alert
            ) {
              const alert = msg.alert
              setActiveAlert(alert)
              setBlockedAlerts((prev) => [alert, ...prev.slice(0, 49)])
            }
          } catch {
            // Ignore malformed frame
          }
        }

        ws.onerror = () => {
          if (!cancelled) {
            setLiveStatusMsg('WS interrupted — Backend REST active')
          }
        }
      } catch {
        if (!cancelled) {
          setLiveStatusMsg('Backend :8000 offline — using Local MIT-BIH Sim')
          setRecords((prev) => (prev.length === 0 ? createInitialSeedRecords() : prev))
          setAuditLog((prev) => (prev.length === 0 ? INITIAL_AUDIT_LOG : prev))
          setConnectionMode('DEMO_SIM')
        }
      }
    }

    void syncSnapshotAndConnectWs()

    return () => {
      cancelled = true
      if (wsRef.current) {
        wsRef.current.close()
        wsRef.current = null
      }
    }
  }, [connectionMode, refreshLiveChallenge])

  async function handleTriggerAttack(mode: AttackMode) {
    const latest = [...records].reverse().find((r) => r.packet) ?? records[records.length - 1]
    const lastSeq = latest?.packet?.seq ?? latest?.receipt.seq ?? 14

    if (connectionMode === 'LIVE_WS') {
      const endpointMode =
        mode === 'EXACT_REPLAY'
          ? 'replay'
          : mode === 'STEALTH_FDI'
            ? 'fdi'
            : mode === 'RATE_WARP'
              ? 'rate-warp'
              : 'naive-ml'
      try {
        const resp = await fetch(`/api/v1/debug/attack/${endpointMode}`, {
          method: 'POST',
        })
        if (resp.ok) {
          if (wsRef.current?.readyState !== WebSocket.OPEN) {
            const payload = (await resp.json()) as {
              ml_only?: { prediction: 'NO_ARRHYTHMIA' | 'ARRHYTHMIA_SUSPECTED'; confidence: number } | null
              gate_status?: number
              gate_body?: { error?: string; detail?: string }
            }
            const rawStatus = payload.gate_status
            const gateStatus: BlockedAttackAlert['http_status'] =
              rawStatus === 401 || rawStatus === 408 || rawStatus === 409 ? rawStatus : 422
            const errCode = (payload.gate_body?.error ?? 'MERKLE_MISMATCH') as BlockedAttackAlert['error_code']
            const alert: BlockedAttackAlert = {
              id: `atk-${Date.now().toString(16)}`,
              timestamp_utc: new Date().toISOString(),
              mode,
              http_status: gateStatus,
              error_code: errCode,
              seq: lastSeq + (mode === 'EXACT_REPLAY' ? 0 : 1),
              detail: payload.gate_body?.detail ?? 'Blocked at Tier 2 Cryptographic Gate.',
              naive_ml_comparison: payload.ml_only
                ? {
                    naive_endpoint: '/api/v1/debug/ml-only',
                    naive_prediction: payload.ml_only.prediction,
                    naive_confidence: payload.ml_only.confidence,
                    auraguard_gate: `HTTP ${gateStatus} ${errCode}`,
                    auraguard_blocked_before_ai: true,
                  }
                : undefined,
            }
            setActiveAlert(alert)
            setBlockedAlerts((prev) => [alert, ...prev.slice(0, 49)])
          }
          return
        }
      } catch {
        // Fall back to counterfactual simulation if backend unreachable
      }
    }

    const alert = buildSimulatedAttack(mode, lastSeq)
    setActiveAlert(alert)
    setBlockedAlerts((prev) => [alert, ...prev])
  }

  async function handleBreakGlassUnlock(
    recordId: string,
    reasonCode: BreakGlassReasonCode,
  ): Promise<DecryptResponse | null> {
    if (connectionMode === 'LIVE_WS') {
      const resp = await fetch(`/api/v1/records/${encodeURIComponent(recordId)}/decrypt`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ key_type: 'EMERGENCY', reason_code: reasonCode }),
      })
      const data = (await resp.json()) as DecryptResponse & { detail?: string }
      if (!resp.ok) {
        throw new Error(data.detail ?? `Break-Glass unlock failed (${resp.status})`)
      }
      setRecords((prev) =>
        prev.map((r) => (r.record_id === recordId ? { ...r, packet: data.packet } : r)),
      )
      setAuditLog((prev) => [...prev, data.audit_entry])
      setAuditChainValid(data.chain_valid)
      return data
    }

    setAuditLog((prev) => {
      const prevHash = prev[prev.length - 1]?.entry_hash ?? '0'.repeat(64)
      const nextId = (prev[prev.length - 1]?.id ?? 0) + 1
      const entryHash = `${nextId.toString(16).padStart(4, '0')}${prevHash.slice(4, 52)}${Date.now().toString(16).slice(-12)}`
      return [
        ...prev,
        {
          id: nextId,
          timestamp_utc: new Date().toISOString(),
          record_id: recordId,
          actor_role: 'EMERGENCY_CLINICIAN',
          action: 'BREAK_GLASS_DECRYPT',
          reason_code: reasonCode,
          ttl_sec: 900,
          prev_hash: prevHash,
          entry_hash: entryHash,
        },
      ]
    })
    return null
  }

  async function handleRoutineDecrypt(recordId: string): Promise<DecryptResponse | null> {
    if (connectionMode === 'LIVE_WS') {
      const resp = await fetch(`/api/v1/records/${encodeURIComponent(recordId)}/decrypt`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ key_type: 'PATIENT', reason_code: 'PATIENT_SELF_VIEW' }),
      })
      const data = (await resp.json()) as DecryptResponse & { detail?: string }
      if (!resp.ok) {
        throw new Error(data.detail ?? `Patient DEK decrypt failed (${resp.status})`)
      }
      setRecords((prev) =>
        prev.map((r) => (r.record_id === recordId ? { ...r, packet: data.packet } : r)),
      )
      setAuditLog((prev) => [...prev, data.audit_entry])
      setAuditChainValid(data.chain_valid)
      return data
    }

    setAuditLog((prev) => {
      const prevHash = prev[prev.length - 1]?.entry_hash ?? '0'.repeat(64)
      const nextId = (prev[prev.length - 1]?.id ?? 0) + 1
      const entryHash = `${nextId.toString(16).padStart(4, '0')}${prevHash.slice(4, 52)}${Date.now().toString(16).slice(-12)}`
      return [
        ...prev,
        {
          id: nextId,
          timestamp_utc: new Date().toISOString(),
          record_id: recordId,
          actor_role: 'PATIENT',
          action: 'ROUTINE_DECRYPT',
          reason_code: 'PATIENT_SELF_VIEW',
          ttl_sec: 0,
          prev_hash: prevHash,
          entry_hash: entryHash,
        },
      ]
    })
    return null
  }

  const latestRecordId = records[records.length - 1]?.record_id ?? null

  return (
    <div className="min-h-screen bg-[#060d14] text-slate-100">
      {/* Top Clinical Navigation Bar */}
      <header className="sticky top-0 z-30 border-b border-slate-800/90 bg-slate-950/90 backdrop-blur-md">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-teal-600/20 text-teal-300 ring-1 ring-teal-500/40">
              <ShieldCheck className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <h1 className="text-base font-bold tracking-tight text-white">
                AuraGuard Sentinel{' '}
                <span className="font-mono text-xs text-teal-300">v2.1 · PS-06</span>
              </h1>
              <p className="text-[11px] text-slate-400">
                Agentic SOC · Verifiable Telemetry · HL7 Provenance · RFC 9901 SD-JWT
              </p>
            </div>
          </div>

          <nav
            role="tablist"
            aria-label="AuraGuard Modules"
            className="flex flex-wrap items-center gap-1.5"
          >
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'soc'}
              onClick={() => setActiveTab('soc')}
              className={`inline-flex min-h-[38px] items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                activeTab === 'soc'
                  ? 'bg-teal-600 text-white shadow-sm'
                  : 'text-slate-300 hover:bg-slate-800'
              }`}
            >
              <Bot className="h-3.5 w-3.5" aria-hidden="true" />
              Agentic SOC (GENISYS &apos;27)
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'xai'}
              onClick={() => setActiveTab('xai')}
              className={`inline-flex min-h-[38px] items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                activeTab === 'xai'
                  ? 'bg-teal-600 text-white shadow-sm'
                  : 'text-slate-300 hover:bg-slate-800'
              }`}
            >
              <BrainCircuit className="h-3.5 w-3.5" aria-hidden="true" />
              Trustworthy XAI (PS-6)
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'clinician'}
              onClick={() => setActiveTab('clinician')}
              className={`inline-flex min-h-[38px] items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                activeTab === 'clinician'
                  ? 'bg-teal-600 text-white shadow-sm'
                  : 'text-slate-300 hover:bg-slate-800'
              }`}
            >
              <Activity className="h-3.5 w-3.5" aria-hidden="true" />
              Clinician Monitor
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'vault'}
              onClick={() => setActiveTab('vault')}
              className={`inline-flex min-h-[38px] items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                activeTab === 'vault'
                  ? 'bg-teal-600 text-white shadow-sm'
                  : 'text-slate-300 hover:bg-slate-800'
              }`}
            >
              <Lock className="h-3.5 w-3.5" aria-hidden="true" />
              Patient Vault
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'verifier'}
              onClick={() => setActiveTab('verifier')}
              className={`inline-flex min-h-[38px] items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                activeTab === 'verifier'
                  ? 'bg-teal-600 text-white shadow-sm'
                  : 'text-slate-300 hover:bg-slate-800'
              }`}
            >
              <QrCode className="h-3.5 w-3.5" aria-hidden="true" />
              Verifier (/verify)
            </button>
          </nav>

          <button
            type="button"
            onClick={() => {
              setConnectionMode((m) => {
                const next = m === 'DEMO_SIM' ? 'LIVE_WS' : 'DEMO_SIM'
                if (next === 'DEMO_SIM') {
                  setRecords((prev) => (prev.length === 0 ? createInitialSeedRecords() : prev))
                  setAuditLog((prev) => (prev.length === 0 ? INITIAL_AUDIT_LOG : prev))
                }
                return next
              })
            }}
            className={`inline-flex min-h-[36px] items-center gap-1.5 rounded-lg border px-2.5 py-1.5 font-mono text-[11px] transition ${
              connectionMode === 'LIVE_WS'
                ? 'border-emerald-500/50 bg-emerald-950/50 text-emerald-200'
                : 'border-slate-700 bg-slate-900 text-slate-300 hover:bg-slate-800'
            }`}
          >
            <Radio
              className={`h-3.5 w-3.5 ${
                connectionMode === 'LIVE_WS' ? 'text-emerald-400' : 'text-teal-400'
              }`}
              aria-hidden="true"
            />
            {liveStatusMsg}
          </button>
        </div>
      </header>

      {/* Main Content */}
      <main className="mx-auto max-w-7xl px-4 py-5">
        {activeTab === 'clinician' && (
          <ClinicianMonitor
            records={records}
            selectedRecordId={selectedRecordId}
            onSelectRecordId={setSelectedRecordId}
            activeAlert={activeAlert}
            onDismissAlert={() => setActiveAlert(null)}
            blockedAlerts={blockedAlerts}
            onTriggerAttack={(mode) => void handleTriggerAttack(mode)}
            isStreaming={isStreaming}
            onToggleStreaming={() => setIsStreaming((v) => !v)}
            demoSource={demoSource}
            onChangeDemoSource={(src) => {
              setDemoSource(src)
              const seq = nextSeqRef.current
              nextSeqRef.current += 1
              const rec = generateEcgEpoch(seq, src)
              setRecords((prev) => [...prev.slice(-19), rec])
              setSelectedRecordId(rec.record_id)
            }}
            onStepEpoch={stepDemoEpoch}
            liveFhirByRecord={liveFhirByRecord}
            onEnsureFhirLoaded={(id) => void ensureFhirLoaded(id)}
            onOpenVault={() => setActiveTab('vault')}
            connectionMode={connectionMode}
          />
        )}

        {activeTab === 'soc' && (
          <SentinelSocDesk
            connectionMode={connectionMode}
            activeChallenge={challenge}
            onEnsureLiveChallenge={refreshLiveChallenge}
            onSendPresentationToVerifier={(vp, challengeUsed) => {
              setChallenge(challengeUsed)
              setVerifierInitialVp(vp)
              setActiveTab('verifier')
            }}
            onSyncAuditLog={() => void syncAuditSnapshot()}
          />
        )}

        {activeTab === 'xai' && <TrustXaiDesk />}

        {activeTab === 'vault' && (
          <PatientVault
            records={records}
            auditLog={auditLog}
            auditChainValid={auditChainValid}
            activeChallenge={challenge}
            onBreakGlassUnlock={handleBreakGlassUnlock}
            onRoutineDecrypt={handleRoutineDecrypt}
            onSendPresentationToVerifier={(vp, challengeUsed) => {
              setChallenge(challengeUsed)
              setVerifierInitialVp(vp)
              setActiveTab('verifier')
            }}
            onInspectDecryptedInClinician={(id) => {
              setSelectedRecordId(id)
              setActiveTab('clinician')
            }}
            onEnsureLiveChallenge={refreshLiveChallenge}
            connectionMode={connectionMode}
          />
        )}

        {activeTab === 'verifier' && (
          <ThirdPartyVerifier
            challenge={challenge}
            onRefreshChallenge={refreshLiveChallenge}
            initialVp={verifierInitialVp}
            latestRecordId={latestRecordId}
            connectionMode={connectionMode}
          />
        )}
      </main>

      {/* Compliance & Standards Footer */}
      <footer className="border-t border-slate-800/80 bg-slate-950/80 px-4 py-3 text-center font-mono text-[11px] text-slate-400">
        AuraGuard v2.0 · India DPDP Rules (Nov 2025) · CERT-In Sec. 70B 180d Audit · ABDM HL7 FHIR
        R4 · FDA Sec. 524B SBOM · IETF RFC 9901 SD-JWT VC + RFC 8725
      </footer>
    </div>
  )
}

export default App
