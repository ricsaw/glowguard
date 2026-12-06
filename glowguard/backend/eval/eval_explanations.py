"""Faithfulness check: every ingredient mentioned in generated explanations must exist in the product record."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import extractor, ingest
from app.matcher import ProductIndex
from app import explainer

PROFILES = [
    "oily skin, breakouts and blackheads", "dry sensitive skin with redness", "combination skin, dark spots and dullness, I use retinol",
    "normal skin, fine lines, dark circles", "sensitive skin, I use glycolic acid and vitamin c",
]
if __name__ == "__main__":
    idx = ProductIndex(ingest.load_products()[0]); total = ok = 0
    for t in PROFILES:
        prof = extractor.build_profile(t)
        for e in idx.recommend(prof, top_k=5)["ranked"]:
            ex = explainer.explain(e["product"], prof, e["conflicts"], use_llm=True)
            total += 1; ok += ex["grounded"]
            if not ex["grounded"]: print("UNGROUNDED:", ex["explanation"], ex["validation"])
    print(f"grounded explanations: {ok}/{total}")
    fake = dict(idx.products[0]); bad = "Contains retinol and salicylic acid."
    print("validator catches fabricated ingredient:", not explainer.validate(bad, fake)["ok"])
