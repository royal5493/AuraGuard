import { useCallback, useEffect, useRef, useState } from 'react'
import { Activity, Lock, QrCode, Radio, ShieldCheck } from 'lucide-react'
import { INITIAL_AUDIT_LOG, createInitialSeedRecords } from './data/mockFixtures'
import { ClinicianMonitor } from './pages/ClinicianMonitor'
import { PatientVault } from './pages/PatientVault'
import { ThirdPartyVerifier } from './pages/ThirdPartyVerifier'
import type {
  AttackMode,
  AuditLogEntry,
  BlockedAttackAlert,
  BreakGlassReasonCode,
  ChallengeResponse,
  FhirBundle,
  VerifiedEpochRecord,
} from './types/auraguard'
import { buildSimulatedAttack, generateEcgEpoch } from './utils/ecgSimulator'
import { createMockChallenge } from './utils/sdJwtClient'

type ActiveTab = 'clinician' | 'vault' | 'verifier'

function getInitialRouteState(): { tab: ActiveTab; vpParam: string; liveRequested: boolean } {
  const params = new URLSearchParams(window.location.search)
  const vpParam = params.get('vp') ?? ''
  const tabParam = params.get('tab')
  const pathIsVerify = window.location.pathname.toLowerCase().includes('/verify')
  const tab: ActiveTab =
    vpParam || pathIsVerify || tabParam === 'verifier'
      ? 'verifier'
      : tabParam === 'vault'
        ? 'vault'
        : 'clinician'
  return { tab, vpParam, liveRequested: params.get('live') === '1' }
}

export function App() {
  const initialRoute = getInitialRouteState()
  const [activeTab, setActiveTab] = useState<ActiveTab>(initialRoute.tab)
  const [records, setRecords] = useState<VerifiedEpochRecord[]>(() => createInitialSeedRecords())
  const [selectedRecordId, setSelectedRecordId] = useState<string>('rec-0014')
  const [activeAlert, setActiveAlert] = useState<BlockedAttackAlert | null>(null)
  const [blockedAlerts, setBlockedAlerts] = useState<BlockedAttackAlert[]>([])
  const [auditLog, setAuditLog] = useState<AuditLogEntry[]>(INITIAL_AUDIT_LOG)
  const [challenge, setChallenge] = useState<ChallengeResponse>(() => createMockChallenge())
  const [verifierInitialVp, setVerifierInitialVp] = useState<string>(initialRoute.vpParam)

  const [isStreaming, setIsStreaming] = useState<boolean>(false)
  const [demoSource, setDemoSource] = useState<'mitdb/100' | 'mitdb/119'>('mitdb/100')
  const [connectionMode, setConnectionMode] = useState<'DEMO_SIM' | 'LIVE_WS'>(
    initialRoute.liveRequested ? 'LIVE_WS' : 'DEMO_SIM',
  )
  const [liveStatusMsg, setLiveStatusMsg] = useState<string>('Local MIT-BIH Sim Ready')
  const [liveFhirByRecord] = useState<Record<string, FhirBundle>>({})

  const nextSeqRef = useRef<number>(15)
  const wsRef = useRef<WebSocket | null>(null)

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

  // Optional live backend WebSocket connection (activated on demand via Live Backend toggle)
  useEffect(() => {
    if (connectionMode !== 'LIVE_WS') {
      if (wsRef.current) {
        wsRef.current.close()
        wsRef.current = null
      }
      setLiveStatusMsg('Local MIT-BIH Sim Ready')
      return
    }

    const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const ws = new WebSocket(`${proto}//${window.location.host}/ws/dashboard`)
    wsRef.current = ws
    setLiveStatusMsg('Connecting to WS /ws/dashboard…')

    ws.onopen = () => {
      setLiveStatusMsg('Live Backend Connected (WS /ws/dashboard)')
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
          setRecords((prev) => [...prev.slice(-19), rec])
          setSelectedRecordId(rec.record_id)
          setActiveAlert(null)
        } else if (
          (msg.event_type === 'ATTACK_BLOCKED' || msg.event_type === 'NAIVE_ML_BYPASS') &&
          msg.alert
        ) {
          const alert = msg.alert
          setActiveAlert(alert)
          setBlockedAlerts((prev) => [alert, ...prev])
        }
      } catch {
        // Ignore malformed frame
      }
    }

    ws.onerror = () => {
      setLiveStatusMsg('Backend :8000 unreachable — switched back to Local MIT-BIH Sim')
      setConnectionMode('DEMO_SIM')
    }

    return () => {
      ws.close()
      wsRef.current = null
    }
  }, [connectionMode])

  async function handleTriggerAttack(mode: AttackMode) {
    const latest = records[records.length - 1]
    const lastSeq = latest?.packet.seq ?? 14

    if (connectionMode === 'LIVE_WS' && latest && mode === 'NAIVE_ML_BYPASS') {
      try {
        const naiveResp = await fetch('/api/v1/debug/ml-only', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(latest.packet),
        })
        if (naiveResp.ok) {
          // Live backend comparison succeeds; fall through to alert banner
        }
      } catch {
        // Fallback to counterfactual simulation
      }
    }

    const alert = buildSimulatedAttack(mode, lastSeq)
    setActiveAlert(alert)
    setBlockedAlerts((prev) => [alert, ...prev])
  }

  function handleBreakGlassUnlock(recordId: string, reasonCode: BreakGlassReasonCode) {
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
  }

  function handleRoutineDecrypt(recordId: string) {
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
  }

  function handleRefreshChallenge() {
    setChallenge(createMockChallenge())
  }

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
                AuraGuard <span className="font-mono text-xs text-teal-300">v2.0</span>
              </h1>
              <p className="text-[11px] text-slate-400">
                Verifiable Medical Telemetry · HL7 AI Provenance · RFC 9901 SD-JWT
              </p>
            </div>
          </div>

          <nav aria-label="AuraGuard Modules" className="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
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
            onClick={() =>
              setConnectionMode((m) => (m === 'DEMO_SIM' ? 'LIVE_WS' : 'DEMO_SIM'))
            }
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
            onTriggerAttack={handleTriggerAttack}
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
            connectionMode={connectionMode}
          />
        )}

        {activeTab === 'vault' && (
          <PatientVault
            records={records}
            auditLog={auditLog}
            activeChallenge={challenge}
            onBreakGlassUnlock={handleBreakGlassUnlock}
            onRoutineDecrypt={handleRoutineDecrypt}
            onSendPresentationToVerifier={(vp) => {
              setVerifierInitialVp(vp)
              setActiveTab('verifier')
            }}
            connectionMode={connectionMode}
          />
        )}

        {activeTab === 'verifier' && (
          <ThirdPartyVerifier
            challenge={challenge}
            onRefreshChallenge={handleRefreshChallenge}
            initialVp={verifierInitialVp}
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
