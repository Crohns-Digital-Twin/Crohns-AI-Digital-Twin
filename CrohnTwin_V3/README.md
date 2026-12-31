# CrohnTwin V3

The surgery model and the symptom study use separate populations. The first covers 196 surgery participants. The second uses IBDMDB visits. The paired-tissue study is tracked separately.

## Unified 3D viewer

[Open the unified viewer guide](unified/) for public synthetic cases, private Python inference and a standalone offline replay. See the [aggregate checks](Evidence/unified_checks.txt). The older restored pages below remain separate inputs for cross-checks. Their score differences now use the same rounding rule. The dashboard handles missing symptom observations, missing forecast extensions and the histogram caption.

## Run the tests

Use a Python 3.12 environment in this directory. For example, in a GitHub Codespaces terminal, begin at the repository root and run the following commands.

~~~bash
cd CrohnTwin_V3
python -m pip install -r requirements-sim.txt
python -m pytest -q -m "not study_data" tests
~~~

The 17 tests in this selection run without patient files. Four regression tests check the clinical and mixed routes. In the clinical route, the score and explanation use only sex and smoking. The transition model still receives the gene profile. A fixed clinical input therefore yields a constant clinical score across simulated visits.

To run all 27 tests, provide the following files in an authorized private workspace. The unfiltered test command still requires all three inputs.

| Relative path | Purpose |
|---|---|
| Data/Raw/IBDMDB/hmp2_meta.csv | IBDMDB visit metadata |
| Data/Raw/IBDMDB/taxonomic_profiles.tsv.gz | Taxonomic profiles |
| Data/Processed/literature/corpus.json | Archived literature corpus for explanation tests |

The [IBDMDB loader](Src/microbiome/ibdmdb.py) records the source locations. Rebuilding the corpus with [the literature tools](Src/rag/) may produce different results from the archived corpus.

~~~bash
python -m pytest -q tests
~~~

## Reproduce the surgery model

Use an isolated private copy. The model also needs Data/Raw/GSE186582_series_matrix.txt.gz and Data/Raw/GPL570.annot.gz. Training writes model files and metrics. Keep those outputs private and preserve earlier runs separately. Run these commands from CrohnTwin_V3.

~~~bash
python -m Src.data_prep
python -m Src.train
python -m Src.simulate --examples 1 --risk-model clinical --horizon 24 --no-rag --out Outputs/clinical_example.json
python -m Src.simulate --examples 1 --risk-model clinical_genes --horizon 24 --no-rag --out Outputs/mixed_example.json
~~~

These commands demonstrate inference. The automatic example may come from the training set. Use the held-out evaluation for performance estimates.

## Open the views locally

The [dashboard](Views/Crohn_Twin_Demo.html.template) and [timeline](Views/Crohn_Twin_3D.html.template) contain a placeholder for case records. If you have authorized access to the original CrohnTwin_V3_VSCode.zip archive, keep it outside the checkout. From this directory, run the following command with its actual path.

~~~powershell
python .\restore_views.py "$HOME\Downloads\CrohnTwin_V3_VSCode.zip"
~~~

Open local_views/START_HERE.html in a desktop browser with WebGL. The helper verifies the original pages and the restored output, keeps the original start page and refuses to overwrite an existing folder. The revised labels preserve the stored scores. The views display a retrospective export and do not run Python or update after training. Never publish the restored HTML.

## Interpret the results

The [archived evaluation](Evidence/train_metrics.json) used 40 held-out participants. The clinical AUROC was 0.5950. The mixed fit selected 99 genes and smoking and scored 0.4425. The follow-up biopsy at month 6 is measured at the outcome visit. The updated path uses it only when available. The other path forecasts from surgery. All subsequent time points are simulated.

The transition MAE was 0.3202. Carrying the initial profile forward scored 0.5195 and the training mean scored 0.305926. The [original comparator](Evidence/refit_comparison.txt) of 0.3003 used the test mean. Use the training mean for comparison. The previous 23-test log predates the four clinical regression tests. No clinical validation or treatment recommendation is implied.
