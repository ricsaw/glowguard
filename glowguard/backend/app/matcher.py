"""Stage 5a: product matching.

score = text similarity (TF-IDF by default, sentence-transformers optional)
      + W_CONCERN * mean(dataset concern score / 10 over the user's concerns)
      + skin-type suitability adjustment (dataset `suits_*`: ok / caution / avoid)
      + small nudges from the free-of flags (fragrance / drying alcohol).
Hard filter: a product the dataset marks `avoid` for EVERY skin type the user selected is dropped.
There is no price or budget logic anywhere.
Conflicts are FLAGGED, not silently filtered: 'avoid' candidates are moved to `excluded` with the reasons shown."""
from __future__ import annotations

from . import conflicts
from .ingest import CONCERN_COLUMNS
from .embedders import make_embedder
from .normalizer import get_normalizer

W_CONCERN = 0.8
SUIT_ADJ = {"ok": 0.10, "caution": -0.08, "avoid": -0.25}

CONCERN_TEXT = {
    "acne": "acne breakouts blemishes clogged pores salicylic benzoyl peroxide",
    "aging": "aging fine lines wrinkles retinol peptides firmness",
    "dark_spots": "dark spots hyperpigmentation uneven tone vitamin c brightening niacinamide",
    "redness": "redness sensitive soothing calming irritation",
    "dryness": "dryness dehydration hydrating moisturizing ceramides hyaluronic",
    "dullness": "dullness brightening glow vitamin c exfoliating",
    "large_pores": "pores blackheads oil control niacinamide salicylic",
    "excess_oil": "oily shine excess oil sebum mattifying",
    "damaged_barrier": "barrier repair ceramides soothing",
    "rough_texture": "rough texture smoothing exfoliating",
    "under_eye": "under eye dark circles puffiness eye",
    "sun_protection": "sunscreen spf uv protection",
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
        strong = " ".join(CONCERN_TEXT.get(c, c) for c, v in p["scores"].items() if v >= 6)
        return (f"{p['name']} {p['category']} {p['description']} {cats} {' '.join(p['key_actives'])} {strong} "
                f"{' '.join(p['ingredients_raw'])}")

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

    @staticmethod
    def concern_fit(p: dict, concerns: list[str]) -> float:
        vals = [p["scores"][c] / 10 for c in concerns if c in CONCERN_COLUMNS]
        return sum(vals) / len(vals) if vals else 0.0

    @staticmethod
    def skin_adjust(p: dict, skin_types: list[str]) -> float:
        vals = [SUIT_ADJ[p["suits"][s]] for s in skin_types if s in p["suits"]]
        return sum(vals) / len(vals) if vals else 0.0

    @staticmethod
    def skin_blocked(p: dict, skin_types: list[str]) -> bool:
        known = [p["suits"][s] for s in skin_types if s in p["suits"]]
        return bool(known) and all(v == "avoid" for v in known)

    def recommend(self, profile: dict, top_k: int = 6, rank_only: bool = False) -> dict:
        sims = self.emb.similarity(self.matrix, self.emb.encode([self.query_text(profile)]))
        scored = []
        for i, p in enumerate(self.products):
            if self.skin_blocked(p, profile["skin_types"]):
                continue
            s = (float(sims[i]) + W_CONCERN * self.concern_fit(p, profile["concerns"])
                 + self.skin_adjust(p, profile["skin_types"]) + self._flag_adjust(p, profile))
            scored.append((s, p))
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
