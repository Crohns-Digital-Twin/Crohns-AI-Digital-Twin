"""
Tests for the explanation and citation layer.

Run: python -m pytest tests/test_rag.py -q
(needs Data/Processed/literature/corpus.json: python -m Src.rag.corpus)
"""
from __future__ import annotations

import numpy as np
import pytest

from Src.rag.retrieve import Retriever, split_sentences
from Src.rag.narrate import clinical_statement
from Src.twin.explain import Contribution, PatientExplanation, linear_shap
from Src.twin.risk import LinearRiskModel


@pytest.fixture(scope="module")
def retriever():
    return Retriever()


@pytest.mark.study_data
def test_corpus_records_are_verified(retriever):
    assert len(retriever.docs) > 50
    # the corpus is filtered for abstracts, but every one of them must be marked
    assert all(isinstance(d.get("verified"), bool) for d in retriever.docs)
    assert any(d["verified"] for d in retriever.docs)


@pytest.mark.study_data
def test_every_cited_passage_mentions_its_feature(retriever):
    for feature, aliases in (("smoking", ("smoking", "smoker", "cigarette")),
                             ("gender", ("sex", "male", "female"))):
        for passage in retriever.evidence(feature, aliases, k=5):
            low = passage.sentence.lower()
            assert any(a in low for a in aliases), passage.sentence
            assert passage.verified


@pytest.mark.study_data
def test_no_citation_without_a_feature_mention(retriever):
    # a made-up feature must not produce evidence
    assert retriever.evidence("ZZZNOTAGENE", ("ZZZNOTAGENE",), k=3) == []


@pytest.mark.study_data
def test_statement_cites_only_verified_records(retriever):
    explanation = PatientExplanation(
        risk=0.62, logit=0.5, base_logit=-0.1,
        top=[Contribution("smoking", "clinical", 1.0, 0.2, 0.35),
             Contribution("NOSUCHGENE", "gene", 4.0, 5.0, 0.2)],
        clinical=[Contribution("smoking", "clinical", 1.0, 0.2, 0.35)],
        n_features=2,
    )
    out = clinical_statement(explanation, retriever, cohort_median_risk=0.53)
    assert out["all_citations_verified"] is True
    for citation in out["citations"]:
        assert citation["verified"] is True
        assert citation["pmid"].isdigit()
    # the gene with no evidence is named as ungrounded, not cited
    assert "NOSUCHGENE" in out["ungrounded_features"]


@pytest.mark.study_data
def test_statement_says_so_when_nothing_can_be_grounded(retriever):
    explanation = PatientExplanation(
        risk=0.4, logit=-0.4, base_logit=-0.1,
        top=[Contribution("ZZZNOTAGENE", "gene", 1.0, 2.0, 0.3)],
        clinical=[Contribution("smoking", "clinical", 0.0, 0.2, -0.01)],
        n_features=1,
    )
    out = clinical_statement(explanation, retriever, cohort_median_risk=0.53)
    assert out["n_drivers_grounded"] == 0
    assert "no citation is offered" in out["statement"].lower()
    # the dataset paper may still be cited, and it must be a real verified record
    for citation in out["citations"]:
        assert citation["verified"] is True


def test_linear_shap_reconstructs_the_logit():
    rng = np.random.default_rng(1)
    weight = rng.normal(size=5)
    center = rng.normal(size=5)
    model = LinearRiskModel(weight=weight, center=center, intercept=0.2,
                            feature_names=[f"g{i}" for i in range(5)])
    x = rng.normal(size=5)
    explanation = linear_shap(model, x, top_k=5)
    total = explanation.base_logit + sum(c.phi for c in explanation.top)
    assert total == pytest.approx(explanation.logit, abs=1e-9)
    assert explanation.risk == pytest.approx(1 / (1 + np.exp(-explanation.logit)))


def test_sentence_splitter_keeps_usable_sentences():
    text = "Short. This sentence is long enough to be worth quoting as evidence."
    assert split_sentences(text) == [
        "This sentence is long enough to be worth quoting as evidence."]
