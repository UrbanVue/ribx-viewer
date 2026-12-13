# Handleiding

Bron van `ribx_viewer/handleiding.pdf`, die met de plugin meegaat (menu *Handleiding*).

| Bestand | Waarvoor |
|---------|----------|
| `maak_demo.py` | Verzonnen voorbeelddata: een RibX met zeven leidingen langs een woonstraat, getekende rioolbeelden en korte films. Elke leiding laat iets anders zien (zie de docstring). |
| `maak_beelden.py` | Schermafdrukken in een echte QGIS met die data, op de PDOK-achtergrondkaart. |
| `beelden/` | De schermafdrukken die in de PDF staan. |
| `maak_pdf.py` | De tekst van de handleiding en de opmaak in UrbanVue-huisstijl; schrijft de PDF. |

Alles in de handleiding is verzonnen: putnamen, leidingen, waarnemingen en beelden. Gebruik nooit klantdata,
want de PDF gaat met de plugin naar buiten.

## Alleen de tekst aangepast

```bash
~/dev/venv/bin/python docs/handleiding/maak_pdf.py
```

## Ook de beelden opnieuw

Nodig als er iets verandert in wat de gebruiker ziet. Draait QGIS in een Xephyr-venster met een eigen profiel,
zoals de handtest (uitleg bovenin `scripts/handtest.py`). Zet in dat profiel de taal op Nederlands, anders staan de menu's in het
Engels: in `<profielmap>/profiles/default/QGIS/QGIS3.ini` onder `[locale]` `userLocale=nl` en
`overrideFlag=true`. De achtergrondkaart komt live van PDOK.

```bash
~/dev/venv/bin/python docs/handleiding/maak_demo.py            # naar build/handleiding/demo
Xephyr :99 -screen 1600x1000 -no-host-grab &
DISPLAY=:99 QT_QPA_PLATFORM=xcb HANDLEIDING_RIBX=$PWD/build/handleiding/demo/voorbeeld.ribx \
  HANDLEIDING_UIT=$PWD/docs/handleiding/beelden \
  qgis --nologo --noversioncheck --profiles-path <profielmap> --code docs/handleiding/maak_beelden.py
google-chrome --headless=new --hide-scrollbars --window-size=1000,520 \
  --screenshot=$PWD/docs/handleiding/beelden/rapport.png \
  "file://$PWD/build/handleiding/demo/voorbeeld_controle.html"
~/dev/venv/bin/python docs/handleiding/maak_pdf.py
```

`maak_beelden.py` schrijft `log.txt` in de uitvoermap (gelukt of de fout) en sluit QGIS af; exitcode 0 als
alles gelukt is. Haal `log.txt` daarna weg, die hoort niet in git.

Controleer de PDF voor je hem commit: geen em-dash, geen paden of servernamen van deze machine, geen link
naar een website van GWSW. De afbakeningszin noemt de GWSW-validator wel, zonder link (besluit 13-12); de bron
van de code-omschrijvingen, data.gwsw.nl, staat er wel in.

```bash
pdftotext ribx_viewer/handleiding.pdf - | grep -nP '\x{2014}|~/|/home/|uv-server|server-[12]|(?<!data\.)gwsw\.nl'
# geen uitvoer = in orde
```
