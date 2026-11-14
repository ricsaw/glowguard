"""Stage 5b: grounded explanation. The LLM (optional) sees ONLY the matched product's real fields and the
user's profile. Every ingredient mentioned in the output is validated against the product record; if validation
fails, we fall back to a deterministic template that is grounded by construction."""
from __future__ import annotations
import json
from typing import Optional

from . import config
from .normalizer import get_normalizer

CONCERN_CATS = {
    "acne": {"bha", "benzoyl_peroxide", "retinoid", "niacinamide"},
    "aging": {"retinoid", "peptides", "vitamin_c", "copper_peptides"},
    "dark_spots": {"vitamin_c", "niacinamide", "aha"},
    "redness": {"niacinamide", "ceramides"},
    "dryness": {"hyaluronic_acid", "ceramides"},
    "dullness": {"vitamin_c", "aha"},
    "large_pores": {"niacinamide", "bha"},
}
LABEL = {"bha": "salicylic acid (BHA)", "aha": "an alpha hydroxy acid"}


def record_text(p: dict) -> str:
    return " ".join([p["name"], p.get("brand", ""), p.get("description", ""), *p["ingredients_raw"]]).lower()


def validate(text: str, product: dict, allowed_categories: set | frozenset = frozenset()) -> dict:
    """Every ingredient mention must be traceable to the product record.
    allowed_categories: extra categories that may be named (used for the routine note, which talks about the
    user's routine rather than the product)."""
    n = get_normalizer()
    rec = record_text(product)
    cats = set(product["categories"])
    bad = []
    for m in n.scan_text(text):
        if m["text"] in rec or m["category"] in allowed_categories:
            continue
        if m["category"] in cats and m["text"] in (m["category"], m["category"].replace("_", " "), "aha", "bha", "retinoid", "peptide", "peptides", "ceramide"):
            continue
        bad.append(m["text"])
    return {"ok": not bad, "unsupported": bad}


def template_explanation(product: dict, profile: dict, conflicts_info: dict) -> dict:
    cats = set(product["categories"])
    reasons = []
    st = [s for s in profile["skin_types"] if s in product["skin_types"]]
    if st:
        reasons.append(f"it is listed for {st[0]} skin")
    for c in profile["concerns"]:
        hit = CONCERN_CATS.get(c, set()) & cats
        if hit:
            names = [h for h in sorted(hit)]
            found = [i["raw"] if "raw" in i else i["name"] for i in product["ingredients"] if i["category"] in hit]
            reasons.append(f"it contains {', '.join(dict.fromkeys(found[:2]))}, which lines up with your concern about {c.replace('_', ' ')}")
    fl = product.get("flags") or {}
    if ("sensitive" in profile["skin_types"] or "redness" in profile["concerns"]) and fl.get("fragrance") is False:
        reasons.append("the dataset lists it as fragrance-free")
    if profile["budget"] is not None and product["price"] is not None:
        reasons.append(f"it is ${product['price']:.2f}, within your ${profile['budget']:.0f} budget")
    if not reasons:
        reasons.append("its description and ingredients are the closest match to what you described")
    text = f"{product['name']} is suggested because " + "; ".join(reasons) + "."
    note = None
    if conflicts_info["flags"]:
        f = conflicts_info["flags"][0]
        note = f"Heads up ({f['severity']}): {f['reason']}"
    return {"explanation": text, "routine_note": note, "source": "template"}


def _llm_explanation(product: dict, profile: dict, conflicts_info: dict) -> Optional[dict]:
    if not config.ANTHROPIC_API_KEY:
        return None
    try:
        import anthropic
        client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
        payload = {
            "product": {k: product[k] for k in ("name", "brand", "price", "category", "description", "ingredients_raw", "skin_types")},
            "user_profile": {k: profile[k] for k in ("skin_types", "concerns", "budget")},
            "routine_ingredients": [i["name"] for i in profile["routine"]],
            "conflict_flags": [{"severity": f["severity"], "reason": f["reason"]} for f in conflicts_info["flags"]],
        }
        msg = client.messages.create(
            model=config.LLM_MODEL, max_tokens=config.LLM_MAX_TOKENS,
            system=("You explain why a skincare product was recommended. Use ONLY the provided product fields and profile. "
                    "Mention only ingredients that appear in product.ingredients_raw. No medical claims, no diagnosing, no promises of results. "
                    'Reply ONLY with JSON: {"explanation": "2-3 sentences", "routine_note": "string or null (restate any conflict_flags)"}.'),
            messages=[{"role": "user", "content": json.dumps(payload)}])
        d = json.loads(msg.content[0].text.strip())
        return {"explanation": str(d.get("explanation", "")), "routine_note": d.get("routine_note"), "source": "llm"}
    except Exception as e:  # pragma: no cover
        print(f"[glowguard] LLM explanation failed, using template: {e}")
        return None


def explain(product: dict, profile: dict, conflicts_info: dict, use_llm: bool = True) -> dict:
    out = _llm_explanation(product, profile, conflicts_info) if use_llm else None
    note_cats = frozenset(c for f in conflicts_info["flags"] for c in f["pair"]) | {i["category"] for i in profile["routine"] if i["category"]}

    def check(o):
        a = validate(o["explanation"], product)
        b = validate(o.get("routine_note") or "", product, note_cats)
        return {"ok": a["ok"] and b["ok"], "unsupported": a["unsupported"] + b["unsupported"]}
    if out and not check(out)["ok"]:
        out = None
    validated_llm = out is not None
    if out is None:
        out = template_explanation(product, profile, conflicts_info)
    out["validation"] = check(out)
    out["grounded"] = out["validation"]["ok"]
    out["llm_validated"] = validated_llm
    return out
