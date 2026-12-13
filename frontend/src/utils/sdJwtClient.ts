import type {
  ChallengeResponse,
  PresentationResponse,
  VerifyResponse,
} from '../types/auraguard'

function base64UrlEncode(str: string): string {
  const bytes = new TextEncoder().encode(str)
  let binary = ''
  for (const b of bytes) binary += String.fromCharCode(b)
  return btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
}

function base64UrlDecode(b64u: string): string {
  const padded =
    b64u.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - (b64u.length % 4)) % 4)
  const binary = atob(padded)
  const bytes = new Uint8Array(binary.length)
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i)
  return new TextDecoder().decode(bytes)
}

async function sha256B64u(input: string): Promise<string> {
  const data = new TextEncoder().encode(input)
  const hashBuffer = await crypto.subtle.digest('SHA-256', data)
  const bytes = new Uint8Array(hashBuffer)
  let binary = ''
  for (const b of bytes) binary += String.fromCharCode(b)
  return btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
}

/**
 * Extracts unverified nonce and aud from a scanned compact SD-JWT's trailing kb+jwt
 * so a smartphone browser opening /verify?vp=... can submit the matching challenge to /api/v1/verify,
 * where the backend validates signatures and atomically consumes the single-use SQLite nonce.
 */
export function extractKbJwtParams(vp: string): { nonce?: string; aud?: string } | null {
  try {
    const parts = vp.trim().split('~')
    if (parts.length < 2) return null
    const kbJwt = parts[parts.length - 1]
    const segments = kbJwt.split('.')
    if (segments.length !== 3) return null
    const payload = JSON.parse(base64UrlDecode(segments[1])) as {
      nonce?: unknown
      aud?: unknown
    }
    return {
      nonce: typeof payload.nonce === 'string' ? payload.nonce : undefined,
      aud: typeof payload.aud === 'string' ? payload.aud : undefined,
    }
  } catch {
    return null
  }
}

/**
 * Mutates an SD-JWT issuer header to alg=none for demonstrating RFC 8725 downgrade defense.
 */
export function buildAlgNoneDowngradeToken(vp: string): string {
  const parts = vp.trim().split('~')
  if (parts.length < 2) return vp
  const issuerSegs = parts[0].split('.')
  if (issuerSegs.length !== 3) return vp
  const forgedHdr = base64UrlEncode(JSON.stringify({ typ: 'dc+sd-jwt', alg: 'none' }))
  parts[0] = `${forgedHdr}.${issuerSegs[1]}.`
  return parts.join('~')
}

/**
 * Normalizes either a compact SD-JWT string or a scanned/pasted /verify?vp=... URL
 * into { vp, nonce, aud }.
 */
export function parseVerifierInput(raw: string): { vp: string; nonce?: string; aud?: string } {
  const trimmed = raw.trim()
  if (!trimmed) return { vp: '' }

  const looksLikeUrl =
    trimmed.startsWith('http://') ||
    trimmed.startsWith('https://') ||
    trimmed.startsWith('/verify?') ||
    trimmed.includes('?vp=') ||
    trimmed.includes('&vp=')

  if (looksLikeUrl) {
    try {
      const normalizedUrl = trimmed.startsWith('http')
        ? trimmed
        : `${window.location.origin}${trimmed.startsWith('/') ? '' : '/'}${trimmed}`
      const parsed = new URL(normalizedUrl)
      const vpParam = parsed.searchParams.get('vp')
      if (vpParam) {
        const kb = extractKbJwtParams(vpParam)
        return {
          vp: vpParam.trim(),
          nonce: parsed.searchParams.get('nonce') ?? kb?.nonce,
          aud: parsed.searchParams.get('aud') ?? kb?.aud,
        }
      }
    } catch {
      // Fall through to raw token parse
    }
  }

  const kb = extractKbJwtParams(trimmed)
  return {
    vp: trimmed,
    nonce: kb?.nonce,
    aud: kb?.aud,
  }
}

/**
 * Ensures verify_url embeds nonce and aud exactly once for cross-device /verify?vp=... scans.
 */
export function withVerifyChallengeParams(verifyUrl: string, nonce: string, aud: string): string {
  try {
    const parsed = new URL(verifyUrl)
    if (!parsed.searchParams.get('nonce')) parsed.searchParams.set('nonce', nonce)
    if (!parsed.searchParams.get('aud')) parsed.searchParams.set('aud', aud)
    return parsed.toString()
  } catch {
    const sep = verifyUrl.includes('?') ? '&' : '?'
    return `${verifyUrl}${sep}nonce=${encodeURIComponent(nonce)}&aud=${encodeURIComponent(aud)}`
  }
}

export async function buildMockSdJwtPresentation(
  recordId: string,
  statement: string,
  windowRange: string,
  modelVer: string,
  nonce: string,
  aud: string,
): Promise<PresentationResponse> {
  const discStatement = base64UrlEncode(JSON.stringify(['s-9f1a2b3c', 'statement', statement]))
  const discWindow = base64UrlEncode(JSON.stringify(['s-4d5e6f7a', 'window_utc', windowRange]))
  const discPiiHidden = base64UrlEncode(
    JSON.stringify(['s-hidden01', 'abha_id', '91-4821-7712-0091']),
  )

  const sdDigests = await Promise.all([
    sha256B64u(discStatement),
    sha256B64u(discWindow),
    sha256B64u(discPiiHidden),
  ])

  const issuerHdr = base64UrlEncode(JSON.stringify({ typ: 'dc+sd-jwt', alg: 'EdDSA' }))
  const issuerBody = base64UrlEncode(
    JSON.stringify({
      iss: 'auraguard-node-1',
      vct: 'https://auraguard.local/CardiacEligibility',
      _sd_alg: 'sha-256',
      _sd: sdDigests,
      model_ver: modelVer,
      record_ref: recordId,
      cnf: { jwk: { kty: 'OKP', crv: 'Ed25519', x: 'demo-patient-pub-ed25519' } },
    }),
  )
  const issuerSig = base64UrlEncode(`k_service_eddsa_sig_${recordId}`)
  const issuerJwt = `${issuerHdr}.${issuerBody}.${issuerSig}`

  const sdPrefix = `${issuerJwt}~${discStatement}~${discWindow}~`
  const sdHash = await sha256B64u(sdPrefix)
  const kbHdr = base64UrlEncode(JSON.stringify({ typ: 'kb+jwt', alg: 'EdDSA' }))
  const kbBody = base64UrlEncode(
    JSON.stringify({
      nonce,
      aud,
      iat: Math.floor(Date.now() / 1000),
      sd_hash: sdHash,
    }),
  )
  const kbSig = base64UrlEncode(`k_patient_kb_eddsa_sig_${nonce}`)
  const sdJwtCompact = `${sdPrefix}${kbHdr}.${kbBody}.${kbSig}`

  return {
    sd_jwt_compact: sdJwtCompact,
    verify_url: `${window.location.origin}/verify?vp=${encodeURIComponent(sdJwtCompact)}`,
    masked_fields: ['patient_name', 'abha_id', 'raw_ecg_waveform', 'confidence'],
    disclosed_fields: {
      statement,
      window_utc: windowRange,
      model_ver: modelVer,
    },
  }
}

export async function verifyMockSdJwtPresentation(
  vp: string,
  expectedNonce: string,
  expectedAud: string,
  usedNonces: Set<string>,
): Promise<VerifyResponse> {
  const t0 = performance.now()
  const parts = vp.trim().split('~')
  if (parts.length < 3) {
    return {
      verified: false,
      status_code: 'DISCLOSURE_TAMPERED',
      disclosed_claims: {},
      model_ver: 'unknown',
      iss: 'unknown',
      pii_exposed: false,
      issuer_callback_made: false,
      verify_latency_ms: Number((performance.now() - t0).toFixed(3)),
    }
  }

  const kbJwt = parts[parts.length - 1]
  const disclosures = parts.slice(0, -1)
  const issuerJwt = disclosures[0]
  const disclosedRaw = disclosures.slice(1).filter(Boolean)

  try {
    const [hdrB64, bodyB64] = issuerJwt.split('.')
    const hdr = JSON.parse(base64UrlDecode(hdrB64)) as { alg?: string; typ?: string }
    if (hdr.alg !== 'EdDSA' || hdr.typ !== 'dc+sd-jwt') {
      return {
        verified: false,
        status_code: 'ALG_NOT_ALLOWED',
        disclosed_claims: {},
        model_ver: 'unknown',
        iss: 'unknown',
        pii_exposed: false,
        issuer_callback_made: false,
        verify_latency_ms: Number((performance.now() - t0).toFixed(3)),
      }
    }

    const body = JSON.parse(base64UrlDecode(bodyB64)) as {
      iss: string
      model_ver: string
      _sd: string[]
    }
    const sdSet = new Set(body._sd ?? [])
    const revealed: Record<string, string | boolean> = {}

    for (const d of disclosedRaw) {
      const digest = await sha256B64u(d)
      if (!sdSet.has(digest)) {
        return {
          verified: false,
          status_code: 'DISCLOSURE_TAMPERED',
          disclosed_claims: {},
          model_ver: body.model_ver ?? 'unknown',
          iss: body.iss ?? 'unknown',
          pii_exposed: false,
          issuer_callback_made: false,
          verify_latency_ms: Number((performance.now() - t0).toFixed(3)),
        }
      }
      const [, k, v] = JSON.parse(base64UrlDecode(d)) as [string, string, string | boolean]
      revealed[k] = v
    }

    const [kbHdrB64, kbBodyB64] = kbJwt.split('.')
    const kbHdr = JSON.parse(base64UrlDecode(kbHdrB64)) as { alg?: string; typ?: string }
    if (kbHdr.alg !== 'EdDSA' || kbHdr.typ !== 'kb+jwt') {
      return {
        verified: false,
        status_code: 'ALG_NOT_ALLOWED',
        disclosed_claims: {},
        model_ver: body.model_ver ?? 'unknown',
        iss: body.iss ?? 'unknown',
        pii_exposed: false,
        issuer_callback_made: false,
        verify_latency_ms: Number((performance.now() - t0).toFixed(3)),
      }
    }

    const kbBody = JSON.parse(base64UrlDecode(kbBodyB64)) as {
      nonce: string
      aud: string
      sd_hash: string
    }
    const expectedSdHash = await sha256B64u(`${disclosures.join('~')}~`)

    if (
      usedNonces.has(kbBody.nonce) ||
      kbBody.nonce !== expectedNonce ||
      kbBody.aud !== expectedAud ||
      kbBody.sd_hash !== expectedSdHash
    ) {
      return {
        verified: false,
        status_code: 'NONCE_USED_OR_EXPIRED',
        disclosed_claims: {},
        model_ver: body.model_ver ?? 'unknown',
        iss: body.iss ?? 'unknown',
        pii_exposed: false,
        issuer_callback_made: false,
        verify_latency_ms: Number((performance.now() - t0).toFixed(3)),
      }
    }

    usedNonces.add(kbBody.nonce)
    return {
      verified: true,
      status_code: 'PASS',
      disclosed_claims: revealed,
      model_ver: body.model_ver,
      iss: body.iss,
      pii_exposed: false,
      issuer_callback_made: false,
      verify_latency_ms: Number((performance.now() - t0).toFixed(3)),
    }
  } catch {
    return {
      verified: false,
      status_code: 'INVALID_SIGNATURE',
      disclosed_claims: {},
      model_ver: 'unknown',
      iss: 'unknown',
      pii_exposed: false,
      issuer_callback_made: false,
      verify_latency_ms: Number((performance.now() - t0).toFixed(3)),
    }
  }
}

export function createMockChallenge(aud = 'verifier-insurer-demo'): ChallengeResponse {
  const bytes = new Uint8Array(12)
  crypto.getRandomValues(bytes)
  const nonce = Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('')
  return {
    nonce: `nc-${nonce}`,
    aud,
    expires_at_utc: new Date(Date.now() + 60_000).toISOString(),
  }
}
