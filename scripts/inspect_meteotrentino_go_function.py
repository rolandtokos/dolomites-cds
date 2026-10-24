"""
MeteoTrentino Hydstra go() navigációs függvény vizsgálata
===========================================================

Mit csinál ez a script?
-----------------------
A MeteoTrentino historikus Hydstra webalkalmazás azon
JavaScript-kódját vizsgálja, amely az állomások kiválasztását
kezeli.

A korábbi vizsgálatból már tudjuk, hogy például Passo Rolle
(T0103) menübejegyzése így működik:

    javascript:go('T0103','rs',1)

Ez azt jelenti, hogy amikor a felhasználó rákattint egy
állomásra, a Hydstra frontend egy "go" nevű JavaScript
függvényt hív meg.

A script célja annak kiderítése, hogy a go():

- milyen URL-t épít;
- milyen CGI végpontot hív;
- milyen paramétereket küld;
- milyen frame-et tölt be;
- hogyan kezeli az állomáskódot;
- hogyan aktiválja a Dettagli / Valori recenti /
  Output Predefiniti / Output Personalizzati füleket.

Miért van erre szükség?
-----------------------
A MeteoTrentino SOAP JSonCall ezen a publikus
telepítésen HTTP 502 hibába futott.

A dokumentált Hydstra REST elérés sem adott JSON-t.

Viszont maga a böngészős alkalmazás működik.

Ezért most nem egy általános Hydstra API működését
próbáljuk kitalálni, hanem pontosan azt követjük,
amit a működő MeteoTrentino frontend csinál.

Ha a go() függvényből megtaláljuk a tényleges
CGI-hívást, akkor a következő lépésben ugyanazt
a kérést reprodukálhatjuk Pythonból.

A script kizárólag publikus JavaScript és HTML
erőforrásokat tölt le.

Nem generál adatlekérést és nem módosít
szerveroldali adatot.
"""

from pathlib import Path

import re
import urllib.request


# ------------------------------------------------------------
# 1. METEOTRENTINO FORRÁSOK
# ------------------------------------------------------------

# A historikus alkalmazás fő JavaScript fájlja.
#
# A korábbi diagnosztika szerint ezt a ?menu oldal
# is betölti.
WEBHYD_JS_URL = (
    "http://storico.meteotrentino.it/"
    "wsys/webhyd.js"
)


# A ?menu oldal azért érdekes, mert több konfigurációs
# változó és tab-felirat közvetlenül ebben található.
MENU_URL = (
    "http://storico.meteotrentino.it/"
    "cgi/webhyd.pl?menu"
)


# ------------------------------------------------------------
# 2. OUTPUT KÖNYVTÁR
# ------------------------------------------------------------

RAW_OUTPUT_DIR = Path(
    "data/raw/stations/meteotrentino/"
    "historical_javascript"
)


RAW_WEBHYD_JS_FILE = (
    RAW_OUTPUT_DIR
    /
    "webhyd.js"
)


RAW_MENU_HTML_FILE = (
    RAW_OUTPUT_DIR
    /
    "menu_for_go_analysis.html"
)


# ------------------------------------------------------------
# 3. VIZSGÁLANDÓ KULCSSZAVAK
# ------------------------------------------------------------

# Nemcsak a go() érdekel.
#
# A go() gyakran további függvényeket hív, például:
#
# - displayFrame
# - location
# - tab kezelés
# - output kezelés
#
# Ezért ezek környezetét is megvizsgáljuk.
SEARCH_TERMS = (
    "function go",
    "go = function",
    "go=function",
    "displayFrame",
    "rsframe",
    "altframe",
    "rstabslabels",
    "alttabslabels",
    "Output Personalizzati",
    "CUSTOM",
    "webhyd.pl",
    "location.href",
    "document.location",
    "window.location",
    "output",
)


# ------------------------------------------------------------
# 4. HTTP LETÖLTÉS
# ------------------------------------------------------------

def download_text(
    url: str,
) -> tuple[bytes, str]:
    """
    Letölt egy szöveges webes erőforrást.

    A MeteoTrentino régi Hydstra rendszere gyakran
    ISO-8859-1 kódolást használ, ezért azt használjuk
    fallbackként.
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

            "Connection": "close",
        },
    )


    with urllib.request.urlopen(
        request,
        timeout=60,
    ) as response:

        raw_content = response.read()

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
        raw_content,
        text,
    )


# ------------------------------------------------------------
# 5. JAVASCRIPT FÜGGVÉNY KINYERÉSE
# ------------------------------------------------------------

def extract_named_function(
    javascript_text: str,
    function_name: str,
) -> str | None:
    """
    Megpróbál egy teljes JavaScript függvényt kinyerni.

    Például:

        function go(a, b, c) {
            ...
        }

    A regex önmagában nem elég biztonságos JavaScript
    függvényekhez, mert a függvény belsejében további
    kapcsos zárójelek lehetnek.

    Ezért:

    1. megtaláljuk a "function go(" kezdetét;
    2. megkeressük az első "{";
    3. karakterenként számoljuk a kapcsos zárójeleket;
    4. akkor állunk meg, amikor visszaértünk 0 mélységre.

    Ez egyszerű, de ilyen diagnosztikai célra jóval
    megbízhatóbb, mint egyetlen regex.
    """

    pattern = re.compile(
        rf"\bfunction\s+{re.escape(function_name)}\s*\(",
        flags=re.IGNORECASE,
    )


    match = pattern.search(
        javascript_text
    )


    if match is None:

        return None


    start_position = (
        match.start()
    )


    open_brace_position = javascript_text.find(
        "{",
        match.end(),
    )


    if open_brace_position == -1:

        return None


    brace_depth = 0

    in_single_quote = False

    in_double_quote = False

    escaped = False


    for position in range(
        open_brace_position,
        len(javascript_text),
    ):

        character = javascript_text[
            position
        ]


        # ----------------------------------------------------
        # ESCAPE KEZELÉSE
        # ----------------------------------------------------

        if escaped:

            escaped = False

            continue


        if character == "\\":

            escaped = True

            continue


        # ----------------------------------------------------
        # STRINGEK KEZELÉSE
        # ----------------------------------------------------

        if (
            character == "'"
            and
            not in_double_quote
        ):

            in_single_quote = (
                not in_single_quote
            )

            continue


        if (
            character == '"'
            and
            not in_single_quote
        ):

            in_double_quote = (
                not in_double_quote
            )

            continue


        # String belsejében lévő { vagy }
        # nem JavaScript blokkhatár.
        if (
            in_single_quote
            or
            in_double_quote
        ):

            continue


        # ----------------------------------------------------
        # KAPCSOS ZÁRÓJELEK SZÁMOLÁSA
        # ----------------------------------------------------

        if character == "{":

            brace_depth += 1


        elif character == "}":

            brace_depth -= 1


            if brace_depth == 0:

                return javascript_text[
                    start_position:
                    position + 1
                ]


    return None


# ------------------------------------------------------------
# 6. KULCSSZÓ KÖRNYEZET KINYERÉSE
# ------------------------------------------------------------

def find_term_contexts(
    text: str,
    term: str,
    context_chars: int = 700,
    max_matches: int = 10,
) -> list[str]:
    """
    Egy kifejezés előfordulásai körül szövegkörnyezetet
    készít.

    Ez akkor is segít, ha például a go() nem klasszikus:

        function go(...)

    formában van definiálva.
    """

    lower_text = (
        text.lower()
    )


    lower_term = (
        term.lower()
    )


    position = 0

    contexts = []


    while len(
        contexts
    ) < max_matches:

        found = lower_text.find(
            lower_term,
            position,
        )


        if found == -1:

            break


        start = max(
            0,
            found
            -
            context_chars,
        )


        end = min(
            len(text),
            found
            +
            len(term)
            +
            context_chars,
        )


        context = text[
            start:end
        ]


        # Terminálban könnyebben olvasható,
        # ha a sok whitespace-t összevonjuk.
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
                lower_term
            )
        )


    return contexts


# ------------------------------------------------------------
# 7. WEBHYD.JS LETÖLTÉSE
# ------------------------------------------------------------

def download_webhyd_javascript() -> str:
    """
    Letölti a Hydstra központi JavaScript fájlját.
    """

    print(
        "webhyd.js letöltése..."
    )


    raw_content, javascript_text = (
        download_text(
            WEBHYD_JS_URL
        )
    )


    RAW_OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    RAW_WEBHYD_JS_FILE.write_bytes(
        raw_content
    )


    print(
        f"  Méret: "
        f"{len(raw_content):,} byte"
    )


    print(
        f"  Sorok: "
        f"{len(javascript_text.splitlines()):,}"
    )


    print(
        f"  Mentve: "
        f"{RAW_WEBHYD_JS_FILE}"
    )


    return javascript_text


# ------------------------------------------------------------
# 8. MENU HTML LETÖLTÉSE
# ------------------------------------------------------------

def download_menu_html() -> str:
    """
    Letölti a MeteoTrentino ?menu HTML-oldalt.

    Ebben található több olyan inline konfiguráció,
    amely az állomásfülek kezelését szabályozhatja.
    """

    print()

    print(
        "?menu HTML letöltése..."
    )


    raw_content, html_text = (
        download_text(
            MENU_URL
        )
    )


    RAW_MENU_HTML_FILE.write_bytes(
        raw_content
    )


    print(
        f"  Méret: "
        f"{len(raw_content):,} byte"
    )


    print(
        f"  Mentve: "
        f"{RAW_MENU_HTML_FILE}"
    )


    return html_text


# ------------------------------------------------------------
# 9. GO() FÜGGVÉNY VIZSGÁLATA
# ------------------------------------------------------------

def inspect_go_function(
    sources: list[
        tuple[
            str,
            str,
        ]
    ],
) -> None:
    """
    Megkeresi a teljes go() függvényt az összes
    rendelkezésre álló forrásban.
    """

    print()

    print(
        "============================================"
    )

    print(
        "GO() FÜGGVÉNY"
    )

    print(
        "============================================"
    )


    found = False


    for source_name, source_text in sources:

        function_text = (
            extract_named_function(
                source_text,
                "go",
            )
        )


        if function_text is None:

            continue


        found = True


        print()

        print(
            f"FORRÁS: {source_name}"
        )


        print()

        print(
            function_text
        )


    if not found:

        print(
            "Nem találtunk klasszikus "
            "'function go(...)' definíciót."
        )


        print()

        print(
            "Ez nem feltétlenül hiba: "
            "a függvény lehet dinamikusan vagy "
            "más szintaxissal definiálva."
        )


# ------------------------------------------------------------
# 10. DISPLAYFRAME() VIZSGÁLATA
# ------------------------------------------------------------

def inspect_display_frame_function(
    sources: list[
        tuple[
            str,
            str,
        ]
    ],
) -> None:
    """
    Megkeresi a displayFrame() függvényt.

    A korábbi HTML-ben ez több helyen megjelent,
    és valószínűleg ez kapcsolja át a Hydstra
    különböző tartalmi frame-jeit.
    """

    print()

    print(
        "============================================"
    )

    print(
        "DISPLAYFRAME() FÜGGVÉNY"
    )

    print(
        "============================================"
    )


    found = False


    for source_name, source_text in sources:

        function_text = (
            extract_named_function(
                source_text,
                "displayFrame",
            )
        )


        if function_text is None:

            continue


        found = True


        print()

        print(
            f"FORRÁS: {source_name}"
        )


        print()

        print(
            function_text
        )


    if not found:

        print(
            "Nem találtunk klasszikus "
            "displayFrame() definíciót."
        )


# ------------------------------------------------------------
# 11. FONTOS KULCSSZAVAK VIZSGÁLATA
# ------------------------------------------------------------

def inspect_search_terms(
    sources: list[
        tuple[
            str,
            str,
        ]
    ],
) -> None:
    """
    Megkeresi a fontos navigációs és output-kifejezéseket
    mind a webhyd.js, mind a ?menu HTML forrásban.
    """

    print()

    print(
        "============================================"
    )

    print(
        "FONTOS KULCSSZAVAK ÉS KÖRNYEZETÜK"
    )

    print(
        "============================================"
    )


    for term in SEARCH_TERMS:

        total_for_term = 0


        for source_name, source_text in sources:

            contexts = find_term_contexts(
                source_text,
                term,
            )


            if not contexts:

                continue


            if total_for_term == 0:

                print()

                print(
                    f"KULCSSZÓ: {term}"
                )


            print()

            print(
                f"  FORRÁS: {source_name}"
            )


            print(
                f"  Találatok: "
                f"{len(contexts)}"
            )


            for index, context in enumerate(
                contexts,
                start=1,
            ):

                print()

                print(
                    f"    --- #{index} ---"
                )


                print(
                    f"    {context}"
                )


            total_for_term += len(
                contexts
            )


# ------------------------------------------------------------
# 12. CGI URL-SZERŰ RÉSZEK KERESÉSE
# ------------------------------------------------------------

def inspect_cgi_patterns(
    sources: list[
        tuple[
            str,
            str,
        ]
    ],
) -> None:
    """
    Megkeresi a JavaScript/HTML kódban a CGI-re
    vagy webhyd.pl-re utaló stringeket.

    Ezekből közvetlenül kiderülhet,
    hogyan épül fel az állomás kiválasztás utáni URL.
    """

    print()

    print(
        "============================================"
    )

    print(
        "CGI / WEBHYD.PL MINTÁK"
    )

    print(
        "============================================"
    )


    patterns = [
        # Teljes vagy relatív webhyd.pl URL.
        r"""["']([^"']*webhyd\.pl[^"']*)["']""",

        # Egyéb Perl CGI.
        r"""["']([^"']+\.pl\?[^"']+)["']""",

        # Általános /cgi/ útvonal.
        r"""["']([^"']*/cgi/[^"']*)["']""",
    ]


    unique_matches = []


    for source_name, source_text in sources:

        for pattern in patterns:

            matches = re.findall(
                pattern,
                source_text,
                flags=re.IGNORECASE,
            )


            for match in matches:

                entry = (
                    source_name,
                    match,
                )


                if entry not in unique_matches:

                    unique_matches.append(
                        entry
                    )


    if not unique_matches:

        print(
            "Nem találtunk közvetlen CGI URL-stringet."
        )

        return


    for source_name, match in unique_matches:

        print(
            f"  [{source_name}] "
            f"{match}"
        )


# ------------------------------------------------------------
# 13. RSFRAME / TAB KONFIGURÁCIÓ
# ------------------------------------------------------------

def inspect_tab_configuration(
    menu_html: str,
) -> None:
    """
    Célzottan megkeresi az rsframe és tab konfigurációt.

    Az 'rs' valószínűleg a meteorológiai állomások
    egyik Hydstra record-set / resource típusát jelöli.

    A menüben már láttuk:

        go('T0103', 'rs', 1)

    Ezért különösen fontos megérteni az 'rs'
    konfigurációját.
    """

    print()

    print(
        "============================================"
    )

    print(
        "RS / TAB KONFIGURÁCIÓ"
    )

    print(
        "============================================"
    )


    terms = (
        "rsframe",
        "rstabs",
        "rstabslabels",
        "alttabs",
        "alttabslabels",
    )


    found_any = False


    for term in terms:

        contexts = find_term_contexts(
            menu_html,
            term,
            context_chars=1000,
            max_matches=20,
        )


        if not contexts:

            continue


        found_any = True


        print()

        print(
            f"KULCSSZÓ: {term}"
        )


        for index, context in enumerate(
            contexts,
            start=1,
        ):

            print()

            print(
                f"--- #{index} ---"
            )


            print(
                context
            )


    if not found_any:

        print(
            "Nem található rs/tab konfiguráció "
            "a ?menu HTML-ben."
        )


# ------------------------------------------------------------
# 14. FŐPROGRAM
# ------------------------------------------------------------

def main() -> None:
    """
    Lefuttatja a MeteoTrentino Hydstra
    navigációs JavaScript teljes diagnosztikáját.
    """

    print()

    print(
        "============================================"
    )

    print(
        "METEOTRENTINO GO() FUNKCIÓ VIZSGÁLAT"
    )

    print(
        "============================================"
    )


    # --------------------------------------------------------
    # 14.1. FORRÁSOK LETÖLTÉSE
    # --------------------------------------------------------

    webhyd_js = (
        download_webhyd_javascript()
    )


    menu_html = (
        download_menu_html()
    )


    # Közös listában kezeljük őket,
    # hogy ugyanazokat a kereséseket mindkettőn
    # végre tudjuk hajtani.
    sources = [
        (
            "webhyd.js",
            webhyd_js,
        ),

        (
            "?menu HTML",
            menu_html,
        ),
    ]


    # --------------------------------------------------------
    # 14.2. GO() FÜGGVÉNY
    # --------------------------------------------------------

    inspect_go_function(
        sources
    )


    # --------------------------------------------------------
    # 14.3. DISPLAYFRAME()
    # --------------------------------------------------------

    inspect_display_frame_function(
        sources
    )


    # --------------------------------------------------------
    # 14.4. RS / TAB KONFIGURÁCIÓ
    # --------------------------------------------------------

    inspect_tab_configuration(
        menu_html
    )


    # --------------------------------------------------------
    # 14.5. CGI URL-EK
    # --------------------------------------------------------

    inspect_cgi_patterns(
        sources
    )


    # --------------------------------------------------------
    # 14.6. TOVÁBBI KULCSSZAVAK
    # --------------------------------------------------------

    inspect_search_terms(
        sources
    )


    print()

    print(
        "============================================"
    )

    print(
        "GO() DIAGNOSZTIKA ELKÉSZÜLT ✅"
    )

    print(
        "============================================"
    )


    print()

    print(
        "Raw fájlok:"
    )


    print(
        f"  {RAW_WEBHYD_JS_FILE}"
    )


    print(
        f"  {RAW_MENU_HTML_FILE}"
    )


# ------------------------------------------------------------
# 15. SCRIPT INDÍTÁSA
# ------------------------------------------------------------

if __name__ == "__main__":
    main()