# <img src="ribx_viewer/icon.png" alt="" width="40" align="absmiddle"> RibX Viewer & Controle

![QGIS 3.34+ | 4](https://img.shields.io/badge/QGIS-3.34%2B%20%7C%204-589632?logo=qgis&logoColor=white)
![versie 0.2.1](https://img.shields.io/badge/versie-0.2.1-009688)
![RibX 1.3 | 1.5.1](https://img.shields.io/badge/RibX-1.3%20%7C%201.5.1-1E293B)
![getest op Windows | Linux](https://img.shields.io/badge/getest%20op-Windows%20%7C%20Linux-2E7D32)
[![licentie MIT](https://img.shields.io/badge/licentie-MIT-FFBA08)](LICENSE)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25302231.svg)](https://doi.org/10.5281/zenodo.25302231)

QGIS plugin that puts a RibX sewer inspection file (1.3 and 1.5.1, the Dutch exchange format) on the map
and shows what is missing from the delivery. The interface and the manual are in Dutch.

Een QGIS-plugin die een RibX-bestand van een rioolinspectie op de kaart zet en laat zien wat er aan de
levering ontbreekt. Gratis en zonder account, voor QGIS 3.34 en nieuwer (ook QGIS 4). Getest op Windows en
Linux.

## Wat de plugin doet

- **RibX openen.** Leidingen, putten en waarnemingen staan meteen op de kaart. De plugin bewaart ze als
  GeoPackage naast de RibX; is die map alleen-lezen, dan vraagt hij om een andere map.
- **Waarneming bekijken.** Klik op een punt voor de code met een korte omschrijving uit het GWSW, de foto en
  de film. Staat VLC op de computer, dan start de film op de tellerstand van de waarneming.
- **Controle.** Het paneel somt op wat ontbreekt of niet klopt: foto's en films die niet zijn meegeleverd,
  leidingen zonder ligging, te korte inspecties en onbekende codes. Dubbelklik op een regel en de kaart gaat
  naar die leiding. Het rapport sla je op als HTML.
- **Ligging uit PDOK.** Heeft een leiding geen coördinaten, dan kan de plugin de putten opzoeken in de
  rioleringsgegevens op PDOK.

De controle kijkt naar de levering zelf: wat er is meegeleverd en of het bij elkaar past. Hij vervangt de
GWSW-validator van Stichting RIONED niet.

## Installeren

In QGIS: **Plug-ins > Plug-ins beheren en installeren**, zoek bij **Alles** op **RibX** en klik op
**Plug-in installeren**. Een zip-bestand maak je zelf met `python3 scripts/package.py` en installeer je met
**Installeren vanuit ZIP**.

VLC is niet nodig, maar dan opent de film in de standaardspeler en begint hij aan het begin.

## Handleiding

De handleiding gaat mee met de plugin: **Plug-ins > RibX Viewer & Controle > Handleiding**, of
`ribx_viewer/handleiding.pdf`. De bron staat in `docs/handleiding/`; alle voorbeelden daarin zijn verzonnen.
Online staan de stappen met schermafdrukken in de blog
[RibX in QGIS: openen, bekijken en controleren](https://urbanvue.nl/ribx-in-qgis/).

## Je bestanden

Je bestanden blijven op je eigen computer. Alleen putnamen gaan naar PDOK, en alleen als je daar ja op zegt.
Verder stuurt de plugin niets over internet.

## Codes

De korte omschrijvingen bij de codes komen uit het GWSW 1.7.0 van Stichting RIONED (data.gwsw.nl) en staan
in `ribx_viewer/core/codes.csv`. Deze plugin is geen product van Stichting RIONED.

## Ontwikkelen

`ribx_viewer/core/` importeert nooit `qgis` en is zonder QGIS te testen; `ribx_viewer/gui/` wel.

```bash
python3 -m pytest tests/core -q                        # kern, zonder QGIS
QT_QPA_PLATFORM=offscreen python3 -m pytest tests -q   # alles, met de Python van QGIS
```

Of in een wegwerpcontainer met QGIS 4 (Qt6), als gewone gebruiker:

```bash
docker run --rm --user $(id -u):$(id -g) -v $PWD:/src:ro -w /src -e QT_QPA_PLATFORM=offscreen \
  -e PYTHONDONTWRITEBYTECODE=1 -e HOME=/tmp qgis/qgis:4.4 python3 -m pytest tests -q -p no:cacheprovider
```

`scripts/handtest.py` doorloopt de handtest in een echte QGIS (uitleg bovenin het script),
`scripts/package.py` maakt de zip en `scripts/maak_iconen.py` tekent de iconen.

## Meldingen

Een fout of een wens: maak een issue aan op GitHub of mail naar info@urbanvue.nl.

## Zie ook

- [BEFDSS Viewer & Controle](https://github.com/UrbanVue/befdss-viewer): dezelfde plugin voor BEFDSS, het
  Belgische uitwisselformaat.
- [RIO](https://urbanvue.nl/rio/): AI-rioolinspectie van UrbanVue, van inspectiefilm tot rapport op één
  scherm (in ontwikkeling).

## Licentie

MIT, zie `LICENSE`.

Gemaakt door [UrbanVue](https://urbanvue.nl).
