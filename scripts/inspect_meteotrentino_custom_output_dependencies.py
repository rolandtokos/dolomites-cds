"""
MeteoTrentino Custom Output oldal dinamikus függőségeinek vizsgálata
====================================================================

Mit csinál ez a script?
-----------------------
A MeteoTrentino historikus Hydstra portál
"Output Personalizzati" oldalának dinamikus működését vizsgálja.

Korábban közvetlenül sikeresen lekértük:

    http://storico.meteotrentino.it/cgi/webhyd.pl
        ?cf=T0103
        &cat=rs
        &lvl=1

ahol:

    T0103 = Passo Rolle
    rs    = meteorológiai állomás kategória
    1     = normál állomásszint
    cf    = Output Personalizzati

Az oldal azonban csak kb. 2.6 kB HTML-t adott vissza, és
nem tartalmazott közvetlenül:

- változó-checkboxokat;
- period select mezőt;
- output select mezőt;
- interval select mezőt.

Ehelyett ezt találtuk:

    frame_forms['wrapper'] = 'co(1)';

Ez azt bizonyítja, hogy a megfelelő Custom Output oldalon
vagyunk, de a tényleges form tartalma valószínűleg
JavaScript segítségével kerül az oldalba.

A script célja
--------------
1. új anonim Hydstra sessiont inicializál;
2. lekéri Passo Rolle Custom Output oldalát;
3. feltérképezi:
   - script src fájlokat;
   - inline JavaScript blokkokat;
   - CSS / link függőségeket;
   - iframe-eket;
   - URL-szerű stringeket;
4. letölti az oldal által hivatkozott JavaScript fájlokat;
5. megkeresi bennük azokat a részeket, amelyek:
   - a meteorológiai változókat generálják;
   - a period/output/interval listákat létrehozzák;
   - további wgen / CGI erőforrásokra hivatkoznak;
6. minden letöltött fájlt raw formában megőriz.

Miért fontos?
-------------
Nem szeretnénk találgatni, hogy milyen Hydstra változókód
jelenti például:

    Temperatura
    Precipitazione

vagy milyen pontos value szükséges:

    napi aggregációhoz;
    CSV outputhoz;
    custom dátumtartományhoz.

A működő böngészős frontend saját kódjából olvassuk ki ezeket.

Ez még mindig csak diagnosztika:
nem generál történeti exportot.
"""

from html.parser import HTMLParser
from pathlib import Path

import re
import urllib.parse
import urllib.request


# ------------------------------------------------------------
# 1. METEOTRENTINO URL-EK
# ------------------------------------------------------------

SITE_ROOT = (
    "http://storico.meteotrentino.it/"
)


WEBHYD_URL = (
    "http://storico.meteotrentino.it/"
    "cgi/webhyd.pl"
)


MENU_URL = (
    f"{WEBHYD_URL}?menu"
)


# ------------------------------------------------------------
# 2. TESZTÁLLOMÁS
# ------------------------------------------------------------

STATION_ID = "T0103"

STATION_NAME = "Passo Rolle"

CATEGORY = "rs"

GROUP_LEVEL = 1


# ------------------------------------------------------------
# 3. OUTPUT KÖNYVTÁR
# ------------------------------------------------------------

RAW_OUTPUT_DIR = Path(
    "data/raw/stations/meteotrentino/"
    "historical_custom_output_dependencies"
)


RAW_CF_HTML_FILE = (
    RAW_OUTPUT_DIR
    /
    f"{STATION_ID}_cf.html"
)


# ------------------------------------------------------------
# 4. KERESÉSI KULCSSZAVAK
# ------------------------------------------------------------

# Ezeket keressük a HTML-ben és minden letöltött
# JavaScript függőségben.
INTERESTING_KEYWORDS = (
    "sel_",
    "name_",
    "period",
    "interval",
    "output",
    "custom",
    "precipit",
    "temperat",
    "piogg",
    "csv",
    "co(",
    "cfonload",
    "document.write",
    "innerhtml",
    "wgen",
    "wini",
    "webhyd.pl",
    ".js",
)


# Egy találat körül ennyi karaktert jelenítünk meg.
CONTEXT_CHARS = 700


# Egy kulcsszóból maximum ennyi találatot írunk ki.
MAX_MATCHES_PER_KEYWORD = 10


# ------------------------------------------------------------
# 5. HTML DEPENDENCY PARSER
# ------------------------------------------------------------

class DependencyParser(HTMLParser):
    """
    Kigyűjti a Custom Output oldal technikai függőségeit.

    Tároljuk:

    - <base href>
    - <script src>
    - inline script blokkok
    - <link href>
    - <iframe src>
    - <frame src>
    """

    def __init__(self):

        super().__init__()

        self.base_href = None

        self.script_sources = []

        self.inline_scripts = []

        self.links = []

        self.iframes = []

        self.frames = []

        self._inside_script = False

        self._current_script_text = []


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
        # BASE
        # ----------------------------------------------------

        if tag == "base":

            href = attributes.get(
                "href"
            )


            if href:

                self.base_href = href


        # ----------------------------------------------------
        # SCRIPT
        # ----------------------------------------------------

        elif tag == "script":

            source = attributes.get(
                "src"
            )


            if source:

                self.script_sources.append(
                    source
                )


            else:

                # Inline JavaScript kezdete.
                self._inside_script = True

                self._current_script_text = []


        # ----------------------------------------------------
        # LINK
        # ----------------------------------------------------

        elif tag == "link":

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

        elif tag == "iframe":

            source = attributes.get(
                "src"
            )


            if source:

                self.iframes.append(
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


    def handle_endtag(
        self,
        tag,
    ):
        """
        Inline script blokk lezárása.
        """

        if (
            tag.lower() == "script"
            and
            self._inside_script
        ):

            script_text = "".join(
                self._current_script_text
            ).strip()


            if script_text:

                self.inline_scripts.append(
                    script_text
                )


            self._inside_script = False

            self._current_script_text = []


    def handle_data(
        self,
        data,
    ):
        """
        Inline JavaScript tartalmának gyűjtése.
        """

        if self._inside_script:

            self._current_script_text.append(
                data
            )


# ------------------------------------------------------------
# 6. HTTP SESSION
# ------------------------------------------------------------

def create_http_opener():
    """
    Egységes HTTP klienst készít.

    Bár a Hydstra session cookie-k egy része JavaScriptből
    jön létre, az opener ugyanazt a kapcsolatkezelést
    használja minden kéréshez.
    """

    opener = urllib.request.build_opener()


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
                "application/javascript,"
                "text/javascript,"
                "*/*"
            ),
        ),

        (
            "Connection",
            "close",
        ),
    ]


    return opener


# ------------------------------------------------------------
# 7. HTTP LETÖLTÉS
# ------------------------------------------------------------

def download_text(
    opener,
    url: str,
    extra_headers: dict | None = None,
) -> tuple[
    str,
    bytes,
    str,
]:
    """
    Letölt egy szöveges erőforrást.

    Visszaadja:

    - végleges URL;
    - eredeti byte tartalom;
    - dekódolt szöveg.
    """

    request_headers = {}


    if extra_headers:

        request_headers.update(
            extra_headers
        )


    request = urllib.request.Request(
        url,
        headers=request_headers,
    )


    with opener.open(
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

        text = raw_content.decode(
            charset
        )


    except (
        UnicodeDecodeError,
        LookupError,
    ):

        text = raw_content.decode(
            "ISO-8859-1",
            errors="replace",
        )


    return (
        final_url,
        raw_content,
        text,
    )


# ------------------------------------------------------------
# 8. ANONIM SESSION COOKIE-K
# ------------------------------------------------------------

def initialise_anonymous_session(
    opener,
) -> dict:
    """
    Lekéri a ?menu oldalt, és kinyeri azokat a cookie-kat,
    amelyeket a Hydstra JavaScript állítana be.

    Például:

        username=webuser
        userid=123456789
        userclass=anon
        is_admin=0
    """

    print(
        "Anonim Hydstra session inicializálása..."
    )


    (
        final_url,
        raw_content,
        menu_html,
    ) = download_text(
        opener,
        MENU_URL,
    )


    print(
        f"  Menu URL: {final_url}"
    )


    print(
        f"  HTML méret: "
        f"{len(raw_content):,} byte"
    )


    pattern = re.compile(
        r"""Cookies\.create\(
            \s*['"]([^'"]+)['"]
            \s*,\s*
            ['"]([^'"]*)['"]
        """,
        flags=(
            re.IGNORECASE
            |
            re.VERBOSE
        ),
    )


    cookies = {
        name: value
        for name, value
        in pattern.findall(
            menu_html
        )
    }


    print()

    print(
        "  Cookie-k:"
    )


    for name, value in cookies.items():

        print(
            f"    {name}={value}"
        )


    return cookies


# ------------------------------------------------------------
# 9. COOKIE HEADER
# ------------------------------------------------------------

def build_cookie_header(
    cookies: dict,
) -> str:
    """
    HTTP Cookie header stringet készít.
    """

    return "; ".join(
        f"{name}={value}"
        for name, value
        in cookies.items()
    )


# ------------------------------------------------------------
# 10. CUSTOM OUTPUT URL
# ------------------------------------------------------------

def build_cf_url() -> str:
    """
    Elkészíti Passo Rolle Custom Output URL-jét.

    A webhyd.js alapján a cf tab formátuma:

        ?cf=<site>&cat=<category>&lvl=<level>
    """

    query = urllib.parse.urlencode(
        {
            "cf": STATION_ID,
            "cat": CATEGORY,
            "lvl": GROUP_LEVEL,
        }
    )


    return (
        f"{WEBHYD_URL}?"
        f"{query}"
    )


# ------------------------------------------------------------
# 11. CUSTOM OUTPUT OLDAL LETÖLTÉSE
# ------------------------------------------------------------

def download_cf_page(
    opener,
    cookies: dict,
) -> tuple[
    str,
    str,
]:
    """
    Lekéri Passo Rolle Custom Output shell oldalát.
    """

    cf_url = (
        build_cf_url()
    )


    headers = {
        "Referer": MENU_URL,
    }


    cookie_header = (
        build_cookie_header(
            cookies
        )
    )


    if cookie_header:

        headers[
            "Cookie"
        ] = cookie_header


    print()

    print(
        "Custom Output oldal letöltése..."
    )


    print(
        f"  {STATION_ID} / {STATION_NAME}"
    )


    print(
        f"  URL: {cf_url}"
    )


    (
        final_url,
        raw_content,
        html_text,
    ) = download_text(
        opener,
        cf_url,
        extra_headers=headers,
    )


    RAW_CF_HTML_FILE.write_bytes(
        raw_content
    )


    print(
        f"  HTML méret: "
        f"{len(raw_content):,} byte"
    )


    print(
        f"  Mentve: "
        f"{RAW_CF_HTML_FILE}"
    )


    return (
        final_url,
        html_text,
    )


# ------------------------------------------------------------
# 12. BASE URL MEGHATÁROZÁSA
# ------------------------------------------------------------

def determine_base_url(
    page_url: str,
    parser: DependencyParser,
) -> str:
    """
    Meghatározza a relatív HTML URL-ek feloldási alapját.

    A Hydstra oldalak <base href> elemet használnak,
    ezért ezt mindig figyelembe kell venni.
    """

    if parser.base_href:

        return urllib.parse.urljoin(
            page_url,
            parser.base_href,
        )


    return page_url


# ------------------------------------------------------------
# 13. FÁJLNÉV KÉSZÍTÉSE URL-BŐL
# ------------------------------------------------------------

def safe_filename_from_url(
    url: str,
    index: int,
) -> str:
    """
    URL-ből fájlrendszer-kompatibilis fájlnevet készít.
    """

    parsed = urllib.parse.urlparse(
        url
    )


    filename = Path(
        parsed.path
    ).name


    if not filename:

        filename = "resource"


    filename = re.sub(
        r"[^A-Za-z0-9_.-]+",
        "_",
        filename,
    )


    return (
        f"{index:02d}_{filename}"
    )


# ------------------------------------------------------------
# 14. KULCSSZÓ-KÖRNYEZET KERESÉSE
# ------------------------------------------------------------

def find_keyword_contexts(
    text: str,
    keyword: str,
) -> list[str]:
    """
    Egy kulcsszó körüli releváns részleteket ad vissza.
    """

    lower_text = (
        text.lower()
    )


    lower_keyword = (
        keyword.lower()
    )


    position = 0

    contexts = []


    while (
        len(contexts)
        <
        MAX_MATCHES_PER_KEYWORD
    ):

        found = lower_text.find(
            lower_keyword,
            position,
        )


        if found == -1:

            break


        start = max(
            0,
            found
            -
            CONTEXT_CHARS,
        )


        end = min(
            len(text),
            found
            +
            len(keyword)
            +
            CONTEXT_CHARS,
        )


        context = (
            text[
                start:end
            ]
        )


        context = re.sub(
            r"\s+",
            " ",
            context,
        )


        contexts.append(
            context
        )


        position = (
            found
            +
            len(
                keyword
            )
        )


    return contexts


# ------------------------------------------------------------
# 15. SZÖVEG TECHNIKAI VIZSGÁLATA
# ------------------------------------------------------------

def inspect_text(
    source_name: str,
    text: str,
) -> None:
    """
    Egy HTML vagy JavaScript erőforrásban megkeresi
    a custom-output működéshez fontos kifejezéseket.
    """

    print()

    print(
        "============================================================"
    )

    print(
        f"FORRÁS VIZSGÁLATA: {source_name}"
    )

    print(
        "============================================================"
    )


    print(
        f"Karakterek: "
        f"{len(text):,}"
    )


    for keyword in INTERESTING_KEYWORDS:

        contexts = (
            find_keyword_contexts(
                text,
                keyword,
            )
        )


        if not contexts:

            continue


        print()

        print(
            f"KULCSSZÓ: {keyword}"
        )


        print(
            f"Találatok: "
            f"{len(contexts)}"
        )


        for index, context in enumerate(
            contexts,
            start=1,
        ):

            print()

            print(
                f"  --- #{index} ---"
            )


            print(
                f"  {context}"
            )


# ------------------------------------------------------------
# 16. URL-SZERŰ STRINGEK KERESÉSE
# ------------------------------------------------------------

def inspect_url_strings(
    source_name: str,
    text: str,
) -> None:
    """
    Olyan JavaScript stringeket keres, amelyek további
    Hydstra generált fájlokra vagy CGI-kre utalnak.
    """

    patterns = [
        r"""["']([^"']*wgen[^"']*)["']""",
        r"""["']([^"']*webhyd\.pl[^"']*)["']""",
        r"""["']([^"']*\.js[^"']*)["']""",
        r"""["']([^"']*\.xml[^"']*)["']""",
    ]


    matches = []


    for pattern in patterns:

        for match in re.findall(
            pattern,
            text,
            flags=re.IGNORECASE,
        ):

            clean_match = (
                match.strip()
            )


            if (
                clean_match
                and
                clean_match not in matches
            ):

                matches.append(
                    clean_match
                )


    if not matches:

        return


    print()

    print(
        f"URL-SZERŰ STRINGEK [{source_name}]"
    )


    for match in matches[:100]:

        print(
            f"  - {match}"
        )


# ------------------------------------------------------------
# 17. DEPENDENCIÁK LETÖLTÉSE
# ------------------------------------------------------------

def download_dependencies(
    opener,
    page_url: str,
    html_text: str,
    cookies: dict,
) -> None:
    """
    Feltérképezi és letölti a Custom Output oldal
    közvetlen JavaScript függőségeit.
    """

    parser = DependencyParser()


    parser.feed(
        html_text
    )


    base_url = determine_base_url(
        page_url,
        parser,
    )


    print()

    print(
        "============================================"
    )

    print(
        "CUSTOM OUTPUT OLDAL FÜGGŐSÉGEI"
    )

    print(
        "============================================"
    )


    print(
        f"HTML <base href>: "
        f"{parser.base_href}"
    )


    print(
        f"Használt base URL: "
        f"{base_url}"
    )


    # --------------------------------------------------------
    # INLINE SCRIPT BLOKKOK
    # --------------------------------------------------------

    print()

    print(
        f"Inline script blokkok: "
        f"{len(parser.inline_scripts)}"
    )


    for index, script_text in enumerate(
        parser.inline_scripts,
        start=1,
    ):

        print()

        print(
            f"--- INLINE SCRIPT #{index} ---"
        )


        print(
            script_text
        )


        inspect_text(
            f"inline_script_{index}",
            script_text,
        )


        inspect_url_strings(
            f"inline_script_{index}",
            script_text,
        )


    # --------------------------------------------------------
    # KÜLSŐ JAVASCRIPT FÁJLOK
    # --------------------------------------------------------

    print()

    print(
        f"Külső JavaScript fájlok: "
        f"{len(parser.script_sources)}"
    )


    cookie_header = (
        build_cookie_header(
            cookies
        )
    )


    for index, source in enumerate(
        parser.script_sources,
        start=1,
    ):

        absolute_url = urllib.parse.urljoin(
            base_url,
            source,
        )


        print()

        print(
            f"SCRIPT #{index}"
        )


        print(
            f"  src: {source}"
        )


        print(
            f"  URL: {absolute_url}"
        )


        headers = {
            "Referer": page_url,
        }


        if cookie_header:

            headers[
                "Cookie"
            ] = cookie_header


        try:

            (
                final_url,
                raw_content,
                script_text,
            ) = download_text(
                opener,
                absolute_url,
                extra_headers=headers,
            )


        except Exception as error:

            print(
                f"  LETÖLTÉSI HIBA: "
                f"{error}"
            )

            continue


        filename = safe_filename_from_url(
            final_url,
            index,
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
            f"  Méret: "
            f"{len(raw_content):,} byte"
        )


        print(
            f"  Mentve: "
            f"{output_file}"
        )


        inspect_text(
            filename,
            script_text,
        )


        inspect_url_strings(
            filename,
            script_text,
        )


    # --------------------------------------------------------
    # EGYÉB HTML FÜGGŐSÉGEK
    # --------------------------------------------------------

    print()

    print(
        "Egyéb függőségek:"
    )


    for href in parser.links:

        print(
            "  LINK: "
            f"{urllib.parse.urljoin(base_url, href)}"
        )


    for source in parser.iframes:

        print(
            "  IFRAME: "
            f"{urllib.parse.urljoin(base_url, source)}"
        )


    for source in parser.frames:

        print(
            "  FRAME: "
            f"{urllib.parse.urljoin(base_url, source)}"
        )


# ------------------------------------------------------------
# 18. RAW HTML VIZSGÁLAT
# ------------------------------------------------------------

def inspect_raw_cf_html(
    html_text: str,
) -> None:
    """
    A Custom Output shell HTML teljes technikai tartalmát
    is átvizsgálja.
    """

    inspect_text(
        "T0103 cf HTML",
        html_text,
    )


    inspect_url_strings(
        "T0103 cf HTML",
        html_text,
    )


# ------------------------------------------------------------
# 19. FŐPROGRAM
# ------------------------------------------------------------

def main() -> None:
    """
    Lefuttatja Passo Rolle Custom Output oldalának
    dependency-vizsgálatát.
    """

    print()

    print(
        "============================================"
    )

    print(
        "METEOTRENTINO CUSTOM OUTPUT DEPENDENCY VIZSGÁLAT"
    )

    print(
        "============================================"
    )


    RAW_OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    # --------------------------------------------------------
    # 19.1. HTTP KLIENS
    # --------------------------------------------------------

    opener = (
        create_http_opener()
    )


    # --------------------------------------------------------
    # 19.2. ANONIM SESSION
    # --------------------------------------------------------

    cookies = (
        initialise_anonymous_session(
            opener
        )
    )


    # --------------------------------------------------------
    # 19.3. CUSTOM OUTPUT OLDAL
    # --------------------------------------------------------

    (
        cf_final_url,
        cf_html,
    ) = download_cf_page(
        opener,
        cookies,
    )


    # --------------------------------------------------------
    # 19.4. RAW HTML VIZSGÁLATA
    # --------------------------------------------------------

    inspect_raw_cf_html(
        cf_html
    )


    # --------------------------------------------------------
    # 19.5. DEPENDENCIÁK VIZSGÁLATA
    # --------------------------------------------------------

    download_dependencies(
        opener,
        cf_final_url,
        cf_html,
        cookies,
    )


    print()

    print(
        "============================================"
    )

    print(
        "DEPENDENCY DIAGNOSZTIKA KÉSZ ✅"
    )

    print(
        "============================================"
    )


    print()

    print(
        f"Raw output könyvtár:"
    )


    print(
        f"  {RAW_OUTPUT_DIR}"
    )


# ------------------------------------------------------------
# 20. SCRIPT INDÍTÁSA
# ------------------------------------------------------------

if __name__ == "__main__":
    main()