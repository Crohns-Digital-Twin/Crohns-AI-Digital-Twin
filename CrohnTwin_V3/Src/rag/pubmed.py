"""
PubMed access through the public E-utilities API.

No API key and no account: E-utilities allows three requests a second without a
key, so the calls below are spaced and batched. Every record that ends up in the
corpus is re-checked against PubMed before it is marked verified, and the
explanation layer refuses to cite anything that is not verified.
"""
from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
TOOL = "crohn_digital_twin"
EMAIL = "noreply@example.org"
_SLEEP = 0.4


def _get(url: str) -> str:
    time.sleep(_SLEEP)
    req = urllib.request.Request(url, headers={"User-Agent": f"{TOOL}/1.0"})
    with urllib.request.urlopen(req, timeout=60) as fh:
        return fh.read().decode("utf-8", errors="replace")


def search(query: str, retmax: int = 25) -> list[str]:
    params = urllib.parse.urlencode({
        "db": "pubmed", "term": query, "retmax": retmax,
        "retmode": "json", "sort": "relevance",
        "tool": TOOL, "email": EMAIL,
    })
    data = json.loads(_get(f"{BASE}/esearch.fcgi?{params}"))
    return data.get("esearchresult", {}).get("idlist", [])


def _text(node) -> str:
    return "".join(node.itertext()).strip() if node is not None else ""


def fetch(pmids: list[str]) -> list[dict]:
    """Fetch article records for a batch of PMIDs."""
    if not pmids:
        return []
    params = urllib.parse.urlencode({
        "db": "pubmed", "id": ",".join(pmids), "retmode": "xml",
        "tool": TOOL, "email": EMAIL,
    })
    xml = _get(f"{BASE}/efetch.fcgi?{params}")
    root = ET.fromstring(xml)
    out = []
    for art in root.findall(".//PubmedArticle"):
        pmid = _text(art.find(".//MedlineCitation/PMID"))
        article = art.find(".//Article")
        if article is None:
            continue
        title = _text(article.find("ArticleTitle"))
        abstract = " ".join(
            _text(a) for a in article.findall(".//Abstract/AbstractText")
        ).strip()
        journal = _text(article.find(".//Journal/Title"))
        year = _text(article.find(".//JournalIssue/PubDate/Year")) or \
            _text(article.find(".//JournalIssue/PubDate/MedlineDate"))[:4]
        authors = [
            _text(a.find("LastName")) + " " + _text(a.find("Initials"))
            for a in article.findall(".//AuthorList/Author")[:3]
            if a.find("LastName") is not None
        ]
        doi = ""
        for el in art.findall(".//ELocationID"):
            if el.get("EIdType") == "doi":
                doi = _text(el)
        pubtypes = [_text(p) for p in art.findall(".//PublicationTypeList/PublicationType")]
        out.append({
            "pmid": pmid, "title": title, "abstract": abstract,
            "journal": journal, "year": year, "authors": authors,
            "doi": doi, "pubtypes": pubtypes,
        })
    return out


def verify(pmid: str) -> dict | None:
    """Live check that a PMID exists and return its current metadata."""
    params = urllib.parse.urlencode({
        "db": "pubmed", "id": pmid, "retmode": "json",
        "tool": TOOL, "email": EMAIL,
    })
    try:
        data = json.loads(_get(f"{BASE}/esummary.fcgi?{params}"))
    except Exception:
        return None
    result = data.get("result", {})
    record = result.get(pmid)
    if not record or record.get("error"):
        return None
    return {
        "pmid": pmid,
        "title": record.get("title", ""),
        "journal": record.get("source", ""),
        "pubdate": record.get("pubdate", ""),
        "authors": [a.get("name", "") for a in record.get("authors", [])[:3]],
    }


def _norm(text: str) -> str:
    return " ".join(text.lower().replace("[", "").replace("]", "").split())


def verify_record(record: dict) -> bool:
    """A stored record is trustworthy only if PubMed still returns it and the
    title and year agree with what we stored."""
    live = verify(record["pmid"])
    if live is None:
        return False
    if _norm(live["title"])[:120] != _norm(record["title"])[:120]:
        return False
    live_year = (live.get("pubdate") or "")[:4]
    stored_year = (record.get("year") or "")[:4]
    return (not stored_year) or (live_year == stored_year)
