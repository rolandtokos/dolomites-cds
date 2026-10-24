"""
MeteoTrentino historikus portál belső frame-jeinek vizsgálata
==============================================================

Mit csinál ez a script?
-----------------------
A MeteoTrentino régi historikus adatportáljának közvetlen
belső CGI oldalait tölti le és vizsgálja meg.

A korábbi diagnosztikai futásból kiderült, hogy a fő oldal:

    http://storico.meteotrentino.it/cgi/webhyd.pl?main

nem hagyományos HTML frame-eket tartalmaz, hanem JavaScript
segítségével dinamikusan hozza létre a felület részeit.

A JavaScript alapján a fontos belső oldalak:

    ?menu
    ?intro
    ?help
    ?output
    ?misc
    ?soapws

A script ezeket közvetlenül lekéri.

Minden oldalnál megvizsgálja:

- HTML formokat;
- form action URL-eket;
- input mezőket;
- select mezőket;
- select option értékeket;
- linkeket;
- JavaScript fájlokat;
- frame / iframe elemeket;
- technikailag érdekes HTML sorokat.

Miért van erre szükség?
-----------------------
A célunk annak megértése, hogyan küldi el a MeteoTrentino
historikus webalkalmazása az adatlekérési kéréseket.

A későbbi automatizált downloaderhez meg kell találnunk:

- az állomáskód paraméterét;
- a meteorológiai paraméter azonosítóját;
- a kezdő és záró dátum mezőit;
- az időbeli felbontás mezőjét;
- a Download / CSV output paraméterét;
- a Genera Output gomb által használt végpontot.

A script csak GET kéréseket végez.

Nem generál még adatletöltést és nem módosít semmilyen
szerveroldali adatot.
"""

from html.parser import HTMLParser
from pathlib import Path
import re
import urllib.parse
import urllib.request


# ------------------------------------------------------------
# 1. ALAP URL
# ------------------------------------------------------------

# A historikus MeteoTrentino CGI alkalmazás alap URL-je.
BASE_URL = (
    "http://storico.meteotrentino.it/cgi/webhyd.pl"
)


# ------------------------------------------------------------
# 2. VIZSGÁLANDÓ BELSŐ OLDALAK
# ------------------------------------------------------------

# Ezeket a végpontokat a ?main oldal JavaScript kódja
# konkrétan megadta.
#
# Különösen fontos várhatóan:
#
# menu  -> állomásválasztás / navigáció
# intro -> fő tartalmi oldal
# output -> generált adatok megjelenítése
FRAME_NAMES = [
    "menu",
    "intro",
    "help",
    "output",
    "misc",
    "soapws",
]


# ------------------------------------------------------------
# 3. OUTPUT KÖNYVTÁR
# ------------------------------------------------------------

# Az eredeti HTML válaszokat külön elmentjük.
#
# Így később VS Code-ban kézzel is meg tudjuk nézni,
# ha valamely részletet a parser nem vesz észre.
RAW_OUTPUT_DIR = Path(
    "data/raw/stations/meteotrentino/"
    "historical_frames"
)


# ------------------------------------------------------------
# 4. TERMINÁL OUTPUT KORLÁTOK
# ------------------------------------------------------------

# Egy select mezőből maximum ennyi option jelenjen meg.
MAX_OPTIONS_TO_PRINT = 30


# Egy oldalból maximum ennyi érdekes HTML-sort írunk ki.
MAX_INTERESTING_LINES = 60


# ------------------------------------------------------------
# 5. KERESÉSI KULCSSZAVAK
# ------------------------------------------------------------

# Ezekre keresünk rá a HTML-ben.
#
# Olasz és technikai elnevezések is szerepelnek,
# mert a régi alkalmazás belső mezőnevei nem feltétlenül
# egyeznek a modern MeteoTrentino oldal terminológiájával.
INTERESTING_KEYWORDS = (
    "csv",
    "download",
    "scarica",
    "output",
    "genera",
    "generate",
    "staz",
    "stazione",
    "station",
    "param",
    "temperatura",
    "precipit",
    "piogg",
    "vento",
    "pression",
    "period",
    "inizio",
    "fine",
    "data",
    "anno",
    "mese",
    "giorno",
    "intervallo",
    "serie",
    "submit",
    "webhyd.pl",
    "cgi",
    "onclick",
    "onchange",
)


# ------------------------------------------------------------
# 6. HTML PARSER
# ------------------------------------------------------------

class HistoricalFrameParser(HTMLParser):
    """
    A MeteoTrentino historikus CGI HTML-oldalainak
    szerkezetét gyűjti össze.

    A parser megőrzi:

    - formokat;
    - input mezőket;
    - select mezőket;
    - option értékeket;
    - textarea mezőket;
    - gombokat;
    - linkeket;
    - JavaScript fájlokat;
    - frame és iframe URL-eket.
    """

    def __init__(self):

        super().__init__()

        self.forms = []

        self.current_form = None

        self.current_select = None

        self.current_option = None

        self.links = []

        self.scripts = []

        self.frames = []

        self.iframes = []


    def handle_starttag(
        self,
        tag,
        attrs,
    ):
        """
        HTML nyitó tagek feldolgozása.
        """

        tag = tag.lower()

        attributes = dict(
            attrs
        )


        # ----------------------------------------------------
        # FORM
        # ----------------------------------------------------

        if tag == "form":

            form = {
                "method": (
                    attributes.get(
                        "method",
                        "GET",
                    )
                ),

                "action": (
                    attributes.get(
                        "action"
                    )
                ),

                "name": (
                    attributes.get(
                        "name"
                    )
                ),

                "id": (
                    attributes.get(
                        "id"
                    )
                ),

                "inputs": [],

                "selects": [],

                "buttons": [],
            }


            self.forms.append(
                form
            )


            self.current_form = form


        # ----------------------------------------------------
        # INPUT
        # ----------------------------------------------------

        elif (
            tag == "input"
            and
            self.current_form is not None
        ):

            self.current_form[
                "inputs"
            ].append(
                {
                    "type": attributes.get(
                        "type",
                        "text",
                    ),

                    "name": attributes.get(
                        "name"
                    ),

                    "value": attributes.get(
                        "value"
                    ),

                    "id": attributes.get(
                        "id"
                    ),

                    "checked": (
                        "checked"
                        in attributes
                    ),
                }
            )


        # ----------------------------------------------------
        # SELECT
        # ----------------------------------------------------

        elif (
            tag == "select"
            and
            self.current_form is not None
        ):

            select = {
                "name": attributes.get(
                    "name"
                ),

                "id": attributes.get(
                    "id"
                ),

                "multiple": (
                    "multiple"
                    in attributes
                ),

                "options": [],
            }


            self.current_form[
                "selects"
            ].append(
                select
            )


            self.current_select = select


        # ----------------------------------------------------
        # OPTION
        # ----------------------------------------------------

        elif (
            tag == "option"
            and
            self.current_select is not None
        ):

            option = {
                "value": attributes.get(
                    "value"
                ),

                "selected": (
                    "selected"
                    in attributes
                ),

                "text": "",
            }


            self.current_select[
                "options"
            ].append(
                option
            )


            self.current_option = option


        # ----------------------------------------------------
        # BUTTON
        # ----------------------------------------------------

        elif (
            tag == "button"
            and
            self.current_form is not None
        ):

            self.current_form[
                "buttons"
            ].append(
                {
                    "type": attributes.get(
                        "type"
                    ),

                    "name": attributes.get(
                        "name"
                    ),

                    "value": attributes.get(
                        "value"
                    ),

                    "id": attributes.get(
                        "id"
                    ),
                }
            )


        # ----------------------------------------------------
        # LINK
        # ----------------------------------------------------

        elif tag == "a":

            href = attributes.get(
                "href"
            )


            if href:

                self.links.append(
                    href
                )


        # ----------------------------------------------------
        # JAVASCRIPT
        # ----------------------------------------------------

        elif tag == "script":

            source = attributes.get(
                "src"
            )


            if source:

                self.scripts.append(
                    source
                )


        # ----------------------------------------------------
        # FRAME
        # ----------------------------------------------------

        elif tag == "frame":

            source = attributes.get(
                "src"
            )


            if source:

                self.frames.append(
                    source
                )


        # ----------------------------------------------------
        # IFRAME
        # ----------------------------------------------------

        elif tag == "iframe":

            source = attributes.get(
                "src"
            )


            if source:

                self.iframes.append(
                    source
                )


    def handle_endtag(
        self,
        tag,
    ):
        """
        Aktuális parser állapot lezárása.
        """

        tag = tag.lower()


        if tag == "form":

            self.current_form = None


        elif tag == "select":

            self.current_select = None


        elif tag == "option":

            self.current_option = None


    def handle_data(
        self,
        data,
    ):
        """
        A select option látható szövegének mentése.

        Példa:

            <option value="T0103">
                Passo Rolle
            </option>

        Ekkor:

            value = T0103
            text  = Passo Rolle
        """

        if self.current_option is None:

            return


        clean_text = (
            data
            .strip()
        )


        if not clean_text:

            return


        if self.current_option[
            "text"
        ]:

            self.current_option[
                "text"
            ] += (
                " "
                +
                clean_text
            )

        else:

            self.current_option[
                "text"
            ] = clean_text


# ------------------------------------------------------------
# 7. URL KÉSZÍTÉSE
# ------------------------------------------------------------

def build_frame_url(
    frame_name: str,
) -> str:
    """
    Elkészíti egy belső CGI frame teljes URL-jét.

    Példa:

        menu

    ->

        http://storico.meteotrentino.it/cgi/webhyd.pl?menu
    """

    return (
        f"{BASE_URL}?"
        f"{frame_name}"
    )


# ------------------------------------------------------------
# 8. RELATÍV URL ABSZOLÚTTÁ ALAKÍTÁSA
# ------------------------------------------------------------

def make_absolute_url(
    base_url: str,
    value: str | None,
) -> str | None:
    """
    Relatív HTML URL-t teljes URL-lé alakít.
    """

    if not value:

        return None


    # JavaScript pseudo-linkeket nem kezelünk
    # valódi HTTP URL-ként.
    if (
        value
        .strip()
        .lower()
        .startswith(
            "javascript:"
        )
    ):

        return None


    return urllib.parse.urljoin(
        base_url,
        value,
    )


# ------------------------------------------------------------
# 9. CGI OLDAL LETÖLTÉSE
# ------------------------------------------------------------

def download_page(
    url: str,
) -> tuple[
    str,
    bytes,
    str,
]:
    """
    Letölt egy MeteoTrentino CGI oldalt.

    Visszatér:

    - végleges URL;
    - raw byte tartalom;
    - dekódolt HTML.
    """

    request = urllib.request.Request(
        url,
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
                "application/xml;q=0.9,"
                "*/*;q=0.8"
            ),
        },
    )


    with urllib.request.urlopen(
        request,
        timeout=60,
    ) as response:

        raw_content = response.read()

        final_url = response.geturl()

        content_type = (
            response.headers.get(
                "Content-Type",
                "",
            )
        )


    # --------------------------------------------------------
    # KARAKTERKÓDOLÁS
    # --------------------------------------------------------

    # A korábbi futásból tudjuk, hogy ez a régi rendszer
    # ISO-8859-1 karakterkódolást használ.
    #
    # Először azért megnézzük, mit mond a HTTP fejléc.
    charset_match = re.search(
        r"charset=([A-Za-z0-9_-]+)",
        content_type,
        flags=re.IGNORECASE,
    )


    charset = (
        charset_match.group(1)
        if charset_match
        else
        "ISO-8859-1"
    )


    try:

        html_text = raw_content.decode(
            charset,
        )

    except (
        UnicodeDecodeError,
        LookupError,
    ):

        html_text = raw_content.decode(
            "ISO-8859-1",
            errors="replace",
        )


    return (
        final_url,
        raw_content,
        html_text,
    )


# ------------------------------------------------------------
# 10. RAW HTML MENTÉSE
# ------------------------------------------------------------

def save_raw_page(
    frame_name: str,
    raw_content: bytes,
) -> Path:
    """
    Az eredeti HTML-oldalt változtatás nélkül elmenti.
    """

    RAW_OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    output_file = (
        RAW_OUTPUT_DIR
        /
        f"{frame_name}.html"
    )


    output_file.write_bytes(
        raw_content
    )


    return output_file


# ------------------------------------------------------------
# 11. ÉRDEKES HTML SOROK KERESÉSE
# ------------------------------------------------------------

def find_interesting_lines(
    html_text: str,
) -> list[str]:
    """
    Olyan HTML sorokat gyűjt ki,
    amelyek valószínűleg az adatlekérés
    működéséhez kapcsolódnak.
    """

    matches = []


    for line in html_text.splitlines():

        clean_line = (
            line
            .strip()
        )


        if not clean_line:

            continue


        normalized = (
            clean_line
            .lower()
        )


        if any(
            keyword in normalized
            for keyword in INTERESTING_KEYWORDS
        ):

            # Nagyon hosszú sorok rövidítése.
            if len(
                clean_line
            ) > 1000:

                clean_line = (
                    clean_line[:1000]
                    +
                    " ..."
                )


            matches.append(
                clean_line
            )


    return matches


# ------------------------------------------------------------
# 12. EGY FRAME ELEMZÉSE
# ------------------------------------------------------------

def inspect_frame(
    frame_name: str,
) -> None:
    """
    Letölt és részletesen megvizsgál egy belső
    MeteoTrentino CGI oldalt.
    """

    url = build_frame_url(
        frame_name
    )


    print()

    print(
        "============================================================"
    )

    print(
        f"FRAME: {frame_name}"
    )

    print(
        "============================================================"
    )


    print(
        f"URL: {url}"
    )


    try:

        (
            final_url,
            raw_content,
            html_text,
        ) = download_page(
            url
        )


    except Exception as error:

        print(
            f"HIBA: {error}"
        )

        return


    output_file = save_raw_page(
        frame_name,
        raw_content,
    )


    print(
        f"Végleges URL: "
        f"{final_url}"
    )


    print(
        f"HTML méret: "
        f"{len(raw_content):,} byte"
    )


    print(
        f"Raw mentés: "
        f"{output_file}"
    )


    # --------------------------------------------------------
    # HTML PARSOLÁS
    # --------------------------------------------------------

    parser = HistoricalFrameParser()


    parser.feed(
        html_text
    )


    # --------------------------------------------------------
    # FORMOK
    # --------------------------------------------------------

    print()

    print(
        f"HTML FORMOK: "
        f"{len(parser.forms)}"
    )


    for form_index, form in enumerate(
        parser.forms,
        start=1,
    ):

        print()

        print(
            f"  FORM #{form_index}"
        )


        print(
            f"    method: "
            f"{form['method']}"
        )


        print(
            f"    action: "
            f"{form['action']}"
        )


        print(
            f"    teljes action URL: "
            f"{make_absolute_url(final_url, form['action'])}"
        )


        print(
            f"    name: "
            f"{form['name']}"
        )


        print(
            f"    id: "
            f"{form['id']}"
        )


        # ----------------------------------------------------
        # INPUTOK
        # ----------------------------------------------------

        print(
            f"    input mezők: "
            f"{len(form['inputs'])}"
        )


        for input_field in form[
            "inputs"
        ]:

            print(
                "      "
                f"type={input_field['type']} | "
                f"name={input_field['name']} | "
                f"value={input_field['value']} | "
                f"checked={input_field['checked']}"
            )


        # ----------------------------------------------------
        # SELECTEK
        # ----------------------------------------------------

        print(
            f"    select mezők: "
            f"{len(form['selects'])}"
        )


        for select in form[
            "selects"
        ]:

            print()

            print(
                "      "
                f"SELECT name={select['name']} | "
                f"id={select['id']} | "
                f"options={len(select['options'])}"
            )


            for option in select[
                "options"
            ][
                :MAX_OPTIONS_TO_PRINT
            ]:

                print(
                    "        "
                    f"value={option['value']} | "
                    f"selected={option['selected']} | "
                    f"text={option['text']}"
                )


            remaining = (
                len(
                    select[
                        "options"
                    ]
                )
                -
                MAX_OPTIONS_TO_PRINT
            )


            if remaining > 0:

                print(
                    f"        ... további "
                    f"{remaining} option"
                )


        # ----------------------------------------------------
        # BUTTONOK
        # ----------------------------------------------------

        print(
            f"    button elemek: "
            f"{len(form['buttons'])}"
        )


        for button in form[
            "buttons"
        ]:

            print(
                "      "
                f"type={button['type']} | "
                f"name={button['name']} | "
                f"value={button['value']}"
            )


    # --------------------------------------------------------
    # LINK / FRAME / SCRIPT
    # --------------------------------------------------------

    print()

    print(
        f"LINKEK: {len(parser.links)}"
    )


    for link in parser.links[:30]:

        print(
            f"  - {link}"
        )


    print()

    print(
        f"FRAME-EK: "
        f"{len(parser.frames)}"
    )


    for frame in parser.frames:

        print(
            f"  - "
            f"{make_absolute_url(final_url, frame)}"
        )


    print()

    print(
        f"IFRAME-EK: "
        f"{len(parser.iframes)}"
    )


    for iframe in parser.iframes:

        print(
            f"  - "
            f"{make_absolute_url(final_url, iframe)}"
        )


    print()

    print(
        f"JAVASCRIPT FÁJLOK: "
        f"{len(parser.scripts)}"
    )


    for script in parser.scripts:

        print(
            f"  - "
            f"{make_absolute_url(final_url, script)}"
        )


    # --------------------------------------------------------
    # TECHNIKAILAG ÉRDEKES HTML
    # --------------------------------------------------------

    interesting_lines = (
        find_interesting_lines(
            html_text
        )
    )


    print()

    print(
        f"ÉRDEKES HTML SOROK: "
        f"{len(interesting_lines)}"
    )


    for line in interesting_lines[
        :MAX_INTERESTING_LINES
    ]:

        print(
            f"  {line}"
        )


# ------------------------------------------------------------
# 13. FŐPROGRAM
# ------------------------------------------------------------

def main() -> None:
    """
    Végigvizsgálja a MeteoTrentino historikus
    alkalmazás ismert belső CGI oldalait.
    """

    print()

    print(
        "============================================"
    )

    print(
        "METEOTRENTINO HISTORIKUS FRAME VIZSGÁLAT"
    )

    print(
        "============================================"
    )


    # Az összes, JavaScriptből azonosított
    # belső oldalt egymás után vizsgáljuk.
    for frame_name in FRAME_NAMES:

        inspect_frame(
            frame_name
        )


    print()

    print(
        "============================================"
    )

    print(
        "FRAME DIAGNOSZTIKA ELKÉSZÜLT ✅"
    )

    print(
        "============================================"
    )


    print(
        f"Raw HTML-ek: "
        f"{RAW_OUTPUT_DIR}"
    )


# ------------------------------------------------------------
# 14. SCRIPT INDÍTÁSA
# ------------------------------------------------------------

# Csak közvetlen futtatáskor indul el.
if __name__ == "__main__":
    main()