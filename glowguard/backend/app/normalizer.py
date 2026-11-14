"""Stage 2: ingredient normalization.

Three methods so the AI can be compared against a baseline (see eval/eval_normalizer.py):
  - "fuzzy":  baseline, fuzzy string match against the established ingredient list
  - "lookup": exact / token-boundary lookup against ingredient_lookup.json
  - "full":   lookup first, then embedding-similarity fallback for unseen names (primary method)
The embedding fallback uses char n-gram TF-IDF offline; if GLOWGUARD_EMBEDDER=st and
sentence-transformers is installed, it uses sentence embeddings instead.
"""
from __future__ import annotations
import json
import re
from functools import lru_cache
from typing import Optional

from rapidfuzz import fuzz, process

from . import config

_PAREN = re.compile(r"\(([^)]*)\)")
# words shared by many unrelated INCI names; ignored by the embedding fallback so that
# "stearyl alcohol" is not matched to "sd alcohol" just because both contain "alcohol"
GENERIC = {"acid", "alcohol", "sodium", "potassium", "extract", "oil", "water", "hydrolyzed", "peg"}
_NOISE = re.compile(r"[\d.,]+\s*%|\*|[®™]")


def clean(raw: str) -> str:
    s = raw.lower().strip()
    s = _NOISE.sub(" ", s)
    s = s.replace("_", " ")
    s = re.sub(r"[^a-z0-9()\-/ .]", " ", s)
    s = re.sub(r"\s+", " ", s).strip(" .")
    return s


def split_inci(text: str) -> list[str]:
    """Split a raw INCI list on commas / semicolons / newlines / bullets, keeping parentheses intact."""
    if not text:
        return []
    parts, depth, cur = [], 0, []
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        if ch in ",;\n•" and depth == 0:
            parts.append("".join(cur)); cur = []
        else:
            cur.append(ch)
    parts.append("".join(cur))
    return [p.strip() for p in parts if p.strip()]


class Normalizer:
    def __init__(self, lookup_path=None):
        path = lookup_path or config.DATA / "ingredient_lookup.json"
        raw = json.loads(open(path, encoding="utf-8").read())
        self.categories = {k: v for k, v in raw.items() if not k.startswith("_")}
        self.syn2cat: dict[str, str] = {}
        for cat, syns in self.categories.items():
            for s in syns:
                self.syn2cat[s.lower()] = cat
        self.synonyms = sorted(self.syn2cat, key=len, reverse=True)
        # token-boundary patterns, longest first; short ones (<4 chars like "aha") only match whole tokens
        self._pats = [(s, re.compile(r"(?<![a-z0-9])" + re.escape(s) + r"(?![a-z0-9])(?!\s*-\s*free\b|\s+free\b)")) for s in self.synonyms]
        self._emb = None  # lazy

    # ---- baseline -------------------------------------------------------------
    def fuzzy(self, raw: str, threshold: int = 85) -> Optional[str]:
        c = clean(raw)
        if not c:
            return None
        m = process.extractOne(c, self.synonyms, scorer=fuzz.ratio)
        if m and m[1] >= threshold:
            return self.syn2cat[m[0]]
        return None

    # ---- lookup ---------------------------------------------------------------
    def lookup(self, raw: str) -> Optional[str]:
        c = clean(raw)
        if not c:
            return None
        if c in self.syn2cat:
            return self.syn2cat[c]
        candidates = [c] + [clean(m) for m in _PAREN.findall(c)]
        stripped = clean(_PAREN.sub(" ", c))
        candidates.append(stripped)
        for cand in candidates:
            if cand in self.syn2cat:
                return self.syn2cat[cand]
        for cand in candidates:
            for syn, pat in self._pats:
                if pat.search(cand):
                    return self.syn2cat[syn]
        return None

    # ---- embedding fallback ---------------------------------------------------
    def _embedder(self):
        if self._emb is None:
            from .embedders import make_embedder
            e = make_embedder(char_ngrams=True)
            self._syn_core = [self._core(x) or x for x in self.synonyms]
            self._syn_matrix = e.fit(self._syn_core)
            self._emb = e
        return self._emb

    @staticmethod
    def _core(text: str) -> str:
        return " ".join(t for t in text.split() if t not in GENERIC)

    def embed_fallback(self, raw: str, threshold: float = 0.7) -> Optional[str]:
        c = self._core(clean(_PAREN.sub(" ", clean(raw))))
        if not c:
            return None
        e = self._embedder()
        sims = e.similarity(self._syn_matrix, e.encode([c]))
        i = int(sims.argmax())
        return self.syn2cat[self.synonyms[i]] if float(sims[i]) >= threshold else None

    # ---- public ---------------------------------------------------------------
    def normalize(self, raw: str, method: str = "full") -> Optional[str]:
        if method == "fuzzy":
            return self.fuzzy(raw)
        if method == "lookup":
            return self.lookup(raw)
        return self.lookup(raw) or self.embed_fallback(raw)

    def categorize_list(self, raws: list[str], method: str = "full") -> list[dict]:
        out = []
        for r in raws:
            out.append({"raw": r, "category": self.normalize(r, method)})
        return out

    def scan_text(self, text: str) -> list[dict]:
        """Find ingredient mentions in free text (e.g. a user's routine description or an LLM explanation)."""
        t = " " + text.lower() + " "
        found, taken = [], []
        for syn, pat in self._pats:
            for m in pat.finditer(t):
                span = m.span()
                if any(not (span[1] <= a or span[0] >= b) for a, b in taken):
                    continue
                taken.append(span)
                found.append({"text": syn, "category": self.syn2cat[syn], "span": span})
        found.sort(key=lambda d: d["span"][0])
        return [{"text": f["text"], "category": f["category"]} for f in found]


@lru_cache(maxsize=1)
def get_normalizer() -> Normalizer:
    return Normalizer()
