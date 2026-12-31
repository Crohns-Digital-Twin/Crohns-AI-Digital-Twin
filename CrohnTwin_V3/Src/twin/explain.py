"""
Per-patient explanation of the recurrence risk.

For a linear model the Shapley value of feature j is exactly

    phi_j = w_j * (x_j - E[x_j])

so the explanation below is an exact decomposition of the logit, not a
sampled approximation: base_value + sum(phi) == logit(x). tests/test_explain.py
checks that against shap.LinearExplainer.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .risk import CLINICAL_FEATURES, LinearRiskModel


@dataclass
class Contribution:
    feature: str
    group: str          # "clinical" or "gene"
    value: float        # the patient's value
    reference: float    # training mean
    phi: float          # contribution to the logit

    @property
    def direction(self) -> str:
        return "raises risk" if self.phi > 0 else "lowers risk"

    def as_dict(self) -> dict:
        return {
            "feature": self.feature,
            "group": self.group,
            "value": round(float(self.value), 4),
            "reference_mean": round(float(self.reference), 4),
            "phi": round(float(self.phi), 4),
            "direction": self.direction,
        }


@dataclass
class PatientExplanation:
    risk: float
    logit: float
    base_logit: float
    top: list[Contribution] = field(default_factory=list)
    clinical: list[Contribution] = field(default_factory=list)
    n_features: int = 0

    def as_dict(self, k: int | None = None) -> dict:
        top = self.top if k is None else self.top[:k]
        return {
            "risk": round(float(self.risk), 4),
            "logit": round(float(self.logit), 4),
            "base_logit": round(float(self.base_logit), 4),
            "clinical_contributions": [c.as_dict() for c in self.clinical],
            "top_contributions": [c.as_dict() for c in top],
        }

    def summary(self, k: int = 5) -> str:
        if not self.top:
            return f"risk {self.risk:.2f}: no single feature dominates"
        up = [c for c in self.top if c.phi > 0][:k]
        down = [c for c in self.top if c.phi < 0][:k]
        parts = []
        if up:
            parts.append("raises: " + ", ".join(f"{c.feature} ({c.phi:+.2f})" for c in up))
        if down:
            parts.append("lowers: " + ", ".join(f"{c.feature} ({c.phi:+.2f})" for c in down))
        return f"risk {self.risk:.2f} - " + "; ".join(parts)


def linear_shap(
    model: LinearRiskModel,
    x: np.ndarray,
    top_k: int = 15,
) -> PatientExplanation:
    """Exact per-feature contributions to the logit of one patient state."""
    x = np.asarray(x, dtype=float)
    phi = model.weight * (x - model.center)
    logit = model.intercept + float(phi.sum())

    order = np.argsort(-np.abs(phi))[:top_k]
    n_clin = len(CLINICAL_FEATURES)
    clinical = [
        Contribution(
            feature=model.feature_names[j], group="clinical",
            value=float(x[j]), reference=float(model.center[j]), phi=float(phi[j]),
        )
        for j in range(n_clin)
    ]
    clinical.sort(key=lambda c: -abs(c.phi))
    top = [
        Contribution(
            feature=model.feature_names[j],
            group="clinical" if j < n_clin else "gene",
            value=float(x[j]),
            reference=float(model.center[j]),
            phi=float(phi[j]),
        )
        for j in order
    ]
    return PatientExplanation(
        risk=float(1.0 / (1.0 + np.exp(-logit))),
        logit=logit,
        base_logit=float(model.intercept),
        top=top,
        clinical=clinical,
        n_features=int(np.count_nonzero(model.weight)),
    )


def explain_state(engine, clinical_row: np.ndarray, expression_row: np.ndarray,
                  top_k: int = 15) -> PatientExplanation:
    """Explain the risk of one (clinical, expression) state through a RiskEngine."""
    if engine.linear_ is None:
        raise RuntimeError("RiskEngine is not fitted")
    # Attribute the same columns, in the same order, as the risk prediction.
    x = engine._stack(np.ravel(clinical_row), np.ravel(expression_row))[0]
    return linear_shap(engine.linear_, x, top_k=top_k)
