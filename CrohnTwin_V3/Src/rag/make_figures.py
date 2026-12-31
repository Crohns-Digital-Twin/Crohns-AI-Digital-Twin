"""
Figures for the explanation layer.

  Outputs/rag/figures/contributions_<patient>.png   what pushed this patient up or down
  Outputs/rag/figures/cohort_position_<patient>.png where this patient sits in the cohort

Run: python -m Src.rag.make_figures --patient P_84
"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from ..simulate import load_twin
from ..twin.dataset import load_cohort
from ..twin.explain import explain_state

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "Outputs" / "rag" / "figures"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--patient", default="P_84")
    args = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    cohort = load_cohort()
    twin, _ = load_twin()
    clinical, expression = cohort.state_for(args.patient, "M0I")
    explanation = explain_state(twin.risk, clinical, expression, top_k=10)

    # always show the clinical inputs, even when a gene outranks them
    chosen = {c.feature: c for c in explanation.top}
    for c in explanation.clinical:
        chosen.setdefault(c.feature, c)
    contributions = sorted(chosen.values(), key=lambda c: c.phi)
    names = [c.feature for c in contributions]
    values = [c.phi for c in contributions]
    colours = ["#d62728" if v > 0 else "#1f77b4" for v in values]

    fig, ax = plt.subplots(figsize=(8.2, 4.6))
    bars = ax.barh(names, values, color=colours)
    for bar, c in zip(bars, contributions):
        if c.group == "clinical":
            bar.set_edgecolor("black")
            bar.set_linewidth(1.4)
    ax.axvline(0, color="black", lw=0.8)
    ax.set_xlabel("contribution to the log-odds of recurrence (exact Shapley value)")
    ax.set_title(f"{args.patient}: risk {explanation.risk:.2f}. "
                 f"Red raises risk, blue lowers it; outlined bars are clinical inputs.",
                 fontsize=9)
    ax.grid(alpha=0.3, axis="x")
    fig.tight_layout()
    fig.savefig(OUT / f"contributions_{args.patient}.png", dpi=140)
    plt.close(fig)

    _, clin_all, expr_all, y_all = cohort.labelled("M0I")
    risks = twin.risk.predict_proba(clin_all, expr_all)
    fig, ax = plt.subplots(figsize=(7.2, 3.6))
    ax.hist(risks, bins=20, color="#bbbbbb", edgecolor="white")
    ax.axvline(float(np.median(risks)), color="black", lw=1, ls="--",
               label=f"cohort median {np.median(risks):.2f}")
    ax.axvline(explanation.risk, color="#d62728", lw=2,
               label=f"{args.patient} {explanation.risk:.2f}")
    ax.set_xlabel("recurrence risk at surgery")
    ax.set_ylabel("patients")
    ax.set_title("Where this patient sits in the cohort", fontsize=10)
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3, axis="y")
    fig.tight_layout()
    fig.savefig(OUT / f"cohort_position_{args.patient}.png", dpi=140)
    plt.close(fig)

    print(f"written: {OUT}/contributions_{args.patient}.png, "
          f"cohort_position_{args.patient}.png")


if __name__ == "__main__":
    main()
