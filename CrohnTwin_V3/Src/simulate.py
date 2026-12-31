"""
Run the twin: a patient enters at surgery, gets a risk, and the risk is
recomputed as each follow-up visit arrives.

  python -m Src.simulate --patient P_1                 # one patient, both lanes
  python -m Src.simulate --examples 6 --horizon 24      # six patients, 2-year horizon
  python -m Src.simulate --all                          # every patient -> Outputs/
  python -m Src.simulate --patient P_1 --what-if smoking=1

Two lanes are printed for every patient:

  assimilated  every visit uses the sample that was actually taken
  simulated    the six-month visit is rolled forward by the transition model
               and the risk is read off that predicted state (no M6 data used)

A visit beyond the six-month sample is always simulated; the data has no
M0I -> M6 -> M12 chain, so those steps are extrapolation and are labelled so.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from .twin.dataset import load_cohort
from .twin.engine import DigitalTwin, FollowUp
from .twin.explain import explain_state
from .twin.risk import RiskEngine
from .twin.transition import TransitionModel

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "Models"
OUTPUTS = ROOT / "Outputs"


def load_twin(risk_model: str = "clinical_genes") -> tuple[DigitalTwin, list[str]]:
    meta = json.loads((MODELS / "metadata.json").read_text())
    name = ("risk_engine.joblib" if risk_model == "clinical_genes"
            else "risk_engine_clinical_only.joblib")
    risk = RiskEngine.load(MODELS / name)
    transition = TransitionModel.load(MODELS / "transition_model.joblib")
    return DigitalTwin(risk, transition, gene_names=meta["genes"]), meta["genes"]


def build_visits(patient_id: str, cohort, horizon: int = 6, step: int = 6,
                 use_observed_followup: bool = True) -> list[FollowUp]:
    """Scheduled visits after surgery. Observed where the dataset has a sample."""
    visits: list[FollowUp] = []
    for month in range(step, horizon + 1, step):
        expression = None
        tissue = "M6"
        if month == 6 and use_observed_followup:
            got = cohort.state_for(patient_id, "M6")
            if got is not None:
                expression = got[1]
        visits.append(FollowUp(month=float(month),
                               visit="six-month endoscopy" if month == 6
                               else f"month {month} follow-up",
                               tissue=tissue, expression=expression))
    return visits


def print_trajectory(traj, label: str, outcome: str) -> None:
    print(f"\n{traj.patient_id}  [{label}]  {outcome}")
    print(f"  {'month':>5}  {'visit':<22} {'state':<10} {'risk':>6} {'delta':>7}")
    for p in traj.points:
        delta = "" if p.delta is None else f"{p.delta:+.3f}"
        print(f"  {p.month:>5.0f}  {p.visit:<22} {p.source:<10} "
              f"{p.risk:>6.3f} {delta:>7}")


def outcome_text(row) -> str:
    return (f"observed: Rutgeerts {row['rutgeerts_score']} "
            f"-> recurrence={int(row['recurrence_label'])} "
            f"(gender={row['gender']}, smoking={row['smoking']})")


def cohort_median_risk(cohort, twin: DigitalTwin) -> float:
    _, clin, expr, _ = cohort.labelled("M0I")
    risks = np.sort(twin.risk.predict_proba(clin, expr))
    return float(risks[len(risks) // 2])


def print_explanation(explanation) -> None:
    print("  clinical inputs:")
    for c in explanation.clinical:
        print(f"    {c.feature:<10} = {c.value:.0f}   contribution {c.phi:+.3f}"
              f"   ({c.direction})")
    print("  largest feature contributions:")
    for c in explanation.top[:8]:
        kind = "gene" if c.group == "gene" else "clinical"
        print(f"    {c.feature:<18} {kind:<8} value {c.value:8.2f}   "
              f"contribution {c.phi:+.3f}   ({c.direction})")


def run_patient(pid: str, cohort, twin: DigitalTwin, horizon: int,
                what_if: dict | None, quiet: bool = False,
                explain: bool = False, rag: bool = False,
                retriever=None, median_risk: float | None = None,
                online: bool = False) -> dict:
    row = cohort.patients.loc[pid]
    state = cohort.state_for(pid, "M0I")
    if state is None:
        raise SystemExit(f"{pid} has no M0I sample")
    clinical, expression = state
    state0 = twin.surgery_state(clinical, expression)
    if what_if:
        names = ("gender", "smoking")
        for k, v in what_if.items():
            clinical[names.index(k)] = float(v)
        state0 = twin.surgery_state(clinical, expression)

    assim = twin.run(state0, build_visits(pid, cohort, horizon),
                     patient_id=pid)
    sim = twin.run(state0, build_visits(pid, cohort, horizon,
                                        use_observed_followup=False),
                   patient_id=pid)
    if not quiet:
        print_trajectory(assim, "assimilated", outcome_text(row))
        print_trajectory(sim, "simulated", outcome_text(row))

    explanation = None
    statement = None
    if explain:
        explanation = explain_state(twin.risk, clinical, expression, top_k=12)
        if not quiet:
            print(f"\n  why this risk ({explanation.risk:.2f}):")
            print_explanation(explanation)
        if rag and retriever is not None:
            from .rag.narrate import clinical_statement
            statement = clinical_statement(
                explanation, retriever,
                median_risk if median_risk is not None else 0.5,
                online=online,
            )
            if not quiet:
                print("\n  clinical statement:")
                for line in _wrap(statement["statement"], 96):
                    print("   " + line)
                print(f"   citations: {len(statement['citations'])} | grounded "
                      f"{statement['n_drivers_grounded']}/"
                      f"{statement['n_drivers_considered']} drivers | all verified: "
                      f"{statement['all_citations_verified']}")

    return {
        "patient_id": pid,
        "outcome": {
            "rutgeerts": row["rutgeerts_score"],
            "recurrence_label": int(row["recurrence_label"]),
            "gender": row["gender"],
            "smoking": row["smoking"],
        },
        "assimilated": assim.as_dict(),
        "simulated": sim.as_dict(),
        "has_observed_m6": cohort.state_for(pid, "M6") is not None,
        "what_if": what_if,
        "explanation": None if explanation is None else explanation.as_dict(k=12),
        "statement": statement,
    }


def _wrap(text: str, width: int) -> list[str]:
    import textwrap
    return textwrap.wrap(text, width=width)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--patient", help="one patient id, e.g. P_1")
    ap.add_argument("--examples", type=int, default=0,
                    help="run this many patients with both visits")
    ap.add_argument("--all", action="store_true", help="run every patient")
    ap.add_argument("--horizon", type=int, default=6,
                    help="months to simulate after surgery (default 6)")
    ap.add_argument("--risk-model", default="clinical_genes",
                    choices=["clinical_genes", "clinical"])
    ap.add_argument("--what-if", default=None,
                    help="change a clinical input, e.g. smoking=1")
    ap.add_argument("--out", default=None, help="write JSON here")
    ap.add_argument("--no-explain", action="store_true",
                    help="skip the per-patient explanation")
    ap.add_argument("--no-rag", action="store_true",
                    help="skip the cited clinical statement")
    ap.add_argument("--online", action="store_true",
                    help="let the RAG layer query PubMed for drivers the local "
                         "corpus does not cover")
    args = ap.parse_args()

    cohort = load_cohort()
    twin, _ = load_twin(args.risk_model)
    explain = not args.no_explain
    rag = not args.no_rag
    retriever = None
    median_risk = None
    if explain:
        median_risk = cohort_median_risk(cohort, twin)
    if rag:
        try:
            from .rag.retrieve import Retriever
            retriever = Retriever()
        except FileNotFoundError as exc:
            print(f"RAG disabled: {exc}")
            rag = False

    what_if = None
    if args.what_if:
        what_if = {}
        for part in args.what_if.split(","):
            k, v = part.split("=")
            what_if[k.strip()] = float(v)

    if args.patient:
        res = run_patient(args.patient, cohort, twin, args.horizon, what_if,
                          explain=explain, rag=rag, retriever=retriever,
                          median_risk=median_risk, online=args.online)
        out = Path(args.out) if args.out else OUTPUTS / f"trajectory_{args.patient}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(res, indent=2))
        print(f"\nwritten: {out}")
        return

    ids = [p for p in cohort.patients.index
           if cohort.state_for(p, "M0I") is not None]
    skipped = len(cohort.patients) - len(ids)
    if skipped:
        print(f"skipping {skipped} patients with no M0I sample")
    if args.all:
        selected = ids
    elif args.examples:
        with_m6 = [p for p in ids if cohort.state_for(p, "M6") is not None]
        selected = with_m6[: args.examples]
    else:
        selected = [ids[0]]

    results = [run_patient(p, cohort, twin, args.horizon, what_if,
                           quiet=not (args.examples or args.patient),
                           explain=explain and bool(args.examples),
                           rag=False, retriever=retriever,
                           median_risk=median_risk)
               for p in selected]
    out = Path(args.out) if args.out else OUTPUTS / "trajectories.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, indent=2))
    print(f"\n{len(results)} trajectories written: {out}")

    moved = [abs(r["simulated"]["points"][-1]["risk"]
                 - r["assimilated"]["points"][-1]["risk"]) for r in results]
    print(f"mean |simulated - assimilated| risk at the last visit: {np.mean(moved):.3f}")


if __name__ == "__main__":
    main()
