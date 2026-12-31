"""
Second-source verification of every PMID the layer prints.

The corpus is verified against NCBI when it is built. This script re-checks each
cited identifier against Europe PMC, which is an independent index: same PMID,
same paper. A citation that fails either check is reported and must not be
printed by the explanation layer.

Run:  python -m Src.rag.verify_citations            # whole corpus
      python -m Src.rag.verify_citations --cited    # only what the statements cite
"""
from __future__ import annotations

import argparse
import difflib
import json
import urllib.parse
import urllib.request
from pathlib import Path

from . import corpus as corpus_mod

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "Outputs" / "rag"
EPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"


def europepmc(pmid: str) -> dict | None:
    params = urllib.parse.urlencode({
        "query": f"EXT_ID:{pmid} AND SRC:MED", "format": "json",
        "resultType": "lite",
    })
    try:
        with urllib.request.urlopen(f"{EPMC}?{params}", timeout=30) as fh:
            data = json.loads(fh.read().decode())
    except Exception:
        return None
    results = data.get("resultList", {}).get("result", [])
    if not results:
        return None
    hit = results[0]
    return {
        "title": hit.get("title", ""),
        "journal": hit.get("journalTitle", ""),
        "year": hit.get("pubYear", ""),
        "doi": hit.get("doi", ""),
    }


def _ratio(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio()


def verify(pmids: list[str], corpus_titles: dict[str, str]) -> dict:
    rows = []
    for pmid in pmids:
        live = europepmc(pmid)
        stored = corpus_titles.get(pmid, "")
        if live is None:
            rows.append({"pmid": pmid, "found": False, "match": False,
                         "stored_title": stored})
            continue
        ratio = _ratio(stored, live["title"]) if stored else 0.0
        rows.append({
            "pmid": pmid,
            "found": True,
            "match": bool(ratio >= 0.85),
            "title_similarity": round(ratio, 3),
            "stored_title": stored,
            "europepmc_title": live["title"],
            "journal": live["journal"],
            "year": live["year"],
            "doi": live["doi"],
        })
    ok = sum(1 for r in rows if r["match"])
    return {"checked": len(rows), "verified": ok, "failed": len(rows) - ok,
            "rows": rows}


def cited_pmids() -> list[str]:
    pmids: set[str] = set()
    for path in list(OUT.glob("statement_*.json")) + list(
            (ROOT / "Outputs").glob("trajectory_*.json")):
        try:
            data = json.loads(path.read_text())
        except json.JSONDecodeError:
            continue
        if not isinstance(data, dict):
            continue
        citations = []
        if isinstance(data.get("citations"), list):
            citations.extend(data["citations"])
        statement = data.get("statement")
        if isinstance(statement, dict):
            citations.extend(statement.get("citations", []))
        for citation in citations:
            if isinstance(citation, dict) and citation.get("pmid"):
                pmids.add(str(citation["pmid"]))
    return sorted(pmids)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cited", action="store_true",
                    help="verify only the PMIDs the statements cite")
    args = ap.parse_args()

    payload = corpus_mod.load()
    titles = {r["pmid"]: r["title"] for r in payload["records"]}
    pmids = cited_pmids() if args.cited else sorted(titles)
    result = verify(pmids, titles)

    OUT.mkdir(parents=True, exist_ok=True)
    name = "citation_verification_cited.json" if args.cited else "citation_verification.json"
    (OUT / name).write_text(json.dumps(result, indent=2))
    print(f"{result['verified']}/{result['checked']} PMIDs verified against Europe PMC")
    for row in result["rows"]:
        if not row["match"]:
            print("  FAILED:", row["pmid"], row.get("stored_title", "")[:70])
    print(f"written: {OUT / name}")


if __name__ == "__main__":
    main()
