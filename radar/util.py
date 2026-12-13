"""Kleine hulpfuncties die overal gebruikt worden."""

from __future__ import annotations

import logging
import math
import os
import re
import unicodedata
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

TZ = ZoneInfo("Europe/Brussels")
log = logging.getLogger("radar")


def setup_logging(verbose: bool = False) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s  %(message)s",
        datefmt="%H:%M:%S",
    )


def today() -> date:
    return datetime.now(TZ).date()


def now_iso() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


def parse_date(value: str | None) -> date | None:
    """Leest 'dd-mm-jjjj' (KBO) of 'jjjj-mm-dd' (ISO)."""
    if not value:
        return None
    value = value.strip()
    for fmt in ("%d-%m-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    return None


def days_between(a: str | None, b: date | None = None) -> int | None:
    d = parse_date(a)
    if not d:
        return None
    return ((b or today()) - d).days


def strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


LEGAL_TOKENS = {
    "bv", "bvba", "nv", "cv", "cvba", "commv", "comm", "vof", "vzw", "ivzw", "srl", "sprl", "sa",
    "scrl", "sc", "scs", "snc", "asbl", "gcv", "esv", "ebvba", "maatschap", "stichting", "vennootschap",
    "besloten", "naamloze", "cooperatieve", "commanditaire", "vereniging", "zonder", "winstoogmerk",
    "ltd", "gmbh", "bvbas",
}
FILLER_TOKENS = {"de", "het", "t", "den", "der", "van", "the", "la", "le", "les", "et", "en", "and"}


def norm_text(text: str | None) -> str:
    text = strip_accents((text or "").lower())
    text = text.replace("&", " en ").replace("'", " ")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def name_tokens(name: str | None) -> list[str]:
    """Bedrijfsnaam zonder rechtsvorm en vulwoorden, als lijst woorden."""
    text = norm_text(name)
    # 'comm. v.' en 'b.v.' zijn na norm_text losse letters: 'comm v', 'b v'
    text = re.sub(r"\b(b v|n v|c v|comm v|v o f)\b", " ", text)
    return [t for t in text.split() if t not in LEGAL_TOKENS and t not in FILLER_TOKENS]


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def digits(text: str | None) -> str:
    return re.sub(r"\D", "", text or "")


def kbo10(number: str | None) -> str:
    """Ondernemingsnummer als 10 cijfers ('471.938.850' -> '0471938850')."""
    d = digits(number)
    return d.zfill(10) if d else ""


def fmt_kbo(number: str | None) -> str:
    d = kbo10(number)
    return f"{d[:4]}.{d[4:7]}.{d[7:]}" if len(d) == 10 else (number or "")


def fmt_est(number: str | None) -> str:
    d = digits(number)
    return f"{d[0]}.{d[1:4]}.{d[4:7]}.{d[7:]}" if len(d) == 10 else (number or "")


def load_env_file(path: Path) -> None:
    """Leest een eenvoudig .env-bestand (SLEUTEL=waarde) zonder bestaande variabelen te overschrijven."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def env(name: str, default: str | None = None) -> str | None:
    value = os.environ.get(name)
    return value if value not in (None, "") else default


def http_session(contact: str | None = None) -> requests.Session:
    session = requests.Session()
    agent = "Zakenradar/1.0 (lokale prospectie-tool"
    agent += f"; {contact})" if contact else ")"
    session.headers.update({"User-Agent": agent, "Accept-Language": "nl-BE,nl;q=0.9"})
    retry = Retry(total=4, backoff_factor=1.5, status_forcelist=(429, 500, 502, 503, 504),
                  allowed_methods=frozenset({"GET", "POST"}))
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def github_summary(markdown: str) -> None:
    """Schrijft een samenvatting naar het overzicht van GitHub Actions (als die bestaat)."""
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(markdown + "\n")
