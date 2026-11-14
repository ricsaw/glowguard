"""Stage 3: attribute extraction from free text + structured fields.

Baseline = keyword/regex rules (always available). Optional improved path = LLM extraction
(GLOWGUARD_LLM_EXTRACTION=1 and ANTHROPIC_API_KEY); it is merged over the baseline and falls back silently.
"""
from __future__ import annotations
import json
import re
from typing import Optional

from . import config
from .normalizer import get_normalizer

SKIN_TYPES = {
    "oily": r"oily|greasy|shiny",
    "dry": r"dry|flaky|tight",
    "combination": r"combination|combo",
    "normal": r"normal",
    "sensitive": r"sensitive|reactive|eczema|rosacea|irritat\w*",
}
CONCERNS = {
    "acne": r"acne|breakouts?|pimples?|blemish\w*|zits?|clogged pores",
    "aging": r"aging|ageing|wrinkles?|fine lines?|anti-?aging",
    "dark_spots": r"dark spots?|hyperpigmentation|discolou?ration|uneven (?:skin )?tone|post-?acne marks?",
    "redness": r"redness|red\b|flushing|rosacea",
    "dryness": r"dryness|dehydrat\w*|flaky|tightness",
    "dullness": r"dullness|dull\b|lackluster|brighten\w*",
    "large_pores": r"large pores|pores",
}
NEG = re.compile(r"(?:not|isn'?t|n'?t|no|never|without|used to be)\s+(?:\w+\s+){0,2}$")


def _find(patterns: dict[str, str], text: str) -> list[str]:
    out = []
    for key, pat in patterns.items():
        for m in re.finditer(r"\b(?:" + pat + r")", text):
            if NEG.search(text[max(0, m.start() - 22):m.start()]):
                continue
            out.append(key); break
    return out


def parse_budget(text: str) -> Optional[float]:
    m = re.search(r"(?:under|below|less than|max(?:imum)?|up to|at most|budget(?: of| is)?|<=?)\s*\$?\s*(\d+(?:\.\d+)?)", text)
    if m:
        return float(m.group(1))
    m = re.search(r"\$\s*(\d+(?:\.\d+)?)", text)
    return float(m.group(1)) if m else None


def extract_baseline(free_text: str) -> dict:
    t = (free_text or "").lower()
    n = get_normalizer()
    return {
        "skin_types": _find(SKIN_TYPES, t),
        "concerns": _find(CONCERNS, t),
        "budget": parse_budget(t),
        "routine_mentions": [{"name": m["text"], "category": m["category"]} for m in n.scan_text(t)],
    }


def _llm_extract(free_text: str) -> Optional[dict]:
    if not (config.LLM_EXTRACTION and config.ANTHROPIC_API_KEY and free_text.strip()):
        return None
    try:
        import anthropic
        client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
        msg = client.messages.create(
            model=config.LLM_MODEL, max_tokens=300,
            system=("Extract skincare profile attributes. Reply with ONLY JSON: "
                    '{"skin_types": [oily|dry|combination|normal|sensitive], "concerns": [acne|aging|dark_spots|redness|dryness|dullness|large_pores], '
                    '"budget": number|null, "routine_ingredients": [strings the user says they already use]}. '
                    "Do not infer anything not stated."),
            messages=[{"role": "user", "content": free_text[:2000]}])
        data = json.loads(msg.content[0].text.strip())
        return data
    except Exception as e:  # pragma: no cover
        print(f"[glowguard] LLM extraction failed, using baseline: {e}")
        return None


def build_profile(free_text: str = "", skin_type: Optional[str] = None, concerns: Optional[list[str]] = None,
                  budget: Optional[float] = None, routine: Optional[list[str]] = None) -> dict:
    """Merge structured form fields (authoritative) with extracted attributes."""
    n = get_normalizer()
    ext = extract_baseline(free_text)
    llm = _llm_extract(free_text)
    if llm:
        ext["skin_types"] = sorted(set(ext["skin_types"]) | {s for s in llm.get("skin_types", []) if s in SKIN_TYPES})
        ext["concerns"] = sorted(set(ext["concerns"]) | {c for c in llm.get("concerns", []) if c in CONCERNS})
        ext["budget"] = ext["budget"] if ext["budget"] is not None else llm.get("budget")
        for r in llm.get("routine_ingredients", []):
            cat = n.normalize(str(r))
            if cat:
                ext["routine_mentions"].append({"name": str(r).lower(), "category": cat})
    skin_types = ([skin_type] if skin_type else []) + [s for s in ext["skin_types"] if s != skin_type]
    all_concerns = list(dict.fromkeys((concerns or []) + ext["concerns"]))
    routine_items = [{"name": r.strip().lower(), "category": n.normalize(r)} for r in (routine or []) if r.strip()]
    have = {(i["name"], i["category"]) for i in routine_items}
    for m in ext["routine_mentions"]:
        if (m["name"], m["category"]) not in have:
            routine_items.append(m); have.add((m["name"], m["category"]))
    return {
        "free_text": free_text,
        "skin_types": skin_types,
        "concerns": all_concerns,
        "budget": budget if budget is not None else ext["budget"],
        "routine": routine_items,
    }
