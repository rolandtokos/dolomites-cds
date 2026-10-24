"""
MeteoTrentino historikus portál generált menü-JavaScriptjének vizsgálata
========================================================================

Mit csinál ez a script?
-----------------------
A MeteoTrentino historikus portál működő böngészős felületének
generált JavaScript menüfájlját vizsgálja.

A korábbi diagnosztika során kiderült, hogy a ?menu oldal
betölti ezt a dinamikusan generált fájlt:

    wgen/menu.anon.js

Ez a fájl különösen érdekes, mert várhatóan ez tartalmazza
azokat a menüpontokat és belső CGI-hívásokat, amelyekkel a
böngészős alkalmazás megnyitja például:

    - Dettagli
    - Valori recenti
    - Output Predefiniti
    - Output Personalizzati

Miért van erre szükség?
-----------------------
A közvetlen Hydstra SOAP JSonCall ezen a MeteoTrentino
telepítésen HTTP 502 hibába futott.

A Hydstra REST megközelítés sem adott JSON választ.

Ezért nem próbálunk további API-formátumokat találgatni.

Ehelyett azt vizsgáljuk meg, hogy a TÉNYLEGESEN MŰKÖDŐ
böngészős felület milyen belső URL-eket és CGI-paramétereket
használ.

Ha megtaláljuk az "Output Personalizzati" menüponthoz tartozó
hívást, ugyanazt a szerveroldali folyamatot reprodukálhatjuk
Pythonból.

Fontos javítás
--------------
A MeteoTrentino régi Hydstra HTML-oldala ezt használja:

    <base href="http://storico.meteotrentino.it/" />

Ez azt jelenti, hogy például:

    wgen/menu.anon.js

NEM a jelenlegi CGI URL könyvtárához tartozik:

    /cgi/wgen/menu.anon.js

hanem a webhely gyökeréhez:

    /wgen/menu.anon.js

A script ezért felismeri a HTML <base href> elemét, és a
JavaScript URL-eket ehhez viszonyítva oldja fel.

A script:
---------
1. letölti a ?menu oldalt;
2. felismeri annak <base href> értékét;
3. kikeresi a JavaScript src URL-eket;
4. megtalálja és letölti a menu.anon.js fájlt;
5. eltárolja raw formában;
6. kulcsszavak körüli JavaScript-részleteket keres;
7. kinyeri a CGI / URL-szerű értékeket;
8. megkeresi a valószínű menü- és frame-hívásokat;
9. külön célzottan vizsgálja az Output Personalizzati
   menüpont környezetét.

A script kizárólag GET kéréseket használ.
Nem generál meteorológiai outputot és nem módosít
szerveroldali adatot.
"""

from html.parser import HTMLParser
from pathlib import Path

import re
import urllib.parse
import urllib.request


# ------------------------------------------------------------
# 1. METEOTRENTINO URL-EK
# ------------------------------------------------------------

# A historikus MeteoTrentino webhely gyökere.
SITE_ROOT_URL = (
    "http://storico.meteotrentino.it/"
)


# A működő historikus menü CGI oldal.
MENU_URL = (
    "http://storico.meteotrentino.it/"
    "cgi/webhyd.pl?menu"
)


# ------------------------------------------------------------
# 2. OUTPUT KÖNYVTÁR
# ------------------------------------------------------------

# A letöltött HTML és JavaScript fájlokat raw formában
# megőrizzük, hogy a feldolgozás reprodukálható legyen.
RAW_OUTPUT_DIR = Path(
    "data/raw/stations/meteotrentino/"
    "historical_javascript"
)


# A menu CGI oldal eredeti HTML-je.
RAW_MENU_HTML_FILE = (
    RAW_OUTPUT_DIR
    /
    "menu.html"
)


# A generált anonim menü JavaScript.
RAW_MENU_JS_FILE = (
    RAW_OUTPUT_DIR
    /
    "menu.anon.js"
)


# ------------------------------------------------------------
# 3. KERESÉSI BEÁLLÍTÁSOK
# ------------------------------------------------------------

# Olasz és technikai kulcsszavakat is keresünk.
#
# A legfontosabb cél az Output Personalizzati
# belső hívásának megtalálása.
KEYWORDS = (
    "output personalizzati",
    "personalizzati",
    "output predefiniti",
    "predefiniti",
    "valori recenti",
    "dettagli",
    "output",
    "custom",
    "report",
    "download",
    "csv",
    "stazione",
    "station",
    "parametro",
    "parameter",
    "webhyd.pl",
    "displayframe",
    "openframe",
    "showframe",
    "tree",
    "ts",
    "plot",
    "table",
)


# Egy kulcsszó körül ennyi karaktert jelenítünk meg.
CONTEXT_CHARACTERS = 500


# Egy kulcsszó esetén legfeljebb ennyi találatot
# írunk ki a terminálra.
MAX_MATCHES_PER_KEYWORD = 10


# ------------------------------------------------------------
# 4. HTML METAADAT PARSER
# ------------------------------------------------------------

class MenuHTMLParser(HTMLParser):
    """
    A ?menu HTML-oldalból kigyűjti:

    - a <base href> értékét;
    - a külső JavaScript fájlokat.

    A <base href> különösen fontos a MeteoTrentino régi
    Hydstra rendszerében, mert a relatív statikus URL-eket
    nem a /cgi/ útvonalhoz kell viszonyítani.
    """

    def __init__(self):

        super().__init__()

        self.base_href = None

        self.script_sources = []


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
        # BASE HREF
        # ----------------------------------------------------

        if tag == "base":

            href = attributes.get(
                "href"
            )


            if href:

                self.base_href = href


        # ----------------------------------------------------
        # JAVASCRIPT SRC
        # ----------------------------------------------------

        elif tag == "script":

            source = attributes.get(
                "src"
            )


            if source:

                self.script_sources.append(
                    source
                )


# ------------------------------------------------------------
# 5. HTTP LETÖLTÉS
# ------------------------------------------------------------

def download_text(
    url: str,
) -> tuple[
    str,
    bytes,
    str,
]:
    """
    Letölt egy szöveges webes erőforrást.

    Visszaadja:

    - a redirectek utáni végleges URL-t;
    - az eredeti byte tartalmat;
    - a dekódolt szöveget.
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
                "application/javascript,"
                "text/javascript,"
                "*/*"
            ),

            # A régi CGI szerver miatt egyszerűbb,
            # ha nem tartjuk fenn a kapcsolatot.
            "Connection": "close",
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
    # KARAKTERKÓDOLÁS FELISMERÉSE
    # --------------------------------------------------------

    # A MeteoTrentino régi Hydstra rendszere gyakran
    # ISO-8859-1 karakterkódolást használ.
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

        # Biztonsági fallback.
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
# 6. MENU OLDAL LETÖLTÉSE
# ------------------------------------------------------------

def download_menu_page() -> tuple[
    str,
    str,
]:
    """
    Letölti a MeteoTrentino ?menu CGI-oldalt.

    Az eredeti HTML-t raw fájlként is elmentjük.
    """

    print(
        "MeteoTrentino ?menu oldal letöltése..."
    )


    (
        final_url,
        raw_content,
        html_text,
    ) = download_text(
        MENU_URL
    )


    RAW_OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    RAW_MENU_HTML_FILE.write_bytes(
        raw_content
    )


    print(
        f"  Végleges URL: {final_url}"
    )


    print(
        f"  Méret: {len(raw_content):,} byte"
    )


    print(
        f"  Mentve: {RAW_MENU_HTML_FILE}"
    )


    return (
        final_url,
        html_text,
    )


# ------------------------------------------------------------
# 7. HTML BASE URL MEGHATÁROZÁSA
# ------------------------------------------------------------

def determine_base_url(
    page_url: str,
    parser: MenuHTMLParser,
) -> str:
    """
    Meghatározza, mihez kell viszonyítani a relatív
    HTML-erőforrásokat.

    A böngészők ezt automatikusan megteszik:

        <base href="...">

    esetén a relatív src/href értékeket a base URL-hez
    viszonyítják.

    Python urllib.parse.urljoin ezt csak akkor tudja,
    ha mi magunk megadjuk neki a helyes base URL-t.
    """

    # Ha a HTML explicit <base href> értéket adott,
    # mindig azt használjuk.
    if parser.base_href:

        return urllib.parse.urljoin(
            page_url,
            parser.base_href,
        )


    # Ha nincs <base>, akkor a normál HTML szabály szerint
    # a dokumentum saját URL-je a kiindulópont.
    return page_url


# ------------------------------------------------------------
# 8. MENU.ANON.JS URL MEGHATÁROZÁSA
# ------------------------------------------------------------

def find_menu_javascript_url(
    page_url: str,
    html_text: str,
) -> str:
    """
    Megkeresi a generált menu.anon.js JavaScript URL-jét.

    Fontos:
    figyelembe veszi a HTML <base href> elemét.

    Ez javítja az előző script hibáját, amely tévesen:

        /cgi/wgen/menu.anon.js

    útvonalat generált a helyes:

        /wgen/menu.anon.js

    helyett.
    """

    parser = MenuHTMLParser()


    parser.feed(
        html_text
    )


    # --------------------------------------------------------
    # BASE URL
    # --------------------------------------------------------

    base_url = determine_base_url(
        page_url,
        parser,
    )


    print()

    print(
        "HTML URL-feloldás:"
    )


    print(
        f"  Dokumentum URL: "
        f"{page_url}"
    )


    print(
        f"  HTML <base href>: "
        f"{parser.base_href}"
    )


    print(
        f"  Használt base URL: "
        f"{base_url}"
    )


    # --------------------------------------------------------
    # JAVASCRIPT FORRÁSOK
    # --------------------------------------------------------

    print()

    print(
        "JavaScript fájlok a ?menu oldalon:"
    )


    menu_js_url = None


    for source in parser.script_sources:

        # A relatív src értéket a HTML base URL-hez
        # viszonyítjuk.
        absolute_url = urllib.parse.urljoin(
            base_url,
            source,
        )


        print(
            f"  - {absolute_url}"
        )


        # A generált anonim menu JavaScript
        # az érdekes számunkra.
        if (
            "menu.anon.js"
            in source.lower()
        ):

            menu_js_url = absolute_url


    if menu_js_url is None:

        raise ValueError(
            "Nem található menu.anon.js "
            "a MeteoTrentino ?menu oldalon."
        )


    return menu_js_url


# ------------------------------------------------------------
# 9. MENU JAVASCRIPT LETÖLTÉSE
# ------------------------------------------------------------

def download_menu_javascript(
    url: str,
) -> str:
    """
    Letölti a szerver által generált menu.anon.js fájlt.

    Az eredeti JavaScriptet raw fájlként is megőrizzük.
    """

    print()

    print(
        "menu.anon.js letöltése..."
    )


    print(
        f"  URL: {url}"
    )


    (
        final_url,
        raw_content,
        javascript_text,
    ) = download_text(
        url
    )


    RAW_MENU_JS_FILE.write_bytes(
        raw_content
    )


    print(
        f"  Végleges URL: {final_url}"
    )


    print(
        f"  Méret: {len(raw_content):,} byte"
    )


    print(
        f"  Mentve: {RAW_MENU_JS_FILE}"
    )


    return javascript_text


# ------------------------------------------------------------
# 10. JAVASCRIPT ALAPINFORMÁCIÓK
# ------------------------------------------------------------

def print_javascript_summary(
    javascript_text: str,
) -> None:
    """
    Rövid technikai összefoglalót ír ki
    a letöltött JavaScriptről.
    """

    print()

    print(
        "============================================"
    )

    print(
        "JAVASCRIPT ALAPINFORMÁCIÓK"
    )

    print(
        "============================================"
    )


    print(
        f"Karakterek száma: "
        f"{len(javascript_text):,}"
    )


    print(
        f"Sorok száma: "
        f"{len(javascript_text.splitlines()):,}"
    )


# ------------------------------------------------------------
# 11. KULCSSZAVAK KÖRNYEZETÉNEK KERESÉSE
# ------------------------------------------------------------

def inspect_keyword_contexts(
    javascript_text: str,
) -> None:
    """
    Megkeresi a fontos kulcsszavakat és kiírja
    a körülöttük található JavaScript-részleteket.

    Ez akkor is működik, ha a JavaScript nagy része
    egyetlen hosszú sorban található.
    """

    print()

    print(
        "============================================"
    )

    print(
        "KULCSSZÓ-KÖRNYEZETEK"
    )

    print(
        "============================================"
    )


    lower_text = (
        javascript_text.lower()
    )


    total_matches = 0


    for keyword in KEYWORDS:

        keyword_lower = (
            keyword.lower()
        )


        start_position = 0

        keyword_matches = []


        while True:

            position = lower_text.find(
                keyword_lower,
                start_position,
            )


            if position == -1:

                break


            keyword_matches.append(
                position
            )


            start_position = (
                position
                +
                len(
                    keyword_lower
                )
            )


        if not keyword_matches:

            continue


        print()

        print(
            f"KULCSSZÓ: {keyword}"
        )


        print(
            f"Találatok: {len(keyword_matches)}"
        )


        total_matches += len(
            keyword_matches
        )


        # Egyetlen kulcsszó esetében nem öntjük ki
        # korlátlanul az összes találatot.
        for match_number, position in enumerate(
            keyword_matches[
                :MAX_MATCHES_PER_KEYWORD
            ],
            start=1,
        ):

            context_start = max(
                0,
                position
                -
                CONTEXT_CHARACTERS,
            )


            context_end = min(
                len(
                    javascript_text
                ),
                position
                +
                len(
                    keyword
                )
                +
                CONTEXT_CHARACTERS,
            )


            context = (
                javascript_text[
                    context_start:
                    context_end
                ]
            )


            # Whitespace normalizálás a terminál
            # jobb olvashatósága érdekében.
            context = re.sub(
                r"\s+",
                " ",
                context,
            )


            print()

            print(
                f"  --- találat #{match_number} ---"
            )


            print(
                f"  {context}"
            )


    print()

    print(
        f"Összes kulcsszótalálat: "
        f"{total_matches}"
    )


# ------------------------------------------------------------
# 12. URL-SZERŰ STRINGEK KERESÉSE
# ------------------------------------------------------------

def inspect_url_like_strings(
    javascript_text: str,
) -> None:
    """
    Megkeresi a JavaScriptben található CGI / URL-szerű
    stringeket.

    Különösen érdekesek például:

        webhyd.pl?...
        *.pl?...
        /cgi/...
    """

    print()

    print(
        "============================================"
    )

    print(
        "URL / CGI SZERŰ STRINGEK"
    )

    print(
        "============================================"
    )


    patterns = [
        # webhyd.pl?... formák
        r"""["']([^"']*webhyd\.pl\?[^"']*)["']""",

        # bármilyen Perl CGI queryvel
        r"""["']([^"']*\.pl\?[^"']*)["']""",

        # /cgi/ útvonalak
        r"""["']([^"']*/cgi/[^"']*)["']""",

        # ?query jellegű belső végpontok
        r"""["'](\?[A-Za-z0-9_=&%+.\-]+)["']""",
    ]


    matches = []


    for pattern in patterns:

        pattern_matches = re.findall(
            pattern,
            javascript_text,
            flags=re.IGNORECASE,
        )


        for match in pattern_matches:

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

        print(
            "Nem találtunk közvetlen CGI / URL-stringet."
        )

        return


    for index, match in enumerate(
        matches,
        start=1,
    ):

        print(
            f"  {index}. {match}"
        )


# ------------------------------------------------------------
# 13. JAVASCRIPT FUNKCIÓHÍVÁSOK KERESÉSE
# ------------------------------------------------------------

def inspect_function_calls(
    javascript_text: str,
) -> None:
    """
    Megkeresi azokat a JavaScript-részleteket,
    amelyek várhatóan menüpontot vagy frame-et nyitnak.

    Külön figyelünk például:

        displayFrame(...)
        .add(...)
        location = ...
        window.open(...)
    """

    print()

    print(
        "============================================"
    )

    print(
        "VALÓSZÍNŰ MENÜ / FRAME HÍVÁSOK"
    )

    print(
        "============================================"
    )


    patterns = [
        r"displayFrame\s*\([^;]{0,1000}\)",

        r"\.add\s*\([^;]{0,1500}\)",

        r"location(?:\.href)?\s*=\s*[^;]{0,1000}",

        r"window\.open\s*\([^;]{0,1000}\)",

        r"openFrame\s*\([^;]{0,1000}\)",

        r"showFrame\s*\([^;]{0,1000}\)",
    ]


    matches = []


    for pattern in patterns:

        pattern_matches = re.findall(
            pattern,
            javascript_text,
            flags=(
                re.IGNORECASE
                |
                re.DOTALL
            ),
        )


        for match in pattern_matches:

            clean_match = re.sub(
                r"\s+",
                " ",
                match,
            ).strip()


            if (
                clean_match
                and
                clean_match not in matches
            ):

                matches.append(
                    clean_match
                )


    if not matches:

        print(
            "Nem találtunk ismert formájú "
            "menü/frame hívást."
        )

        return


    # Legfeljebb 100 egyedi találatot írunk ki.
    for index, match in enumerate(
        matches[:100],
        start=1,
    ):

        print()

        print(
            f"#{index}"
        )


        print(
            f"  {match}"
        )


# ------------------------------------------------------------
# 14. OUTPUT PERSONALIZZATI CÉLZOTT KERESÉS
# ------------------------------------------------------------

def inspect_custom_output_blocks(
    javascript_text: str,
) -> None:
    """
    Célzottan megkeresi az "Output Personalizzati"
    szöveg körüli JavaScript-blokkot.

    Ez jelenleg a diagnosztika legfontosabb része.

    Ha megtaláljuk, jó eséllyel mellette szerepel majd
    az a belső CGI-hívás is, amely a személyre szabott
    historikus adatlekérő oldalt megnyitja.
    """

    print()

    print(
        "============================================"
    )

    print(
        "OUTPUT PERSONALIZZATI CÉLZOTT KERESÉS"
    )

    print(
        "============================================"
    )


    search_terms = [
        "Output Personalizzati",
        "Personalizzati",
    ]


    lower_text = (
        javascript_text.lower()
    )


    found_positions = []


    for term in search_terms:

        start_position = 0


        while True:

            position = lower_text.find(
                term.lower(),
                start_position,
            )


            if position == -1:

                break


            if position not in found_positions:

                found_positions.append(
                    position
                )


            start_position = (
                position
                +
                len(
                    term
                )
            )


    if not found_positions:

        print(
            "A pontos 'Output Personalizzati' "
            "szöveg nem szerepel a menu.anon.js fájlban."
        )

        return


    # A találatokat pozíció szerint rendezzük.
    found_positions.sort()


    print(
        f"Találatok száma: "
        f"{len(found_positions)}"
    )


    # Maximum az első 5 releváns blokkot írjuk ki.
    for index, position in enumerate(
        found_positions[:5],
        start=1,
    ):

        # Itt nagyobb környezetet használunk,
        # hogy lehetőleg a teljes menüdefiníció látszódjon.
        context_start = max(
            0,
            position
            -
            2500,
        )


        context_end = min(
            len(
                javascript_text
            ),
            position
            +
            4000,
        )


        context = (
            javascript_text[
                context_start:
                context_end
            ]
        )


        print()

        print(
            f"--- OUTPUT PERSONALIZZATI BLOKK #{index} ---"
        )


        print(
            context
        )


# ------------------------------------------------------------
# 15. "PERSONAL" / "OUTPUT" KÖRNYEZETEK BIZTONSÁGI KERESÉSE
# ------------------------------------------------------------

def inspect_fallback_output_contexts(
    javascript_text: str,
) -> None:
    """
    Ha a pontos olasz cím nem található, szélesebb
    keresést végzünk az outputtal kapcsolatos sorokra.

    Ez azért hasznos, mert a generált menüfájl
    használhat belső azonosítókat a látható felirat
    helyett.
    """

    print()

    print(
        "============================================"
    )

    print(
        "OUTPUT FALLBACK KERESÉS"
    )

    print(
        "============================================"
    )


    lines = (
        javascript_text
        .splitlines()
    )


    matching_lines = []


    for line_number, line in enumerate(
        lines,
        start=1,
    ):

        normalized = (
            line.lower()
        )


        if (
            "output" in normalized
            or
            "personal" in normalized
            or
            "custom" in normalized
        ):

            clean_line = (
                line.strip()
            )


            if len(
                clean_line
            ) > 2000:

                clean_line = (
                    clean_line[:2000]
                    +
                    " ..."
                )


            matching_lines.append(
                (
                    line_number,
                    clean_line,
                )
            )


    print(
        f"Talált sorok: "
        f"{len(matching_lines)}"
    )


    for line_number, line in matching_lines[:100]:

        print()

        print(
            f"  sor {line_number}:"
        )


        print(
            f"  {line}"
        )


# ------------------------------------------------------------
# 16. FŐPROGRAM
# ------------------------------------------------------------

def main() -> None:
    """
    Lefuttatja a MeteoTrentino generált menü-JavaScript
    teljes diagnosztikai vizsgálatát.
    """

    print()

    print(
        "============================================"
    )

    print(
        "METEOTRENTINO MENU JAVASCRIPT VIZSGÁLAT"
    )

    print(
        "============================================"
    )


    # --------------------------------------------------------
    # 16.1. ?MENU OLDAL LETÖLTÉSE
    # --------------------------------------------------------

    (
        menu_final_url,
        menu_html,
    ) = download_menu_page()


    # --------------------------------------------------------
    # 16.2. GENERÁLT MENU JAVASCRIPT URL
    # --------------------------------------------------------

    menu_js_url = (
        find_menu_javascript_url(
            menu_final_url,
            menu_html,
        )
    )


    print()

    print(
        "Generált menu JS:"
    )


    print(
        f"  {menu_js_url}"
    )


    # --------------------------------------------------------
    # 16.3. MENU.ANON.JS LETÖLTÉSE
    # --------------------------------------------------------

    javascript_text = (
        download_menu_javascript(
            menu_js_url
        )
    )


    # --------------------------------------------------------
    # 16.4. ALAPINFORMÁCIÓK
    # --------------------------------------------------------

    print_javascript_summary(
        javascript_text
    )


    # --------------------------------------------------------
    # 16.5. OUTPUT PERSONALIZZATI CÉLZOTT KERESÉS
    # --------------------------------------------------------

    inspect_custom_output_blocks(
        javascript_text
    )


    # --------------------------------------------------------
    # 16.6. FALLBACK OUTPUT KERESÉS
    # --------------------------------------------------------

    inspect_fallback_output_contexts(
        javascript_text
    )


    # --------------------------------------------------------
    # 16.7. KULCSSZAVAK KÖRNYEZETE
    # --------------------------------------------------------

    inspect_keyword_contexts(
        javascript_text
    )


    # --------------------------------------------------------
    # 16.8. CGI / URL STRINGEK
    # --------------------------------------------------------

    inspect_url_like_strings(
        javascript_text
    )


    # --------------------------------------------------------
    # 16.9. MENÜ / FRAME HÍVÁSOK
    # --------------------------------------------------------

    inspect_function_calls(
        javascript_text
    )


    print()

    print(
        "============================================"
    )

    print(
        "MENU JAVASCRIPT DIAGNOSZTIKA KÉSZ ✅"
    )

    print(
        "============================================"
    )


    print()

    print(
        "Raw fájlok:"
    )


    print(
        f"  {RAW_MENU_HTML_FILE}"
    )


    print(
        f"  {RAW_MENU_JS_FILE}"
    )


# ------------------------------------------------------------
# 17. SCRIPT INDÍTÁSA
# ------------------------------------------------------------

# A diagnosztika csak akkor indul el,
# ha ezt a scriptet közvetlenül futtatjuk.
if __name__ == "__main__":
    main()