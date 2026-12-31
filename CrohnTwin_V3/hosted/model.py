"""CrohnTwin V3 reader for an owner-provisioned, private projection.

Serving uses only the Python standard library. Each call evaluates the fitted
logistic heads and advances the projected PCA/ridge state. The projection
contains research data. Do not serve its bytes or expose them to the client.
"""
import json
import math
import re
import zlib


def _dot(left, right):
    return math.fsum(x * y for x, y in zip(left, right, strict=True))


def _probability(logit):
    return round(1.0 / (1.0 + math.exp(-logit)), 4)


class Model:
    def __init__(self, raw_bytes):
        # A service configuration file, never an input from the review UI.
        decoder = zlib.decompressobj()
        data = decoder.decompress(raw_bytes, 1_000_000)
        if not decoder.eof or decoder.unused_data:
            raise ValueError("Invalid projection stream")
        pack = json.loads(data)
        if pack["format"] != "crohntwin-v3-projection-1":
            raise ValueError("Unknown projection format")
        self._heads = pack["heads"]
        self._n_pc = pack["n_pc"]
        self._step = pack["step"]
        self._bias = pack["bias"]
        self._labels = pack["labels"]
        self._rows = {}
        self.index = []
        for row in pack["rows"]:
            code, split, clinical, initial, followup, _ = row
            if (not re.fullmatch(r"P[1-9][0-9]*", code) or code in self._rows
                    or split not in {"train", "test"}):
                raise ValueError("Invalid study code or split")
            self._rows[code] = row
            risk = _probability(self._logit("mixed", clinical, initial))
            self.index.append(dict(id=code, split=split, sample=followup is not None, risk=risk))
        if (len(self.index) != 196 or sum(r["split"] == "test" for r in self.index) != 40
                or sum(r["sample"] for r in self.index) != 116):
            raise ValueError("Inconsistent V3 cohort")

    def _logit(self, name, clinical, state):
        head = self._heads[name]
        terms = [w * (x - c) for w, x, c in zip(head["clinical"], clinical, head["center"], strict=True)]
        if name == "mixed":
            terms.append(_dot(head["blocks"], state[self._n_pc:]))
        return head["base"] + math.fsum(terms)

    def _explain(self, name, clinical, top_genes, logit):
        head = self._heads[name]
        values = [(w * (x - c), i) for i, (w, x, c) in enumerate(
            zip(head["clinical"], clinical, head["center"], strict=True))]
        if name == "mixed":
            values.extend((head["gene_weights"][j] * delta, j + 2) for j, delta in top_genes)
        values.sort(key=lambda pair: -abs(pair[0]))
        terms = [dict(name=self._labels[i], group="clinical" if i < 2 else "gene", phi=v)
                 for v, i in values[:5] if v]
        if head["count"] > len(terms):
            rest = logit - head["base"] - math.fsum(t["phi"] for t in terms)
            terms.append(dict(name="Remaining features", group="other", phi=rest))
        return dict(base=head["base"], features=terms)

    def _advance(self, clinical, state):
        inputs = clinical + state[:self._n_pc]
        return [offset + _dot(coeffs, inputs)
                for offset, coeffs in zip(self._bias, self._step, strict=True)]

    def case(self, code):
        """Return both models and both five-visit paths for one study code."""
        _, split, clinical, initial, followup, top_genes = self._rows[code]
        models = {}
        for name in ("mixed", "clinical"):
            surgery = self._logit(name, clinical, initial)
            result = {"explanation": self._explain(name, clinical, top_genes, surgery)}
            for lane in ("updated", "forecast"):
                path = [_probability(surgery)]
                state = initial
                for month in (6, 12, 18, 24):
                    if month == 6 and lane == "updated" and followup is not None:
                        state = followup
                    elif name == "mixed":
                        state = self._advance(clinical, state)
                    # The clinical head uses only the unchanged clinical vector.
                    path.append(_probability(self._logit(name, clinical, state)))
                result[lane] = path
            models[name] = result
        return dict(id=code, split=split, sample=followup is not None, models=models)
