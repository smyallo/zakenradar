"""Voorbeelddata (fictieve zaken) om de app te bekijken zonder sleutels of scan."""

from __future__ import annotations

import json
import random
from datetime import timedelta
from pathlib import Path

from . import scoring
from .util import today

# naam, sector, bron, online-situatie, postcode, straat, soort, activiteit
SAMPLES = [
    ("Brasserie Kompas & Kroon", "horeca", "kbo", "geen", "9040", "Antwerpsesteenweg", "nieuw", "Eetgelegenheden met volledige bediening"),
    ("Studio Lindewei", "beauty", "kbo", "gprof", "9000", "Sint-Pietersnieuwstraat", "nieuw", "Haarverzorging"),
    ("Velours Nails & Brows", "beauty", "staatsblad", "social", "9050", "Brusselsesteenweg", "oprichting", ""),
    ("Dakwerken Oostwind", "bouw", "kbo", "geen", "9041", "Oostakkerdorp", "nieuw", "Dakwerkzaamheden"),
    ("Renovaties Kantelpunt", "bouw", "kbo", "gprof", "9032", "Wondelgemstraat", "nieuw", "Algemene bouw van residentiële gebouwen"),
    ("Kinepraktijk Beweegwijs", "zorg", "kbo", "geen", "9820", "Hundelgemsesteenweg", "nieuw", "Activiteiten van kinesitherapeuten"),
    ("Bakkerij Korenzolder", "horeca", "kbo", "gprof", "9070", "Dendermondsesteenweg", "vestiging", "Ambachtelijke vervaardiging van brood"),
    ("Fietsatelier Spaak & Ketting", "auto", "staatsblad", "platform", "9000", "Kortrijksepoortstraat", "oprichting", ""),
    ("Immo Vierkante Meter", "vastgoed", "kbo", "web", "9051", "Kortrijksesteenweg", "nieuw", "Bemiddeling bij aankoop en verkoop van onroerend goed"),
    ("Coaching Kompasroos", "onderwijs", "staatsblad", "social", "9030", "Brugsesteenweg", "oprichting", ""),
    ("Poetsdienst Glans", "schoonmaak", "kbo", "geen", "9080", "Bosdreef", "nieuw", "Algemene reiniging van gebouwen"),
    ("Garage Remlicht", "auto", "kbo", "gprof", "9940", "Hoogstraat", "nieuw", "Algemeen onderhoud en reparatie van auto's"),
    ("Koffiebar Tweede Kop", "horeca", "kbo", "gprof_new", "9000", "Vlaanderenstraat", "vestiging", "Cafés en bars"),
    ("Yoga Ademruimte", "sport", "kbo", "platform", "9052", "Grote Steenweg-Noord", "nieuw", "Activiteiten van fitnesscentra"),
    ("Fotostudio Diafragma", "events", "kbo", "web", "9000", "Overpoortstraat", "nieuw", "Fotografie"),
    ("Tegelwerken Mozaiek Plus", "bouw", "staatsblad", "geen", "9031", "Drongensesteenweg", "oprichting", ""),
    ("Boekhoudkantoor Balanspunt", "financieel", "kbo", "gprof", "9840", "Kerkstraat", "nieuw", "Boekhouding en boekhoudkundige controle"),
    ("Traiteur Feestbord", "horeca", "staatsblad", "geen", "9090", "Brusselsesteenweg", "oprichting", ""),
    ("Barbershop Scheermes", "beauty", "kbo", "social", "9040", "Dampoortstraat", "nieuw", "Haarverzorging"),
    ("Tuinwerken Groenvinger", "schoonmaak", "staatsblad", "gprof", "9830", "Kortrijksesteenweg", "verhuisd", ""),
    ("Frituur Pompelmoes", "horeca", "google", "gprof", "9000", "Wolterslaan", "google", "Snackbar"),
    ("Kapsalon Haarlijn Noord", "beauty", "google", "gprof", "9032", "Botestraat", "google", "Kapsalon"),
    ("Nagelatelier Parelmoer", "beauty", "google", "social", "9050", "Ledebergplein", "google", "Nagelsalon"),
    ("Slagerij Vleeshoeve Vandemaele", "retail", "google", "gprof", "9041", "Edgard Tinelstraat", "google", "Slagerij"),
    ("Pizzeria Fornello Gent", "horeca", "google", "platform", "9000", "Steendam", "google", "Pizzarestaurant"),
    ("Loodgieterij Druppelvrij", "bouw", "google", "gprof_sab", "9070", "", "google", "Loodgieter"),
    ("Elektro Stroomlijn", "bouw", "google", "gprof_sab", "9080", "", "google", "Elektricien"),
    ("Bloemenhuis Klaproos", "retail", "google", "gprof", "9820", "Hoogstraat", "google", "Bloemist"),
    ("Snackbar De Rotonde", "horeca", "google", "gprof", "9940", "Langerbruggestraat", "google", "Snackbar"),
    ("Tattoo Inktvis", "beauty", "google", "social", "9000", "Sint-Jacobsnieuwstraat", "google", "Tattooshop"),
    ("Dansschool Pasdeux", "sport", "google", "gprof", "9030", "Pieter Pauwelslaan", "google", "Dansschool"),
    ("Carrosserie Deukvrij", "auto", "google", "gprof", "9050", "Hundelgemsesteenweg", "google", "Carrosserie"),
    ("Kleermakerij Naald & Draad", "retail", "google", "gprof", "9000", "Tolhuislaan", "google", "Kleermaker"),
    ("Osteopathie Rugwind", "zorg", "google", "platform", "9051", "Putkapelstraat", "google", "Osteopaat"),
    ("Broodjeszaak Het Smulpaleis Noord", "horeca", "google", "gprof", "9042", "Sint-Kruis-Winkeldorp", "google", "Broodjeszaak"),
    ("Glazenwasser Helderzicht", "schoonmaak", "google", "gprof_sab", "9090", "", "google", "Glazenwasser"),
    ("Rijschool Spiegel Sein", "onderwijs", "google", "gprof", "9040", "Victor Braeckmanlaan", "google", "Rijschool"),
    ("Dierenwinkel Snuffel", "retail", "google", "gprof", "9920", "Kerkstraat", "google", "Dierenwinkel"),
]


def build_demo_state(cfg) -> dict:
    rnd = random.Random(42)
    t = today()
    leads = {}
    for i, (name, sector, source, online, pc, street, kind, activity) in enumerate(SAMPLES):
        place = cfg.postcodes.get(pc) or next(iter(cfg.postcodes.values()))
        lat = place["lat"] + rnd.uniform(-0.007, 0.007)
        lng = place["lng"] + rnd.uniform(-0.011, 0.011)
        number = rnd.randint(2, 180)
        city = place["naam"].split(",")[0]
        days = rnd.choice([1, 2, 3, 5, 6, 9, 12, 16, 21, 27, 34, 41])
        first_seen = (t - timedelta(days=0 if i % 3 == 0 else rnd.choice([7, 14, 21]))).isoformat()
        lead = {
            "id": f"demo:{i}",
            "kind": kind,
            "source": source,
            "sources": [source],
            "name": name,
            "address": f"{street} {number}, {pc} {city}" if street else f"Werkgebied {city}",
            "street": street,
            "postcode": pc,
            "city": city,
            "lat": lat,
            "lng": lng,
            "approx": not street,
            "sab": online.endswith("_sab"),
            "sector": sector,
            "activity": activity,
            "firstSeen": first_seen,
            "lastSeen": t.isoformat(),
        }
        if source == "kbo":
            lead.update({"kboNr": f"0000.{100 + i:03d}.{rnd.randint(100, 999)}", "legal": rnd.choice(["BV", "BV", "CommV", "NV"]),
                         "start": (t - timedelta(days=days)).isoformat(),
                         "nace": [{"code": "00.000", "desc": activity, "main": True}] if activity else []})
        elif source == "staatsblad":
            lead.update({"kboNr": f"0000.{200 + i:03d}.{rnd.randint(100, 999)}", "legal": "BV",
                         "published": (t - timedelta(days=days)).isoformat(),
                         "act": "Rubriek oprichting (nieuwe rechtspersoon, opening bijkantoor, enz...)"
                         if kind == "oprichting" else "Maatschappelijke zetel"})
        if online == "geen":
            lead["google"] = {"status": "geen", "checked": t.isoformat()}
            lead["website"] = {"status": "geen", "url": None, "from": "google"}
        else:
            reviews = rnd.choice([0, 2, 3]) if online in ("gprof_new",) else rnd.choice([4, 9, 17, 26, 48, 112])
            lead["google"] = {"status": "profiel", "placeId": None, "mapsUrl": None, "reviews": reviews,
                              "rating": round(rnd.uniform(4.0, 4.9), 1), "phone": f"09 {rnd.randint(200, 399)} {rnd.randint(10, 99)} {rnd.randint(10, 99)}",
                              "checked": t.isoformat()}
            if online == "social":
                lead["website"] = {"status": "social", "url": "https://www.instagram.com/", "from": "google"}
            elif online == "platform":
                lead["website"] = {"status": "platform", "url": "https://www.fresha.com/", "from": "google"}
            elif online == "web":
                lead["website"] = {"status": "eigen", "url": "https://voorbeeld.be", "from": "google"}
            else:
                lead["website"] = {"status": "geen", "url": None, "from": "google"}
        leads[lead["id"]] = lead
    state = {"leads": leads, "lastScanDate": t.isoformat(), "usage": {t.strftime("%Y-%m"): {"text_search": 312}},
             "google_scan": {"cursor": 214, "total": len(cfg.search_terms) * len(cfg.zones), "cycle": 1},
             "runs": [{"at": f"{t.isoformat()}T06:24:00+01:00", "parts": ["google", "kbo", "staatsblad"],
                       "stats": {"nieuw_kbo": 6, "nieuw_staatsblad": 3, "nieuw_google": 5, "google_gecheckt": 14,
                                 "google_gevonden": 6},
                       "notes": {"kbo": "voorbeeld: 412 nieuwe vennootschappen in België, 9 in jouw gebied",
                                 "staatsblad": "voorbeeld: 5 dagen, 5.870 publicaties bekeken, 4 in jouw gebied",
                                 "google": "voorbeeld: 96 oproepen deze scan, 312 van 900 deze maand"}}]}
    scoring.apply(state, cfg)
    return state


DEMO_CRM = {"demo:1": {"s": "te_bezoeken", "n": "Langsgaan dinsdag na 14u", "t": 1},
            "demo:20": {"s": "gesproken", "n": "Eigenaar positief, wil prijs voor menu-website", "f": "", "t": 1},
            "demo:6": {"s": "interesse", "n": "", "t": 1}}


def standalone_html(root: Path, payload: dict) -> str:
    html = (root / "site" / "index.html").read_text(encoding="utf-8")
    blob = json.dumps({"config": {"demo": True}, "data": payload, "crm": DEMO_CRM}, ensure_ascii=False)
    blob = blob.replace("</", "<\\/")
    marker = "<!--DEMO-DATA-->"
    if marker not in html:
        raise RuntimeError("site/index.html mist de <!--DEMO-DATA--> markering")
    return html.replace(marker, f"<script>window.RADAR_DEMO={blob};</script>", 1)
