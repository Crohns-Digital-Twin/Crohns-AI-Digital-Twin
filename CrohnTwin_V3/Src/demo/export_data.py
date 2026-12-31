"""
Export everything the demo dashboard needs into one JSON file.

Writes Outputs/demo/demo_data.json. Per-patient work is checkpointed to a jsonl
file so the export can be resumed if it is interrupted.

Run:  python -m Src.demo.export_data            # resume/complete the export
      python -m Src.demo.export_data --assemble # only rebuild the JSON
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from ..simulate import build_visits, cohort_median_risk, load_twin
from ..twin.dataset import load_cohort
from ..twin.explain import explain_state
from ..rag.retrieve import Retriever
from ..rag.narrate import clinical_statement
from ..microbiome.ibdmdb import build_visits as build_microbiome_visits
from ..microbiome.activity_twin import ActivityTwin, CHANNELS

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "Outputs" / "demo"
PATIENTS = OUT / "patients.jsonl"


def cohort_block(cohort, twin) -> dict:
    ids, clin, expr, y = cohort.labelled("M0I")
    risks = twin.risk.predict_proba(clin, expr)
    rows = []
    for i, pid in enumerate(ids):
        row = cohort.patients.loc[pid]
        rows.append({
            "id": pid,
            "risk": round(float(risks[i]), 4),
            "label": int(y[i]),
            "rutgeerts": str(row["rutgeerts_score"]),
            "gender": str(row["gender"]),
            "smoking": str(row["smoking"]),
            "anti_tnf": str(row["anti_tnf"]),
            "has_m6": cohort.state_for(pid, "M6") is not None,
        })
    rows.sort(key=lambda r: -r["risk"])
    return {
        "n_patients": len(ids),
        "n_recurrence": int(sum(y)),
        "n_no_recurrence": int(len(y) - sum(y)),
        "median_risk": round(float(np.median(risks)), 4),
        "risks": [round(float(r), 4) for r in risks],
        "labels": [int(v) for v in y],
        "patients": rows,
    }


def patient_block(pid, cohort, twin, retriever, median_risk, horizon=24) -> dict:
    row = cohort.patients.loc[pid]
    clinical, expression = cohort.state_for(pid, "M0I")
    state0 = twin.surgery_state(clinical, expression)
    assim = twin.run(state0, build_visits(pid, cohort, horizon), patient_id=pid)
    sim = twin.run(state0, build_visits(pid, cohort, horizon,
                                        use_observed_followup=False),
                   patient_id=pid)
    explanation = explain_state(twin.risk, clinical, expression, top_k=10)
    statement = clinical_statement(explanation, retriever, median_risk)
    return {
        "id": pid,
        "risk": round(float(explanation.risk), 4),
        "label": int(row["recurrence_label"]),
        "rutgeerts": str(row["rutgeerts_score"]),
        "gender": str(row["gender"]),
        "smoking": str(row["smoking"]),
        "anti_tnf": str(row["anti_tnf"]),
        "has_m6": cohort.state_for(pid, "M6") is not None,
        "assimilated": [p.as_dict() for p in assim.points],
        "simulated": [p.as_dict() for p in sim.points],
        "clinical_contributions": [c.as_dict() for c in explanation.clinical],
        "gene_contributions": [c.as_dict() for c in explanation.top
                               if c.group == "gene"],
        "statement": statement,
    }


def microbiome_block() -> dict:
    visits = build_microbiome_visits()
    t = visits.table
    channels = {}
    channel_path = ROOT / "Outputs" / "microbiome" / "activity_twin_channels.json"
    if channel_path.exists():
        channels = json.loads(channel_path.read_text())
    twin = ActivityTwin(visits, "hbi").fit()

    patients = []
    counts = t.groupby("participant").size().sort_values(ascending=False)
    for participant in counts.index:
        points = twin.trajectory(participant, forecast_steps=2)
        patients.append({
            "id": participant,
            "n_visits": int(counts[participant]),
            "points": [p.as_dict() for p in points],
        })
    return {
        "n_patients": int(t.participant.nunique()),
        "n_visits": int(len(t)),
        "n_hbi": int(t.hbi.notna().sum()),
        "n_calprotectin": int(t.calprotectin.notna().sum()),
        "n_crp": int(t.crp.notna().sum()),
        "median_visits": float(counts.median()),
        "max_visits": int(counts.max()),
        "active_share": round(float(t.activity.mean()), 4),
        "species": len(visits.species_names),
        "channels": channels,
        "patients": patients,
    }


def metrics_block() -> dict:
    train = json.loads((ROOT / "Outputs" / "train_metrics.json").read_text())
    microb = json.loads((ROOT / "Outputs" / "microbiome" / "analysis.json").read_text())
    verify = ROOT / "Outputs" / "rag" / "citation_verification.json"
    cited = ROOT / "Outputs" / "rag" / "citation_verification_cited.json"
    return {
        "train": train,
        "microbiome": {
            "cohort": microb["cohort"],
            "permanova": microb["permanova_microbiome_by_activity"],
            "mantel": microb["mantel_microbiome_vs_calprotectin"],
            "alpha": microb["alpha_diversity_vs_activity"],
            "lead_lag": microb["lead_lag"],
            "predict": microb["predict_next_visit_activity"],
        },
        "citations": {
            "corpus": json.loads(verify.read_text()) if verify.exists() else None,
            "cited": json.loads(cited.read_text()) if cited.exists() else None,
        },
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--assemble", action="store_true")
    ap.add_argument("--max-seconds", type=float, default=100.0)
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    cohort = load_cohort()
    twin, _ = load_twin()
    median_risk = cohort_median_risk(cohort, twin)

    if not args.assemble:
        import time
        started = time.time()
        done = set()
        if PATIENTS.exists():
            for line in PATIENTS.read_text().splitlines():
                if line.strip():
                    done.add(json.loads(line)["id"])
        retriever = Retriever()
        ids = [p for p in cohort.patients.index
               if cohort.state_for(p, "M0I") is not None]
        todo = [p for p in ids if p not in done]
        print(f"{len(done)} done, {len(todo)} to go")
        with PATIENTS.open("a") as fh:
            for pid in todo:
                if time.time() - started > args.max_seconds:
                    print("time budget reached; re-run to continue")
                    break
                fh.write(json.dumps(patient_block(
                    pid, cohort, twin, retriever, median_risk)) + "\n")
                fh.flush()

    records = [json.loads(line) for line in PATIENTS.read_text().splitlines()
               if line.strip()]
    print(f"assembling {len(records)} patient records")
    payload = {
        "cohort": cohort_block(cohort, twin),
        "patients": records,
        "microbiome": microbiome_block(),
        "metrics": metrics_block(),
    }
    (OUT / "demo_data.json").write_text(json.dumps(payload, separators=(",", ":")))
    size = (OUT / "demo_data.json").stat().st_size
    print(f"written: {OUT / 'demo_data.json'} ({size / 1e6:.2f} MB, "
          f"{len(records)} patients)")


if __name__ == "__main__":
    main()
