"""Bouwt de web-app (map site_build/) die GitHub Pages online zet."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from .crypto import encrypt_json
from .util import env, now_iso, today

PUBLIC_FIELDS = (
    "id", "kind", "source", "sources", "name", "legal", "kboNr", "estNr", "start", "published", "pdf", "act",
    "address", "postcode", "city", "lat", "lng", "approx", "sab", "sector", "sectorLabel", "fit", "activity",
    "nace", "contact", "website", "score", "priority", "labels", "pitch", "opener", "online", "firstSeen",
    "lastSeen", "zone", "term",
)
GOOGLE_FIELDS = ("status", "placeId", "mapsUrl", "phone", "reviews", "rating", "type", "checked", "match",
                 "businessStatus")


def public_lead(lead: dict) -> dict:
    out = {k: lead[k] for k in PUBLIC_FIELDS if lead.get(k) not in (None, "", [], {})}
    g = lead.get("google")
    if g:
        out["google"] = {k: g[k] for k in GOOGLE_FIELDS if g.get(k) not in (None, "")}
    if out.get("contact"):
        out["contact"] = {k: v for k, v in out["contact"].items() if v}
        if not out["contact"]:
            out.pop("contact")
    return out


def site_payload(cfg, state: dict) -> dict:
    month = today().strftime("%Y-%m")
    leads = [public_lead(l) for l in state["leads"].values()]
    leads.sort(key=lambda l: (-(l.get("score") or 0), l.get("name") or ""))
    runs = state.get("runs") or []
    gs = state.get("google_scan") or {}
    return {
        "meta": {
            "generated": now_iso(),
            "runDate": state.get("lastScanDate") or today().isoformat(),
            "area": cfg.area_name,
            "home": cfg.home,
            "me": cfg.me,
            "places": [{"pc": pc, "name": p["naam"], "lat": p["lat"], "lng": p["lng"]}
                       for pc, p in cfg.postcodes.items() if p.get("lat")],
            "budget": {"month": month, "used": int((state.get("usage", {}).get(month) or {}).get("text_search", 0)),
                       "limit": int(cfg.google.get("maandlimiet", 900))},
            "scan": {"cursor": len(gs["done"]) if "done" in gs else gs.get("cursor", 0),
                     "total": gs.get("total", 0), "cycle": gs.get("cycle", 1), "next": gs.get("next")},
            "lastRun": runs[-1] if runs else None,
            "kbo": state.get("kbo"),
        },
        "leads": leads,
    }


def build(root: Path, cfg, state: dict, password: str | None, out: Path | None = None) -> Path:
    out = out or (root / "site_build")
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    src = root / "site"
    for item in src.iterdir():
        if item.is_file():
            shutil.copy2(item, out / item.name)
    (out / ".nojekyll").write_text("", encoding="utf-8")

    payload = site_payload(cfg, state)
    config = {
        "mapsKey": env("GOOGLE_MAPS_BROWSER_KEY", ""),
        "mapId": env("GOOGLE_MAP_ID", "DEMO_MAP_ID"),
        "repo": env("GITHUB_REPOSITORY", ""),
        "branch": env("GITHUB_REF_NAME", "main"),
        "workflow": "scan.yml",
        "plain": not password,
    }
    if password:
        (out / "data.enc.json").write_text(json.dumps(encrypt_json(payload, password)), encoding="utf-8")
    else:
        (out / "data.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    (out / "config.json").write_text(json.dumps(config, indent=1), encoding="utf-8")
    return out
