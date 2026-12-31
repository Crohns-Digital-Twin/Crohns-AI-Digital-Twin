# CrohnTwin V3

This review copy contains the supplied V3 pipeline and the 3D timeline for the surgery cohort. It keeps the paired-tissue experiment separate. Use a private repository with approved reviewers.

## Read the source

| Component | Location |
|---|---|
| Cohort preparation and training | [Preparation](Src/data_prep.py) and [training](Src/train.py) |
| Surgery-time risk, explanations and simulation | [Twin engine](Src/twin/) |
| Literature retrieval and symptom analysis | [Retrieval](Src/rag/) and [microbiome](Src/microbiome/) |
| Dashboard generator | [Export source](Src/demo/) |
| Dashboard and 3D view | [Dashboard](Views/Crohn_Twin_Demo.html.template) and [timeline](Views/Crohn_Twin_3D.html.template) |
| Evaluation and verification | [Original tests](tests/) and [aggregate evidence](Evidence/) |

All 30 original Python source and test files are preserved. Each view template retains the source with one embedded record collection replaced by a marker. Some original default selectors use example identifiers. The review folder omits participant records, fitted model binaries, raw data and case reports. The 196 surgery records and the separate symptom records remain in the original local exports. Months 12, 18 and 24 in the timeline are simulations. The display reads stored estimates.

## Open the views locally

For a direct demo, open START_HERE.html in your separately extracted local V3 archive. Keep the original ZIP and its extracted files outside the Git checkout.

If you already have authorized access to the original CrohnTwin_V3_VSCode.zip, the following optional PowerShell command rebuilds both views from the templates and the original payloads. Run it from this folder in VS Code with Python 3.12. Adjust the path if needed.

```powershell
python .\restore_views.py "$HOME\Downloads\CrohnTwin_V3_VSCode.zip"
```

Open local_views/START_HERE.html with Edge or Chrome. WebGL is required for the timeline. No server or database is necessary. The helper verifies file hashes, refuses to overwrite an existing folder and has no network calls. The local_views directory is excluded from Git. If the original archive is missing, review the templates directly. Never commit the archive or generated local views.

## Understand the evidence

The original held-out surgical evaluation tested 40 of 196 participants. Its clinical AUROC was 0.5950, and the mixed model scored 0.4425. The transition MAE of 0.3202 beat persistence but was worse than the training-mean comparator of 0.305926. The 0.3003 baseline in the archived JSON used the test mean. Use the training-mean comparator for discussion.

The saved V3 test log reports 23 passes after two IBDMDB inputs were restored in the separate test environment. A fresh checkout alone cannot run the full data-backed suite. For a full reproduction, provision the permitted GEO expression matrix and annotation separately and restore the two IBDMDB inputs specified in Src/microbiome/ibdmdb.py. In an isolated Python environment install requirements-sim.txt, then run python -m pytest tests. Some scripts may generate local outputs. Review them before staging.

## Grad 1 scope

This folder supports a code review. The final thesis, course management records, signed author contributions, final slide deck, poster and evidence of a live defense must be checked separately. Use research outputs only for educational review.
