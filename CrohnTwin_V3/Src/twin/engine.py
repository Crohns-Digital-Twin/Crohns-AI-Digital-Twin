"""
The simulation engine: a patient state that moves over visits.

At surgery the twin takes the clinical variables plus the M0I expression
profile and returns a recurrence risk with its explanation. At each later
visit it either

  * assimilates the observed expression profile (the twin is corrected by
    real data, `source="observed"`), or
  * rolls the state forward with the transition model and reads the risk off
    that predicted state (`source="simulated"`).

Every point in the trajectory records which of the two happened, so a
simulated risk is never mistaken for a measured one.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

import numpy as np

from .explain import explain_state
from .risk import RiskEngine
from .transition import TransitionModel


@dataclass
class PatientState:
    month: float
    visit: str
    tissue: str
    clinical: np.ndarray
    expression: np.ndarray
    observed: bool = True

    def copy(self, **kwargs) -> "PatientState":
        return replace(self, **kwargs)


@dataclass
class FollowUp:
    """A scheduled visit. expression=None means the visit has not happened yet."""

    month: float
    visit: str
    tissue: str = "M6"
    expression: np.ndarray | None = None


@dataclass
class RiskPoint:
    month: float
    visit: str
    tissue: str
    source: str                 # "observed" | "simulated"
    risk: float
    delta: float | None = None  # change in risk since the previous point
    hops_since_observation: int = 0
    explanation: dict | None = None

    def as_dict(self) -> dict:
        return {
            "month": self.month,
            "visit": self.visit,
            "tissue": self.tissue,
            "source": self.source,
            "risk": round(float(self.risk), 4),
            "delta": None if self.delta is None else round(float(self.delta), 4),
            "hops_since_observation": self.hops_since_observation,
            "explanation": self.explanation,
        }


@dataclass
class Trajectory:
    patient_id: str
    points: list[RiskPoint] = field(default_factory=list)

    @property
    def final_risk(self) -> float:
        return self.points[-1].risk

    def as_dict(self) -> dict:
        return {
            "patient_id": self.patient_id,
            "points": [p.as_dict() for p in self.points],
        }


class DigitalTwin:
    def __init__(
        self,
        risk_engine: RiskEngine,
        transition_model: TransitionModel | None = None,
        gene_names: list[str] | None = None,
    ):
        self.risk = risk_engine
        self.transition = transition_model
        self.gene_names = gene_names or []

    # ------------------------------------------------------------------ state
    def surgery_state(
        self,
        clinical: np.ndarray,
        expression: np.ndarray,
        tissue: str = "M0I",
        month: float = 0.0,
    ) -> PatientState:
        return PatientState(
            month=month, visit="surgery", tissue=tissue,
            clinical=np.asarray(clinical, float).ravel(),
            expression=np.asarray(expression, float).ravel(),
            observed=True,
        )

    # ------------------------------------------------------------- simulation
    def run(
        self,
        state0: PatientState,
        followups: list[FollowUp] | None = None,
        simulate_missing: bool = True,
        explain: bool = False,
        top_k: int = 10,
        patient_id: str = "patient",
    ) -> Trajectory:
        followups = sorted(followups or [], key=lambda f: f.month)
        traj = Trajectory(patient_id=patient_id)

        def read(state: PatientState, source: str, hops: int) -> RiskPoint:
            p = float(self.risk.predict_proba(
                state.clinical.reshape(1, -1), state.expression.reshape(1, -1)
            )[0])
            expl = None
            if explain:
                e = explain_state(self.risk, state.clinical, state.expression, top_k=top_k)
                expl = e.as_dict()
            delta = None if not traj.points else p - traj.points[-1].risk
            return RiskPoint(
                month=state.month, visit=state.visit, tissue=state.tissue,
                source=source, risk=p, delta=delta,
                hops_since_observation=hops, explanation=expl,
            )

        traj.points.append(read(state0, "observed", 0))
        current = state0
        hops = 0

        for fu in followups:
            if fu.expression is not None:
                current = PatientState(
                    month=fu.month, visit=fu.visit, tissue=fu.tissue,
                    clinical=current.clinical,
                    expression=np.asarray(fu.expression, float).ravel(),
                    observed=True,
                )
                hops = 0
                traj.points.append(read(current, "observed", hops))
                continue

            if not simulate_missing:
                continue
            if self.transition is None:
                raise RuntimeError(
                    f"visit {fu.visit} has no data and no transition model is loaded"
                )
            predicted = self.transition.predict(
                current.expression.reshape(1, -1), current.clinical.reshape(1, -1)
            )[0]
            hops += 1
            current = PatientState(
                month=fu.month, visit=fu.visit, tissue=fu.tissue,
                clinical=current.clinical, expression=predicted, observed=False,
            )
            traj.points.append(read(current, "simulated", hops))

        return traj

    # ---------------------------------------------------------- what-if runs
    def counterfactual(
        self,
        state0: PatientState,
        followups: list[FollowUp] | None = None,
        clinical_override: dict | None = None,
        top_k: int = 10,
        patient_id: str = "patient",
    ) -> Trajectory:
        """Re-run the same patient with one clinical variable changed."""
        if not clinical_override:
            return self.run(state0, followups, top_k=top_k, patient_id=patient_id)
        clinical = state0.clinical.copy()
        names = ("gender", "smoking")
        for name, value in clinical_override.items():
            clinical[names.index(name)] = value
        return self.run(
            state0.copy(clinical=clinical), followups, top_k=top_k,
            patient_id=patient_id,
        )
