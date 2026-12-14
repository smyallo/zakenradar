"""Volledige test zonder internet: nep-KBO, nep-Google, nep-geocoder en een opgeslagen Staatsblad-pagina.

Draaien:  python tests/test_offline.py   (of: pytest tests)
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from radar import crypto, geocode, google, kbo, pipeline, staatsblad, store  # noqa: E402
from radar.config import load_config  # noqa: E402
from radar.util import today  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
import make_fake_kbo  # noqa: E402

SAMPLE_LIST = """
<div class="list">
<a name="SUM0"></a><div class="list-item"><div class="list-item--content">
<p class="list-item--subtitle">1) <font color="blue">FRITUUR 'T TESTHOEKSKE</font>\xa0\xa0BV</p>
<a href="article.pl?x=1" class="list-item--title">ANTWERPSESTEENWEG 101 9040 SINT-AMANDSBERG<br>1.012.345.678<br>RUBRIEK OPRICHTING (NIEUWE RECHTSPERSOON, OPENING BIJKANTOOR, ENZ...)<br>2026-12-10 / 0123456\xa0\xa0</a>
<a class="standard" href="/tsv_pdf/2026/12/10/26123456.pdf" target="_blank">BEELD</a></div></div>
<a name="SUM1"></a><div class="list-item"><div class="list-item--content">
<p class="list-item--subtitle">2) <font color="blue">TESTHOLDING</font>\xa0\xa0NV</p>
<a href="article.pl?x=2" class="list-item--title">KOUTER 1 9000 GENT<br>1.012.345.679<br>RUBRIEK OPRICHTING (NIEUWE RECHTSPERSOON, OPENING BIJKANTOOR, ENZ...)<br>2026-12-10 / 0123457</a>
<a class="standard" href="/tsv_pdf/2026/12/10/26123457.pdf" target="_blank">BEELD</a></div></div>
<a name="SUM2"></a><div class="list-item"><div class="list-item--content">
<p class="list-item--subtitle">3) <font color="blue">ERGENS ANDERS</font>\xa0\xa0BV</p>
<a href="article.pl?x=3" class="list-item--title">MEIR 1 2000 ANTWERPEN<br>1.012.345.680<br>RUBRIEK OPRICHTING (NIEUWE RECHTSPERSOON, OPENING BIJKANTOOR, ENZ...)<br>2026-12-10 / 0123458</a></div></div>
<a name="SUM3"></a><div class="list-item"><div class="list-item--content">
<p class="list-item--subtitle">4) <font color="blue">KROONHUIS HORECA</font>\xa0\xa0BV</p>
<a href="article.pl?x=4" class="list-item--title">VELDSTRAAT 1 9000 GENT<br>800.000.001<br>RUBRIEK OPRICHTING (NIEUWE RECHTSPERSOON, OPENING BIJKANTOOR, ENZ...)<br>2026-12-09 / 0123400</a></div></div>
<a name="SUM4"></a><div class="list-item"><div class="list-item--content">
<p class="list-item--subtitle">5) <font color="blue">VERHUISDE ZAAK</font>\xa0\xa0BV</p>
<a href="article.pl?x=5" class="list-item--title">DORP 2 9080 LOCHRISTI<br>0456.789.123<br>MAATSCHAPPELIJKE ZETEL<br>2026-12-09 / 0123401</a></div></div>
<a name="SUM5"></a><div class="list-item"><div class="list-item--content">
<p class="list-item--subtitle">6) <font color="blue">BENOEMINGEN NV</font>\xa0\xa0NV</p>
<a href="article.pl?x=6" class="list-item--title">DORP 3 9080 LOCHRISTI<br>0456.789.124<br>ONTSLAGEN - BENOEMINGEN<br>2026-12-09 / 0123402</a></div></div>
</div>"""


class FakePlaces:
    """Gedraagt zich als google.Places, maar met vaste antwoorden."""

    def __init__(self, budget):
        self.budget = budget
        self.queries = []

    def search(self, text, *, bias=None, rect=None, page_size=20, page_token=None, include_sab=False):
        self.budget.take()
        self.queries.append(text)
        if "Testkroon" in text:
            return [google.summarize({
                "id": "PLACE_KROON", "displayName": {"text": "Brasserie Testkroon"},
                "formattedAddress": "Antwerpsesteenweg 12, 9040 Gent, België",
                "location": {"latitude": 51.0625, "longitude": 3.7560}, "googleMapsUri": "https://maps.google.com/?cid=1",
                "userRatingCount": 2, "rating": 4.8, "businessStatus": "OPERATIONAL",
                "postalAddress": {"postalCode": "9040"}})], None
        if "Kapsalon Knipwerk" in text:
            return [google.summarize({
                "id": "PLACE_KNIP", "displayName": {"text": "Knipwerk"},
                "formattedAddress": "Brusselsesteenweg 77, 9050 Gent, België",
                "location": {"latitude": 51.03, "longitude": 3.76}, "websiteUri": "https://www.salonized.com/knipwerk",
                "userRatingCount": 31, "businessStatus": "OPERATIONAL", "postalAddress": {"postalCode": "9050"}})], None
        if rect is not None and text == "kapsalon" and not page_token:
            places = [
                {"id": "G1", "displayName": {"text": "Kapsalon Zonder Site"}, "formattedAddress": "Dorp 1, 9041 Gent, België",
                 "location": {"latitude": 51.088, "longitude": 3.767}, "userRatingCount": 12, "businessStatus": "OPERATIONAL"},
                {"id": "G2", "displayName": {"text": "Kapsalon Met Site"}, "formattedAddress": "Dorp 2, 9041 Gent, België",
                 "location": {"latitude": 51.087, "longitude": 3.766}, "websiteUri": "https://kapsalonmetsite.be",
                 "businessStatus": "OPERATIONAL"},
                {"id": "G3", "displayName": {"text": "Kapsalon Insta"}, "formattedAddress": "Meir 3, 2000 Antwerpen, België",
                 "location": {"latitude": 51.2, "longitude": 4.4}, "websiteUri": "https://instagram.com/x",
                 "businessStatus": "OPERATIONAL"},
                {"id": "G4", "displayName": {"text": "Barber Insta Gent"}, "formattedAddress": "Kerkstraat 5, 9050 Gent, België",
                 "location": {"latitude": 51.04, "longitude": 3.75}, "websiteUri": "https://www.instagram.com/barber",
                 "businessStatus": "OPERATIONAL"},
                {"id": "G5", "displayName": {"text": "Gesloten Kapper"}, "formattedAddress": "Kerkstraat 9, 9050 Gent",
                 "businessStatus": "CLOSED_PERMANENTLY"},
                {"id": "PLACE_KROON", "displayName": {"text": "Brasserie Testkroon"},
                 "formattedAddress": "Antwerpsesteenweg 12, 9040 Gent, België",
                 "location": {"latitude": 51.0625, "longitude": 3.7560}, "businessStatus": "OPERATIONAL"},
            ]
            return [google.summarize(p) for p in places], "NEXT"
        if rect is not None and text == "loodgieter":
            return [google.summarize({"id": "SAB1", "displayName": {"text": "Loodgieter Zonder Adres"},
                                      "pureServiceAreaBusiness": True, "businessStatus": "OPERATIONAL"})], None
        return [], None


def run() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="radar-test-"))
    try:
        for item in ("config.yaml", "site"):
            src = ROOT / item
            (shutil.copytree if src.is_dir() else shutil.copy2)(src, tmp / item)
        cfg = load_config(tmp)
        cfg.staatsblad["aan"] = True  # standaard uit; de code blijft wel getest

        # 1 ── KBO-bestand lezen
        zip_path = make_fake_kbo.build(tmp / "KboOpenData_9999_2026_12_12_Full.zip")
        from datetime import timedelta
        leads, stats = kbo.extract_leads(zip_path, cfg, today() - timedelta(days=45))
        ids = sorted(l["id"] for l in leads)
        assert ids == ["est:2100000001", "est:2100000005", "kbo:0800000007"], ids
        assert stats["uitgesloten"] == 2, stats
        by = {l["id"]: l for l in leads}
        assert by["est:2100000001"]["name"] == "Brasserie Testkroon"
        assert by["est:2100000001"]["kind"] == "nieuw"
        assert by["est:2100000001"]["nace"][0]["code"] == "56.110", by["est:2100000001"]["nace"]
        assert by["est:2100000001"]["sector"] == "horeca"
        assert by["est:2100000005"]["kind"] == "vestiging"
        assert by["est:2100000005"]["address"] == "Brusselsesteenweg 77 bus B, 9050 Gent"
        assert by["kbo:0800000007"]["contact"]["web"].startswith("https://www.facebook.com")
        assert by["kbo:0800000007"]["legal"] == "BV"
        assert by["kbo:0800000007"]["names"][0] == "Dakwerken Test"
        print("✔ KBO: 3 juiste zaken, holding en VME uitgesloten, eenmanszaak niet opgenomen")

        # 2 ── Staatsblad-pagina lezen
        items = staatsblad.parse_list(SAMPLE_LIST)
        assert len(items) == 6, len(items)
        first = items[0]
        assert first["vat"] == "1012345678" and first["postcode"] == "9040", first
        assert first["legal"] == "BV", first["legal"]
        assert staatsblad.smart_title(first["name"]) == "Frituur 't Testhoekske", staatsblad.smart_title(first["name"])
        assert first["pdf"].endswith("26123456.pdf")
        kinds = [staatsblad.classify(i, cfg) for i in items]
        assert kinds == ["oprichting", "oprichting", "oprichting", "oprichting", "verhuisd", None], kinds
        print("✔ Staatsblad: pagina correct gelezen (naam, rechtsvorm, adres, ondernemingsnummer, pdf)")

        # echte opgeslagen pagina van het Staatsblad (structuur 2024), indien aanwezig
        real = Path("/home/claude/ext/bj/belgian-journal/documentation/resources/page.html")
        if real.exists():
            ritems = staatsblad.parse_list(real.read_bytes().decode("utf-8", errors="replace"))
            assert len(ritems) >= 20 and all(i["vat"] == "0471938850" for i in ritems), len(ritems)
            print(f"✔ Staatsblad: echte opgeslagen pagina gaf {len(ritems)} publicaties")

        # 3 ── Volledige scan met nep-diensten
        os.environ["KBO_ZIP"] = str(zip_path)
        os.environ["GOOGLE_PLACES_KEY"] = "test"
        os.environ["RADAR_PASSWORD"] = "geheim-wachtwoord"
        os.environ.pop("GITHUB_ACTIONS", None)

        def fake_fetch_day(session, day, pause, max_pages):
            return staatsblad.parse_list(SAMPLE_LIST) if day.weekday() == 2 else []

        staatsblad.fetch_day = fake_fetch_day
        geocode._geopunt = lambda s, a, pc: (51.06, 3.75, "geopunt", False) if "Antwerpsesteenweg" in a else None
        geocode._nominatim = lambda s, a, pc: None
        staatsblad.time.sleep = lambda s: None
        geocode.time.sleep = lambda s: None

        made = {}

        def fake_places(key, budget, session):
            made["p"] = FakePlaces(budget)
            return made["p"]

        google.Places = fake_places
        pipeline.google.Places = fake_places

        # ruime limieten zodat de gebiedsscan in één keer rond gaat
        cfg.google.update({"max_per_scan": 2000, "gebiedsscan_per_scan": 2000, "maandlimiet": 3000,
                           "reserve_nieuwe_zaken": 0})
        run1 = pipeline.run_scan(tmp, cfg, {"kbo", "staatsblad", "google"})
        state = store.load_state(tmp, "geheim-wachtwoord")
        L = state["leads"]
        s = run1["stats"]
        assert s["nieuw_kbo"] == 3, s
        # Staatsblad: Frituur (nieuw), Kroonhuis (zelfde onderneming als KBO-lead → samengevoegd), Verhuisde zaak
        assert "kbo:1012345678" in L and "kbo:0456789123" in L, list(L)
        assert "kbo:0800000001" not in L, "Staatsblad-zaak had met de KBO-vestiging samengevoegd moeten worden"
        assert set(L["est:2100000001"]["sources"]) == {"kbo", "staatsblad"}, L["est:2100000001"]["sources"]
        assert L["est:2100000001"]["name"] == "Brasserie Testkroon", "KBO-naam moet behouden blijven"
        kroon = L["est:2100000001"]
        assert kroon["google"]["placeId"] == "PLACE_KROON" and kroon["online"] == "google_geen_web", kroon
        knip = L["est:2100000005"]
        assert knip["website"]["status"] == "platform" and knip["online"] == "social", knip.get("website")
        dak = L["kbo:0800000007"]
        assert dak["google"]["status"] == "geen" and dak["website"]["status"] == "social", (dak["google"], dak["website"])
        assert "G1" in [lid.split(":", 1)[1] for lid in L if lid.startswith("gp:")], list(L)
        assert "gp:G2" not in L and "gp:G3" not in L and "gp:G5" not in L, "met website / buiten gebied / gesloten"
        assert L["gp:G4"]["online"] == "social"
        assert "gp:PLACE_KROON" not in L, "bekende plaats mag geen dubbele Google-zaak worden"
        sab = L.get("gp:SAB1")
        assert sab and sab["approx"] and sab["sab"], sab
        assert kroon["score"] > L["gp:G4"]["score"] >= 0
        assert all(l.get("opener") and l.get("pitch") for l in L.values())
        usage = state["usage"][today().strftime("%Y-%m")]["text_search"]
        assert usage == len(made["p"].queries), (usage, len(made["p"].queries))
        print(f"✔ Scan: {len(L)} zaken, samenvoegen KBO+Staatsblad, Google-check en gebiedsscan correct "
              f"({usage} Google-oproepen geteld)")

        # standaardlimieten: de gebiedsscan blijft binnen zijn deel en laat de reserve vrij
        dcfg = load_config(tmp)
        fresh = {"leads": {}, "usage": {}, "google_scan": {"cursor": 7, "cycle": 1}}  # oude staat met positie
        fb = google.Budget(fresh, int(dcfg.google["maandlimiet"]), int(dcfg.google["max_per_scan"]))
        fp = FakePlaces(fb)
        pipeline.area_scan(fresh, fp, dcfg, {k: 0 for k in ("google_bekeken", "met_website",
                                                            "zoekopdrachten", "nieuw_google")})
        assert fb.run == int(dcfg.google["gebiedsscan_per_scan"]), fb.run
        gs = fresh["google_scan"]
        first_term = dcfg.search_terms[0][0]
        assert "cursor" not in gs and gs["done"], gs
        assert gs["done"][0] == pipeline.combo_key(first_term, dcfg.zones[0]), "nieuwe volgorde begint bovenaan"
        assert fp.queries[0] == first_term and gs["next"], (fp.queries[:3], gs.get("next"))
        # volgorde omgooien: wat al gedaan is, wordt niet opnieuw gezocht
        done_before = set(gs["done"])
        dcfg.search_terms = list(reversed(dcfg.search_terms))
        fb_r = google.Budget({"usage": {}}, 900, 300)
        fp_r = FakePlaces(fb_r)
        pipeline.area_scan(fresh, fp_r, dcfg, {k: 0 for k in ("google_bekeken", "met_website",
                                                              "zoekopdrachten", "nieuw_google")})
        assert fp_r.queries[0] == dcfg.search_terms[0][0], fp_r.queries[:2]
        assert done_before <= set(fresh["google_scan"]["done"]), "gedane zoekopdrachten mogen niet verdwijnen"
        assert not ({q for q in fp_r.queries} & {k.split("|")[0] for k in done_before}), "geen dubbel werk"
        dcfg = load_config(tmp)
        print("✔ Voortgang per zoekterm en wijk: volgorde aanpassen slaat niets over en doet niets dubbel")
        fresh["usage"][today().strftime("%Y-%m")]["text_search"] = 640
        fb2 = google.Budget(fresh, 900, 300)
        pipeline.area_scan(fresh, FakePlaces(fb2), dcfg, {k: 0 for k in ("google_bekeken", "met_website",
                                                                         "zoekopdrachten", "nieuw_google")})
        assert fresh["usage"][today().strftime("%Y-%m")]["text_search"] == 650, "reserve van 250 moet vrij blijven"
        print("✔ Budget: gebiedsscan max. 150 oproepen per scan en 250 per maand blijven vrij voor nieuwe zaken")

        # budget: met een lage limiet stopt de scan netjes
        cfg.google["maandlimiet"] = usage + 2
        pipeline.run_scan(tmp, cfg, {"google"})
        state = store.load_state(tmp, "geheim-wachtwoord")
        assert state["usage"][today().strftime("%Y-%m")]["text_search"] <= usage + 2
        print("✔ Budget: de scan stopt vanzelf aan de maandlimiet")

        # 4 ── Web-app-bestanden en versleuteling
        out = tmp / "site_build"
        assert (out / "index.html").exists() and (out / "data.enc.json").exists() and (out / "config.json").exists()
        payload = crypto.decrypt_json(json.loads((out / "data.enc.json").read_text()), "geheim-wachtwoord")
        assert payload["meta"]["area"] == "Gent en omstreken" and len(payload["leads"]) == len(state["leads"])
        assert "googleWebsite" not in payload["leads"][0]
        try:
            crypto.decrypt_json(json.loads((out / "data.enc.json").read_text()), "fout")
            raise AssertionError("fout wachtwoord had moeten falen")
        except Exception as exc:  # noqa: BLE001
            assert "fout wachtwoord" not in str(exc)
        print("✔ Web-app: gegevens versleuteld, juist wachtwoord opent ze, fout wachtwoord niet")

        # 5 ── statussen uit de app beschermen zaken tegen opruimen
        crm = {"gp:G1": {"s": "interesse", "t": 1}}
        (tmp / store.CRM_ENC).write_text(json.dumps(crypto.encrypt_json(crm, "geheim-wachtwoord")))
        state = store.load_state(tmp, "geheim-wachtwoord")
        state["leads"]["gp:G1"]["lastSeen"] = "2020-01-01"
        state["leads"]["gp:G4"]["lastSeen"] = "2020-01-01"
        removed = pipeline.prune(state, cfg, store.load_crm(tmp, "geheim-wachtwoord"))
        assert removed == 1 and "gp:G1" in state["leads"] and "gp:G4" not in state["leads"]
        print("✔ Opruimen: oude Google-zaken verdwijnen, zaken met jouw status blijven")

        # 6 ── websiteherkenning
        cw = google.classify_website
        assert cw("https://www.facebook.com/x")["status"] == "social"
        assert cw("https://fix.com")["status"] == "eigen"
        assert cw("https://kapper.wixsite.com/salon")["status"] == "platform"
        assert cw("https://www.treatwell.be/salon/x")["status"] == "platform"
        assert cw(None)["status"] == "geen"
        print("✔ Websites: sociale media, boekingspagina's en echte sites correct herkend")
        print("\nAlle tests geslaagd.")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_alles():
    run()


if __name__ == "__main__":
    run()
