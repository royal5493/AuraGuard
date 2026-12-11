import type { FhirBundle, InferenceReceipt } from '../types/auraguard'

/**
 * Generates an ABDM-aligned HL7 FHIR R4 Bundle combining DiagnosticReport +
 * HL7 AI Transparency on FHIR Provenance (http://hl7.org/fhir/uv/aitransparency/StructureDefinition/AI-Provenance).
 */
export function buildFhirProvenanceBundle(
  recordId: string,
  receipt: InferenceReceipt,
): FhirBundle {
  const reportId = `diag-${recordId}`
  const deviceRef = `Device/${receipt.device_id}`
  const aiDeviceRef = `Device/auraguard-ai-${receipt.model_ver}`
  const sbomDocRef = `DocumentReference/sbom-${receipt.sbom_sha256.slice(0, 12)}`

  return {
    resourceType: 'Bundle',
    id: `bundle-${recordId}`,
    type: 'collection',
    timestamp: receipt.timestamp_utc,
    entry: [
      {
        fullUrl: `urn:uuid:${reportId}`,
        resource: {
          resourceType: 'DiagnosticReport',
          id: reportId,
          meta: {
            profile: ['https://nrces.in/ndhm/fhir/r4/StructureDefinition/DiagnosticReportLab'],
            security: [
              {
                system: 'http://terminology.hl7.org/CodeSystem/v3-ActReason',
                code: 'AIAST',
                display: 'Artificial Intelligence Assisted',
              },
            ],
          },
          status: 'final',
          category: [
            {
              coding: [
                {
                  system: 'http://terminology.hl7.org/CodeSystem/v2-0074',
                  code: 'EC',
                  display: 'Electrocardiogram',
                },
              ],
            },
          ],
          code: {
            coding: [
              {
                system: 'http://loinc.org',
                code: '11524-6',
                display: 'EKG study',
              },
            ],
            text: `5s ECG Telemetry Epoch #${receipt.seq} (${receipt.preprocess_ver})`,
          },
          effectivePeriod: {
            start: receipt.window_start_utc,
            end: receipt.window_end_utc,
          },
          issued: receipt.timestamp_utc,
          conclusion:
            receipt.prediction === 'ARRHYTHMIA_SUSPECTED'
              ? `AI Triage Flag: Arrhythmia Suspected (conf=${receipt.confidence.toFixed(2)}, cross-tier=${receipt.edge_consistency})`
              : `AI Triage Flag: No Arrhythmia Detected (conf=${receipt.confidence.toFixed(2)}, cross-tier=${receipt.edge_consistency})`,
        },
      },
      {
        fullUrl: `urn:uuid:${receipt.fhir_provenance_id}`,
        resource: {
          resourceType: 'Provenance',
          id: receipt.fhir_provenance_id,
          meta: {
            profile: [
              'http://hl7.org/fhir/uv/aitransparency/StructureDefinition/AI-Provenance',
            ],
          },
          target: [{ reference: `DiagnosticReport/${reportId}` }],
          occurredDateTime: receipt.timestamp_utc,
          recorded: receipt.timestamp_utc,
          reason: [
            {
              coding: [
                {
                  system: 'http://terminology.hl7.org/CodeSystem/v3-ActReason',
                  code: 'AIAST',
                  display: 'AI-Assisted Diagnostic Inference',
                },
              ],
            },
          ],
          agent: [
            {
              type: {
                coding: [
                  {
                    system: 'http://terminology.hl7.org/CodeSystem/provenance-participant-type',
                    code: 'assembler',
                  },
                ],
              },
              who: {
                reference: aiDeviceRef,
                display: `AuraGuard Classifier ${receipt.model_ver} (hash=${receipt.model_hash.slice(0, 16)}...)`,
              },
            },
            {
              type: {
                coding: [
                  {
                    system: 'http://terminology.hl7.org/CodeSystem/provenance-participant-type',
                    code: 'informant',
                  },
                ],
              },
              who: {
                reference: deviceRef,
                display: `Wearable Edge Sensor ${receipt.device_id}`,
              },
            },
          ],
          entity: [
            {
              role: 'derivation',
              what: {
                identifier: {
                  system: 'urn:auraguard:merkle-root',
                  value: receipt.batch_merkle_root,
                },
                display: `ECG Merkle Root + Waveform Hash (${receipt.waveform_hash.slice(0, 16)}...)`,
              },
            },
            {
              role: 'source',
              what: {
                reference: sbomDocRef,
                identifier: {
                  system: 'urn:fda-524b:sbom-sha256',
                  value: receipt.sbom_sha256,
                },
                display: `FDA Sec. 524B Pinned SBOM Digest (${receipt.sbom_sha256.slice(0, 16)}...)`,
              },
            },
          ],
          signature: [
            {
              type: [
                {
                  system: 'urn:iso-astm:E1762-95:2013',
                  code: '1.2.840.10065.1.12.1.5',
                  display: 'Verification Signature',
                },
              ],
              when: receipt.timestamp_utc,
              who: { reference: aiDeviceRef },
              sigFormat: 'application/jose+eddsa',
              data: receipt.service_signature,
            },
          ],
        },
      },
    ],
  }
}
