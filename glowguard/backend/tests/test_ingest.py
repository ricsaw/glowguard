import csv, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pytest
from app import config, ingest
from app.matcher import ProductIndex

HEAD = ["product_id", "brand", "product_name", "product_type", "routine_step", "score_acne", "score_blackheads_pores",
        "score_excess_oil", "score_redness", "score_dryness", "score_damaged_barrier", "score_dullness", "score_rough_texture",
        "score_aging", "score_dark_spots", "score_under_eye", "score_sun_protection", "suits_oily", "suits_dry",
        "suits_combination", "suits_sensitive", "suits_normal", "suits_rosacea", "suits_eczema", "suits_psoriasis",
        "key_actives", "flagged_ingredients", "fragrance_free", "alcohol_free", "paraben_free", "sulfate_free",
        "silicone_free", "all_ingredients"]


def row(**kw):
    base = dict(product_id="31", brand="The Ordinary", product_name="Niacinamide 10% + Zinc 1%", product_type="serum",
                routine_step="treatment", score_acne="7", score_blackheads_pores="7", score_excess_oil="6", score_redness="7",
                score_dryness="0", score_damaged_barrier="6", score_dullness="0", score_rough_texture="0", score_aging="4",
                score_dark_spots="6", score_under_eye="0", score_sun_protection="0", suits_oily="ok", suits_dry="ok",
                suits_combination="ok", suits_sensitive="ok", suits_normal="ok", suits_rosacea="ok", suits_eczema="ok",
                suits_psoriasis="ok", key_actives="Niacinamide (added); Zinc PCA", flagged_ingredients="", fragrance_free="yes",
                alcohol_free="yes", paraben_free="yes", sulfate_free="no", silicone_free="unknown",
                all_ingredients="Aqua (Water); Niacinamide 10.0%; Pentylene Glycol; Zinc Pca 1.0%")
    base.update(kw)
    return base


def write_csv(path, rows, bom=False):
    with open(path, "w", newline="", encoding="utf-8-sig" if bom else "utf-8") as f:
        w = csv.DictWriter(f, fieldnames=HEAD); w.writeheader(); w.writerows(rows)


def test_map_csv_row():
    p = ingest.map_csv_row(row())
    assert p["ingredients_raw"] == ["Aqua (Water)", "Niacinamide 10.0%", "Pentylene Glycol", "Zinc Pca 1.0%"]
    assert p["key_actives"] == ["Niacinamide (added)", "Zinc PCA"] and p["scores"]["acne"] == 7
    assert p["flags"] == {"fragrance": False, "drying_alcohol": False, "parabens": False, "sulfates": True, "silicones": None}
    assert "price" not in p and p["image_url"] is None


def test_load_csv_handles_bom_duplicates_and_bad_rows(tmp_path):
    write_csv(tmp_path / "p.csv", [row(), row(), row(product_id="2", all_ingredients=""), row(product_id="3", product_name="")], bom=True)
    out = ingest.load_csv(tmp_path / "p.csv")
    assert [p["id"] for p in out] == ["31"] and ingest.STATS["csv_skipped"] == 3


def test_bundled_csv_loads_with_no_prices():
    out = ingest.load_csv()
    assert len(out) == 573 and all("price" not in p for p in out)
    assert all(set(p["scores"]) == set(ingest.CONCERN_COLUMNS) for p in out)
    assert all(0 <= v <= 10 for p in out for v in p["scores"].values())


HF = {"id": "31", "brand": "THE ORDINARY", "name": "Niacinamide 10% + Zinc 1% Serum", "image_name": "31.jpeg",
      "size": "30ml", "benefits": "Reduces the look of blemishes", "directions": "Apply AM/PM", "warnings": "", "origin": "Canada"}


def test_hf_join_attaches_image_and_extras_only_when_verified():
    prods = [ingest.map_csv_row(row()), ingest.map_csv_row(row(product_id="32", product_name="Retinol Serum", brand="Acme",
                                                              all_ingredients="Aqua; Retinol"))]
    hf = {"31": HF,
          "32": {**HF, "id": "32"}}      # same id but a different product: must be rejected
    extras, st = ingest.build_extras(prods, hf)
    assert st == {"hf_matched": 1, "hf_rejected": 1, "hf_missing": 0} and list(extras) == ["31"]
    ingest.apply_extras(prods, extras)
    assert prods[0]["image_url"].endswith("/images/31.jpeg") and prods[0]["extras"]["size"] == "30ml"
    assert prods[0]["description"] == "Reduces the look of blemishes" and prods[1]["image_url"] is None
    # HF never touches product data
    assert prods[0]["ingredients_raw"][1] == "Niacinamide 10.0%" and prods[0]["scores"]["acne"] == 7


def test_missing_hf_row_is_counted_not_guessed():
    _, st = ingest.build_extras([ingest.map_csv_row(row())], {})
    assert st["hf_missing"] == 1


def test_enrichment_failure_is_silent(monkeypatch):
    monkeypatch.setattr(config, "HF_EXTRAS_JSON", Path("/nonexistent/x.json"))
    monkeypatch.setattr(config, "HF_ENRICH", True)
    monkeypatch.setattr(ingest, "fetch_hf_rows", lambda: (_ for _ in ()).throw(RuntimeError("offline")))
    prods = [ingest.map_csv_row(row())]
    ingest.enrich_from_hf(prods)
    assert prods[0]["image_url"] is None and ingest.STATS["hf_status"].startswith("failed")


def test_bundled_extras_json_is_used_offline(tmp_path, monkeypatch):
    f = tmp_path / "e.json"
    f.write_text(json.dumps({"31": {"image_url": "https://x/31.jpeg", "extras": {"size": "30ml"}}}))
    monkeypatch.setattr(config, "HF_EXTRAS_JSON", f)
    prods = [ingest.map_csv_row(row())]
    ingest.enrich_from_hf(prods)
    assert prods[0]["image_url"] == "https://x/31.jpeg" and ingest.STATS["hf_status"].startswith("bundled")


def _idx(rows):
    return ProductIndex([ingest.map_csv_row(r) for r in rows])


def test_matcher_uses_concern_scores_and_suitability():
    hi = row(product_id="1", product_name="High Acne", score_acne="9")
    lo = row(product_id="2", product_name="Low Acne", score_acne="1")
    avoid = row(product_id="3", product_name="Avoid Sensitive", score_acne="10", suits_sensitive="avoid")
    caution = row(product_id="4", product_name="Caution Sensitive", score_acne="9", suits_sensitive="caution")
    idx = _idx([hi, lo, avoid, caution])
    prof = {"skin_types": ["sensitive"], "concerns": ["acne"], "routine": [], "free_text": ""}
    ids = [e["product"]["id"] for e in idx.recommend(prof, top_k=4)["ranked"]]
    assert "3" not in ids                       # 'avoid' for the only selected skin type is a hard filter
    assert ids.index("1") < ids.index("4") < ids.index("2")   # suitable > caution (same score) ; a 9 beats a 1
    two = {"skin_types": ["sensitive", "oily"], "concerns": ["acne"], "routine": [], "free_text": ""}
    assert "3" in [e["product"]["id"] for e in idx.recommend(two, top_k=4)["ranked"]]  # avoid for one of two types: penalised, not dropped
