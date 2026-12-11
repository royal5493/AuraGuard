import { useEffect, useRef, useState } from 'react'
import { CheckCircle2, RefreshCw, ScanLine, ShieldAlert, ShieldCheck } from 'lucide-react'
import type { ChallengeResponse, VerifyResponse } from '../types/auraguard'
import { buildMockSdJwtPresentation, verifyMockSdJwtPresentation } from '../utils/sdJwtClient'

interface ThirdPartyVerifierProps {
  challenge: ChallengeResponse
  onRefreshChallenge: () => void
  initialVp: string
  connectionMode: 'DEMO_SIM' | 'LIVE_WS'
}

export function ThirdPartyVerifier({
  challenge,
  onRefreshChallenge,
  initialVp,
  connectionMode,
}: ThirdPartyVerifierProps) {
  const [vpInput, setVpInput] = useState(initialVp)
  const [result, setResult] = useState<VerifyResponse | null>(null)
  const [isScanning, setIsScanning] = useState(false)
  const [scanError, setScanError] = useState<string | null>(null)
  const usedNoncesRef = useRef<Set<string>>(new Set())

  useEffect(() => {
    if (initialVp) {
      setVpInput(initialVp)
    }
  }, [initialVp])

  async function handleVerify(tokenOverride?: string) {
    const token = (tokenOverride ?? vpInput).trim()
    if (!token) return

    if (connectionMode === 'LIVE_WS') {
      try {
        const resp = await fetch('/api/v1/verify', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            vp: token,
            nonce: challenge.nonce,
            aud: challenge.aud,
          }),
        })
        const data = (await resp.json()) as VerifyResponse
        setResult(data)
        return
      } catch {
        // Fall back to deterministic pure-TS RFC 9901 verifier
      }
    }

    const res = await verifyMockSdJwtPresentation(
      token,
      challenge.nonce,
      challenge.aud,
      usedNoncesRef.current,
    )
    setResult(res)
  }

  async function handleLoadSampleVp() {
    const sample = await buildMockSdJwtPresentation(
      'rec-0014',
      'NO_ARRHYTHMIA_DETECTED',
      '18:20:00–18:20:05 UTC',
      'auraguard-rf-v1.0',
      challenge.nonce,
      challenge.aud,
    )
    setVpInput(sample.sd_jwt_compact)
    await handleVerify(sample.sd_jwt_compact)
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
          try {
            const parsedUrl = new URL(decodedText)
            const vpParam = parsedUrl.searchParams.get('vp')
            if (vpParam) extracted = vpParam
          } catch {
            // Raw compact SD-JWT token scanned directly
          }
          setVpInput(extracted)
          void handleVerify(extracted)
          void scanner.stop().finally(() => setIsScanning(false))
        },
        () => {},
      )
    } catch {
      setScanError(
        'Camera unavailable or blocked on this origin — use "Simulate / Load Valid SD-JWT" or paste the ?vp= token below.',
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
            onClick={() => {
              onRefreshChallenge()
              setResult(null)
            }}
            className="inline-flex min-h-[38px] items-center gap-1.5 rounded-lg border border-teal-500/50 bg-teal-950/50 px-3 py-1.5 text-xs font-semibold text-teal-200 transition hover:bg-teal-900/60"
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
                onClick={handleLoadSampleVp}
                className="inline-flex min-h-[36px] items-center gap-1.5 rounded-lg bg-teal-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-teal-500"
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
              onClick={() => handleVerify()}
              className="inline-flex min-h-[40px] items-center gap-1.5 rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white transition hover:bg-emerald-500"
            >
              <ShieldCheck className="h-4 w-4" aria-hidden="true" />
              Verify Presentation (Re-click Tests Replay)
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
                  Screenshot or token reuse failed replay protection: single-use challenge nonce
                  was already consumed or mismatched. Generate a fresh challenge nonce to re-verify.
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
