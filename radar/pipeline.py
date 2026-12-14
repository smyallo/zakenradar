"""De scan: bronnen ophalen, samenvoegen, op Google checken, scoren en de app bijwerken."""

from __future__ import annotations

import os
from datetime import timedelta
from pathlib import Path

from . import geocode, google, kbo, matching, scoring, site, staatsblad, store
from .util import days_between, env, github_summary, http_session, log, now_iso, today

ALL_PARTS = ("kbo", "staatsblad", "google")
ACTIVE_CRM = {"te_bezoeken", "bezocht", "gesproken", "interesse", "offerte", "klant", "niet_relevant",
              "geen_interesse"}


def parse_parts(text: str | None) -> set[str]:
    text = (text or "alles").lower().replace(" ", "")
    if text in ("", "alles", "all"):
        return set(ALL_PARTS)
    if text in ("site", "enkel-site", "geen"):
        return set()
    return {p for p in text.split(",") if p in ALL_PARTS}


# ───────────────────────────── samenvoegen ─────────────────────────────

def _reset_location(lead: dict) -> None:
    for key in ("lat", "lng", "approx", "geoSource", "google", "googleWebsite", "website"):
        lead.pop(key, None)


def merge(state: dict, candidates: list[dict], today_s: str) -> int:
    leads = state["leads"]
    by_ent: dict[str, str] = {}
    for lid, lead in leads.items():
        if lead.get("ent"):
            by_ent.setdefault(lead["ent"], lid)
    new = 0
    for cand in candidates:
        target = cand["id"] if cand["id"] in leads else None
        if not target and cand.get("ent") in by_ent:
            other = leads[by_ent[cand["ent"]]]
            if not (cand.get("est") and other.get("est") and cand["est"] != other["est"]):
                target = by_ent[cand["ent"]]
        if not target:
            cand["firstSeen"] = cand["lastSeen"] = today_s
            leads[cand["id"]] = cand
            if cand.get("ent"):
                by_ent.setdefault(cand["ent"], cand["id"])
            new += 1
            continue

        old = leads[target]
        cand_kbo = "kbo" in cand["sources"]
        old_kbo = "kbo" in old.get("sources", [])
        moved = cand_kbo and not old_kbo and (cand.get("postcode"), cand.get("street")) != (
            old.get("postcode"), old.get("street"))
        for key, value in cand.items():
            if key in ("id", "sources") or value in (None, "", [], {}):
                continue
            if old_kbo and not cand_kbo and key in ("name", "names", "kind", "sector", "address", "street",
                                                    "houseNumber", "postcode", "city", "legal", "legalDesc"):
                continue  # KBO-gegevens zijn vollediger dan die uit het Staatsblad
            old[key] = value
        old["sources"] = sorted(set(old.get("sources", [])) | set(cand["sources"]))
        old["lastSeen"] = today_s
        if moved:
            _reset_location(old)
    return new


def resolve_website(lead: dict) -> None:
    """Website uit Google, anders uit de KBO; None als we het (nog) niet weten."""
    g_web = lead.get("googleWebsite")
    kbo_web = (lead.get("contact") or {}).get("web")
    checked = bool((lead.get("google") or {}).get("checked"))
    web = google.classify_website(g_web) if g_web else None
    if (not web or web["status"] != "eigen") and kbo_web:
        kweb = google.classify_website(kbo_web)
        if not web or kweb["status"] == "eigen":
            web = {**kweb, "from": "kbo"}
    if web and "from" not in web:
        web["from"] = "google"
    if not web and checked:
        web = {"status": "geen", "url": None, "from": "google"}
    lead["website"] = web


# ───────────────────────────── Google ─────────────────────────────

def check_registry_leads(state: dict, places: google.Places, cfg, stats: dict) -> None:
    recheck = int(cfg.google.get("opnieuw_checken_na_dagen", 30))
    fresh, again = [], []
    for lead in state["leads"].values():
        if not ({"kbo", "staatsblad"} & set(lead.get("sources", []))):
            continue
        g = lead.get("google") or {}
        if not g.get("checked"):
            fresh.append(lead)
            continue
        if (lead.get("website") or {}).get("status") == "eigen" or int(g.get("checks", 1)) >= 3:
            continue  # heeft al een site, of al drie keer gecheckt
        age, since = days_between(lead.get("firstSeen")), days_between(g["checked"])
        if age is not None and age <= 120 and since is not None and since >= recheck:
            again.append(lead)
    fresh.sort(key=lambda l: l.get("firstSeen") or "", reverse=True)
    again.sort(key=lambda l: (l.get("google") or {}).get("checked") or "")

    for lead in fresh + again:
        if places.budget.remaining() <= 0:
            break
        if lead.get("lat") is not None and not lead.get("approx"):
            bias = (lead["lat"], lead["lng"], 300.0)
        else:
            pc = cfg.postcodes.get(lead.get("postcode") or "") or {}
            bias = (pc["lat"], pc["lng"], 2500.0) if pc.get("lat") else None
        previous = int((lead.get("google") or {}).get("checks", 0))
        names = (lead.get("names") or [lead.get("name")])[: 1 if previous else 2]
        match, query = None, ""
        for name in names:
            if not name or places.budget.remaining() <= 0:
                continue
            query = f"{name}, {lead.get('address', '')}".strip(", ")
            try:
                results, _ = places.search(query, bias=bias, page_size=5)
            except google.BudgetExceeded:
                break
            match = matching.best_match(lead, results)
            if match:
                break
        if not query:
            continue
        stats["google_gecheckt"] += 1
        if match:
            place, _score, reason = match
            lead["google"] = {**google.google_block(place), "match": reason, "checks": previous + 1}
            lead["googleWebsite"] = place.get("website")
            if lead.get("lat") is None and place.get("lat") is not None:
                lead.update({"lat": place["lat"], "lng": place["lng"], "approx": False, "geoSource": "google"})
            stats["google_gevonden"] += 1
        else:
            lead["google"] = {"status": "geen", "checked": today().isoformat(), "query": query,
                              "checks": previous + 1}
            lead["googleWebsite"] = None
        resolve_website(lead)


def area_scan(state: dict, places: google.Places, cfg, stats: dict) -> None:
    combos = [(term, sector, zone) for term, sector in cfg.search_terms for zone in cfg.zones]
    if not combos:
        return
    leads = state["leads"]
    area = set(cfg.postcodes)
    gs = state.setdefault("google_scan", {})
    gs["cycle"] = int(gs.get("cycle", 1))
    # Voortgang per zoekterm en wijk (niet per positie): zo mag de volgorde in config.yaml
    # veranderen en mogen er zoektermen bijkomen zonder dat er iets overgeslagen wordt.
    keys = [combo_key(term, zone) for term, _sector, zone in combos]
    valid = set(keys)
    done = {k for k in (gs.get("done") or []) if k in valid}
    if len(done) >= len(keys):
        done = set()
        gs["cycle"] += 1
    index = {(l.get("google") or {}).get("placeId"): lid for lid, l in leads.items()
             if (l.get("google") or {}).get("placeId")}
    today_s = today().isoformat()
    cap = int(cfg.google.get("gebiedsscan_per_scan", 150))
    reserve = int(cfg.google.get("reserve_nieuwe_zaken", 250))
    first_call = places.budget.run

    def allowed() -> bool:
        return (places.budget.run - first_call) < cap and \
            places.budget.used_month < places.budget.monthly_limit - reserve

    try:
        for key, (term, sector, zone) in zip(keys, combos):
            if key in done:
                continue
            if not allowed():
                break
            token = None
            for _ in range(int(cfg.google.get("max_paginas", 3))):
                if not allowed():
                    raise google.BudgetExceeded()
                results, token = places.search(term, rect=(zone.sw, zone.ne), page_size=20, page_token=token,
                                               include_sab=True)
                for place in results:
                    _handle_place(place, term, sector, zone, leads, index, area, cfg, stats, today_s)
                if not token:
                    break
            done.add(key)
            stats["zoekopdrachten"] += 1
    except google.BudgetExceeded:
        pass
    if len(done) >= len(keys):  # ronde rond: de volgende scan begint weer bovenaan
        done = set()
        gs["cycle"] += 1
    gs["done"] = [k for k in keys if k in done]
    gs["total"] = len(keys)
    gs["next"] = next((term for key, (term, _s, _z) in zip(keys, combos) if key not in done), None)
    gs.pop("cursor", None)


def combo_key(term: str, zone) -> str:
    return f"{term}|{zone.name}"


def _handle_place(place, term, sector, zone, leads, index, area, cfg, stats, today_s) -> None:
    if place.get("businessStatus") == "CLOSED_PERMANENTLY" or not place.get("placeId"):
        return
    stats["google_bekeken"] += 1
    pid = place["placeId"]
    if pid in index:
        lead = leads[index[pid]]
        match = (lead.get("google") or {}).get("match")
        lead["google"] = {**google.google_block(place), **({"match": match} if match else {})}
        lead["googleWebsite"] = place.get("website")
        lead["lastSeen"] = today_s
        resolve_website(lead)
        return
    pc = place.get("postcode")
    if pc not in area and not (place.get("sab") and not pc):
        return
    web = google.classify_website(place.get("website"))
    if web["status"] == "eigen":
        stats["met_website"] += 1
        return
    has_point = place.get("lat") is not None
    lead = {
        "id": f"gp:{pid}",
        "kind": "google",
        "source": "google",
        "sources": ["google"],
        "name": place.get("name") or term,
        "names": [place.get("name")],
        "address": place.get("address") or f"Werkgebied {zone.name}",
        "postcode": pc,
        "city": cfg.place_name(pc),
        "lat": place["lat"] if has_point else zone.center[0],
        "lng": place["lng"] if has_point else zone.center[1],
        "approx": not has_point,
        "geoSource": "google" if has_point else "zone",
        "sab": bool(place.get("sab")),
        "sector": sector,
        "activity": place.get("typeLabel") or term,
        "google": google.google_block(place),
        "googleWebsite": place.get("website"),
        "website": {**web, "from": "google"},
        "term": term,
        "zone": zone.name,
        "firstSeen": today_s,
        "lastSeen": today_s,
    }
    leads[lead["id"]] = lead
    index[pid] = lead["id"]
    stats["nieuw_google"] += 1


# ───────────────────────────── opruimen ─────────────────────────────

def prune(state: dict, cfg, crm: dict) -> int:
    keep_reg = int(cfg.keep.get("nieuwe_zaken_dagen", 365))
    keep_g = int(cfg.keep.get("google_niet_meer_gezien_dagen", 100))
    active = {lid for lid, v in (crm or {}).items() if (v or {}).get("s") in ACTIVE_CRM}
    removed = 0
    for lid, lead in list(state["leads"].items()):
        if lid in active:
            continue
        if set(lead.get("sources", [])) == {"google"}:
            age = days_between(lead.get("lastSeen"))
            limit = keep_g
        else:
            age = days_between(lead.get("firstSeen"))
            limit = keep_reg
        if age is not None and age > limit:
            del state["leads"][lid]
            removed += 1
    return removed


# ───────────────────────────── alles samen ─────────────────────────────

def run_scan(root: Path, cfg, parts: set[str]) -> dict:
    password = env("RADAR_PASSWORD")
    if os.environ.get("GITHUB_ACTIONS") and not password:
        raise SystemExit("RADAR_PASSWORD ontbreekt. Voeg het toe onder Settings → Secrets → Actions (zie README).")
    state = store.load_state(root, password)
    crm = store.load_crm(root, password)
    session = http_session(env("CONTACT_EMAIL"))
    today_s = today().isoformat()
    stats = {k: 0 for k in ("nieuw_kbo", "nieuw_staatsblad", "nieuw_google", "google_gecheckt", "google_gevonden",
                            "google_bekeken", "met_website", "zoekopdrachten", "verwijderd")}
    notes: dict[str, str] = {}

    if "kbo" in parts and cfg.kbo.get("aan", True):
        zip_path, how = kbo.obtain_zip(root, root / ".cache" / "kbo", session)
        notes["kbo"] = how
        if zip_path:
            cutoff = today() - timedelta(days=int(cfg.kbo.get("dagen_terug", 45)))
            log.info("KBO: %s lezen (nieuw sinds %s)…", zip_path.name, cutoff)
            leads, kstats = kbo.extract_leads(zip_path, cfg, cutoff)
            stats["nieuw_kbo"] = merge(state, leads, today_s)
            notes["kbo"] += (f" · {kstats.get('vennootschappen_recent', 0)} nieuwe vennootschappen en "
                             f"{kstats.get('vestigingen_recent', 0)} vestigingen in België, "
                             f"{kstats.get('in_jouw_gebied', 0)} in jouw gebied")
            state["kbo"] = {"bestand": zip_path.name, "datum": today_s}
        else:
            log.info("KBO overgeslagen: %s", how)

    if "staatsblad" in parts and not cfg.staatsblad.get("aan", False):
        notes["staatsblad"] = "uitgeschakeld (de KBO is de officiële bron)"
    if "staatsblad" in parts and cfg.staatsblad.get("aan", False):
        leads, sstats = staatsblad.collect(session, state, cfg)
        stats["nieuw_staatsblad"] = merge(state, leads, today_s)
        notes["staatsblad"] = (f"{sstats['dagen']} dagen, {sstats['publicaties']} publicaties bekeken, "
                               f"{sstats['in_jouw_gebied']} in jouw gebied")
        if sstats.get("fout"):
            notes["staatsblad"] += f" · probleem: {sstats['fout']}"

    gstats = geocode.fill_coordinates(state, cfg, session)
    log.info("Adressen: %s", gstats)

    key = env("GOOGLE_PLACES_KEY")
    if "google" in parts and cfg.google.get("aan", True):
        if not key:
            notes["google"] = "geen GOOGLE_PLACES_KEY ingesteld"
        else:
            budget = google.Budget(state, int(cfg.google.get("maandlimiet", 900)),
                                   int(cfg.google.get("max_per_scan", 300)))
            places = google.Places(key, budget, session)
            try:
                if cfg.google.get("check_nieuwe_zaken", True):
                    check_registry_leads(state, places, cfg, stats)
                if cfg.google.get("gebiedsscan", True):
                    area_scan(state, places, cfg, stats)
                notes["google"] = (f"{budget.run} oproepen deze scan, {budget.used_month} van "
                                   f"{budget.monthly_limit} deze maand")
            except google.GoogleAuthError as exc:
                notes["google"] = "Google weigert de sleutel (controleer API en beperkingen)"
                log.error("Google-sleutel geweigerd: %s", exc)

    for lead in state["leads"].values():
        if lead.get("google") and "website" not in lead:
            resolve_website(lead)
        elif (lead.get("contact") or {}).get("web") and not lead.get("website"):
            resolve_website(lead)
    stats["verwijderd"] = prune(state, cfg, crm)
    scoring.apply(state, cfg)

    if parts:
        state["lastScanDate"] = today_s
    run = {"at": now_iso(), "parts": sorted(parts), "stats": stats, "notes": notes}
    state["runs"] = (state.get("runs") or [])[-29:] + [run]
    store.save_state(root, state, password)
    site.build(root, cfg, state, password)
    _summary(state, run, cfg)
    return run


def _summary(state: dict, run: dict, cfg) -> None:
    s = run["stats"]
    leads = state["leads"].values()
    top = sum(1 for l in leads if l.get("priority") == "top")
    lines = [
        f"## Zakenradar · scan van {today().strftime('%d-%m-%Y')}",
        "",
        f"- **Nieuw op je radar:** {s['nieuw_kbo'] + s['nieuw_staatsblad'] + s['nieuw_google']} "
        f"(KBO {s['nieuw_kbo']}, Staatsblad {s['nieuw_staatsblad']}, Google {s['nieuw_google']})",
        f"- **Top-kansen in totaal:** {top} van {len(state['leads'])} zaken",
        f"- **Google:** {s['google_gecheckt']} nieuwe zaken gecheckt, {s['google_gevonden']} hadden al een profiel",
    ]
    for key, label in (("kbo", "KBO"), ("staatsblad", "Staatsblad"), ("google", "Google-budget")):
        if run["notes"].get(key):
            lines.append(f"- **{label}:** {run['notes'][key]}")
    text = "\n".join(lines)
    log.info("\n%s", text)
    github_summary(text)
