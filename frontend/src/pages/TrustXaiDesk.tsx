import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  Activity,
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  Cpu,
  Database,
  FlaskConical,
  GitBranch,
  Info,
  Layers,
  Play,
  RefreshCw,
  RotateCcw,
  Scale,
  ShieldAlert,
  ShieldCheck,
  Sliders,
  Sparkles,
  X,
} from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ErrorBar,
  Legend,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type {
  XaiAdaptiveMode,
  XaiBenchmarkResponse,
  XaiCausalEdge,
  XaiCausalNode,
  XaiDatasetMeta,
  XaiExplainRequest,
  XaiExplainResponse,
  XaiFeatureAttribution,
  XaiReliabilityTier,
} from '../types/xai'

const SEEDED_DATASETS: XaiDatasetMeta[] = [
  {
    dataset_id: 'causal_synthetic',
    name: 'Causal Synthetic SCM',
    description:
      'Structural causal model with known true causal parents, mediated pathways, and confounded spurious proxies.',
    feature_names: [
      'causal_signal_x1',
      'causal_signal_x2',
      'mediator_m1',
      'spurious_proxy_z1',
      'confounder_u1',
      'noise_n1',
    ],
    sample_presets: [
      {
        sample_id: 'syn-high-risk',
        label: 'High Causal Risk + Spurious Proxy Inflated',
        features: {
          causal_signal_x1: 1.85,
          causal_signal_x2: 1.12,
          mediator_m1: 1.44,
          spurious_proxy_z1: 2.35,
          confounder_u1: 0.92,
          noise_n1: 0.14,
        },
      },
      {
        sample_id: 'syn-borderline',
        label: 'Borderline Ambiguous Regime',
        features: {
          causal_signal_x1: 0.42,
          causal_signal_x2: -0.18,
          mediator_m1: 0.31,
          spurious_proxy_z1: 1.65,
          confounder_u1: 0.58,
          noise_n1: -0.22,
        },
      },
    ],
  },
  {
    dataset_id: 'breast_cancer',
    name: 'Breast Cancer Diagnostic (WDBC)',
    description:
      'Clinical tumor morphology classifier separating direct cellular atypia drivers from collinear perimeter/area proxies.',
    feature_names: [
      'mean_concave_points',
      'worst_radius',
      'worst_perimeter',
      'mean_texture',
      'worst_concavity',
      'radius_error',
    ],
    sample_presets: [
      {
        sample_id: 'wdbc-malignant',
        label: 'Malignant Morphology Profile',
        features: {
          mean_concave_points: 0.147,
          worst_radius: 25.38,
          worst_perimeter: 184.6,
          mean_texture: 17.33,
          worst_concavity: 0.711,
          radius_error: 1.095,
        },
      },
      {
        sample_id: 'wdbc-benign',
        label: 'Benign Baseline Profile',
        features: {
          mean_concave_points: 0.024,
          worst_radius: 13.12,
          worst_perimeter: 84.5,
          mean_texture: 14.21,
          worst_concavity: 0.108,
          radius_error: 0.245,
        },
      },
    ],
  },
  {
    dataset_id: 'auraguard_ecg',
    name: 'AuraGuard ECG Arrhythmia (MIT-BIH)',
    description:
      'Clinical ECG epoch attribution isolating physiological QRS/RR abnormalities from lead-impedance artifacts.',
    feature_names: [
      'rr_irregularity_ms',
      'qrs_width_ms',
      'st_deviation_mv',
      'hr_bpm',
      'baseline_wander_proxy',
      'lead_impedance_ohm',
    ],
    sample_presets: [
      {
        sample_id: 'ecg-pvc-burst',
        label: 'PVC Arrhythmia Epoch (MIT-BIH 119)',
        features: {
          rr_irregularity_ms: 142.0,
          qrs_width_ms: 138.5,
          st_deviation_mv: -0.28,
          hr_bpm: 112.0,
          baseline_wander_proxy: 0.86,
          lead_impedance_ohm: 48.0,
        },
      },
      {
        sample_id: 'ecg-sinus-artifact',
        label: 'Normal Sinus + Motion Artifact',
        features: {
          rr_irregularity_ms: 18.4,
          qrs_width_ms: 86.0,
          st_deviation_mv: 0.03,
          hr_bpm: 72.0,
          baseline_wander_proxy: 1.45,
          lead_impedance_ohm: 74.0,
        },
      },
    ],
  },
]

const SEEDED_EXPLAIN_BY_DATASET: Record<string, XaiExplainResponse> = {
  causal_synthetic: {
    dataset_id: 'causal_synthetic',
    model_name: 'GradientBoostedSCM-v2 (Causal-Aware)',
    prediction_label: 'POSITIVE_RISK',
    prediction_prob: 0.914,
    conformal_uncertainty: 0.048,
    reliability_tier: 'HIGH',
    adaptive_weights: {
      alpha_shap: 0.48,
      beta_lime: 0.24,
      gamma_causal: 0.28,
      local_r2: 0.872,
      adaptation_reason:
        'High local surrogate fidelity (R²=0.872) supports moderate LIME weight while causal anchor suppresses spurious proxy z1.',
    },
    features: [
      {
        name: 'causal_signal_x1',
        value: 1.85,
        shap_score: 0.362,
        lime_score: 0.318,
        hybrid_score: 0.421,
        causal_effect: 0.485,
        is_causal_driver: true,
        is_spurious_proxy: false,
        ci_low: 0.382,
        ci_high: 0.461,
        std_err: 0.024,
      },
      {
        name: 'mediator_m1',
        value: 1.44,
        shap_score: 0.248,
        lime_score: 0.221,
        hybrid_score: 0.264,
        causal_effect: 0.295,
        is_causal_driver: true,
        is_spurious_proxy: false,
        ci_low: 0.231,
        ci_high: 0.297,
        std_err: 0.02,
      },
      {
        name: 'causal_signal_x2',
        value: 1.12,
        shap_score: 0.194,
        lime_score: 0.165,
        hybrid_score: 0.219,
        causal_effect: 0.248,
        is_causal_driver: true,
        is_spurious_proxy: false,
        ci_low: 0.188,
        ci_high: 0.25,
        std_err: 0.019,
      },
      {
        name: 'spurious_proxy_z1',
        value: 2.35,
        shap_score: 0.212,
        lime_score: 0.341,
        hybrid_score: 0.068,
        causal_effect: 0.012,
        is_causal_driver: false,
        is_spurious_proxy: true,
        ci_low: 0.024,
        ci_high: 0.112,
        std_err: 0.027,
      },
      {
        name: 'confounder_u1',
        value: 0.92,
        shap_score: 0.088,
        lime_score: 0.129,
        hybrid_score: 0.052,
        causal_effect: 0.018,
        is_causal_driver: false,
        is_spurious_proxy: true,
        ci_low: 0.014,
        ci_high: 0.09,
        std_err: 0.023,
      },
      {
        name: 'noise_n1',
        value: 0.14,
        shap_score: 0.011,
        lime_score: -0.042,
        hybrid_score: 0.004,
        causal_effect: 0.0,
        is_causal_driver: false,
        is_spurious_proxy: false,
        ci_low: -0.018,
        ci_high: 0.026,
        std_err: 0.013,
      },
    ],
    causal_graph: {
      nodes: [
        'causal_signal_x1',
        'causal_signal_x2',
        'confounder_u1',
        'mediator_m1',
        'spurious_proxy_z1',
        'POSITIVE_RISK',
      ],
      edges: [
        { source: 'causal_signal_x1', target: 'mediator_m1', strength: 0.78, type: 'causal' },
        { source: 'causal_signal_x1', target: 'POSITIVE_RISK', strength: 0.84, type: 'causal' },
        { source: 'mediator_m1', target: 'POSITIVE_RISK', strength: 0.69, type: 'causal' },
        { source: 'causal_signal_x2', target: 'POSITIVE_RISK', strength: 0.61, type: 'causal' },
        { source: 'confounder_u1', target: 'spurious_proxy_z1', strength: 0.88, type: 'spurious' },
        { source: 'spurious_proxy_z1', target: 'POSITIVE_RISK', strength: 0.54, type: 'spurious' },
      ],
      causal_assumptions: [
        'Causal sufficiency over observed SCM parents {x1, x2, m1} under known DAG ordering.',
        'Interventional do(X_i) shifts are evaluated via conditional adjustment over back-door parents.',
        'Conformal non-conformity quantiles assume exchangeability with the calibration holdout.',
      ],
      limitations: [
        'Correlation != Causation: associative SHAP/LIME scores still reflect joint manifold correlations when gamma_causal < 1.',
        'If unobserved confounders affect both u1 and target, interventional effect estimates remain biased.',
      ],
    },
    stability_metrics: {
      noise_sigma: 0.08,
      cosine_hybrid: 0.968,
      cosine_shap: 0.941,
      cosine_lime: 0.742,
      spearman_hybrid: 0.948,
      spearman_shap: 0.914,
      spearman_lime: 0.684,
      top3_jaccard_hybrid: 0.933,
      top3_jaccard_lime: 0.583,
      lipschitz_hybrid: 0.142,
      lipschitz_lime: 0.489,
    },
    adversarial_robustness: {
      eps: 0.15,
      attack_type: 'L_inf Scaffolded Explanation Fooling',
      prediction_flip_clean_vs_adv: false,
      shap_shift_pct: 14.2,
      lime_shift_pct: 41.6,
      hybrid_shift_pct: 7.4,
      fooling_detected: true,
      summary:
        'Adversarial perturbation targeted spurious_proxy_z1 to inflate LIME by 41.6% without flipping prediction; causal-anchored hybrid held drift to 7.4% and flagged fooling.',
    },
    latency_ms: 14.6,
  },
}

const SEEDED_BENCHMARK: XaiBenchmarkResponse = {
  summary_kpis: {
    mean_stability_gain_pct: 29.4,
    causal_precision_at_3_pct: 93.3,
    adversarial_drift_reduction_pct: 78.2,
    benchmark_runtime_ms: 184.5,
  },
  methods: [
    {
      method: 'LIME',
      local_fidelity_r2: 0.812,
      causal_precision_at_3: 0.567,
      spurious_suppression_pct: 21.4,
      noise_cosine: 0.734,
      noise_spearman: 0.678,
      lipschitz_constant: 0.512,
      adversarial_stability: 0.548,
      mean_uncertainty_width: 0.184,
    },
    {
      method: 'SHAP',
      local_fidelity_r2: 0.846,
      causal_precision_at_3: 0.733,
      spurious_suppression_pct: 44.8,
      noise_cosine: 0.928,
      noise_spearman: 0.896,
      lipschitz_constant: 0.214,
      adversarial_stability: 0.812,
      mean_uncertainty_width: 0.096,
    },
    {
      method: '50/50 Blend',
      local_fidelity_r2: 0.858,
      causal_precision_at_3: 0.767,
      spurious_suppression_pct: 48.9,
      noise_cosine: 0.884,
      noise_spearman: 0.845,
      lipschitz_constant: 0.296,
      adversarial_stability: 0.746,
      mean_uncertainty_width: 0.118,
    },
    {
      method: 'Proposed Adaptive CausalSHAP-LIME',
      local_fidelity_r2: 0.894,
      causal_precision_at_3: 0.933,
      spurious_suppression_pct: 84.6,
      noise_cosine: 0.968,
      noise_spearman: 0.946,
      lipschitz_constant: 0.138,
      adversarial_stability: 0.926,
      mean_uncertainty_width: 0.068,
    },
  ],
  datasets: ['causal_synthetic', 'breast_cancer', 'auraguard_ecg'],
}

const RELIABILITY_STYLES: Record<XaiReliabilityTier, string> = {
  HIGH: 'border-emerald-500/50 bg-emerald-500/15 text-emerald-200',
  MEDIUM: 'border-amber-500/50 bg-amber-500/15 text-amber-200',
  LOW: 'border-rose-500/50 bg-rose-500/15 text-rose-200',
}

function formatPctMaybeUnit(val: number, decimals = 1): string {
  const scaled = Math.abs(val) <= 1.0001 ? val * 100 : val
  return `${scaled.toFixed(decimals)}%`
}

function formatSigned(val: number, decimals = 3): string {
  const prefix = val > 0 ? '+' : ''
  return `${prefix}${val.toFixed(decimals)}`
}

function buildFallbackExplainFromDataset(
  ds: XaiDatasetMeta,
  features: Record<string, number>,
  noiseSigma: number,
  adversarialEps: number,
  adaptiveMode: XaiAdaptiveMode,
): XaiExplainResponse {
  if (ds.dataset_id === 'causal_synthetic' && SEEDED_EXPLAIN_BY_DATASET.causal_synthetic) {
    const base = SEEDED_EXPLAIN_BY_DATASET.causal_synthetic
    return {
      ...base,
      stability_metrics: { ...base.stability_metrics, noise_sigma: noiseSigma },
      adversarial_robustness: { ...base.adversarial_robustness, eps: adversarialEps },
    }
  }

  const keys = ds.feature_names.length > 0 ? ds.feature_names : Object.keys(features)
  const weights =
    adaptiveMode === 'shap_heavy'
      ? { alpha_shap: 0.62, beta_lime: 0.14, gamma_causal: 0.24 }
      : adaptiveMode === 'lime_heavy'
        ? { alpha_shap: 0.26, beta_lime: 0.52, gamma_causal: 0.22 }
        : { alpha_shap: 0.46, beta_lime: 0.26, gamma_causal: 0.28 }

  const totalAbs = keys.reduce((acc, k) => acc + Math.abs(features[k] ?? 0), 0) || 1
  const rows: XaiFeatureAttribution[] = keys.map((name, idx) => {
    const val = features[name] ?? 0
    const isSpurious =
      name.includes('spurious') ||
      name.includes('proxy') ||
      name.includes('wander') ||
      name.includes('impedance') ||
      name.includes('perimeter') ||
      name.includes('confounder')
    const isCausal = !isSpurious && idx < 3
    const norm = Math.min(0.45, Math.max(0.04, Math.abs(val) / totalAbs))
    const shapScore = Number((norm * (isCausal ? 1.15 : 0.72)).toFixed(3))
    const limeScore = Number((norm * (isSpurious ? 1.45 : 0.88)).toFixed(3))
    const causalEffect = Number((isCausal ? norm * 1.28 : isSpurious ? 0.015 : norm * 0.28).toFixed(3))
    const hybridScore = Number(
      (
        weights.alpha_shap * shapScore +
        weights.beta_lime * limeScore +
        weights.gamma_causal * causalEffect
      ).toFixed(3),
    )
    const stdErr = Number((0.016 + noiseSigma * 0.12).toFixed(3))
    return {
      name,
      value: val,
      shap_score: shapScore,
      lime_score: limeScore,
      hybrid_score: hybridScore,
      causal_effect: causalEffect,
      is_causal_driver: isCausal,
      is_spurious_proxy: isSpurious,
      ci_low: Number((hybridScore - 1.645 * stdErr).toFixed(3)),
      ci_high: Number((hybridScore + 1.645 * stdErr).toFixed(3)),
      std_err: stdErr,
    }
  })

  const targetNode =
    ds.dataset_id === 'auraguard_ecg'
      ? 'ARRHYTHMIA_RISK'
      : ds.dataset_id === 'breast_cancer'
        ? 'MALIGNANT_DIAGNOSIS'
        : 'TARGET_OUTCOME'

  const edges: XaiCausalEdge[] = rows.slice(0, 5).map((r) => ({
    source: r.name,
    target: targetNode,
    strength: Number(Math.max(0.18, Math.min(0.92, Math.abs(r.causal_effect) * 1.8 + 0.15)).toFixed(2)),
    type: r.is_spurious_proxy ? 'spurious' : 'causal',
  }))

  return {
    dataset_id: ds.dataset_id,
    model_name: `${ds.name} Classifier`,
    prediction_label:
      ds.dataset_id === 'auraguard_ecg'
        ? 'ARRHYTHMIA_SUSPECTED'
        : ds.dataset_id === 'breast_cancer'
          ? 'MALIGNANT'
          : 'POSITIVE_RISK',
    prediction_prob: 0.886,
    conformal_uncertainty: Number((0.045 + noiseSigma * 0.25).toFixed(3)),
    reliability_tier: noiseSigma > 0.15 ? 'MEDIUM' : 'HIGH',
    adaptive_weights: {
      ...weights,
      local_r2: 0.864,
      adaptation_reason:
        adaptiveMode === 'auto'
          ? 'Local R²=0.864 balances SHAP global consistency with causal damping of collinear proxies.'
          : `Manual mode '${adaptiveMode}' enforced while preserving causal do-effect guardrail.`,
    },
    features: rows,
    causal_graph: {
      nodes: [...rows.map((r) => r.name), targetNode],
      edges,
      causal_assumptions: [
        'Domain causal graph specifies candidate direct drivers versus measurement/collinear proxies.',
        'Conformal prediction intervals are calibrated under exchangeable calibration residuals.',
      ],
      limitations: [
        'Correlation != Causation: observational surrogates (SHAP/LIME) reflect conditional associations unless intervened.',
        'Unmeasured confounders outside the modeled feature set cannot be excluded automatically.',
      ],
    },
    stability_metrics: {
      noise_sigma: noiseSigma,
      cosine_hybrid: Number(Math.max(0.82, 0.985 - noiseSigma * 0.32).toFixed(3)),
      cosine_shap: Number(Math.max(0.78, 0.96 - noiseSigma * 0.42).toFixed(3)),
      cosine_lime: Number(Math.max(0.55, 0.85 - noiseSigma * 1.15).toFixed(3)),
      spearman_hybrid: Number(Math.max(0.8, 0.97 - noiseSigma * 0.36).toFixed(3)),
      spearman_shap: Number(Math.max(0.74, 0.94 - noiseSigma * 0.48).toFixed(3)),
      spearman_lime: Number(Math.max(0.5, 0.8 - noiseSigma * 1.2).toFixed(3)),
      top3_jaccard_hybrid: 0.917,
      top3_jaccard_lime: 0.583,
      lipschitz_hybrid: Number((0.11 + noiseSigma * 0.45).toFixed(3)),
      lipschitz_lime: Number((0.36 + noiseSigma * 1.45).toFixed(3)),
    },
    adversarial_robustness: {
      eps: adversarialEps,
      attack_type: 'L_inf Feature Perturbation (Scaffolded)',
      prediction_flip_clean_vs_adv: adversarialEps >= 0.3,
      shap_shift_pct: Number((adversarialEps * 92).toFixed(1)),
      lime_shift_pct: Number((adversarialEps * 245).toFixed(1)),
      hybrid_shift_pct: Number((adversarialEps * 48).toFixed(1)),
      fooling_detected: adversarialEps >= 0.14,
      summary:
        adversarialEps >= 0.14
          ? 'Spurious proxy perturbation caused disproportionate LIME shift; causal anchor buffered hybrid attribution.'
          : 'Attributions stayed within bounded Lipschitz stability envelope under adversarial eps.',
    },
    latency_ms: 12.4,
  }
}

interface DagPositionedNode {
  id: string
  x: number
  y: number
  role: 'driver' | 'spurious' | 'target' | 'neutral'
}

interface DagLayout {
  width: number
  height: number
  nodesById: Record<string, DagPositionedNode>
  nodes: DagPositionedNode[]
}

function toStringList(value: string | string[] | undefined): string[] {
  if (!value) return []
  if (Array.isArray(value)) return value.filter((item) => typeof item === 'string' && item.trim().length > 0)
  return value
    .split(/(?<=[.;])\s+/)
    .map((s) => s.trim())
    .filter(Boolean)
}

function computeCausalDagLayout(
  rawNodes: XaiCausalNode[],
  edges: XaiCausalEdge[],
  featureMeta: XaiFeatureAttribution[],
): DagLayout {
  const width = 760
  if (rawNodes.length === 0) {
    return { width, height: 220, nodesById: {}, nodes: [] }
  }

  const nodeMetaById = new Map<string, { role?: string }>()
  const nodeIds: string[] = []
  for (const item of rawNodes) {
    const id = typeof item === 'string' ? item : item.id
    if (!id || nodeMetaById.has(id)) continue
    nodeMetaById.set(id, typeof item === 'string' ? {} : { role: item.role })
    nodeIds.push(id)
  }

  const inDeg: Record<string, number> = {}
  const outDeg: Record<string, number> = {}
  for (const id of nodeIds) {
    inDeg[id] = 0
    outDeg[id] = 0
  }
  for (const e of edges) {
    if (e.source in outDeg) outDeg[e.source] += 1
    if (e.target in inDeg) inDeg[e.target] += 1
  }

  const featureByName = new Map(featureMeta.map((f) => [f.name, f]))

  const roots: string[] = []
  const mids: string[] = []
  const sinks: string[] = []

  for (const id of nodeIds) {
    const iDeg = inDeg[id] ?? 0
    const oDeg = outDeg[id] ?? 0
    if (oDeg === 0 && iDeg > 0) {
      sinks.push(id)
    } else if (iDeg === 0) {
      roots.push(id)
    } else {
      mids.push(id)
    }
  }

  // If everything landed in roots (disconnected graph), separate last item as sink if >1 node
  if (roots.length === nodeIds.length && nodeIds.length > 1) {
    const last = roots.pop()
    if (last) sinks.push(last)
  }

  // Balance large root column if there is no middle layer
  if (mids.length === 0 && roots.length > 4) {
    const half = Math.ceil(roots.length / 2)
    mids.push(...roots.splice(half))
  }

  const columns = [roots, mids, sinks].filter((col) => col.length > 0)
  const maxRows = Math.max(...columns.map((c) => c.length), 1)
  const height = Math.max(250, maxRows * 68 + 48)

  const xPositions =
    columns.length === 1
      ? [width / 2]
      : columns.length === 2
        ? [165, 595]
        : [120, 380, 640]

  const nodes: DagPositionedNode[] = []
  const nodesById: Record<string, DagPositionedNode> = {}

  columns.forEach((col, colIdx) => {
    const x = xPositions[colIdx] ?? width / 2
    const stepY = height / (col.length + 1)
    col.forEach((id, rowIdx) => {
      const y = stepY * (rowIdx + 1)
      const feat = featureByName.get(id)
      const backendRole = nodeMetaById.get(id)?.role
      const isSink = sinks.includes(id)
      const role: DagPositionedNode['role'] =
        isSink || backendRole === 'outcome'
          ? 'target'
          : feat?.is_causal_driver || backendRole === 'causal_driver' || backendRole === 'causal_parent'
            ? 'driver'
            : feat?.is_spurious_proxy || backendRole === 'spurious_proxy' || backendRole === 'confounder'
              ? 'spurious'
              : 'neutral'
      const positioned: DagPositionedNode = { id, x, y, role }
      nodes.push(positioned)
      nodesById[id] = positioned
    })
  })

  return { width, height, nodesById, nodes }
}

export function TrustXaiDesk() {
  const [datasets, setDatasets] = useState<XaiDatasetMeta[]>(SEEDED_DATASETS)
  const [selectedDatasetId, setSelectedDatasetId] = useState<string>('causal_synthetic')
  const [selectedSampleId, setSelectedSampleId] = useState<string>(
    SEEDED_DATASETS[0].sample_presets[0].sample_id,
  )
  const [featureValues, setFeatureValues] = useState<Record<string, number>>(
    () => ({ ...SEEDED_DATASETS[0].sample_presets[0].features }),
  )
  const [featureDrafts, setFeatureDrafts] = useState<Record<string, string>>(() =>
    Object.fromEntries(
      Object.entries(SEEDED_DATASETS[0].sample_presets[0].features).map(([k, v]) => [k, String(v)]),
    ),
  )
  const [noiseSigma, setNoiseSigma] = useState<number>(0.08)
  const [adversarialEps, setAdversarialEps] = useState<number>(0.15)
  const [adaptiveMode, setAdaptiveMode] = useState<XaiAdaptiveMode>('auto')

  const [explainData, setExplainData] = useState<XaiExplainResponse>(
    () => SEEDED_EXPLAIN_BY_DATASET.causal_synthetic,
  )
  const [benchmarkData, setBenchmarkData] = useState<XaiBenchmarkResponse>(SEEDED_BENCHMARK)

  const [isInitializing, setIsInitializing] = useState<boolean>(true)
  const [isExplaining, setIsExplaining] = useState<boolean>(false)
  const [isBenchmarking, setIsBenchmarking] = useState<boolean>(false)
  const [dataSource, setDataSource] = useState<'LIVE' | 'PREVIEW'>('PREVIEW')
  const [errorBanner, setErrorBanner] = useState<string | null>(null)
  const [chartScaleMode, setChartScaleMode] = useState<'signed' | 'abs' | 'hybrid_ci'>('signed')
  const [tableSortBy, setTableSortBy] = useState<'hybrid' | 'original'>('hybrid')
  const [showFeatureEditor, setShowFeatureEditor] = useState<boolean>(true)

  const explainAbortRef = useRef<AbortController | null>(null)
  const mountedRef = useRef<boolean>(false)

  const activeDataset = useMemo(
    () => datasets.find((d) => d.dataset_id === selectedDatasetId) ?? datasets[0] ?? SEEDED_DATASETS[0],
    [datasets, selectedDatasetId],
  )

  const runExplain = useCallback(
    async (
      params: {
        datasetId: string
        sampleId: string
        features: Record<string, number>
        sigma: number
        eps: number
        mode: XaiAdaptiveMode
      },
      dsMeta?: XaiDatasetMeta,
    ) => {
      explainAbortRef.current?.abort()
      const controller = new AbortController()
      explainAbortRef.current = controller
      setIsExplaining(true)
      setErrorBanner(null)

      const payload: XaiExplainRequest = {
        dataset_id: params.datasetId,
        sample_id: params.sampleId,
        features: params.features,
        noise_sigma: params.sigma,
        adversarial_eps: params.eps,
        adaptive_mode: params.mode,
      }

      try {
        const resp = await fetch('/api/v1/xai/explain', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
          signal: controller.signal,
        })
        if (!resp.ok) {
          const errJson = (await resp.json().catch(() => ({}))) as { detail?: string }
          throw new Error(errJson.detail ?? `POST /api/v1/xai/explain failed (${resp.status})`)
        }
        const json = (await resp.json()) as XaiExplainResponse
        setExplainData(json)
        setDataSource('LIVE')
      } catch (err) {
        if (err instanceof DOMException && err.name === 'AbortError') return
        const fallbackDs = dsMeta ?? datasets.find((d) => d.dataset_id === params.datasetId) ?? SEEDED_DATASETS[0]
        setExplainData(
          buildFallbackExplainFromDataset(
            fallbackDs,
            params.features,
            params.sigma,
            params.eps,
            params.mode,
          ),
        )
        setDataSource('PREVIEW')
        const msg = err instanceof Error ? err.message : 'Unable to reach /api/v1/xai/explain'
        setErrorBanner(`XAI explain endpoint unavailable (${msg}). Showing local preview model.`)
      } finally {
        if (explainAbortRef.current === controller) {
          setIsExplaining(false)
        }
      }
    },
    [datasets],
  )

  const runBenchmark = useCallback(async (sigma: number, eps: number) => {
    setIsBenchmarking(true)
    setErrorBanner(null)
    try {
      let resp = await fetch('/api/v1/xai/benchmark', { method: 'GET' })
      if (resp.status === 405) {
        resp = await fetch('/api/v1/xai/benchmark', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ noise_sigma: sigma, adversarial_eps: eps }),
        })
      }
      if (!resp.ok) {
        const errJson = (await resp.json().catch(() => ({}))) as { detail?: string }
        throw new Error(errJson.detail ?? `Benchmark request failed (${resp.status})`)
      }
      const json = (await resp.json()) as XaiBenchmarkResponse
      setBenchmarkData(json)
      setDataSource('LIVE')
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Benchmark request failed'
      setErrorBanner(`Benchmark endpoint unavailable (${msg}). Retaining comparative baseline results.`)
    } finally {
      setIsBenchmarking(false)
    }
  }, [])

  // Automatic initial mount load: datasets + initial explanation + benchmark
  useEffect(() => {
    let cancelled = false
    async function bootstrap() {
      setIsInitializing(true)
      try {
        const dsResp = await fetch('/api/v1/xai/datasets')
        if (dsResp.ok && !cancelled) {
          const raw = (await dsResp.json()) as XaiDatasetMeta[] | { datasets?: XaiDatasetMeta[] }
          const loaded = Array.isArray(raw) ? raw : Array.isArray(raw.datasets) ? raw.datasets : []
          if (loaded.length > 0) {
            setDatasets(loaded)
            const initialDs = loaded.find((d) => d.dataset_id === 'causal_synthetic') ?? loaded[0]
            const initialPreset = initialDs.sample_presets[0]
            const initFeatures = initialPreset ? { ...initialPreset.features } : {}
            setSelectedDatasetId(initialDs.dataset_id)
            setSelectedSampleId(initialPreset?.sample_id ?? '')
            setFeatureValues(initFeatures)
            setFeatureDrafts(
              Object.fromEntries(Object.entries(initFeatures).map(([k, v]) => [k, String(v)])),
            )

            await Promise.all([
              runExplain(
                {
                  datasetId: initialDs.dataset_id,
                  sampleId: initialPreset?.sample_id ?? '',
                  features: initFeatures,
                  sigma: 0.08,
                  eps: 0.15,
                  mode: 'auto',
                },
                initialDs,
              ),
              runBenchmark(0.08, 0.15),
            ])
            return
          }
        }
        // Fallback if /datasets wasn't ok
        if (!cancelled) {
          await Promise.all([
            runExplain({
              datasetId: 'causal_synthetic',
              sampleId: SEEDED_DATASETS[0].sample_presets[0].sample_id,
              features: { ...SEEDED_DATASETS[0].sample_presets[0].features },
              sigma: 0.08,
              eps: 0.15,
              mode: 'auto',
            }),
            runBenchmark(0.08, 0.15),
          ])
        }
      } catch {
        // Handled cleanly inside runExplain / runBenchmark
      } finally {
        if (!cancelled) {
          setIsInitializing(false)
          mountedRef.current = true
        }
      }
    }
    void bootstrap()
    return () => {
      cancelled = true
      explainAbortRef.current?.abort()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  function handleDatasetChange(nextDatasetId: string) {
    const nextDs = datasets.find((d) => d.dataset_id === nextDatasetId)
    if (!nextDs) return
    const firstPreset = nextDs.sample_presets[0]
    const nextFeatures = firstPreset
      ? { ...firstPreset.features }
      : Object.fromEntries(nextDs.feature_names.map((f) => [f, 0]))
    setSelectedDatasetId(nextDs.dataset_id)
    setSelectedSampleId(firstPreset?.sample_id ?? '')
    setFeatureValues(nextFeatures)
    setFeatureDrafts(
      Object.fromEntries(Object.entries(nextFeatures).map(([k, v]) => [k, String(v)])),
    )
    void runExplain(
      {
        datasetId: nextDs.dataset_id,
        sampleId: firstPreset?.sample_id ?? '',
        features: nextFeatures,
        sigma: noiseSigma,
        eps: adversarialEps,
        mode: adaptiveMode,
      },
      nextDs,
    )
  }

  function handlePresetChange(nextSampleId: string) {
    const preset = activeDataset.sample_presets.find((p) => p.sample_id === nextSampleId)
    if (!preset) return
    const nextFeatures = { ...preset.features }
    setSelectedSampleId(preset.sample_id)
    setFeatureValues(nextFeatures)
    setFeatureDrafts(
      Object.fromEntries(Object.entries(nextFeatures).map(([k, v]) => [k, String(v)])),
    )
    void runExplain(
      {
        datasetId: activeDataset.dataset_id,
        sampleId: preset.sample_id,
        features: nextFeatures,
        sigma: noiseSigma,
        eps: adversarialEps,
        mode: adaptiveMode,
      },
      activeDataset,
    )
  }

  function handleModeChange(nextMode: XaiAdaptiveMode) {
    setAdaptiveMode(nextMode)
    void runExplain(
      {
        datasetId: activeDataset.dataset_id,
        sampleId: selectedSampleId,
        features: featureValues,
        sigma: noiseSigma,
        eps: adversarialEps,
        mode: nextMode,
      },
      activeDataset,
    )
  }

  function handleFeatureInputChange(featureName: string, rawVal: string) {
    setFeatureDrafts((prev) => ({ ...prev, [featureName]: rawVal }))
    if (rawVal.trim() === '' || rawVal.trim() === '-' || rawVal.trim() === '.') {
      return
    }
    const parsed = Number(rawVal)
    if (Number.isFinite(parsed)) {
      setFeatureValues((prev) => ({
        ...prev,
        [featureName]: parsed,
      }))
    }
  }

  function handleResetPreset() {
    const preset =
      activeDataset.sample_presets.find((p) => p.sample_id === selectedSampleId) ??
      activeDataset.sample_presets[0]
    if (!preset) return
    const nextFeatures = { ...preset.features }
    setFeatureValues(nextFeatures)
    setFeatureDrafts(
      Object.fromEntries(Object.entries(nextFeatures).map(([k, v]) => [k, String(v)])),
    )
    void runExplain(
      {
        datasetId: activeDataset.dataset_id,
        sampleId: preset.sample_id,
        features: nextFeatures,
        sigma: noiseSigma,
        eps: adversarialEps,
        mode: adaptiveMode,
      },
      activeDataset,
    )
  }

  const latestParamsRef = useRef({
    selectedDatasetId,
    selectedSampleId,
    featureValues,
    adaptiveMode,
    activeDataset,
  })
  latestParamsRef.current = {
    selectedDatasetId,
    selectedSampleId,
    featureValues,
    adaptiveMode,
    activeDataset,
  }

  // Debounced auto-explain when sliders change after initial mount
  useEffect(() => {
    if (!mountedRef.current) return
    const timer = window.setTimeout(() => {
      const snap = latestParamsRef.current
      void runExplain(
        {
          datasetId: snap.selectedDatasetId,
          sampleId: snap.selectedSampleId,
          features: snap.featureValues,
          sigma: noiseSigma,
          eps: adversarialEps,
          mode: snap.adaptiveMode,
        },
        snap.activeDataset,
      )
    }, 260)
    return () => window.clearTimeout(timer)
    // Intentionally triggers only on slider adjustments
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [noiseSigma, adversarialEps])

  const sortedFeatures = useMemo(() => {
    const list = [...explainData.features]
    if (tableSortBy === 'hybrid') {
      list.sort((a, b) => Math.abs(b.hybrid_score) - Math.abs(a.hybrid_score))
    }
    return list
  }, [explainData.features, tableSortBy])

  const attributionChartData = useMemo(() => {
    const top = [...explainData.features]
      .sort((a, b) => Math.abs(b.hybrid_score) - Math.abs(a.hybrid_score))
      .slice(0, 8)
    return top.map((f) => {
      const useAbs = chartScaleMode === 'abs'
      const shapVal = useAbs ? Math.abs(f.shap_score) : f.shap_score
      const limeVal = useAbs ? Math.abs(f.lime_score) : f.lime_score
      const causalVal = useAbs ? Math.abs(f.causal_effect) : f.causal_effect
      const hybridVal = useAbs ? Math.abs(f.hybrid_score) : f.hybrid_score
      const errLow = Math.max(0, f.hybrid_score - f.ci_low)
      const errHigh = Math.max(0, f.ci_high - f.hybrid_score)
      const symErr = Number((1.645 * f.std_err).toFixed(4))
      return {
        feature: f.name.length > 16 ? `${f.name.slice(0, 15)}…` : f.name,
        fullName: f.name,
        SHAP: Number(shapVal.toFixed(4)),
        LIME: Number(limeVal.toFixed(4)),
        CausalDo: Number(causalVal.toFixed(4)),
        Hybrid: Number(hybridVal.toFixed(4)),
        hybridError: useAbs ? [symErr, symErr] : [Number(errLow.toFixed(4)), Number(errHigh.toFixed(4))],
        ciLow: f.ci_low,
        ciHigh: f.ci_high,
        isCausal: f.is_causal_driver,
        isSpurious: f.is_spurious_proxy,
      }
    })
  }, [explainData.features, chartScaleMode])

  const ciGlobalBounds = useMemo(() => {
    let minV = -0.1
    let maxV = 0.5
    for (const f of explainData.features) {
      minV = Math.min(minV, f.ci_low, f.hybrid_score)
      maxV = Math.max(maxV, f.ci_high, f.hybrid_score)
    }
    const span = Math.max(0.2, maxV - minV)
    return { minV, maxV, span }
  }, [explainData.features])

  const dagLayout = useMemo(
    () =>
      computeCausalDagLayout(
        explainData.causal_graph.nodes,
        explainData.causal_graph.edges,
        explainData.features,
      ),
    [explainData.causal_graph.nodes, explainData.causal_graph.edges, explainData.features],
  )

  const benchmarkChartData = useMemo(
    () =>
      benchmarkData.methods.map((m) => ({
        method: m.method.includes('Proposed') ? 'Adaptive Causal-Hybrid' : m.method,
        'Causal P@3 (%)': Number(
          (m.causal_precision_at_3 <= 1.0001
            ? m.causal_precision_at_3 * 100
            : m.causal_precision_at_3
          ).toFixed(1),
        ),
        'Noise Cosine (%)': Number((m.noise_cosine * 100).toFixed(1)),
        'Adv Stability (%)': Number(
          (m.adversarial_stability <= 1.0001
            ? m.adversarial_stability * 100
            : m.adversarial_stability
          ).toFixed(1),
        ),
        'Local R² (%)': Number((m.local_fidelity_r2 * 100).toFixed(1)),
      })),
    [benchmarkData.methods],
  )

  const weights = explainData.adaptive_weights
  const weightSum = Math.max(0.001, weights.alpha_shap + weights.beta_lime + weights.gamma_causal)
  const stability = explainData.stability_metrics
  const adv = explainData.adversarial_robustness
  const featureKeys =
    activeDataset.feature_names.length > 0
      ? activeDataset.feature_names
      : Object.keys(featureValues)

  return (
    <div className="space-y-4">
      {/* Header Banner */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/75 p-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-cyan-500/40 bg-cyan-500/15 px-2.5 py-0.5 font-mono text-[11px] font-semibold text-cyan-200">
                <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                PS-6 · TRUSTWORTHY CAUSAL XAI
              </span>
              <span
                className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 font-mono text-[11px] font-semibold ${
                  dataSource === 'LIVE'
                    ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-200'
                    : 'border-amber-500/40 bg-amber-500/15 text-amber-200'
                }`}
              >
                <span
                  className={`h-1.5 w-1.5 rounded-full ${
                    dataSource === 'LIVE' ? 'bg-emerald-400' : 'bg-amber-400'
                  }`}
                />
                {dataSource === 'LIVE' ? 'LIVE XAI ENGINE' : 'SEEDED PREVIEW'}
              </span>
              <span className="rounded-full border border-slate-700 bg-slate-950 px-2.5 py-0.5 font-mono text-[11px] text-slate-300">
                {explainData.model_name}
              </span>
              <span className="rounded-full border border-slate-700 bg-slate-950 px-2.5 py-0.5 font-mono text-[11px] text-teal-300 tabular-nums">
                {explainData.latency_ms.toFixed(1)} ms
              </span>
            </div>
            <h2 className="mt-2 text-lg font-bold tracking-tight text-white">
              Causal, Uncertainty-Aware &amp; Adversarial-Robust Explanation Desk
            </h2>
            <p className="mt-0.5 text-xs text-slate-400">
              {activeDataset.description}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={isExplaining || isInitializing}
              onClick={() =>
                void runExplain(
                  {
                    datasetId: activeDataset.dataset_id,
                    sampleId: selectedSampleId,
                    features: featureValues,
                    sigma: noiseSigma,
                    eps: adversarialEps,
                    mode: adaptiveMode,
                  },
                  activeDataset,
                )
              }
              className="inline-flex min-h-[36px] items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-1.5 text-xs font-semibold text-white transition hover:bg-emerald-500 disabled:opacity-50"
            >
              {isExplaining ? (
                <RefreshCw className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              ) : (
                <Play className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              Analyze Explanation
            </button>
            <button
              type="button"
              disabled={isBenchmarking}
              onClick={() => void runBenchmark(noiseSigma, adversarialEps)}
              className="inline-flex min-h-[36px] items-center gap-1.5 rounded-lg border border-cyan-500/40 bg-cyan-950/40 px-3.5 py-1.5 text-xs font-semibold text-cyan-200 transition hover:bg-cyan-900/50 disabled:opacity-50"
            >
              {isBenchmarking ? (
                <RefreshCw className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              ) : (
                <FlaskConical className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              Run Full 3-Dataset Benchmark
            </button>
          </div>
        </div>

        {/* Loading / Error Banner */}
        {errorBanner && (
          <div
            role="status"
            className="mt-3 flex items-center justify-between gap-2 rounded-lg border border-amber-500/40 bg-amber-950/35 px-3 py-2 text-xs text-amber-200"
          >
            <div className="flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 shrink-0 text-amber-300" aria-hidden="true" />
              <span>{errorBanner}</span>
            </div>
            <button
              type="button"
              aria-label="Dismiss notice"
              onClick={() => setErrorBanner(null)}
              className="rounded p-1 text-amber-200 hover:bg-amber-900/50"
            >
              <X className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </div>
        )}

        {/* 1. Top Control Bar */}
        <div className="mt-4 grid grid-cols-1 gap-3 rounded-xl border border-slate-800 bg-slate-950/75 p-3.5 md:grid-cols-2 xl:grid-cols-12">
          {/* Dataset selector */}
          <div className="xl:col-span-3">
            <label
              htmlFor="xai-dataset-select"
              className="flex items-center gap-1.5 font-mono text-[11px] font-semibold text-slate-300"
            >
              <Database className="h-3.5 w-3.5 text-teal-300" aria-hidden="true" />
              DATASET
            </label>
            <select
              id="xai-dataset-select"
              value={selectedDatasetId}
              onChange={(e) => handleDatasetChange(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-2 text-xs text-slate-100"
            >
              {datasets.map((ds) => (
                <option key={ds.dataset_id} value={ds.dataset_id}>
                  {ds.name} ({ds.dataset_id})
                </option>
              ))}
            </select>
          </div>

          {/* Preset Sample selector */}
          <div className="xl:col-span-3">
            <label
              htmlFor="xai-sample-select"
              className="flex items-center gap-1.5 font-mono text-[11px] font-semibold text-slate-300"
            >
              <Layers className="h-3.5 w-3.5 text-cyan-300" aria-hidden="true" />
              SAMPLE PRESET
            </label>
            <select
              id="xai-sample-select"
              value={selectedSampleId}
              onChange={(e) => handlePresetChange(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-2 text-xs text-slate-100"
            >
              {activeDataset.sample_presets.map((p) => (
                <option key={p.sample_id} value={p.sample_id}>
                  {p.label}
                </option>
              ))}
            </select>
          </div>

          {/* Noise sigma slider */}
          <div className="xl:col-span-2">
            <div className="flex items-center justify-between font-mono text-[11px] font-semibold text-slate-300">
              <label htmlFor="xai-noise-slider" className="flex items-center gap-1">
                <Sliders className="h-3.5 w-3.5 text-emerald-300" aria-hidden="true" />
                NOISE σ
              </label>
              <span className="rounded bg-slate-900 px-1.5 py-0.5 text-emerald-300 tabular-nums">
                {noiseSigma.toFixed(2)}
              </span>
            </div>
            <input
              id="xai-noise-slider"
              type="range"
              min={0.02}
              max={0.2}
              step={0.01}
              value={noiseSigma}
              onChange={(e) => setNoiseSigma(Number(e.target.value))}
              className="mt-2.5 w-full accent-emerald-400"
            />
            <div className="mt-0.5 flex justify-between font-mono text-[10px] text-slate-500">
              <span>0.02</span>
              <span>0.20</span>
            </div>
          </div>

          {/* Adversarial eps slider */}
          <div className="xl:col-span-2">
            <div className="flex items-center justify-between font-mono text-[11px] font-semibold text-slate-300">
              <label htmlFor="xai-eps-slider" className="flex items-center gap-1">
                <ShieldAlert className="h-3.5 w-3.5 text-amber-300" aria-hidden="true" />
                ADVERSARIAL ε
              </label>
              <span className="rounded bg-slate-900 px-1.5 py-0.5 text-amber-300 tabular-nums">
                {adversarialEps.toFixed(2)}
              </span>
            </div>
            <input
              id="xai-eps-slider"
              type="range"
              min={0.05}
              max={0.35}
              step={0.01}
              value={adversarialEps}
              onChange={(e) => setAdversarialEps(Number(e.target.value))}
              className="mt-2.5 w-full accent-amber-400"
            />
            <div className="mt-0.5 flex justify-between font-mono text-[10px] text-slate-500">
              <span>0.05</span>
              <span>0.35</span>
            </div>
          </div>

          {/* Adaptive mode selector */}
          <div className="xl:col-span-2">
            <div className="font-mono text-[11px] font-semibold text-slate-300">ADAPTIVE MODE</div>
            <div
              role="group"
              aria-label="Adaptive Blending Mode"
              className="mt-1.5 grid grid-cols-3 gap-1 rounded-lg border border-slate-800 bg-slate-900 p-1"
            >
              {(
                [
                  { id: 'auto', label: 'Auto' },
                  { id: 'shap_heavy', label: 'SHAP+' },
                  { id: 'lime_heavy', label: 'LIME+' },
                ] as const
              ).map((m) => (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => handleModeChange(m.id)}
                  className={`rounded px-1.5 py-1 font-mono text-[10px] font-semibold transition ${
                    adaptiveMode === m.id
                      ? 'bg-teal-600 text-white'
                      : 'text-slate-300 hover:bg-slate-800'
                  }`}
                >
                  {m.label}
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* Interactive Feature Value Editors */}
        <div className="mt-3 rounded-xl border border-slate-800 bg-slate-950/60 p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <button
              type="button"
              onClick={() => setShowFeatureEditor((v) => !v)}
              className="flex items-center gap-1.5 font-mono text-[11px] font-semibold text-slate-200 hover:text-teal-300"
            >
              <Activity className="h-3.5 w-3.5 text-teal-300" aria-hidden="true" />
              Interactive Feature Vector Perturbation ({featureKeys.length} features)
              <span className="text-slate-400">{showFeatureEditor ? '▾' : '▸'}</span>
            </button>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={handleResetPreset}
                className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-900 px-2 py-1 font-mono text-[10px] text-slate-300 hover:bg-slate-800"
              >
                <RotateCcw className="h-3 w-3" aria-hidden="true" />
                Reset Preset
              </button>
            </div>
          </div>

          {showFeatureEditor && (
            <div className="mt-2.5 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
              {featureKeys.map((fname) => (
                <label
                  key={fname}
                  className="rounded-lg border border-slate-800 bg-slate-900/80 px-2.5 py-1.5 text-xs"
                >
                  <span className="block truncate font-mono text-[10px] text-slate-400" title={fname}>
                    {fname}
                  </span>
                  <input
                    type="number"
                    step="any"
                    value={featureDrafts[fname] ?? String(featureValues[fname] ?? 0)}
                    onChange={(e) => handleFeatureInputChange(fname, e.target.value)}
                    className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1 font-mono text-xs text-slate-100 tabular-nums"
                  />
                </label>
              ))}
            </div>
          )}
        </div>
      </section>

      {/* 2. KPI & Adaptive Blending Summary Cards */}
      <section
        aria-label="Trustworthy XAI Key Metrics"
        className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-4"
      >
        {/* Card 1: Prediction & Conformal Reliability */}
        <div className="flex flex-col justify-between rounded-xl border border-slate-800 bg-slate-900/75 p-4">
          <div>
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono text-[11px] font-semibold text-slate-400">
                PREDICTION &amp; CONFORMAL TIER
              </span>
              <span
                className={`rounded-full border px-2 py-0.5 font-mono text-[10px] font-bold ${
                  RELIABILITY_STYLES[explainData.reliability_tier]
                }`}
              >
                {explainData.reliability_tier} RELIABILITY
              </span>
            </div>
            <div className="mt-2 font-mono text-lg font-bold text-white">
              {explainData.prediction_label}
            </div>
            <div className="mt-1 flex items-baseline gap-2 font-mono">
              <span className="text-2xl font-bold text-emerald-300 tabular-nums">
                {formatPctMaybeUnit(explainData.prediction_prob, 1)}
              </span>
              <span className="text-xs text-slate-400">confidence</span>
            </div>
          </div>

          <div className="mt-3 rounded-lg border border-slate-800 bg-slate-950/75 px-3 py-2 font-mono text-xs">
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Conformal Uncertainty</span>
              <span className="font-bold text-cyan-300 tabular-nums">
                ±{explainData.conformal_uncertainty.toFixed(3)}
              </span>
            </div>
          </div>
        </div>

        {/* Card 2: Adaptive Blending Weights */}
        <div className="flex flex-col justify-between rounded-xl border border-slate-800 bg-slate-900/75 p-4">
          <div>
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono text-[11px] font-semibold text-slate-400">
                ADAPTIVE BLENDING WEIGHTS
              </span>
              <span className="rounded bg-slate-950 px-2 py-0.5 font-mono text-[10px] font-semibold text-teal-300 tabular-nums">
                Local R² {weights.local_r2.toFixed(3)}
              </span>
            </div>

            <div className="mt-2.5 grid grid-cols-3 gap-1.5 font-mono text-xs">
              <div className="rounded-lg border border-sky-500/30 bg-sky-950/25 p-2 text-center">
                <div className="text-[10px] text-sky-300">α SHAP</div>
                <div className="mt-0.5 font-bold text-white tabular-nums">
                  {weights.alpha_shap.toFixed(2)}
                </div>
              </div>
              <div className="rounded-lg border border-amber-500/30 bg-amber-950/25 p-2 text-center">
                <div className="text-[10px] text-amber-300">β LIME</div>
                <div className="mt-0.5 font-bold text-white tabular-nums">
                  {weights.beta_lime.toFixed(2)}
                </div>
              </div>
              <div className="rounded-lg border border-emerald-500/30 bg-emerald-950/25 p-2 text-center">
                <div className="text-[10px] text-emerald-300">γ Causal</div>
                <div className="mt-0.5 font-bold text-white tabular-nums">
                  {weights.gamma_causal.toFixed(2)}
                </div>
              </div>
            </div>

            {/* Proportion Bar */}
            <div className="mt-2.5 flex h-2 overflow-hidden rounded-full bg-slate-800">
              <div
                style={{ width: `${(weights.alpha_shap / weightSum) * 100}%` }}
                className="bg-sky-400"
                title={`alpha_shap: ${weights.alpha_shap}`}
              />
              <div
                style={{ width: `${(weights.beta_lime / weightSum) * 100}%` }}
                className="bg-amber-400"
                title={`beta_lime: ${weights.beta_lime}`}
              />
              <div
                style={{ width: `${(weights.gamma_causal / weightSum) * 100}%` }}
                className="bg-emerald-400"
                title={`gamma_causal: ${weights.gamma_causal}`}
              />
            </div>
          </div>

          <p className="mt-2.5 text-[11px] leading-relaxed text-slate-300">
            {weights.adaptation_reason}
          </p>
        </div>

        {/* Card 3: Noise Perturbation Stability */}
        <div className="flex flex-col justify-between rounded-xl border border-slate-800 bg-slate-900/75 p-4">
          <div>
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono text-[11px] font-semibold text-slate-400">
                STABILITY UNDER NOISE
              </span>
              <span className="rounded bg-slate-950 px-2 py-0.5 font-mono text-[10px] text-emerald-300 tabular-nums">
                σ = {stability.noise_sigma.toFixed(2)}
              </span>
            </div>

            <div className="mt-2.5 space-y-2 font-mono text-xs">
              <div className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/70 px-2.5 py-1.5">
                <span className="text-slate-400">Cosine Sim</span>
                <span className="tabular-nums">
                  <strong className="text-emerald-300">{stability.cosine_hybrid.toFixed(3)}</strong>
                  <span className="text-slate-500"> vs LIME </span>
                  <span className="text-rose-300">{stability.cosine_lime.toFixed(3)}</span>
                </span>
              </div>
              <div className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/70 px-2.5 py-1.5">
                <span className="text-slate-400">Spearman ρ</span>
                <span className="tabular-nums">
                  <strong className="text-emerald-300">{stability.spearman_hybrid.toFixed(3)}</strong>
                  <span className="text-slate-500"> vs LIME </span>
                  <span className="text-rose-300">{stability.spearman_lime.toFixed(3)}</span>
                </span>
              </div>
              <div className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/70 px-2.5 py-1.5">
                <span className="text-slate-400">Lipschitz L_e ↓</span>
                <span className="tabular-nums">
                  <strong className="text-cyan-300">{stability.lipschitz_hybrid.toFixed(3)}</strong>
                  <span className="text-slate-500"> vs LIME </span>
                  <span className="text-amber-300">{stability.lipschitz_lime.toFixed(3)}</span>
                </span>
              </div>
            </div>
          </div>

          <div className="mt-2 flex items-center justify-between font-mono text-[10px] text-slate-400">
            <span>Top-3 Jaccard: {stability.top3_jaccard_hybrid.toFixed(2)} vs {stability.top3_jaccard_lime.toFixed(2)}</span>
            <span>SHAP cos: {stability.cosine_shap.toFixed(2)}</span>
          </div>
        </div>

        {/* Card 4: Adversarial Robustness & Fooling Audit */}
        <div className="flex flex-col justify-between rounded-xl border border-slate-800 bg-slate-900/75 p-4">
          <div>
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono text-[11px] font-semibold text-slate-400">
                ADVERSARIAL AUDIT (ε={adv.eps.toFixed(2)})
              </span>
              <span
                className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 font-mono text-[10px] font-bold ${
                  adv.fooling_detected
                    ? 'border-rose-500/50 bg-rose-500/15 text-rose-200'
                    : 'border-emerald-500/50 bg-emerald-500/15 text-emerald-200'
                }`}
              >
                {adv.fooling_detected ? (
                  <ShieldAlert className="h-3 w-3" aria-hidden="true" />
                ) : (
                  <ShieldCheck className="h-3 w-3" aria-hidden="true" />
                )}
                {adv.fooling_detected ? 'FOOLING DETECTED' : 'ROBUST'}
              </span>
            </div>

            <div className="mt-2 truncate font-mono text-[11px] text-cyan-200" title={adv.attack_type}>
              {adv.attack_type}
            </div>

            <div className="mt-2 grid grid-cols-3 gap-1.5 font-mono text-[11px]">
              <div className="rounded-lg border border-emerald-500/30 bg-emerald-950/25 p-2 text-center">
                <div className="text-[10px] text-emerald-300">Hybrid Δ</div>
                <div className="font-bold text-white tabular-nums">{adv.hybrid_shift_pct.toFixed(1)}%</div>
              </div>
              <div className="rounded-lg border border-sky-500/30 bg-sky-950/25 p-2 text-center">
                <div className="text-[10px] text-sky-300">SHAP Δ</div>
                <div className="font-bold text-white tabular-nums">{adv.shap_shift_pct.toFixed(1)}%</div>
              </div>
              <div className="rounded-lg border border-rose-500/30 bg-rose-950/25 p-2 text-center">
                <div className="text-[10px] text-rose-300">LIME Δ</div>
                <div className="font-bold text-white tabular-nums">{adv.lime_shift_pct.toFixed(1)}%</div>
              </div>
            </div>
          </div>

          <div className="mt-2.5 space-y-1">
            <div className="font-mono text-[10px] text-slate-400">
              Clean vs Adv Prediction Flip:{' '}
              <span
                className={
                  adv.prediction_flip_clean_vs_adv ? 'font-bold text-rose-300' : 'text-emerald-300'
                }
              >
                {adv.prediction_flip_clean_vs_adv ? 'YES (Flipped)' : 'NO (Invariant)'}
              </span>
            </div>
            <p className="text-[11px] leading-relaxed text-slate-300">{adv.summary}</p>
          </div>
        </div>
      </section>

      {/* 3. Interactive Feature Attribution Chart + Uncertainty CI & Causal Role Table */}
      <section className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        {/* Grouped Attribution Bar Chart */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/75 p-4 xl:col-span-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
                <BarChart3 className="h-4 w-4 text-cyan-300" aria-hidden="true" />
                Feature Attribution Comparison
              </h3>
              <p className="mt-0.5 text-[11px] text-slate-400">
                SHAP vs. LIME vs. Causal Do-Effect vs. Adaptive Hybrid
              </p>
            </div>
            <div className="flex rounded-lg border border-slate-800 bg-slate-950 p-0.5 font-mono text-[10px]">
              {(
                [
                  { id: 'signed', label: 'Grouped' },
                  { id: 'abs', label: '|Mag|' },
                  { id: 'hybrid_ci', label: 'Hybrid ±90% CI' },
                ] as const
              ).map((m) => (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => setChartScaleMode(m.id)}
                  className={`rounded px-2 py-1 font-semibold transition ${
                    chartScaleMode === m.id
                      ? 'bg-cyan-600 text-white'
                      : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  {m.label}
                </button>
              ))}
            </div>
          </div>

          <div className="mt-3 h-[330px] w-full min-w-[260px]">
            <ResponsiveContainer width="100%" height={330} minWidth={260}>
              <BarChart
                data={attributionChartData}
                margin={{ top: 12, right: 12, left: -12, bottom: 26 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis
                  dataKey="feature"
                  interval={0}
                  angle={-22}
                  textAnchor="end"
                  height={54}
                  tick={{ fill: '#cbd5e1', fontSize: 10 }}
                  axisLine={{ stroke: '#334155' }}
                  tickLine={false}
                />
                <YAxis
                  tick={{ fill: '#94a3b8', fontSize: 10 }}
                  axisLine={{ stroke: '#334155' }}
                  tickLine={false}
                />
                <ReferenceLine y={0} stroke="#475569" />
                <Tooltip
                  cursor={{ fill: 'rgba(148, 163, 184, 0.10)' }}
                  contentStyle={{
                    backgroundColor: '#0f172a',
                    borderColor: '#334155',
                    borderRadius: '8px',
                    fontSize: '11px',
                    color: '#f8fafc',
                  }}
                  formatter={(value: unknown, name: unknown) => [
                    typeof value === 'number' ? value.toFixed(3) : String(value),
                    String(name),
                  ]}
                />
                <Legend wrapperStyle={{ fontSize: '11px', paddingTop: '6px' }} />
                {chartScaleMode === 'hybrid_ci' ? (
                  <Bar dataKey="Hybrid" name="Adaptive Hybrid (90% CI)" radius={[4, 4, 0, 0]}>
                    {attributionChartData.map((entry) => (
                      <Cell
                        key={entry.fullName}
                        fill={
                          entry.isCausal
                            ? '#10b981'
                            : entry.isSpurious
                              ? '#f59e0b'
                              : '#22d3ee'
                        }
                      />
                    ))}
                    <ErrorBar
                      dataKey="hybridError"
                      width={5}
                      strokeWidth={1.5}
                      stroke="#a5f3fc"
                    />
                  </Bar>
                ) : (
                  <>
                    <Bar dataKey="SHAP" fill="#38bdf8" radius={[3, 3, 0, 0]} />
                    <Bar dataKey="LIME" fill="#f59e0b" radius={[3, 3, 0, 0]} />
                    <Bar dataKey="CausalDo" name="Causal Do-Effect" fill="#10b981" radius={[3, 3, 0, 0]} />
                    <Bar dataKey="Hybrid" name="Adaptive Hybrid" fill="#2dd4bf" radius={[3, 3, 0, 0]} />
                  </>
                )}
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Uncertainty CI & Causal Role Table */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/75 p-4 xl:col-span-7">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
                <Scale className="h-4 w-4 text-emerald-300" aria-hidden="true" />
                Feature Attribution Ledger, 90% Uncertainty CIs &amp; Causal Roles
              </h3>
              <p className="mt-0.5 text-[11px] text-slate-400">
                Conformal-calibrated 90% attribution intervals [ci_low, ci_high] distinguish causal parents from spurious proxies.
              </p>
            </div>
            <div className="flex rounded-lg border border-slate-800 bg-slate-950 p-0.5 font-mono text-[10px]">
              <button
                type="button"
                onClick={() => setTableSortBy('hybrid')}
                className={`rounded px-2 py-1 font-semibold ${
                  tableSortBy === 'hybrid'
                    ? 'bg-emerald-600 text-white'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                Sort |Hybrid|
              </button>
              <button
                type="button"
                onClick={() => setTableSortBy('original')}
                className={`rounded px-2 py-1 font-semibold ${
                  tableSortBy === 'original'
                    ? 'bg-emerald-600 text-white'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                Feature Order
              </button>
            </div>
          </div>

          <div className="mt-3 overflow-x-auto">
            <table className="w-full min-w-[680px] border-collapse text-left font-mono text-[11px]">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400">
                  <th className="py-2 pr-2">Feature</th>
                  <th className="py-2 pr-2 text-right">Value</th>
                  <th className="py-2 pr-2 text-right text-sky-300">SHAP</th>
                  <th className="py-2 pr-2 text-right text-amber-300">LIME</th>
                  <th className="py-2 pr-2 text-right text-emerald-300">Causal Do</th>
                  <th className="py-2 pr-2 text-right text-teal-200">Hybrid</th>
                  <th className="py-2 pr-3">90% Uncertainty CI</th>
                  <th className="py-2 text-right">Causal Role</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {sortedFeatures.map((feat) => {
                  const leftPct = Math.max(
                    0,
                    Math.min(100, ((feat.ci_low - ciGlobalBounds.minV) / ciGlobalBounds.span) * 100),
                  )
                  const rightPct = Math.max(
                    leftPct,
                    Math.min(100, ((feat.ci_high - ciGlobalBounds.minV) / ciGlobalBounds.span) * 100),
                  )
                  const midPct = Math.max(
                    0,
                    Math.min(100, ((feat.hybrid_score - ciGlobalBounds.minV) / ciGlobalBounds.span) * 100),
                  )

                  return (
                    <tr key={feat.name} className="hover:bg-slate-950/55">
                      <td className="py-2 pr-2 font-semibold text-slate-100">{feat.name}</td>
                      <td className="py-2 pr-2 text-right text-slate-300 tabular-nums">
                        {feat.value.toFixed(3)}
                      </td>
                      <td className="py-2 pr-2 text-right text-sky-300 tabular-nums">
                        {formatSigned(feat.shap_score)}
                      </td>
                      <td className="py-2 pr-2 text-right text-amber-300 tabular-nums">
                        {formatSigned(feat.lime_score)}
                      </td>
                      <td className="py-2 pr-2 text-right text-emerald-300 tabular-nums">
                        {formatSigned(feat.causal_effect)}
                      </td>
                      <td className="py-2 pr-2 text-right font-bold text-teal-200 tabular-nums">
                        {formatSigned(feat.hybrid_score)}
                      </td>
                      <td className="py-2 pr-3">
                        <div className="flex items-center gap-2">
                          <span className="whitespace-nowrap text-[10px] text-slate-300 tabular-nums">
                            [{feat.ci_low.toFixed(2)}, {feat.ci_high.toFixed(2)}]
                          </span>
                          <span className="text-[9px] text-slate-500 tabular-nums">
                            ±{feat.std_err.toFixed(3)}
                          </span>
                        </div>
                        <div className="relative mt-1 h-1.5 w-28 overflow-hidden rounded-full bg-slate-800">
                          <div
                            style={{
                              left: `${leftPct}%`,
                              width: `${Math.max(4, rightPct - leftPct)}%`,
                            }}
                            className={`absolute top-0 bottom-0 rounded-full ${
                              feat.is_causal_driver
                                ? 'bg-emerald-500/60'
                                : feat.is_spurious_proxy
                                  ? 'bg-amber-500/60'
                                  : 'bg-cyan-500/50'
                            }`}
                          />
                          <div
                            style={{ left: `${midPct}%` }}
                            className="absolute top-0 bottom-0 w-0.5 -translate-x-1/2 bg-white"
                          />
                        </div>
                      </td>
                      <td className="py-2 text-right">
                        {feat.is_causal_driver ? (
                          <span className="inline-flex items-center gap-1 rounded border border-emerald-500/40 bg-emerald-500/15 px-1.5 py-0.5 text-[10px] font-bold text-emerald-200">
                            CAUSAL DRIVER
                          </span>
                        ) : feat.is_spurious_proxy ? (
                          <span className="inline-flex items-center gap-1 rounded border border-amber-500/40 bg-amber-500/15 px-1.5 py-0.5 text-[10px] font-bold text-amber-200">
                            SPURIOUS PROXY
                          </span>
                        ) : (
                          <span className="inline-flex items-center rounded border border-slate-700 bg-slate-800/80 px-1.5 py-0.5 text-[10px] text-slate-400">
                            OBSERVED
                          </span>
                        )}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </div>
      </section>

      {/* 4. Causal Graph / DAG & Scope Clarification Panel */}
      <section className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Causal DAG Visual & Edge List */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/75 p-4 lg:col-span-7">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
              <GitBranch className="h-4 w-4 text-emerald-300" aria-hidden="true" />
              Structural Causal Graph (DAG) &amp; Spurious Pathways
            </h3>
            <div className="flex items-center gap-3 font-mono text-[10px]">
              <span className="inline-flex items-center gap-1.5 text-emerald-300">
                <span className="h-0.5 w-4 bg-emerald-400" />
                Causal Edge
              </span>
              <span className="inline-flex items-center gap-1.5 text-amber-300">
                <span className="h-0.5 w-4 border-t-2 border-dashed border-amber-400" />
                Spurious / Confounded
              </span>
            </div>
          </div>

          <div className="mt-3 overflow-x-auto rounded-lg border border-slate-800 bg-slate-950/85 p-2">
            <svg
              viewBox={`0 0 ${dagLayout.width} ${dagLayout.height}`}
              role="img"
              aria-label="Causal Directed Acyclic Graph showing causal drivers and spurious edges"
              className="h-auto w-full min-w-[540px]"
            >
              <defs>
                <marker
                  id="arrow-causal"
                  markerWidth="8"
                  markerHeight="8"
                  refX="7"
                  refY="4"
                  orient="auto"
                >
                  <path d="M0,1 L7,4 L0,7 Z" fill="#10b981" />
                </marker>
                <marker
                  id="arrow-spurious"
                  markerWidth="8"
                  markerHeight="8"
                  refX="7"
                  refY="4"
                  orient="auto"
                >
                  <path d="M0,1 L7,4 L0,7 Z" fill="#f59e0b" />
                </marker>
              </defs>

              {explainData.causal_graph.edges.map((edge, idx) => {
                const src = dagLayout.nodesById[edge.source]
                const dst = dagLayout.nodesById[edge.target]
                if (!src || !dst) return null

                const sameCol = Math.abs(src.x - dst.x) < 12
                const nodeHalfW = 84
                const x1 = sameCol ? src.x : src.x < dst.x ? src.x + nodeHalfW : src.x - nodeHalfW
                const y1 = src.y
                const x2 = sameCol ? dst.x : src.x < dst.x ? dst.x - nodeHalfW - 4 : dst.x + nodeHalfW + 4
                const y2 = dst.y

                const cx1 = sameCol ? src.x + 88 : (x1 + x2) / 2
                const cy1 = sameCol ? src.y : y1
                const cx2 = sameCol ? dst.x + 88 : (x1 + x2) / 2
                const cy2 = sameCol ? dst.y : y2

                const pathD = `M ${x1} ${y1} C ${cx1} ${cy1}, ${cx2} ${cy2}, ${x2} ${y2}`
                const midX = sameCol ? src.x + 68 : (x1 + x2) / 2
                const midY = (y1 + y2) / 2
                const isCausal = edge.type === 'causal'

                return (
                  <g key={`${edge.source}-${edge.target}-${idx}`}>
                    <path
                      d={pathD}
                      fill="none"
                      stroke={isCausal ? '#10b981' : '#f59e0b'}
                      strokeWidth={isCausal ? 2.2 : 1.9}
                      strokeDasharray={isCausal ? undefined : '6 4'}
                      strokeOpacity={0.85}
                      markerEnd={isCausal ? 'url(#arrow-causal)' : 'url(#arrow-spurious)'}
                    />
                    <rect
                      x={midX - 20}
                      y={midY - 9}
                      width={40}
                      height={18}
                      rx={4}
                      fill="#020617"
                      stroke={isCausal ? '#065f46' : '#78350f'}
                      strokeWidth={1}
                    />
                    <text
                      x={midX}
                      y={midY + 3.5}
                      textAnchor="middle"
                      fontSize="10"
                      fontFamily="monospace"
                      fill={isCausal ? '#6ee7b7' : '#fcd34d'}
                    >
                      {edge.strength.toFixed(2)}
                    </text>
                  </g>
                )
              })}

              {dagLayout.nodes.map((node) => {
                const label = node.id.length > 20 ? `${node.id.slice(0, 19)}…` : node.id
                const stroke =
                  node.role === 'target'
                    ? '#22d3ee'
                    : node.role === 'driver'
                      ? '#10b981'
                      : node.role === 'spurious'
                        ? '#f59e0b'
                        : '#475569'
                const fill =
                  node.role === 'target'
                    ? '#083344'
                    : node.role === 'driver'
                      ? '#022c22'
                      : node.role === 'spurious'
                        ? '#451a03'
                        : '#0f172a'

                return (
                  <g key={node.id}>
                    <title>{node.id}</title>
                    <rect
                      x={node.x - 84}
                      y={node.y - 18}
                      width={168}
                      height={36}
                      rx={8}
                      fill={fill}
                      stroke={stroke}
                      strokeWidth={1.6}
                    />
                    <text
                      x={node.x}
                      y={node.y + 4}
                      textAnchor="middle"
                      fontSize="11"
                      fontWeight="600"
                      fontFamily="monospace"
                      fill="#f8fafc"
                    >
                      {label}
                    </text>
                  </g>
                )
              })}
            </svg>
          </div>

          <div className="mt-3 grid grid-cols-1 gap-1.5 sm:grid-cols-2">
            {explainData.causal_graph.edges.map((edge, idx) => (
              <div
                key={`${edge.source}->${edge.target}-${idx}`}
                className="flex items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950/70 px-2.5 py-1.5 font-mono text-[10px]"
              >
                <span className="truncate text-slate-200">
                  {edge.source} <span className="text-slate-500">→</span> {edge.target}
                </span>
                <span
                  className={`shrink-0 rounded px-1.5 py-0.5 font-semibold ${
                    edge.type === 'causal'
                      ? 'bg-emerald-500/15 text-emerald-300'
                      : 'bg-amber-500/15 text-amber-300'
                  }`}
                >
                  {edge.type.toUpperCase()} ({edge.strength.toFixed(2)})
                </span>
              </div>
            ))}
          </div>
        </div>

        {/* Epistemic Scope Clarification & Assumptions */}
        <div className="flex flex-col justify-between space-y-3 rounded-xl border border-slate-800 bg-slate-900/75 p-4 lg:col-span-5">
          <div className="space-y-3">
            <div className="rounded-lg border border-cyan-500/40 bg-cyan-950/30 p-3">
              <div className="flex items-center gap-2 font-mono text-xs font-bold text-cyan-200">
                <Info className="h-4 w-4 shrink-0 text-cyan-300" aria-hidden="true" />
                Epistemic Guardrail: Correlation ≠ Causation
              </div>
              <p className="mt-1 text-xs leading-relaxed text-cyan-100/85">
                Additive SHAP and LIME surrogates measure associational feature sensitivity under
                observational perturbations. Causal Do-Effect weights attenuate confounded proxies
                only within the verified structural assumptions below.
              </p>
            </div>

            <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
              <h4 className="flex items-center gap-1.5 font-mono text-[11px] font-semibold text-emerald-300">
                <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                EXPLICIT CAUSAL ASSUMPTIONS
              </h4>
              <ul className="mt-2 space-y-1.5 text-xs text-slate-300">
                {toStringList(explainData.causal_graph.causal_assumptions).map((item, idx) => (
                  <li key={idx} className="flex gap-2">
                    <span className="font-mono text-emerald-400">•</span>
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
              <h4 className="flex items-center gap-1.5 font-mono text-[11px] font-semibold text-amber-300">
                <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
                IDENTIFIABILITY LIMITATIONS &amp; SCOPE
              </h4>
              <ul className="mt-2 space-y-1.5 text-xs text-slate-300">
                {toStringList(explainData.causal_graph.limitations).map((item, idx) => (
                  <li key={idx} className="flex gap-2">
                    <span className="font-mono text-amber-400">!</span>
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>

          <div className="rounded-lg border border-slate-800 bg-slate-950/80 px-3 py-2 font-mono text-[10px] text-slate-400">
            Nodes: {explainData.causal_graph.nodes.length} · Causal Edges:{' '}
            {explainData.causal_graph.edges.filter((e) => e.type === 'causal').length} · Spurious
            Edges: {explainData.causal_graph.edges.filter((e) => e.type === 'spurious').length}
          </div>
        </div>
      </section>

      {/* 5. Comparative Validation Benchmark Table */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/75 p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
              <Cpu className="h-4 w-4 text-teal-300" aria-hidden="true" />
              3-Dataset Comparative Validation Benchmark ({benchmarkData.datasets.join(' · ')})
            </h3>
            <p className="mt-0.5 text-xs text-slate-400">
              Head-to-head evaluation comparing standalone LIME, standalone SHAP, fixed 50/50 Blend,
              and Proposed Adaptive CausalSHAP-LIME across fidelity, causal precision, noise stability,
              and adversarial robustness.
            </p>
          </div>
          <button
            type="button"
            disabled={isBenchmarking}
            onClick={() => void runBenchmark(noiseSigma, adversarialEps)}
            className="inline-flex min-h-[34px] items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1 text-xs font-medium text-slate-200 hover:bg-slate-700 disabled:opacity-50"
          >
            <RefreshCw
              className={`h-3.5 w-3.5 ${isBenchmarking ? 'animate-spin' : ''}`}
              aria-hidden="true"
            />
            Re-Run Benchmark
          </button>
        </div>

        {/* Benchmark KPI Cards */}
        <div className="mt-3 grid grid-cols-1 gap-3 font-mono text-xs sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-lg border border-emerald-500/30 bg-emerald-950/25 p-3">
            <div className="text-slate-400">MEAN STABILITY GAIN</div>
            <div className="mt-1 text-lg font-bold text-emerald-300 tabular-nums">
              +{benchmarkData.summary_kpis.mean_stability_gain_pct.toFixed(1)}%
            </div>
            <div className="text-[11px] text-slate-300">Hybrid vs. standalone LIME</div>
          </div>
          <div className="rounded-lg border border-cyan-500/30 bg-cyan-950/25 p-3">
            <div className="text-slate-400">CAUSAL PRECISION@3</div>
            <div className="mt-1 text-lg font-bold text-cyan-300 tabular-nums">
              {benchmarkData.summary_kpis.causal_precision_at_3_pct.toFixed(1)}%
            </div>
            <div className="text-[11px] text-slate-300">True causal parent recovery</div>
          </div>
          <div className="rounded-lg border border-teal-500/30 bg-teal-950/25 p-3">
            <div className="text-slate-400">ADVERSARIAL DRIFT REDUCTION</div>
            <div className="mt-1 text-lg font-bold text-teal-300 tabular-nums">
              {benchmarkData.summary_kpis.adversarial_drift_reduction_pct.toFixed(1)}%
            </div>
            <div className="text-[11px] text-slate-300">Under explanation-fooling attacks</div>
          </div>
          <div className="rounded-lg border border-slate-700 bg-slate-950/80 p-3">
            <div className="text-slate-400">BENCHMARK RUNTIME</div>
            <div className="mt-1 text-lg font-bold text-white tabular-nums">
              {benchmarkData.summary_kpis.benchmark_runtime_ms.toFixed(1)} ms
            </div>
            <div className="text-[11px] text-slate-300">
              {benchmarkData.datasets.length} datasets evaluated
            </div>
          </div>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-12">
          {/* Benchmark Chart */}
          <div className="rounded-lg border border-slate-800 bg-slate-950/75 p-3 lg:col-span-5">
            <div className="mb-2 font-mono text-[11px] font-semibold text-slate-300">
              Method Comparison Across Core Trust Dimensions (%)
            </div>
            <div className="h-[240px] w-full min-w-[240px]">
              <ResponsiveContainer width="100%" height={240} minWidth={240}>
                <BarChart
                  data={benchmarkChartData}
                  margin={{ top: 8, right: 8, left: -16, bottom: 8 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis
                    dataKey="method"
                    tick={{ fill: '#cbd5e1', fontSize: 10 }}
                    axisLine={{ stroke: '#334155' }}
                    tickLine={false}
                  />
                  <YAxis
                    domain={[0, 100]}
                    tick={{ fill: '#94a3b8', fontSize: 10 }}
                    axisLine={{ stroke: '#334155' }}
                    tickLine={false}
                  />
                  <Tooltip
                    cursor={{ fill: 'rgba(148, 163, 184, 0.10)' }}
                    contentStyle={{
                      backgroundColor: '#0f172a',
                      borderColor: '#334155',
                      borderRadius: '8px',
                      fontSize: '11px',
                      color: '#f8fafc',
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: '10px' }} />
                  <Bar dataKey="Causal P@3 (%)" fill="#10b981" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="Noise Cosine (%)" fill="#38bdf8" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="Adv Stability (%)" fill="#2dd4bf" radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Comparative Validation Table */}
          <div className="overflow-x-auto rounded-lg border border-slate-800 bg-slate-950/75 p-3 lg:col-span-7">
            <div className="mb-2 font-mono text-[11px] font-semibold text-slate-300">
              Quantitative Validation Matrix (LIME vs SHAP vs 50/50 Blend vs Proposed Adaptive CausalSHAP-LIME)
            </div>
            <table className="w-full min-w-[680px] border-collapse text-left font-mono text-[11px]">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400">
                  <th className="py-2 pr-2">Method</th>
                  <th className="py-2 pr-2 text-right">Local R²</th>
                  <th className="py-2 pr-2 text-right">Causal P@3</th>
                  <th className="py-2 pr-2 text-right">Spurious Suppr.</th>
                  <th className="py-2 pr-2 text-right">Cosine</th>
                  <th className="py-2 pr-2 text-right">Spearman ρ</th>
                  <th className="py-2 pr-2 text-right">Lipschitz ↓</th>
                  <th className="py-2 pr-2 text-right">Adv Stab.</th>
                  <th className="py-2 text-right">CI Width ↓</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {benchmarkData.methods.map((row) => {
                  const isProposed = row.method.toLowerCase().includes('proposed')
                  return (
                    <tr
                      key={row.method}
                      className={
                        isProposed
                          ? 'bg-emerald-950/30 font-semibold text-emerald-100'
                          : 'text-slate-300'
                      }
                    >
                      <td className="py-2.5 pr-2">
                        <span className={isProposed ? 'text-emerald-300' : 'text-slate-200'}>
                          {row.method}
                        </span>
                      </td>
                      <td className="py-2.5 pr-2 text-right tabular-nums">
                        {row.local_fidelity_r2.toFixed(3)}
                      </td>
                      <td className="py-2.5 pr-2 text-right tabular-nums">
                        {formatPctMaybeUnit(row.causal_precision_at_3, 1)}
                      </td>
                      <td className="py-2.5 pr-2 text-right tabular-nums">
                        {row.spurious_suppression_pct.toFixed(1)}%
                      </td>
                      <td className="py-2.5 pr-2 text-right tabular-nums">
                        {row.noise_cosine.toFixed(3)}
                      </td>
                      <td className="py-2.5 pr-2 text-right tabular-nums">
                        {row.noise_spearman.toFixed(3)}
                      </td>
                      <td className="py-2.5 pr-2 text-right tabular-nums">
                        {row.lipschitz_constant.toFixed(3)}
                      </td>
                      <td className="py-2.5 pr-2 text-right tabular-nums">
                        {formatPctMaybeUnit(row.adversarial_stability, 1)}
                      </td>
                      <td className="py-2.5 text-right tabular-nums">
                        {row.mean_uncertainty_width.toFixed(3)}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </div>
      </section>
    </div>
  )
}
