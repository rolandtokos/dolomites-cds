"""
MeteoTrentino historikus adatportál technikai vizsgálata
=========================================================

Mit csinál ez a script?
-----------------------
A MeteoTrentino hivatalos historikus adatportáljának
HTML-oldalát tölti le és technikailag megvizsgálja.

A script NEM tölt még le meteorológiai adatokat.

A célja annak kiderítése, hogy a historikus webalkalmazás:

- milyen HTML formokat használ,
- milyen szerver-végpontokra küld kéréseket,
- milyen JavaScript fájlokat tölt be,
- található-e benne download, export, CSV vagy AJAX végpont,
- hogyan hivatkozik az állomásokra és a paraméterekre.

Miért van erre szükség?
-----------------------
A MeteoTrentino hivatalos historikus felülete képes:

- állomás kiválasztására,
- meteorológiai paraméter kiválasztására,
- időszak megadására,
- időbeli felbontás kiválasztására,
- CSV letöltésére.

Ahhoz, hogy a szakdolgozati pipeline reprodukálható legyen,
nem szeretnénk több tucat állomás adatait kézzel letölteni.

Először megkeressük azt a háttér-végpontot, amelyet maga
a hivatalos weboldal is használ.

Ezután külön downloader scriptet tudunk készíteni,
amely automatizálja a historikus adatok begyűjtését.

Hivatalos historikus portál:
http://storico.meteotrentino.it/web.htm
"""

from html.parser import HTMLParser
from pathlib import Path
import re
import urllib.parse
import urllib.request


# ------------------------------------------------------------
# 1. ADATFORRÁS
# ------------------------------------------------------------

# A MeteoTrentino hivatalos útmutatója
# erre a külön historikus webalkalmazásra mutat.
PORTAL_URL = (
    "http://storico.meteotrentino.it/web.htm"
)


# ------------------------------------------------------------
# 2. OUTPUT
# ------------------------------------------------------------

# Az eredeti HTML-t változtatás nélkül eltesszük,
# hogy később is vissza lehessen nézni.
RAW_OUTPUT_DIR = Path(
    "data/raw/stations/meteotrentino"
)


RAW_HTML_FILE = (
    RAW_OUTPUT_DIR
    /
    "meteotrentino_historical_portal.html"
)


# ------------------------------------------------------------
# 3. KERESÉSI KULCSSZAVAK
# ------------------------------------------------------------

# Ezekre a technikai kifejezésekre külön rákeresünk
# a HTML-ben, mert gyakran API- vagy export-végpontokra
# utalnak.
INTERESTING_KEYWORDS = (
    "csv",
    "download",
    "export",
    "ajax",
    "json",
    "xml",
    "service",
    "storico",
    "station",
    "stazione",
    "parameter",
    "parametro",
    "query",
    "generate",
    "genera",
)


# ------------------------------------------------------------
# 4. EGYSZERŰ HTML PARSER
# ------------------------------------------------------------

class PortalHTMLParser(HTMLParser):
    """
    Kigyűjti a historikus portál HTML-jéből
    a számunkra fontos technikai elemeket.

    Gyűjtjük:

    - form elemeket,
    - JavaScript fájlokat,
    - linkeket,
    - iframe-eket.

    Nem kell teljes böngészőmotor, mert első körben
    csak a HTML struktúráját szeretnénk megismerni.
    """

    def __init__(self):
        super().__init__()

        self.forms = []
        self.scripts = []
        self.links = []
        self.iframes = []


    def handle_starttag(
        self,
        tag,
        attrs,
    ):
        """
        Minden HTML nyitó taget megvizsgál.
        """

        # Az attribútumlistát dictionary-vé alakítjuk,
        # hogy könnyebb legyen kezelni.
        attributes = dict(
            attrs
        )


        # ----------------------------------------------------
        # HTML FORM
        # ----------------------------------------------------

        if tag.lower() == "form":

            self.forms.append(
                {
                    "action": attributes.get(
                        "action"
                    ),

                    "method": attributes.get(
                        "method"
                    ),

                    "id": attributes.get(
                        "id"
                    ),

                    "name": attributes.get(
                        "name"
                    ),
                }
            )


        # ----------------------------------------------------
        # JAVASCRIPT
        # ----------------------------------------------------

        elif tag.lower() == "script":

            source = attributes.get(
                "src"
            )


            if source:

                self.scripts.append(
                    source
                )


        # ----------------------------------------------------
        # LINK
        # ----------------------------------------------------

        elif tag.lower() == "a":

            href = attributes.get(
                "href"
            )


            if href:

                self.links.append(
                    href
                )


        # ----------------------------------------------------
        # IFRAME
        # ----------------------------------------------------

        elif tag.lower() == "iframe":

            source = attributes.get(
                "src"
            )


            if source:

                self.iframes.append(
                    source
                )


# ------------------------------------------------------------
# 5. PORTÁL LETÖLTÉSE
# ------------------------------------------------------------

def download_portal() -> str:
    """
    Letölti a MeteoTrentino historikus portál HTML-oldalát.

    A válasz eredeti formáját külön fájlban is megőrizzük.
    """

    RAW_OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    print(
        "MeteoTrentino historikus portál letöltése..."
    )


    # Böngészőhöz hasonló User-Agent-et használunk,
    # mert régebbi webalkalmazások néha blokkolják
    # az alapértelmezett Python HTTP-klienst.
    request = urllib.request.Request(
        PORTAL_URL,
        headers={
            "User-Agent": (
                "Mozilla/5.0 "
                "(X11; Linux x86_64) "
                "AppleWebKit/537.36 "
                "Chrome/154.0 Safari/537.36"
            ),

            "Accept": (
                "text/html,"
                "application/xhtml+xml,"
                "application/xml;q=0.9,*/*;q=0.8"
            ),
        },
    )


    try:

        with urllib.request.urlopen(
            request,
            timeout=60,
        ) as response:

            raw_content = (
                response.read()
            )


    except Exception as error:

        raise RuntimeError(
            "Nem sikerült elérni a MeteoTrentino "
            "historikus portált. "
            f"Hiba: {error}"
        ) from error


    # UTF-8-ként próbáljuk dekódolni.
    #
    # errors='replace' biztosítja, hogy egy esetleges
    # régi karakterkódolás miatt ne álljon le a script.
    html_text = raw_content.decode(
        "utf-8",
        errors="replace",
    )


    # Az eredeti HTML-t eltesszük.
    RAW_HTML_FILE.write_bytes(
        raw_content
    )


    print(
        f"  HTML méret: "
        f"{len(raw_content):,} byte"
    )


    print(
        f"  Mentve: "
        f"{RAW_HTML_FILE}"
    )


    return html_text


# ------------------------------------------------------------
# 6. RELATÍV URL-EK FELDOLGOZÁSA
# ------------------------------------------------------------

def make_absolute_url(
    value: str | None,
) -> str | None:
    """
    A relatív URL-eket teljes URL-lé alakítja.

    Például:

        js/app.js

    ->

        https://storico.meteotrentino.it/js/app.js
    """

    if not value:

        return None


    return urllib.parse.urljoin(
        PORTAL_URL,
        value,
    )


# ------------------------------------------------------------
# 7. KULCSSZAVAS TECHNIKAI KERESÉS
# ------------------------------------------------------------

def find_interesting_lines(
    html_text: str,
) -> list[str]:
    """
    Kikeresi azokat a HTML sorokat,
    amelyek technikailag érdekes kulcsszavakat tartalmaznak.

    Így könnyebben észrevehetjük például:

    - CSV exportot,
    - download URL-t,
    - AJAX hívást,
    - service endpointot.
    """

    interesting_lines = []


    for line in html_text.splitlines():

        normalized = (
            line
            .strip()
            .lower()
        )


        if not normalized:

            continue


        if any(
            keyword in normalized
            for keyword in INTERESTING_KEYWORDS
        ):

            # Nagyon hosszú JavaScript/HTML sorokat
            # levágunk, hogy az output olvasható maradjon.
            clean_line = (
                line
                .strip()
            )


            if len(clean_line) > 500:

                clean_line = (
                    clean_line[:500]
                    +
                    " ..."
                )


            interesting_lines.append(
                clean_line
            )


    return interesting_lines


# ------------------------------------------------------------
# 8. JAVASCRIPT FÁJLOK LETÖLTÉSE ÉS ÁTVIZSGÁLÁSA
# ------------------------------------------------------------

def inspect_javascript_files(
    script_urls: list[str],
) -> None:
    """
    Megpróbálja letölteni a portál saját JavaScript fájljait.

    Ezekben gyakran közvetlenül megtalálható:

    - AJAX endpoint,
    - export URL,
    - paraméternevek,
    - állomáskód kezelés,
    - CSV-generáló kérés.
    """

    print()

    print(
        "============================================"
    )

    print(
        "JAVASCRIPT VIZSGÁLAT"
    )

    print(
        "============================================"
    )


    for script_url in script_urls:

        absolute_url = make_absolute_url(
            script_url
        )


        if absolute_url is None:

            continue


        print()

        print(
            f"Script: {absolute_url}"
        )


        request = urllib.request.Request(
            absolute_url,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 "
                    "dolomites-cds-thesis"
                ),
            },
        )


        try:

            with urllib.request.urlopen(
                request,
                timeout=30,
            ) as response:

                content = (
                    response
                    .read()
                    .decode(
                        "utf-8",
                        errors="replace",
                    )
                )


        except Exception as error:

            print(
                f"  Nem olvasható: "
                f"{error}"
            )

            continue


        # Az érdekes technikai sorokat gyűjtjük ki.
        matches = []


        for line in content.splitlines():

            normalized = (
                line
                .lower()
            )


            if any(
                keyword in normalized
                for keyword in INTERESTING_KEYWORDS
            ):

                clean_line = (
                    line
                    .strip()
                )


                if len(clean_line) > 500:

                    clean_line = (
                        clean_line[:500]
                        +
                        " ..."
                    )


                matches.append(
                    clean_line
                )


        print(
            f"  Méret: {len(content):,} karakter"
        )


        print(
            f"  Érdekes sorok: {len(matches)}"
        )


        # Egy JavaScript fájlból legfeljebb
        # 15 sort írunk ki.
        for line in matches[:15]:

            print(
                f"    {line}"
            )


# ------------------------------------------------------------
# 9. FŐPROGRAM
# ------------------------------------------------------------

def main() -> None:
    """
    Lefuttatja a MeteoTrentino historikus
    webalkalmazás technikai vizsgálatát.
    """

    print()

    print(
        "============================================"
    )

    print(
        "METEOTRENTINO HISTORIKUS PORTÁL VIZSGÁLAT"
    )

    print(
        "============================================"
    )


    # --------------------------------------------------------
    # 9.1. HTML LETÖLTÉSE
    # --------------------------------------------------------

    html_text = download_portal()


    # --------------------------------------------------------
    # 9.2. HTML PARSOLÁSA
    # --------------------------------------------------------

    parser = PortalHTMLParser()

    parser.feed(
        html_text
    )


    # --------------------------------------------------------
    # 9.3. FORMOK
    # --------------------------------------------------------

    print()

    print(
        "HTML FORMOK:"
    )


    if not parser.forms:

        print(
            "  Nincs HTML form."
        )


    for form in parser.forms:

        print(
            f"  - action={form['action']} | "
            f"method={form['method']} | "
            f"id={form['id']} | "
            f"name={form['name']}"
        )


    # --------------------------------------------------------
    # 9.4. JAVASCRIPT FÁJLOK
    # --------------------------------------------------------

    print()

    print(
        "JAVASCRIPT FÁJLOK:"
    )


    for script in parser.scripts:

        print(
            f"  - {make_absolute_url(script)}"
        )


    # --------------------------------------------------------
    # 9.5. IFRAME-EK
    # --------------------------------------------------------

    print()

    print(
        "IFRAME-EK:"
    )


    if not parser.iframes:

        print(
            "  Nincs iframe."
        )


    for iframe in parser.iframes:

        print(
            f"  - {make_absolute_url(iframe)}"
        )


    # --------------------------------------------------------
    # 9.6. ÉRDEKES LINKEK
    # --------------------------------------------------------

    print()

    print(
        "ÉRDEKES LINKEK:"
    )


    interesting_links = []


    for link in parser.links:

        normalized = (
            link
            .lower()
        )


        if any(
            keyword in normalized
            for keyword in INTERESTING_KEYWORDS
        ):

            interesting_links.append(
                link
            )


    if not interesting_links:

        print(
            "  Nem találtunk kulcsszavas linket."
        )


    for link in interesting_links:

        print(
            f"  - {make_absolute_url(link)}"
        )


    # --------------------------------------------------------
    # 9.7. ÉRDEKES HTML SOROK
    # --------------------------------------------------------

    interesting_lines = (
        find_interesting_lines(
            html_text
        )
    )


    print()

    print(
        "ÉRDEKES HTML SOROK:"
    )


    print(
        f"  Találatok száma: "
        f"{len(interesting_lines)}"
    )


    # Csak az első 30 találatot írjuk ki.
    for line in interesting_lines[:30]:

        print(
            f"  {line}"
        )


    # --------------------------------------------------------
    # 9.8. JAVASCRIPT ÁTVIZSGÁLÁSA
    # --------------------------------------------------------

    inspect_javascript_files(
        parser.scripts
    )


    print()

    print(
        "============================================"
    )

    print(
        "HISTORIKUS PORTÁL DIAGNOSZTIKA KÉSZ ✅"
    )

    print(
        "============================================"
    )


# ------------------------------------------------------------
# 10. SCRIPT INDÍTÁSA
# ------------------------------------------------------------

# Csak közvetlen futtatáskor indul el.
if __name__ == "__main__":
    main()