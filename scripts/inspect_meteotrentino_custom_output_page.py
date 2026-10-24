"""
MeteoTrentino historikus "Output Personalizzati" oldal vizsgálata
=================================================================

Mit csinál ez a script?
-----------------------
A MeteoTrentino régi Hydstra historikus webalkalmazásának
egy konkrét meteorológiai állomáshoz tartozó
"Output Personalizzati" oldalát tölti le és elemzi.

A korábbi JavaScript-vizsgálatból már pontosan tudjuk,
hogyan működik az állomásválasztás.

Passo Rolle esetén:

    station ID = T0103
    category   = rs
    level      = 1

A MeteoTrentino frontend tabjai:

    df = Dettagli
    lf = Valori recenti
    pf = Output Predefiniti
    cf = Output Personalizzati

Ez alapján az egyedi output oldal CGI-kérése:

    http://storico.meteotrentino.it/cgi/webhyd.pl
        ?cf=T0103
        &cat=rs
        &lvl=1

Miért van erre szükség?
-----------------------
A webhyd.js "co()" függvényéből már tudjuk, hogy a
tényleges historikus adatlekéréshez ezek szükségesek:

    v   = változóazonosító(k)
    vn  = változó neve(i)
    p   = kiválasztott időszak
    o   = output típus
    i   = időbeli aggregáció / interval
    cat = kategória

Egyedi időszaknál pedig:

    d1 = kezdődátum
    d2 = záródátum

Ami még hiányzik:
-----------------
Nem tudjuk még, hogy a MeteoTrentino T0103 állomásnál
pontosan milyen értékeket használ például:

- hőmérsékletre;
- csapadékra;
- napi aggregációra;
- CSV outputra;
- egyedi dátumtartományra.

Ez a script ezeket olvassa ki közvetlenül a működő
MeteoTrentino HTML-oldalból.

A script:
---------
1. lekéri a ?menu oldalt;
2. kinyeri a JavaScript által létrehozott anonim cookie-kat;
3. ezekkel lekéri a T0103 custom-output oldalt;
4. elmenti annak eredeti HTML-jét;
5. kigyűjti:
   - input mezőket;
   - checkboxokat;
   - hidden mezőket;
   - select mezőket;
   - option értékeket;
   - JavaScript eseményeket;
6. külön megpróbálja azonosítani:
   - meteorológiai változókat;
   - period opciókat;
   - output opciókat;
   - interval opciókat.

Fontos
------
Ez a script még NEM generál meteorológiai exportot.

Csak a MeteoTrentino által kínált custom-output
konfigurációt olvassa ki.

Kizárólag GET kéréseket hajt végre.
"""

from html.parser import HTMLParser
from pathlib import Path

import re
import urllib.parse
import urllib.request


# ------------------------------------------------------------
# 1. METEOTRENTINO KONFIGURÁCIÓ
# ------------------------------------------------------------

SITE_ROOT = (
    "http://storico.meteotrentino.it"
)


WEBHYD_URL = (
    f"{SITE_ROOT}/cgi/webhyd.pl"
)


MENU_URL = (
    f"{WEBHYD_URL}?menu"
)


# ------------------------------------------------------------
# 2. TESZTÁLLOMÁS
# ------------------------------------------------------------

# Elsőként Passo Rolle historikus konfigurációját
# vizsgáljuk.
STATION_ID = "T0103"


STATION_NAME = "Passo Rolle"


# A MeteoTrentino frontendben:
#
# rs = meteorológiai állomás kategória
CATEGORY = "rs"


# Normál állomás szint.
GROUP_LEVEL = 1


# ------------------------------------------------------------
# 3. OUTPUT
# ------------------------------------------------------------

RAW_OUTPUT_DIR = Path(
    "data/raw/stations/meteotrentino/"
    "historical_custom_output"
)


RAW_HTML_FILE = (
    RAW_OUTPUT_DIR
    /
    f"{STATION_ID}_custom_output.html"
)


# ------------------------------------------------------------
# 4. HTML PARSER
# ------------------------------------------------------------

class CustomOutputParser(HTMLParser):
    """
    A MeteoTrentino custom-output HTML szerkezetét
    gyűjti össze.

    Fontos különbség a korábbi parserhez képest:
    ---------------------------------------------
    itt az input és select elemeket akkor is elmentjük,
    ha nincsenek hagyományos <form> elemben.

    A Hydstra JavaScript ugyanis közvetlenül:

        document.getElementsByTagName('input')

    és

        document.getElementById(...)

    alapján dolgozik.

    Emiatt maga az oldal akár <form> nélkül is
    teljesen működőképes lehet.
    """

    def __init__(self):

        super().__init__()

        self.inputs = []

        self.selects = []

        self.buttons = []

        self.scripts = []

        self.links = []

        self.current_select = None

        self.current_option = None


    def handle_starttag(
        self,
        tag,
        attrs,
    ):
        """
        Feldolgozza a fontos HTML elemeket.
        """

        tag = tag.lower()

        attributes = dict(
            attrs
        )


        # ----------------------------------------------------
        # INPUT
        # ----------------------------------------------------

        if tag == "input":

            self.inputs.append(
                {
                    "type": attributes.get(
                        "type",
                        "text",
                    ),

                    "name": attributes.get(
                        "name"
                    ),

                    "id": attributes.get(
                        "id"
                    ),

                    "value": attributes.get(
                        "value"
                    ),

                    "checked": (
                        "checked"
                        in attributes
                    ),

                    "onclick": attributes.get(
                        "onclick"
                    ),

                    "onchange": attributes.get(
                        "onchange"
                    ),
                }
            )


        # ----------------------------------------------------
        # SELECT
        # ----------------------------------------------------

        elif tag == "select":

            select = {
                "name": attributes.get(
                    "name"
                ),

                "id": attributes.get(
                    "id"
                ),

                "onchange": attributes.get(
                    "onchange"
                ),

                "options": [],
            }


            self.selects.append(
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

        elif tag == "button":

            self.buttons.append(
                {
                    "type": attributes.get(
                        "type"
                    ),

                    "name": attributes.get(
                        "name"
                    ),

                    "id": attributes.get(
                        "id"
                    ),

                    "value": attributes.get(
                        "value"
                    ),

                    "onclick": attributes.get(
                        "onclick"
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


    def handle_endtag(
        self,
        tag,
    ):
        """
        Lezárja a select / option parser állapotot.
        """

        tag = tag.lower()


        if tag == "option":

            self.current_option = None


        elif tag == "select":

            self.current_select = None


    def handle_data(
        self,
        data,
    ):
        """
        Az <option> látható feliratát is eltárolja.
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
# 5. HTTP SEGÉDFÜGGVÉNY
# ------------------------------------------------------------

def download_text(
    url: str,
    extra_headers: dict | None = None,
) -> tuple[
    str,
    bytes,
    str,
]:
    """
    Letölt egy MeteoTrentino HTML-oldalt.

    Paraméterek
    -----------
    url:
        Letöltendő URL.

    extra_headers:
        Opcionális további HTTP headerek,
        például Cookie vagy Referer.

    Visszatérés
    -----------
    final_url:
        Redirectek utáni URL.

    raw_content:
        Eredeti byte tartalom.

    text:
        Dekódolt HTML.
    """

    headers = {
        "User-Agent": (
            "Mozilla/5.0 "
            "(X11; Linux x86_64) "
            "AppleWebKit/537.36 "
            "Chrome/154.0 Safari/537.36"
        ),

        "Accept": (
            "text/html,"
            "application/xhtml+xml,"
            "*/*"
        ),

        "Connection": "close",
    }


    if extra_headers:

        headers.update(
            extra_headers
        )


    request = urllib.request.Request(
        url,
        headers=headers,
    )


    with urllib.request.urlopen(
        request,
        timeout=60,
    ) as response:

        raw_content = (
            response.read()
        )


        final_url = (
            response.geturl()
        )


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
# 6. ANONIM HYDSTRA COOKIE-K KINYERÉSE
# ------------------------------------------------------------

def get_anonymous_cookies() -> dict:
    """
    Lekéri a ?menu oldalt, és kinyeri a JavaScript által
    létrehozott anonim Hydstra cookie-kat.

    A MeteoTrentino HTML például ilyesmit tartalmaz:

        Cookies.create('username',"webuser");
        Cookies.create('userid',"598480224");
        Cookies.create('userclass',"anon");
        Cookies.create('is_admin',"0");

    Egy normál böngésző ezeket JavaScriptből létrehozza.

    urllib viszont nem futtat JavaScriptet, ezért
    manuálisan olvassuk ki és továbbítjuk őket.
    """

    print(
        "Anonim MeteoTrentino session inicializálása..."
    )


    (
        final_url,
        raw_content,
        html_text,
    ) = download_text(
        MENU_URL
    )


    print(
        f"  Menu URL: {final_url}"
    )


    print(
        f"  Menu HTML: "
        f"{len(raw_content):,} byte"
    )


    # --------------------------------------------------------
    # COOKIE.CREATE(...) KERESÉSE
    # --------------------------------------------------------

    cookie_pattern = re.compile(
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


    cookies = {}


    for name, value in cookie_pattern.findall(
        html_text
    ):

        cookies[
            name
        ] = value


    print()

    print(
        "  Talált anonim cookie-k:"
    )


    if not cookies:

        print(
            "    Nincs JavaScript cookie."
        )

    else:

        for name, value in cookies.items():

            print(
                f"    {name}={value}"
            )


    return cookies


# ------------------------------------------------------------
# 7. COOKIE HEADER
# ------------------------------------------------------------

def build_cookie_header(
    cookies: dict,
) -> str:
    """
    A cookie dictionaryből szabványos HTTP Cookie
    fejlécet készít.
    """

    return "; ".join(
        f"{name}={value}"
        for name, value
        in cookies.items()
    )


# ------------------------------------------------------------
# 8. CUSTOM OUTPUT URL
# ------------------------------------------------------------

def build_custom_output_url() -> str:
    """
    Elkészíti a MeteoTrentino custom-output oldal
    közvetlen CGI URL-jét.

    A webhyd.js alapján:

        app + '?cf=' + site
            + '&cat=' + category
            + '&lvl=' + grouplevel

    A frontend egy további cache-busting időbélyeget is
    hozzáad, de az nem része az adatlekérési logikának,
    ezért ennél a diagnosztikai kérésnél elhagyjuk.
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
# 9. CUSTOM OUTPUT OLDAL LETÖLTÉSE
# ------------------------------------------------------------

def download_custom_output_page(
    cookies: dict,
) -> str:
    """
    Letölti Passo Rolle Output Personalizzati oldalát.

    A böngésző viselkedését közelítjük azzal,
    hogy továbbítjuk a ?menu oldal JavaScriptjében
    generált anonim cookie-kat.
    """

    url = (
        build_custom_output_url()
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
        "Custom-output oldal letöltése..."
    )


    print(
        f"  Állomás: "
        f"{STATION_ID} / {STATION_NAME}"
    )


    print(
        f"  URL: {url}"
    )


    (
        final_url,
        raw_content,
        html_text,
    ) = download_text(
        url,
        extra_headers=headers,
    )


    RAW_OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    RAW_HTML_FILE.write_bytes(
        raw_content
    )


    print(
        f"  Végleges URL: "
        f"{final_url}"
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
# 10. METEOROLÓGIAI VÁLTOZÓK KINYERÉSE
# ------------------------------------------------------------

def extract_variables(
    parser: CustomOutputParser,
) -> list[dict]:
    """
    Megpróbálja párosítani a Hydstra változó-checkboxokat
    azok emberileg olvasható neveivel.

    A co() JavaScriptből tudjuk, hogy:

        checkbox neve:
            sel_<ID>

        a hozzá tartozó változónév:
            id="name_<ID>"

    Ezért például:

        sel_123
        name_123

    ugyanahhoz a meteorológiai változóhoz tartozik.
    """

    # Minden input ID alapján gyors lookupot készítünk.
    inputs_by_id = {
        item[
            "id"
        ]: item
        for item in parser.inputs
        if item[
            "id"
        ]
    }


    variables = []


    for item in parser.inputs:

        name = (
            item.get(
                "name"
            )
            or
            ""
        )


        # Csak a co() függvény által használt
        # sel_ prefixű mezők érdekelnek.
        if not name.startswith(
            "sel_"
        ):

            continue


        variable_id = (
            name[
                4:
            ]
        )


        name_input = inputs_by_id.get(
            f"name_{variable_id}"
        )


        variable_name = None


        if name_input:

            variable_name = (
                name_input.get(
                    "value"
                )
            )


        variables.append(
            {
                "variable_id": (
                    variable_id
                ),

                "variable_name": (
                    variable_name
                ),

                "checkbox_value": (
                    item.get(
                        "value"
                    )
                ),

                "checked": (
                    item.get(
                        "checked"
                    )
                ),
            }
        )


    return variables


# ------------------------------------------------------------
# 11. SELECT MEZŐ KIÍRÁSA
# ------------------------------------------------------------

def print_select(
    select: dict,
) -> None:
    """
    Egy teljes select mező és minden option értékének
    olvasható kiírása.
    """

    print()

    print(
        "------------------------------------------------------------"
    )


    print(
        f"SELECT: "
        f"id={select['id']} | "
        f"name={select['name']}"
    )


    print(
        f"onchange: "
        f"{select['onchange']}"
    )


    print(
        f"opciók száma: "
        f"{len(select['options'])}"
    )


    for index, option in enumerate(
        select[
            "options"
        ],
        start=1,
    ):

        selected_marker = (
            "  <-- DEFAULT"
            if option[
                "selected"
            ]
            else
            ""
        )


        print(
            f"  {index:>2}. "
            f"value={option['value']!r} | "
            f"text={option['text']!r}"
            f"{selected_marker}"
        )


# ------------------------------------------------------------
# 12. CUSTOM OUTPUT OLDAL ELEMZÉSE
# ------------------------------------------------------------

def inspect_custom_output_page(
    html_text: str,
) -> None:
    """
    Elemzi és kiírja a Passo Rolle custom-output
    konfiguráció legfontosabb elemeit.
    """

    parser = CustomOutputParser()


    parser.feed(
        html_text
    )


    print()

    print(
        "============================================"
    )

    print(
        "CUSTOM OUTPUT OLDAL ELEMZÉSE"
    )

    print(
        "============================================"
    )


    print(
        f"Input mezők: "
        f"{len(parser.inputs)}"
    )


    print(
        f"Select mezők: "
        f"{len(parser.selects)}"
    )


    print(
        f"Buttonok: "
        f"{len(parser.buttons)}"
    )


    # --------------------------------------------------------
    # 12.1. METEOROLÓGIAI VÁLTOZÓK
    # --------------------------------------------------------

    variables = extract_variables(
        parser
    )


    print()

    print(
        "============================================"
    )

    print(
        "METEOROLÓGIAI VÁLTOZÓK"
    )

    print(
        "============================================"
    )


    print(
        f"Talált változók: "
        f"{len(variables)}"
    )


    if not variables:

        print(
            "  Nem találtunk sel_* változómezőt."
        )


    for index, variable in enumerate(
        variables,
        start=1,
    ):

        print(
            f"  {index:>2}. "
            f"id={variable['variable_id']} | "
            f"name={variable['variable_name']!r} | "
            f"value={variable['checkbox_value']!r} | "
            f"checked={variable['checked']}"
        )


    # --------------------------------------------------------
    # 12.2. PERIOD / OUTPUT / INTERVAL
    # --------------------------------------------------------

    print()

    print(
        "============================================"
    )

    print(
        "PERIOD / OUTPUT / INTERVAL"
    )

    print(
        "============================================"
    )


    important_select_ids = {
        "period",
        "output",
        "interval",
    }


    found_important_select = False


    for select in parser.selects:

        select_id = (
            select.get(
                "id"
            )
            or
            ""
        )


        select_name = (
            select.get(
                "name"
            )
            or
            ""
        )


        if (
            select_id
            in important_select_ids
            or
            select_name
            in important_select_ids
        ):

            found_important_select = True

            print_select(
                select
            )


    if not found_important_select:

        print(
            "Nem találtuk a period/output/interval "
            "select mezőket név alapján."
        )


    # --------------------------------------------------------
    # 12.3. ÖSSZES SELECT
    # --------------------------------------------------------

    print()

    print(
        "============================================"
    )

    print(
        "ÖSSZES SELECT MEZŐ"
    )

    print(
        "============================================"
    )


    for select in parser.selects:

        print_select(
            select
        )


    # --------------------------------------------------------
    # 12.4. FONTOS INPUT MEZŐK
    # --------------------------------------------------------

    print()

    print(
        "============================================"
    )

    print(
        "FONTOS INPUT MEZŐK"
    )

    print(
        "============================================"
    )


    for item in parser.inputs:

        name = (
            item.get(
                "name"
            )
            or
            ""
        )


        item_id = (
            item.get(
                "id"
            )
            or
            ""
        )


        # Ezek érdekelnek különösen:
        #
        # sel_*   -> kiválasztható változók
        # name_*  -> változónevek
        # cdate*  -> custom időszak
        if (
            name.startswith(
                "sel_"
            )
            or
            item_id.startswith(
                "name_"
            )
            or
            "cdate"
            in item_id.lower()
            or
            "date"
            in name.lower()
        ):

            print(
                "  "
                f"type={item['type']} | "
                f"name={item['name']} | "
                f"id={item['id']} | "
                f"value={item['value']} | "
                f"checked={item['checked']}"
            )


    # --------------------------------------------------------
    # 12.5. BUTTONOK
    # --------------------------------------------------------

    print()

    print(
        "============================================"
    )

    print(
        "BUTTONOK"
    )

    print(
        "============================================"
    )


    for button in parser.buttons:

        print(
            "  "
            f"type={button['type']} | "
            f"name={button['name']} | "
            f"id={button['id']} | "
            f"value={button['value']} | "
            f"onclick={button['onclick']}"
        )


# ------------------------------------------------------------
# 13. ÉRDEKES RAW HTML SOROK
# ------------------------------------------------------------

def inspect_interesting_html_lines(
    html_text: str,
) -> None:
    """
    Olyan raw HTML-sorokat ír ki, amelyek segíthetnek
    a következő adatlekérő script megírásában.
    """

    keywords = (
        "sel_",
        "name_",
        'id="period"',
        'id="output"',
        'id="interval"',
        "cdate1",
        "cdate2",
        "onclick",
        "co(",
        "csv",
        "precipit",
        "temperat",
    )


    matches = []


    for line in html_text.splitlines():

        normalized = (
            line.lower()
        )


        if any(
            keyword.lower()
            in normalized
            for keyword in keywords
        ):

            clean_line = (
                line.strip()
            )


            if len(
                clean_line
            ) > 1500:

                clean_line = (
                    clean_line[
                        :1500
                    ]
                    +
                    " ..."
                )


            matches.append(
                clean_line
            )


    print()

    print(
        "============================================"
    )

    print(
        "ÉRDEKES RAW HTML SOROK"
    )

    print(
        "============================================"
    )


    print(
        f"Találatok: "
        f"{len(matches)}"
    )


    for line in matches[:100]:

        print()

        print(
            line
        )


# ------------------------------------------------------------
# 14. FŐPROGRAM
# ------------------------------------------------------------

def main() -> None:
    """
    Lefuttatja Passo Rolle MeteoTrentino
    custom-output oldalának diagnosztikáját.
    """

    print()

    print(
        "============================================"
    )

    print(
        "METEOTRENTINO CUSTOM OUTPUT VIZSGÁLAT"
    )

    print(
        "============================================"
    )


    RAW_OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    # --------------------------------------------------------
    # 14.1. ANONIM SESSION
    # --------------------------------------------------------

    cookies = (
        get_anonymous_cookies()
    )


    # --------------------------------------------------------
    # 14.2. PASSO ROLLE CUSTOM OUTPUT OLDAL
    # --------------------------------------------------------

    html_text = (
        download_custom_output_page(
            cookies
        )
    )


    # --------------------------------------------------------
    # 14.3. STRUKTURÁLT HTML ELEMZÉS
    # --------------------------------------------------------

    inspect_custom_output_page(
        html_text
    )


    # --------------------------------------------------------
    # 14.4. RAW HTML KONTEXTUS
    # --------------------------------------------------------

    inspect_interesting_html_lines(
        html_text
    )


    print()

    print(
        "============================================"
    )

    print(
        "CUSTOM OUTPUT DIAGNOSZTIKA KÉSZ ✅"
    )

    print(
        "============================================"
    )


    print()

    print(
        f"Raw HTML:"
    )


    print(
        f"  {RAW_HTML_FILE}"
    )


# ------------------------------------------------------------
# 15. SCRIPT INDÍTÁSA
# ------------------------------------------------------------

if __name__ == "__main__":
    main()