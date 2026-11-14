"""Conflict-checker precision/recall on a synthetic test set of routines with PLANTED conflicts and clean routines.
Set A is hand-written (independent of conflict_rules.json). Set B is generated from the rule file and exercises
the extraction -> normalization -> checker chain with varied synonyms."""
import itertools, random, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import conflicts, extractor
from app.normalizer import get_normalizer

# (routine text, expected conflict? ) -- written by hand from dermatology common knowledge, NOT from the rule file
SET_A = [
    ("I use retinol at night and a glycolic acid toner", True),
    ("tretinoin cream plus salicylic acid cleanser", True),
    ("vitamin C serum in the morning and lactic acid", True),
    ("I layer benzoyl peroxide and vitamin c", True),
    ("adapalene and benzoyl peroxide", True),
    ("glycolic acid and salicylic acid peels", True),
    ("copper peptides with glycolic acid", True),
    ("retinol and vitamin c serum", True),
    ("niacinamide and hyaluronic acid", False),
    ("ceramides and sodium hyaluronate moisturizer", False),
    ("just a zinc oxide sunscreen and ceramide cream", False),
    ("niacinamide serum with a retinol", False),
    ("vitamin c and niacinamide", False),
    ("salicylic acid cleanser and hyaluronic acid", False),
    ("I only use water and a basic cleanser", False),
]


def run_text(t):
    prof = extractor.build_profile(t)
    return conflicts.check_routine(prof["routine"])["status"] != "none_found"


def metrics(pairs):
    tp = sum(1 for y, p in pairs if y and p); fp = sum(1 for y, p in pairs if not y and p); fn = sum(1 for y, p in pairs if y and not p)
    pr = tp / (tp + fp) if tp + fp else 1.0; rc = tp / (tp + fn) if tp + fn else 1.0
    return pr, rc, fp, fn


if __name__ == "__main__":
    n = get_normalizer(); random.seed(595)
    a = [(y, run_text(t)) for t, y in SET_A]
    pr, rc, fp, fn = metrics(a); print(f"Set A (hand-written, {len(a)} routines): precision={pr:.3f} recall={rc:.3f} (FP={fp}, FN={fn})")
    for (t, y), (_, p) in zip(SET_A, a):
        if y != p: print("   miss:", t, "expected", y, "got", p)
    # Set B: generated from rules
    b = []
    for r in conflicts.load_rules():
        c1, c2 = r["pair"]
        for _ in range(5):
            s1 = random.choice(n.categories[c1]); s2 = random.choice([s for s in n.categories[c2] if s != s1] or n.categories[c2])
            b.append((True, run_text(f"My routine: {s1} and {s2}.")))
    ruled = {frozenset(r["pair"]) for r in conflicts.load_rules()}
    cats = [c for c in n.categories if c not in ("fragrance", "alcohol_denat")]
    for c1, c2 in itertools.combinations(cats, 2):
        if frozenset((c1, c2)) not in ruled:
            b.append((False, run_text(f"My routine: {random.choice(n.categories[c1])} and {random.choice(n.categories[c2])}.")))
    pr, rc, fp, fn = metrics(b); print(f"Set B (generated from rules, {len(b)} routines): precision={pr:.3f} recall={rc:.3f} (FP={fp}, FN={fn})")
