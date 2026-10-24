"""
MeteoTrentino Passo Rolle Custom Output XML/XSL vizsgálata
===========================================================

Mit csinál ez a script?
-----------------------
A MeteoTrentino historikus Hydstra webportál által használt
valódi Custom Output konfigurációs XML-t és az ahhoz tartozó
XSL transzformációt tölti le.

A korábbi JavaScript reverse engineering során kiderült,
hogy a Custom Output oldal ezt hívja:

    renderXML('T0103', 'cf')

A Hydstra webhyd.js renderXML() függvénye pedig így építi
fel az XML és XSL fájl URL-jét:

    xmlpath = webcacheroot
              + userclass
              + '/'
              + tab
              + siteid
              + '.xml'

    xslpath = winiroot
              + 'webhyd'
              + tab
              + '.xsl'

Passo Rolle esetén:

    siteid    = T0103
    tab       = cf
    userclass = anon

ezért a konkrét fájlok:

    /wgen/cache/anon/cfT0103.xml
    /wini/webhydcf.xsl

Miért fontos?
-------------
A böngésző a cfT0103.xml tartalmából építi fel az
"Output Personalizzati" formot.

Ebben várhatóan megtalálhatók:

- az elérhető meteorológiai változók;
- Hydstra változóazonosítók;
- változónevek;
- period opciók;
- output formátumok;
- interval / aggregációs lehetőségek;
- esetleges további metadata.

Az XSL fájl pedig megmutatja, hogyan lesz ebből
HTML checkbox / select / input mező.

Ez lesz az utolsó fontos diagnosztikai lépés a tényleges
historikus adatletöltő elkészítése előtt.

A script:
---------
1. anonim Hydstra sessiont inicializál;
2. meghívja Passo Rolle ?cf=T0103 oldalát, hogy a
   szerver biztosan legenerálja/frissítse a cache XML-t;
3. letölti a cfT0103.xml fájlt;
4. letölti a webhydcf.xsl fájlt;
5. raw formában elmenti mindkettőt;
6. XML parserrel feltérképezi:
   - tageket;
   - attribútumokat;
   - leaf értékeket;
7. célzottan keres:
   - temperature;
   - precipitation;
   - variable;
   - period;
   - interval;
   - output;
   - CSV
   jellegű értékeket.

A script kizárólag olvasási műveleteket végez.
"""

from collections import Counter
from pathlib import Path

import re
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET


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
# 2. PASSO ROLLE
# ------------------------------------------------------------

STATION_ID = "T0103"

STATION_NAME = "Passo Rolle"

CATEGORY = "rs"

GROUP_LEVEL = 1


# ------------------------------------------------------------
# 3. A REVERSE ENGINEERINGBŐL LEVEZETETT URL-EK
# ------------------------------------------------------------

# webcacheroot + userclass + '/' + tab + siteid + '.xml'
CUSTOM_OUTPUT_XML_URL = (
    f"{SITE_ROOT}/wgen/cache/anon/"
    f"cf{STATION_ID}.xml"
)


# winiroot + 'webhyd' + tab + '.xsl'
CUSTOM_OUTPUT_XSL_URL = (
    f"{SITE_ROOT}/wini/webhydcf.xsl"
)


# A cf oldal meghívása szükséges lehet ahhoz,
# hogy a szerver előállítsa vagy frissítse a cache XML-t.
CF_PAGE_URL = (
    f"{WEBHYD_URL}"
    f"?cf={STATION_ID}"
    f"&cat={CATEGORY}"
    f"&lvl={GROUP_LEVEL}"
)


# ------------------------------------------------------------
# 4. OUTPUT
# ------------------------------------------------------------

RAW_OUTPUT_DIR = Path(
    "data/raw/stations/meteotrentino/"
    "historical_custom_output_xml"
)


RAW_XML_FILE = (
    RAW_OUTPUT_DIR
    /
    f"cf{STATION_ID}.xml"
)


RAW_XSL_FILE = (
    RAW_OUTPUT_DIR
    /
    "webhydcf.xsl"
)


# ------------------------------------------------------------
# 5. KERESÉSI KULCSSZAVAK
# ------------------------------------------------------------

KEYWORDS = (
    "temper",
    "temp",
    "precip",
    "piogg",
    "rain",
    "variable",
    "variab",
    "period",
    "interval",
    "output",
    "csv",
    "daily",
    "day",
    "giorn",
    "month",
    "year",
    "custom",
    "quality",
)


# Maximum ennyi XML leaf elemet írunk ki,
# hogy a terminál-output kezelhető maradjon.
MAX_LEAF_OUTPUT = 300


# ------------------------------------------------------------
# 6. HTTP SEGÉDFÜGGVÉNY
# ------------------------------------------------------------

def download(
    url: str,
    headers: dict | None = None,
) -> tuple[bytes, str]:
    """
    Letölt egy HTTP erőforrást.

    Visszatérés:
        raw_content
        content_type
    """

    request_headers = {
        "User-Agent": (
            "Mozilla/5.0 "
            "(X11; Linux x86_64) "
            "AppleWebKit/537.36 "
            "Chrome/154.0 Safari/537.36"
        ),

        "Accept": (
            "application/xml,"
            "text/xml,"
            "text/html,"
            "*/*"
        ),

        "Connection": "close",
    }


    if headers:

        request_headers.update(
            headers
        )


    request = urllib.request.Request(
        url,
        headers=request_headers,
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


        print(
            f"  HTTP: {response.status}"
        )


        print(
            f"  Content-Type: {content_type}"
        )


        print(
            f"  Méret: {len(raw_content):,} byte"
        )


    return (
        raw_content,
        content_type,
    )


# ------------------------------------------------------------
# 7. SZÖVEG DEKÓDOLÁSA
# ------------------------------------------------------------

def decode_content(
    raw_content: bytes,
    content_type: str,
) -> str:
    """
    HTTP tartalmat szöveggé alakít.

    A régi Hydstra rendszer gyakran ISO-8859-1-et használ,
    de az XML akár UTF-8 is lehet.
    """

    charset_match = re.search(
        r"charset=([A-Za-z0-9_-]+)",
        content_type,
        flags=re.IGNORECASE,
    )


    if charset_match:

        charset = (
            charset_match.group(1)
        )

    else:

        # XML declarationből is megpróbáljuk
        # felismerni a karakterkódolást.
        prefix = raw_content[
            :200
        ].decode(
            "ascii",
            errors="ignore",
        )


        encoding_match = re.search(
            r"""encoding=["']([^"']+)["']""",
            prefix,
            flags=re.IGNORECASE,
        )


        charset = (
            encoding_match.group(1)
            if encoding_match
            else
            "ISO-8859-1"
        )


    try:

        return raw_content.decode(
            charset
        )


    except (
        UnicodeDecodeError,
        LookupError,
    ):

        return raw_content.decode(
            "ISO-8859-1",
            errors="replace",
        )


# ------------------------------------------------------------
# 8. ANONIM COOKIE-K
# ------------------------------------------------------------

def initialise_session() -> dict:
    """
    Lekéri a ?menu oldalt, és kinyeri a JavaScript
    által létrehozott anonim session-cookie-kat.

    Ezeket később továbbítjuk a cf oldalnak és
    a cache XML kérésnek.
    """

    print(
        "Anonim Hydstra session inicializálása..."
    )


    raw_content, content_type = download(
        MENU_URL
    )


    html_text = decode_content(
        raw_content,
        content_type,
    )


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


    cookies = {
        name: value
        for name, value
        in cookie_pattern.findall(
            html_text
        )
    }


    print()

    print(
        "  Session cookie-k:"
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
    HTTP Cookie fejlécet készít.
    """

    return "; ".join(
        f"{name}={value}"
        for name, value
        in cookies.items()
    )


# ------------------------------------------------------------
# 10. CF OLDAL INICIALIZÁLÁSA
# ------------------------------------------------------------

def initialise_custom_output(
    cookies: dict,
) -> None:
    """
    Meghívja Passo Rolle Custom Output oldalát.

    Ez azért fontos, mert a Hydstra CGI vélhetően
    ezen kérés során generálja/frissíti:

        /wgen/cache/anon/cfT0103.xml

    fájlt.
    """

    print()

    print(
        "Passo Rolle Custom Output inicializálása..."
    )


    print(
        f"  URL: {CF_PAGE_URL}"
    )


    headers = {
        "Cookie": (
            build_cookie_header(
                cookies
            )
        ),

        "Referer": MENU_URL,
    }


    raw_content, content_type = download(
        CF_PAGE_URL,
        headers=headers,
    )


    # Itt nem kell feldolgoznunk a HTML-t.
    #
    # A cél csak a szerveroldali cache inicializálása.
    print(
        "  Custom Output shell sikeresen lekérve."
    )


# ------------------------------------------------------------
# 11. XML / XSL LETÖLTÉSE
# ------------------------------------------------------------

def download_xml_and_xsl(
    cookies: dict,
) -> tuple[str, str]:
    """
    Letölti a tényleges Custom Output XML-t
    és annak XSL transzformációját.
    """

    cookie_header = (
        build_cookie_header(
            cookies
        )
    )


    headers = {
        "Cookie": cookie_header,

        "Referer": CF_PAGE_URL,
    }


    # --------------------------------------------------------
    # XML
    # --------------------------------------------------------

    print()

    print(
        "Custom Output XML letöltése..."
    )


    print(
        f"  URL: {CUSTOM_OUTPUT_XML_URL}"
    )


    xml_raw, xml_content_type = download(
        CUSTOM_OUTPUT_XML_URL,
        headers=headers,
    )


    RAW_XML_FILE.write_bytes(
        xml_raw
    )


    xml_text = decode_content(
        xml_raw,
        xml_content_type,
    )


    print(
        f"  Mentve: {RAW_XML_FILE}"
    )


    # --------------------------------------------------------
    # XSL
    # --------------------------------------------------------

    print()

    print(
        "Custom Output XSL letöltése..."
    )


    print(
        f"  URL: {CUSTOM_OUTPUT_XSL_URL}"
    )


    xsl_raw, xsl_content_type = download(
        CUSTOM_OUTPUT_XSL_URL,
        headers=headers,
    )


    RAW_XSL_FILE.write_bytes(
        xsl_raw
    )


    xsl_text = decode_content(
        xsl_raw,
        xsl_content_type,
    )


    print(
        f"  Mentve: {RAW_XSL_FILE}"
    )


    return (
        xml_text,
        xsl_text,
    )


# ------------------------------------------------------------
# 12. XML TAG NORMALIZÁLÁSA
# ------------------------------------------------------------

def local_tag(
    tag: str,
) -> str:
    """
    XML namespace eltávolítása egy tag nevéből.

    Példa:

        {namespace}variable

    ->

        variable
    """

    return tag.split(
        "}",
        1,
    )[-1]


# ------------------------------------------------------------
# 13. XML SZERKEZET VIZSGÁLATA
# ------------------------------------------------------------

def inspect_xml_structure(
    xml_text: str,
) -> ET.Element:
    """
    Beolvassa és összefoglalja a Hydstra XML
    teljes szerkezetét.
    """

    print()

    print(
        "============================================"
    )

    print(
        "HYDSTRA CUSTOM OUTPUT XML"
    )

    print(
        "============================================"
    )


    try:

        root = ET.fromstring(
            xml_text
        )


    except ET.ParseError as error:

        print()

        print(
            "A letöltött tartalom nem érvényes XML."
        )


        print()

        print(
            "Első 3000 karakter:"
        )


        print(
            xml_text[:3000]
        )


        raise


    print(
        f"Root tag: "
        f"{local_tag(root.tag)}"
    )


    # --------------------------------------------------------
    # TAG STATISZTIKA
    # --------------------------------------------------------

    tag_counter = Counter(
        local_tag(
            element.tag
        )
        for element in root.iter()
    )


    print()

    print(
        "XML tag-ek:"
    )


    for tag, count in tag_counter.most_common():

        print(
            f"  {tag}: {count}"
        )


    return root


# ------------------------------------------------------------
# 14. XML LEAF ELEMEK
# ------------------------------------------------------------

def inspect_xml_leaf_elements(
    root: ET.Element,
) -> None:
    """
    Kiírja az XML leaf elemeit.

    A leaf elemnek nincs további gyermekeleme, ezért
    ezekben gyakran közvetlen metadataértékek vannak.
    """

    print()

    print(
        "============================================"
    )

    print(
        "XML LEAF ÉRTÉKEK"
    )

    print(
        "============================================"
    )


    count = 0


    for element in root.iter():

        children = list(
            element
        )


        if children:

            continue


        text = (
            element.text.strip()
            if element.text
            else
            ""
        )


        if (
            not text
            and
            not element.attrib
        ):

            continue


        count += 1


        if count > MAX_LEAF_OUTPUT:

            break


        print()

        print(
            f"TAG: {local_tag(element.tag)}"
        )


        if element.attrib:

            print(
                f"  ATTR: {element.attrib}"
            )


        if text:

            print(
                f"  TEXT: {text}"
            )


    print()

    print(
        f"Megjelenített leaf elemek: "
        f"{min(count, MAX_LEAF_OUTPUT)}"
    )


    if count > MAX_LEAF_OUTPUT:

        print(
            "  (további elemek elrejtve)"
        )


# ------------------------------------------------------------
# 15. KULCSSZÓ KERESÉS XML-BEN
# ------------------------------------------------------------

def inspect_xml_keywords(
    root: ET.Element,
) -> None:
    """
    Célzottan keresi a meteorológiai és output
    konfiguráció szempontjából érdekes XML-elemeket.
    """

    print()

    print(
        "============================================"
    )

    print(
        "RELEVÁNS XML ELEMEK"
    )

    print(
        "============================================"
    )


    matches = []


    for element in root.iter():

        tag = local_tag(
            element.tag
        )


        text = (
            element.text.strip()
            if element.text
            else
            ""
        )


        combined = (
            tag
            +
            " "
            +
            text
            +
            " "
            +
            " ".join(
                f"{key}={value}"
                for key, value
                in element.attrib.items()
            )
        ).lower()


        if any(
            keyword
            in combined
            for keyword in KEYWORDS
        ):

            entry = {
                "tag": tag,
                "attributes": dict(
                    element.attrib
                ),
                "text": text,
            }


            if entry not in matches:

                matches.append(
                    entry
                )


    print(
        f"Találatok: "
        f"{len(matches)}"
    )


    for index, entry in enumerate(
        matches[:300],
        start=1,
    ):

        print()

        print(
            f"#{index}"
        )


        print(
            f"  tag: "
            f"{entry['tag']}"
        )


        if entry[
            "attributes"
        ]:

            print(
                f"  attributes: "
                f"{entry['attributes']}"
            )


        if entry[
            "text"
        ]:

            print(
                f"  text: "
                f"{entry['text']}"
            )


# ------------------------------------------------------------
# 16. XSL VIZSGÁLATA
# ------------------------------------------------------------

def inspect_xsl(
    xsl_text: str,
) -> None:
    """
    A webhydcf.xsl fájl fontos részeit vizsgálja.

    Elsősorban arra vagyunk kíváncsiak,
    hogyan generálja:

    - sel_* checkboxokat;
    - name_* mezőket;
    - period selectet;
    - output selectet;
    - interval selectet.
    """

    print()

    print(
        "============================================"
    )

    print(
        "WEBHYDCF.XSL VIZSGÁLAT"
    )

    print(
        "============================================"
    )


    print(
        f"Karakterek: "
        f"{len(xsl_text):,}"
    )


    xsl_lower = (
        xsl_text.lower()
    )


    search_terms = (
        "sel_",
        "name_",
        "period",
        "output",
        "interval",
        "cdate1",
        "cdate2",
        "checkbox",
        "select",
        "option",
    )


    for term in search_terms:

        position = 0

        match_number = 0


        while (
            match_number < 10
        ):

            found = xsl_lower.find(
                term.lower(),
                position,
            )


            if found == -1:

                break


            match_number += 1


            start = max(
                0,
                found - 700,
            )


            end = min(
                len(xsl_text),
                found
                +
                len(term)
                +
                1000,
            )


            context = (
                xsl_text[
                    start:end
                ]
            )


            context = re.sub(
                r"\s+",
                " ",
                context,
            )


            print()

            print(
                f"KULCSSZÓ: {term} "
                f"#{match_number}"
            )


            print(
                context
            )


            position = (
                found
                +
                len(term)
            )


# ------------------------------------------------------------
# 17. FŐPROGRAM
# ------------------------------------------------------------

def main() -> None:
    """
    Lefuttatja a Passo Rolle Custom Output
    XML/XSL diagnosztikát.
    """

    print()

    print(
        "============================================"
    )

    print(
        "METEOTRENTINO CUSTOM OUTPUT XML/XSL VIZSGÁLAT"
    )

    print(
        "============================================"
    )


    RAW_OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    # --------------------------------------------------------
    # SESSION
    # --------------------------------------------------------

    cookies = (
        initialise_session()
    )


    # --------------------------------------------------------
    # CF CACHE GENERÁLÁSA
    # --------------------------------------------------------

    initialise_custom_output(
        cookies
    )


    # --------------------------------------------------------
    # XML + XSL
    # --------------------------------------------------------

    (
        xml_text,
        xsl_text,
    ) = download_xml_and_xsl(
        cookies
    )


    # --------------------------------------------------------
    # XML
    # --------------------------------------------------------

    root = inspect_xml_structure(
        xml_text
    )


    inspect_xml_leaf_elements(
        root
    )


    inspect_xml_keywords(
        root
    )


    # --------------------------------------------------------
    # XSL
    # --------------------------------------------------------

    inspect_xsl(
        xsl_text
    )


    print()

    print(
        "============================================"
    )

    print(
        "XML/XSL DIAGNOSZTIKA KÉSZ ✅"
    )

    print(
        "============================================"
    )


    print()

    print(
        "Raw fájlok:"
    )


    print(
        f"  {RAW_XML_FILE}"
    )


    print(
        f"  {RAW_XSL_FILE}"
    )


# ------------------------------------------------------------
# 18. SCRIPT INDÍTÁSA
# ------------------------------------------------------------

if __name__ == "__main__":
    main()