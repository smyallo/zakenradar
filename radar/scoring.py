"""Kansscore per zaak, labels en een openingszin op maat."""

from __future__ import annotations

from . import sectors
from .util import days_between, haversine_km

FEATURE = {
    "horeca": "een menukaart en online reserveren",
    "beauty": "online afspraken",
    "retail": "openingsuren, acties en eventueel een webshop",
    "bouw": "realisaties en offerte-aanvragen",
    "auto": "jullie diensten en een afspraakformulier",
    "zorg": "online afspraken en praktische info",
    "sport": "een lessenrooster en online inschrijven",
    "vastgoed": "jullie panden en een contactformulier",
    "schoonmaak": "een prijsberekening en offerte-aanvragen",
    "onderwijs": "jullie aanbod en online inschrijven",
    "events": "een portfolio en boekingsformulier",
}


def online_category(lead: dict) -> str:
    """geen_alles / google_geen_web / social / web / onbekend"""
    web = (lead.get("website") or {}).get("status")
    g = (lead.get("google") or {}).get("status")
    if web == "eigen":
        return "web"
    if web in ("social", "platform"):
        return "social"
    if g == "profiel":
        return "google_geen_web"
    if g == "geen":
        return "geen_alles"
    return "onbekend"


def score(lead: dict, home: dict) -> tuple[int, str, list[str]]:
    labels: list[str] = []
    cat = online_category(lead)
    pts = {"geen_alles": 60, "google_geen_web": 35, "social": 25, "web": 0, "onbekend": 20}[cat]
    if cat == "geen_alles":
        labels += ["Geen Google-profiel", "Geen website"]
    elif cat == "google_geen_web":
        labels.append("Google-profiel zonder website")
    elif cat == "social":
        web = lead.get("website") or {}
        labels.append("Enkel sociale media" if web.get("status") == "social" else "Enkel boekings- of gratis pagina")
    elif cat == "web":
        labels.append("Heeft een website")
    else:
        labels.append("Nog niet op Google gecheckt")

    fit = sectors.sector_info(lead.get("sector"))[1]
    pts += {"hoog": 20, "midden": 10, "laag": 0}[fit]

    fresh = days_between(lead.get("start") or lead.get("published"))
    if fresh is not None and lead.get("source") != "google":
        if fresh <= 30:
            pts += 10
            labels.append("Net gestart")
        elif fresh <= 90:
            pts += 5

    g = lead.get("google") or {}
    if g.get("status") == "profiel" and (g.get("reviews") or 0) <= 3:
        pts += 5
        labels.append("Weinig reviews (mogelijk nieuw)")

    if lead.get("kind") == "verhuisd":
        pts -= 5
        labels.append("Zetel verhuisd naar je regio")
    elif lead.get("kind") == "vestiging":
        labels.append("Nieuwe vestiging")

    if lead.get("lat") is not None and home.get("lat") is not None:
        km = haversine_km(home["lat"], home["lng"], lead["lat"], lead["lng"])
        if km <= 3:
            pts += 10
        elif km <= 8:
            pts += 5

    pts = max(0, min(100, pts))
    priority = "top" if pts >= 70 else "goed" if pts >= 50 else "later"
    return pts, priority, labels


def opener(lead: dict, me: dict) -> str:
    who = me.get("naam") or "ik"
    company = me.get("bedrijf") or ""
    site = me.get("website") or ""
    intro = f"Dag! Ik ben {who}" + (f" van {company}" if company else "") + (f" ({site})" if site else "") + "."
    feature = FEATURE.get(lead.get("sector") or "", "jullie diensten en contactgegevens")
    name = lead.get("name") or "jullie zaak"
    cat = online_category(lead)
    fresh = days_between(lead.get("start") or lead.get("published"))
    g = lead.get("google") or {}

    if cat == "social":
        body = (f"Ik zag dat {name} vooral via sociale media of een boekingspagina werkt. Met een eigen website "
                f"met {feature} word je ook gevonden door wie op Google zoekt.")
    elif cat == "google_geen_web":
        reviews = g.get("reviews")
        extra = f" met {reviews} reviews" if reviews else ""
        body = (f"Ik zag dat {name} op Google staat{extra}, maar nog geen website heeft. "
                f"Wie jullie opzoekt, vindt zo geen {feature}. Daar kan ik snel iets moois voor maken.")
    elif cat == "geen_alles":
        start = "net gestart is, proficiat! " if (fresh is not None and fresh <= 90) else "nog niet online te vinden is. "
        body = (f"Ik zag dat {name} {start}Ik help zaken in de buurt om meteen gevonden te worden: "
                f"een Google-profiel en een website met {feature}.")
    elif fresh is not None and fresh <= 90 and lead.get("source") != "google":
        body = (f"Ik zag dat {name} net gestart is, proficiat! Ik help nieuwe zaken in de buurt met hun "
                f"website, sociale media en online afspraken.")
    else:
        body = "Ik help zaken in de buurt om meer klanten te halen uit hun website en Google-profiel."
    return f"{intro} {body} Mag ik je kort een voorbeeld tonen?"


def apply(state: dict, cfg) -> None:
    home = cfg.home
    for lead in state["leads"].values():
        lead["source"] = lead.get("source") or (lead.get("sources") or ["?"])[0]
        label, fit, pitch = sectors.sector_info(lead.get("sector"))
        lead["sectorLabel"] = label
        lead["fit"] = fit
        lead["pitch"] = pitch
        lead["online"] = online_category(lead)
        lead["score"], lead["priority"], lead["labels"] = score(lead, home)
        lead["opener"] = opener(lead, cfg.me)
