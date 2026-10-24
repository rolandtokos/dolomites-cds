"""
MeteoTrentino historikus CGI alkalmazás technikai vizsgálata
==============================================================

Mit csinál ez a script?
-----------------------
A MeteoTrentino historikus adatportál mögött található
valódi CGI alkalmazást vizsgálja:

    http://storico.meteotrentino.it/cgi/webhyd.pl?main

A korábbi vizsgálat megmutatta, hogy a publikus web.htm oldal
csak egy egyszerű wrapper, amely iframe-ben tölti be ezt
a CGI alkalmazást.

A script:

1. közvetlenül letölti a CGI főoldalt;
2. megőrzi a szerver által adott cookie-kat;
3. elmenti az eredeti HTML-oldalt;
4. feltérképezi:
   - a HTML formokat,
   - input mezőket,
   - select mezőket,
   - option értékeket,
   - gombokat,
   - linkeket,
   - JavaScript fájlokat,
   - frame / iframe oldalakat;
5. ha további frame-eket talál, azokat egy szintig
   automatikusan letölti és szintén megvizsgálja;
6. megkeresi azokat a sorokat, amelyek exporttal,
   CSV-vel, állomással, időszakkal vagy paraméterrel
   kapcsolatosak.

Miért van erre szükség?
-----------------------
A MeteoTrentino hivatalos historikus felülete képes
egyedi meteorológiai adatsorok letöltésére.

A célunk nem az, hogy 99 meteorológiai állomás adatait
kézzel töltsük le a böngészőből.

Először ki kell derítenünk, hogy a webalkalmazás milyen
HTTP paramétereket küld a háttérben, például:

- melyik mező tartalmazza az állomáskódot;
- hogyan választja ki a hőmérsékletet vagy csapadékot;
- milyen mezőkben adja át a kezdő és záró dátumot;
- hogyan jelzi a napi időbeli felbontást;
- milyen URL vagy form action generálja a CSV fájlt.

Ha ezeket megtaláljuk, a következő lépésben már
reprodukálható Python downloader készíthető.

Fontos:
-------
Ez a script még NEM küld adatlekérési formokat és
NEM generál meteorológiai exportokat.

Csak GET kérésekkel feltérképezi a historikus
webalkalmazás szerkezetét.
"""

from html.parser import HTMLParser
from pathlib import Path
import http.cookiejar
import re
import urllib.parse
import urllib.request


# ------------------------------------------------------------
# 1. METEOTRENTINO HISTORIKUS CGI
# ------------------------------------------------------------

# A korábbi vizsgálat alapján ez a publikus web.htm
# oldal mögött ténylegesen futó alkalmazás.
MAIN_URL = (
    "http://storico.meteotrentino.it/"
    "cgi/webhyd.pl?main"
)


# ------------------------------------------------------------
# 2. OUTPUT KÖNYVTÁR
# ------------------------------------------------------------

# Minden diagnosztikai HTML-oldalt külön eltárolunk.
#
# Így később kézzel is meg tudjuk nézni,
# hogy pontosan mit küldött vissza a szerver.
RAW_OUTPUT_DIR = Path(
    "data/raw/stations/meteotrentino/"
    "historical_cgi"
)


# ------------------------------------------------------------
# 3. DIAGNOSZTIKAI KORLÁTOK
# ------------------------------------------------------------

# Egy select mezőből legfeljebb ennyi option értéket
# írunk ki a terminálba.
#
# Egyes állomáslisták több száz elemet tartalmazhatnak.
MAX_OPTIONS_TO_PRINT = 25


# Egy oldalból legfeljebb ennyi érdekes HTML-sort
# írunk ki.
MAX_INTERESTING_LINES = 50


# A child frame-eket csak egy szintig követjük.
#
# Nem szeretnénk véletlenül egy teljes webhelyet
# rekurzívan letölteni.
MAX_CHILD_PAGES = 15


# ------------------------------------------------------------
# 4. TECHNIKAILAG ÉRDEKES KULCSSZAVAK
# ------------------------------------------------------------

# Ezek segítségével olyan HTML / JavaScript részeket
# keresünk, amelyek valószínűleg a historikus
# adatlekéréshez kapcsolódnak.
INTERESTING_KEYWORDS = (
    "csv",
    "download",
    "scarica",
    "export",
    "output",
    "genera",
    "generate",
    "staz",
    "station",
    "param",
    "temperatura",
    "precipitazione",
    "pioggia",
    "serie",
    "periodo",
    "data",
    "inizio",
    "fine",
    "giorno",
    "daily",
    "intervallo",
    "interval",
    "webhyd",
    ".pl",
    "cgi",
)


# ------------------------------------------------------------
# 5. HTML PARSER
# ------------------------------------------------------------

class HistoricalHTMLParser(HTMLParser):
    """
    A régi MeteoTrentino HTML / CGI oldal szerkezetének
    vizsgálatára szolgáló egyszerű parser.

    Kigyűjti:

    - formokat,
    - input mezőket,
    - select mezőket,
    - option elemeket,
    - gombokat,
    - linkeket,
    - script fájlokat,
    - frame-eket,
    - iframe-eket.
    """

    def __init__(self):

        super().__init__()

        # Minden form külön dictionary-be kerül.
        self.forms = []

        # Az aktuálisan feldolgozott form.
        self.current_form = None

        # Az aktuálisan feldolgozott select mező.
        self.current_select = None

        # Az aktuálisan feldolgozott option.
        self.current_option = None

        # Külső JavaScript fájlok.
        self.scripts = []

        # HTML linkek.
        self.links = []

        # Régi frameset <frame> elemek.
        self.frames = []

        # Modernebb <iframe> elemek.
        self.iframes = []


    def handle_starttag(
        self,
        tag,
        attrs,
    ):
        """
        Feldolgozza a HTML nyitó tageket.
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
                "action": attributes.get(
                    "action"
                ),

                "method": attributes.get(
                    "method",
                    "GET",
                ),

                "name": attributes.get(
                    "name"
                ),

                "id": attributes.get(
                    "id"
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
        # RÉGI HTML FRAME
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
        Lezárja az aktuális form / select / option állapotot.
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
        Az option elemek látható szövegét is eltárolja.

        Például:

            <option value="T0103">
                Passo Rolle
            </option>

        esetén:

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
# 6. COOKIE-KÉPES HTTP KLIENS
# ------------------------------------------------------------

def create_http_opener():
    """
    HTTP klienst készít cookie-kezeléssel.

    A régi CGI alkalmazások gyakran session cookie-val
    tartják nyilván, hogy melyik állomást vagy menüpontot
    választotta ki a felhasználó.

    Ezért ugyanazt a cookie jar-t használjuk minden
    diagnosztikai GET kéréshez.
    """

    cookie_jar = (
        http.cookiejar.CookieJar()
    )


    opener = (
        urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(
                cookie_jar
            )
        )
    )


    opener.addheaders = [
        (
            "User-Agent",
            (
                "Mozilla/5.0 "
                "(X11; Linux x86_64) "
                "AppleWebKit/537.36 "
                "Chrome/154.0 Safari/537.36"
            ),
        ),
        (
            "Accept",
            (
                "text/html,"
                "application/xhtml+xml,"
                "application/xml;q=0.9,"
                "*/*;q=0.8"
            ),
        ),
    ]


    return (
        opener,
        cookie_jar,
    )


# ------------------------------------------------------------
# 7. URL BIZTONSÁGOS FÁJLNÉVVÉ ALAKÍTÁSA
# ------------------------------------------------------------

def url_to_filename(
    url: str,
    index: int,
) -> str:
    """
    Egy URL-ből egyszerű, fájlrendszer-kompatibilis
    HTML fájlnevet készít.
    """

    parsed = urllib.parse.urlparse(
        url
    )


    base = (
        parsed.path
        .strip("/")
        .replace(
            "/",
            "_",
        )
    )


    if not base:

        base = "index"


    # Csak egyszerű karaktereket hagyunk a fájlnévben.
    base = re.sub(
        r"[^A-Za-z0-9_.-]+",
        "_",
        base,
    )


    query = (
        parsed.query
        .replace(
            "&",
            "_",
        )
        .replace(
            "=",
            "-",
        )
    )


    query = re.sub(
        r"[^A-Za-z0-9_.-]+",
        "_",
        query,
    )


    if query:

        return (
            f"{index:02d}_{base}_{query}.html"
        )


    return (
        f"{index:02d}_{base}.html"
    )


# ------------------------------------------------------------
# 8. HTML OLDAL LETÖLTÉSE
# ------------------------------------------------------------

def download_page(
    opener,
    url: str,
    output_index: int,
) -> tuple[str, str]:
    """
    Letölt egy HTML-oldalt.

    Visszaadja:

    - a tényleges végleges URL-t,
    - a dekódolt HTML-szöveget.

    Az eredeti választ külön fájlban is elmenti.
    """

    print()

    print(
        f"Letöltés: {url}"
    )


    request = urllib.request.Request(
        url
    )


    with opener.open(
        request,
        timeout=60,
    ) as response:

        raw_content = (
            response.read()
        )


        # Redirect esetén ez már a tényleges
        # végleges URL lesz.
        final_url = (
            response.geturl()
        )


        content_type = (
            response.headers.get(
                "Content-Type",
                "",
            )
        )


    # A régi rendszer karakterkódolása nem feltétlenül
    # modern UTF-8.
    #
    # Először megpróbáljuk a HTTP fejlécből kinyerni
    # a charset értékét.
    charset_match = re.search(
        r"charset=([A-Za-z0-9_-]+)",
        content_type,
        flags=re.IGNORECASE,
    )


    charset = (
        charset_match.group(1)
        if charset_match
        else
        "utf-8"
    )


    try:

        html_text = (
            raw_content
            .decode(
                charset,
            )
        )

    except (
        LookupError,
        UnicodeDecodeError,
    ):

        # Régi olasz CGI rendszereknél gyakori
        # az ISO-8859-1 / Windows-1252.
        html_text = (
            raw_content
            .decode(
                "latin-1",
                errors="replace",
            )
        )


    # --------------------------------------------------------
    # RAW HTML MENTÉSE
    # --------------------------------------------------------

    RAW_OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    filename = url_to_filename(
        final_url,
        output_index,
    )


    output_file = (
        RAW_OUTPUT_DIR
        /
        filename
    )


    output_file.write_bytes(
        raw_content
    )


    print(
        f"  Végleges URL: {final_url}"
    )


    print(
        f"  Méret: {len(raw_content):,} byte"
    )


    print(
        f"  Content-Type: {content_type}"
    )


    print(
        f"  Mentve: {output_file}"
    )


    return (
        final_url,
        html_text,
    )


# ------------------------------------------------------------
# 9. ABSZOLÚT URL KÉSZÍTÉSE
# ------------------------------------------------------------

def make_absolute_url(
    base_url: str,
    value: str | None,
) -> str | None:
    """
    Egy relatív URL-t teljes URL-lé alakít.

    A CGI oldal például ilyeneket tartalmazhat:

        webhyd.pl?menu
        ../script.js

    Ezeket a tényleges oldal URL-jéhez viszonyítjuk.
    """

    if not value:

        return None


    # JavaScript pseudo-URL-eket nem próbálunk letölteni.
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
# 10. ÉRDEKES HTML SOROK KERESÉSE
# ------------------------------------------------------------

def find_interesting_lines(
    html_text: str,
) -> list[str]:
    """
    Megkeresi a historikus adatlekéréshez
    valószínűleg kapcsolódó HTML-sorokat.
    """

    result = []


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

            # A nagyon hosszú sorokat rövidítjük.
            if len(
                clean_line
            ) > 800:

                clean_line = (
                    clean_line[:800]
                    +
                    " ..."
                )


            result.append(
                clean_line
            )


    return result


# ------------------------------------------------------------
# 11. EGY OLDAL SZERKEZETÉNEK KIÍRÁSA
# ------------------------------------------------------------

def inspect_page(
    page_url: str,
    html_text: str,
) -> HistoricalHTMLParser:
    """
    Feldolgoz egy HTML-oldalt és kiírja
    a számunkra érdekes szerkezeti elemeket.
    """

    parser = HistoricalHTMLParser()


    parser.feed(
        html_text
    )


    print()

    print(
        "------------------------------------------------------------"
    )

    print(
        f"OLDAL VIZSGÁLATA: {page_url}"
    )

    print(
        "------------------------------------------------------------"
    )


    # --------------------------------------------------------
    # FORMOK
    # --------------------------------------------------------

    print()

    print(
        f"HTML FORMOK: {len(parser.forms)}"
    )


    for form_index, form in enumerate(
        parser.forms,
        start=1,
    ):

        print()

        print(
            f"  FORM #{form_index}"
        )


        action_url = make_absolute_url(
            page_url,
            form[
                "action"
            ],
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
            f"{action_url}"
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
        # INPUT MEZŐK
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
        # SELECT MEZŐK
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
                f"      SELECT "
                f"name={select['name']} | "
                f"id={select['id']} | "
                f"opciók={len(select['options'])}"
            )


            # Csak az első néhány option értéket
            # írjuk ki, hogy kezelhető maradjon az output.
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


            if (
                len(
                    select[
                        "options"
                    ]
                )
                >
                MAX_OPTIONS_TO_PRINT
            ):

                remaining = (
                    len(
                        select[
                            "options"
                        ]
                    )
                    -
                    MAX_OPTIONS_TO_PRINT
                )


                print(
                    f"        ... további "
                    f"{remaining} option"
                )


        # ----------------------------------------------------
        # GOMBOK
        # ----------------------------------------------------

        if form[
            "buttons"
        ]:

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
    # FRAME-EK
    # --------------------------------------------------------

    print()

    print(
        f"FRAME-EK: {len(parser.frames)}"
    )


    for frame in parser.frames:

        print(
            f"  - "
            f"{make_absolute_url(page_url, frame)}"
        )


    print()

    print(
        f"IFRAME-EK: {len(parser.iframes)}"
    )


    for iframe in parser.iframes:

        print(
            f"  - "
            f"{make_absolute_url(page_url, iframe)}"
        )


    # --------------------------------------------------------
    # SCRIPT FÁJLOK
    # --------------------------------------------------------

    print()

    print(
        f"JAVASCRIPT FÁJLOK: {len(parser.scripts)}"
    )


    for script in parser.scripts:

        print(
            f"  - "
            f"{make_absolute_url(page_url, script)}"
        )


    # --------------------------------------------------------
    # ÉRDEKES LINKEK
    # --------------------------------------------------------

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


    print()

    print(
        f"ÉRDEKES LINKEK: "
        f"{len(interesting_links)}"
    )


    for link in interesting_links[:50]:

        print(
            f"  - "
            f"{make_absolute_url(page_url, link)}"
        )


    # --------------------------------------------------------
    # ÉRDEKES HTML SOROK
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


    return parser


# ------------------------------------------------------------
# 12. CHILD FRAME-EK ÖSSZEGYŰJTÉSE
# ------------------------------------------------------------

def collect_child_urls(
    parser: HistoricalHTMLParser,
    base_url: str,
) -> list[str]:
    """
    A page-ben található frame és iframe URL-ekből
    egyedi abszolút URL-listát készít.
    """

    urls = []


    for value in (
        parser.frames
        +
        parser.iframes
    ):

        absolute_url = make_absolute_url(
            base_url,
            value,
        )


        if (
            absolute_url
            and
            absolute_url not in urls
        ):

            urls.append(
                absolute_url
            )


    return urls


# ------------------------------------------------------------
# 13. COOKIE-K KIÍRÁSA
# ------------------------------------------------------------

def print_cookies(
    cookie_jar,
) -> None:
    """
    Kiírja a CGI által beállított session cookie-k nevét.

    Az értéket is kiírjuk helyi diagnosztikai célra,
    de ez nem kerül feldolgozott adatfájlba.
    """

    print()

    print(
        "SESSION COOKIE-K:"
    )


    cookies = list(
        cookie_jar
    )


    if not cookies:

        print(
            "  Nincs cookie."
        )

        return


    for cookie in cookies:

        print(
            f"  - {cookie.name}="
            f"{cookie.value}"
        )


# ------------------------------------------------------------
# 14. FŐPROGRAM
# ------------------------------------------------------------

def main() -> None:
    """
    Lefuttatja a MeteoTrentino historikus CGI
    diagnosztikai vizsgálatát.
    """

    print()

    print(
        "============================================"
    )

    print(
        "METEOTRENTINO HISTORIKUS CGI VIZSGÁLAT"
    )

    print(
        "============================================"
    )


    # --------------------------------------------------------
    # 14.1. COOKIE-KÉPES HTTP SESSION
    # --------------------------------------------------------

    opener, cookie_jar = (
        create_http_opener()
    )


    # --------------------------------------------------------
    # 14.2. FŐ CGI OLDAL LETÖLTÉSE
    # --------------------------------------------------------

    main_final_url, main_html = (
        download_page(
            opener,
            MAIN_URL,
            output_index=1,
        )
    )


    # --------------------------------------------------------
    # 14.3. FŐ OLDAL VIZSGÁLATA
    # --------------------------------------------------------

    main_parser = (
        inspect_page(
            main_final_url,
            main_html,
        )
    )


    # --------------------------------------------------------
    # 14.4. SESSION COOKIE-K
    # --------------------------------------------------------

    print_cookies(
        cookie_jar
    )


    # --------------------------------------------------------
    # 14.5. CHILD FRAME-EK
    # --------------------------------------------------------

    child_urls = (
        collect_child_urls(
            main_parser,
            main_final_url,
        )
    )


    print()

    print(
        "============================================"
    )

    print(
        "GYERMEK FRAME OLDALAK"
    )

    print(
        "============================================"
    )


    print(
        f"Talált egyedi child oldalak: "
        f"{len(child_urls)}"
    )


    # Csak korlátozott számú oldalt követünk.
    child_urls = child_urls[
        :MAX_CHILD_PAGES
    ]


    # --------------------------------------------------------
    # 14.6. CHILD OLDALAK LETÖLTÉSE
    # --------------------------------------------------------

    for index, child_url in enumerate(
        child_urls,
        start=2,
    ):

        try:

            final_url, html_text = (
                download_page(
                    opener,
                    child_url,
                    output_index=index,
                )
            )


            inspect_page(
                final_url,
                html_text,
            )


        except Exception as error:

            # Egy hibás frame miatt nem állítjuk le
            # az egész diagnosztikai futást.
            print()

            print(
                f"FIGYELEM: nem sikerült feldolgozni: "
                f"{child_url}"
            )

            print(
                f"  Hiba: {error}"
            )


    # --------------------------------------------------------
    # 14.7. VÉGSŐ ÖSSZEFOGLALÓ
    # --------------------------------------------------------

    print()

    print(
        "============================================"
    )

    print(
        "HISTORIKUS CGI DIAGNOSZTIKA KÉSZ ✅"
    )

    print(
        "============================================"
    )


    print(
        "A raw HTML fájlok itt találhatók:"
    )


    print(
        f"  {RAW_OUTPUT_DIR}"
    )


# ------------------------------------------------------------
# 15. SCRIPT INDÍTÁSA
# ------------------------------------------------------------

# A diagnosztika csak közvetlen futtatáskor indul el.
if __name__ == "__main__":
    main()