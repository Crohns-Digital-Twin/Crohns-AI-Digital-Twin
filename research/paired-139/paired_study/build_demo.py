"""Build a self-contained offline teaching page with three invented profiles."""
import json
from pathlib import Path
import sys

import numpy as np
from threadpoolctl import threadpool_limits

from paired_study import load, folds, training

HERE = Path(__file__).resolve().parent
# Two binary inputs, four synthetic M0I scores, then four synthetic M0M scores.
PRESETS = [
    [0, 0, .80, .93, .84, .94, .75, .95, .78, .90],
    [0, 0, .88, .90, .91, .92, .79, .94, .83, .94],
    [1, 1, .88, .90, .91, .92, .79, .94, .83, .94],
]


def build(master, output):
    y, groups, features, archived = load(master)
    train, test = folds(y, groups, 411)[0]
    synthetic = np.array(PRESETS)
    assert all(not np.any(np.all(features["E7"] == x, axis=1)) for x in synthetic)
    bundle = {"n": len(train), "examples": PRESETS, "models": {}}
    features["E5"] = features["E7"][:, 2:]
    for key in ["E2", "E5", "E7"]:
        x = features[key]
        model = training(x[train], y[train], groups[train])
        scaler, fit = model
        estimates = model.predict_proba(x[test])[:, 1]
        assert np.max(abs(estimates - archived[key].to_numpy()[test])) < 1e-8
        params = dict(mean=scaler.mean_.tolist(), scale=scaler.scale_.tolist(),
                      weights=fit.coef_[0].tolist(), intercept=float(fit.intercept_[0]), C=fit.C)
        bundle["models"][key] = params
        demo = synthetic[:, 2:] if key == "E5" else synthetic[:, :x.shape[1]]
        z = ((demo - scaler.mean_) / scaler.scale_) @ fit.coef_[0] + fit.intercept_[0]
        np.testing.assert_allclose(1 / (1 + np.exp(-z)), model.predict_proba(demo)[:, 1], atol=1e-13, rtol=0)
        print(key, "training rows", len(train), "test rows", len(test), "C", fit.C,
              "synthetic probabilities", model.predict_proba(demo)[:, 1].round(8))
    template = (HERE / "demo_template.html").read_text(encoding="utf-8")
    assert template.count("__DEMO_DATA__") == 1
    page = template.replace("__DEMO_DATA__", json.dumps(bundle, allow_nan=False))
    with output.open("x", encoding="utf-8") as handle:
        handle.write(page)


if __name__ == "__main__":
    if len(sys.argv) != 3 or not __debug__:
        raise SystemExit("Use python build_demo.py MASTER NEW_DEMO.html with assertions enabled.")
    with threadpool_limits(limits=1):
        build(Path(sys.argv[1]), Path(sys.argv[2]))
