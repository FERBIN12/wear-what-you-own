"""Explainable outfit rules over owned pieces."""
from __future__ import annotations

import datetime as dt
import itertools

from .colors import harmony

CATEGORIES = ("top", "bottom", "outer", "dress", "shoes")
WARM_ONLY = {"outer"}  # outerwear is skipped in hot weather
MIN_HARMONY = 0.5
RECENT_DAYS = 3


def _days_since(last_worn: str | None, today: dt.date) -> int | None:
    if not last_worn:
        return None
    return (today - dt.date.fromisoformat(last_worn[:10])).days


def candidate_sets(items: list[dict], weather: str = "mild") -> list[list[dict]]:
    """All category-complete outfits: (top+bottom | dress) + shoes, + outer when cold."""
    by = {c: [i for i in items if i["category"] == c] for c in CATEGORIES}
    shoes = by["shoes"] or [None]
    outers = by["outer"] if weather == "cold" else [None]
    if weather == "cold" and not outers:
        outers = [None]
    bases = [list(p) for p in itertools.product(by["top"], by["bottom"])] + [[d] for d in by["dress"]]
    out = []
    for base, s, o in itertools.product(bases, shoes, outers):
        look = base + [x for x in (s, o) if x is not None]
        out.append(look)
    return out


def score_outfit(look: list[dict], weather: str = "mild", occasion: str | None = None,
                 today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
    reasons, penalties = [], []
    cats = {i["category"] for i in look}
    complete = ("dress" in cats or {"top", "bottom"} <= cats) and "shoes" in cats
    if weather == "cold" and "outer" not in cats:
        penalties.append("cold day but no outer layer owned")
    if not complete:
        penalties.append("missing " + ("shoes" if "shoes" not in cats else "a top or bottom"))
    pair_scores = []
    for a, b in itertools.combinations(look, 2):
        s, why = harmony(a["color"], b["color"])
        pair_scores.append(s)
        if s < MIN_HARMONY:
            penalties.append(why)
    colour = min(pair_scores) if pair_scores else 1.0
    if colour >= MIN_HARMONY:
        loud = [i["color"]["name"] for i in look if i["color"]["family"] == "colour"]
        reasons.append("colours work: " + (", ".join(loud) + " on neutrals" if loud else "all neutrals"))
    fresh = 1.0
    for i in look:
        d = _days_since(i.get("last_worn"), today)
        if d is not None and d < RECENT_DAYS:
            fresh -= 0.3
            penalties.append(f"{i['title']} worn {d} day(s) ago")
    occ = 1.0
    if occasion:
        tagged = [i for i in look if occasion in (i.get("tags") or [])]
        occ = 0.5 + 0.5 * len(tagged) / len(look)
        if tagged:
            reasons.append(f"{len(tagged)}/{len(look)} pieces tagged '{occasion}'")
    score = round((0.5 * colour + 0.3 * max(fresh, 0) + 0.2 * occ) * (1 if complete else 0.4), 3)
    return {"items": [i["id"] for i in look], "score": score, "complete": complete,
            "reasons": reasons, "warnings": penalties}


def suggest(items: list[dict], weather: str = "mild", occasion: str | None = None,
            limit: int = 6, today: dt.date | None = None) -> list[dict]:
    looks = [score_outfit(l, weather, occasion, today) for l in candidate_sets(items, weather)]
    looks.sort(key=lambda o: (-o["score"], o["items"]))
    return looks[:limit]


def complete_the_look(candidate: dict, items: list[dict], weather: str = "mild") -> dict:
    """How many good, complete outfits would the candidate garment create with owned pieces?"""
    pool = [i for i in items if i["id"] != candidate.get("id")] + [candidate]
    good, partners = [], {}
    for look in candidate_sets(pool, weather):
        if candidate not in look:
            continue
        o = score_outfit(look, weather)
        if o["complete"] and not any("compete" in w for w in o["warnings"]):
            good.append(o)
            for i in look:
                if i is not candidate:
                    partners[i["id"]] = i
    good.sort(key=lambda o: -o["score"])
    n = len(partners)
    if not good:
        same = [i for i in items if i["category"] == candidate["category"]]
        note = ("Return risk: this piece completes no outfit with what you own"
                + (f" (you already own {len(same)} {candidate['category']} piece(s))." if same else "."))
    elif len(good) <= 1:
        note = "Low versatility: only one outfit uses it. Think twice before buying."
    else:
        note = None
    return {"outfits": len(good), "goes_with": n, "partner_ids": sorted(partners),
            "top": good[:3], "return_risk": note,
            "headline": f"Goes with {n} thing{'s' if n != 1 else ''} you own ({len(good)} outfit{'s' if len(good) != 1 else ''})"}
