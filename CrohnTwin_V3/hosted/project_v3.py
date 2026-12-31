"""Offline export and parity check for the trusted, fitted V3 workspace.

Run with the original V3 environment and keep the output outside version
control and web roots. The private pack retains study codes, clinical inputs,
compressed features and coefficients. Compression provides no confidentiality.
"""
import argparse
import json
import math
from pathlib import Path
import sys
import zlib

import numpy as np

if __package__:
    from .model import Model
else:
    from model import Model


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def project(workspace):
    """Compose the actual V3 linear maps without generating a trajectory.

    A measured expression vector x is encoded by PCA scores and four disjoint
    normalized projections onto the active gene weights. For each block j,
    u_j = w_j / ||w_j||. The gene term is sum_j ||w_j|| u_j (x - center).
    For the next state x' = R [clinical, PCA(x)] + b, multiply R and b by
    these same projections once, offline. This is sufficient for the next
    transition and the score, even over several recursive steps.
    """
    mixed = workspace._twins["mixed"]
    tr = mixed.transition
    pca, ridge = tr.pca_, tr.ridge_
    require(not tr.predict_delta and not pca.whiten, "Expected the reviewed V3 transition")
    mixed_head = mixed.risk.linear_
    gene_w, gene_c = mixed_head.weight[2:], mixed_head.center[2:]
    chosen = np.flatnonzero(gene_w)
    require(len(chosen) == 99 and pca.n_components_ == 20, "Unexpected V3 dimensions")

    blocks = np.zeros((4, len(gene_w)))
    for j, idx in enumerate(np.array_split(chosen, len(blocks))):
        blocks[j, idx] = gene_w[idx]
    norms = np.linalg.norm(blocks, axis=1)
    blocks /= norms[:, None]
    projection = np.vstack([pca.components_, blocks])
    offset = np.concatenate([pca.components_ @ pca.mean_, blocks @ gene_c])

    def state(x):
        return (projection @ x.astype(float) - offset).tolist()

    heads = {}
    for name, twin in workspace._twins.items():
        linear = twin.risk.linear_
        heads[name] = dict(base=float(linear.intercept), clinical=linear.weight[:2].tolist(),
                           center=linear.center[:2].tolist(), count=int(np.count_nonzero(linear.weight)))
    heads["mixed"].update(blocks=norms.tolist(), gene_weights=gene_w[chosen].tolist())
    labels = ["Recorded sex", "Smoking"] + [str(mixed_head.feature_names[i + 2]) for i in chosen]
    rows = []
    for record in workspace.index:
        code = record["id"]
        pid = workspace._ids[code]
        clinical, expression = workspace._cohort.state_for(pid, "M0I")
        observed = workspace._cohort.state_for(pid, "M6")
        # Only five centered gene inputs can be needed for the top-five
        # explanation. The signed contributions are calculated at inference.
        delta = expression[chosen].astype(float) - gene_c[chosen]
        strongest = np.argsort(-np.abs(gene_w[chosen] * delta))[:5]
        top = [[int(i), float(delta[i])] for i in strongest]
        rows.append([code, record["split"], clinical.tolist(), state(expression),
                     state(observed[1]) if observed is not None else None, top])

    pack = dict(format="crohntwin-v3-projection-1", rows=rows, labels=labels, heads=heads,
                n_pc=int(pca.n_components_), step=(projection @ ridge.coef_).tolist(),
                bias=(projection @ ridge.intercept_ - offset).tolist())
    return zlib.compress(json.dumps(pack, allow_nan=False, separators=(",", ":")).encode(), 9)


def verify(workspace, data):
    """Compare with fresh V3 runs, both original V3 exports and linear SHAP."""
    model = Model(data)
    require(model.index == workspace.index, "Index or baseline mismatch")
    max_error = 0.0
    scores = explanations = 0
    for row in workspace.index:
        actual = model.case(row["id"])
        expected = workspace.case(row["id"])
        for key in ("id", "split", "sample"):
            require(actual[key] == expected[key], "Case metadata mismatch")
        for name in ("mixed", "clinical"):
            result = actual["models"][name]
            source = expected["models"][name]
            for lane in ("forecast", "updated"):
                require(result[lane] == source[lane], "Trajectory mismatch at V3 precision")
                scores += len(source[lane])
            a, b = result["explanation"], source["explanation"]
            require(a["base"] == b["base"], "Incorrect explanation reference")
            for got, want in zip(a["features"], b["features"], strict=True):
                require((got["name"], got["group"]) == (want["name"], want["group"]),
                        "Incorrect explanation ordering")
                err = abs(got["phi"] - want["phi"])
                require(err < 1e-10, "Contribution mismatch")
                max_error = max(max_error, err)
            summed = a["base"] + math.fsum(item["phi"] for item in a["features"])
            require(round(1 / (1 + math.exp(-summed)), 4) == source["forecast"][0],
                    "Explanation does not reconstruct surgery score")
            explanations += 1
    print(f"PASS {len(model.index)} cases, {scores} scores at four decimals, "
          f"{explanations} explanations. Max absolute contribution error {max_error:.3g}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("v3", type=Path, help="Trusted private CrohnTwin_V3 directory")
    parser.add_argument("output", type=Path, help="New private file outside the repository")
    args = parser.parse_args()
    dest = args.output.resolve()
    require(not any((p / ".git").exists() or (p / ".git" / "HEAD").exists()
                    for p in dest.parents), "Keep the projection outside version control")
    require(Path(__file__).resolve().parents[2] not in dest.parents, "Choose a private output directory")
    require(not dest.exists(), "Choose a new output path")
    sys.path.insert(0, str(args.v3.resolve() / "unified"))
    from engine import load_workspace
    work = load_workspace(args.v3)
    data = project(work)
    verify(work, data)
    with dest.open("xb") as stream:
        dest.chmod(0o600)
        stream.write(data)
    print(f"Private projection created ({len(data)} bytes).")


if __name__ == "__main__":
    main()
