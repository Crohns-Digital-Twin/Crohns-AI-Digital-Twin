"""
Figures for the simulation engine: what the twin does over time, and how far
the simulated follow-up lands from the observed one.

Run: python -m Src.make_figures
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .twin.dataset import load_cohort
from .simulate import build_visits, load_twin

ROOT = Path(__file__).resolve().parents[1]
OUTPUTS = ROOT / "Outputs"
FIGS = OUTPUTS / "figures"


def main() -> None:
    FIGS.mkdir(parents=True, exist_ok=True)
    cohort = load_cohort()
    twin, _ = load_twin()
    meta = json.loads((ROOT / "Models" / "metadata.json").read_text())

    paired = [p for p in meta["test_patients"]
              if cohort.state_for(p, "M0I") and cohort.state_for(p, "M6")]

    # ---- 1. two lanes over a 2-year horizon for a handful of patients
    examples = paired[:6]
    fig, axes = plt.subplots(2, 3, figsize=(13, 6.5), sharey=True)
    for ax, pid in zip(axes.ravel(), examples):
        clinical, expression = cohort.state_for(pid, "M0I")
        s0 = twin.surgery_state(clinical, expression)
        assim = twin.run(s0, build_visits(pid, cohort, horizon=24), patient_id=pid)
        sim = twin.run(s0, build_visits(pid, cohort, horizon=24,
                                        use_observed_followup=False), patient_id=pid)
        row = cohort.patients.loc[pid]
        ax.plot([p.month for p in assim.points], [p.risk for p in assim.points],
                "o-", color="#1f77b4", label="assimilated (observed sample)")
        ax.plot([p.month for p in sim.points], [p.risk for p in sim.points],
                "s--", color="#d62728", label="simulated (transition model)")
        ax.set_title(f"{pid}  Rutgeerts {row['rutgeerts_score']} "
                     f"({'recurrence' if row['recurrence_label'] else 'no recurrence'})",
                     fontsize=9)
        ax.set_xlabel("months after surgery")
        ax.set_ylim(0, 1)
        ax.grid(alpha=0.3)
    axes[0, 0].set_ylabel("recurrence risk")
    axes[1, 0].set_ylabel("recurrence risk")
    axes[0, 0].legend(fontsize=7, loc="lower right")
    fig.suptitle("Twin trajectory, held-out patients (visits beyond month 6 are simulated)", fontsize=11)
    fig.tight_layout()
    fig.savefig(FIGS / "trajectories.png", dpi=130)
    plt.close(fig)

    # ---- 2. simulated vs assimilated risk at the six-month visit
    sim_risks, obs_risks, labels = [], [], []
    for pid in paired:
        clinical, expression = cohort.state_for(pid, "M0I")
        s0 = twin.surgery_state(clinical, expression)
        a = twin.run(s0, build_visits(pid, cohort, horizon=6), patient_id=pid)
        s = twin.run(s0, build_visits(pid, cohort, horizon=6,
                                      use_observed_followup=False), patient_id=pid)
        sim_risks.append(s.points[-1].risk)
        obs_risks.append(a.points[-1].risk)
        labels.append(int(cohort.patients.loc[pid, "recurrence_label"]))

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6))
    ax = axes[0]
    for lab, colour, name in ((0, "#2ca02c", "no recurrence"), (1, "#d62728", "recurrence")):
        idx = [i for i, l in enumerate(labels) if l == lab]
        ax.scatter([obs_risks[i] for i in idx], [sim_risks[i] for i in idx],
                   c=colour, label=name, s=45, alpha=0.85)
    ax.plot([0, 1], [0, 1], "k--", lw=0.8)
    ax.set_xlabel("risk from the observed six-month sample")
    ax.set_ylabel("risk from the simulated six-month state")
    ax.set_title("Assimilated vs simulated state, held-out pairs (n=%d)" % len(paired), fontsize=10)
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)

    # ---- 3. does the surgery risk separate the outcomes at all?
    ax = axes[1]
    surgery = {"no recurrence": [], "recurrence": []}
    for pid in paired:
        clinical, expression = cohort.state_for(pid, "M0I")
        r = float(twin.risk.predict_proba(clinical.reshape(1, -1),
                                          expression.reshape(1, -1))[0])
        key = "recurrence" if cohort.patients.loc[pid, "recurrence_label"] else "no recurrence"
        surgery[key].append(r)
    ax.boxplot([surgery["no recurrence"], surgery["recurrence"]], labels=list(surgery))
    for i, (k, vals) in enumerate(surgery.items(), start=1):
        ax.scatter(np.random.default_rng(0).normal(i, 0.05, len(vals)), vals,
                   s=25, alpha=0.7, color="#1f77b4")
    ax.set_ylabel("risk at surgery")
    ax.set_title("Risk at surgery by observed outcome (held-out pairs)", fontsize=10)
    ax.set_ylim(0, 1)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIGS / "simulated_vs_observed.png", dpi=130)
    plt.close(fig)

    summary = {
        "n_paired_heldout": len(paired),
        "mean_abs_difference_risk": round(float(np.mean(
            np.abs(np.array(sim_risks) - np.array(obs_risks)))), 4),
        "corr_simulated_vs_observed_risk": round(float(np.corrcoef(
            sim_risks, obs_risks)[0, 1]), 4),
    }
    (OUTPUTS / "figure_summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))
    print("figures:", FIGS / "trajectories.png", FIGS / "simulated_vs_observed.png")


if __name__ == "__main__":
    main()
