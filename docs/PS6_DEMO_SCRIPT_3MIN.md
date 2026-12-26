# AuraGuard TrustXAI (PS-6) — 3-Minute Live Jury Demo Script

**Problem Statement:** Cybersecurity PS-6 (`tests/Cybersecurity.pdf`) / Defense PS-02 — *Trustworthy, Causal and Uncertainty-Aware Explainable AI*  
**Live Workbench URL:** `http://localhost:5173/?tab=xai` (**`Trustworthy XAI (PS-6)`** tab)  
**Repository:** `https://github.com/royal5493/AuraGuard`  
**Team AuraGuard:** Chaitanya Thurangi (`@CHAITANYA-THURANGI`) · Jaswanth (`@royal5493`) · Tanvi Patibandla (`@TanviPatibandla`)

---

## Pre-Demo 60-Second Startup Checklist

Run from repository root (`c:\projects\AuraGuard`):

```powershell
# 1. Verify PS-6 XAI engine & API tests (optional sanity check: 9/9 passing)
python -m pytest -v tests/test_xai_engine.py tests/test_xai_api.py

# 2. Terminal 1 — Start FastAPI backend (:8000)
python scripts/init_keys.py
uvicorn backend.main:app --host 0.0.0.0 --port 8000

# 3. Terminal 2 — Start React Vite UI (:5173, proxies /api -> :8000)
cd frontend
npm run dev -- --host 0.0.0.0 --port 5173
```

Open **`http://localhost:5173/?tab=xai`** in Chrome and confirm the green **`● LIVE XAI ENGINE`** badge in the header banner before starting the timer.

---

## Timed 0:00–3:00 Click-and-Speak Walkthrough

### Beat 1 (`0:00 – 0:45`) — Spurious Proxy Isolation & Conformal Reliability Tiers (`causal_synthetic`)

1. **Click:** Confirm **`DATASET`** is set to **`Synthetic Structural Causal Model (SCM) (causal_synthetic)`** and **`SAMPLE PRESET`** is **`HIGH_RISK`** (`high_risk_confounded`).
2. **Point on screen:**
   - Look at **`Feature Attribution Comparison`** (Recharts chart) and the **`Feature Attribution Ledger`** table:
     - Observational SHAP (`0.083`) and LIME (`0.099`) assign credit to **`X3_confounder_proxy`**, even though it has **zero causal effect** (`Causal Do = 0.000`).
     - Our Adaptive CausalSHAP-LIME Hybrid crushes `X3_confounder_proxy` down to **`0.004`** (flagged **`SPURIOUS PROXY`**) while ranking true causal parents **`X0_true_risk` (`0.174`)**, **`X2_temporal_lag` (`0.159`)**, and **`X1_dose_load` (`0.138`)** cleanly at the top.
   - Scroll briefly to **`Structural Causal Graph (DAG)`**: highlight the solid emerald causal edges vs. the dashed amber confounding pathway from `Latent_Confounder_C -> X3_confounder_proxy`.
3. **Click:** Change **`SAMPLE PRESET`** to **`BORDERLINE`** (`borderline_proxy_trap`).
4. **Point on screen:** Watch **`PREDICTION & CONFORMAL TIER`** switch immediately from **`HIGH RELIABILITY`** (`0.152`) to **`LOW RELIABILITY`** (`0.784`) while `gamma_causal` increases automatically (`0.34 -> 0.42`) to guard against proxy inflation.
5. **Say:**
   > *"Standard SHAP and LIME get fooled by correlated proxy variables and output blind confidence. Our causal analyzer uses precision-matrix partial correlations and Pearl `do(X)` interventions to isolate true causal parents, while split-conformal calibration automatically flags borderline ambiguity as LOW reliability."*

---

### Beat 2 (`0:45 – 1:40`) — AuraGuard MIT-BIH Clinical ECG Case (`auraguard_ecg`)

1. **Click:** Change **`DATASET`** to **`AuraGuard MIT-BIH ECG + Clock Drift Proxy (auraguard_ecg)`** and keep **`SAMPLE PRESET`** on **`ARRHYTHMIA_SUSPECTED`** (`mitbih_119_arrhythmia`).
2. **Point on screen:**
   - Header KPIs show **`ARRHYTHMIA_SUSPECTED`** (**`95.9%`**, **`HIGH RELIABILITY`**, conformal uncertainty **`±0.151`**) and dynamic weights **`α=0.50 · β=0.14 · γ=0.36`** (`Local R² = 0.491`).
   - Point out the smoking gun in the chart/table:
     - **Standalone SHAP** ranks synthetic wearable **`sensor_clock_drift` (#1, `0.153`)** *higher* than true cardiac HRV **`rmssd` (`0.148`)**.
     - **Proposed Hybrid** suppresses `sensor_clock_drift` by **95.4%** (`0.153 -> 0.007`, `Causal Do = 0.000`) and elevates physiological **`rmssd` (`0.129`)**, **`max_amp` (`0.123`)**, and **`std` (`0.070`)** as Top-3 causal drivers.
3. **Click:** In **`Feature Attribution Comparison`**, click **`Hybrid ±90% CI`** pill to show the bootstrap 90% confidence error bars (`rmssd [0.091, 0.165]`, `max_amp [0.092, 0.158]`).
4. **Point on screen:** Point to **`Epistemic Guardrail: Correlation ≠ Causation`** next to the DAG, noting explicit **`CAUSAL ASSUMPTIONS`** and **`IDENTIFIABILITY LIMITATIONS`**.
5. **Say:**
   > *"On real MIT-BIH record 119 ECG telemetry, standalone SHAP blames synthetic firmware clock drift more than heart-rate variability. Our hybrid suppresses device drift by 95% with tight 90% bootstrap confidence bounds—while explicitly stating its DAG assumptions."*

---

### Beat 3 (`1:40 – 2:25`) — Live Noise Stability, PGD Fooling Audit & Adaptive Controls

1. **Point on screen (`auraguard_ecg #0`):**
   - Look at **`STABILITY UNDER NOISE (σ = 0.08)`**: Hybrid holds **`0.998`** Cosine similarity and **`0.440`** Lipschitz `L_e` vs. LIME **`0.882`** Cosine and **`3.388`** Lipschitz (**`7.7x` smoother** on this ECG epoch).
   - Look at **`ADVERSARIAL AUDIT (ε=0.15)`**: **`FOOLING DETECTED`** — our `PGD L_inf` explanation-fooling probe keeps `ARRHYTHMIA_SUSPECTED` invariant (**`NO (Invariant)`**), yet **LIME shifts `50.3%`** while **Proposed Hybrid shifts only `3.2%`**.
2. **Click / Drag:**
   - Drag **`NOISE σ`** slider from `0.08` to **`0.16`** and **`ADVERSARIAL ε`** slider from `0.15` to **`0.25`** (auto-debounces `POST /api/v1/xai/explain`).
   - Toggle **`ADAPTIVE MODE`** buttons: click **`SHAP+`**, then **`LIME+`**, then back to **`Auto`** to watch **`(α SHAP, β LIME, γ Causal)`** adapt live.
   - *(Optional 5-sec tweak)* Open **Interactive Feature Vector Perturbation**, raise `sensor_clock_drift` to `2.50` and click **`Analyze Explanation`** (then **`Reset Preset`**) to show `sensor_clock_drift` stays suppressed.
3. **Say:**
   > *"Under Gaussian sensor noise and PGD explanation-fooling attacks that try to hijack LIME without flipping the classifier, our Huber-IRLS surrogate and causal anchor keep drift down to 3.2% and immediately raise a FOOLING DETECTED alert."*

---

### Beat 4 (`2:25 – 3:00`) — Multi-Dataset Empirical Benchmark & Clinical Oncology Cross-Check

1. **Click:** Briefly switch **`DATASET`** to **`Wisconsin Breast Cancer + Site Bias Proxy (breast_cancer)`** (`MALIGNANT`) to confirm `hospital_site_proxy` is isolated (`Causal Do = 0.000`, `α=0.66, β=0.02, γ=0.32` auto-throttling unstable LIME).
2. **Scroll & Click:** Scroll to **`3-Dataset Comparative Validation Benchmark`** and click **`Re-Run Benchmark`** *(or **`Run Full 3-Dataset Benchmark`** in the header; completes in `~7.3s`)*.
3. **Read Live KPIs & Matrix on Screen:**
   - **UI KPI Cards:** **`+11.6%`** Mean Stability Gain vs. LIME, **`100.0%`** Causal Precision@3, **`69.8%`** Adversarial Drift Reduction.
   - **Matrix & Coverage Breakdown:**
     - **Cosine Stability:** **`0.982`** (`+0.102` over Standalone LIME `0.880`)
     - **Lipschitz Reduction:** **`65.2%`** lower (`1.239` vs. LIME `3.556`)
     - **Spurious Proxy Leakage:** **`0.0%`** in Top-3 (vs. SHAP **`83.3%`** and 50/50 Blend **`72.2%`**)
     - **Adversarial Shift:** **`11.6%`** (vs. LIME **`38.6%`**)
     - **Uncertainty Coverage:** **`96.7%`** (Split-Conformal `93.3%` SCM / `100.0%` WDBC / `91.3%` ECG + 24x Bootstrap CI) vs. `0.0%` for baselines.
4. **Closing Line (`2:55 – 3:00`):**
   > *"Across synthetic SCM, clinical breast cancer, and MIT-BIH ECG telemetry, AuraGuard TrustXAI achieves 100% causal Top-3 precision, 65% tighter Lipschitz smoothness, and 96.7% uncertainty coverage—100% deterministic, fast, and auditable."*

---

## Rapid Judge Q&A Reference

1. **Does `Exact SHAP` scale past 9 features?**  
   For `M <= 9`, `compute_exact_shap()` evaluates all `2^M` coalitions exhaustively (zero sampling variance). For `M > 9`, it automatically switches to **Antithetic Paired Kernel SHAP** with constrained WLS enforcing the exact Shapley efficiency axiom `sum(phi) + base_value = f(x)`.
2. **How do you prevent circular causal claims?**  
   Every explanation explicitly prints `Epistemic Guardrail: Correlation != Causation`, `causal_assumptions` (DAG acyclic sufficiency, unconfounded audit reference), and `limitations` inside both the JSON API and UI.
3. **How is the PGD adversarial check executed without deep-net gradients?**  
   `evaluate_adversarial_robustness()` runs finite-difference coordinate probes + multi-feature PGD projected ascent inside `||(x' - x)/feature_std||_inf <= eps`, deliberately searching for class-preserving explanation hijacks (Slack et al. signature) and flagging divergence `> 0.30`, silent drift `> 18%`, or `> 3.2 SD` out-of-manifold shifts.
4. **How does PS-6 connect to the rest of AuraGuard?**  
   `trust_xai/datasets.py` imports AuraGuard's pinned Random Forest (`model_v1.joblib`) and 6-feature HRV extractor (`backend/inference.py`), pairing cryptographic `Ed25519` + `batch_merkle_root` ingestion with causal, uncertainty-calibrated explanations.
