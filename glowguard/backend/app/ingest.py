"""Stage 1: ingestion. Loads products from the bundled demo set or from Hugging Face and
normalizes them to one schema:
  {id, name, brand, price, category, description, ingredients_raw: [str], skin_types: [str],
   rating, reviews: [{skin_type, rating, text}]}
The Hugging Face column names are mapped defensively (the real schema must be confirmed on first run:
python -m scripts.inspect_hf)."""
from __future__ import annotations
import json
from typing import Any

from . import config
from .normalizer import split_inci

CANDIDATES = {
    "name": ["name", "product_name", "title", "product"],
    "brand": ["brand", "brand_name", "manufacturer"],
    "price": ["price", "price_usd", "retail_price", "cost"],
    "category": ["subcategory", "category", "primary_category", "product_type", "type"],
    "description": ["description", "highlights", "about", "details", "product_description", "summary", "benefits"],
    "ingredients": ["ingredients", "ingredient_list", "inci", "ingredients_list", "full_ingredients"],
    "rating": ["rating", "average_rating", "avg_rating", "stars"],
    "skin_types": ["skin_type", "skin_types", "suitable_for"],
}


def _pick(row: dict, keys: list[str]):
    lower = {k.lower(): k for k in row}
    for k in keys:
        if k in lower and row[lower[k]] not in (None, "", []):
            return row[lower[k]]
    return None


def _to_float(v) -> float | None:
    if v is None:
        return None
    try:
        return float(str(v).replace("$", "").replace(",", "").strip().split()[0])
    except Exception:
        return None


def _bool(v) -> bool | None:
    if isinstance(v, bool):
        return v
    t = str(v).strip().lower()
    return True if t in ("true", "1", "yes") else False if t in ("false", "0", "no") else None


def _ingredients_from_row(row: dict) -> list[str]:
    """thebeautyapi/beautyproducts has several ingredient columns. Prefer the clean ones:
    ingredients_simple ("A|B|C"), then ingredients_raw (INCI string), then the JSON list in `ingredients`."""
    lower = {k.lower(): k for k in row}
    v = row.get(lower.get("ingredients_simple", ""), None)
    if v and "|" in str(v):
        return [x.strip() for x in str(v).split("|") if x.strip()]
    for key in ("ingredients_raw", "ingredient_list", "inci", "ingredients_list", "full_ingredients"):
        if lower.get(key) and row[lower[key]] not in (None, ""):
            return _ingredients(row[lower[key]])
    v = row.get(lower.get("ingredients", ""), None)
    if isinstance(v, str) and v.strip().startswith("["):
        try:
            names = [(d.get("label_name") or d.get("name") or "").strip() for d in json.loads(v) if isinstance(d, dict)]
            return [n for n in names if n]
        except Exception:
            pass
    return _ingredients(v)


def _ingredients(v: Any) -> list[str]:
    if v is None:
        return []
    if isinstance(v, (list, tuple)):
        return [str(x).strip() for x in v if str(x).strip()]
    return split_inci(str(v))


def _skin_types(v: Any) -> list[str]:
    if v is None:
        return []
    items = v if isinstance(v, (list, tuple)) else str(v).replace("/", ",").replace(";", ",").split(",")
    known = {"oily", "dry", "combination", "normal", "sensitive"}
    return [s.strip().lower() for s in items if s.strip().lower() in known]


def _flatten(row: dict) -> dict:
    """Hoist one level of nested dicts (e.g. {"product": {"name": ...}}) without overwriting top-level keys."""
    flat = dict(row)
    for k, v in row.items():
        if isinstance(v, dict):
            for kk, vv in v.items():
                flat.setdefault(kk, vv)
    return flat


def map_row(i: int, row: dict) -> dict | None:
    row = _flatten(row)
    name = _pick(row, CANDIDATES["name"])
    ing = _ingredients_from_row(row)
    if not name or not ing:
        return None
    sub = _pick(row, ["subcategory"]) or ""
    top = str(_pick(row, ["category"]) or "").strip()
    desc = _pick(row, CANDIDATES["description"]) or _pick(row, ["directions", "warnings"]) or ""
    flags = {k: _bool(row.get(f"contains_{k}")) for k in ("fragrance", "drying_alcohol", "parabens", "sulfates", "silicones")}
    return {
        "id": str(row.get("id", i)),
        "name": str(name).strip(),
        "brand": str(_pick(row, CANDIDATES["brand"]) or "").strip(),
        "price": _to_float(_pick(row, CANDIDATES["price"])),
        "category": str(sub or top).strip(),
        "top_category": top.lower(),
        "description": str(desc).strip()[:600],
        "flags": flags,
        "ingredients_raw": ing,
        "skin_types": _skin_types(_pick(row, CANDIDATES["skin_types"])),
        "rating": _to_float(_pick(row, CANDIDATES["rating"])),
        "reviews": row.get("reviews") or [],
    }


def load_demo() -> list[dict]:
    return json.loads(open(config.DATA / "demo_products.json", encoding="utf-8").read())


def _records_from_file(path) -> list[dict]:
    import csv
    csv.field_size_limit(10_000_000)
    suf = path.suffix.lower()
    try:
        if suf == ".json":
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                for key in ("products", "data", "items", "records", "results"):
                    if isinstance(data.get(key), list):
                        return [r for r in data[key] if isinstance(r, dict)]
                return [data]
            return [r for r in data if isinstance(r, dict)]
        if suf in (".jsonl", ".ndjson"):
            rows, bad = [], 0
            for l in path.read_text(encoding="utf-8").splitlines():
                if not l.strip():
                    continue
                try:
                    rows.append(json.loads(l))
                except Exception:
                    bad += 1
            if bad:
                print(f"[glowguard] {path.name}: skipped {bad} malformed lines")
            return rows
        if suf in (".csv", ".tsv"):
            with open(path, newline="", encoding="utf-8") as f:
                return list(csv.DictReader(f, delimiter="\t" if suf == ".tsv" else ","))
        if suf == ".parquet":
            import pandas as pd
            return pd.read_parquet(path).to_dict("records")
    except Exception as e:
        print(f"[glowguard] skipped unreadable file {path.name}: {e}")
    return []


def load_raw_dir(root) -> list[dict]:
    """Read every json/jsonl/csv/parquet file under root and map rows. Used when load_dataset cannot build a table
    (typically records whose fields differ between files)."""
    from pathlib import Path
    out, seen = [], set()
    order = {".csv": 0, ".tsv": 0, ".parquet": 0, ".json": 1, ".jsonl": 2, ".ndjson": 2}
    files = sorted((p for p in Path(root).rglob("*") if p.is_file() and p.suffix.lower() in order),
                   key=lambda p: (order[p.suffix.lower()], str(p)))
    print(f"[glowguard] raw fallback: {len(files)} data files under {root}")
    n = 0
    for f in files:
        for row in _records_from_file(f):
            p = map_row(n, row); n += 1
            if p and (p["name"], p["brand"]) not in seen:
                seen.add((p["name"], p["brand"])); out.append(p)
    # keep only skincare if the dataset mixes categories (makeup, haircare, ...)
    if any(p.get("top_category") == "skincare" for p in out):
        out = [p for p in out if p.get("top_category") == "skincare"]
    print(f"[glowguard] raw loader mapped {len(out)} skincare products from {n} records")
    return out


def load_hf() -> list[dict]:
    """Preferred path: download only the tabular files (skips the ~1000 product images) and read them directly.
    Fallback: datasets.load_dataset (needs Pillow because the dataset has an image column)."""
    try:
        from huggingface_hub import snapshot_download
        root = snapshot_download(repo_id=config.HF_DATASET, repo_type="dataset",
                                 allow_patterns=["*.csv", "*.tsv", "*.parquet", "*.json", "*.jsonl", "README.md"])
        out = load_raw_dir(root)
        if out:
            return out
        print("[glowguard] raw loader found no usable records; trying datasets.load_dataset")
    except Exception as e:
        print(f"[glowguard] raw loader failed ({e}); trying datasets.load_dataset")
    from datasets import load_dataset
    dd = load_dataset(config.HF_DATASET)
    splits = list(dd.keys()) if hasattr(dd, "keys") else [None]
    out, seen = [], set()
    for sp in splits:
        for i, row in enumerate(dd[sp] if sp else dd):
            p = map_row(i, dict(row))
            if p and (p["name"], p["brand"]) not in seen:
                seen.add((p["name"], p["brand"])); out.append(p)
    if not out:
        raise RuntimeError(f"No usable rows from {config.HF_DATASET}")
    return out


def load_products() -> tuple[list[dict], str]:
    if config.SOURCE == "hf":
        try:
            return load_hf(), f"huggingface:{config.HF_DATASET}"
        except Exception as e:
            print(f"[glowguard] HF load failed ({e}); falling back to bundled demo data")
    return load_demo(), "demo (synthetic)"
