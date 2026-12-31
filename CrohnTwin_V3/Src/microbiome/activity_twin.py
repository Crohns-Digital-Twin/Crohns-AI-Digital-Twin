"""
Activity twin on the IBDMDB cohort: a state that steps from visit to visit.

This is the answer to the problem that broke the surgical twin: IBDMDB gives a
patient 1-23 real visits instead of a single six-month sample, so the twin is
re-anchored on measured activity at every step instead of drifting.

State at a visit = recent activity (HBI, calprotectin), microbiome summary
(Shannon diversity, richness, 10 CLR principal components) and time.
Output = the next visit's HBI and whether it crosses the active threshold.

Channels are switched on explicitly so the microbiome can be tested rather than
assumed:

  hbi                        only the patient's own last HBI
  hbi+diversity              + Shannon diversity and richness
  hbi+microbiome             + 10 microbiome principal components
  hbi+diversity+microbiome   + both

Run:  python -m Src.microbiome.activity_twin --compare
      python -m Src.microbiome.activity_twin --patient P600316 --steps 6
"""
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from .ibdmdb import build_visits, load_cached
from .analyze import grouped_auc, grouped_regression, pcs

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "Outputs" / "microbiome"

CHANNELS = ("hbi", "hbi+diversity", "hbi+microbiome", "hbi+diversity+microbiome")
ACTIVE_THRESHOLD = 5.0


@dataclass
class VisitPoint:
    week: float
    observed_hbi: float | None
    predicted_hbi: float | None
    predicted_active: float | None
    calprotectin: float | None
    shannon: float | None
    source: str                      # "observed" | "forecast"
    hops_since_observation: int = 0

    def as_dict(self) -> dict:
        return {
            "week": self.week,
            "observed_hbi": None if self.observed_hbi is None else round(float(self.observed_hbi), 2),
            "predicted_hbi": None if self.predicted_hbi is None else round(float(self.predicted_hbi), 2),
            "predicted_active_probability": None if self.predicted_active is None else round(float(self.predicted_active), 3),
            "calprotectin": None if self.calprotectin is None else round(float(self.calprotectin), 1),
            "shannon": None if self.shannon is None else round(float(self.shannon), 3),
            "source": self.source,
            "hops_since_observation": self.hops_since_observation,
        }


class ActivityTwin:
    def __init__(self, visits, channels: str = "hbi"):
        if channels not in CHANNELS:
            raise ValueError(f"unknown channel set {channels}")
        self.visits = visits
        self.channels = channels
        self.pcs_ = pcs(visits.clr, 10)
        self.reg_ = None
        self.clf_ = None

    # ------------------------------------------------------------- features
    def _features(self, idx: np.ndarray) -> np.ndarray:
        t = self.visits.table
        blocks = [t["hbi"].to_numpy()[idx][:, None]]
        if "diversity" in self.channels:
            blocks.append(np.column_stack([
                t["shannon"].to_numpy()[idx], t["richness"].to_numpy()[idx]]))
        if "microbiome" in self.channels:
            blocks.append(self.pcs_[idx])
        return np.hstack(blocks)

    def _pairs(self) -> pd.DataFrame:
        return self.visits.consecutive_pairs()

    # ----------------------------------------------------------------- fit
    def fit(self) -> "ActivityTwin":
        from sklearn.linear_model import LogisticRegression, RidgeCV
        from sklearn.pipeline import Pipeline
        from sklearn.preprocessing import StandardScaler

        pairs = self._pairs()
        X = self._features(pairs["index"].to_numpy())
        self.reg_ = Pipeline([("scale", StandardScaler()),
                              ("reg", RidgeCV(alphas=(0.1, 1.0, 10.0, 100.0)))])
        self.reg_.fit(X, pairs["next_hbi"].to_numpy())
        self.clf_ = Pipeline([("scale", StandardScaler()),
                              ("clf", LogisticRegression(max_iter=2000,
                                                         class_weight="balanced"))])
        self.clf_.fit(X, pairs["next_activity"].to_numpy())
        return self

    def predict_next(self, idx: int) -> tuple[float, float]:
        X = self._features(np.array([idx]))
        return (float(self.reg_.predict(X)[0]),
                float(self.clf_.predict_proba(X)[0, 1]))

    # ------------------------------------------------------------ trajectory
    def trajectory(self, participant: str, forecast_steps: int = 0) -> list[VisitPoint]:
        t = self.visits.table
        rows = t.index[t["participant"] == participant].tolist()
        rows = sorted(rows, key=lambda i: t.loc[i, "week"])
        points: list[VisitPoint] = []
        for pos, idx in enumerate(rows):
            row = t.loc[idx]
            pred = pred_active = None
            if pos > 0:
                prev = rows[pos - 1]
                # the twin needs a usable activity value to step from
                if pd.notna(t.loc[prev, "hbi"]):
                    pred, pred_active = self.predict_next(prev)
            points.append(VisitPoint(
                week=float(row["week"]),
                observed_hbi=float(row["hbi"]) if pd.notna(row["hbi"]) else None,
                predicted_hbi=pred,
                predicted_active=pred_active,
                calprotectin=float(row["calprotectin"]) if pd.notna(row["calprotectin"]) else None,
                shannon=float(row["shannon"]) if "shannon" in row and pd.notna(row["shannon"]) else None,
                source="observed",
            ))
        if forecast_steps and points and pd.notna(t.loc[rows[-1], "hbi"]):
            last = rows[-1]
            week = float(t.loc[last, "week"])
            predicted_hbi, predicted_active = self.predict_next(last)
            for step in range(1, forecast_steps + 1):
                points.append(VisitPoint(
                    week=week + 4.0 * step,
                    observed_hbi=None,
                    predicted_hbi=predicted_hbi,
                    predicted_active=predicted_active,
                    calprotectin=None, shannon=None,
                    source="forecast", hops_since_observation=step,
                ))
        return points

    # ----------------------------------------------------------- evaluation
    def evaluate(self) -> dict:
        pairs = self._pairs()
        X = self._features(pairs["index"].to_numpy())
        g = pairs["participant"].to_numpy()
        y_active = pairs["next_activity"].to_numpy()
        y_hbi = pairs["next_hbi"].to_numpy()
        return {
            "channels": self.channels,
            "n_pairs": int(len(pairs)),
            "patients": int(pairs.participant.nunique()),
            "next_visit_active": grouped_auc(X, y_active, g),
            "next_visit_hbi": grouped_regression(X, y_hbi, g),
        }


def compare() -> dict:
    visits = build_visits()
    from .analyze import main as _  # noqa: F401  (keeps the cache warm)

    results = {}
    for channel in CHANNELS:
        twin = ActivityTwin(visits, channel).fit()
        results[channel] = twin.evaluate()
        print(channel, json.dumps(results[channel]))
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "activity_twin_channels.json").write_text(json.dumps(results, indent=2))
    return results


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--compare", action="store_true")
    ap.add_argument("--patient", default=None)
    ap.add_argument("--channels", default="hbi", choices=list(CHANNELS))
    ap.add_argument("--steps", type=int, default=0,
                    help="how many visits to roll forward past the last real one")
    args = ap.parse_args()

    if args.compare:
        compare()
        return

    visits = build_visits()
    twin = ActivityTwin(visits, args.channels).fit()

    participant = args.patient
    if participant is None:
        counts = visits.table.groupby("participant").size().sort_values(ascending=False)
        participant = counts.index[0]
        print(f"no patient given, using the most-sampled one: {participant}")

    points = twin.trajectory(participant, forecast_steps=args.steps)
    def fmt(value, width, digits=0):
        if value is None:
            return "-".rjust(width)
        return f"{value:>{width}.{digits}f}"

    print(f"\n{participant}  ({len(points)} visits, channels={args.channels})")
    header = (f"  {'week':>5} {'HBI':>5} {'pred':>6} {'P(act)':>7} "
              f"{'calpro':>7} {'shannon':>8} {'source':>9}")
    print(header)
    for p in points:
        print(f"  {p.week:>5.0f} {fmt(p.observed_hbi, 5)} {fmt(p.predicted_hbi, 6, 2)} "
              f"{fmt(p.predicted_active, 7, 2)} {fmt(p.calprotectin, 7)} "
              f"{fmt(p.shannon, 8, 2)} {p.source:>9}")

    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"activity_trajectory_{participant}.json"
    path.write_text(json.dumps({
        "participant": participant,
        "channels": args.channels,
        "points": [p.as_dict() for p in points],
    }, indent=2))
    print(f"\nwritten: {path}")


if __name__ == "__main__":
    main()
