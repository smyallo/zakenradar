"""Google Places API (New): bestaat er een Google-profiel, en staat er een website op?

We gebruiken één soort oproep (Text Search). Google geeft daarvan elke maand 1.000 gratis
oproepen; de budgetbewaking hieronder zorgt dat de radar daar ruim onder blijft.
"""

from __future__ import annotations

import re
from urllib.parse import urlparse

from .util import log, today

URL = "https://places.googleapis.com/v1/places:searchText"
FIELDS = [
    "places.id", "places.displayName", "places.formattedAddress", "places.location", "places.types",
    "places.primaryType", "places.primaryTypeDisplayName", "places.businessStatus", "places.googleMapsUri",
    "places.websiteUri", "places.nationalPhoneNumber", "places.userRatingCount", "places.rating",
    "places.pureServiceAreaBusiness", "places.postalAddress",
]

SOCIAL = ("facebook.com", "fb.com", "fb.me", "instagram.com", "tiktok.com", "linkedin.com", "twitter.com",
          "x.com", "youtube.com", "threads.net", "pinterest.", "snapchat.com", "wa.me", "whatsapp.com",
          "linktr.ee", "linktree", "bio.link", "beacons.ai", "taplink", "lnk.bio")
PLATFORM = ("business.site", "sites.google.com", "wixsite.com", "webnode.", "jimdo", "jimdosite", "carrd.co",
            "canva.site", "my.canva.site", "weebly.com", "strikingly", "webador", "godaddysites.com",
            "square.site", "wordpress.com", "blogspot.", "planity.com", "treatwell.", "salonized.com",
            "optios", "booksy.com", "fresha.com", "calendly.com", "setmore.com", "simplybook", "zenchef",
            "takeaway.com", "ubereats.com", "deliveroo.", "thefork.", "tripadvisor.", "resengo",
            "g.page", "google.com", "goo.gl", "maps.app.goo.gl", "2dehands.be", "marktplaats", "glovo",
            "salonkee", "formitable", "immoweb.be", "zimmo.be", "immovlan.be", "realo.be")


class BudgetExceeded(Exception):
    pass


class GoogleAuthError(Exception):
    pass


class Budget:
    def __init__(self, state: dict, monthly_limit: int, run_limit: int):
        self.usage = state.setdefault("usage", {})
        self.month = today().strftime("%Y-%m")
        self.monthly_limit = monthly_limit
        self.run_limit = run_limit
        self.run = 0

    @property
    def used_month(self) -> int:
        return int((self.usage.get(self.month) or {}).get("text_search", 0))

    def remaining(self) -> int:
        return max(0, min(self.monthly_limit - self.used_month, self.run_limit - self.run))

    def take(self) -> None:
        if self.remaining() <= 0:
            raise BudgetExceeded()
        month = self.usage.setdefault(self.month, {})
        month["text_search"] = int(month.get("text_search", 0)) + 1
        self.run += 1


class Places:
    def __init__(self, key: str, budget: Budget, session):
        self.key = key
        self.budget = budget
        self.session = session
        self.sab_supported = True

    def search(self, text: str, *, bias: tuple[float, float, float] | None = None,
               rect: tuple[tuple[float, float], tuple[float, float]] | None = None, page_size: int = 20,
               page_token: str | None = None, include_sab: bool = False) -> tuple[list[dict], str | None]:
        self.budget.take()
        body: dict = {"textQuery": text, "languageCode": "nl", "regionCode": "BE", "pageSize": page_size}
        if bias:
            lat, lng, radius = bias
            body["locationBias"] = {"circle": {"center": {"latitude": lat, "longitude": lng}, "radius": radius}}
        if rect:
            (s, w), (n, e) = rect
            body["locationRestriction"] = {"rectangle": {"low": {"latitude": s, "longitude": w},
                                                         "high": {"latitude": n, "longitude": e}}}
        if page_token:
            body["pageToken"] = page_token
        if include_sab and self.sab_supported:
            body["includePureServiceAreaBusinesses"] = True
        fields = FIELDS + (["nextPageToken"] if page_size > 5 else [])
        headers = {"X-Goog-Api-Key": self.key, "X-Goog-FieldMask": ",".join(fields)}
        resp = self.session.post(URL, json=body, headers=headers, timeout=30)
        if resp.status_code == 400 and "includePureServiceAreaBusinesses" in resp.text:
            self.sab_supported = False
            body.pop("includePureServiceAreaBusinesses", None)
            resp = self.session.post(URL, json=body, headers=headers, timeout=30)
        if resp.status_code in (401, 403):
            raise GoogleAuthError(resp.text[:400])
        if resp.status_code >= 400:
            log.warning("Google gaf fout %s: %s", resp.status_code, resp.text[:300])
            return [], None
        data = resp.json() or {}
        return [summarize(p) for p in data.get("places", [])], data.get("nextPageToken")


def summarize(place: dict) -> dict:
    loc = place.get("location") or {}
    postal = place.get("postalAddress") or {}
    address = place.get("formattedAddress", "")
    postcode = postal.get("postalCode")
    if not postcode:
        m = re.search(r"\b(\d{4})\b", address)
        postcode = m.group(1) if m else None
    return {
        "placeId": place.get("id"),
        "name": (place.get("displayName") or {}).get("text", ""),
        "address": address,
        "postcode": postcode,
        "lat": loc.get("latitude"),
        "lng": loc.get("longitude"),
        "types": place.get("types", []),
        "primaryType": place.get("primaryType"),
        "typeLabel": (place.get("primaryTypeDisplayName") or {}).get("text"),
        "businessStatus": place.get("businessStatus"),
        "mapsUrl": place.get("googleMapsUri"),
        "website": place.get("websiteUri"),
        "phone": place.get("nationalPhoneNumber"),
        "reviews": place.get("userRatingCount"),
        "rating": place.get("rating"),
        "sab": bool(place.get("pureServiceAreaBusiness")),
    }


def classify_website(url: str | None) -> dict:
    """geen / social (enkel sociale media) / platform (boekingspagina of gratis bouwer) / eigen."""
    if not url:
        return {"status": "geen", "url": None}
    try:
        parsed = urlparse(url if "://" in url else f"https://{url}")
    except ValueError:
        return {"status": "eigen", "url": url}
    host = (parsed.netloc or "").lower().split(":")[0].removeprefix("www.")
    if _matches(host, SOCIAL):
        return {"status": "social", "url": url}
    if _matches(host, PLATFORM):
        return {"status": "platform", "url": url}
    return {"status": "eigen", "url": url}


def _matches(host: str, needles: tuple[str, ...]) -> bool:
    for needle in needles:
        if "." in needle and not needle.endswith("."):
            if host == needle or host.endswith("." + needle):  # echt domein: exact of subdomein
                return True
        elif needle in host:  # trefwoord of domeinbegin ('treatwell.', 'jimdo')
            return True
    return False


def google_block(place: dict) -> dict:
    return {
        "status": "profiel",
        "placeId": place.get("placeId"),
        "mapsUrl": place.get("mapsUrl"),
        "name": place.get("name"),
        "address": place.get("address"),
        "phone": place.get("phone"),
        "reviews": place.get("reviews"),
        "rating": place.get("rating"),
        "type": place.get("typeLabel") or place.get("primaryType"),
        "businessStatus": place.get("businessStatus"),
        "checked": today().isoformat(),
    }
