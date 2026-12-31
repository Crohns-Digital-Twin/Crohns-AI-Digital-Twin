"""
Figures for the IBDMDB layer.

  Outputs/microbiome/figures/activity_trajectories.png  twin over real visits
  Outputs/microbiome/figures/channels.png               what each channel adds
  Outputs/microbiome/figures/pcoa_activity.png          microbiome vs activity

Run: python -m Src.microbiome.make_figures
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .ibdmdb import build_visits
from .activity_twin import ActivityTwin, CHANNELS
from .analyze import aitchison

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "Outputs" / "microbiome" / "figures"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    visits = build_visits()
    t = visits.table

    # ---- 1. twin over real visits
    counts = t.groupby("participant").size().sort_values(ascending=False)
    examples = [p for p in counts.index if counts[p] >= 8][:4]
    twin = ActivityTwin(visits, "hbi").fit()
    fig, axes = plt.subplots(2, 2, figsize=(12, 6.5), sharey=True)
    for ax, participant in zip(axes.ravel(), examples):
        pts = twin.trajectory(participant, forecast_steps=4)
        weeks = [p.week for p in pts]
        obs = [p.observed_hbi for p in pts]
        pred = [p.predicted_hbi for p in pts]
        ax.plot(weeks, [np.nan if v is None else v for v in obs], "o-",
                color="#1f77b4", label="observed HBI")
        ax.plot(weeks, [np.nan if v is None else v for v in pred], "s--",
                color="#d62728", label="predicted from the previous visit")
        last_obs = max(w for w, o in zip(weeks, obs) if o is not None)
        ax.axvline(last_obs, color="grey", lw=0.8, ls=":")
        ax.axhline(5, color="black", lw=0.6, ls=":")
        ax.set_title(f"{participant}  ({len(pts)} visits)", fontsize=10)
        ax.set_xlabel("week")
        ax.set_ylim(0, 14)
        ax.grid(alpha=0.3)
    axes[0, 0].set_ylabel("Harvey-Bradshaw index")
    axes[1, 0].set_ylabel("Harvey-Bradshaw index")
    axes[0, 0].legend(fontsize=7)
    fig.suptitle("Activity twin over real IBDMDB visits (dotted line = active threshold, "
                 "grey = last real visit, right of it = forecast)", fontsize=10)
    fig.tight_layout()
    fig.savefig(OUT / "activity_trajectories.png", dpi=130)
    plt.close(fig)

    # ---- 2. channels
    results = json.loads(
        (ROOT / "Outputs" / "microbiome" / "activity_twin_channels.json").read_text()
    )
    names = [c.replace("+", " +\n") for c in CHANNELS]
    aucs = [results[c]["next_visit_active"]["auc"] for c in CHANNELS]
    r2s = [results[c]["next_visit_hbi"]["r2"] for c in CHANNELS]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    axes[0].bar(names, aucs, color="#4c72b0")
    axes[0].set_ylim(0.5, 0.9)
    axes[0].set_ylabel("grouped-CV AUC, active at next visit")
    axes[0].axhline(0.5, color="black", lw=0.6, ls=":")
    axes[1].bar(names, r2s, color="#dd8452")
    axes[1].set_ylabel("grouped-CV R2, next HBI value")
    axes[1].axhline(0, color="black", lw=0.6, ls=":")
    for ax in axes:
        ax.tick_params(axis="x", labelsize=7)
        ax.grid(alpha=0.3, axis="y")
    fig.suptitle("Does the microbiome channel add anything over the patient's own last HBI?", fontsize=10)
    fig.tight_layout()
    fig.savefig(OUT / "channels.png", dpi=130)
    plt.close(fig)

    # ---- 3. PCoA of the microbiome, coloured by activity
    from sklearn.decomposition import PCA
    dist = aitchison(visits.clr)
    coords = PCA(n_components=2, random_state=0).fit_transform(visits.clr)
    act = t["activity"].to_numpy()
    fig, ax = plt.subplots(figsize=(6.2, 4.8))
    for value, colour, label in ((0.0, "#2ca02c", "quiescent (HBI < 5)"),
                                 (1.0, "#d62728", "active (HBI >= 5)")):
        m = act == value
        ax.scatter(coords[m, 0], coords[m, 1], s=12, alpha=0.6,
                   c=colour, label=label)
    ax.set_xlabel("PC1 of CLR abundance")
    ax.set_ylabel("PC2 of CLR abundance")
    ax.set_title("Microbiome composition by activity (PERMANOVA R2 = 0.006)", fontsize=10)
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(OUT / "pcoa_activity.png", dpi=130)
    plt.close(fig)

    print("figures written to", OUT)


if __name__ == "__main__":
    main()
