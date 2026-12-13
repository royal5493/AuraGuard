import { useCallback, useEffect, useRef, useState } from 'react'
import {
  AlertTriangle,
  CheckCircle2,
  RefreshCw,
  ScanLine,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react'
import type { ChallengeResponse, PresentationResponse, VerifyResponse } from '../types/auraguard'
import {
  buildAlgNoneDowngradeToken,
  buildMockSdJwtPresentation,
  parseVerifierInput,
  verifyMockSdJwtPresentation,
} from '../utils/sdJwtClient'

interface ThirdPartyVerifierProps {
  challenge: ChallengeResponse
  onRefreshChallenge: () => Promise<ChallengeResponse>
  initialVp: string
  latestRecordId: string | null
  connectionMode: 'DEMO_SIM' | 'LIVE_WS'
}

export function ThirdPartyVerifier({
  challenge,
  onRefreshChallenge,
  initialVp,
  latestRecordId,
  connectionMode,
}: ThirdPartyVerifierProps) {
  const [vpInput, setVpInput] = useState(initialVp)
  const [result, setResult] = useState<VerifyResponse | null>(null)
  const [verifierError, setVerifierError] = useState<string | null>(null)
  const [isScanning, setIsScanning] = useState(false)
  const [scanError, setScanError] = useState<string | null>(null)
  const [isBusy, setIsBusy] = useState(false)
  const usedNoncesRef = useRef<Set<string>>(new Set())
  const autoVerifiedUrlVpRef = useRef<string>('')

  useEffect(() => {
    if (initialVp) {
      setVpInput(initialVp)
    }
  }, [initialVp])

  const handleVerify = useCallback(
    async (tokenOverride?: string, nonceOverride?: string, audOverride?: string) => {
      const parsed = parseVerifierInput(tokenOverride ?? vpInput)
      const token = parsed.vp
      if (!token) return
      setVerifierError(null)
      setIsBusy(true)

      const urlParams = new URLSearchParams(window.location.search)
      const targetNonce =
        nonceOverride ?? parsed.nonce ?? urlParams.get('nonce') ?? challenge.nonce
      const targetAud =
        audOverride ?? parsed.aud ?? urlParams.get('aud') ?? challenge.aud

      try {
        if (connectionMode === 'LIVE_WS') {
          const resp = await fetch('/api/v1/verify', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              vp: token,
              nonce: targetNonce,
              aud: targetAud,
            }),
          })
          if (!resp.ok) {
            const err = (await resp.json().catch(() => ({}))) as { detail?: string }
            throw new Error(err.detail ?? `POST /api/v1/verify failed (${resp.status})`)
          }
          const data = (await resp.json()) as VerifyResponse
          setResult(data)
          return
        }

        const res = await verifyMockSdJwtPresentation(
          token,
          targetNonce,
          targetAud,
          usedNoncesRef.current,
        )
        setResult(res)
      } catch (err) {
        setVerifierError(err instanceof Error ? err.message : 'Verification request failed')
      } finally {
        setIsBusy(false)
      }
    },
    [vpInput, challenge.nonce, challenge.aud, connectionMode],
  )

  // Auto-verify immediately when a smartphone camera launches /verify?vp=...
  useEffect(() => {
    const urlParams = new URLSearchParams(window.location.search)
    const urlVp = urlParams.get('vp')
    if (urlVp && autoVerifiedUrlVpRef.current !== urlVp) {
      autoVerifiedUrlVpRef.current = urlVp
      void handleVerify(urlVp, urlParams.get('nonce') ?? undefined, urlParams.get('aud') ?? undefined)
    }
  }, [handleVerify])

  async function handleLoadSampleVp() {
    setVerifierError(null)
    setIsBusy(true)
    try {
      const freshChallenge = await onRefreshChallenge()
      if (connectionMode === 'LIVE_WS') {
        if (!latestRecordId) {
          throw new Error('No records found in SQLite yet — run edge_sim/streamer.py first.')
        }
        const presResp = await fetch('/api/v1/present', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            record_id: latestRecordId,
            nonce: freshChallenge.nonce,
            aud: freshChallenge.aud,
            base_url: window.location.origin,
          }),
        })
        if (!presResp.ok) {
          const err = (await presResp.json().catch(() => ({}))) as { detail?: string }
          throw new Error(err.detail ?? `POST /api/v1/present failed (${presResp.status})`)
        }
        const pres = (await presResp.json()) as PresentationResponse
        setVpInput(pres.sd_jwt_compact)
        await handleVerify(pres.sd_jwt_compact, freshChallenge.nonce, freshChallenge.aud)
        return
      }

      const sample = await buildMockSdJwtPresentation(
        latestRecordId ?? 'rec-0014',
        'NO_ARRHYTHMIA_DETECTED',
        '18:20:00–18:20:05 UTC',
        'auraguard-rf-v1.0',
        freshChallenge.nonce,
        freshChallenge.aud,
      )
      setVpInput(sample.sd_jwt_compact)
      await handleVerify(sample.sd_jwt_compact, freshChallenge.nonce, freshChallenge.aud)
    } catch (err) {
      setVerifierError(err instanceof Error ? err.message : 'Failed to build sample SD-JWT')
    } finally {
      setIsBusy(false)
    }
  }

  async function handleTestAlgNoneAttack() {
    const parsed = parseVerifierInput(vpInput)
    if (!parsed.vp) return
    const downgraded = buildAlgNoneDowngradeToken(parsed.vp)
    setVpInput(downgraded)
    await handleVerify(downgraded, parsed.nonce, parsed.aud)
  }

  async function handleToggleCameraScan() {
    if (isScanning) {
      setIsScanning(false)
      return
    }
    setScanError(null)
    setIsScanning(true)
    try {
      const { Html5Qrcode } = await import('html5-qrcode')
      const scanner = new Html5Qrcode('auraguard-qr-reader')
      await scanner.start(
        { facingMode: 'environment' },
        { fps: 10, qrbox: { width: 220, height: 220 } },
        (decodedText) => {
          let extracted = decodedText
          let nOverride: string | undefined
          let aOverride: string | undefined
          try {
            const parsedUrl = new URL(decodedText)
            const vpParam = parsedUrl.searchParams.get('vp')
            if (vpParam) extracted = vpParam
            nOverride = parsedUrl.searchParams.get('nonce') ?? undefined
            aOverride = parsedUrl.searchParams.get('aud') ?? undefined
          } catch {
            // Raw compact SD-JWT token scanned directly
          }
          setVpInput(extracted)
          void handleVerify(extracted, nOverride, aOverride)
          void scanner.stop().finally(() => setIsScanning(false))
        },
        () => {},
      )
    } catch {
      setScanError(
        'Camera unavailable or blocked on this origin — use "Simulate & Verify Valid SD-JWT" or paste the ?vp= token below.',
      )
      setIsScanning(false)
    }
  }

  return (
    <div className="space-y-4">
      {/* Challenge Header */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/75 p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-slate-100">
              Third-Party Verifier (IETF RFC 9901 <code className="font-mono text-teal-300">dc+sd-jwt</code> +{' '}
              <code className="font-mono text-teal-300">kb+jwt</code>)
            </h2>
            <p className="mt-1 text-xs text-slate-400">
              Enforces <code className="font-mono text-teal-300">alg === &quot;EdDSA&quot;</code>{' '}
              (RFC 8725), verifies <code className="font-mono">_sd</code> digests &amp; single-use{' '}
              <code className="font-mono">kb+jwt</code> nonce with zero issuer callback.
            </p>
          </div>
          <button
            type="button"
            disabled={isBusy}
            onClick={() => {
              void onRefreshChallenge().then(() => setResult(null))
            }}
            className="inline-flex min-h-[38px] items-center gap-1.5 rounded-lg border border-teal-500/50 bg-teal-950/50 px-3 py-1.5 text-xs font-semibold text-teal-200 transition hover:bg-teal-900/60 disabled:opacity-50"
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            New Challenge Nonce
          </button>
        </div>

        <div className="mt-3 grid grid-cols-1 gap-2 font-mono text-xs sm:grid-cols-3">
          <div className="rounded-lg border border-slate-800 bg-slate-950/75 px-3 py-2">
            <span className="text-slate-400">nonce: </span>
            <span className="text-teal-300">{challenge.nonce}</span>
          </div>
          <div className="rounded-lg border border-slate-800 bg-slate-950/75 px-3 py-2">
            <span className="text-slate-400">aud: </span>
            <span className="text-slate-200">{challenge.aud}</span>
          </div>
          <div className="rounded-lg border border-slate-800 bg-slate-950/75 px-3 py-2">
            <span className="text-slate-400">expires: </span>
            <span className="text-slate-200">
              {new Date(challenge.expires_at_utc).toLocaleTimeString()}
            </span>
          </div>
        </div>

        {verifierError && (
          <div
            role="alert"
            className="mt-3 flex items-center gap-2 rounded-lg border border-red-500/50 bg-red-950/50 px-3 py-2 text-xs text-red-200"
          >
            <AlertTriangle className="h-4 w-4 shrink-0 text-red-300" aria-hidden="true" />
            <span>{verifierError}</span>
          </div>
        )}
      </section>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Scanner / Input */}
        <section className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/75 p-4 lg:col-span-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-slate-100">
              Present SD-JWT QR / Token
            </h3>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={handleToggleCameraScan}
                className="inline-flex min-h-[36px] items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
              >
                <ScanLine className="h-3.5 w-3.5 text-teal-300" aria-hidden="true" />
                {isScanning ? 'Stop Camera' : 'Camera Scan'}
              </button>
              <button
                type="button"
                disabled={isBusy}
                onClick={() => void handleLoadSampleVp()}
                className="inline-flex min-h-[36px] items-center gap-1.5 rounded-lg bg-teal-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-teal-500 disabled:opacity-50"
              >
                Simulate &amp; Verify Valid SD-JWT
              </button>
            </div>
          </div>

          {isScanning && (
            <div
              id="auraguard-qr-reader"
              className="overflow-hidden rounded-lg border border-slate-700 bg-black"
            />
          )}
          {scanError && (
            <p className="rounded-lg border border-amber-500/40 bg-amber-950/40 px-3 py-2 text-xs text-amber-200">
              {scanError}
            </p>
          )}

          <label htmlFor="sdjwt-token-input" className="block text-xs font-medium text-slate-300">
            Compact Presentation (<code className="font-mono">&lt;issuer_jwt&gt;~&lt;disclosures&gt;~&lt;kb_jwt&gt;</code>)
          </label>
          <textarea
            id="sdjwt-token-input"
            rows={5}
            value={vpInput}
            onChange={(e) => setVpInput(e.target.value)}
            placeholder="Paste compact SD-JWT string or scan QR..."
            className="w-full rounded-lg border border-slate-700 bg-slate-950 p-3 font-mono text-xs text-slate-200 placeholder-slate-500"
          />

          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={isBusy || !vpInput.trim()}
              onClick={() => void handleVerify()}
              className="inline-flex min-h-[40px] items-center gap-1.5 rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white transition hover:bg-emerald-500 disabled:opacity-50"
            >
              <ShieldCheck className="h-4 w-4" aria-hidden="true" />
              Verify Presentation (Re-click Tests Replay)
            </button>

            <button
              type="button"
              disabled={isBusy || !vpInput.trim()}
              onClick={() => void handleTestAlgNoneAttack()}
              className="inline-flex min-h-[40px] items-center gap-1.5 rounded-lg border border-rose-500/40 bg-rose-950/50 px-3 py-2 text-xs font-medium text-rose-200 transition hover:bg-rose-900/60 disabled:opacity-50"
            >
              <ShieldAlert className="h-4 w-4" aria-hidden="true" />
              Test RFC 8725 alg:none Attack
            </button>
          </div>
        </section>

        {/* Verification Verdict */}
        <section className="rounded-xl border border-slate-800 bg-slate-900/75 p-4 lg:col-span-6">
          <h3 className="mb-3 text-sm font-semibold text-slate-100">
            Cryptographic Verification Result
          </h3>

          {result ? (
            <div
              role="status"
              className={`rounded-xl border p-4 ${
                result.verified
                  ? 'border-emerald-500/50 bg-emerald-950/35'
                  : 'border-red-500/50 bg-red-950/40'
              }`}
            >
              <div className="flex items-center gap-2.5">
                {result.verified ? (
                  <CheckCircle2 className="h-6 w-6 text-emerald-400" aria-hidden="true" />
                ) : (
                  <ShieldAlert className="h-6 w-6 text-red-400" aria-hidden="true" />
                )}
                <div>
                  <div className="font-mono text-sm font-bold text-white">
                    {result.verified ? 'VERIFIED PASS' : `REJECTED · ${result.status_code}`}
                  </div>
                  <div className="font-mono text-xs text-slate-300">
                    Verify Latency: {result.verify_latency_ms} ms · PII Exposed:{' '}
                    {String(result.pii_exposed)} · Issuer Callback:{' '}
                    {String(result.issuer_callback_made)}
                  </div>
                </div>
              </div>

              {result.verified ? (
                <div className="mt-3 rounded-lg border border-emerald-500/30 bg-slate-950/80 p-3 font-mono text-xs text-emerald-100">
                  <pre className="overflow-x-auto">
                    {JSON.stringify(
                      {
                        iss: result.iss,
                        model_ver: result.model_ver,
                        disclosed_claims: result.disclosed_claims,
                      },
                      null,
                      2,
                    )}
                  </pre>
                </div>
              ) : (
                <p className="mt-3 text-xs text-red-200">
                  {result.status_code === 'ALG_NOT_ALLOWED'
                    ? 'RFC 8725 strict allowlist blocked non-EdDSA header (alg:none / HS256 downgrade defense).'
                    : result.status_code === 'DISCLOSURE_TAMPERED'
                      ? 'Integrity check failed: disclosed claim digest or kb+jwt sd_hash does not match issuer _sd array.'
                      : result.status_code === 'INVALID_SIGNATURE'
                        ? 'Cryptographic signature verification failed against K_service / K_patient Ed25519 keys.'
                        : 'Screenshot or token reuse failed replay protection: single-use challenge nonce was already consumed or mismatched. Generate a fresh challenge nonce to re-verify.'}
                </p>
              )}
            </div>
          ) : (
            <div className="rounded-xl border border-dashed border-slate-700 bg-slate-950/50 p-6 text-center text-xs text-slate-400">
              Click <strong className="text-slate-200">Simulate &amp; Verify Valid SD-JWT</strong>{' '}
              (or paste a Patient Vault QR presentation) to inspect RFC 9901 verification.
            </div>
          )}
        </section>
      </div>
    </div>
  )
}
