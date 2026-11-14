import os
from pathlib import Path

BASE = Path(__file__).parent
DATA = BASE / "data"

# "demo" = bundled synthetic products; "hf" = thebeautyapi/beautyproducts via Hugging Face
SOURCE = os.getenv("GLOWGUARD_SOURCE", "demo")
HF_DATASET = os.getenv("GLOWGUARD_HF_DATASET", "thebeautyapi/beautyproducts")
HF_SPLIT = os.getenv("GLOWGUARD_HF_SPLIT", "train")

# "tfidf" (offline, default) or "st" (sentence-transformers, optional install)
EMBEDDER = os.getenv("GLOWGUARD_EMBEDDER", "tfidf")
ST_MODEL = os.getenv("GLOWGUARD_ST_MODEL", "sentence-transformers/all-MiniLM-L6-v2")

# LLM is optional: used for the grounded explanation (and optionally extraction)
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
LLM_MODEL = os.getenv("GLOWGUARD_LLM_MODEL", "claude-sonnet-5-5")
LLM_EXTRACTION = os.getenv("GLOWGUARD_LLM_EXTRACTION", "0") == "1"
LLM_MAX_TOKENS = int(os.getenv("GLOWGUARD_LLM_MAX_TOKENS", "350"))  # per-request spend cap
EXPLAIN_TOP_N = int(os.getenv("GLOWGUARD_EXPLAIN_TOP_N", "3"))      # only top N hit the LLM

RATE_LIMIT_PER_MIN = int(os.getenv("GLOWGUARD_RATE_LIMIT", "30"))
CORS_ORIGINS = os.getenv("GLOWGUARD_CORS", "http://localhost:5173").split(",")
STATIC_DIR = os.getenv("GLOWGUARD_STATIC", str(BASE.parent / "static"))

DISCLAIMER = ("GlowGuard is informational only and is not dermatological or medical advice. "
              "\"No conflicts found\" means none were found in our rule set, not that a routine is safe. "
              "Talk to a dermatologist about skin conditions.")
