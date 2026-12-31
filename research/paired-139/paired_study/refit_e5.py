"""Refit the tissue-only E5 arm with the same partitions as the clinical E2 arm."""
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from paired_study import folds, load, stats, training

HERE = Path(__file__).resolve().parent


def refit(master, destination):
    y, ids, models, saved = load(master)
    # Discard both clinical inputs before any fitting or tuning.
    x = models["E7"][:, 2:]
    assert x.shape == (139, 8)
    review = master / "paired_tissue" / "results"
    repeated = pd.read_csv(review / "repeated_cv.csv", float_precision="round_trip")
    original = repeated.loc[(repeated.population == "all139") & (repeated.endpoint == "ge_i2") &
                            (repeated.experiment == "E5")].set_index("seed", verify_integrity=True)
    assert set(original.index) == set(range(1, 21))
    clinical = pd.read_csv(HERE / "results" / "paired_runs.csv", float_precision="round_trip")
    e2 = clinical.loc[clinical.model == "E2"].set_index("seed", verify_integrity=True)
    rows = []
    for seed in [411, *range(1, 21)]:
        p = np.full(len(y), np.nan)
        threshold = np.full(len(y), np.nan)
        for train, test in folds(y, ids, seed):
            model = training(x[train], y[train], ids[train])
            p[test] = model.predict_proba(x[test])[:, 1]
            threshold[test] = y[train].mean()
        assert np.isfinite(p).all() and np.isfinite(threshold).all()
        scores = stats(y, p, threshold)
        if seed == 411:
            diff = np.max(abs(p - saved.E5.to_numpy()))
            assert diff < 1e-8
            print("E5 primary maximum error across 139 held-out probabilities", diff)
        differences = {m + "_minus_E2": scores[m] - e2.loc[seed, m]
                       for m in ("auroc", "ap", "brier")}
        rows.append(dict(seed=seed, model="E5", **scores, **differences))
    results = pd.DataFrame(rows)
    repeats = results.loc[results.seed != 411].set_index("seed")
    error = abs(repeats[["auroc", "brier"]].to_numpy() -
                original.loc[repeats.index, ["AUROC", "Brier"]].to_numpy())
    assert error.max() < 1e-8
    print("Maximum error in 40 archived repeat metrics", error.max())
    print(results.iloc[[0]].to_string(index=False))
    print("E5 better than E2 across 20 repeat partitions, AUROC, AP, Brier",
          (repeats.auroc_minus_E2 > 0).sum(), (repeats.ap_minus_E2 > 0).sum(),
          (repeats.brier_minus_E2 < 0).sum())
    results.to_csv(destination, index=False, mode="x")


if __name__ == "__main__":
    if len(sys.argv) != 3 or not __debug__:
        raise SystemExit("Use python refit_e5.py MASTER NEW_RESULTS.csv with assertions enabled.")
    with threadpool_limits(limits=1):
        refit(Path(sys.argv[1]), Path(sys.argv[2]))
