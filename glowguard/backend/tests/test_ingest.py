import csv, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import ingest
from app.matcher import ProductIndex

ROW = {"id": "31", "brand": "The Ordinary", "name": "Niacinamide 10% + Zinc 1%", "category": "skincare", "subcategory": "Serum",
       "ingredients_raw": "Aqua (Water), Niacinamide 10.0%, Pentylene Glycol, Zinc Pca 1.0%",
       "ingredients_simple": "Aqua (Water)|Niacinamide 10.0%|Pentylene Glycol|Zinc Pca 1.0%",
       "ingredients": json.dumps([{"position": 0, "label_name": "Aqua (Water)", "name": "Water"}, {"position": 1, "label_name": "Niacinamide 10.0%", "name": "Niacinamide"}]),
       "contains_fragrance": "false", "contains_drying_alcohol": "false", "benefits": "", "directions": "", "warnings": ""}


def test_map_row_matches_real_schema():
    p = ingest.map_row(0, dict(ROW))
    assert p["ingredients_raw"] == ["Aqua (Water)", "Niacinamide 10.0%", "Pentylene Glycol", "Zinc Pca 1.0%"]
    assert p["category"] == "Serum" and p["flags"]["fragrance"] is False and p["price"] is None


def test_json_ingredients_fallback():
    r = dict(ROW); r.pop("ingredients_simple"); r.pop("ingredients_raw")
    assert ingest.map_row(0, r)["ingredients_raw"] == ["Aqua (Water)", "Niacinamide 10.0%"]


def test_raw_dir_reads_csv_skips_broken_jsonl_and_filters_skincare(tmp_path):
    rows = [ROW, {**ROW, "id": "2", "name": "Lip Tint", "category": "makeup", "subcategory": "Lip"},
            {**ROW, "id": "3", "name": "Retinol Serum", "ingredients_simple": "Aqua|Retinol 0.5%|Squalane"}]
    with open(tmp_path / "beauty_data.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(ROW)); w.writeheader(); w.writerows(rows)
    (tmp_path / "beauty_data.jsonl").write_text('{"name": "broken", "ingredients_raw": "Aq\n' + json.dumps(ROW) + "\n")
    out = ingest.load_raw_dir(tmp_path)
    assert {p["name"] for p in out} == {"Niacinamide 10% + Zinc 1%", "Retinol Serum"}
    idx = ProductIndex(out)
    prof = {"skin_types": ["sensitive"], "concerns": ["acne"], "budget": 20, "routine": [], "free_text": ""}
    assert idx.recommend(prof)["ranked"]  # budget ignored because the catalog has no prices
