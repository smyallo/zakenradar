"""Adressen omzetten naar een punt op de kaart.

1. Geolocation-dienst van de Vlaamse overheid (gratis, nauwkeurig tot op het huisnummer);
2. OpenStreetMap (Nominatim) als reserve;
3. het midden van de postcode als laatste redmiddel (dan staat 'ongeveer' bij de pin).
"""

from __future__ import annotations

import time

from .util import log, norm_text

GEOPUNT = "https://geo.api.vlaanderen.be/geolocation/v4/Location"
NOMINATIM = "https://nominatim.openstreetmap.org/search"


def _geopunt(session, address: str, postcode: str | None):
    resp = session.get(GEOPUNT, params={"q": address, "c": 1}, timeout=20)
    if resp.status_code != 200:
        return None
    results = (resp.json() or {}).get("LocationResult") or []
    if not results:
        return None
    hit = results[0]
    if postcode and hit.get("Zipcode") and str(hit["Zipcode"]) != postcode:
        return None
    loc = hit.get("Location") or {}
    lat, lng = loc.get("Lat_WGS84"), loc.get("Lon_WGS84")
    if lat is None or lng is None:
        return None
    exact = "huisnummer" in (hit.get("LocationType") or "").lower()
    return float(lat), float(lng), "geopunt", not exact


def _nominatim(session, address: str, postcode: str | None):
    resp = session.get(NOMINATIM, params={"q": f"{address}, België", "format": "jsonv2", "limit": 1,
                                          "countrycodes": "be", "addressdetails": 1}, timeout=20)
    time.sleep(1.1)  # gebruiksregels van OpenStreetMap: max. 1 vraag per seconde
    if resp.status_code != 200:
        return None
    results = resp.json() or []
    if not results:
        return None
    hit = results[0]
    found_pc = (hit.get("address") or {}).get("postcode")
    if postcode and found_pc and found_pc != postcode:
        return None
    approx = hit.get("addresstype") not in ("building", "house", "place", "amenity", "shop", "office")
    return float(hit["lat"]), float(hit["lon"]), "osm", approx


def fill_coordinates(state: dict, cfg, session, limit: int = 600) -> dict:
    cache: dict = state.setdefault("geocache", {})
    stats = {"opgezocht": 0, "uit_cache": 0, "ongeveer": 0}
    todo = [l for l in state["leads"].values() if l.get("lat") is None and l.get("address")]
    for lead in todo[:limit]:
        key = norm_text(lead["address"])
        hit = cache.get(key)
        if hit:
            stats["uit_cache"] += 1
        else:
            hit = None
            for finder in (_geopunt, _nominatim):
                try:
                    found = finder(session, lead["address"], lead.get("postcode"))
                except Exception as exc:  # noqa: BLE001
                    log.debug("geocoderen %s via %s faalde: %s", lead["address"], finder.__name__, exc)
                    found = None
                if found:
                    hit = list(found)
                    break
            time.sleep(0.15)
            stats["opgezocht"] += 1
            if hit:
                cache[key] = hit
        if hit:
            lead["lat"], lead["lng"], lead["geoSource"], lead["approx"] = hit[0], hit[1], hit[2], bool(hit[3])
        else:
            pc = cfg.postcodes.get(lead.get("postcode") or "")
            if pc and pc.get("lat"):
                lead["lat"], lead["lng"], lead["geoSource"], lead["approx"] = pc["lat"], pc["lng"], "postcode", True
                stats["ongeveer"] += 1
    # cache beperkt houden
    if len(cache) > 6000:
        for k in list(cache)[: len(cache) - 6000]:
            cache.pop(k, None)
    return stats
