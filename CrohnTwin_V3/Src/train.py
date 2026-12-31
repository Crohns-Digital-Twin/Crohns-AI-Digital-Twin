"""
Train the two models the twin needs and save them.

  risk engine       P(recurrence) from the surgery state (clinical + genes)
  transition model  surgery state -> six-month follow-up state

Fitted on training patients only. Also reports a clinical-only risk engine and
repeated cross-validation over the whole cohort, because with 204 patients a
single 80/20 hold-out swings by more than 0.2 AUC between splits.

Run: python -m Src.train
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from sklearn.metrics import brier_score_loss, roc_auc_score
from sklearn.model_selection import RepeatedStratifiedKFold, cross_val_score

from .twin.dataset import load_cohort, split_patients
from .twin.risk import RiskEngine
from .twin.transition import TransitionModel

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "Models"
OUTPUTS = ROOT / "Outputs"


def bootstrap_auc_ci(y, p, n: int = 2000, seed: int = 0):
    rng = np.random.default_rng(seed)
    y, p = np.asarray(y), np.asarray(p)
    scores = []
    for _ in range(n):
        idx = rng.integers(0, len(y), len(y))
        if len(np.unique(y[idx])) < 2:
            continue
        scores.append(roc_auc_score(y[idx], p[idx]))
    if not scores:
        return float("nan"), float("nan")
    return float(np.percentile(scores, 2.5)), float(np.percentile(scores, 97.5))


def repeated_cv_auc(engine: RiskEngine, clin, expr, y) -> dict:
    X = np.hstack([clin, expr]) if engine.use_genes else clin
    pipe = engine._make_pipeline(expr.shape[1] + 2 if engine.use_genes else clin.shape[1])
    pipe.set_params(clf__C=engine.C_grid[-1])
    cv = RepeatedStratifiedKFold(n_splits=5, n_repeats=3, random_state=0)
    s = cross_val_score(pipe, X, y, cv=cv, scoring="roc_auc", n_jobs=4)
    return {"mean_auc": round(float(s.mean()), 4), "sd": round(float(s.std()), 4)}


def main() -> None:
    MODELS.mkdir(exist_ok=True)
    OUTPUTS.mkdir(exist_ok=True)
    cohort = load_cohort()
    train_ids, test_ids = split_patients(cohort.patients)

    ids_m0i, clin_m0i, expr_m0i, y_m0i = cohort.labelled("M0I")
    row = {pid: i for i, pid in enumerate(ids_m0i)}
    tr = np.array([row[p] for p in train_ids if p in row])
    te = np.array([row[p] for p in test_ids if p in row])
    print(f"patients {len(cohort.patients)} | train {len(tr)} | test {len(te)}")

    metrics: dict = {}

    print("fitting risk engine (clinical + genes)")
    risk = RiskEngine(n_genes=100).fit(
        clin_m0i[tr], expr_m0i[tr], y_m0i[tr],
        feature_names=["gender", "smoking"] + cohort.genes,
    )
    p_te = risk.predict_proba(clin_m0i[te], expr_m0i[te])
    lo, hi = bootstrap_auc_ci(y_m0i[te], p_te)
    metrics["risk_engine_clinical_and_genes"] = {
        "n_train": int(len(tr)), "n_test": int(len(te)),
        "n_genes_selected": risk.n_genes, "best_C": risk.best_C_,
        "cv_auc_within_training": round(risk.cv_auc_, 4),
        "repeated_cv_auc_all_patients": repeated_cv_auc(risk, clin_m0i, expr_m0i, y_m0i),
        "holdout_auc": round(float(roc_auc_score(y_m0i[te], p_te)), 4),
        "holdout_auc_95ci": [round(lo, 4), round(hi, 4)],
        "holdout_brier": round(float(brier_score_loss(y_m0i[te], p_te)), 4),
    }

    print("fitting clinical-only reference")
    clin_only = RiskEngine(use_genes=False, C_grid=(0.01, 0.1, 1.0)).fit(
        clin_m0i[tr], np.zeros((len(tr), 0)), y_m0i[tr],
        feature_names=["gender", "smoking"],
    )
    p_te_clin = clin_only.predict_proba(clin_m0i[te], np.zeros((len(te), 0)))
    metrics["risk_engine_clinical_only"] = {
        "holdout_auc": round(float(roc_auc_score(y_m0i[te], p_te_clin)), 4),
        "repeated_cv_auc_all_patients": repeated_cv_auc(
            clin_only, clin_m0i, np.zeros((len(y_m0i), 0)), y_m0i),
    }

    # ------------------------------------------------------- transition model
    ids_m6, _, expr_m6, _ = cohort.labelled("M6")
    m6 = {pid: i for i, pid in enumerate(ids_m6)}
    paired = [p for p in train_ids if p in row and p in m6]
    paired_test = [p for p in test_ids if p in row and p in m6]
    print(f"transition pairs: train {len(paired)} | held out {len(paired_test)}")

    transition = TransitionModel(n_components=20, alpha=10.0).fit(
        expr_m0i[[row[p] for p in paired]],
        clin_m0i[[row[p] for p in paired]],
        expr_m6[[m6[p] for p in paired]],
    )
    quality = transition.score(
        expr_m0i[[row[p] for p in paired_test]],
        clin_m0i[[row[p] for p in paired_test]],
        expr_m6[[m6[p] for p in paired_test]],
    )
    metrics["transition_model"] = {
        "n_train_pairs": len(paired), "n_test_pairs": len(paired_test),
        "n_components": 20, "alpha": 10.0,
        "heldout": {k: (round(v, 4) if isinstance(v, float) else v)
                    for k, v in quality.items()},
    }

    # does the simulated follow-up state rank patients better than the surgery state?
    if paired_test:
        pi = [row[p] for p in paired_test]
        forecast = transition.predict(expr_m0i[pi], clin_m0i[pi])
        y_pair = y_m0i[pi]
        p_sim = risk.predict_proba(clin_m0i[pi], forecast)
        p_surgery = risk.predict_proba(clin_m0i[pi], expr_m0i[pi])
        p_obs = risk.predict_proba(clin_m0i[pi], expr_m6[[m6[p] for p in paired_test]])
        metrics["simulation_value_on_heldout_pairs"] = {
            "n_patients": len(paired_test),
            "auc_risk_at_surgery": round(float(roc_auc_score(y_pair, p_surgery)), 4),
            "auc_risk_at_simulated_followup": round(float(roc_auc_score(y_pair, p_sim)), 4),
            "auc_risk_at_observed_followup_circular": round(
                float(roc_auc_score(y_pair, p_obs)), 4),
            "note": (
                "the observed-follow-up row uses the M6 sample that the Rutgeerts "
                "label was measured at, so it is a readout, not a prediction"
            ),
        }

    risk.save(MODELS / "risk_engine.joblib")
    clin_only.save(MODELS / "risk_engine_clinical_only.joblib")
    transition.save(MODELS / "transition_model.joblib")
    (MODELS / "metadata.json").write_text(json.dumps({
        "genes": cohort.genes,
        "clinical_features": ["gender", "smoking"],
        "train_patients": train_ids,
        "test_patients": test_ids,
        "metrics": metrics,
    }, indent=2))
    (OUTPUTS / "train_metrics.json").write_text(json.dumps(metrics, indent=2))
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
