"""Opdrachten:

  python -m radar scan [--onderdelen alles|kbo,staatsblad,google]
  python -m radar site            bouwt enkel de web-app opnieuw
  python -m radar demo            web-app met fictieve voorbeeldzaken (geen sleutels nodig)
  python -m radar serve           bekijk de web-app op http://localhost:8000
  python -m radar check           controleert je instellingen en sleutels
  python -m radar kbo-bestanden   toont welke bestanden op de KBO-server staan
"""

from __future__ import annotations

import argparse
import functools
import http.server
import sys
from pathlib import Path

from . import demo, pipeline, site, store
from .config import load_config
from .util import env, load_env_file, setup_logging

ROOT = Path(__file__).resolve().parent.parent


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="radar", description="Zakenradar")
    parser.add_argument("opdracht", choices=["scan", "site", "demo", "serve", "check", "kbo-bestanden"])
    parser.add_argument("--onderdelen", default="alles", help="alles, of bv. kbo,staatsblad,google")
    parser.add_argument("--poort", type=int, default=8000)
    parser.add_argument("--html", help="demo: schrijf ook één los HTML-bestand met de voorbeelddata")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)

    setup_logging(args.verbose)
    load_env_file(ROOT / ".env")
    cfg = load_config(ROOT)

    if args.opdracht == "scan":
        pipeline.run_scan(ROOT, cfg, pipeline.parse_parts(args.onderdelen))
    elif args.opdracht == "site":
        password = env("RADAR_PASSWORD")
        state = store.load_state(ROOT, password)
        site.build(ROOT, cfg, state, password)
        print("Web-app gebouwd in site_build/")
    elif args.opdracht == "demo":
        state = demo.build_demo_state(cfg)
        out = site.build(ROOT, cfg, state, None)
        print(f"Demo gebouwd in {out}/ – bekijk met: python -m radar serve")
        if args.html:
            payload = site.site_payload(cfg, state)
            Path(args.html).write_text(demo.standalone_html(ROOT, payload), encoding="utf-8")
            print(f"Los demobestand: {args.html}")
    elif args.opdracht == "serve":
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT / "site_build"))
        print(f"Open http://localhost:{args.poort}  (stoppen: Ctrl+C)")
        http.server.ThreadingHTTPServer(("127.0.0.1", args.poort), handler).serve_forever()
    elif args.opdracht == "check":
        return check(cfg)
    elif args.opdracht == "kbo-bestanden":
        from .kbo import list_sftp_files
        for path, size, _mtime in list_sftp_files():
            print(f"{size / 1e6:8.1f} MB  {path}")
    return 0


def check(cfg) -> int:
    ok = True

    def line(good: bool, text: str, tip: str = "") -> None:
        nonlocal ok
        ok = ok and good
        print(("  ✔ " if good else "  ✘ ") + text + (f"\n      → {tip}" if tip and not good else ""))

    print(f"Gebied: {cfg.area_name} ({len(cfg.postcodes)} postcodes), thuis: {cfg.home['label']}")
    line(bool(env("RADAR_PASSWORD")), "RADAR_PASSWORD (wachtwoord van je app)", "zie README stap 2")
    line(bool(env("GOOGLE_PLACES_KEY")), "GOOGLE_PLACES_KEY (Google-check)", "zie README stap 3")
    line(bool(env("GOOGLE_MAPS_BROWSER_KEY")), "GOOGLE_MAPS_BROWSER_KEY (kaart in de app)", "zie README stap 3")
    has_kbo = bool((env("KBO_SFTP_HOST") and env("KBO_SFTP_USER")) or
                   (env("KBO_PORTAL_USER") and env("KBO_PORTAL_PASSWORD")) or env("KBO_ZIP"))
    line(has_kbo, "KBO-toegang (SFTP of portaal)", "zie README stap 4 – het Staatsblad werkt intussen al")
    combos = len(cfg.search_terms) * len(cfg.zones)
    print(f"Gebiedsscan: {len(cfg.search_terms)} zoektermen × {len(cfg.zones)} wijken = {combos} zoekopdrachten "
          f"per ronde, maandlimiet {cfg.google['maandlimiet']} oproepen")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
