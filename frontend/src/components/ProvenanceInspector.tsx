import { useMemo, useState } from 'react'
import { Check, Copy, Download, FileCode2, ShieldCheck } from 'lucide-react'
import type { FhirBundle, InferenceReceipt } from '../types/auraguard'
import { buildFhirProvenanceBundle } from '../utils/fhirBuilder'

interface ProvenanceInspectorProps {
  recordId: string
  receipt: InferenceReceipt
  liveFhirBundle: FhirBundle | null
  focusedSampleIdx: number | null
  onSelectSampleIdx: (idx: number) => void
}

export function ProvenanceInspector({
  recordId,
  receipt,
  liveFhirBundle,
  focusedSampleIdx,
  onSelectSampleIdx,
}: ProvenanceInspectorProps) {
  const [activeSubTab, setActiveSubTab] = useState<'RECEIPT' | 'FHIR'>('RECEIPT')
  const [copied, setCopied] = useState(false)

  const fhirBundle = useMemo(
    () => liveFhirBundle ?? buildFhirProvenanceBundle(recordId, receipt),
    [liveFhirBundle, recordId, receipt],
  )

  const jsonPreview = useMemo(
    () =>
      JSON.stringify(activeSubTab === 'RECEIPT' ? receipt : fhirBundle, null, 2),
    [activeSubTab, receipt, fhirBundle],
  )

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(jsonPreview)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1600)
    } catch {
      setCopied(false)
    }
  }

  function handleDownload() {
    const blob = new Blob([jsonPreview], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download =
      activeSubTab === 'RECEIPT'
        ? `${receipt.inference_id}_receipt.json`
        : `${recordId}_fhir_provenance.json`
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <section
      aria-label="Verifiable Inference Receipt and HL7 FHIR Provenance Inspector"
      className="flex flex-col rounded-xl border border-slate-800 bg-slate-900/75 p-4 shadow-sm"
    >
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-teal-400" aria-hidden="true" />
          <h2 className="text-sm font-semibold text-slate-100">
            AI Provenance &amp; Regulatory Audit
          </h2>
        </div>

        <div className="flex items-center gap-1 rounded-lg border border-slate-800 bg-slate-950 p-1">
          <button
            type="button"
            onClick={() => setActiveSubTab('RECEIPT')}
            className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
              activeSubTab === 'RECEIPT'
                ? 'bg-teal-600 text-white'
                : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            Inference Receipt
          </button>
          <button
            type="button"
            onClick={() => setActiveSubTab('FHIR')}
            className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-xs font-medium transition ${
              activeSubTab === 'FHIR'
                ? 'bg-teal-600 text-white'
                : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            <FileCode2 className="h-3.5 w-3.5" aria-hidden="true" />
            HL7 FHIR Provenance
          </button>
        </div>
      </div>

      {activeSubTab === 'RECEIPT' ? (
        <div className="space-y-3 text-xs">
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            <div className="rounded-lg border border-slate-800 bg-slate-950/75 p-2.5">
              <div className="text-[11px] uppercase tracking-wide text-slate-400">
                Pinned Model &amp; Hash
              </div>
              <div className="mt-0.5 font-mono font-semibold text-slate-100">
                {receipt.model_ver}
              </div>
              <div className="mt-0.5 truncate font-mono text-[11px] text-teal-300">
                {receipt.model_hash}
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/75 p-2.5">
              <div className="text-[11px] uppercase tracking-wide text-slate-400">
                FDA Sec. 524B SBOM Digest
              </div>
              <div className="mt-0.5 font-mono font-semibold text-slate-100">
                sbom_sha256 (SCITT-pinned)
              </div>
              <div className="mt-0.5 truncate font-mono text-[11px] text-teal-300">
                {receipt.sbom_sha256}
              </div>
            </div>
          </div>

          <div className="rounded-lg border border-slate-800 bg-slate-950/75 p-2.5">
            <div className="mb-1.5 flex items-center justify-between">
              <span className="text-[11px] uppercase tracking-wide text-slate-400">
                EXGnet Attribution R-Peak Indices (Click to Highlight)
              </span>
              <span className="font-mono text-[11px] text-slate-400">
                FHIR ID: {receipt.fhir_provenance_id}
              </span>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {receipt.attribution_indices.map((idx) => {
                const active = focusedSampleIdx === idx
                return (
                  <button
                    key={idx}
                    type="button"
                    onClick={() => onSelectSampleIdx(idx)}
                    className={`rounded-md border px-2 py-1 font-mono text-xs transition ${
                      active
                        ? 'border-rose-400 bg-rose-500/20 text-rose-200'
                        : 'border-slate-700 bg-slate-900 text-teal-300 hover:border-teal-500/60'
                    }`}
                  >
                    sample[{idx}] ({(idx / 360).toFixed(2)}s)
                  </button>
                )
              })}
            </div>
          </div>

          <div className="rounded-lg border border-slate-800 bg-slate-950/75 p-2.5 font-mono text-[11px] text-slate-300">
            <div className="flex justify-between gap-2">
              <span className="text-slate-400">waveform_hash:</span>
              <span className="truncate text-slate-200">{receipt.waveform_hash}</span>
            </div>
            <div className="mt-1 flex justify-between gap-2">
              <span className="text-slate-400">batch_merkle_root:</span>
              <span className="truncate text-slate-200">{receipt.batch_merkle_root}</span>
            </div>
            <div className="mt-1 flex justify-between gap-2">
              <span className="text-slate-400">receipt_hash:</span>
              <span className="truncate text-emerald-300">{receipt.receipt_hash}</span>
            </div>
            <div className="mt-1 flex justify-between gap-2">
              <span className="text-slate-400">K_service_sig (EdDSA):</span>
              <span className="truncate text-emerald-300">{receipt.service_signature}</span>
            </div>
          </div>
        </div>
      ) : (
        <div className="space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-teal-500/30 bg-teal-950/30 px-3 py-2 text-xs">
            <span className="text-teal-200">
              ABDM HL7 FHIR R4 Bundle · <code className="font-mono">AI-Provenance</code> (
              <code className="font-mono">AIAST</code>)
            </span>
            <span className="font-mono text-[11px] text-teal-300">
              GET /api/v1/records/{recordId}/fhir
            </span>
          </div>
        </div>
      )}

      {/* Raw JSON Preview + Actions */}
      <div className="mt-3 flex items-center justify-between">
        <span className="font-mono text-[11px] text-slate-400">
          {activeSubTab === 'RECEIPT'
            ? 'Canonical JSON Receipt (Contract 2)'
            : 'HL7 AI Transparency on FHIR Bundle'}
        </span>
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={handleCopy}
            className="inline-flex min-h-[32px] items-center gap-1 rounded-md border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs text-slate-200 transition hover:bg-slate-700"
          >
            {copied ? (
              <>
                <Check className="h-3.5 w-3.5 text-emerald-400" aria-hidden="true" />
                Copied
              </>
            ) : (
              <>
                <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                Copy JSON
              </>
            )}
          </button>
          <button
            type="button"
            onClick={handleDownload}
            className="inline-flex min-h-[32px] items-center gap-1 rounded-md border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs text-slate-200 transition hover:bg-slate-700"
          >
            <Download className="h-3.5 w-3.5" aria-hidden="true" />
            Export
          </button>
        </div>
      </div>

      <pre className="mt-2 max-h-[210px] overflow-auto rounded-lg border border-slate-800 bg-slate-950 p-3 font-mono text-[11px] leading-relaxed text-slate-300">
        {jsonPreview}
      </pre>
    </section>
  )
}
