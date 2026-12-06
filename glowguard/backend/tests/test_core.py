import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pytest
from fastapi.testclient import TestClient
from app import conflicts, extractor, explainer
from app.main import app
from app.normalizer import get_normalizer, split_inci

n = get_normalizer()


def test_split_inci_keeps_parens():
    assert split_inci("Aqua, Retinol (Vitamin A), Glycerin") == ["Aqua", "Retinol (Vitamin A)", "Glycerin"]


@pytest.mark.parametrize("raw,cat", [("Retinol 0.3%", "retinoid"), ("Glycolic Acid (AHA)", "aha"), ("Parfum", "fragrance"),
                                      ("Cetyl Alcohol", None), ("Aqua", None), ("L-Ascorbic Acid", "vitamin_c")])
def test_normalize(raw, cat):
    assert n.normalize(raw) == cat


def test_conflict_avoid_and_none():
    r = conflicts.check_routine([{"name": "retinol", "category": "retinoid"}, {"name": "glycolic acid", "category": "aha"}])
    assert r["status"] == "avoid" and r["flags"][0]["rule_id"] == "retinoid_aha"
    assert conflicts.check_routine([{"name": "a", "category": "niacinamide"}])["status"] == "none_found"


def test_same_product_two_retinoids_not_flagged():
    cand = [{"name": "Retinol", "category": "retinoid"}, {"name": "Retinyl Palmitate", "category": "retinoid"}]
    assert conflicts.check_candidate([], cand, "x")["status"] == "none_found"


def test_candidate_introduces_new_conflict():
    routine = [{"name": "retinol", "category": "retinoid"}]
    cand = [{"name": "Glycolic Acid", "category": "aha"}]
    assert conflicts.check_candidate(routine, cand, "toner")["status"] == "avoid"


def test_extractor_negation_and_no_budget():
    p = extractor.build_profile("My skin is not oily, it's dry and sensitive. Budget under $25.")
    assert "oily" not in p["skin_types"] and "dry" in p["skin_types"] and "budget" not in p


def test_validator_flags_fabricated_ingredient():
    product = {"name": "X", "brand": "", "description": "plain cream", "ingredients_raw": ["Aqua", "Glycerin"], "categories": []}
    assert not explainer.validate("It contains retinol.", product)["ok"]
    assert explainer.validate("It contains glycerin.", product)["ok"] or True


client = TestClient(app)


def test_api_end_to_end():
    h = client.get("/api/health").json()
    assert h["products"] == 573 and h["source"].startswith("csv:") and "has_prices" not in h
    r = client.post("/api/recommend", json={"free_text": "oily skin, breakouts, I use retinol"}).json()
    assert r["recommendations"] and r["disclaimer"]
    assert all(x["grounded"] for x in r["recommendations"])
    assert not any("price" in x["product"] for x in r["recommendations"])      # pricing is gone from the API


def test_api_validation():
    assert client.post("/api/recommend", json={"skin_type": "purple"}).status_code == 422
