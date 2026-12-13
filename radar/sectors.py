"""Sectoren: indeling op basis van NACE-code, naam of Google-zoekterm, plus wat je kan voorstellen."""

from __future__ import annotations

from .util import digits, norm_text

# sleutel: (label, past bij jouw aanbod: hoog/midden/laag, wat je kan voorstellen)
SECTORS: dict[str, tuple[str, str, str]] = {
    "horeca": ("Horeca", "hoog",
               "Website met menukaart en online reserveren of bestellen zonder commissie, "
               "plus een verzorgd Google-profiel met foto's en openingsuren."),
    "beauty": ("Kappers & beauty", "hoog",
               "Website met online afspraken (minder telefoon tijdens het werk), prijslijst en Instagram-feed."),
    "retail": ("Winkels", "hoog",
               "Website met openingsuren en acties, eventueel webshop of click & collect; Google-profiel met foto's."),
    "bouw": ("Bouw & vakmannen", "hoog",
             "Website met realisaties en een offerteformulier, zodat ze gevonden worden door wie hun vak plus 'Gent' googelt."),
    "auto": ("Auto & fiets", "hoog",
             "Website met diensten, prijzen en een afspraakformulier; reviews in de kijker."),
    "zorg": ("Zorg & gezondheid", "hoog",
             "Website met online afspraken, tarieven en praktische info (bereikbaarheid, terugbetaling)."),
    "sport": ("Sport & wellness", "hoog",
              "Website met lessenrooster, online inschrijven of beurtenkaart kopen."),
    "vastgoed": ("Vastgoed", "hoog",
                 "Website met panden en contactformulier. Extra troef: virtuele staging of 3D via Hamrouni Studio."),
    "schoonmaak": ("Schoonmaak & tuin", "hoog",
                   "Website met prijsberekening of offerte-aanvraag en werkgebied; Google-profiel met reviews."),
    "onderwijs": ("Onderwijs & opvang", "midden",
                  "Website met aanbod, online inschrijven en betalen."),
    "events": ("Events, foto & creatief", "midden",
               "Portfolio-website met boekingsformulier en recente projecten."),
    "diensten": ("Zakelijke diensten", "midden",
                 "Professionele website met duidelijke diensten, afspraak boeken en LinkedIn-content."),
    "financieel": ("Financieel & verzekeringen", "midden",
                   "Website met diensten, simulaties en online afspraak boeken."),
    "transport": ("Transport & logistiek", "midden",
                  "Website met offerte-aanvraag, werkgebied en wagenpark."),
    "productie": ("Productie & ambacht", "midden",
                  "Website met producten en verkooppunten, eventueel een webshop."),
    "vzw": ("Verenigingen", "midden",
            "Website met activiteiten, inschrijvingen en lidgeld online."),
    "landbouw": ("Landbouw & hoeve", "midden",
                 "Website of kleine webshop voor hoeveverkoop en openingsuren."),
    "groothandel": ("Groothandel & import", "laag",
                    "Website met assortiment en B2B-aanvraagformulier."),
    "ict": ("IT & media", "laag",
            "Bouwen vaak zelf; eerder samenwerken of software op maat."),
    "overig": ("Overig", "midden",
               "Website plus Google-profiel, zodat klanten hen vinden."),
}

EXCLUDED = "__uitgesloten__"

# Langste prefix wint. Werkt voor NACE-BEL 2008 én 2025 (cijfers zonder punten).
_NACE_PREFIX: list[tuple[str, str]] = [
    ("01", "landbouw"), ("02", "landbouw"), ("03", "landbouw"),
    ("1071", "horeca"),
    ("35", "bouw"), ("41", "bouw"), ("42", "bouw"), ("43", "bouw"),
    ("45", "auto"), ("953", "auto"),
    ("46", "groothandel"),
    ("47", "retail"), ("4773", "zorg"), ("4774", "zorg"),
    ("49", "transport"), ("50", "transport"), ("51", "transport"), ("52", "transport"), ("53", "transport"),
    ("55", "horeca"), ("56", "horeca"),
    ("58", "ict"), ("59", "events"), ("60", "ict"), ("61", "ict"), ("62", "ict"), ("63", "ict"),
    ("64", "financieel"), ("65", "financieel"), ("66", "financieel"),
    ("68", "vastgoed"),
    ("69", "diensten"), ("70", "diensten"), ("71", "diensten"), ("72", "diensten"), ("73", "diensten"),
    ("74", "diensten"), ("741", "events"), ("742", "events"),
    ("75", "zorg"),
    ("77", "diensten"), ("78", "diensten"), ("79", "diensten"), ("80", "diensten"),
    ("81", "schoonmaak"),
    ("82", "diensten"), ("823", "events"),
    ("85", "onderwijs"), ("8551", "sport"),
    ("86", "zorg"), ("87", "zorg"), ("88", "zorg"),
    ("90", "events"), ("91", "events"), ("92", "overig"),
    ("93", "sport"),
    ("94", "vzw"),
    ("95", "retail"),
    ("96", "beauty"), ("9601", "schoonmaak"), ("961", "schoonmaak"), ("9603", "diensten"),
    ("963", "diensten"), ("9604", "sport"),
]
_NACE_PREFIX.sort(key=lambda kv: -len(kv[0]))

_NAME_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("horeca", ("frituur", "friet", "snack", "resto", "restaurant", "bistro", "brasserie", "cafe", "eetcafe",
                "pizz", "sushi", "kebab", "burger", "bakker", "boulanger", "patisserie", "koffie", "coffee",
                "food", "traiteur", "catering", "tearoom", "gelato", "ijssalon", "wok", "grill", "tapas",
                "eethuis", "lunch", "bagel", "bakery", "pasta", "kitchen", "keuken van")),
    ("beauty", ("kapsalon", "kapper", "coiff", "hair", "barber", "beauty", "schoonheid", "nail", "nagel",
                "lash", "wimper", "brow", "tattoo", "piercing", "massage", "wellness", "esthetiek",
                "skin", "make up", "makeup", "spa ")),
    ("bouw", ("bouw", "renovat", "construct", "dakwerk", "daken", "elektr", "electr", "sanitair", "loodgiet",
              "verwarming", "hvac", "schilder", "painting", "tegel", "vloer", "schrijnwerk", "timmer",
              "ramen", "isolatie", "zonnepan", "solar", "warmtepomp", "installat", "afbraak", "grondwerk",
              "aannem", "badkamer", "keukens")),
    ("auto", ("garage", "auto", "cars", "carrosserie", "banden", "motor", "fiets", "bike", "velo")),
    ("zorg", ("kine", "physio", "fysio", "osteo", "tandarts", "dental", "dokter", "medisch", "medical",
              "huisarts", "apotheek", "pharma", "verpleg", "thuiszorg", "psycholo", "therap", "podolog",
              "logoped", "dietist", "dierenarts", "veterin")),
    ("sport", ("fitness", "gym", "yoga", "pilates", "sport", "crossfit", "dans", "dance", "boxing",
               "personal train")),
    ("vastgoed", ("immo", "vastgoed", "real estate", "realty", "properties", "makelaar", "syndic")),
    ("schoonmaak", ("clean", "schoonmaak", "poets", "glazenwas", "tuin", "garden", "groenwerk")),
    ("transport", ("transport", "logist", "koerier", "courier", "taxi", "verhuis", "moving", "express",
                   "delivery")),
    ("events", ("event", "foto", "photo", "studio", "design", "media", "film", "video", "music",
                "muziek", "creative", "creatief", "print")),
    ("onderwijs", ("school", "academy", "academie", "opleiding", "training", "bijles", "tutor",
                   "kinderopvang", "creche", "rijschool")),
    ("ict", ("software", "digital", "tech", "web", "data", "cloud", "cyber", "app ", "ict", " it ")),
    ("financieel", ("financ", "verzeker", "insur", "krediet", "credit", "boekhoud", "accountan",
                    "fiscal", "tax")),
    ("retail", ("shop", "store", "winkel", "boetiek", "boutique", "fashion", "mode", "juwel", "bloem",
                "flower", "optiek", "opticien", "slager", "beenhouw", "kaas", "wijn", "wine", "dranken",
                "market", "markt")),
    ("diensten", ("consult", "advies", "advice", "services", "solutions", "management", "partners",
                  "juridisch", "advocat", "law", "notaris", "architect", "ingenieur", "engineering",
                  "marketing", "recruit", "interim", "vertaal")),
]

_LEGAL_SHORT = [
    ("besloten vennootschap", "BV"), ("naamloze vennootschap", "NV"), ("cooperatieve vennootschap", "CV"),
    ("commanditaire vennootschap", "CommV"), ("vennootschap onder firma", "VOF"),
    ("vereniging zonder winstoogmerk", "VZW"), ("internationale vereniging", "IVZW"),
    ("private stichting", "Stichting"), ("stichting", "Stichting"), ("maatschap", "Maatschap"),
    ("europese vennootschap", "SE"), ("buitenlandse", "Buitenlands"),
]


def legal_short(description: str | None) -> str:
    if not description:
        return ""
    text = norm_text(description)
    for needle, short in _LEGAL_SHORT:
        if needle in text:
            return short
    return description.strip()


def sector_from_nace(codes: list[str]) -> str | None:
    for code in codes:
        d = digits(code)
        if not d:
            continue
        for prefix, sector in _NACE_PREFIX:
            if d.startswith(prefix):
                return sector
    return None


def sector_from_name(name: str | None) -> str:
    text = f" {norm_text(name)} "
    for sector, words in _NAME_KEYWORDS:
        if any(w in text for w in words):
            return sector
    return "overig"


def sector_info(key: str | None) -> tuple[str, str, str]:
    return SECTORS.get(key or "overig", SECTORS["overig"])


def exclusion_reason(cfg, name: str | None, nace_codes: list[str], legal_desc: str | None) -> str | None:
    """Geeft een reden terug als deze zaak niet op je radar hoort, anders None."""
    ex = cfg.exclude
    nace_prefixes = [digits(p) for p in ex.get("nace", []) if digits(p)]
    main = [digits(c) for c in nace_codes[:1] if digits(c)]
    for code in main:
        for prefix in nace_prefixes:
            if code.startswith(prefix):
                return f"activiteit {code}"
    text = norm_text(name)
    for word in ex.get("naam_bevat", []):
        if norm_text(word) and norm_text(word) in text:
            return f"naam bevat '{word}'"
    legal = (legal_desc or "").lower()
    for word in ex.get("rechtsvorm_bevat", []):
        if word and word.lower() in legal:
            return f"rechtsvorm '{legal_desc}'"
    return None
