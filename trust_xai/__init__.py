"""
AuraGuard PS-6 Trustworthy, Causal, and Uncertainty-Aware Explainable AI Package.
"""

from trust_xai.adaptive_hybrid import explain_instance
from trust_xai.benchmark import run_ps6_benchmark
from trust_xai.datasets import list_datasets

__all__ = [
    "explain_instance",
    "list_datasets",
    "run_ps6_benchmark",
]
