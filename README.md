# GlowGuard

Skincare product matching with an **ingredient-conflict safety layer** (CPE 595 · Build with AI).

Users describe their skin, concerns and current routine. GlowGuard normalizes ingredient lists into active-ingredient
categories, checks the routine (and every candidate product) against a **curated, auditable rule set**, ranks products using the dataset's per-concern scores and skin-type suitability plus text similarity, and explains each pick using **only the product's real data**. The AI never decides what a conflict is.

```
React UI ─► FastAPI ─► extractor ─► conflict checker (rules JSON) ─► matcher (embeddings) ─► explainer (+validator)
                          ▲                    ▲                          ▲
                     normalizer ◄── ingest (CSV + HF images)         product index
```

| Stage | File | Baseline vs. improved |
|---|---|---|
| 1 Ingestion | `backend/app/ingest.py` | bundled CSV (all product data); Hugging Face only for images and extra fields |
| 2 Ingredient normalization | `normalizer.py` | fuzzy match → lookup table + embedding fallback |
| 3 Attribute extraction | `extractor.py` | regex/keyword → optional LLM (`GLOWGUARD_LLM_EXTRACTION=1`) |
| 4 Conflict checking | `conflicts.py` + `data/conflict_rules.json` | rules only, no ML |
| 5 Matching + explanation | `matcher.py`, `explainer.py`, `llm.py` | scores + suitability + TF-IDF (or sentence-transformers + FAISS); Claude or template, validated |

## Run it

**Docker (single container, API + built UI):**
```bash
docker compose up --build        # http://localhost:8000
```

**Local dev:**
```bash
cd backend && pip install -r requirements-dev.txt && uvicorn app.main:app --reload     # :8000
cd frontend && npm install && npm run dev                                             # :5173 (proxies /api)
```

## Data

- **All product data** (573 products: ingredients, 12 per-concern scores 0-10, ok/caution/avoid suitability per skin type, key actives,
  flagged ingredients, free-of flags) is read from `backend/app/data/skincare_products_dataset.csv`. There is **no price** anywhere.
- **Hugging Face `thebeautyapi/beautyproducts`** supplies only the product photo URL and extra text (size, origin, directions,
  warnings, benefits). A HF row is attached only if its `id` equals the CSV `product_id` **and** brand/name agree (fuzzy); mismatches are
  dropped and counted in `/api/health` -> `data_stats`. HF never changes ingredients, scores or suitability. Without HF the app works the
  same, with placeholder tiles instead of photos.
- To avoid a runtime download (and for deployment), build the extras once and commit the result:
  `cd backend && pip install huggingface_hub && python -m scripts.build_hf_extras` writes `app/data/hf_extras.json` and prints how many
  products matched. If that file exists it is used and HF is never contacted.

## Configuration (env vars)

| Variable | Default | Meaning |
|---|---|---|
| `GLOWGUARD_PRODUCTS_CSV` | bundled CSV | path to a different product CSV with the same columns |
| `GLOWGUARD_HF_ENRICH` | `0` | `1` = fetch HF image URLs/extras into the API (the UI currently shows no photos; only ~12 of 573 products exist in the HF sample). Ignored if `data/hf_extras.json` exists |
| `HF_TOKEN` | - | optional, avoids HF rate limits. Keep it in `.env`, never in a committed file |
| `GLOWGUARD_EMBEDDER` | `tfidf` | `st` = sentence-transformers (+FAISS if installed) |
| `ANTHROPIC_API_KEY` | - | enables Claude-written explanations; output is validated, falls back to a template |
| `GLOWGUARD_LLM_MODEL` | `claude-sonnet-5-5` | e.g. `claude-haiku-5-5` for cheaper explanations |
| `GLOWGUARD_LLM_ENABLED` | `1` | `0` = kill switch without removing the key |
| `GLOWGUARD_LLM_TIMEOUT` / `GLOWGUARD_LLM_MAX_TOKENS` / `GLOWGUARD_EXPLAIN_TOP_N` | 20 / 300 / 3 | per-call timeout, spend cap, how many top results call Claude |
| `GLOWGUARD_LLM_EXTRACTION` | `0` | `1` = also use Claude to extract skin type / concerns from free text |
| `GLOWGUARD_RATE_LIMIT` | 30 | POSTs per IP per minute |

## Claude explainer

Claude writes only the short "why this product" sentence, for the top N results, in parallel. It sees the product's real fields, the dataset's
scores and suitability for the user's concerns / skin types, and the *recognised categories* of the user's routine (never their free text).
It is never shown conflict flags. Guardrails, in order: valid JSON of sane length; no medical / efficacy / safety claims (regex); every
ingredient named must be in the product record; every number must be a real dataset score or appear in the record. Any failure, timeout or
error falls back to a deterministic template and the card says why. The conflict warning text always comes verbatim from `conflict_rules.json`.

Check it works: `curl -X POST http://localhost:8000/api/llm/check` (PowerShell: `curl.exe -X POST ...`) and `/api/health` (`llm`, `llm_stats`).

## Evaluation and tests
```bash
cd backend
python -m pytest -q tests
python -m eval.eval_normalizer     # P/R/F1 vs fuzzy baseline + failure analysis
python -m eval.eval_conflicts      # P/R on planted-conflict routines
python -m eval.eval_matcher        # ranker vs text-only baseline on the CSV scores (circular; see docstring)
python -m eval.eval_explanations   # faithfulness: ingredient claims traceable to the product record
```

## Things you must do before presenting this as real

1. **Where the CSV scores come from.** The per-concern scores and suitability labels are the dataset's own heuristics. Confirm how they were
   produced before presenting them as more than that; the UI and explanations call them "dataset" ratings. The matcher uses them, so the
   matcher eval is circular. The dataset also has `suits_rosacea/eczema/psoriasis` columns that the app does not use yet.
2. **Verify the conflict rules.** Every rule in `conflict_rules.json` has `"verified": false` and empty `sources`. They reflect
   commonly-cited guidance and are deliberately conservative, but the project plan requires a citation pass (ideally dermatologist
   review) before trusting them. The UI labels unverified rules.
3. **Expand the gold sets.** `data/gold_ingredients.csv` has 87 starter rows, authored alongside the lookup table, so lookup scores
   are optimistic. The plan calls for ~200 independently labeled strings and ~100 labeled free-text descriptions.
4. **Outcome data.** There are no reviews or user outcomes, so there is still no independent measure of recommendation quality.
5. **Fairness.** Report per-skin-type results, as the project description requires.

Not a substitute for a dermatologist; the UI says so.
