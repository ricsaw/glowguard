"""Precision/recall/F1 of the ingredient normalizer vs. the fuzzy baseline on the gold set.
Gold set: app/data/gold_ingredients.csv (starter set; the project plan calls for ~200 hand-labeled strings)."""
import csv, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import config
from app.normalizer import get_normalizer


def score(rows, method, n):
    tp = fp = fn = 0; errors = []
    for r in rows:
        gold = None if r["category"] == "none" else r["category"]
        pred = n.normalize(r["raw"], method)
        if pred == gold:
            tp += gold is not None
        else:
            if pred is not None: fp += 1
            if gold is not None: fn += 1
            errors.append((r["raw"], gold, pred))
    p = tp / (tp + fp) if tp + fp else 0.0; rc = tp / (tp + fn) if tp + fn else 0.0
    return p, rc, (2 * p * rc / (p + rc) if p + rc else 0.0), errors


if __name__ == "__main__":
    rows = list(csv.DictReader(open(config.DATA / "gold_ingredients.csv")))
    n = get_normalizer()
    print(f"gold strings: {len(rows)}")
    for m in ("fuzzy", "lookup", "full"):
        p, r, f, errs = score(rows, m, n)
        print(f"{m:7s} precision={p:.3f} recall={r:.3f} F1={f:.3f}")
        if m == "full":
            print("\nFailure analysis (full pipeline): raw | gold | predicted")
            for e in errs: print("  ", e)
