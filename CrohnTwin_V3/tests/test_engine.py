"""
Mechanics tests for the simulation engine. No data needed: a stand-in linear
risk engine and a stand-in transition model make every step checkable.

Run: python -m pytest tests -q
"""
from __future__ import annotations

import numpy as np
import pytest

from Src.twin.engine import DigitalTwin, FollowUp
from Src.twin.explain import linear_shap
from Src.twin.risk import CLINICAL_FEATURES, LinearRiskModel


class StubRisk:
    """risk = sigmoid(sum of expression), so risk depends on the state."""

    def predict_proba(self, X_clinical, X_expression):
        X = np.atleast_2d(np.asarray(X_expression, float))
        z = X.sum(axis=1) + np.atleast_2d(np.asarray(X_clinical, float)).sum(axis=1)
        return 1.0 / (1.0 + np.exp(-z))

    linear_ = None


class StubTransition:
    """Next state = current state + 1, so the forecast is easy to assert."""

    def predict(self, X_expression, X_clinical):
        return np.atleast_2d(np.asarray(X_expression, float)) + 1.0


def test_risk_is_read_from_the_state():
    twin = DigitalTwin(StubRisk())
    s0 = twin.surgery_state(np.array([0.0, 0.0]), np.zeros(3))
    traj = twin.run(s0, [])
    assert len(traj.points) == 1
    assert traj.points[0].risk == pytest.approx(0.5)
    assert traj.points[0].source == "observed"


def test_observed_followup_is_assimilated():
    twin = DigitalTwin(StubRisk(), StubTransition())
    s0 = twin.surgery_state(np.array([0.0, 0.0]), np.zeros(3))
    traj = twin.run(s0, [FollowUp(6.0, "m6", expression=np.ones(3) * 5)])
    assert traj.points[-1].source == "observed"
    assert traj.points[-1].risk == pytest.approx(1 / (1 + np.exp(-15)))
    assert traj.points[-1].hops_since_observation == 0


def test_missing_followup_is_simulated_through_the_transition_model():
    twin = DigitalTwin(StubRisk(), StubTransition())
    s0 = twin.surgery_state(np.array([0.0, 0.0]), np.zeros(3))
    traj = twin.run(s0, [FollowUp(6.0, "m6", expression=None)])
    assert traj.points[-1].source == "simulated"
    # state 0 -> 1 -> risk sigmoid(3)
    assert traj.points[-1].risk == pytest.approx(1 / (1 + np.exp(-3)))
    assert traj.points[-1].hops_since_observation == 1


def test_two_simulated_steps_roll_forward_from_the_simulated_state():
    twin = DigitalTwin(StubRisk(), StubTransition())
    s0 = twin.surgery_state(np.array([0.0, 0.0]), np.zeros(3))
    traj = twin.run(s0, [FollowUp(6.0, "m6"), FollowUp(12.0, "m12")])
    risks = [p.risk for p in traj.points]
    assert risks[0] < risks[1] < risks[2]
    assert traj.points[-1].hops_since_observation == 2


def test_delta_is_the_change_since_the_previous_visit():
    twin = DigitalTwin(StubRisk(), StubTransition())
    s0 = twin.surgery_state(np.array([0.0, 0.0]), np.zeros(3))
    traj = twin.run(s0, [FollowUp(6.0, "m6")])
    assert traj.points[0].delta is None
    assert traj.points[1].delta == pytest.approx(
        traj.points[1].risk - traj.points[0].risk
    )


def test_counterfactual_changes_only_the_named_clinical_variable():
    twin = DigitalTwin(StubRisk())
    s0 = twin.surgery_state(np.array([0.0, 0.0]), np.zeros(3))
    base = twin.run(s0, [])
    cf = twin.counterfactual(s0, [], {"smoking": 1.0})
    assert cf.points[0].risk > base.points[0].risk
    assert s0.clinical[1] == 0.0  # the original state is untouched


def test_missing_visit_without_a_transition_model_is_an_error():
    twin = DigitalTwin(StubRisk())
    s0 = twin.surgery_state(np.array([0.0, 0.0]), np.zeros(3))
    with pytest.raises(RuntimeError):
        twin.run(s0, [FollowUp(6.0, "m6")])


def test_linear_shap_matches_the_shap_package():
    shap = pytest.importorskip("shap")
    rng = np.random.default_rng(0)
    n_features = 6
    weight = rng.normal(size=n_features)
    center = rng.normal(size=n_features)
    model = LinearRiskModel(
        weight=weight, center=center, intercept=-0.3,
        feature_names=[f"f{i}" for i in range(n_features)],
    )
    x = rng.normal(size=n_features)

    mine = linear_shap(model, x, top_k=n_features)
    phi_mine = {c.feature: c.phi for c in mine.top}

    explainer = shap.LinearExplainer(
        (weight, model.intercept), np.zeros((1, n_features))
    )
    phi_shap = explainer.shap_values((x - center).reshape(1, -1))[0]

    for i in range(n_features):
        assert phi_mine[f"f{i}"] == pytest.approx(float(phi_shap[i]), abs=1e-9)
    # additivity
    assert mine.base_logit + sum(phi_mine.values()) == pytest.approx(mine.logit)
