"""One-time: join the Hugging Face dataset to the bundled CSV and save data/hf_extras.json (image URLs + extra
text fields for verified matches only). Commit the JSON and the app needs no network or HF token at runtime.

  cd backend && python -m scripts.build_hf_extras        (needs: pip install huggingface_hub; set HF_TOKEN if rate limited)
"""
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import config, ingest

if __name__ == "__main__":
    products = ingest.load_csv()
    extras, st = ingest.build_extras(products, ingest.fetch_hf_rows())
    config.HF_EXTRAS_JSON.write_text(json.dumps(extras, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"CSV products: {len(products)} | verified HF matches: {st['hf_matched']} | "
          f"id found but brand/name disagreed (dropped): {st['hf_rejected']} | no HF row: {st['hf_missing']}")
    rej = [p for p in products if p["id"] not in extras]
    print("sample of unmatched:", [(p["id"], p["brand"], p["name"]) for p in rej[:5]])
    print("wrote", config.HF_EXTRAS_JSON)
