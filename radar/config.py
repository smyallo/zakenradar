"""Leest config.yaml en vult ontbrekende waarden aan met veilige standaarden."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass
class Zone:
    name: str
    sw: tuple[float, float]
    ne: tuple[float, float]

    @property
    def center(self) -> tuple[float, float]:
        return ((self.sw[0] + self.ne[0]) / 2, (self.sw[1] + self.ne[1]) / 2)


@dataclass
class Config:
    raw: dict
    root: Path
    me: dict = field(default_factory=dict)
    area_name: str = "Gent en omstreken"
    home: dict = field(default_factory=dict)
    postcodes: dict[str, dict] = field(default_factory=dict)
    kbo: dict = field(default_factory=dict)
    staatsblad: dict = field(default_factory=dict)
    google: dict = field(default_factory=dict)
    zones: list[Zone] = field(default_factory=list)
    search_terms: list[tuple[str, str]] = field(default_factory=list)  # (zoekterm, sector)
    exclude: dict = field(default_factory=dict)
    keep: dict = field(default_factory=dict)

    def place_name(self, postcode: str | None) -> str:
        return (self.postcodes.get(postcode or "") or {}).get("naam", "")


def _num(value, default):
    try:
        return type(default)(value)
    except (TypeError, ValueError):
        return default


def load_config(root: Path, path: Path | None = None) -> Config:
    path = path or (root / "config.yaml")
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}

    gebied = raw.get("gebied") or {}
    postcodes: dict[str, dict] = {}
    for code, info in (gebied.get("postcodes") or {}).items():
        code = str(code).strip().zfill(4)
        info = info or {}
        postcodes[code] = {
            "naam": str(info.get("naam", code)),
            "lat": _num(info.get("lat"), 0.0) or None,
            "lng": _num(info.get("lng"), 0.0) or None,
        }
    if not postcodes:
        raise SystemExit("config.yaml: geef minstens één postcode op onder gebied → postcodes.")

    thuis = gebied.get("thuis") or {}
    first = next(iter(postcodes.values()))
    home = {
        "label": str(thuis.get("label", "Thuis")),
        "lat": _num(thuis.get("lat"), first["lat"] or 51.05),
        "lng": _num(thuis.get("lng"), first["lng"] or 3.72),
    }

    kbo = {"aan": True, "dagen_terug": 45, "nieuwe_vestigingen": True, **(raw.get("kbo") or {})}
    sb = {
        "aan": False, "eerste_keer_dagen_terug": 14, "max_minuten": 25, "oprichtingen": True, "verhuizingen": True,
        "pauze_seconden": 1.5, "max_paginas_per_dag": 60, **(raw.get("staatsblad") or {}),
    }
    g = {
        "aan": True, "check_nieuwe_zaken": True, "gebiedsscan": True, "opnieuw_checken_na_dagen": 30,
        "maandlimiet": 900, "max_per_scan": 300, "gebiedsscan_per_scan": 150, "reserve_nieuwe_zaken": 250,
        "max_paginas": 3, **(raw.get("google") or {}),
    }

    zones = []
    for z in g.get("zones") or []:
        try:
            sw = z.get("zuidwest") or z.get("zw")
            ne = z.get("noordoost") or z.get("no") or z.get(False)  # 'no' leest YAML als 'nee'
            zones.append(Zone(str(z["naam"]), (float(sw[0]), float(sw[1])), (float(ne[0]), float(ne[1]))))
        except (KeyError, TypeError, ValueError, IndexError):
            raise SystemExit(f"config.yaml: zone niet goed ingevuld: {z}")

    terms: list[tuple[str, str]] = []
    for sector, words in (g.get("zoektermen") or {}).items():
        for word in words or []:
            terms.append((str(word), str(sector)))

    exclude = {"nace": [], "naam_bevat": [], "rechtsvorm_bevat": [], **(raw.get("uitsluiten") or {})}
    keep = {"nieuwe_zaken_dagen": 365, "google_niet_meer_gezien_dagen": 100, **(raw.get("bewaren") or {})}

    return Config(
        raw=raw,
        root=root,
        me={"naam": "", "bedrijf": "", "website": "", **(raw.get("jij") or {})},
        area_name=str(gebied.get("naam", "Mijn regio")),
        home=home,
        postcodes=postcodes,
        kbo=kbo,
        staatsblad=sb,
        google=g,
        zones=zones,
        search_terms=terms,
        exclude=exclude,
        keep=keep,
    )
