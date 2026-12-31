"""
Build and load the local literature corpus.

The corpus is a fixed set of PubMed searches around postoperative Crohn's
recurrence, its risk factors, and the modelling approaches the twin uses. Every
record is re-checked against PubMed (title and year must agree) before it is
marked verified; unverified records are kept for inspection but can never be
cited.

Run:  python -m Src.rag.corpus            # build (needs network once)
      python -m Src.rag.corpus --reverify # re-check every stored record
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import pubmed

ROOT = Path(__file__).resolve().parents[2]
STORE = ROOT / "Data" / "Processed" / "literature"
CORPUS = STORE / "corpus.json"

TOPICS: dict[str, str] = {
    "postoperative_recurrence": (
        "postoperative recurrence Crohn's disease ileocolonic resection Rutgeerts"
    ),
    "risk_factors": (
        "risk factors postoperative recurrence Crohn's disease smoking perforating"
    ),
    "prophylaxis": (
        "postoperative prophylaxis anti-TNF Crohn's disease recurrence randomised"
    ),
    "endoscopic_recurrence": (
        "endoscopic recurrence anastomosis neo-terminal ileum Crohn's disease"
    ),
    "transcriptomics": (
        "gene expression signature mucosa Crohn's disease postoperative recurrence"
    ),
    "biomarkers": (
        "biomarker prediction postoperative recurrence Crohn's disease transcriptomic"
    ),
    "microbiome": (
        "intestinal microbiome dysbiosis Crohn's disease postoperative recurrence"
    ),
    "faecalibacterium": (
        "Faecalibacterium prausnitzii Crohn's disease abundance inflammation"
    ),
    "machine_learning": (
        "machine learning prediction Crohn's disease disease course model"
    ),
    "digital_twin": (
        "digital twin model inflammatory bowel disease simulation personalised"
    ),
    "activity_indices": (
        "Harvey Bradshaw index faecal calprotectin Crohn's disease activity correlation"
    ),
    "smoking": (
        "cigarette smoking Crohn's disease recurrence risk cohort"
    ),
}


def build(per_topic: int = 20, verbose: bool = True) -> dict:
    STORE.mkdir(parents=True, exist_ok=True)
    seen: dict[str, dict] = {}

    for topic, query in TOPICS.items():
        pmids = pubmed.search(query, retmax=per_topic)
        if verbose:
            print(f"{topic:<24} {len(pmids)} hits")
        for i in range(0, len(pmids), 50):
            for record in pubmed.fetch(pmids[i:i + 50]):
                if record["pmid"] in seen:
                    seen[record["pmid"]]["topics"].append(topic)
                else:
                    record["topics"] = [topic]
                    seen[record["pmid"]] = record

    records = list(seen.values())
    if verbose:
        print(f"fetched {len(records)} unique records, verifying each against PubMed")

    verified = 0
    for i, record in enumerate(records):
        ok = pubmed.verify_record(record)
        record["verified"] = bool(ok)
        verified += ok
        if verbose and (i + 1) % 25 == 0:
            print(f"  verified {i + 1}/{len(records)}")

    payload = {
        "source": "NCBI PubMed E-utilities (esearch/efetch/esummary)",
        "topics": TOPICS,
        "records": records,
    }
    CORPUS.write_text(json.dumps(payload, indent=2))
    if verbose:
        print(f"{verified}/{len(records)} verified -> {CORPUS}")
    return payload


def load() -> dict:
    if not CORPUS.exists():
        raise FileNotFoundError(
            f"no corpus at {CORPUS}; run python -m Src.rag.corpus first"
        )
    return json.loads(CORPUS.read_text())


def reverify() -> dict:
    payload = load()
    n_ok = 0
    for record in payload["records"]:
        record["verified"] = bool(pubmed.verify_record(record))
        n_ok += record["verified"]
    CORPUS.write_text(json.dumps(payload, indent=2))
    print(f"{n_ok}/{len(payload['records'])} verified")
    return payload


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reverify", action="store_true")
    ap.add_argument("--per-topic", type=int, default=20)
    args = ap.parse_args()
    if args.reverify:
        reverify()
    else:
        build(per_topic=args.per_topic)


if __name__ == "__main__":
    main()
