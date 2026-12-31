"""
Retrieval over the local corpus, with sentence-level grounding.

A sentence is only used as evidence for a feature if it actually contains the
feature's name (or one of its aliases) and one of the context terms. That rule
is what stops the layer from attaching a real paper to a claim it does not
support.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from . import corpus as corpus_mod
from . import pubmed

ROOT = Path(__file__).resolve().parents[2]
ONLINE_CACHE = ROOT / "Data" / "Processed" / "literature" / "online_cache.json"

CONTEXT_TERMS = ("crohn", "ibd", "inflammatory bowel", "recurrence", "postoperative",
                 "post-operative", "ileal", "intestinal", "mucosa")

# A sentence is only evidence if it makes a claim, not just names the feature:
# it has to carry an association cue as well.
CUE_TERMS = ("risk", "recurrence", "recurr", "predict", "associat", "increase",
             "increased", "higher", "lower", "reduc", "worsen", "protect",
             "odds", "hazard", "factor", "rate", "likelihood", "correlat")
SPECIFIC_TERMS = ("recurrence", "postoperative", "post-operative", "resection")
# sentences that only announce a variable list or describe a cohort
LIST_PENALTY = ("were investigated", "we investigated", "the following factors",
                "were included", "included with a median", "patients were included",
                "data were collected", "was examined", "we examined", "was evaluated",
                "aim of this study", "aim of the study", "we aimed")
EFFECT_PATTERN = re.compile(
    r"(odds ratio|hazard ratio|relative risk|95%\s*ci|\bp\s*[=<]|\d\.\d+\s*[-\u2013]\s*\d\.\d+)",
    re.IGNORECASE,
)


@dataclass
class Passage:
    pmid: str
    title: str
    journal: str
    year: str
    sentence: str
    score: float
    verified: bool

    def as_dict(self) -> dict:
        return {
            "pmid": self.pmid,
            "title": self.title,
            "journal": self.journal,
            "year": self.year,
            "quote": self.sentence,
            "score": round(float(self.score), 3),
            "verified": self.verified,
        }


def split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", text or "")
    return [p.strip() for p in parts if len(p.strip()) > 40]


class Retriever:
    def __init__(self, payload: dict | None = None):
        payload = payload or corpus_mod.load()
        self.docs = [d for d in payload["records"] if d.get("abstract")]
        self._fit()

    def _fit(self) -> None:
        texts = [f"{d['title']} {d['abstract']}" for d in self.docs]
        self.vectorizer = TfidfVectorizer(
            stop_words="english", ngram_range=(1, 2), min_df=1, sublinear_tf=True
        )
        self.matrix = self.vectorizer.fit_transform(texts)
        self.idf = dict(zip(self.vectorizer.get_feature_names_out(),
                            self.vectorizer.idf_))

    def add(self, record: dict) -> None:
        if any(d["pmid"] == record["pmid"] for d in self.docs):
            return
        if not record.get("abstract"):
            return
        self.docs.append(record)
        self._fit()

    # ------------------------------------------------------------- retrieval
    def search(self, query: str, k: int = 5) -> list[tuple[dict, float]]:
        q = self.vectorizer.transform([query])
        scores = (self.matrix @ q.T).toarray().ravel()
        order = np.argsort(-scores)[:k]
        return [(self.docs[i], float(scores[i])) for i in order if scores[i] > 0]

    def evidence(self, feature: str, aliases: tuple[str, ...] = (),
                 context: str = "Crohn's disease", k: int = 3,
                 require_cue: bool = True,
                 require_specific: bool = True) -> list[Passage]:
        """Sentences that mention the feature, the context, and make a claim."""
        terms = tuple(t.lower() for t in (feature, *aliases) if t)
        query = f"{feature} {context}"
        out: list[Passage] = []
        for doc, _ in self.search(query, k=max(k * 8, 24)):
            for sentence in split_sentences(doc["abstract"]):
                low = sentence.lower()
                if not any(t in low for t in terms):
                    continue
                if not any(c in low for c in CONTEXT_TERMS):
                    continue
                if require_cue and not any(c in low for c in CUE_TERMS):
                    continue
                # the statement is about postoperative recurrence, so the
                # evidence sentence has to be about that too
                if require_specific and not any(t in low for t in SPECIFIC_TERMS):
                    continue
                score = sum(self.idf.get(w, 1.0) for w in low.split()
                            if w in self.idf) / np.sqrt(len(low.split()))
                score += 0.5 * sum(1 for t in SPECIFIC_TERMS if t in low)
                if any(phrase in low for phrase in LIST_PENALTY):
                    score -= 3.0
                if EFFECT_PATTERN.search(sentence):
                    score += 2.5
                if len(sentence) > 350:
                    score -= 1.0
                out.append(Passage(
                    pmid=doc["pmid"], title=doc["title"], journal=doc["journal"],
                    year=doc["year"], sentence=sentence, score=score,
                    verified=bool(doc.get("verified")),
                ))
        out.sort(key=lambda p: -p.score)
        return out[:k]


def online_lookup(feature: str, context: str = "Crohn's disease") -> list[dict]:
    """Ask PubMed for this feature, verifying each record before use."""
    cache = {}
    if ONLINE_CACHE.exists():
        cache = json.loads(ONLINE_CACHE.read_text())
    key = f"{feature} :: {context}"
    if key in cache:
        return cache[key]

    query = f"{feature} AND ({context} OR IBD OR \"inflammatory bowel disease\")"
    records = []
    try:
        pmids = pubmed.search(query, retmax=8)
        for batch in range(0, len(pmids), 8):
            for record in pubmed.fetch(pmids[batch:batch + 8]):
                if record.get("abstract"):
                    record["verified"] = bool(pubmed.verify_record(record))
                    records.append(record)
    except Exception as exc:  # network down or PubMed unhappy
        records = []
        print(f"  online lookup failed for {feature}: {exc}")

    cache[key] = records
    ONLINE_CACHE.parent.mkdir(parents=True, exist_ok=True)
    ONLINE_CACHE.write_text(json.dumps(cache, indent=2))
    return records
