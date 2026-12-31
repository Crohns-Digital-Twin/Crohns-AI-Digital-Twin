# Crohn’s AI Digital Twin

[Explore the V3 project](CrohnTwin_V3/) · [Run the tests](CrohnTwin_V3/#run-the-tests) · [Review the evaluation](CrohnTwin_V3/Evidence/)

This research prototype estimates a six-month postoperative recurrence score using information available at surgery. It compares a clinical reference with a model that screens clinical and gene expression features. The 3D timeline distinguishes a forecast from a path updated with a follow-up sample when available.

## What the evaluation shows

The study used 196 eligible surgery participants, with 156 for training and 40 held out. On this internal test set the clinical model had an AUROC of 0.5950 and the mixed model had an AUROC of 0.4425. The study found no clear advantage for the mixed model. The six-month biopsy is a follow-up measurement. Months 12, 18 and 24 are simulations.

## What is available here

- [Model source and explanations](CrohnTwin_V3/Src/twin/) and [simulator](CrohnTwin_V3/Src/simulate.py)
- [Dashboard and 3D templates](CrohnTwin_V3/Views/) with local restoration instructions in the [project guide](CrohnTwin_V3/README.md)
- [Tests](CrohnTwin_V3/tests/) including checks that run without study data

The public repository contains source and aggregate evidence. Keep participant data, generated views and fitted models in an authorized private workspace. The project is for educational review only.
