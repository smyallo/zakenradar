# Zakenradar

Een eigen app die elke week laat zien welke zaken in Gent en omstreken net gestart zijn, of nog
geen website hebben, zodat je als eerste kan langsgaan met een voorstel.

- **Nieuwe vennootschappen** uit de KBO (Kruispuntbank van Ondernemingen), inclusief bestaande
  bedrijven die hier een nieuwe zaak openen.
- **Google-check**: heeft de zaak een Google-profiel? Staat er een website op, of enkel Facebook,
  Instagram of een boekingspagina?
- **Gebiedsscan**: zoekt per categorie (kappers, frituren, vakmannen …) en per wijk naar zaken die
  wel op Google Maps staan, maar zonder eigen website.
- **De app** op je gsm: kaart, radar, lijst met kansscore, filters, een openingszin per zaak,
  je eigen statussen en notities, en een bezoekronde die je in Google Maps opent.

Alles draait gratis in de cloud (GitHub). **Je laptop hoeft niet open te staan**: de scan loopt
elke maandagochtend vanzelf, en je kan er ook zelf één starten vanaf je gsm.

---

## Wat je nodig hebt

| Wat | Waarom | Kost |
|---|---|---|
| GitHub-account | bewaart de code, draait de wekelijkse scan en zet de app online | gratis |
| Google Cloud-account | Google-check en de kaart | gratis binnen 1.000 zoekopdrachten per maand; de radar blijft daar zelf onder |
| KBO Open Data-toegang | lijst met nieuwe vennootschappen | gratis (aanvragen per e-mail) |

Terwijl je KBO-toegang nog loopt, vult de Google-gebiedsscan je radar al met zaken zonder website.

Reken op een halfuurtje voor de installatie. Een laptop is handiger, maar het kan ook op je gsm.

---

## Stap 1 · De code op GitHub zetten

1. Maak een account op [github.com](https://github.com) (als je er nog geen hebt).
2. Klik rechtsboven op **+ → New repository**. Naam: `zakenradar`. Kies **Public** en klik
   **Create repository**. (Public is nodig voor gratis GitHub Pages. Je gegevens staan er alleen
   versleuteld in, zie stap 2.)
3. Zet de bestanden erin:
   - **Makkelijkst:** koppel GitHub in je Claude-instellingen en vraag Claude om de code in je
     repository te zetten.
   - **Zelf:** pak de zip uit op je laptop. Klik in je lege repository op **uploading an existing
     file** en sleep **alle** bestanden en mappen erin. Op een Mac zijn mappen die met een punt
     beginnen verborgen: druk in Finder op **Cmd + Shift + .** zodat je ook `.github` en
     `.gitignore` ziet en meesleept. Klik **Commit changes**.

## Stap 2 · Een wachtwoord kiezen

Je gegevens worden versleuteld opgeslagen. Alleen met dit wachtwoord opent de app ze.

1. Ga in je repository naar **Settings → Secrets and variables → Actions**.
2. Klik **New repository secret**. Naam: `RADAR_PASSWORD`. Waarde: een sterk wachtwoord
   (minstens 12 tekens). Bewaar het goed: zonder dit wachtwoord kan niemand, ook jij niet, de
   gegevens openen.

## Stap 3 · Google instellen

1. Ga naar [console.cloud.google.com](https://console.cloud.google.com) en maak een project,
   bijvoorbeeld `Zakenradar`.
2. Koppel een **factureringsaccount** (Google vraagt een kaart, ook voor het gratis gebruik).
3. Zet via **APIs & Services → Library** deze twee aan: **Places API (New)** en
   **Maps JavaScript API**.
4. Maak via **APIs & Services → Credentials → Create credentials → API key** twee sleutels:
   - **Sleutel 1 – scan.** Bij *API restrictions*: enkel **Places API (New)**. Geen
     website-beperking. Zet hem in GitHub als secret **`GOOGLE_PLACES_KEY`**.
   - **Sleutel 2 – kaart.** Bij *Application restrictions*: **Websites**, en voeg
     `https://JOUWNAAM.github.io/*` toe (je GitHub-gebruikersnaam). Bij *API restrictions*: enkel
     **Maps JavaScript API**. Zet hem in GitHub onder **Variables** (niet Secrets) als
     **`GOOGLE_MAPS_BROWSER_KEY`**. Deze sleutel is zichtbaar in de app; door de beperkingen kan
     niemand anders hem gebruiken.
5. Zet voor de zekerheid een **budgetalarm** via **Billing → Budgets & alerts**, bijvoorbeeld op €5.

> De radar telt zelf elke Google-oproep en stopt op 900 per maand (Google geeft er 1.000 gratis).
> Wil je meer? Verhoog `maandlimiet` in `config.yaml`. Elke 1.000 extra kost ongeveer 35 dollar.

## Stap 4 · KBO-toegang aanvragen

De KBO geeft de volledige lijst ondernemingen gratis, maar je moet toegang vragen.

**A. Dagelijkse bestanden via SFTP (aanbevolen).** Stuur een mail naar
`kbo-bce-webservice@economie.fgov.be`:

> Onderwerp: Aanvraag toegang KBO Open Data via SFTP
>
> Goedendag,
>
> Ik wil graag toegang tot de KBO Open Data-bestanden op jullie SFTP-server. Ik gebruik ze om een
> overzicht te maken van nieuwe vennootschappen in mijn regio, voor mijn eigen onderneming
> (ondernemingsnummer …).
>
> Kunnen jullie me laten weten welke gegevens ik nodig heb (server, poort, gebruikersnaam en
> wachtwoord of sleutel), en of jullie een vast IP-adres vereisen?
>
> Met vriendelijke groeten,
> (naam, onderneming, telefoon)

Zodra je antwoord hebt, zet je in GitHub deze secrets: `KBO_SFTP_HOST`, `KBO_SFTP_USER`,
`KBO_SFTP_PASSWORD` (of `KBO_SFTP_KEY` met je privésleutel), en eventueel `KBO_SFTP_PORT` en
`KBO_SFTP_DIR`.

> Vragen ze een vast IP-adres? Dan kan GitHub dat niet bieden. Laat het weten: dan draait de
> KBO-stap op je MacBook of een klein servertje, en de rest blijft in de cloud.

**B. Maandelijkse bestanden via het portaal.** Heb je een login voor het KBO Open Data-portaal
(kbopub.economie.fgov.be/kbo-open-data)? Zet dan `KBO_PORTAL_USER` en `KBO_PORTAL_PASSWORD` als
secrets. Je mag A en B allebei invullen; de radar probeert eerst SFTP.

## Stap 5 · De app online zetten

Ga naar **Settings → Pages** en kies bij *Source*: **GitHub Actions**.

Je app komt op `https://JOUWNAAM.github.io/zakenradar/`.

## Stap 6 · De eerste scan

1. Ga naar het tabblad **Actions**. Klik eventueel op *I understand my workflows, go ahead and
   enable them*.
2. Kies links **Zakenradar scan → Run workflow → Run workflow**.
3. Na 10 à 25 minuten is hij klaar (de eerste keer duurt het langst). Open je app, geef je
   wachtwoord in, en zet ze op je beginscherm: in Safari tik je op **Deel → Zet op beginscherm**.

Daarna scant de radar **elke maandagochtend** vanzelf.

## Stap 7 · (Optioneel) Synchroniseren en scannen vanaf je gsm

Wil je dat je statussen en notities op gsm en laptop gelijk lopen, en een scan starten met één tik?

1. Ga op GitHub naar je profielfoto → **Settings → Developer settings → Personal access tokens →
   Fine-grained tokens → Generate new token**.
2. Kies bij *Repository access* enkel `zakenradar`. Bij *Permissions*: **Contents: Read and write**
   en **Actions: Read and write**. Kies een vervaldatum (bijvoorbeeld 1 jaar).
3. Open in de app **Meer → Gsm en laptop gelijk houden**, vul `JOUWNAAM/zakenradar` en het token in.

Het token blijft alleen op dat toestel bewaard. Je notities gaan versleuteld naar GitHub.

---

## Hoe de radar werkt

**Bronnen**

1. **KBO**: het volledige bestand van vandaag. De radar zoekt vennootschappen en vzw's met een
   startdatum in de laatste 45 dagen, en nieuwe vestigingen van bestaande bedrijven, in jouw
   postcodes. Holdings, patrimoniumvennootschappen, verenigingen van mede-eigenaars en overheden
   vallen weg.
2. **Staatsblad** (staat standaard uit): de code kan oprichtingen en zetelverplaatsingen lezen,
   maar het Staatsblad vraagt in zijn robots.txt om die pagina's niet automatisch op te vragen.
   Daarom gebruikt de radar de KBO, de officiële bron voor hergebruik.
3. **Google**: elke nieuwe zaak wordt opgezocht (naam en adres). Na 30 en 90 dagen kijkt de radar
   nog eens, want veel starters maken pas later een profiel of website. De gebiedsscan zoekt per
   categorie en wijk, en gaat elke week verder waar hij gestopt is.

**Kleuren**

- 🔴 Geen Google-profiel en geen website: hier is het meest te winnen.
- 🟠 Wel op Google, geen website.
- 🟡 Enkel sociale media of een boekingspagina (Treatwell, Salonized, Fresha, Wix-gratis …).
- 🟢 Heeft een eigen website.
- ⚪ Nog niet gecheckt.

**Score (0 tot 100)**: niets online weegt het zwaarst, dan Google zonder website, dan enkel
sociale media. Daarbij komen punten voor een sector die goed bij je aanbod past, hoe recent de zaak
startte en hoe dicht ze bij je vertrekpunt ligt. Vanaf 70 is het een topkans.

## Instellingen aanpassen

Alles staat in `config.yaml`. Op GitHub klik je op het bestand en dan op het potloodje.

- **Gebied**: postcodes toevoegen of schrappen, vertrekpunt aanpassen.
- **Zoektermen**: categorieën voor de gebiedsscan, in volgorde van belang. De volgorde mag je altijd aanpassen: de radar onthoudt per zoekterm en wijk wat al gescand is, dus er wordt niets overgeslagen of dubbel gedaan.
- **Budget**: maandlimiet en hoeveel per scan.
- **Uitsluiten**: activiteiten of woorden in de naam die je niet wil zien.
- **Jij**: je naam, bedrijf en website voor de openingszin.

## Op je eigen computer draaien (niet nodig)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m radar demo     # app met voorbeeldzaken, zonder sleutels
python -m radar serve    # open http://localhost:8000
cp .env.voorbeeld .env   # vul je sleutels in, dan:
python -m radar check
python -m radar scan
```

Testen zonder internet: `python tests/test_offline.py`.

## Regels om rekening mee te houden

Ik ben geen jurist; laat het bij twijfel nakijken (bijvoorbeeld bij Unizo).

- **Eenmanszaken** zijn natuurlijke personen. KBO-gegevens over personen mogen niet gebruikt worden
  voor direct marketing, daarom laat de radar ze uit de KBO weg. Eenmanszaken met een openbaar
  Google-profiel vind je wel via de gebiedsscan.
- **Mailen** zonder toestemming mag enkel naar algemene adressen van vennootschappen (zoals info@).
  Langsgaan kan altijd. Bel je? Bedrijfsnummers kunnen op de Bel-me-niet-meer-lijst staan.
- **Google-gegevens** mag je niet onbeperkt bijhouden; de radar ververst ze regelmatig en ruimt
  zaken op die niet meer opduiken.
- Wees duidelijk over wie je bent: starters krijgen vaak nepfacturen en zijn terecht wantrouwig.

## Problemen oplossen

- **"Dat wachtwoord klopt niet"**: het wachtwoord in de app moet exact gelijk zijn aan
  `RADAR_PASSWORD`. Veranderd? Verwijder dan `data/state.enc.json` in je repository en scan opnieuw.
- **De kaart blijft leeg**: controleer sleutel 2 (stap 3): Maps JavaScript API aan, en je
  github.io-adres bij de websitebeperking. De radar werkt intussen gewoon.
- **KBO overgeslagen**: in het scanoverzicht (Actions → laatste run) en in de app onder Meer staat
  waarom. Tot je toegang hebt, toont de radar de zaken uit de Google-gebiedsscan.
- **Google weigert de sleutel**: staat Places API (New) aan en is facturering gekoppeld?
- **De wekelijkse scan stopte**: GitHub pauzeert geplande scans na 60 dagen zonder activiteit. De
  radar bewaart elke week resultaten, dus dat gebeurt normaal niet. Anders: Actions → Enable.
