"""Synthetic regression tests for the simulator's clinical and mixed model paths."""
import numpy as np
import pytest

from Src.twin.engine import DigitalTwin, FollowUp
from Src.twin.explain import explain_state
from Src.twin.risk import RiskEngine


def example(mixed=False):
    rng = np.random.default_rng(432)
    clinical = rng.integers(0, 2, size=(40, 2)).astype(float)
    genes = rng.normal(size=(40, 3))
    labels = (clinical[:, 1] + genes[:, 0] > 0.5).astype(int)
    inputs = genes if mixed else genes[:, :0]
    risk = RiskEngine(use_genes=mixed, C_grid=(0.1,), n_genes=4)
    return risk.fit(clinical, inputs, labels), clinical, genes


def test_clinical_scores_ignore_expression():
    risk, clinical, genes = example()
    expected = risk.pipeline_.predict_proba(clinical)[:, 1]
    np.testing.assert_allclose(risk.predict_proba(clinical, genes), expected)
    np.testing.assert_allclose(risk.logit(clinical, -genes),
                               risk.pipeline_.decision_function(clinical))


def test_clinical_attribution_uses_two_terms():
    risk, clinical, genes = example()
    result = explain_state(risk, clinical[0], genes[0])
    assert len(result.top) == 2
    assert all(c.group == "clinical" for c in result.top)
    assert result.logit == pytest.approx(risk.pipeline_.decision_function(clinical[:1])[0])


def test_transition_still_receives_expression():
    risk, clinical, genes = example()
    received = []

    class Transition:
        def predict(self, profile, covariates):
            received.append(profile.copy())
            return profile + 1.0

    twin = DigitalTwin(risk, Transition())
    state = twin.surgery_state(clinical[0], genes[0])
    visits = [FollowUp(6, "first"), FollowUp(12, "second")]
    points = twin.run(state, visits, explain=True).points
    np.testing.assert_allclose(received[0], genes[:1])
    np.testing.assert_allclose(received[1], genes[:1] + 1.0)
    assert [p.risk for p in points] == pytest.approx([points[0].risk] * 3)


def test_mixed_path_preserves_gene_inputs():
    risk, clinical, genes = example(mixed=True)
    x = np.hstack([clinical, genes])
    np.testing.assert_allclose(risk.predict_proba(clinical, genes),
                               risk.pipeline_.predict_proba(x)[:, 1])
    result = explain_state(risk, clinical[0], genes[0])
    assert any(c.group == "gene" for c in result.top)
    assert result.logit == pytest.approx(risk.pipeline_.decision_function(x[:1])[0])
