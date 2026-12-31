# 10 — Paired-tissue transcriptomic analysis: pre-declared protocol

**Status: written and SHA-256-locked on 14 Dec 2026 BEFORE any paired-tissue model was fitted.** The lock hash and time are in `paired_tissue/PROTOCOL_LOCK.txt`. Results are reported in `09_MODEL_RESULTS_VERIFICATION.md` §5 and `paired_tissue/results/`. Anything changed after the lock is listed in a "Deviations" section at the end of the results, never silently.

What was known when this was written (descriptive only, no models): the paired cohort has 139 patients; 78 have Rutgeerts ≥i2 and 101 have >i0; 39 of 139 received postoperative anti-TNF; 40 smoke. The earlier pilot (M0M only, n=147) found the 4-module model at AUROC .49 and sex+smoking at about .61. Those prior results are why expectations here are low; this is an **exploratory** analysis, not a confirmatory one.

## 1. Research question
Can paired transcriptomic profiles from the inflamed ileum (M0I) and the ileal resection margin (M0M), both taken at surgery, improve explainable prediction of endoscopic recurrence at the ~6-month colonoscopy beyond baseline clinical variables?

## 2. Data
- Source: GSE186582 Series Matrix (SHA-256 9ff2a598…5b51), RMA log2, 20,186 probe sets (one per gene), GPL570.
- Unit of analysis: **patient**. One row per patient, one outcome per patient.
- Eligible: CD patients whose prefix has both an M0I and an M0M specimen (n = 139). Controls excluded. **M6 never used as a predictor.**
- All experiments E1–E8 use **the same 139 patients** and **the same outer folds**.

## 3. Outcomes
- Primary: Rutgeerts ≥i2 (i2a, i2b, i3, i4) vs i0/i1, derived from `rutgeerts`, never from `rutgeertrec`.
- Sensitivity (E8): Rutgeerts >i0.
- Unknown or missing grades: excluded (none expected).

## 4. Predictors allowed
- Clinical: `gender`, `smoking` (binary). Caveat pre-declared: GEO does not state when smoking was recorded.
- **Forbidden:** `postoperative anti tnf treatment` (happens after surgery), anything from M6, `rutgeertrec`, titles, GSM IDs.
- Expression features: the pilot's fixed panel (`panel.json`, 4 modules; 30 of 32 genes present on GPL570 matrix are used exactly as in the pilot's shared list: CLDN4 and COL3A1 excluded for comparability with the pilot even though they exist in GPL570). Module score = mean of within-sample percentile ranks across the 16,674 shared genes (identical to the pilot's prepare.py). Because ranks are computed inside each sample, no information crosses samples.

## 5. Experiments
| ID | Predictors | # params |
|---|---|---|
| E1 | Training-fold prevalence (no model) | 0 |
| E2 | Sex + smoking | 2 |
| E3 | M0I 4 module scores | 4 |
| E4 | M0M 4 module scores | 4 |
| E5 | M0I + M0M module scores | 8 |
| E6 | Within-patient delta (M0I − M0M), 4 modules | 4 |
| E7 | Sex + smoking + M0I + M0M modules | 10 |
| E8 | E2, E4, E5, E7 repeated with >i0 endpoint | — |
| S1 (secondary) | Genome-wide: M0I and M0M genes, 500 most variable per tissue **selected inside each training fold**, L2 logistic | 1,000 candidates |
| S2 (secondary) | E2, E5, E7 restricted to patients without postoperative anti-TNF | — |

## 6. Model and validation
- Model: L2-penalised logistic regression, StandardScaler fitted on training folds only, C ∈ {0.01, 0.1, 1, 10} tuned by inner 4-fold stratified CV on negative log loss.
- Outer CV: 5-fold StratifiedGroupKFold (group = patient). **Primary partition seed 411**; plus **20 repeated partitions (seeds 1–20)**, identical across all models.
- No oversampling, no SMOTE, no synthetic patients, no external labels, no threshold tuning on test folds.

## 7. Metrics
On pooled out-of-fold predictions of the primary partition: AUROC, AUPRC, Brier score, calibration intercept and slope, sensitivity, specificity, balanced accuracy at a **pre-declared threshold = training-fold prevalence**. 95% CIs by 2,000 patient-level bootstrap resamples (conditional on fitted models; known to be too narrow). Across the 20 repeats: median and range of AUROC and Brier.

Paired comparisons (same patients, same folds): ΔAUROC and ΔBrier for E3–E7 vs E2, and E3–E7 vs E1 (Brier only), with paired bootstrap 95% CI.

Explainability: per-patient signed contributions = coefficient × standardised value (exact log-odds decomposition); feature stability = fraction of the 100 outer fits (20 repeats × 5 folds) in which each coefficient is positive, plus mean and SD.

## 8. Decision rule (pre-declared)
A paired-tissue model "adds value" only if, for ≥i2, **its paired ΔAUROC vs E2 has a 95% CI whose lower bound is > 0 AND its ΔBrier vs E2 is < 0**, and the median ΔAUROC across 20 repeats is > 0. Seven primary comparisons, so any single nominal win is interpreted with Holm correction in mind. With n = 139 the minimum detectable AUROC against .5 is about .63, so a null result is expected to be inconclusive, not proof of no biology.

## 9. What would NOT be claimed
No clinical use, no causal or mechanistic claims, no "validated" wording, no claim of novelty without the literature check in `13_RESEARCH_GAP_AND_NOVELTY.md`.
