"""Run once with network access: shows the HF dataset's columns and how its rows join to the bundled CSV.
    cd backend && python -m scripts.inspect_hf
Use it if build_hf_extras reports few matches: it prints sample CSV vs HF brand/name pairs for the same id."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import ingest

if __name__ == "__main__":
    hf = ingest.fetch_hf_rows()
    prods = ingest.load_csv()
    print(f"HF rows: {len(hf)} | columns: {sorted(next(iter(hf.values())).keys())}")
    shown = 0
    for p in prods:
        h = hf.get(p["id"])
        if h is None:
            continue
        ok = ingest.hf_row_matches(p, h)
        if not ok or shown < 5:
            print(("MATCH   " if ok else "REJECTED"), f"id={p['id']}  CSV: {p['brand']} | {p['name']}   HF: {h.get('brand')} | {h.get('name')}")
            shown += 1
        if shown >= 15:
            break
