"""FastAPI router exposing PS-6 Trustworthy, Causal & Uncertainty-Aware XAI APIs."""

from __future__ import annotations

from threading import Lock
from typing import Any, Literal

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from trust_xai import explain_instance, list_datasets, run_ps6_benchmark

xai_router = APIRouter(prefix="/api/v1/xai", tags=["Trustworthy XAI (PS-6)"])

_BENCHMARK_CACHE: dict[str, Any] | None = None
_BENCHMARK_LOCK = Lock()


class XaiExplainBody(BaseModel):
    dataset_id: str = Field(default="causal_synthetic")
    sample_index: int | None = None
    sample_id: str | None = None
    features: dict[str, float] | None = None
    noise_sigma: float = Field(default=0.08, ge=0.005, le=0.5)
    adversarial_eps: float = Field(default=0.15, ge=0.01, le=0.6)
    bootstrap_runs: int = Field(default=24, ge=8, le=64)
    adaptive_mode: Literal["auto", "shap_heavy", "lime_heavy", "causal_heavy", "balanced", "fixed"] = "auto"


def _resolve_sample_index(dataset_id: str, sample_index: int | None, sample_id: str | None) -> int | None:
    if sample_index is not None:
        return sample_index
    if sample_id:
        for ds in list_datasets():
            if ds["dataset_id"] == dataset_id:
                for idx, preset in enumerate(ds.get("sample_presets", [])):
                    if preset.get("sample_id") == sample_id:
                        return idx
    return 0


def _format_benchmark_for_ui(raw: dict[str, Any]) -> dict[str, Any]:
    """Adapt trust_xai.benchmark output into the frontend XaiBenchmarkResponse contract."""
    by_m = {row["method"]: row for row in raw["methods"]}
    prop = by_m["Adaptive CausalSHAP-LIME (Proposed)"]
    lime = by_m["Standalone LIME"]

    cos_gain_pct = round(100.0 * (prop["cosine_stability"] - lime["cosine_stability"]) / max(lime["cosine_stability"], 1e-6), 2)
    adv_red_pct = round(
        100.0 * (lime["adversarial_shift_pct"] - prop["adversarial_shift_pct"]) / max(lime["adversarial_shift_pct"], 1e-6),
        2,
    )

    ui_methods = [
        {
            "method": row["method"],
            "local_fidelity_r2": float(row.get("local_fidelity_r2", 0.0)),
            "causal_precision_at_3": float(row["causal_precision_at_3"]),
            "spurious_suppression_pct": float(row.get("spurious_suppression_pct", 0.0)),
            "noise_cosine": float(row["cosine_stability"]),
            "noise_spearman": float(row["spearman_stability"]),
            "lipschitz_constant": float(row["lipschitz_constant"]),
            "adversarial_stability": float(row.get("adversarial_stability", 0.0)),
            "mean_uncertainty_width": float(row.get("mean_uncertainty_width", 0.0)),
        }
        for row in raw["methods"]
    ]

    return {
        "summary_kpis": {
            "mean_stability_gain_pct": cos_gain_pct,
            "causal_precision_at_3_pct": round(float(prop["causal_precision_at_3"]) * 100.0, 2),
            "adversarial_drift_reduction_pct": adv_red_pct,
            "benchmark_runtime_ms": float(raw["summary_kpis"]["runtime_ms"]),
        },
        "methods": ui_methods,
        "datasets": [d["dataset_id"] for d in raw["datasets"]],
        "raw_benchmark": raw,
    }


@xai_router.get("/datasets")
def get_xai_datasets() -> dict[str, Any]:
    return {"datasets": list_datasets()}


@xai_router.post("/explain")
def post_xai_explain(body: XaiExplainBody) -> JSONResponse:
    try:
        resolved_idx = _resolve_sample_index(body.dataset_id, body.sample_index, body.sample_id)
        result = explain_instance(
            dataset_id=body.dataset_id,
            sample_index=resolved_idx,
            features=body.features,
            noise_sigma=body.noise_sigma,
            adversarial_eps=body.adversarial_eps,
            bootstrap_runs=body.bootstrap_runs,
            adaptive_mode=body.adaptive_mode,
        )
        return JSONResponse(status_code=200, content=result)
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"error": "INVALID_XAI_REQUEST", "detail": str(exc)})


@xai_router.get("/benchmark")
def get_xai_benchmark() -> dict[str, Any]:
    global _BENCHMARK_CACHE
    with _BENCHMARK_LOCK:
        if _BENCHMARK_CACHE is None:
            _BENCHMARK_CACHE = _format_benchmark_for_ui(run_ps6_benchmark())
        return _BENCHMARK_CACHE


@xai_router.post("/benchmark")
def rerun_xai_benchmark() -> dict[str, Any]:
    global _BENCHMARK_CACHE
    with _BENCHMARK_LOCK:
        _BENCHMARK_CACHE = _format_benchmark_for_ui(run_ps6_benchmark())
        return _BENCHMARK_CACHE
