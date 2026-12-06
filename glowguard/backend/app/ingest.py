"""Stage 1: ingestion.

All product data comes from the bundled CSV (data/skincare_products_dataset.csv): name, brand, type, routine step,
ingredient list, per-concern scores (0-10), per-skin-type suitability (ok/caution/avoid), key actives, flagged
ingredients and free-of flags. There is no price field anywhere in this app.

Hugging Face (thebeautyapi/beautyproducts) is optional enrichment ONLY: image URL, size, origin, directions,
warnings, benefits. A HF row is attached only if its id equals the CSV product_id AND its brand/name agree with the
CSV row; mismatches are dropped and counted, never guessed.

Normalized product schema:
  {id, name, brand, category, routine_step, description, ingredients_raw: [str], key_actives: [str],
   flagged: [str], scores: {concern: 0-10}, suits: {skin_type: ok|caution|avoid}, skin_types: [str],
   flags: {fragrance|drying_alcohol|parabens|sulfates|silicones: True|False|None}  (True = contains),
   image_url, extras: {size, origin, directions, warnings, benefits}}
"""
from __future__ import annotations
import csv
import json
import re
from pathlib import Path

from rapidfuzz import fuzz

from . import config

# user-facing concern key -> CSV score column(s); a product's score for a concern is the max over its columns
CONCERN_COLUMNS = {
    "acne": ["score_acne"],
    "large_pores": ["score_blackheads_pores"],
    "excess_oil": ["score_excess_oil"],
    "redness": ["score_redness"],
    "dryness": ["score_dryness"],
    "damaged_barrier": ["score_damaged_barrier"],
    "dullness": ["score_dullness"],
    "rough_texture": ["score_rough_texture"],
    "aging": ["score_aging"],
    "dark_spots": ["score_dark_spots"],
    "under_eye": ["score_under_eye"],
    "sun_protection": ["score_sun_protection"],
}
SKIN_TYPES = ("oily", "dry", "combination", "sensitive", "normal")
# CSV "<x>_free" column -> flag key (flag True means the product CONTAINS it)
FREE_FLAGS = {"fragrance_free": "fragrance", "alcohol_free": "drying_alcohol", "paraben_free": "parabens",
              "sulfate_free": "sulfates", "silicone_free": "silicones"}
STATS: dict = {"csv_rows": 0, "csv_loaded": 0, "csv_skipped": 0, "hf_matched": 0, "hf_rejected": 0, "hf_missing": 0,
               "hf_status": "not_requested"}


def _int(v) -> int:
    try:
        return max(0, min(10, int(float(str(v).strip()))))
    except Exception:
        return 0


def _split(v, sep=";") -> list[str]:
    return [x.strip() for x in str(v or "").split(sep) if x.strip()]


def _free(v) -> bool | None:
    """'yes' (is free of it) -> contains=False; 'no' -> contains=True; 'unknown'/blank -> None."""
    t = str(v or "").strip().lower()
    return False if t == "yes" else True if t == "no" else None


def map_csv_row(row: dict) -> dict | None:
    pid = str(row.get("product_id", "")).strip()
    name = str(row.get("product_name", "")).strip()
    ings = _split(row.get("all_ingredients"))
    if not (pid and name and ings):
        return None
    scores = {c: max(_int(row.get(col)) for col in cols) for c, cols in CONCERN_COLUMNS.items()}
    suits = {s: str(row.get(f"suits_{s}", "")).strip().lower() for s in SKIN_TYPES}
    suits = {s: v for s, v in suits.items() if v in ("ok", "caution", "avoid")}
    return {
        "id": pid, "name": name, "brand": str(row.get("brand", "")).strip(),
        "category": str(row.get("product_type", "")).strip(), "routine_step": str(row.get("routine_step", "")).strip(),
        "description": "",
        "ingredients_raw": ings,
        "key_actives": _split(row.get("key_actives")),
        "flagged": _split(row.get("flagged_ingredients")),
        "scores": scores, "suits": suits,
        "skin_types": [s for s, v in suits.items() if v == "ok"],
        "flags": {k: _free(row.get(col)) for col, k in FREE_FLAGS.items()},
        "image_url": None, "extras": {},
    }


def load_csv(path: Path | str | None = None) -> list[dict]:
    path = Path(path or config.PRODUCTS_CSV)
    out, seen = [], set()
    STATS.update(csv_rows=0, csv_loaded=0, csv_skipped=0)
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            STATS["csv_rows"] += 1
            p = map_csv_row(row)
            if not p or p["id"] in seen:
                STATS["csv_skipped"] += 1
                continue
            seen.add(p["id"]); out.append(p)
    STATS["csv_loaded"] = len(out)
    return out


# ------------------------------------------------------------------ Hugging Face enrichment (images + extras only)
def _norm(s) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(s or "").lower()).strip()


def hf_row_matches(product: dict, hf: dict) -> bool:
    """The id join is necessary but not sufficient: brand and name must also agree, so a different dataset version
    with shifted ids can never attach the wrong photo to a product."""
    if str(hf.get("id", "")).strip() != product["id"]:
        return False
    brand_ok = fuzz.ratio(_norm(hf.get("brand")), _norm(product["brand"])) >= 85
    name_ok = fuzz.token_set_ratio(_norm(hf.get("name")), _norm(product["name"])) >= 80
    return brand_ok and name_ok


def _image_url(hf: dict) -> str | None:
    img = str(hf.get("image_name") or "").strip()
    if not img:
        img = f"{hf.get('id')}.jpeg"
    elif "." not in img:
        img += ".jpeg"
    return f"{config.HF_IMAGE_BASE}/{img}"


def hf_extras_for(hf: dict) -> dict:
    keep = {}
    for k in ("size", "origin", "directions", "warnings", "benefits"):
        v = str(hf.get(k) or "").strip()
        if v and v.lower() not in ("nan", "none", "[]"):
            keep[k] = v[:600]
    return keep


def fetch_hf_rows() -> dict[str, dict]:
    """Downloads only the tabular files (never the ~1000 images) and returns {id: row}. Raises on failure."""
    from huggingface_hub import snapshot_download
    root = snapshot_download(repo_id=config.HF_DATASET, repo_type="dataset",
                             allow_patterns=["*.csv", "*.jsonl", "*.json", "README.md"])
    rows: dict[str, dict] = {}
    csv.field_size_limit(10_000_000)
    for f in sorted(Path(root).rglob("*")):
        recs = []
        try:
            if f.suffix == ".csv":
                with open(f, newline="", encoding="utf-8") as fh:
                    recs = list(csv.DictReader(fh))
            elif f.suffix == ".jsonl":
                for line in f.read_text(encoding="utf-8").splitlines():
                    try:
                        recs.append(json.loads(line))
                    except Exception:
                        pass            # the HF jsonl has malformed lines; skip them one by one
        except Exception as e:
            print(f"[glowguard] HF: skipped {f.name}: {e}")
        for r in recs:
            if isinstance(r, dict) and r.get("id") not in (None, ""):
                rows.setdefault(str(r["id"]).strip(), r)    # csv is read first and wins over jsonl
    if not rows:
        raise RuntimeError("no usable rows in the HF dataset")
    return rows


def build_extras(products: list[dict], hf_rows: dict[str, dict]) -> tuple[dict, dict]:
    """Returns ({product_id: {image_url, extras}}, stats). Only verified joins are kept."""
    out, st = {}, {"hf_matched": 0, "hf_rejected": 0, "hf_missing": 0}
    for p in products:
        hf = hf_rows.get(p["id"])
        if hf is None:
            st["hf_missing"] += 1
        elif hf_row_matches(p, hf):
            out[p["id"]] = {"image_url": _image_url(hf), "extras": hf_extras_for(hf),
                            "hf": {"brand": str(hf.get("brand", "")), "name": str(hf.get("name", ""))}}
            st["hf_matched"] += 1
        else:
            st["hf_rejected"] += 1
    return out, st


def apply_extras(products: list[dict], extras: dict) -> None:
    for p in products:
        e = extras.get(p["id"])
        if not e:
            continue
        p["image_url"] = e.get("image_url")
        p["extras"] = e.get("extras", {})
        # HF text fields feed the product description (used for search text and shown in the card)
        p["description"] = (p["extras"].get("benefits") or "")[:400]


def enrich_from_hf(products: list[dict]) -> None:
    """Bundled data/hf_extras.json first (works offline, deployable); else live download if GLOWGUARD_HF_ENRICH=1.
    Never raises: on any failure the app simply has no images."""
    try:
        if config.HF_EXTRAS_JSON.exists():
            extras = json.loads(config.HF_EXTRAS_JSON.read_text(encoding="utf-8"))
            ids = {p["id"] for p in products}
            apply_extras(products, extras)
            STATS.update(hf_matched=len(ids & set(extras)), hf_rejected=0, hf_missing=len(ids - set(extras)),
                         hf_status="bundled:hf_extras.json")
        elif config.HF_ENRICH:
            extras, st = build_extras(products, fetch_hf_rows())
            apply_extras(products, extras)
            STATS.update(st); STATS["hf_status"] = "live"
        else:
            STATS["hf_status"] = "disabled"
    except Exception as e:
        STATS["hf_status"] = f"failed: {type(e).__name__}: {str(e)[:120]}"
        print(f"[glowguard] HF enrichment unavailable ({e}); continuing without images")


def load_products() -> tuple[list[dict], str]:
    products = load_csv()
    enrich_from_hf(products)
    return products, f"csv:{config.PRODUCTS_CSV.name}"
