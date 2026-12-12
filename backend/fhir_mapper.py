"""
AuraGuard v2.0 — ~30-LOC ABDM HL7 FHIR R4 + AI Transparency on FHIR Provenance Mapper (Issue #6)
Wraps a verified InferenceReceipt into an HL7 FHIR R4 Collection Bundle containing:
  1. DiagnosticReport (ABDM NRCES profile + AIAST AI-Assisted security tag)
  2. Provenance (HL7 AI Transparency on FHIR `AI-Provenance`, model_hash, sbom_sha256, EdDSA signature)
"""

from __future__ import annotations

from typing import Any


def build_fhir_bundle(record_id: str, receipt: dict[str, Any]) -> dict[str, Any]:
    """Export an ABDM-aligned HL7 FHIR R4 Bundle (DiagnosticReport + AI Provenance)."""
    report_id = f"diag-{record_id}"
    ai_ref = f"Device/auraguard-ai-{receipt['model_ver']}"
    conclusion = (
        f"AI Triage Flag: {'Arrhythmia Suspected' if receipt['prediction'] == 'ARRHYTHMIA_SUSPECTED' else 'No Arrhythmia Detected'} "
        f"(conf={receipt['confidence']:.2f}, cross-tier={receipt['edge_consistency']})"
    )
    return {
        "resourceType": "Bundle",
        "id": f"bundle-{record_id}",
        "type": "collection",
        "timestamp": receipt["timestamp_utc"],
        "entry": [
            {
                "fullUrl": f"urn:uuid:{report_id}",
                "resource": {
                    "resourceType": "DiagnosticReport",
                    "id": report_id,
                    "meta": {
                        "profile": ["https://nrces.in/ndhm/fhir/r4/StructureDefinition/DiagnosticReportLab"],
                        "security": [{"system": "http://terminology.hl7.org/CodeSystem/v3-ActReason", "code": "AIAST", "display": "Artificial Intelligence Assisted"}],
                    },
                    "status": "final",
                    "category": [{"coding": [{"system": "http://terminology.hl7.org/CodeSystem/v2-0074", "code": "EC", "display": "Electrocardiogram"}]}],
                    "code": {"coding": [{"system": "http://loinc.org", "code": "11524-6", "display": "EKG study"}], "text": f"5s ECG Telemetry Epoch #{receipt['seq']} ({receipt['preprocess_ver']})"},
                    "effectivePeriod": {"start": receipt["window_start_utc"], "end": receipt["window_end_utc"]},
                    "issued": receipt["timestamp_utc"],
                    "conclusion": conclusion,
                },
            },
            {
                "fullUrl": f"urn:uuid:{receipt['fhir_provenance_id']}",
                "resource": {
                    "resourceType": "Provenance",
                    "id": receipt["fhir_provenance_id"],
                    "meta": {"profile": ["http://hl7.org/fhir/uv/aitransparency/StructureDefinition/AI-Provenance"]},
                    "target": [{"reference": f"DiagnosticReport/{report_id}"}],
                    "occurredDateTime": receipt["timestamp_utc"],
                    "recorded": receipt["timestamp_utc"],
                    "reason": [{"coding": [{"system": "http://terminology.hl7.org/CodeSystem/v3-ActReason", "code": "AIAST", "display": "AI-Assisted Diagnostic Inference"}]}],
                    "agent": [
                        {"type": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/provenance-participant-type", "code": "assembler"}]}, "who": {"reference": ai_ref, "display": f"AuraGuard Classifier {receipt['model_ver']} (hash={receipt['model_hash'][:16]}...)"}},
                        {"type": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/provenance-participant-type", "code": "informant"}]}, "who": {"reference": f"Device/{receipt['device_id']}", "display": f"Wearable Edge Sensor {receipt['device_id']}"}},
                    ],
                    "entity": [
                        {"role": "derivation", "what": {"identifier": {"system": "urn:auraguard:merkle-root", "value": receipt["batch_merkle_root"]}, "display": f"ECG Merkle Root + Waveform Hash ({receipt['waveform_hash'][:16]}...)"}},
                        {"role": "source", "what": {"reference": f"DocumentReference/sbom-{receipt['sbom_sha256'][:12]}", "identifier": {"system": "urn:fda-524b:sbom-sha256", "value": receipt["sbom_sha256"]}, "display": f"FDA Sec. 524B Pinned SBOM Digest ({receipt['sbom_sha256'][:16]}...)"}},
                    ],
                    "signature": [{"type": [{"system": "urn:iso-astm:E1762-95:2013", "code": "1.2.840.10065.1.12.1.5", "display": "Verification Signature"}], "when": receipt["timestamp_utc"], "who": {"reference": ai_ref}, "sigFormat": "application/jose+eddsa", "data": receipt["service_signature"]}],
                },
            },
        ],
    }
