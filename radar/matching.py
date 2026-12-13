"""Is dit Google-resultaat dezelfde zaak als de nieuwe inschrijving?"""

from __future__ import annotations

from difflib import SequenceMatcher

from .util import haversine_km, name_tokens, norm_text


def similarity(a: str | None, b: str | None) -> float:
    ta, tb = name_tokens(a), name_tokens(b)
    if not ta or not tb:
        return 0.0
    sa, sb = " ".join(ta), " ".join(tb)
    seq = SequenceMatcher(None, sa, sb).ratio()
    overlap = len(set(ta) & set(tb)) / min(len(set(ta)), len(set(tb)))
    contained = 0.9 if min(len(sa), len(sb)) >= 4 and (sa in sb or sb in sa) else 0.0
    return max(seq, overlap * 0.95, contained)


def address_match(lead: dict, place_address: str | None) -> bool:
    if not place_address or not lead.get("street"):
        return False
    pa = f" {norm_text(place_address)} "
    street = norm_text(lead["street"])
    number = norm_text(lead.get("houseNumber") or "")
    if not street or street not in pa:
        return False
    if number:
        base_number = number.split(" ")[0]
        return f" {base_number} " in pa or f" {base_number}" in pa
    return True


def best_match(lead: dict, places: list[dict]) -> tuple[dict, float, str] | None:
    names = lead.get("names") or [lead.get("name")]
    best = None
    for place in places:
        if place.get("businessStatus") == "CLOSED_PERMANENTLY":
            continue
        sim = max(similarity(n, place.get("name")) for n in names if n) if any(names) else 0.0
        same_address = address_match(lead, place.get("address"))
        dist_m = None
        if lead.get("lat") is not None and place.get("lat") is not None and not lead.get("approx"):
            dist_m = haversine_km(lead["lat"], lead["lng"], place["lat"], place["lng"]) * 1000
        near = dist_m is not None and dist_m <= 200
        if sim >= 0.85:
            reason = "naam komt overeen"
        elif sim >= 0.6 and (same_address or near):
            reason = "naam en adres komen overeen"
        elif sim >= 0.4 and same_address:
            reason = "zelfde adres, gelijkaardige naam"
        else:
            continue
        score = sim + (0.2 if same_address else 0) + (0.1 if near else 0)
        if not best or score > best[1]:
            best = (place, score, reason)
    return best
