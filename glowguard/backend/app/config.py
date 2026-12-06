import os
from pathlib import Path

BASE = Path(__file__).parent
DATA = BASE / "data"

# All product data (ingredients, per-concern scores, skin-type suitability, free-of flags) comes from this CSV.
PRODUCTS_CSV = Path(os.getenv("GLOWGUARD_PRODUCTS_CSV", str(DATA / "skincare_products_dataset.csv")))

# Hugging Face (thebeautyapi/beautyproducts) is used ONLY for images and extra text fields (size, directions,
# warnings, benefits, origin), joined on product_id == HF id and verified by brand/name. It never supplies ingredients,
# scores or suitability. Extras come from data/hf_extras.json if present (build it with scripts/build_hf_extras.py),
# otherwise from a live download when GLOWGUARD_HF_ENRICH=1. If neither works the app runs without images.
HF_DATASET = os.getenv("GLOWGUARD_HF_DATASET", "thebeautyapi/beautyproducts")
HF_ENRICH = os.getenv("GLOWGUARD_HF_ENRICH", "0") == "1"
HF_IMAGE_BASE = os.getenv("GLOWGUARD_HF_IMAGE_BASE", f"https://huggingface.co/datasets/{HF_DATASET}/resolve/main/images")
HF_EXTRAS_JSON = DATA / "hf_extras.json"

# "tfidf" (offline, default) or "st" (sentence-transformers, optional install)
EMBEDDER = os.getenv("GLOWGUARD_EMBEDDER", "tfidf")
ST_MODEL = os.getenv("GLOWGUARD_ST_MODEL", "sentence-transformers/all-MiniLM-L6-v2")

# LLM is optional: used for the grounded explanation (and optionally extraction)
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
LLM_MODEL = os.getenv("GLOWGUARD_LLM_MODEL", "claude-sonnet-5-5")   # e.g. claude-haiku-5-5 for a cheaper explainer
LLM_ENABLED = os.getenv("GLOWGUARD_LLM_ENABLED", "1") == "1"          # kill switch without removing the key
LLM_TIMEOUT = float(os.getenv("GLOWGUARD_LLM_TIMEOUT", "20"))          # seconds per call
LLM_EXTRACTION = os.getenv("GLOWGUARD_LLM_EXTRACTION", "0") == "1"
LLM_MAX_TOKENS = int(os.getenv("GLOWGUARD_LLM_MAX_TOKENS", "300"))  # per-request spend cap
EXPLAIN_TOP_N = int(os.getenv("GLOWGUARD_EXPLAIN_TOP_N", "3"))      # only top N hit the LLM

RATE_LIMIT_PER_MIN = int(os.getenv("GLOWGUARD_RATE_LIMIT", "30"))
CORS_ORIGINS = os.getenv("GLOWGUARD_CORS", "http://localhost:5173").split(",")
STATIC_DIR = os.getenv("GLOWGUARD_STATIC", str(BASE.parent / "static"))

DISCLAIMER = ("GlowGuard is informational only and is not dermatological or medical advice. "
              "\"No conflicts found\" means none were found in our rule set, not that a routine is safe. "
              "Talk to a dermatologist about skin conditions.")
