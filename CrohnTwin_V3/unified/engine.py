"""Private V3 inference for the unified viewer. Use a trusted, locally fitted V3 directory."""
import argparse
import json
import math
from pathlib import Path
import re
import sys

MONTHS = (0, 6, 12, 18, 24)
LANES = {"updated": "assimilated", "forecast": "simulated"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def _export(root, name):
    html = (root / "local_views" / f"Crohn_Twin_{name}.html").read_text(encoding="utf-8")
    script = re.search(r'<script id="payload" type="application/json">(.*?)</script>', html, re.S)
    require(script, "Expected a restored V3 export with its private payload.")
    rows = json.loads(script[1])["patients"]
    by_id = {r["id"]: r for r in rows}
    require(len(rows) == len(by_id) == 196, "Duplicate or missing export rows.")
    return by_id


def _explanation(twin, state, score):
    """Group small terms in log-odds space. Do not export individual feature values."""
    from Src.twin.explain import explain_state

    detail = explain_state(twin.risk, *state, top_k=5)
    terms = [{"name": {"gender": "Recorded sex", "smoking": "Smoking"}.get(c.feature, c.feature),
              "group": c.group, "phi": c.phi} for c in detail.top if c.phi]
    if detail.n_features > len(terms):
        rest = detail.logit - detail.base_logit - math.fsum(t["phi"] for t in terms)
        terms.append({"name": "Remaining features", "group": "other", "phi": rest})
    logit = detail.base_logit + math.fsum(t["phi"] for t in terms)
    probability = 1 / (1 + math.exp(-logit))
    fitted = float(twin.risk.predict_proba(*state)[0])
    require(abs(fitted - probability) < 1e-10 and round(fitted, 4) == score,
            "Surgery explanation does not reconstruct the fitted model score.")
    return {"base": detail.base_logit, "features": terms}


class Workspace:
    def __init__(self, root, simulate):
        self._run = simulate.run_patient
        self._cohort = simulate.load_cohort()
        self._twins = {"mixed": simulate.load_twin("clinical_genes")[0],
                       "clinical": simulate.load_twin("clinical")[0]}
        self._demo, self._scene = _export(root, "Demo"), _export(root, "3D")
        metadata = json.loads((root / "Models" / "metadata.json").read_bytes())
        train, test = set(metadata["train_patients"]), set(metadata["test_patients"])
        eligible = set(self._cohort.matrix("M0I")[0])
        samples = set(self._cohort.matrix("M6")[0])
        require(self._demo.keys() == self._scene.keys() == eligible and
                not (train & test) and len(eligible & test) == 40 and len(eligible & train) == 156,
                "Cohort, exports or split differ from the reviewed V3 run.")
        require(metadata["genes"] == self._cohort.genes, "Unexpected feature order.")
        self._ids = {key.replace("_", ""): key for key in eligible}
        require(len(self._ids) == len(eligible), "Ambiguous display ID.")
        self.index = []
        for code in sorted(self._ids, key=lambda x: int(x[1:])):
            pid = self._ids[code]
            a, b = self._demo[pid], self._scene[pid]
            require(bool(a["has_m6"]) == bool(b["m6"]) == (pid in samples) and a["risk"] == b["risk"],
                    "Archived case metadata disagree.")
            self.index.append({"id": code, "split": "test" if pid in test else "train",
                               "sample": pid in samples, "risk": a["risk"]})
        self._records = {r["id"]: r for r in self.index}

    def case(self, code):
        """Compute both models afresh and refuse a mismatch with either V3 mixed export."""
        pid = self._ids[code]
        info = self._records[code]
        state = self._cohort.state_for(pid, "M0I")
        models = {}
        for key, twin in self._twins.items():
            result = self._run(pid, self._cohort, twin, 24, None, quiet=True, explain=False, rag=False)
            require(result["patient_id"] == pid and result["has_observed_m6"] == info["sample"],
                    "Inconsistent case or follow-up availability.")
            model = {}
            for lane, original in LANES.items():
                rows = result[original]["points"]
                triples = [[r["month"], r["risk"], r["source"]] for r in rows]
                require(len(rows) == len(MONTHS), "Missing visit.")
                for month, (time, value, kind) in zip(MONTHS, triples):
                    sampled = month == 0 or (month == 6 and lane == "updated" and info["sample"])
                    require(month == time and kind == ("observed" if sampled else "simulated")
                            and 0 <= value <= 1, "Invalid visit, score or state source.")
                if key == "mixed":
                    demo = [[r["month"], r["risk"], r["source"]] for r in self._demo[pid][original]]
                    require(triples == demo == self._scene[pid][original] and triples[0][1] == info["risk"],
                            "Mixed run differs from a V3 export. Verify data, models and local_views.")
                model[lane] = [r["risk"] for r in rows]
            require(model["updated"][0] == model["forecast"][0], "Surgery scores disagree.")
            if key == "clinical":
                require(len(set(model["updated"] + model["forecast"])) == 1,
                        "Fixed clinical inputs yielded changing scores.")
            if not info["sample"]:
                require(model["updated"] == model["forecast"], "No biopsy but paths diverged.")
            model["explanation"] = _explanation(twin, state, model["updated"][0])
            models[key] = model
        return {"id": code, "sample": info["sample"], "split": info["split"], "models": models}


def load_workspace(path):
    root = Path(path).resolve()
    require((root / "Src" / "simulate.py").is_file(), "Choose a prepared CrohnTwin_V3 workspace.")
    sys.path.insert(0, str(root))
    from Src import simulate
    require(Path(simulate.__file__).resolve().parents[1] == root, "Use one V3 workspace per process.")
    return Workspace(root, simulate)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("v3", type=Path)
    cli.add_argument("--private-output", type=Path, help="New private JSON path outside any repository.")
    args = cli.parse_args()
    workspace = load_workspace(args.v3)
    cases = [workspace.case(item["id"]) for item in workspace.index]
    text = json.dumps(cases, separators=(",", ":"), allow_nan=False)
    if args.private_output:
        dest = args.private_output.resolve()
        require(not any((p / ".git").is_file() or (p / ".git" / "HEAD").exists() for p in dest.parents),
                "Keep the case export outside version control.")
        with dest.open("x", encoding="utf-8") as file:
            file.write(text)
    n = len(cases)
    points = n * len(MONTHS) * len(LANES)
    print(f"PASS {n} cases, 156 training and 40 test, joined by ID.")
    print(f"PASS {n*2} fresh model runs and surgery explanations reconstructed from log-odds.")
    print(f"PASS {points} mixed scores, months and state sources agree with both original V3 exports.")
    print(f"PASS {points} clinical scores follow fixed inputs. The original exports only store mixed paths.")
    print("Precision is four decimals. Each path includes surgery. Checks measure software agreement only.")


if __name__ == "__main__":
    main()
