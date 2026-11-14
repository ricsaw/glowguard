"""Stage 4: rule-based, auditable conflict checking. No ML here by design."""
from __future__ import annotations
import json
from functools import lru_cache
from itertools import combinations
from typing import Iterable
from . import config

SEV_ORDER = {"avoid": 2, "caution": 1}


@lru_cache(maxsize=1)
def load_rules() -> list[dict]:
    return json.loads(open(config.DATA / "conflict_rules.json", encoding="utf-8").read())["rules"]


def _flag(rule: dict, items: tuple[str, str]) -> dict:
    return {"rule_id": rule["id"], "severity": rule["severity"], "pair": rule["pair"],
            "reason": rule["reason"], "items": list(items), "verified": rule.get("verified", False),
            "sources": rule.get("sources", [])}


def check_items(items: list[dict]) -> list[dict]:
    """items: [{"name": str, "category": str|None}, ...] -> list of flags (deduped by rule + item pair)."""
    rules = load_rules()
    flags, seen = [], set()
    classified = [i for i in items if i.get("category")]
    for a, b in combinations(classified, 2):
        for r in rules:
            p = r["pair"]
            same = p[0] == p[1]
            if same:
                if not (a["category"] == p[0] == b["category"]):
                    continue
                if r.get("distinct_items") and a["name"].lower() == b["name"].lower():
                    continue
            elif {a["category"], b["category"]} != set(p):
                continue
            key = (r["id"], tuple(sorted((a["name"].lower(), b["name"].lower()))))
            if key in seen:
                continue
            seen.add(key)
            flags.append(_flag(r, (a["name"], b["name"])))
    flags.sort(key=lambda f: -SEV_ORDER[f["severity"]])
    return flags


def status_for(flags: list[dict]) -> str:
    if any(f["severity"] == "avoid" for f in flags):
        return "avoid"
    if flags:
        return "caution"
    return "none_found"


STATUS_TEXT = {
    "avoid": "Flagged: avoid",
    "caution": "Flagged: caution",
    "none_found": "No conflicts found in our rule set",
}


def check_routine(routine_items: list[dict]) -> dict:
    flags = check_items(routine_items)
    st = status_for(flags)
    return {"status": st, "label": STATUS_TEXT[st], "flags": flags}


def check_candidate(routine_items: list[dict], candidate_items: list[dict], candidate_name: str = "this product") -> dict:
    """Flags that the candidate introduces (new vs the routine alone), including conflicts inside the product itself."""
    base = {(f["rule_id"], tuple(sorted(x.lower() for x in f["items"]))) for f in check_items(routine_items)}
    seen_cats, tagged = set(), []
    for i in candidate_items:  # one item per category: a product with retinol + retinyl palmitate is not "two retinoids"
        c = i.get("category")
        if c and c not in seen_cats:
            seen_cats.add(c)
            tagged.append({"name": f"{i['name']} (in {candidate_name})", "category": c})
    combined = list(routine_items) + tagged
    flags = []
    for f in check_items(combined):
        key = (f["rule_id"], tuple(sorted(x.lower() for x in f["items"])))
        if key not in base:
            flags.append(f)
    st = status_for(flags)
    return {"status": st, "label": STATUS_TEXT[st], "flags": flags}


def items_from_categories(cats: Iterable[str]) -> list[dict]:
    return [{"name": c, "category": c} for c in cats]
