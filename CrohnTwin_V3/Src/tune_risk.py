"""
Pick the risk-engine settings by repeated stratified cross-validation over the
whole cohort, instead of by looking at the 40-patient hold-out.

The hold-out is reported separately in Src/train.py; at n=40 its AUC swings by
more than 0.2 between splits, so it is a check, not a tuning target.

Run: python -m Src.tune_risk
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import RepeatedStratifiedKFold, cross_val_score

from .twin.dataset import load_cohort
from .twin.risk import RiskEngine

ROOT = Path(__file__).resolve().parents[1]
OUTPUTS = ROOT / "Outputs"


def main() -> None:
    cohort = load_cohort()
    _, clin, expr, y = cohort.labelled("M0I")
    cv = RepeatedStratifiedKFold(n_splits=5, n_repeats=3, random_state=0)

    rows = []
    for k in (20, 50, 100, 200):
        for C in (0.003, 0.01, 0.03, 0.1):
            eng = RiskEngine(n_genes=k)
            pipe = eng._make_pipeline(expr.shape[1] + 2)
            pipe.set_params(clf__C=C)
            scores = cross_val_score(
                pipe, np.hstack([clin, expr]), y, cv=cv, scoring="roc_auc", n_jobs=4,
            )
            rows.append({"n_genes": k, "C": C,
                         "mean_auc": round(float(scores.mean()), 4),
                         "std": round(float(scores.std()), 4)})
            print(rows[-1])

    # clinical-only reference, same folds
    clin_pipe = LogisticRegression(max_iter=5000, class_weight="balanced")
    clin_scores = cross_val_score(clin_pipe, clin, y, cv=cv, scoring="roc_auc", n_jobs=4)
    clin_row = {"clinical_only": True,
                "mean_auc": round(float(clin_scores.mean()), 4),
                "std": round(float(clin_scores.std()), 4)}
    print(clin_row)

    best = max(rows, key=lambda r: r["mean_auc"])
    OUTPUTS.mkdir(exist_ok=True)
    (OUTPUTS / "risk_tuning.json").write_text(
        json.dumps({"grid": rows, "clinical_only": clin_row, "best": best}, indent=2)
    )
    print("best:", best)


if __name__ == "__main__":
    main()
