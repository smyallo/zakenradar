"""Belgisch Staatsblad: dagelijkse publicaties van rechtspersonen (oprichtingen en zetelverplaatsingen).

Werkt zonder login, en is daarmee meteen bruikbaar terwijl je KBO-toegang nog loopt.
We vragen per dag de publicaties op (100 per pagina) en houden enkel nieuwe vennootschappen of
verhuizingen naar jouw postcodes over.
"""

from __future__ import annotations

import re
import time
from datetime import date, timedelta

from bs4 import BeautifulSoup

from . import sectors
from .util import fmt_kbo, kbo10, log, parse_date, today

BASE = "https://www.ejustice.just.fgov.be"
NO_RESULTS = "Geen tekst komt overeen"
_VAT = re.compile(r"^\d{1,4}(?:\.\d{3}){2,3}$")
_PUB = re.compile(r"^(\d{4}-\d{2}-\d{2})\s*/\s*(\d+)")
_ADDR = re.compile(r"^(?P<street>.*\S)\s+(?P<zip>\d{4})\s+(?P<city>.+)$")
_KEEP_UPPER = {"BV", "NV", "CV", "VZW", "VOF", "BVBA", "CVBA", "IVZW", "SRL", "SA", "ASBL", "BTW", "VME",
               "II", "III", "IV", "BXL", "KMO", "IT", "ICT"}


def _clean(text: str | None) -> str:
    return re.sub(r"\s+", " ", (text or "").replace("\xa0", " ")).strip()


def _cap(part: str) -> str:
    return "'".join(p[:1].upper() + p[1:].lower() for p in part.split("'"))


def smart_title(text: str) -> str:
    """'FRITUUR 'T HOEKSKE BV' -> 'Frituur 't Hoekske BV' (afkortingen blijven in hoofdletters)."""
    words = []
    for word in _clean(text).split(" "):
        bare = re.sub(r"[^\w]", "", word).upper()
        if bare == "COMMV":
            words.append("CommV")
        elif bare in _KEEP_UPPER:
            words.append(word.upper())
        elif "&" in word or any(c.isdigit() for c in word):
            words.append(word)
        elif word.startswith("'") and len(word) <= 3:
            words.append(word.lower())
        else:
            words.append("-".join(_cap(p) for p in word.split("-")))
    return " ".join(words)


def _decode(content: bytes) -> str:
    try:
        return content.decode("utf-8")
    except UnicodeDecodeError:
        return content.decode("latin-1")


def parse_list(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    items = []
    for block in soup.select("div.list-item"):
        sub = block.select_one("p.list-item--subtitle")
        title = block.select_one("a.list-item--title")
        if not sub or not title:
            continue
        font = sub.find("font")
        name = _clean(font.get_text(" ")) if font else ""
        legal = _clean(sub.get_text(" "))
        legal = re.sub(r"^\d+\)\s*", "", legal)
        if name and legal.startswith(name):
            legal = legal[len(name):]
        legal = _clean(legal)
        lines = [_clean(x) for x in title.get_text("\n").split("\n")]
        lines = [x for x in lines if x]
        vat_i = next((i for i, x in enumerate(lines) if _VAT.match(x)), None)
        pub_i = next((i for i, x in enumerate(lines) if _PUB.match(x)), None)
        if vat_i is None or pub_i is None:
            continue
        address = " ".join(lines[:vat_i])
        act = " ".join(lines[vat_i + 1:pub_i])
        m = _PUB.match(lines[pub_i])
        pdf = next((a.get("href") for a in block.find_all("a") if (a.get("href") or "").lower().endswith(".pdf")),
                   None)
        street = postcode = city = ""
        am = _ADDR.match(address)
        if am:
            street, postcode, city = am.group("street"), am.group("zip"), am.group("city")
        items.append({
            "name": name,
            "legal": legal,
            "vat": kbo10(lines[vat_i]),
            "address": address,
            "street": street,
            "postcode": postcode,
            "city": city,
            "act": act,
            "published": m.group(1),
            "pubnr": m.group(2),
            "pdf": (BASE + pdf) if pdf and pdf.startswith("/") else pdf,
        })
    return items


def fetch_day(session, day: date, pause: float, max_pages: int) -> list[dict]:
    items: list[dict] = []
    d = day.isoformat()
    for page in range(1, max_pages + 1):
        url = f"{BASE}/cgi_tsv/list.pl?language=nl&page={page}&pdd={d}&pdf={d}"
        resp = session.get(url, timeout=120)
        resp.raise_for_status()
        html = _decode(resp.content)
        if NO_RESULTS in html:
            break
        page_items = parse_list(html)
        if not page_items and ("captcha" in html.lower() or "code is in the image" in html.lower()):
            raise RuntimeError("het Staatsblad vraagt een captcha en blokkeert automatische opvragingen")
        if page == 1 and not page_items:
            # oudere manier van zoeken als de lijstpagina leeg terugkomt
            resp = session.get(f"{BASE}/cgi_tsv/rech_res.pl?language=nl&pdd={d}&pdf={d}", timeout=120)
            resp.raise_for_status()
            page_items = parse_list(_decode(resp.content))
        items.extend(page_items)
        if len(page_items) < 100:
            break
        time.sleep(pause)
    return items


def classify(item: dict, cfg) -> str | None:
    act = item["act"].upper()
    if "OPRICHTING" in act and cfg.staatsblad.get("oprichtingen", True):
        return "oprichting"
    if "ZETEL" in act and cfg.staatsblad.get("verhuizingen", True):
        return "verhuisd"
    return None


def to_lead(item: dict, kind: str) -> dict:
    name = smart_title(item["name"]) or fmt_kbo(item["vat"])
    city = smart_title(item["city"])
    street = smart_title(item["street"])
    return {
        "id": f"kbo:{item['vat']}",
        "ent": item["vat"],
        "est": None,
        "kind": kind,
        "sources": ["staatsblad"],
        "name": name,
        "names": [name],
        "legal": sectors.legal_short(item["legal"]) or item["legal"],
        "legalDesc": item["legal"],
        "published": item["published"],
        "pdf": item["pdf"],
        "act": item["act"].capitalize(),
        "address": f"{street}, {item['postcode']} {city}".strip(", "),
        "street": re.sub(r"\s+\d.*$", "", street),
        "houseNumber": (re.search(r"\s(\d[\w/-]*)", street) or [None, ""])[1] if street else "",
        "postcode": item["postcode"],
        "city": city,
        "sector": sectors.sector_from_name(name),
        "kboNr": fmt_kbo(item["vat"]),
    }


def collect(session, state: dict, cfg) -> tuple[list[dict], dict]:
    sb_state = state.setdefault("staatsblad", {})
    done = set(sb_state.get("done", []))
    yesterday = today() - timedelta(days=1)
    if done:
        start = max(parse_date(d) for d in done) + timedelta(days=1)
    else:
        start = today() - timedelta(days=int(cfg.staatsblad.get("eerste_keer_dagen_terug", 14)))
    start = max(start, yesterday - timedelta(days=45))
    area = set(cfg.postcodes)
    pause = float(cfg.staatsblad.get("pauze_seconden", 1.5))
    max_pages = int(cfg.staatsblad.get("max_paginas_per_dag", 60))

    leads, stats = [], {"dagen": 0, "publicaties": 0, "in_jouw_gebied": 0, "uitgesloten": 0}
    deadline = time.monotonic() + 60 * float(cfg.staatsblad.get("max_minuten", 25))
    day = start
    while day <= yesterday:
        if time.monotonic() > deadline:
            log.info("Staatsblad: tijdslimiet bereikt, de volgende scan gaat verder vanaf %s.", day)
            break
        if day.weekday() < 5:  # het Staatsblad verschijnt op werkdagen
            try:
                items = fetch_day(session, day, pause, max_pages)
            except Exception as exc:  # noqa: BLE001
                log.warning("Staatsblad %s lukte niet (%s); volgende scan probeert opnieuw.", day, exc)
                stats["fout"] = str(exc)[:160]
                break
            stats["dagen"] += 1
            stats["publicaties"] += len(items)
            for item in items:
                if item["postcode"] not in area:
                    continue
                kind = classify(item, cfg)
                if not kind:
                    continue
                reason = sectors.exclusion_reason(cfg, item["name"], [], item["legal"])
                if reason:
                    stats["uitgesloten"] += 1
                    continue
                stats["in_jouw_gebied"] += 1
                leads.append(to_lead(item, kind))
            log.info("Staatsblad %s: %d publicaties bekeken", day, len(items))
            time.sleep(pause)
        done.add(day.isoformat())
        day += timedelta(days=1)

    sb_state["done"] = sorted(done)[-90:]
    # één onderneming kan op één dag meerdere publicaties hebben: ontdubbelen
    unique: dict[str, dict] = {}
    for lead in leads:
        if lead["id"] not in unique or lead["kind"] == "oprichting":
            unique[lead["id"]] = lead
    return list(unique.values()), stats
