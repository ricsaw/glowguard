"""Matcher sanity eval on the bundled CSV.

IMPORTANT: the CSV has no reviews, so there is no independent ground truth for "is this a good recommendation".
The concern scores and suitability labels are the dataset's own, and the matcher uses them, so this eval only checks
that the ranker honours them (it is partly circular by construction). It compares the full matcher with a text-only
baseline (TF-IDF similarity, no scores / suitability):
  - mean dataset score for the queried concern among the top-K
  - share of the top-K the dataset marks 'avoid' for the queried skin type (should be 0 for the full matcher)
Real validation needs user outcomes or reviews with skin types."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import ingest, matcher
from app.matcher import ProductIndex

K = 5
CASES = [("oily", "acne"), ("oily", "excess_oil"), ("dry", "dryness"), ("sensitive", "redness"), ("normal", "aging"),
         ("combination", "dark_spots"), ("dry", "damaged_barrier"), ("oily", "large_pores")]


def top(idx, prof, baseline):
    if baseline:
        w, matcher.W_CONCERN = matcher.W_CONCERN, 0.0
        adj, matcher.SUIT_ADJ = matcher.SUIT_ADJ, {"ok": 0.0, "caution": 0.0, "avoid": 0.0}
        blocked, ProductIndex.skin_blocked = ProductIndex.skin_blocked, staticmethod(lambda p, s: False)
        try:
            return [e["product"] for e in idx.recommend(prof, top_k=K, rank_only=True)["ranked"]]
        finally:
            matcher.W_CONCERN, matcher.SUIT_ADJ, ProductIndex.skin_blocked = w, adj, staticmethod(blocked)
    return [e["product"] for e in idx.recommend(prof, top_k=K, rank_only=True)["ranked"]]


if __name__ == "__main__":
    products, src = ingest.load_products()
    idx = ProductIndex(products)
    print("source:", src, "| products:", len(products))
    tot = {"matcher": [0.0, 0], "text-only baseline": [0.0, 0]}
    for skin, concern in CASES:
        prof = {"skin_types": [skin], "concerns": [concern], "routine": [], "free_text": f"{skin} skin {concern.replace('_', ' ')}"}
        line = f"  {skin:11s} {concern:16s}"
        for name, base in (("matcher", False), ("text-only baseline", True)):
            ps = top(idx, prof, base)
            m = sum(p["scores"][concern] for p in ps) / len(ps)
            bad = sum(p["suits"].get(skin) == "avoid" for p in ps)
            tot[name][0] += m; tot[name][1] += 1
            line += f" | {name}: mean score {m:4.1f}, avoid-for-skin {bad}/{len(ps)}"
        print(line)
    for n, (s, c) in tot.items():
        print(f"{n}: mean concern score in top-{K} = {s / c:.2f}")
    print("NOTE: circular by design (see docstring). Not evidence that recommendations are good for real users.")
