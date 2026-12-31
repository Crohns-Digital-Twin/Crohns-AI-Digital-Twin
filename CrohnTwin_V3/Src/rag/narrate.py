"""
Turn a patient's SHAP explanation into a short clinical statement with citations.

Rules this module enforces:
  * the numbers come from the model, never from the literature;
  * a citation is printed only if the quoted sentence literally mentions the
    feature and the record is verified against PubMed;
  * a driver with no retrieved evidence is reported as such, and the statement
    says how many drivers are grounded;
  * if nothing can be grounded, the statement says so instead of writing around it.

Run: python -m Src.rag.narrate --patient P_84 [--online]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from ..twin.explain import Contribution, PatientExplanation
from .retrieve import Retriever, online_lookup

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "Outputs" / "rag"

ALIASES: dict[str, tuple[str, ...]] = {
    "smoking": ("smoking", "smoker", "cigarette", "tobacco"),
    "gender": ("sex", "male", "female", "gender"),
}

DATASET_PMID = "35143619"   # the GSE186582 source paper


def _aliases(feature: str) -> tuple[str, ...]:
    return ALIASES.get(feature, (feature, feature.upper()))


def _evidence_for(contribution: Contribution, retriever: Retriever,
                  online: bool, context: str) -> list:
    passages = [p for p in retriever.evidence(
        contribution.feature, _aliases(contribution.feature), context=context)
        if p.verified]
    if not passages and online:
        for record in online_lookup(contribution.feature, context):
            retriever.add(record)
        passages = [p for p in retriever.evidence(
            contribution.feature, _aliases(contribution.feature), context=context)
            if p.verified]
    return passages


def clinical_statement(
    explanation: PatientExplanation,
    retriever: Retriever,
    cohort_median_risk: float,
    max_gene_drivers: int = 3,
    online: bool = False,
    context: str = "postoperative recurrence",
    min_phi: float = 0.02,
) -> dict:
    position = "above" if explanation.risk >= cohort_median_risk else "below"
    lines = [
        f"Recurrence risk at surgery is {explanation.risk:.2f}, {position} the "
        f"cohort median of {cohort_median_risk:.2f}."
    ]

    citations: list[dict] = []
    ungrounded: list[str] = []
    considered = 0

    # ---- clinical drivers first: they are the ones a clinician can act on
    clinical_bits = []
    for contribution in explanation.clinical:
        clinical_bits.append(
            f"{contribution.feature}={contribution.value:.0f} "
            f"({_signed(contribution.phi)})"
        )
        if abs(contribution.phi) < min_phi:
            continue          # not a driver, so no claim and no citation
        considered += 1
        passages = _evidence_for(contribution, retriever, online, context)
        if passages:
            best = passages[0]
            lines.append(
                f"{contribution.feature.capitalize()} contributes "
                f"{_signed(contribution.phi)} to the logit; retrieved evidence: "
                f"\"{best.sentence}\" [PMID {best.pmid}; {best.journal} {best.year}]"
            )
            citations.append(_citation(contribution, best))
        else:
            ungrounded.append(contribution.feature)
    if clinical_bits:
        lines.append("Clinical inputs: " + ", ".join(clinical_bits) + ".")

    # ---- then the gene drivers
    genes = [c for c in explanation.top if c.group == "gene"][:max_gene_drivers]
    if genes:
        lines.append(
            "Largest gene-level contributions: "
            + ", ".join(f"{c.feature} ({_signed(c.phi)})" for c in genes) + "."
        )
        biggest = max(abs(c.phi) for c in genes)
        lines.append(
            f"No single feature dominates: the largest contribution here is "
            f"{biggest:.2f} on the logit scale."
        )
    for contribution in genes:
        considered += 1
        passages = _evidence_for(contribution, retriever, online, context)
        if passages:
            best = passages[0]
            lines.append(
                f"{contribution.feature} contributes {_signed(contribution.phi)}; "
                f"retrieved evidence: \"{best.sentence}\" "
                f"[PMID {best.pmid}; {best.journal} {best.year}]"
            )
            citations.append(_citation(contribution, best))
        else:
            ungrounded.append(contribution.feature)

    if ungrounded:
        lines.append(
            "No retrieved evidence for " + ", ".join(ungrounded)
            + "; those drivers are reported without a citation."
        )
    if not citations:
        lines.append(
            "No driver of this prediction could be grounded in the retrieved "
            "literature, so no citation is offered for it."
        )

    dataset = _dataset_citation(retriever)
    if dataset:
        citations.append(dataset)
        lines.append(
            f"The risk model and the cohort behind it come from "
            f"[PMID {dataset['pmid']}; {dataset['journal']} {dataset['year']}]."
        )

    lines.append(
        "Numbers above are model outputs; cited sentences are context on the "
        "feature, not evidence for this patient's outcome. Discrimination of the "
        "risk model is modest, so the ranking is indicative only."
    )

    return {
        "risk": round(float(explanation.risk), 4),
        "statement": " ".join(lines),
        "citations": citations,
        "ungrounded_features": ungrounded,
        "n_drivers_considered": considered,
        "n_drivers_grounded": len([c for c in citations
                                   if c.get("feature") not in (None, "dataset")]),
        "all_citations_verified": all(c.get("verified") for c in citations),
    }


def _signed(phi: float) -> str:
    return f"{phi:+.2f}"


def _citation(contribution: Contribution, passage) -> dict:
    return {
        "feature": contribution.feature,
        "direction": contribution.direction,
        "phi": round(float(contribution.phi), 4),
        "pmid": passage.pmid,
        "title": passage.title,
        "journal": passage.journal,
        "year": passage.year,
        "quote": passage.sentence,
        "verified": True,
    }


def _dataset_citation(retriever: Retriever) -> dict | None:
    for doc in retriever.docs:
        if doc["pmid"] == DATASET_PMID and doc.get("verified"):
            return {
                "feature": "dataset",
                "pmid": doc["pmid"],
                "title": doc["title"],
                "journal": doc["journal"],
                "year": doc["year"],
                "quote": doc["title"],
                "verified": True,
            }
    return None


def _load_patient(patient_id: str):
    from ..simulate import load_twin
    from ..twin.dataset import load_cohort
    from ..twin.explain import explain_state

    cohort = load_cohort()
    twin, _ = load_twin()
    clinical, expression = cohort.state_for(patient_id, "M0I")
    explanation = explain_state(twin.risk, clinical, expression, top_k=12)
    _, clin_all, expr_all, _ = cohort.labelled("M0I")
    risks = np.sort(twin.risk.predict_proba(clin_all, expr_all))
    median = float(risks[len(risks) // 2])
    return cohort, twin, explanation, median


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--patient", default="P_84")
    ap.add_argument("--online", action="store_true",
                    help="also query PubMed for drivers the local corpus misses")
    ap.add_argument("--no-rag", action="store_true")
    args = ap.parse_args()

    _, _, explanation, median = _load_patient(args.patient)
    print(f"\n{args.patient}: {explanation.summary()}")
    if args.no_rag:
        return

    retriever = Retriever()
    result = clinical_statement(explanation, retriever, median, online=args.online)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"statement_{args.patient}.json").write_text(json.dumps(result, indent=2))

    print("\n" + result["statement"])
    print(f"\ncitations: {len(result['citations'])} | grounded "
          f"{result['n_drivers_grounded']}/{result['n_drivers_considered']} drivers "
          f"| all verified: {result['all_citations_verified']}")
    print(f"written: {OUT / f'statement_{args.patient}.json'}")


if __name__ == "__main__":
    main()
