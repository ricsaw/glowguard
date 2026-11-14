"""Recommender hit-rate using same-skin-type, high-rated reviews as WEAK ground truth (a proxy, not truth).
Compares embedding matcher vs keyword/category baseline. With the bundled demo data the reviews are synthetic,
so these numbers only validate the harness; re-run on real review data."""
import sys
from collections import defaultdict
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import ingest
from app.matcher import ProductIndex

K = 5

def positives(products, st, min_reviews=2, thresh=4.0):
    pos = set()
    for p in products:
        rs = [r["rating"] for r in p.get("reviews", []) if r.get("skin_type") == st]
        if len(rs) >= min_reviews and sum(rs) / len(rs) >= thresh:
            pos.add(p["id"])
    return pos

if __name__ == "__main__":
    products, src = ingest.load_products()
    idx = ProductIndex(products)
    print("source:", src)
    if not any(p.get("reviews") for p in products):
        print("This source has no reviews with skin types, so the weak-label evaluation cannot run.\n"
              "Use a reviews dataset (e.g. the Kaggle Sephora reviews) for this metric.")
        sys.exit(0)
    res = defaultdict(lambda: [0, 0])
    for st in ("oily", "dry", "combination", "normal", "sensitive"):
        pos = positives(products, st)
        if not pos: continue
        prof = {"skin_types": [st], "concerns": [], "budget": None, "routine": [], "free_text": f"{st} skin"}
        top = [e["product"]["id"] for e in idx.recommend(prof, top_k=K, rank_only=True)["ranked"]]
        base = [p["id"] for p in products if st in p["skin_types"] or st in p["description"].lower()][:K]
        for name, lst in (("matcher", top), ("keyword baseline", base)):
            res[name][1] += 1; res[name][0] += bool(pos & set(lst))
        print(f"  {st:12s} positives={len(pos):2d} matcher hit={bool(pos & set(top))} baseline hit={bool(pos & set(base))}")
    for name, (h, t) in res.items():
        print(f"{name}: hit@{K} = {h}/{t}")
    print("NOTE: weak labels = same-skin-type reviews rated >=4; a proxy, not ground truth. Check results per skin type, not just overall.")
