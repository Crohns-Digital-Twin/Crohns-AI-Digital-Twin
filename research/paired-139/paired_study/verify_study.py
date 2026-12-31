"""Offline checks using only the public protocol, aggregate results and template."""
from pathlib import Path
import csv
import hashlib
import statistics
import unittest

ROOT = Path(__file__).resolve().parent


def rows(name):
    with (ROOT / "results" / name).open() as f:
        return list(csv.DictReader(f))


class StudyTests(unittest.TestCase):
    def test_design_and_counts(self):
        data = rows("paired_runs.csv")
        pairs = {(int(r["seed"]), r["model"]) for r in data}
        self.assertEqual(len(data), 84)
        self.assertEqual(pairs, {(s, m) for s in [411, *range(1, 21)]
                                 for m in ("E2", "Clinical_I", "Clinical_M", "E7")})
        for r in data:
            self.assertEqual(int(r["tp"]) + int(r["fn"]), 78)
            self.assertEqual(int(r["tn"]) + int(r["fp"]), 61)

    def test_contrasts(self):
        main = {r["model"]: r for r in rows("paired_runs.csv") if r["seed"] == "411"}
        differences = rows("paired_contrasts.csv")
        self.assertEqual(len(differences), 12)
        for d in differences:
            key = d["metric"]
            actual = float(main[d["model"]][key]) - float(main[d["reference"]][key])
            self.assertAlmostEqual(actual, float(d["delta"]), places=12)

    def test_e5(self):
        e5 = rows("e5_runs.csv")
        e2 = {r["seed"]: r for r in rows("paired_runs.csv") if r["model"] == "E2"}
        self.assertEqual(len(e5), 21)
        self.assertEqual({r["seed"] for r in e5}, set(e2))
        for r in e5:
            self.assertEqual(r["model"], "E5")
            self.assertEqual(int(r["tp"]) + int(r["fn"]), 78)
            self.assertEqual(int(r["tn"]) + int(r["fp"]), 61)
            for key in ("auroc", "ap", "brier"):
                delta = float(r[key]) - float(e2[r["seed"]][key])
                self.assertAlmostEqual(delta, float(r[key + "_minus_E2"]), places=12)
        primary = next(r for r in e5 if r["seed"] == "411")
        self.assertAlmostEqual(float(primary["auroc"]), 0.5199663724253888, places=12)
        self.assertAlmostEqual(float(primary["brier"]), 0.24700432878743214, places=12)

    def test_protocol(self):
        docs = ROOT.parent / "study_docs"
        digest = hashlib.sha256((docs / "10_PAIRED_TISSUE_RESEARCH_PROTOCOL.md").read_bytes()).hexdigest()
        self.assertIn("SHA-256: " + digest, (docs / "PROTOCOL_LOCK.txt").read_text())

    def test_reference_metrics(self):
        docs = ROOT.parent / "study_docs"
        with (docs / "metrics_primary_partition.csv").open() as f:
            archived = {(r["experiment"], r["metric"]): float(r["value"]) for r in csv.DictReader(f)
                        if r["population"] == "all139" and r["endpoint"] == "ge_i2"}
        runs = rows("paired_runs.csv") + rows("e5_runs.csv")
        for model in ["E2", "E5", "E7"]:
            result = next(r for r in runs if r["model"] == model and r["seed"] == "411")
            for field, key in [("auroc","AUROC"), ("ap","AUPRC"), ("brier","Brier")]:
                self.assertAlmostEqual(float(result[field]), archived[(model, key)], places=10)
        with (docs / "repeated_cv_summary.csv").open() as f:
            estimates = {r["experiment"]: float(r["AUROC_median"]) for r in csv.DictReader(f)
                         if r["population"] == "all139" and r["endpoint"] == "ge_i2"}
        for model in ["E2", "E5", "E7"]:
            repeats = [float(r["auroc"]) for r in runs if r["model"] == model and r["seed"] != "411"]
            self.assertEqual(len(repeats), 20)
            self.assertAlmostEqual(statistics.median(repeats), estimates[model], places=10)

    def test_template(self):
        source = (ROOT / "demo_template.html").read_text(encoding="utf-8")
        self.assertEqual(source.count("__DEMO_DATA__"), 1)
        self.assertNotRegex(source, r"<input|<form|GSM[0-9]+|P_[0-9]+")
        self.assertFalse((ROOT / "paired_demo.html").exists(), "Keep fitted demos outside this folder.")


if __name__ == "__main__":
    unittest.main()
