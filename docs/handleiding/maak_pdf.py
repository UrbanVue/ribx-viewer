#!/usr/bin/env python3
"""Maak de handleiding ribx_viewer/handleiding.pdf uit de tekst hieronder en de beelden.

De beelden komen uit `beelden/` naast dit script (zie README.md hoe je ze opnieuw maakt).
Huisstijl UrbanVue: Inter, kopjes in #009688, logo op elke pagina, paginanummer onderaan.

Gebruik: python maak_pdf.py

Exit-codes: 0 gelukt, 30 een beeld of lettertype ontbreekt of schrijven mislukt.
"""

from __future__ import annotations

import html
import logging
import re
import sys
from pathlib import Path

from PIL import Image as PILImage
from PIL import ImageChops
from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Image,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
IMAGES = HERE / "beelden"
OUT = ROOT / "ribx_viewer" / "handleiding.pdf"
LOGO = Path.home() / "urbanvue-cv/img/logo_urbanvue_final.png"
FONTS = Path.home() / ".fonts/extras/ttf"
VERSION = "0.2.1"
DATE = "december 2026"

PRIMARY = HexColor("#009688")
CTA = HexColor("#FFBA08")
TEXT = HexColor("#1E293B")
MUTED = HexColor("#64748B")
TINT = HexColor("#E0F2F1")
LINE = HexColor("#CBD5E1")
WIDTH = A4[0] - 4 * cm

log = logging.getLogger("maak_pdf")


def _fonts() -> None:
    for name, file in (
        ("Inter", "Inter-Regular.ttf"),
        ("Inter-Bold", "Inter-Bold.ttf"),
        ("Inter-Italic", "Inter-Italic.ttf"),
        ("Inter-BoldItalic", "Inter-BoldItalic.ttf"),
    ):
        pdfmetrics.registerFont(TTFont(name, str(FONTS / file)))
    pdfmetrics.registerFontFamily(
        "Inter",
        normal="Inter",
        bold="Inter-Bold",
        italic="Inter-Italic",
        boldItalic="Inter-BoldItalic",
    )


STYLES = {
    "title": ParagraphStyle(
        "title", fontName="Inter-Bold", fontSize=28, leading=33, textColor=PRIMARY
    ),
    "subtitle": ParagraphStyle(
        "subtitle", fontName="Inter", fontSize=14, leading=18, textColor=TEXT
    ),
    "h1": ParagraphStyle(
        "h1",
        fontName="Inter-Bold",
        fontSize=18,
        leading=22,
        textColor=PRIMARY,
        spaceBefore=4,
        spaceAfter=8,
    ),
    "h2": ParagraphStyle(
        "h2",
        fontName="Inter-Bold",
        fontSize=12,
        leading=15,
        textColor=PRIMARY,
        spaceBefore=10,
        spaceAfter=4,
    ),
    "body": ParagraphStyle(
        "body",
        fontName="Inter",
        fontSize=10,
        leading=13,
        textColor=TEXT,
        spaceAfter=6,
    ),
    "step": ParagraphStyle(
        "step",
        fontName="Inter",
        fontSize=10,
        leading=13,
        textColor=TEXT,
        leftIndent=16,
        bulletIndent=0,
        spaceAfter=4,
    ),
    "caption": ParagraphStyle(
        "caption",
        fontName="Inter-Italic",
        fontSize=8.5,
        leading=11,
        textColor=MUTED,
        spaceBefore=3,
        spaceAfter=10,
    ),
    "cell": ParagraphStyle(
        "cell", fontName="Inter", fontSize=9, leading=11.5, textColor=TEXT
    ),
    "head": ParagraphStyle(
        "head",
        fontName="Inter-Bold",
        fontSize=9,
        leading=11.5,
        textColor=HexColor("#FFFFFF"),
    ),
    "url": ParagraphStyle(
        "url",
        fontName="Courier",
        fontSize=8,
        leading=11,
        textColor=TEXT,
        leftIndent=16,
        spaceAfter=6,
    ),
    "small": ParagraphStyle(
        "small", fontName="Inter", fontSize=9, leading=12, textColor=MUTED
    ),
}


def _markup(text: str) -> str:
    """Tekst veilig voor Paragraph; **vet** wordt <b>vet</b>."""
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", html.escape(text, quote=False))


def p(text: str, style: str = "body") -> Paragraph:
    return Paragraph(_markup(text), STYLES[style])


def h1(text: str) -> Paragraph:
    return p(text, "h1")


def h2(text: str) -> Paragraph:
    return p(text, "h2")


def steps(*items: str) -> list[Paragraph]:
    return [
        Paragraph(_markup(item), STYLES["step"], bulletText=f"{n}.")
        for n, item in enumerate(items, start=1)
    ]


def bullets(*items: str) -> list[Paragraph]:
    return [Paragraph(_markup(item), STYLES["step"], bulletText="•") for item in items]


def url(text: str) -> Paragraph:
    return Paragraph(html.escape(text, quote=False), STYLES["url"])


def _trimmed(name: str) -> Path:
    """Het beeld zonder lege rand onderaan (een paneel is vaak hoger dan zijn inhoud)."""
    path = IMAGES / name
    img = PILImage.open(path).convert("RGB")
    background = PILImage.new(
        "RGB", img.size, img.getpixel((img.width - 2, img.height - 2))
    )
    box = ImageChops.difference(img, background).getbbox()
    if not box or box[3] >= img.height - 4:
        return path
    out = ROOT / "build" / "handleiding" / "bijgesneden" / name
    out.parent.mkdir(parents=True, exist_ok=True)
    img.crop((0, 0, img.width, min(img.height, box[3] + 12))).save(out)
    return out


def figure(
    name: str, width_cm: float, caption: str | None = None, trim=False, keep=True
):
    """Een beeld op de gegeven breedte, met het onderschrift eronder.

    Met keep=False een gewone lijst, voor in een tabelcel.
    """
    path = _trimmed(name) if trim else IMAGES / name
    with PILImage.open(path) as img:
        aspect = img.height / img.width
    width = min(width_cm * cm, WIDTH)
    image = Image(str(path), width=width, height=width * aspect)
    image.hAlign = "LEFT"
    parts = [Spacer(1, 4), image]
    if caption:
        parts.append(p(caption, "caption"))
    else:
        parts.append(Spacer(1, 8))
    return KeepTogether(parts) if keep else parts


def table(rows: list[list[str]], widths: list[float]) -> Table:
    """Tabel met kop in de huiskleur en witte tekst."""
    data = [[Paragraph(_markup(c), STYLES["head"]) for c in rows[0]]]
    data += [[Paragraph(_markup(c), STYLES["cell"]) for c in row] for row in rows[1:]]
    t = Table(data, colWidths=[w * cm for w in widths], repeatRows=1, hAlign="LEFT")
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), PRIMARY),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LINEBELOW", (0, 1), (-1, -1), 0.4, LINE),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    return t


def box(flowables: list, title: str) -> Table:
    """Gekleurd kader met een kopje, voor de snelle start."""
    inner = [p(title, "h2")] + flowables
    t = Table([[inner]], colWidths=[WIDTH], hAlign="LEFT")
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), TINT),
                ("LINEBEFORE", (0, 0), (0, -1), 3, PRIMARY),
                ("LEFTPADDING", (0, 0), (-1, -1), 12),
                ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    return t


def _logo(width_cm: float) -> tuple[float, float]:
    with PILImage.open(LOGO) as img:
        aspect = img.height / img.width
    return width_cm * cm, width_cm * cm * aspect


def _first_page(canvas, doc) -> None:
    w, h = _logo(5)
    canvas.drawImage(str(LOGO), 2 * cm, A4[1] - 2 * cm - h, w, h, mask="auto")
    _footer(canvas, doc)


def _later_pages(canvas, doc) -> None:
    w, h = _logo(3)
    canvas.drawImage(
        str(LOGO), A4[0] - 2 * cm - w, A4[1] - 1.2 * cm - h, w, h, mask="auto"
    )
    canvas.setFont("Inter", 8)
    canvas.setFillColor(MUTED)
    canvas.drawString(
        2 * cm, A4[1] - 1.2 * cm - h + 2, "Handleiding RibX Viewer & Controle"
    )
    _footer(canvas, doc)


def _footer(canvas, doc) -> None:
    canvas.setFont("Inter", 8)
    canvas.setFillColor(MUTED)
    canvas.drawCentredString(A4[0] / 2, 1.2 * cm, f"UrbanVue | Pagina {doc.page}")


def content() -> list:
    story: list = [Spacer(1, 3.2 * cm)]
    story += [
        p("RibX Viewer & Controle", "title"),
        Spacer(1, 6),
        p("Handleiding bij de plugin voor QGIS", "subtitle"),
        Spacer(1, 18),
        p(
            "Met deze plugin zet je een RibX-bestand van een rioolinspectie op de kaart "
            "in QGIS. Je bekijkt per waarneming de code, de foto en de film, en je ziet "
            "in één lijst wat er aan de levering ontbreekt of niet klopt."
        ),
        figure(
            "waarneming-scherm.png",
            17,
            "De plugin in QGIS: de leidingen op de kaart, rechts een waarneming met "
            "foto, onder de controle.",
        ),
        Spacer(1, 10),
        p(f"Versie {VERSION} · {DATE}", "small"),
        PageBreak(),
    ]

    story += [
        h1("In het kort"),
        p("De plugin doet vier dingen:"),
        *bullets(
            "Hij leest een RibX-bestand, versie 1.3 en 1.5.1.",
            "Hij zet de leidingen, putten en waarnemingen op de kaart en bewaart ze in "
            "een GeoPackage naast de RibX.",
            "Hij toont per waarneming de code, de gegevens, de foto en de film; met VLC "
            "start de film meteen bij de waarneming.",
            "Hij controleert de levering: ontbrekende foto's en films, de ligging, de "
            "geïnspecteerde lengte en onbekende codes.",
        ),
        Spacer(1, 8),
        box(
            steps(
                "Kies **Plug-ins > RibX Viewer & Controle > RibX openen...** en kies het "
                "bestand.",
                "Zet **Waarneming bekijken** aan en klik op een punt op de kaart.",
                "Kijk in het paneel **Controle** wat er ontbreekt. Dubbelklik op een "
                "regel en de kaart gaat naar die leiding.",
            ),
            "Zo begin je",
        ),
        Spacer(1, 8),
        h2("Wat je nodig hebt"),
        *bullets(
            "QGIS 3.34 of nieuwer.",
            "De RibX met de foto's en films ernaast, in dezelfde map of één map dieper.",
            "Geen account. Internet is alleen nodig voor de achtergrondkaart en, als je "
            "dat wilt, het opzoeken van putten in PDOK.",
        ),
        h2("Inhoud"),
        *steps(
            "Installeren",
            "Een achtergrondkaart van PDOK",
            "Een RibX openen",
            "De kaart lezen",
            "Een waarneming bekijken",
            "De controle",
            "Foto's in een andere map, en het rapport",
            "Vragen",
        ),
        PageBreak(),
    ]

    story += [
        h1("1. Installeren"),
        h2("Uit een zip-bestand"),
        *steps(
            "Kies **Plug-ins > Plug-ins beheren en installeren** en dan **Installeren "
            "vanuit ZIP**.",
            f"Kies het bestand ribx_viewer-{VERSION}.zip en klik op **Plug-in installeren**.",
        ),
        h2("Uit de lijst met plug-ins van QGIS"),
        p(
            "Dit werkt zodra de plugin in de lijst van QGIS staat. Tot die tijd gebruik "
            "je het zip-bestand."
        ),
        *steps(
            "Kies **Plug-ins > Plug-ins beheren en installeren**.",
            "Zoek bij **Alles** op **RibX** en klik op **Plug-in installeren**.",
        ),
        p(
            "Daarna staat de plugin in het menu **Plug-ins**, met daaronder ook deze "
            "handleiding. In de werkbalk staan twee knoppen: **RibX openen** (een "
            "leiding met een loep) en **Waarneming bekijken** (een wijzer op een rode "
            "stip)."
        ),
        figure("menu.png", 5.2, "Het menu van de plugin onder Plug-ins."),
        figure("knoppen.png", 2.4, "De twee knoppen in de werkbalk."),
        Spacer(1, 10),
    ]

    story += [
        h1("2. Een achtergrondkaart van PDOK"),
        p(
            "De plugin zet alleen de riolering op de kaart. Een ondergrond voeg je één "
            "keer toe; QGIS onthoudt de verbinding."
        ),
        *steps(
            "Zet het project in RD New: klik rechtsonder in QGIS op de knop met de EPSG-"
            "code en kies **EPSG:28992**.",
            "Klik in het paneel **Browser** met de rechtermuisknop op **WMS/WMTS** en "
            "kies **Nieuwe verbinding**.",
            "Vul een naam in, bijvoorbeeld **PDOK achtergrondkaart**, en bij URL:",
        ),
        url(
            "https://service.pdok.nl/brt/achtergrondkaart/wmts/v2_0"
            "?request=GetCapabilities&service=WMTS"
        ),
        *[
            Paragraph(_markup(t), STYLES["step"], bulletText=f"{n}.")
            for n, t in (
                (
                    4,
                    "Klik op **OK**, klap de verbinding open en sleep **grijs** of "
                    "**standaard** naar de kaart.",
                ),
                (5, "Sleep de achtergrondkaart in het paneel **Lagen** naar onderen."),
            )
        ],
        p("Liever een luchtfoto? Maak op dezelfde manier een verbinding met"),
        url(
            "https://service.pdok.nl/hwh/luchtfotorgb/wmts/v1_0"
            "?request=GetCapabilities&service=WMTS"
        ),
        p("en kies de laag **Actueel_orthoHR**."),
        PageBreak(),
    ]

    story += [
        h1("3. Een RibX openen"),
        *steps(
            "Klik op **RibX openen** (de knop, of via het menu).",
            "Kies het bestand. Een RibX heet meestal .ribx, soms .xml.",
        ),
        p(
            "De plugin leest het bestand op de achtergrond; je kunt intussen gewoon "
            "doorwerken. Daarna staat in het paneel **Lagen** een groep met de naam van "
            "het bestand, met **Waarnemingen**, **Putten**, **Leidingen** en de tabel "
            "**Controle**. Bovenaan de kaart verschijnt een regel met de versie en de "
            "aantallen, en onderaan opent het paneel **Controle**."
        ),
        figure(
            "overzicht.png",
            17,
            "Na het openen: de leidingen op de kaart, links de lagen, onder de controle.",
        ),
        h2("Waar de gegevens blijven"),
        p(
            "De plugin schrijft een GeoPackage naast de RibX, met dezelfde naam en .gpkg "
            "erachter. Dat bestand open je later weer in QGIS, of in een ander GIS. Kan "
            "de plugin niet in die map schrijven, bijvoorbeeld op een netwerkschijf "
            "zonder schrijfrecht, dan vraagt hij een andere map. Open je dezelfde RibX "
            "nog een keer, dan vervangt hij de lagen; je krijgt ze niet dubbel."
        ),
        h2("Leidingen zonder ligging"),
        p(
            "Heeft een leiding in de RibX geen coördinaten, dan vraagt de plugin of hij "
            "de putten mag opzoeken in PDOK. Alleen de putnamen gaan dan over internet. "
            "Kies je **Nee**, dan staat die leiding niet op de kaart en meldt de "
            "controle **Leiding zonder ligging**."
        ),
        figure("pdok-vraag.png", 9.5, "De vraag over PDOK."),
        PageBreak(),
    ]

    story += [
        h1("4. De kaart lezen"),
        table(
            [
                ["Laag", "Wat je ziet"],
                [
                    "Leidingen",
                    "Grijs is in orde. Oranje heeft een waarschuwing en rood een fout "
                    "uit de controle.",
                ],
                ["Putten", "Witte cirkel met de putnaam erbij."],
                [
                    "Waarnemingen",
                    "De kleur hoort bij de groep van de code: paars BA (constructie), "
                    "groen BB (werking), blauw BC (inventarisatie), grijs BD (overig) en "
                    "zwart een onbekende code.",
                ],
                [
                    "Vorm",
                    "Een cirkel is een waarneming van de inspecteur. Een ruit is later "
                    "toegevoegd met RIO: AI vond het defect in de film en bij het "
                    "nakijken is de waarneming goedgekeurd.",
                ],
            ],
            [3.2, 13.8],
        ),
        Spacer(1, 6),
        figure(
            "kaart.png",
            13,
            "Leidingen met waarnemingen. L03 is oranje (afgebroken), L04 rood (foto "
            "ontbreekt). De ruit op L02 is toegevoegd met RIO.",
        ),
        p(
            "Bij een waarneming staat onder de code een korte omschrijving, bijvoorbeeld "
            "BBA Wortels. Die omschrijvingen komen uit het GWSW, het Gegevenswoordenboek "
            "Stedelijk Water van Stichting RIONED (versie 1.7.0). De legenda in het "
            "paneel **Lagen** zegt welke kleur bij welke groep hoort."
        ),
        PageBreak(),
    ]

    story += [
        h1("5. Een waarneming bekijken"),
        *steps(
            "Zet **Waarneming bekijken** aan, met de knop of via het menu.",
            "Klik op een punt op de kaart.",
        ),
        p("Rechts opent het paneel **Waarneming** met:"),
        *bullets(
            "de code met een korte omschrijving, en de leiding;",
            "de kenmerken, maten, klokstand en afstand; bij een doorlopende waarneming "
            "ook tot waar die loopt;",
            "de opmerking van de inspecteur, als die er is;",
            "de foto: klik erop om hem groot te openen;",
            "de film met de tellerstand. Staat VLC op je computer, dan heet de knop "
            "**Film openen op** met de tellerstand erachter, en start de film meteen bij "
            "de waarneming. Zonder VLC opent de film in je eigen speler en zegt het "
            "paneel naar welke tellerstand je spoelt. Een .ipf opent alleen als de "
            "IBAK-viewer op je computer staat.",
        ),
        Table(
            [
                [
                    figure(
                        "waarneming.png",
                        7.6,
                        "Een waarneming van de inspecteur.",
                        trim=True,
                        keep=False,
                    ),
                    figure(
                        "waarneming-rio.png",
                        7.6,
                        "Een waarneming die is toegevoegd met RIO.",
                        trim=True,
                        keep=False,
                    ),
                ]
            ],
            colWidths=[8.5 * cm, 8.5 * cm],
            hAlign="LEFT",
            style=TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ]
            ),
        ),
        p(
            "Staat er **Foto ... niet gevonden**, dan noemt de RibX een foto die niet bij "
            "de levering zit. Zie hoofdstuk 7 als de foto's in een andere map staan."
        ),
        PageBreak(),
    ]

    story += [
        h1("6. De controle"),
        p(
            "Het paneel **Controle** opent vanzelf na het laden. De eerste regel noemt de "
            "versie, de tekenset en de aantallen. De tweede regel zegt wat er wel in de "
            "RibX staat maar niet op de kaart komt, zoals putinspecties en reinigingen."
        ),
        p(
            "Deze controle is een praktische leveringscheck en vervangt de "
            "GWSW-validator van Stichting RIONED niet. Dat staat ook in het paneel en "
            "in het rapport."
        ),
        p(
            "Daaronder staan de bevindingen, eerst de fouten, dan de waarschuwingen en de "
            "meldingen. **Dubbelklik op een regel** en de kaart zoomt naar die leiding "
            "en selecteert hem (geel)."
        ),
        figure("controle.png", 17, "Het paneel Controle met de bevindingen."),
        figure(
            "zoom-naar-leiding.png",
            17,
            "Na een dubbelklik op de regel van L04: de kaart staat op de leiding.",
        ),
        PageBreak(),
        h2("Alle controles"),
        table(
            [
                ["Controle", "Ernst", "Wat het betekent"],
                [
                    "Foto ontbreekt",
                    "Fout",
                    "De RibX noemt een foto die niet naast de RibX staat (of in de map die "
                    "je koos).",
                ],
                [
                    "Film ontbreekt",
                    "Fout",
                    "Hetzelfde voor een film, van de leiding of van een waarneming.",
                ],
                [
                    "Leiding zonder ligging",
                    "Fout",
                    "Geen bruikbare coördinaten in de RibX en niet gevonden in PDOK.",
                ],
                [
                    "Coördinaat buiten Nederland",
                    "Fout",
                    "Een coördinaat valt buiten het bereik van RD.",
                ],
                [
                    "Onbekende hoofdcode",
                    "Fout",
                    "De code staat niet in de lijst van leidingcodes.",
                ],
                [
                    "Doorlopend niet afgesloten",
                    "Fout",
                    "Een doorlopende waarneming begint (A1) maar eindigt nergens (B1).",
                ],
                [
                    "Lengte niet gehaald",
                    "Waarschuwing",
                    "Minder dan 95 % van de verwachte lengte geïnspecteerd, met de reden "
                    "als de inspecteur die opgaf. De grens van 95 % is een keuze van de "
                    "plugin; de regel noemt het percentage, zodat je zelf toetst aan de "
                    "eis in je bestek.",
                ],
                [
                    "Waarneming voorbij de leiding",
                    "Waarschuwing",
                    "Een waarneming ligt verder dan de leiding op de kaart lang is.",
                ],
                [
                    "Put op twee plekken",
                    "Waarschuwing",
                    "Dezelfde putnaam ligt in twee inspecties meer dan 1 m uit elkaar.",
                ],
                [
                    "Begin- en eindput op dezelfde plek",
                    "Waarschuwing",
                    "De coördinaten van begin- en eindput liggen vrijwel op elkaar.",
                ],
                [
                    "Startpunt tegenstrijdig",
                    "Waarschuwing",
                    "Het startpunt in de kop noemt een andere put dan de beginknoop.",
                ],
                [
                    "Andere versie of tekenset",
                    "Melding",
                    "Het bestand is geen RibX 1.5.1 of niet in UTF-8.",
                ],
                [
                    "Ander coördinatenstelsel",
                    "Waarschuwing",
                    "Het bestand noemt een ander stelsel dan RD. De plugin leest de "
                    "coördinaten toch als RD: kijk of de leidingen op de goede plek "
                    "liggen. Staat er geen stelsel in, dan is het een melding.",
                ],
                ["Leeg veld", "Melding", "Een veld in de RibX is leeg."],
                [
                    "Twee inspecties van één leiding",
                    "Melding",
                    "Dezelfde leiding staat twee keer in het bestand.",
                ],
                [
                    "Niet getoond",
                    "Melding",
                    "Wat in de RibX staat maar niet op de kaart komt: metingen, "
                    "putinspecties, reinigingen, kolken en aansluitleidingen.",
                ],
                [
                    "PDOK niet gebruikt",
                    "Melding",
                    "Opzoeken in PDOK lukte niet of is afgebroken.",
                ],
                [
                    "Gemeente niet in PDOK",
                    "Melding",
                    "AAM is geen gemeente in PDOK; de melding zegt of de plugin in de "
                    "plaats (AAN) heeft gezocht.",
                ],
            ],
            [5.0, 2.6, 9.4],
        ),
        PageBreak(),
    ]

    story += [
        h1("7. Foto's in een andere map, en het rapport"),
        h2("Foto's en films in een andere map"),
        p(
            "De plugin zoekt foto's en films naast de RibX en één map dieper. Staan ze "
            "ergens anders, klik dan in het paneel **Controle** op **Map met foto's "
            "kiezen...** en kies de map. De plugin laadt de RibX opnieuw en zoekt dan "
            "ook in die map."
        ),
        h2("Rapport opslaan"),
        p(
            "**Rapport opslaan** schrijft de controle als webpagina naast de RibX, met "
            "_controle.html achter de naam, en opent hem in je browser. Bovenaan staan "
            "het bestand, de versie van de plugin en de datum en tijd. Handig om mee te "
            "sturen naar de inspecteur of de aannemer."
        ),
        figure("rapport.png", 15, "Het rapport in de browser.", trim=True),
        PageBreak(),
    ]

    story += [
        h1("8. Vragen"),
        h2("Ik zie Foto ontbreekt of Film ontbreekt. Wat nu?"),
        p(
            "De RibX noemt het bestand, maar het zit niet bij de levering. Vraag de "
            "inspecteur om de ontbrekende bestanden, of kies met **Map met foto's "
            "kiezen...** de map waar ze wel staan."
        ),
        h2("Een leiding staat niet op de kaart."),
        p(
            "Dan heeft de RibX geen bruikbare coördinaten voor die leiding en is hij ook "
            "niet in PDOK gevonden. De controle meldt dat als **Leiding zonder ligging**. "
            "Aansluitleidingen tekent de plugin niet; die tellen mee bij **Niet getoond**. "
            "Een putnaam kan in meer gemeenten voorkomen; in PDOK zoekt de plugin in de "
            "gemeente uit de RibX (AAM). Staat daar de opdrachtgever in, dan zoekt hij "
            "in de plaats (AAN), als die wel in PDOK staat, en meldt hij **Gemeente "
            "niet in PDOK**."
        ),
        h2("Hoe start de film bij de waarneming?"),
        p(
            "Zet VLC op je computer; dat is gratis, via videolan.org. De plugin vindt VLC "
            "vanzelf, op Windows, macOS en Linux. Een .ipf speelt VLC niet af; daarvoor "
            "is de viewer van IBAK nodig."
        ),
        h2("Ik zie geen ondergrond."),
        p("Voeg een achtergrondkaart van PDOK toe, zie hoofdstuk 2."),
        h2("Werkt de plugin zonder internet?"),
        p(
            "Ja. Alleen de achtergrondkaart en het opzoeken van putten in PDOK hebben "
            "internet nodig."
        ),
        h2("Wat stuurt de plugin naar buiten?"),
        p(
            "Niets, behalve putnamen naar PDOK als je op die vraag **Ja** zegt. De RibX, "
            "de foto's en de films blijven op je eigen computer."
        ),
        h2("Kan ik de gegevens in een ander programma gebruiken?"),
        p(
            "Ja. Het GeoPackage naast de RibX is een open formaat. Je opent het ook in "
            "bijvoorbeeld ArcGIS Pro."
        ),
        Spacer(1, 24),
        h1("Over deze plugin"),
        p(
            "RibX Viewer & Controle is gratis, werkt op je eigen computer en vraagt geen "
            "account. De plugin is gemaakt door UrbanVue. Van UrbanVue is ook RIO: "
            "daarin herkent AI de defecten in de inspectiefilm en codeert ze met de "
            "codes uit NEN-EN 13508-2. Jij beoordeelt elke waarneming; wat je "
            "goedkeurt, komt in het rapport en in de RibX. AI kijkt, jij beslist. "
            "Meer op urbanvue.nl."
        ),
        p(
            "RibX is een uitwisselformaat van Stichting RIONED; deze plugin is geen "
            "product van RIONED. De korte omschrijvingen bij de codes komen uit het GWSW "
            "1.7.0 van Stichting RIONED, data.gwsw.nl. De voorbeeldgegevens en beelden in "
            "deze handleiding zijn verzonnen.",
            "small",
        ),
    ]
    return story


def build() -> Path:
    _fonts()
    doc = SimpleDocTemplate(
        str(OUT),
        pagesize=A4,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=2.6 * cm,
        bottomMargin=2 * cm,
        title="Handleiding RibX Viewer & Controle",
        author="UrbanVue",
        subject="Handleiding",
        creator="UrbanVue",
    )
    doc.build(content(), onFirstPage=_first_page, onLaterPages=_later_pages)
    return OUT


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        out = build()
    except OSError as exc:
        log.error("Handleiding maken mislukt: %s", exc)
        return 30
    log.info("%s", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
