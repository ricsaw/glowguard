"""Run once with network access to see what thebeautyapi/beautyproducts really looks like.
    python -m scripts.inspect_hf
Prints (1) the raw file layout, (2) the structure of a few raw records, (3) the full load_dataset error if any,
and (4) how the first records map onto GlowGuard's product schema."""
import json, sys, traceback
from collections import Counter
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from huggingface_hub import snapshot_download
from app import config, ingest

root = Path(snapshot_download(repo_id=config.HF_DATASET, repo_type="dataset"))
files = sorted(p for p in root.rglob("*") if p.is_file() and not p.name.startswith("."))
print(f"{len(files)} files under {root}")
print("extensions:", dict(Counter(p.suffix for p in files)))
for p in files[:5]:
    print("  ", p.relative_to(root))

data_files = [p for p in files if p.suffix.lower() in (".json", ".jsonl", ".ndjson", ".csv", ".tsv", ".parquet")]
recs = []
for p in data_files[:25]:
    recs += ingest._records_from_file(p)
print(f"\nread {len(recs)} records from first {min(25, len(data_files))} data files")
keysets = Counter(tuple(sorted(r.keys())) for r in recs)
print("distinct key-sets across records:", len(keysets))
for ks, c in keysets.most_common(5):
    print(f"  {c}x {list(ks)}")
if recs:
    print("\nfirst record (truncated):")
    print(json.dumps({k: (str(v)[:100]) for k, v in recs[0].items()}, indent=1))
    print("\nmapped to GlowGuard schema:")
    m = ingest.map_row(0, recs[0])
    print(json.dumps({k: (str(v)[:70]) for k, v in m.items()}, indent=1) if m else "UNMAPPED -> update CANDIDATES in app/ingest.py")

print("\n--- load_dataset ---")
try:
    from datasets import load_dataset
    print(load_dataset(config.HF_DATASET))
except Exception:
    traceback.print_exc()
