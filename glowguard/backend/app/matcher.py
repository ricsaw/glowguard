"""Stage 5a: product matching. Embedding similarity (TF-IDF by default, sentence-transformers optional),
then hard filters (budget, explicit skin-type compatibility) and conflict handling.
Conflicts are FLAGGED, not silently filtered: 'avoid' candidates are moved to `excluded` with the reasons shown."""
from __future__ import annotations
from collections import defaultdict

from . import conflicts
from .embedders import make_embedder
from .normalizer import get_normalizer

CONCERN_TEXT = {
    "acne": "acne breakouts blemishes clogged pores salicylic benzoyl peroxide",
    "aging": "aging fine lines wrinkles retinol peptides firmness",
    "dark_spots": "dark spots hyperpigmentation uneven tone vitamin c brightening niacinamide",
    "redness": "redness sensitive soothing calming irritation",
    "dryness": "dryness dehydration hydrating moisturizing ceramides hyaluronic",
    "dullness": "dullness brightening glow vitamin c exfoliating",
    "large_pores": "pores oil control niacinamide salicylic",
}


class ProductIndex:
    def __init__(self, products: list[dict]):
        self.n = get_normalizer()
        self.products = []
        for p in products:
            items = [{"name": r, "category": self.n.normalize(r)} for r in p["ingredients_raw"]]
            q = dict(p); q["ingredients"] = items
            q["categories"] = sorted({i["category"] for i in items if i["category"]})
            self.products.append(q)
        self.emb = make_embedder()
        self.matrix = self.emb.fit([self._doc(p) for p in self.products])

    @staticmethod
    def _doc(p: dict) -> str:
        cats = " ".join(c.replace("_", " ") for c in p["categories"])
        reviews = " ".join(r.get("text", "") for r in p.get("reviews", []))
        return f"{p['name']} {p['category']} {p['description']} {cats} {' '.join(p['ingredients_raw'])} {reviews}"

    @staticmethod
    def query_text(profile: dict) -> str:
        parts = list(profile["skin_types"]) + [CONCERN_TEXT.get(c, c) for c in profile["concerns"]]
        parts.append(profile.get("free_text", ""))
        return " ".join(parts).strip() or "skincare"

    @staticmethod
    def _flag_adjust(p: dict, profile: dict) -> float:
        """Small, documented nudges from the dataset's own ingredient flags (not medical claims)."""
        f = p.get("flags") or {}
        sensitive = "sensitive" in profile["skin_types"] or "redness" in profile["concerns"]
        dry = "dry" in profile["skin_types"] or "dryness" in profile["concerns"]
        adj = 0.0
        if sensitive and f.get("fragrance"):
            adj -= 0.10
        if (sensitive or dry) and f.get("drying_alcohol"):
            adj -= 0.10
        return adj

    def _skin_bonus(self, p: dict, skin_types: list[str]) -> float:
        b = 0.0
        if skin_types and p["skin_types"] and set(skin_types) & set(p["skin_types"]):
            b += 0.10
        by = defaultdict(list)
        for r in p.get("reviews", []):
            by[r.get("skin_type")].append(r.get("rating", 3))
        for st in skin_types[:1]:
            if by.get(st):
                b += 0.05 * ((sum(by[st]) / len(by[st])) - 3) / 2
        return b

    def recommend(self, profile: dict, top_k: int = 6, rank_only: bool = False) -> dict:
        sims = self.emb.similarity(self.matrix, self.emb.encode([self.query_text(profile)]))
        scored = []
        for i, p in enumerate(self.products):
            if profile["budget"] is not None and p["price"] is not None and p["price"] > profile["budget"]:
                continue
            if profile["skin_types"] and p["skin_types"] and not (set(profile["skin_types"]) & set(p["skin_types"])):
                continue
            scored.append((float(sims[i]) + self._skin_bonus(p, profile["skin_types"]) + self._flag_adjust(p, profile), p))
        scored.sort(key=lambda t: -t[0])
        if rank_only:
            return {"ranked": [{"product": p, "score": s} for s, p in scored[:top_k]], "excluded": []}
        picks, excluded = [], []
        for s, p in scored:
            cand = conflicts.check_candidate(profile["routine"], p["ingredients"], p["name"])
            entry = {"product": p, "score": round(s, 4), "conflicts": cand}
            if cand["status"] == "avoid":
                if len(excluded) < 5:
                    excluded.append(entry)
                continue
            picks.append(entry)
            if len(picks) >= top_k:
                break
        return {"ranked": picks, "excluded": excluded}
