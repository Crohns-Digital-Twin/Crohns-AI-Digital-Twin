# Paired surgical tissue study in 139 participants

**Research question**  
Does gene expression in two tissues collected during the same operation improve prediction of endoscopic recurrence beyond recorded sex and smoking?

This is a standalone retrospective analysis of [GSE186582](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE186582). It runs separately from the V3 simulation, dashboard and 3D viewer. It supplies no model, data or configuration to those components.

[Study report](study_docs/CrohnTwin_139_Methodology.pdf) · [Original protocol](study_docs/10_PAIRED_TISSUE_RESEARCH_PROTOCOL.md) · [Primary metrics](study_docs/metrics_primary_partition.csv) · [Repeated validation](study_docs/repeated_cv_summary.csv)

## Findings

Each of the 139 people contributed an inflamed ileal specimen (M0I) and a proximal resection margin specimen (M0M). The 278 specimens form 139 paired records. There were 78 events (Rutgeerts i2a, i2b, i3 or i4) and 61 non-events (i0 or i1) at the first postoperative assessment.

| Model | Inputs | Primary AUROC | Average precision | Brier score | Median AUROC over 20 repeats |
|---|---|---:|---:|---:|---:|
| E2 | Recorded sex and smoking | 0.5724 | 0.6467 | 0.2309 | 0.5876 |
| E5 | Eight module scores across both sites | 0.5200 | 0.5686 | 0.2470 | 0.5163 |
| E7 | Clinical inputs and all eight scores | **0.6541** | 0.6565 | 0.2282 | 0.6257 |

**Interpretation.** Adding both tissues to the clinical reference raised the primary AUROC by 0.0817. The archived paired 95% interval extended from −0.000011 to +0.1640. It includes zero, so the prespecified added-value criterion was not met. The combined model had a slightly better primary Brier score but a worse median Brier score across repeats. Intervals condition on fixed out-of-fold predictions and omit model training uncertainty.

A later, exploratory comparison found AUROC 0.6543 for clinical inputs plus M0I and 0.6280 for clinical inputs plus M0M on the same primary partition. There was no clear benefit from adding the margin to M0I. The [follow-up runs](paired_study/results/paired_runs.csv) and [contrasts](paired_study/results/paired_contrasts.csv) use the same participants. The later contrast check used 10,000 bootstrap resamples instead of the 2,000 in the [original contrasts](study_docs/paired_differences.csv).

## How the study works

1. Use one outcome per patient. Exclude follow-up biopsies, treatment after surgery and identifiers from all predictors. Confirm the timing of smoking ascertainment before prospective use.
2. Take the median of mapped probes per gene. Rank genes within each specimen across 16,674 shared genes. Average the percentile ranks in each of four predefined modules. The retained set covers 30 of the 32 genes in the [panel](archive/panel.json). CLDN4 and COL3A1 were excluded for comparability.
3. The modules cover interferon response, epithelial barrier, innate inflammation and matrix remodeling. Four scores per site yield eight values for each pair.
4. Use the same five patient-grouped outer folds for all models, with seed 411. Fit scaling within training folds. Choose the L2 logistic regularization parameter in four inner folds by log loss. Pool predictions from held-out folds. Repeat with seeds 1–20 to assess sensitivity to partitions.

The original study also evaluated the alternative endpoint above i0 for all E1–E7 models, added E4 to the comparison excluding postoperative anti-TNF recipients, and used five repeat partitions for the secondary genome-wide arm. The [protocol record](study_docs/PROTOCOL_LOCK.txt) checks document integrity. Paths within the original protocol refer to the private research archive.

These results concern internal evaluation of baseline prediction. The overlapping 196-person study uses a different population and evaluation procedure. Comparing the two headline AUROCs cannot establish which feature strategy works better. No clinical use or treatment recommendation is supported.

## Verify the public records

From this folder, run the following with Python 3.12. The six checks use only the Python standard library.

```sh
python -B paired_study/verify_study.py -v
```

The checks cover patient counts, partition-level run records, paired contrasts, the protocol digest, agreement with the primary and repeated metrics, and the empty demonstration template.

## Refit privately

The public folder contains source code, aggregate tables and documentation. Individual rows, fitted weights and the generated teaching page referenced in the report are intentionally excluded. Work in an isolated environment. Use new paths outside the repository for all outputs.

The [original pipeline](archive/paired_tissue.py) and [series parser](archive/geo_parse.py) are archived research code. The original pipeline requires the compressed series matrix, the original pilot directory with panel.json and out/{GPL570.csv.gz, GPL17586.csv.gz, development.csv}, and an existing, empty private output directory. It writes participant-level records. Keep these outputs private.

The refits below use an authorized copy of the original review folder. MASTER must contain results/patient_table.csv and paired_tissue/results/{paired_module_scores.csv, oof_contributions.csv, repeated_cv.csv}. Archived prediction files serve as verification targets only. Replace MASTER and PRIVATE with absolute paths. The optional last step generates the teaching page using invented profiles and coefficients fitted to a training fold.

```sh
python -m pip install -r paired_study/requirements.txt
python -B paired_study/paired_study.py "MASTER" "PRIVATE/refit"
python -B paired_study/refit_e5.py "MASTER" "PRIVATE/refit/e5_runs.csv"
python -B paired_study/build_demo.py "MASTER" "PRIVATE/paired_demo.html"
```
