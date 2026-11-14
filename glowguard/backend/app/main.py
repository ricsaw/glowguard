from __future__ import annotations
import time
from collections import defaultdict, deque
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import config, conflicts, explainer, extractor, ingest
from .matcher import ProductIndex
from .schemas import ProfileIn

app = FastAPI(title="GlowGuard API", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"])

_hits: dict[str, deque] = defaultdict(deque)


@app.middleware("http")
async def rate_limit(request: Request, call_next):
    if request.url.path.startswith("/api/") and request.method == "POST":
        ip = request.client.host if request.client else "?"
        now = time.time(); q = _hits[ip]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= config.RATE_LIMIT_PER_MIN:
            return JSONResponse({"detail": "Rate limit exceeded"}, status_code=429)
        q.append(now)
    return await call_next(request)


class State:
    index: ProductIndex | None = None
    source: str = ""


state = State()


def get_index() -> ProductIndex:
    if state.index is None:
        products, state.source = ingest.load_products()
        state.index = ProductIndex(products)
    return state.index


@app.get("/api/health")
def health():
    idx = get_index()
    return {"status": "ok", "products": len(idx.products), "source": state.source,
            "has_prices": any(p["price"] is not None for p in idx.products),
            "llm": bool(config.ANTHROPIC_API_KEY), "embedder": config.EMBEDDER}


@app.get("/api/rules")
def rules():
    return {"rules": conflicts.load_rules(), "disclaimer": config.DISCLAIMER}


@app.post("/api/profile")
def profile(body: ProfileIn):
    prof = extractor.build_profile(body.free_text, body.skin_type, body.concerns, body.budget, body.routine)
    return {"profile": prof, "routine_conflicts": conflicts.check_routine(prof["routine"]), "disclaimer": config.DISCLAIMER}


def _public(p: dict) -> dict:
    return {k: p[k] for k in ("id", "name", "brand", "price", "category", "description", "ingredients_raw", "skin_types", "rating")} | {
        "categories": p["categories"], "synthetic": p.get("synthetic", False)}


@app.post("/api/recommend")
def recommend(body: ProfileIn):
    idx = get_index()
    prof = extractor.build_profile(body.free_text, body.skin_type, body.concerns, body.budget, body.routine)
    routine_conf = conflicts.check_routine(prof["routine"])
    res = idx.recommend(prof, top_k=body.top_k)
    recs = []
    for rank, e in enumerate(res["ranked"]):
        ex = explainer.explain(e["product"], prof, e["conflicts"], use_llm=rank < config.EXPLAIN_TOP_N)
        recs.append({"product": _public(e["product"]), "score": e["score"], "conflicts": e["conflicts"],
                     "explanation": ex["explanation"], "routine_note": ex["routine_note"],
                     "explanation_source": ex["source"], "grounded": ex["grounded"]})
    excluded = [{"product": _public(e["product"]), "conflicts": e["conflicts"]} for e in res["excluded"]]
    return {"profile": prof, "routine_conflicts": routine_conf, "recommendations": recs, "excluded": excluded,
            "disclaimer": config.DISCLAIMER}


static = Path(config.STATIC_DIR)
if static.exists():
    app.mount("/assets", StaticFiles(directory=static / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        f = static / path
        return FileResponse(f if f.is_file() else static / "index.html")
