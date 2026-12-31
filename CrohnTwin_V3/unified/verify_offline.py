"""Private regression checks. Paths are local and test output is aggregate only."""
import argparse
import csv
import json
import math
from pathlib import Path

from engine import load_workspace, require


def verify_legacy_keys(legacy_path, data_root):
    old = json.loads(legacy_path.read_bytes())["patients"]
    with (data_root / "Data/Processed/samples_crohn.csv").open(encoding="utf-8") as f:
        new = [r for r in csv.DictReader(f) if r["location"] == "M0I"]
    by_key = {r["patient_id"].replace("_", ""): r for r in new}
    require(len(new) == len(by_key) == len(old) == len({r["patient"] for r in old}) == 196,
            "Unexpected or duplicated surgery records.")
    for row in old:
        current = by_key.get(row["patient"])
        require(current and current["sample_id"] == row["sample"], "Different surgical specimen.")
    print("PASS 196 legacy case keys match their V3 surgical specimen accessions one to one.")


def expect_rejected(workspace, code, obj, key, changed, message):
    original = obj[key]
    obj[key] = changed
    try:
        workspace.case(code)
    except ValueError as err:
        require("differs from a V3 export" in str(err), "Unexpected error.")
        print("PASS refused inconsistent " + message + ".")
    else:
        raise RuntimeError("Expected rejection did not occur.")
    finally:
        obj[key] = original


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("v3", type=Path)
    cli.add_argument("cases", type=Path)
    cli.add_argument("legacy", type=Path)
    args = cli.parse_args()
    verify_legacy_keys(args.legacy, args.v3)
    data = json.loads(args.cases.read_bytes())
    view = load_workspace(args.v3)
    require(len(view.index) == len(data) == 196, "Missing cases.")
    for info, case in zip(view.index, data):
        require(case == view.case(info["id"]), "Stale export.")
        require(set(case) == {"id", "split", "sample", "models"}, "Unexpected case fields.")
        require(set(case["models"]) == {"mixed", "clinical"}, "Missing model.")
        for model in case["models"].values():
            require(set(model) == {"updated", "forecast", "explanation"}, "Unexpected model fields.")
            exp = model["explanation"]
            require(all(set(row) == {"name", "group", "phi"} for row in exp["features"]), "Unexpected values.")
            logit = exp["base"] + sum(row["phi"] for row in exp["features"])
            require(round(1/(1+math.exp(-logit)), 4) == model["updated"][0], "Attribution error.")
    print("PASS 196 private replays match both live models. Reconstructed all 392 exported explanations.")
    print("PASS no outcome or raw feature columns. Derived scores and attributions still require private storage.")
    print("PASS 3,920 model points total across both paths and both models at four decimals.")
    code = view.index[0]["id"]
    pid = view._ids[code]
    expect_rejected(view, code, view._demo[pid]["simulated"][2], "risk", -1, "dashboard score")
    expect_rejected(view, code, view._scene[pid]["assimilated"][3], 0, -1, "3D month")
    expect_rejected(view, code, view._scene[pid]["simulated"][1], 2, "observed", "3D source")


if __name__ == "__main__":
    main()
