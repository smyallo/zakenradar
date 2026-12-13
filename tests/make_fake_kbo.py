"""Maakt een klein nep-KBO-bestand (zelfde structuur als het echte volledige bestand) om te testen."""

from __future__ import annotations

import csv
import io
import sys
import zipfile
from datetime import date, timedelta
from pathlib import Path


def d(days_ago: int) -> str:
    return (date.today() - timedelta(days=days_ago)).strftime("%d-%m-%Y")


def table(header, rows) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, quoting=csv.QUOTE_ALL, lineterminator="\n")
    w.writerow(header)
    w.writerows(rows)
    return buf.getvalue()


def build(path: Path) -> Path:
    files = {
        "meta.csv": table(["Variable", "Value"], [["SnapshotDate", d(0)], ["ExtractType", "full"]]),
        "code.csv": table(["Category", "Code", "Language", "Description"], [
            ["JuridicalForm", "610", "NL", "Besloten Vennootschap"],
            ["JuridicalForm", "610", "FR", "Société à responsabilité limitée"],
            ["JuridicalForm", "014", "NL", "Naamloze Vennootschap"],
            ["JuridicalForm", "116", "NL", "Vereniging van mede-eigenaars"],
            ["Nace2025", "56110", "NL", "Restaurants"],
            ["Nace2025", "96210", "NL", "Haarverzorging en barbiers"],
            ["Nace2025", "43910", "NL", "Dakwerkzaamheden"],
            ["Nace2025", "64210", "NL", "Activiteiten van holdings"],
            ["Nace2025", "47711", "NL", "Detailhandel in dames- en herenkleding"],
            ["Nace2008", "56101", "NL", "Eetgelegenheden met volledige bediening"],
        ]),
        "enterprise.csv": table(
            ["EnterpriseNumber", "Status", "JuridicalSituation", "TypeOfEnterprise", "JuridicalForm",
             "JuridicalFormCAC", "StartDate"], [
                ["0800.000.001", "AC", "000", "2", "610", "", d(10)],   # nieuwe BV, vestiging in 9040
                ["0800.000.002", "AC", "000", "2", "014", "", d(8)],    # holding → uitgesloten
                ["0800.000.003", "AC", "000", "1", "", "", d(9)],       # eenmanszaak → niet opgenomen
                ["0800.000.004", "AC", "000", "2", "610", "", d(7)],    # Brussel → buiten gebied
                ["0800.000.005", "AC", "000", "2", "610", "", d(4000)], # oude BV met nieuwe vestiging
                ["0800.000.006", "AC", "000", "2", "116", "", d(6)],    # VME → uitgesloten
                ["0800.000.007", "AC", "000", "2", "610", "", d(3)],    # nieuwe BV zonder vestiging, 9041
                ["0800.000.008", "AC", "000", "2", "610", "", d(100)],  # te oud
                ["0800.000.009", "AC", "012", "2", "610", "", d(5)],    # in faling → overslaan
            ]),
        "establishment.csv": table(["EstablishmentNumber", "StartDate", "EnterpriseNumber"], [
            ["2.100.000.001", d(10), "0800.000.001"],
            ["2.100.000.003", d(9), "0800.000.003"],
            ["2.100.000.005", d(5), "0800.000.005"],
            ["2.100.000.006", d(5000), "0800.000.005"],
        ]),
        "denomination.csv": table(["EntityNumber", "Language", "TypeOfDenomination", "Denomination"], [
            ["0800.000.001", "2", "001", "Kroonhuis Horeca"],
            ["2.100.000.001", "2", "003", "Brasserie Testkroon"],
            ["0800.000.002", "2", "001", "Testholding"],
            ["0800.000.004", "2", "001", "Brussels Test"],
            ["0800.000.005", "2", "001", "Kapperskunst Oost"],
            ["2.100.000.005", "2", "003", "Kapsalon Knipwerk Ledeberg"],
            ["0800.000.006", "2", "001", "Residentie Testhof"],
            ["0800.000.007", "2", "001", "Dakwerken Test"],
            ["0800.000.007", "1", "001", "Toitures Test"],
        ]),
        "address.csv": table(
            ["EntityNumber", "TypeOfAddress", "CountryNL", "CountryFR", "Zipcode", "MunicipalityNL",
             "MunicipalityFR", "StreetNL", "StreetFR", "HouseNumber", "Box", "ExtraAddressInfo",
             "DateStrikingOff"], [
                ["0800.000.001", "REGO", "", "", "9000", "Gent", "Gand", "Veldstraat", "", "1", "", "", ""],
                ["2.100.000.001", "BAET", "", "", "9040", "Gent", "Gand", "Antwerpsesteenweg", "", "12", "", "", ""],
                ["0800.000.002", "REGO", "", "", "9000", "Gent", "Gand", "Kouter", "", "5", "", "", ""],
                ["0800.000.003", "REGO", "", "", "9000", "Gent", "Gand", "Steendam", "", "3", "", "", ""],
                ["2.100.000.003", "BAET", "", "", "9000", "Gent", "Gand", "Steendam", "", "3", "", "", ""],
                ["0800.000.004", "REGO", "", "", "1000", "Brussel", "Bruxelles", "Wetstraat", "", "1", "", "", ""],
                ["0800.000.005", "REGO", "", "", "9820", "Merelbeke", "", "Hundelgemsesteenweg", "", "40", "", "", ""],
                ["2.100.000.005", "BAET", "", "", "9050", "Gent", "Gand", "Brusselsesteenweg", "", "77", "B", "", ""],
                ["0800.000.006", "REGO", "", "", "9000", "Gent", "Gand", "Coupure", "", "9", "", "", ""],
                ["0800.000.007", "REGO", "", "", "9041", "Gent", "Gand", "Oostakkerdorp", "", "8", "", "", ""],
                ["0800.000.008", "REGO", "", "", "9000", "Gent", "Gand", "Korenmarkt", "", "2", "", "", ""],
                ["0800.000.009", "REGO", "", "", "9000", "Gent", "Gand", "Korenmarkt", "", "4", "", "", ""],
            ]),
        "contact.csv": table(["EntityNumber", "EntityContact", "ContactType", "Value"], [
            ["0800.000.007", "ENT", "WEB", "https://www.facebook.com/dakwerkentest"],
            ["0800.000.007", "ENT", "EMAIL", "info@dakwerkentest.be"],
            ["0800.000.001", "ENT", "TEL", "09 123 45 67"],
        ]),
        "activity.csv": table(["EntityNumber", "ActivityGroup", "NaceVersion", "NaceCode", "Classification"], [
            ["0800.000.001", "001", "2008", "56101", "MAIN"],
            ["0800.000.001", "001", "2025", "56110", "MAIN"],
            ["0800.000.002", "001", "2025", "64210", "MAIN"],
            ["0800.000.005", "001", "2025", "96210", "MAIN"],
            ["2.100.000.005", "001", "2025", "96210", "MAIN"],
            ["0800.000.007", "001", "2025", "43910", "MAIN"],
            ["0800.000.007", "001", "2025", "47711", "SECO"],
        ]),
        "branch.csv": table(["Id", "StartDate", "EnterpriseNumber"], []),
    }
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, content in files.items():
            z.writestr(name, "﻿" + content)
    return path


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "KboOpenData_9999_2026_12_12_Full.zip")
    print(build(out))
