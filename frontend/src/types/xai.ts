export type XaiReliabilityTier = 'HIGH' | 'MEDIUM' | 'LOW'

export type XaiAdaptiveMode = 'auto' | 'shap_heavy' | 'lime_heavy'

export type XaiCausalEdgeType = 'causal' | 'spurious' | 'confounding'

export type XaiCausalNode =
  | string
  | {
      id: string
      label?: string
      role?: string
    }

export interface XaiSamplePreset {
  sample_id: string
  label: string
  features: Record<string, number>
}

export interface XaiDatasetMeta {
  dataset_id: string
  name: string
  description: string
  feature_names: string[]
  sample_presets: XaiSamplePreset[]
}

export interface XaiFeatureAttribution {
  name: string
  value: number
  shap_score: number
  lime_score: number
  hybrid_score: number
  causal_effect: number
  is_causal_driver: boolean
  is_spurious_proxy: boolean
  ci_low: number
  ci_high: number
  std_err: number
}

export interface XaiAdaptiveWeights {
  alpha_shap: number
  beta_lime: number
  gamma_causal: number
  local_r2: number
  adaptation_reason: string
}

export interface XaiCausalEdge {
  source: string
  target: string
  strength: number
  type: XaiCausalEdgeType
}

export interface XaiCausalGraph {
  nodes: XaiCausalNode[]
  edges: XaiCausalEdge[]
  causal_assumptions: string | string[]
  limitations: string | string[]
}

export interface XaiStabilityMetrics {
  noise_sigma: number
  cosine_hybrid: number
  cosine_shap: number
  cosine_lime: number
  spearman_hybrid: number
  spearman_shap: number
  spearman_lime: number
  top3_jaccard_hybrid: number
  top3_jaccard_lime: number
  lipschitz_hybrid: number
  lipschitz_lime: number
}

export interface XaiAdversarialRobustness {
  eps: number
  attack_type: string
  prediction_flip_clean_vs_adv: boolean
  shap_shift_pct: number
  lime_shift_pct: number
  hybrid_shift_pct: number
  fooling_detected: boolean
  summary: string
}

export interface XaiExplainResponse {
  dataset_id: string
  model_name: string
  prediction_label: string
  prediction_prob: number
  conformal_uncertainty: number
  reliability_tier: XaiReliabilityTier
  adaptive_weights: XaiAdaptiveWeights
  features: XaiFeatureAttribution[]
  causal_graph: XaiCausalGraph
  stability_metrics: XaiStabilityMetrics
  adversarial_robustness: XaiAdversarialRobustness
  latency_ms: number
}

export interface XaiBenchmarkSummaryKpis {
  mean_stability_gain_pct: number
  causal_precision_at_3_pct: number
  adversarial_drift_reduction_pct: number
  benchmark_runtime_ms: number
}

export interface XaiBenchmarkMethodRow {
  method: string
  local_fidelity_r2: number
  causal_precision_at_3: number
  spurious_suppression_pct: number
  noise_cosine: number
  noise_spearman: number
  lipschitz_constant: number
  adversarial_stability: number
  mean_uncertainty_width: number
}

export interface XaiBenchmarkResponse {
  summary_kpis: XaiBenchmarkSummaryKpis
  methods: XaiBenchmarkMethodRow[]
  datasets: string[]
}

export interface XaiExplainRequest {
  dataset_id: string
  sample_id?: string
  features: Record<string, number>
  noise_sigma: number
  adversarial_eps: number
  adaptive_mode: XaiAdaptiveMode
}
