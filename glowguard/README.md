# GlowGuard

Skincare product matching with an **ingredient-conflict safety layer** (CPE 595 · Build with AI).

Users describe their skin, budget, and current routine. GlowGuard normalizes ingredient lists into active-ingredient
categories, checks the routine (and every candidate product) against a **curated, auditable rule set**, ranks products by
embedding similarity, and explains each pick using **only the product's real data**. The AI never decides what a conflict is.

```
React UI ─► FastAPI ─► extractor ─► conflict checker (rules JSON) ─► matcher (embeddings) ─► explainer (+validator)
                          ▲                    ▲                          ▲
                     normalizer ◄── ingest (Hugging Face / demo)      product index
```

| Stage | File | Baseline vs. improved |
|---|---|---|
| 1 Ingestion | `backend/app/ingest.py` | demo set or `thebeautyapi/beautyproducts` |
| 2 Ingredient normalization | `normalizer.py` | fuzzy match → lookup table + embedding fallback |
| 3 Attribute extraction | `extractor.py` | regex/keyword → optional LLM (`GLOWGUARD_LLM_EXTRACTION=1`) |
| 4 Conflict checking | `conflicts.py` + `data/conflict_rules.json` | rules only, no ML |
| 5 Matching + explanation | `matcher.py`, `explainer.py` | TF-IDF (or sentence-transformers + FAISS); LLM or template, validated |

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

## Configuration (env vars)

| Variable | Default | Meaning |
|---|---|---|
| `GLOWGUARD_SOURCE` | `demo` | `hf` loads `thebeautyapi/beautyproducts` (needs `pip install datasets` + network) |
| `GLOWGUARD_EMBEDDER` | `tfidf` | `st` = sentence-transformers (+FAISS if installed) |
| `ANTHROPIC_API_KEY` | – | enables LLM explanations; output is validated, falls back to a template |
| `GLOWGUARD_LLM_MAX_TOKENS` / `GLOWGUARD_EXPLAIN_TOP_N` | 350 / 3 | per-request LLM spend cap |
| `GLOWGUARD_RATE_LIMIT` | 30 | POSTs per IP per minute |

## Evaluation and tests
```bash
cd backend
python -m pytest -q tests
python eval/eval_normalizer.py     # P/R/F1 vs fuzzy baseline + failure analysis
python eval/eval_conflicts.py      # P/R on planted-conflict routines
python eval/eval_matcher.py        # hit@5 vs keyword baseline (weak labels from reviews)
python eval/eval_explanations.py   # faithfulness: ingredient claims traceable to the product record
```

## Things you must do before presenting this as real

1. **Real dataset.** `GLOWGUARD_SOURCE=hf` reads `beauty_data.csv` from `thebeautyapi/beautyproducts` directly (no images, no Pillow).
   Mapping was written from the real schema (`ingredients_simple`, `ingredients_raw`, `subcategory`, `contains_*` flags). **That dataset has
   no prices, no reviews and no skin-type labels**, so: the budget filter is disabled, matching rests on ingredient/text similarity plus
   small nudges from the dataset's fragrance / drying-alcohol flags, and the weak-label matcher eval needs a reviews dataset
   (e.g. Kaggle Sephora). `python -m scripts.inspect_hf` prints the layout. The bundled `demo_products.json` is **synthetic**.
2. **Verify the conflict rules.** Every rule in `conflict_rules.json` has `"verified": false` and empty `sources`. They reflect
   commonly-cited guidance and are deliberately conservative, but the project plan requires a citation pass (ideally dermatologist
   review) before trusting them. The UI labels unverified rules.
3. **Expand the gold sets.** `data/gold_ingredients.csv` has 87 starter rows, authored alongside the lookup table, so lookup scores
   are optimistic. The plan calls for ~200 independently labeled strings and ~100 labeled free-text descriptions.
4. **Review data.** The matcher's weak-label eval needs real reviews with self-reported skin type; the dataset may not include them
   (the Kaggle Sephora reviews dataset does). With demo data the eval only checks the harness.
5. **Fairness.** Report reviewer skin-type/tone composition and per-skin-type results, as the project description requires.

Not a substitute for a dermatologist; the UI says so.
