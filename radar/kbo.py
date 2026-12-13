"""KBO Open Data: het volledige bestand ophalen en er nieuwe vennootschappen en vestigingen uit halen.

Drie manieren om aan het bestand te geraken (in deze volgorde):
1. een zip die je zelf klaarzet (KBO_ZIP=pad of een zip in de map 'inbox/');
2. de SFTP-server van de KBO (dagelijkse bestanden, toegang aanvragen via e-mail);
3. het KBO Open Data-portaal met je gratis login (maandelijkse bestanden).
"""

from __future__ import annotations

import csv
import io
import re
import zipfile
from collections import defaultdict
from datetime import date
from pathlib import Path
from urllib.parse import urljoin

from . import sectors
from .util import digits, env, fmt_est, fmt_kbo, kbo10, log, parse_date

TABLES = ("code", "enterprise", "establishment", "denomination", "address", "contact", "activity")
PORTAL = "https://kbopub.economie.fgov.be/kbo-open-data"
csv.field_size_limit(10_000_000)


# ───────────────────────────── bestand ophalen ─────────────────────────────

def obtain_zip(root: Path, cache_dir: Path, session) -> tuple[Path | None, str]:
    cache_dir.mkdir(parents=True, exist_ok=True)

    local = env("KBO_ZIP")
    if local and Path(local).exists():
        return Path(local), f"lokaal bestand {Path(local).name}"
    inbox = sorted((root / "inbox").glob("*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
    full = [p for p in inbox if "full" in p.name.lower()]
    if full:
        return full[0], f"inbox/{full[0].name}"

    if env("KBO_SFTP_HOST") and env("KBO_SFTP_USER"):
        try:
            path = _sftp_download(cache_dir)
            if path:
                return path, f"SFTP {path.name}"
        except Exception as exc:  # noqa: BLE001 – we willen elke fout netjes melden
            log.warning("KBO SFTP lukte niet: %s", exc)
            if not (env("KBO_PORTAL_USER") and env("KBO_PORTAL_PASSWORD")):
                return None, f"SFTP-fout: {exc}"

    if env("KBO_PORTAL_USER") and env("KBO_PORTAL_PASSWORD"):
        try:
            path = _portal_download(session, cache_dir)
            if path:
                return path, f"portaal {path.name}"
        except Exception as exc:  # noqa: BLE001
            log.warning("KBO-portaal lukte niet: %s", exc)
            return None, f"portaalfout: {exc}"

    return None, "geen KBO-toegang ingesteld (zie README, stap 4)"


def _load_pkey(text: str):
    import paramiko

    text = text.replace("\\n", "\n").strip() + "\n"
    errors = []
    for cls in (paramiko.Ed25519Key, paramiko.ECDSAKey, paramiko.RSAKey):
        try:
            return cls.from_private_key(io.StringIO(text), password=env("KBO_SFTP_KEY_PASSPHRASE"))
        except Exception as exc:  # noqa: BLE001
            errors.append(str(exc))
    raise ValueError("privésleutel niet herkend")


def _sftp_walk(sftp, path: str, depth: int = 2):
    import stat

    for entry in sftp.listdir_attr(path):
        full = f"{path.rstrip('/')}/{entry.filename}" if path not in ("", ".") else entry.filename
        if stat.S_ISDIR(entry.st_mode or 0):
            if depth > 0:
                yield from _sftp_walk(sftp, full, depth - 1)
        else:
            yield full, entry


def list_sftp_files() -> list[tuple[str, int, int]]:
    """Voor 'python -m radar kbo-bestanden': toont wat er op de server staat."""
    sftp, transport = _sftp_connect()
    try:
        return [(p, e.st_size or 0, e.st_mtime or 0) for p, e in _sftp_walk(sftp, env("KBO_SFTP_DIR", "."))]
    finally:
        transport.close()


def _sftp_connect():
    import paramiko

    host = env("KBO_SFTP_HOST")
    port = int(env("KBO_SFTP_PORT", "22"))
    transport = paramiko.Transport((host, port))
    key_text = env("KBO_SFTP_KEY")
    pkey = _load_pkey(key_text) if key_text else None
    transport.connect(username=env("KBO_SFTP_USER"), password=None if pkey else env("KBO_SFTP_PASSWORD"),
                      pkey=pkey)
    server_key = transport.get_remote_server_key()
    log.info("KBO SFTP verbonden met %s (sleutel %s)", host, server_key.get_name())
    return paramiko.SFTPClient.from_transport(transport), transport


def _sftp_download(cache_dir: Path) -> Path | None:
    sftp, transport = _sftp_connect()
    try:
        files = [(p, e) for p, e in _sftp_walk(sftp, env("KBO_SFTP_DIR", ".")) if p.lower().endswith(".zip")]
        full = [(p, e) for p, e in files if "full" in Path(p).name.lower()]
        if not full:
            names = ", ".join(Path(p).name for p, _ in files[:8]) or "geen zip-bestanden"
            raise RuntimeError(f"geen volledig bestand gevonden op de server ({names})")
        remote, attr = max(full, key=lambda item: (item[1].st_mtime or 0, item[0]))
        local = cache_dir / Path(remote).name
        if local.exists() and local.stat().st_size == (attr.st_size or -1):
            log.info("KBO: %s staat al klaar", local.name)
            return local
        for old in cache_dir.glob("*.zip"):
            old.unlink()
        log.info("KBO: %s downloaden (%.0f MB)…", local.name, (attr.st_size or 0) / 1e6)
        sftp.get(remote, str(local))
        return local
    finally:
        transport.close()


def _portal_download(session, cache_dir: Path) -> Path | None:
    user, password = env("KBO_PORTAL_USER"), env("KBO_PORTAL_PASSWORD")
    resp = session.post(f"{PORTAL}/static/j_spring_security_check",
                        data={"j_username": user, "j_password": password}, timeout=60)
    if "captcha" in resp.text.lower() or "code is in the image" in resp.text.lower():
        raise RuntimeError("het KBO-portaal vraagt een captcha; gebruik SFTP of zet het bestand zelf in inbox/")
    if resp.status_code != 200 or user.lower() not in resp.text.lower():
        raise RuntimeError("aanmelden op het KBO-portaal mislukt (controleer login en wachtwoord)")
    page = session.get(f"{PORTAL}/affiliation/xml/?files", timeout=60).text
    links = re.findall(r'href="([^"]*KboOpenData[^"]*?\.zip)"', page, flags=re.I)
    full = [l for l in links if "full" in l.lower()]
    if not full:
        raise RuntimeError("geen volledig bestand gevonden op het portaal")

    def sort_key(link: str):
        return tuple(int(n) for n in re.findall(r"\d+", Path(link).name)) or (0,)

    link = max(full, key=sort_key)
    url = urljoin(f"{PORTAL}/affiliation/xml/", link)
    local = cache_dir / Path(link).name
    if local.exists() and local.stat().st_size > 1_000_000:
        return local
    for old in cache_dir.glob("*.zip"):
        old.unlink()
    log.info("KBO: %s downloaden van het portaal…", local.name)
    with session.get(url, stream=True, timeout=600) as r:
        r.raise_for_status()
        with open(local, "wb") as fh:
            for chunk in r.iter_content(chunk_size=1 << 20):
                fh.write(chunk)
    return local


# ───────────────────────────── bestand lezen ─────────────────────────────

def _members(z: zipfile.ZipFile) -> dict[str, zipfile.ZipInfo]:
    found = {}
    for info in z.infolist():
        base = Path(info.filename).name.lower()
        m = re.fullmatch(r"([a-z]+)\.csv", base)
        if m and m.group(1) in TABLES:
            found[m.group(1)] = info
    missing = [t for t in TABLES if t not in found]
    if missing:
        raise RuntimeError(f"dit is geen volledig KBO-bestand (ontbreekt: {', '.join(missing)})")
    return found


def _rows(z: zipfile.ZipFile, info: zipfile.ZipInfo):
    """Geeft (kolomindex, rij-iterator) voor een CSV in de zip, zonder alles uit te pakken."""
    fh = io.TextIOWrapper(z.open(info), encoding="utf-8-sig", errors="replace", newline="")
    reader = csv.reader(fh)
    header = next(reader)
    return {name.strip(): i for i, name in enumerate(header)}, reader


def _nace_dotted(code: str) -> str:
    d = digits(code)
    return f"{d[:2]}.{d[2:]}" if len(d) > 2 else d


def _pick_name(rows: list[tuple[str, str, str]], types: tuple[str, ...]) -> str:
    """rows: (taal, type, naam). Voorkeur: gevraagd type, dan Nederlands (2), dan Frans (1)."""
    for wanted in types:
        candidates = [r for r in rows if r[1] == wanted]
        if candidates:
            candidates.sort(key=lambda r: {"2": 0, "1": 1}.get(r[0], 2))
            return candidates[0][2].strip()
    return ""


def extract_leads(zip_path: Path, cfg, cutoff: date) -> tuple[list[dict], dict]:
    """Haalt nieuwe vennootschappen en nieuwe vestigingen in je postcodes uit het volledige bestand."""
    area = set(cfg.postcodes)
    with_establishments = bool(cfg.kbo.get("nieuwe_vestigingen", True))
    stats = defaultdict(int)

    with zipfile.ZipFile(zip_path) as z:
        members = _members(z)

        # 1. codetabellen (rechtsvormen en activiteiten)
        codes: dict[tuple[str, str], str] = {}
        idx, rows = _rows(z, members["code"])
        wanted_cats = {"JuridicalForm", "Nace2003", "Nace2008", "Nace2025"}
        for r in rows:
            cat, code, lang, desc = (r[idx["Category"]], r[idx["Code"]], r[idx["Language"]],
                                     r[idx["Description"]])
            if cat in wanted_cats and lang in ("NL", "FR"):
                if lang == "NL" or (cat, code) not in codes:
                    codes[(cat, code)] = desc

        # 2. recente vestigingen
        new_est: dict[str, tuple[date, str]] = {}
        idx, rows = _rows(z, members["establishment"])
        i_num, i_start, i_ent = idx["EstablishmentNumber"], idx["StartDate"], idx["EnterpriseNumber"]
        for r in rows:
            start = parse_date(r[i_start])
            if start and start >= cutoff:
                new_est[r[i_num]] = (start, r[i_ent])
        est_ents = {ent for _, ent in new_est.values()}

        # 3. ondernemingen: nieuwe rechtspersonen + info over de ondernemingen achter nieuwe vestigingen
        ents: dict[str, dict] = {}
        new_ents: set[str] = set()
        idx, rows = _rows(z, members["enterprise"])
        cols = ("EnterpriseNumber", "Status", "JuridicalSituation", "TypeOfEnterprise", "JuridicalForm",
                "StartDate")
        pos = {c: idx[c] for c in cols}
        for r in rows:
            num = r[pos["EnterpriseNumber"]]
            start = parse_date(r[pos["StartDate"]])
            is_new = bool(start and start >= cutoff)
            if not is_new and num not in est_ents:
                continue
            row = {c: r[pos[c]] for c in cols}
            row["start"] = start
            ents[num] = row
            if is_new and row["TypeOfEnterprise"] == "2" and row["Status"] == "AC" \
                    and row["JuridicalSituation"] in ("000", ""):
                new_ents.add(num)

        def legal_ok(ent_num: str) -> bool:
            e = ents.get(ent_num)
            return bool(e and e["TypeOfEnterprise"] == "2" and e["Status"] == "AC")

        est_keep = {n: v for n, v in new_est.items() if legal_ok(v[1])
                    and (with_establishments or v[1] in new_ents)}
        stats["vestigingen_recent"] = len(est_keep)
        stats["vennootschappen_recent"] = len(new_ents)

        # 4. adressen van al deze entiteiten
        wanted = set(new_ents) | set(est_keep)
        addresses: dict[str, dict] = {}
        idx, rows = _rows(z, members["address"])
        acol = ("EntityNumber", "TypeOfAddress", "Zipcode", "MunicipalityNL", "MunicipalityFR", "StreetNL",
                "StreetFR", "HouseNumber", "Box", "DateStrikingOff")
        apos = {c: idx[c] for c in acol}
        for r in rows:
            ent = r[apos["EntityNumber"]]
            if ent not in wanted or r[apos["DateStrikingOff"]].strip():
                continue
            kind = r[apos["TypeOfAddress"]]
            if ent in addresses and addresses[ent]["TypeOfAddress"] in ("REGO", "BAET") and kind not in (
                    "REGO", "BAET"):
                continue
            addresses[ent] = {c: r[apos[c]] for c in acol}

        def in_area(entity: str) -> bool:
            a = addresses.get(entity)
            return bool(a and a["Zipcode"].strip() in area)

        est_area = {n: v for n, v in est_keep.items() if in_area(n)}
        ents_with_est_area = {v[1] for v in est_area.values()}
        ent_area = {n for n in new_ents if in_area(n) and n not in ents_with_est_area}
        stats["in_jouw_gebied"] = len(est_area) + len(ent_area)

        relevant = set(est_area) | ent_area | ents_with_est_area

        # 5. namen, contactgegevens en activiteiten van wat overblijft
        names: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
        idx, rows = _rows(z, members["denomination"])
        d_ent, d_lang, d_type, d_name = (idx["EntityNumber"], idx["Language"], idx["TypeOfDenomination"],
                                         idx["Denomination"])
        for r in rows:
            if r[d_ent] in relevant:
                names[r[d_ent]].append((r[d_lang], r[d_type], r[d_name]))

        contacts: dict[str, dict[str, str]] = defaultdict(dict)
        idx, rows = _rows(z, members["contact"])
        c_ent, c_type, c_val = idx["EntityNumber"], idx["ContactType"], idx["Value"]
        for r in rows:
            if r[c_ent] in relevant:
                contacts[r[c_ent]].setdefault(r[c_type].upper(), r[c_val].strip())

        activities: dict[str, list[tuple[int, str, str]]] = defaultdict(list)
        idx, rows = _rows(z, members["activity"])
        t_ent, t_grp, t_ver, t_code, t_cls = (idx["EntityNumber"], idx["ActivityGroup"], idx["NaceVersion"],
                                              idx["NaceCode"], idx["Classification"])
        version_rank = {"2025": 0, "2008": 1, "2003": 2}
        for r in rows:
            if r[t_ent] not in relevant:
                continue
            cls_rank = {"MAIN": 0, "SECO": 1}.get(r[t_cls], 2)
            rank = version_rank.get(r[t_ver], 3) * 100 + cls_rank * 10 + (0 if r[t_grp] == "001" else 1)
            activities[r[t_ent]].append((rank, r[t_ver], r[t_code]))

    def nace_list(entity_ids: list[str]) -> list[dict]:
        for eid in entity_ids:
            acts = sorted(set(activities.get(eid, [])))
            if not acts:
                continue
            best_version = acts[0][1]
            out, seen = [], set()
            for rank, version, code in acts:
                if version != best_version or code in seen:
                    continue
                seen.add(code)
                desc = codes.get((f"Nace{version}", code), "")
                out.append({"code": _nace_dotted(code), "desc": desc, "main": not out})
                if len(out) >= 4:
                    break
            return out
        return []

    def build(entity: str, ent_num: str, kind: str, start: date | None) -> dict | None:
        e = ents.get(ent_num, {})
        ent_names = names.get(ent_num, [])
        official = _pick_name(ent_names, ("001",))
        commercial = _pick_name(names.get(entity, []), ("003", "001")) if entity != ent_num else ""
        commercial = commercial or _pick_name(ent_names, ("003",))
        abbreviation = _pick_name(ent_names, ("002",))
        display = commercial or official or abbreviation or fmt_kbo(ent_num)
        all_names = [n for n in dict.fromkeys([commercial, official, abbreviation]) if n]

        a = addresses.get(entity) or {}
        street = (a.get("StreetNL") or a.get("StreetFR") or "").strip()
        number = (a.get("HouseNumber") or "").strip()
        box = (a.get("Box") or "").strip()
        postcode = (a.get("Zipcode") or "").strip()
        city = (a.get("MunicipalityNL") or a.get("MunicipalityFR") or "").strip()
        line = " ".join(x for x in (street, number) if x)
        if box:
            line += f" bus {box}"
        address = f"{line}, {postcode} {city}".strip(", ")

        nace = nace_list([entity, ent_num] if entity != ent_num else [ent_num])
        legal_desc = codes.get(("JuridicalForm", e.get("JuridicalForm", "")), "")
        reason = sectors.exclusion_reason(cfg, official or display, [n["code"] for n in nace], legal_desc)
        if reason:
            stats["uitgesloten"] += 1
            return None

        sector = sectors.sector_from_nace([n["code"] for n in nace]) or sectors.sector_from_name(display)
        contact = {**contacts.get(ent_num, {}), **contacts.get(entity, {})}
        return {
            "id": f"est:{digits(entity)}" if entity != ent_num else f"kbo:{kbo10(ent_num)}",
            "ent": kbo10(ent_num),
            "est": digits(entity) if entity != ent_num else None,
            "kind": kind,
            "sources": ["kbo"],
            "name": display,
            "names": all_names,
            "legal": sectors.legal_short(legal_desc),
            "legalDesc": legal_desc,
            "start": start.isoformat() if start else None,
            "entStart": e.get("start").isoformat() if e.get("start") else None,
            "address": address,
            "street": street,
            "houseNumber": number,
            "postcode": postcode,
            "city": city,
            "nace": nace,
            "activity": nace[0]["desc"] if nace else "",
            "sector": sector,
            "contact": {"email": contact.get("EMAIL"), "phone": contact.get("TEL"), "web": contact.get("WEB")},
            "kboNr": fmt_kbo(ent_num),
            "estNr": fmt_est(entity) if entity != ent_num else None,
        }

    leads: list[dict] = []
    for est_num, (start, ent_num) in sorted(est_area.items()):
        kind = "nieuw" if ent_num in new_ents else "vestiging"
        lead = build(est_num, ent_num, kind, start)
        if lead:
            leads.append(lead)
    for ent_num in sorted(ent_area):
        lead = build(ent_num, ent_num, "nieuw", ents[ent_num]["start"])
        if lead:
            leads.append(lead)

    stats["leads"] = len(leads)
    return leads, dict(stats)
