"""
MeteoTrentino Passo Rolle valódi hőmérséklet-idősor teszt
=========================================================

Mit csinál ez a script?
-----------------------
A MeteoTrentino historikus Hydstra rendszeréből tényleges
meteorológiai mérési adatot kér le a Passo Rolle (T0103)
állomáshoz.

Tesztlekérdezés:

    állomás:
        T0103 / Passo Rolle

    változó:
        Temperatura aria

    Hydstra változókód:
        400.00_400.00

    időszak:
        2025-01-01 – 2025-01-07

    output:
        Download

    interval:
        Tutte le misure / Point

A korábbi futás már bizonyította, hogy a Hydstra:

    1. elfogadja a lekérdezést;
    2. elkészíti a T0103.csv fájlt;
    3. ZIP-be csomagolja;
    4. JavaScriptben visszaadja a letöltési URL-t.

Például:

    location.href='http://storico.meteotrentino.it/
        wgen/users/.../T0103_20261024.zip?...'

Mi volt az előző script hibája?
-------------------------------
Az előző verzió csak hagyományos HTML linkeket keresett:

    <a href="...">

A Hydstra azonban nem ilyen linket készít.

Ehelyett JavaScriptet generál:

    onclick="location.href='...zip...'"

Ezért az URL technikailag ott volt a response-ban,
de a HTML LinkParser nem találta meg.

Ez a verzió:
-------------
1. anonim Hydstra sessiont inicializál;
2. megnyitja Passo Rolle Custom Output oldalát;
3. elküldi a tényleges hőmérséklet-adatlekérést;
4. megkeresi a ZIP URL-t:
   - HTML href attribútumokban;
   - JavaScript location.href kifejezésekben;
   - bármilyen közvetlen .zip URL-ben;
5. letölti a generált ZIP fájlt;
6. ellenőrzi, hogy valódi ZIP-e;
7. kilistázza a ZIP tartalmát;
8. biztonságosan kibontja a T0103.csv fájlt;
9. felismeri annak szövegkódolását;
10. megmutatja a CSV első sorait;
11. megpróbálja felismerni a delimiter karaktert.

Miért csak 7 nap?
-----------------
Mielőtt 2010–2025 teljes állomási idősorokat töltenénk le,
meg kell értenünk a MeteoTrentino CSV tényleges szerkezetét:

- timestamp formátum;
- mérési gyakoriság;
- érték mező;
- quality flag;
- hiányzó értékek;
- delimiter;
- header struktúra;
- esetleges metadata sorok.

Csak ezután készítjük el a végleges downloader pipeline-t.

Fontos
------
A script kizárólag publikus meteorológiai adatot olvas.

Nem módosít szerveroldali adatokat.
"""

from html.parser import HTMLParser
from pathlib import Path

import csv
import io
import re
import urllib.parse
import urllib.request
import zipfile


# ------------------------------------------------------------
# 1. METEOTRENTINO ALAP URL-EK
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
# 2. ÁLLOMÁS
# ------------------------------------------------------------

STATION_ID = "T0103"

STATION_NAME = "Passo Rolle"


CATEGORY = "rs"

GROUP_LEVEL = 1


# ------------------------------------------------------------
# 3. TESZTVÁLTOZÓ
# ------------------------------------------------------------

# Passo Rolle normál automata léghőmérséklet-sorának
# Hydstra változókódja.
TEMPERATURE_VARIABLE_ID = (
    "400.00_400.00"
)


# Az XSL által generált hidden name mező értékét
# reprodukáljuk.
TEMPERATURE_VARIABLE_NAME = (
    "Temperatura aria (gradi Celsius)"
)


# ------------------------------------------------------------
# 4. TESZTIDŐSZAK
# ------------------------------------------------------------

START_DATE = "01/01/2025"

END_DATE = "07/01/2025"


# ------------------------------------------------------------
# 5. CUSTOM OUTPUT PARAMÉTEREK
# ------------------------------------------------------------

# Egyedi dátumtartomány.
PERIOD_VALUE = (
    "Altro,1,1,custom,1"
)


# Fájlként letölthető output.
OUTPUT_VALUE = (
    "Download,download"
)


# Első tesztként minden eredeti mérési pontot kérünk.
INTERVAL_VALUE = (
    "Tutte le misure,Point,1"
)


# ------------------------------------------------------------
# 6. OUTPUT KÖNYVTÁR
# ------------------------------------------------------------

RAW_OUTPUT_DIR = Path(
    "data/raw/stations/meteotrentino/"
    "historical_timeseries_test"
)


RAW_RESPONSE_FILE = (
    RAW_OUTPUT_DIR
    /
    f"{STATION_ID}_temperature_"
    f"2025-01-01_2025-01-07_response.bin"
)


RAW_HTML_FILE = (
    RAW_OUTPUT_DIR
    /
    f"{STATION_ID}_temperature_"
    f"2025-01-01_2025-01-07_response.html"
)


ZIP_OUTPUT_FILE = (
    RAW_OUTPUT_DIR
    /
    f"{STATION_ID}_temperature_"
    f"2025-01-01_2025-01-07.zip"
)


EXTRACTED_OUTPUT_DIR = (
    RAW_OUTPUT_DIR
    /
    f"{STATION_ID}_temperature_"
    f"2025-01-01_2025-01-07_extracted"
)


# ------------------------------------------------------------
# 7. HTML HREF PARSER
# ------------------------------------------------------------

class LinkParser(HTMLParser):
    """
    Hagyományos HTML <a href="..."> linkeket gyűjt.

    A MeteoTrentino ZIP URL-jét várhatóan nem ez fogja
    megtalálni, mert a Hydstra JavaScriptből állítja be.

    Ettől függetlenül megtartjuk fallbackként.
    """

    def __init__(self):

        super().__init__()

        self.links = []


    def handle_starttag(
        self,
        tag,
        attrs,
    ):
        """
        <a href> elemek kigyűjtése.
        """

        if tag.lower() != "a":

            return


        attributes = dict(
            attrs
        )


        href = attributes.get(
            "href"
        )


        if href:

            self.links.append(
                href
            )


# ------------------------------------------------------------
# 8. HTTP LETÖLTÉS
# ------------------------------------------------------------

def download(
    url: str,
    headers: dict | None = None,
) -> tuple[
    str,
    int,
    dict,
    bytes,
]:
    """
    HTTP GET kérést küld.

    Visszaadja:

        final_url
        HTTP status
        response headers
        raw response body
    """

    request_headers = {
        "User-Agent": (
            "Mozilla/5.0 "
            "(X11; Linux x86_64) "
            "AppleWebKit/537.36 "
            "Chrome/154.0 Safari/537.36"
        ),

        "Accept": (
            "text/html,"
            "text/plain,"
            "text/csv,"
            "application/zip,"
            "application/octet-stream,"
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
        method="GET",
    )


    with urllib.request.urlopen(
        request,
        timeout=120,
    ) as response:

        raw_content = (
            response.read()
        )


        return (
            response.geturl(),
            response.status,
            dict(
                response.headers.items()
            ),
            raw_content,
        )


# ------------------------------------------------------------
# 9. SZÖVEGES RESPONSE DEKÓDOLÁSA
# ------------------------------------------------------------

def decode_text(
    raw_content: bytes,
    content_type: str = "",
) -> str:
    """
    HTTP body dekódolása.

    Elsőként a Content-Type charset értékét használjuk.

    A régi MeteoTrentino Hydstra rendszer gyakran
    ISO-8859-1 kódolású.
    """

    charset_match = re.search(
        r"charset=([A-Za-z0-9_-]+)",
        content_type,
        flags=re.IGNORECASE,
    )


    if charset_match:

        candidate_encodings = [
            charset_match.group(1),
            "utf-8",
            "ISO-8859-1",
            "cp1252",
        ]

    else:

        candidate_encodings = [
            "utf-8",
            "ISO-8859-1",
            "cp1252",
        ]


    for encoding in candidate_encodings:

        try:

            return raw_content.decode(
                encoding
            )


        except (
            UnicodeDecodeError,
            LookupError,
        ):

            continue


    # Utolsó fallbackként biztosan előállítunk
    # valamilyen olvasható szöveget.
    return raw_content.decode(
        "ISO-8859-1",
        errors="replace",
    )


# ------------------------------------------------------------
# 10. ANONIM SESSION
# ------------------------------------------------------------

def initialise_session() -> dict:
    """
    Inicializálja a MeteoTrentino anonim Hydstra sessiont.

    A ?menu oldal JavaScriptben hozza létre a session
    cookie-kat.

    urllib JavaScriptet nem futtat, ezért a szükséges
    értékeket közvetlenül a HTML-ből olvassuk ki.
    """

    print(
        "Anonim Hydstra session inicializálása..."
    )


    (
        final_url,
        status,
        response_headers,
        raw_content,
    ) = download(
        MENU_URL
    )


    content_type = (
        response_headers.get(
            "Content-Type",
            "",
        )
    )


    html_text = decode_text(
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


    print(
        f"  HTTP: {status}"
    )


    print(
        f"  URL: {final_url}"
    )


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
# 11. COOKIE HEADER
# ------------------------------------------------------------

def build_cookie_header(
    cookies: dict,
) -> str:
    """
    Cookie dictionaryből HTTP Cookie fejlécet készít.
    """

    return "; ".join(
        f"{name}={value}"
        for name, value
        in cookies.items()
    )


# ------------------------------------------------------------
# 12. CUSTOM OUTPUT TAB INICIALIZÁLÁSA
# ------------------------------------------------------------

def initialise_custom_output(
    cookies: dict,
) -> str:
    """
    Megnyitja Passo Rolle Custom Output oldalát.

    Ez reprodukálja azt a lépést, amelyet a böngésző
    is végrehajt az adatlekérés előtt.
    """

    query = urllib.parse.urlencode(
        {
            "cf": STATION_ID,
            "cat": CATEGORY,
            "lvl": GROUP_LEVEL,
        }
    )


    url = (
        f"{WEBHYD_URL}?"
        f"{query}"
    )


    print()

    print(
        "Custom Output oldal inicializálása..."
    )


    print(
        f"  URL: {url}"
    )


    (
        final_url,
        status,
        response_headers,
        raw_content,
    ) = download(
        url,
        headers={
            "Cookie": (
                build_cookie_header(
                    cookies
                )
            ),

            "Referer": MENU_URL,
        },
    )


    print(
        f"  HTTP: {status}"
    )


    print(
        f"  Response: "
        f"{len(raw_content):,} byte"
    )


    return final_url


# ------------------------------------------------------------
# 13. TIMESERIES URL
# ------------------------------------------------------------

def build_timeseries_url() -> str:
    """
    Elkészíti a tényleges Hydstra co=... lekérdezést.

    A paraméterek a MeteoTrentino saját webhyd.js
    co() függvényéből származnak.
    """

    parameters = {
        "co": STATION_ID,

        "v": (
            TEMPERATURE_VARIABLE_ID
        ),

        "vn": (
            TEMPERATURE_VARIABLE_NAME
        ),

        "p": (
            PERIOD_VALUE
        ),

        "o": (
            OUTPUT_VALUE
        ),

        "i": (
            INTERVAL_VALUE
        ),

        "cat": (
            CATEGORY
        ),

        "d1": (
            START_DATE
        ),

        "d2": (
            END_DATE
        ),
    }


    return (
        f"{WEBHYD_URL}?"
        +
        urllib.parse.urlencode(
            parameters
        )
    )


# ------------------------------------------------------------
# 14. ZIP URL KERESÉSE
# ------------------------------------------------------------

def extract_zip_urls(
    html_text: str,
    base_url: str,
) -> list[str]:
    """
    Megkeresi a generált Hydstra ZIP letöltési URL-t.

    A MeteoTrentino nem feltétlenül <a href> elemet használ.

    A jelenlegi rendszer például ilyen JavaScriptet generál:

        location.href='http://.../T0103_20261024.zip?...'

    Ezért háromféleképpen keresünk:

    1. hagyományos <a href>;
    2. location.href JavaScript;
    3. bármilyen HTTP URL, amely .zip fájlra mutat.
    """

    urls = []


    # --------------------------------------------------------
    # 14.1. HAGYOMÁNYOS HTML LINKEK
    # --------------------------------------------------------

    parser = LinkParser()


    parser.feed(
        html_text
    )


    for href in parser.links:

        if ".zip" not in href.lower():

            continue


        absolute_url = urllib.parse.urljoin(
            base_url,
            href,
        )


        if absolute_url not in urls:

            urls.append(
                absolute_url
            )


    # --------------------------------------------------------
    # 14.2. JAVASCRIPT location.href
    # --------------------------------------------------------

    location_pattern = re.compile(
        r"""location\.href\s*=\s*
            ['"]([^'"]+\.zip(?:\?[^'"]*)?)
            ['"]
        """,
        flags=(
            re.IGNORECASE
            |
            re.VERBOSE
        ),
    )


    for match in location_pattern.findall(
        html_text
    ):

        absolute_url = urllib.parse.urljoin(
            base_url,
            match,
        )


        if absolute_url not in urls:

            urls.append(
                absolute_url
            )


    # --------------------------------------------------------
    # 14.3. ÁLTALÁNOS ZIP URL KERESÉS
    # --------------------------------------------------------

    # Ez azért kell fallbackként, mert a ZIP URL
    # akár egy hosszabb JavaScript string része is lehet.
    generic_zip_pattern = re.compile(
        r"""https?://
            [^'"<>\s\\]+?
            \.zip
            (?:\?[^'"<>\s\\]*)?
        """,
        flags=(
            re.IGNORECASE
            |
            re.VERBOSE
        ),
    )


    for match in generic_zip_pattern.findall(
        html_text
    ):

        if match not in urls:

            urls.append(
                match
            )


    return urls


# ------------------------------------------------------------
# 15. ZIP LETÖLTÉSE
# ------------------------------------------------------------

def download_zip_file(
    zip_url: str,
    cookies: dict,
    referer_url: str,
) -> bytes:
    """
    Letölti a Hydstra által generált ZIP fájlt.

    Ugyanazokat az anonim session-cookie-kat használjuk,
    amelyekkel az export létrejött.
    """

    print()

    print(
        "============================================"
    )

    print(
        "GENERÁLT ZIP LETÖLTÉSE"
    )

    print(
        "============================================"
    )


    print(
        f"URL:"
    )


    print(
        f"  {zip_url}"
    )


    (
        final_url,
        status,
        response_headers,
        raw_content,
    ) = download(
        zip_url,
        headers={
            "Cookie": (
                build_cookie_header(
                    cookies
                )
            ),

            "Referer": (
                referer_url
            ),
        },
    )


    content_type = (
        response_headers.get(
            "Content-Type",
            "",
        )
    )


    print()

    print(
        f"HTTP: "
        f"{status}"
    )


    print(
        f"Final URL: "
        f"{final_url}"
    )


    print(
        f"Content-Type: "
        f"{content_type}"
    )


    print(
        f"Méret: "
        f"{len(raw_content):,} byte"
    )


    # --------------------------------------------------------
    # ZIP SIGNATURE ELLENŐRZÉS
    # --------------------------------------------------------

    if not raw_content.startswith(
        b"PK"
    ):

        print()

        print(
            "FIGYELEM:"
        )


        print(
            "A letöltött fájl nem ZIP magic byte-tal kezdődik."
        )


        print(
            "Első 1000 byte szövegként:"
        )


        print(
            decode_text(
                raw_content,
                content_type,
            )[:1000]
        )


        raise ValueError(
            "A Hydstra letöltési URL "
            "nem valódi ZIP fájlt adott vissza."
        )


    ZIP_OUTPUT_FILE.write_bytes(
        raw_content
    )


    print(
        f"ZIP mentve:"
    )


    print(
        f"  {ZIP_OUTPUT_FILE}"
    )


    return raw_content


# ------------------------------------------------------------
# 16. ZIP BIZTONSÁGOS KIBONTÁSA
# ------------------------------------------------------------

def safe_extract_zip(
    zip_bytes: bytes,
) -> list[Path]:
    """
    Kibontja a ZIP tartalmát.

    Biztonsági okból nem használunk vak extractall()-t.

    Ellenőrizzük, hogy egy ZIP-bejegyzés sem próbáljon
    az output könyvtáron kívülre írni.
    """

    EXTRACTED_OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    extracted_files = []


    with zipfile.ZipFile(
        io.BytesIO(
            zip_bytes
        )
    ) as archive:

        print()

        print(
            "============================================"
        )

        print(
            "ZIP TARTALMA"
        )

        print(
            "============================================"
        )


        members = (
            archive.infolist()
        )


        print(
            f"Fájlok száma: "
            f"{len(members)}"
        )


        for member in members:

            print()

            print(
                f"  {member.filename}"
            )


            print(
                f"    tömörített: "
                f"{member.compress_size:,} byte"
            )


            print(
                f"    eredeti: "
                f"{member.file_size:,} byte"
            )


            # ------------------------------------------------
            # PATH TRAVERSAL VÉDELEM
            # ------------------------------------------------

            member_path = Path(
                member.filename
            )


            if (
                member_path.is_absolute()
                or
                ".."
                in member_path.parts
            ):

                raise ValueError(
                    "Biztonságtalan ZIP fájlútvonal: "
                    f"{member.filename}"
                )


            destination = (
                EXTRACTED_OUTPUT_DIR
                /
                member_path
            )


            destination.parent.mkdir(
                parents=True,
                exist_ok=True,
            )


            file_content = archive.read(
                member
            )


            destination.write_bytes(
                file_content
            )


            extracted_files.append(
                destination
            )


    print()

    print(
        f"Kibontási könyvtár:"
    )


    print(
        f"  {EXTRACTED_OUTPUT_DIR}"
    )


    return extracted_files


# ------------------------------------------------------------
# 17. CSV ENCODING FELISMERÉS
# ------------------------------------------------------------

def decode_csv(
    raw_content: bytes,
) -> tuple[
    str,
    str,
]:
    """
    Megpróbálja felismerni a CSV szövegkódolását.

    Visszaadja:

        decoded text
        encoding name
    """

    candidate_encodings = [
        "utf-8-sig",
        "utf-8",
        "ISO-8859-1",
        "cp1252",
    ]


    for encoding in candidate_encodings:

        try:

            text = raw_content.decode(
                encoding
            )


            return (
                text,
                encoding,
            )


        except UnicodeDecodeError:

            continue


    return (
        raw_content.decode(
            "ISO-8859-1",
            errors="replace",
        ),
        "ISO-8859-1 (errors=replace)",
    )


# ------------------------------------------------------------
# 18. CSV DELIMITER FELISMERÉS
# ------------------------------------------------------------

def detect_delimiter(
    csv_text: str,
) -> str | None:
    """
    Megpróbálja automatikusan felismerni a CSV delimitert.

    Gyakori lehetőségek:

        ,
        ;
        TAB
        |
    """

    sample = (
        csv_text[:10000]
    )


    try:

        dialect = csv.Sniffer().sniff(
            sample,
            delimiters=[
                ",",
                ";",
                "\t",
                "|",
            ],
        )


        return dialect.delimiter


    except csv.Error:

        return None


# ------------------------------------------------------------
# 19. CSV VIZSGÁLATA
# ------------------------------------------------------------

def inspect_csv_file(
    csv_file: Path,
) -> None:
    """
    Megvizsgálja a Hydstra által generált T0103.csv-t.

    Ez az egyik legfontosabb lépés:
    ebből fogjuk megismerni a valódi adatformátumot,
    amelyre később a végleges MeteoTrentino ingest
    pipeline-t építjük.
    """

    raw_content = (
        csv_file.read_bytes()
    )


    (
        csv_text,
        encoding,
    ) = decode_csv(
        raw_content
    )


    delimiter = detect_delimiter(
        csv_text
    )


    print()

    print(
        "============================================"
    )

    print(
        "CSV VIZSGÁLAT"
    )

    print(
        "============================================"
    )


    print(
        f"Fájl:"
    )


    print(
        f"  {csv_file}"
    )


    print(
        f"Méret:"
    )


    print(
        f"  {len(raw_content):,} byte"
    )


    print(
        f"Encoding:"
    )


    print(
        f"  {encoding}"
    )


    print(
        f"Felismert delimiter:"
    )


    if delimiter == "\t":

        print(
            "  TAB"
        )

    else:

        print(
            f"  {delimiter!r}"
        )


    # --------------------------------------------------------
    # ELSŐ 40 SOR
    # --------------------------------------------------------

    lines = (
        csv_text.splitlines()
    )


    print()

    print(
        f"Összes szövegsor: "
        f"{len(lines):,}"
    )


    print()

    print(
        "ELSŐ 40 SOR:"
    )


    print(
        "--------------------------------------------"
    )


    for line_number, line in enumerate(
        lines[:40],
        start=1,
    ):

        print(
            f"{line_number:>3}: {line}"
        )


    # --------------------------------------------------------
    # UTOLSÓ 10 SOR
    # --------------------------------------------------------

    print()

    print(
        "UTOLSÓ 10 SOR:"
    )


    print(
        "--------------------------------------------"
    )


    start_line_number = max(
        1,
        len(lines) - 9,
    )


    for line_number, line in enumerate(
        lines[-10:],
        start=start_line_number,
    ):

        print(
            f"{line_number:>3}: {line}"
        )


# ------------------------------------------------------------
# 20. KIBONTOTT FÁJLOK VIZSGÁLATA
# ------------------------------------------------------------

def inspect_extracted_files(
    extracted_files: list[Path],
) -> None:
    """
    Megkeresi a ZIP-ből kibontott CSV fájlokat,
    és elindítja a strukturális vizsgálatukat.
    """

    csv_files = [
        path
        for path in extracted_files
        if path.suffix.lower()
        == ".csv"
    ]


    print()

    print(
        f"Kibontott CSV fájlok: "
        f"{len(csv_files)}"
    )


    if not csv_files:

        print(
            "Nem található CSV a ZIP-ben."
        )


        return


    for csv_file in csv_files:

        inspect_csv_file(
            csv_file
        )


# ------------------------------------------------------------
# 21. TÉNYLEGES TIMESERIES KÉRÉS
# ------------------------------------------------------------

def request_temperature_timeseries(
    cookies: dict,
    cf_url: str,
) -> None:
    """
    Lekéri Passo Rolle 7 napnyi natív
    hőmérsékletmérését, majd letölti a szerver által
    generált ZIP fájlt.
    """

    timeseries_url = (
        build_timeseries_url()
    )


    print()

    print(
        "============================================"
    )

    print(
        "TÉNYLEGES HŐMÉRSÉKLET-ADATLEKÉRÉS"
    )

    print(
        "============================================"
    )


    print(
        f"Állomás: "
        f"{STATION_ID} / {STATION_NAME}"
    )


    print(
        f"Változó: "
        f"{TEMPERATURE_VARIABLE_ID}"
    )


    print(
        f"Időszak: "
        f"{START_DATE} – {END_DATE}"
    )


    print(
        f"Interval: "
        f"{INTERVAL_VALUE}"
    )


    print()

    print(
        "URL:"
    )


    print(
        f"  {timeseries_url}"
    )


    (
        final_url,
        status,
        response_headers,
        raw_content,
    ) = download(
        timeseries_url,
        headers={
            "Cookie": (
                build_cookie_header(
                    cookies
                )
            ),

            "Referer": (
                cf_url
            ),
        },
    )


    RAW_RESPONSE_FILE.write_bytes(
        raw_content
    )


    content_type = (
        response_headers.get(
            "Content-Type",
            "",
        )
    )


    print()

    print(
        "SERVER RESPONSE:"
    )


    print(
        f"  HTTP: "
        f"{status}"
    )


    print(
        f"  Content-Type: "
        f"{content_type}"
    )


    print(
        f"  Méret: "
        f"{len(raw_content):,} byte"
    )


    print(
        f"  Raw mentve: "
        f"{RAW_RESPONSE_FILE}"
    )


    # A co=Download válasz jelenlegi Hydstra
    # implementációban HTML.
    html_text = decode_text(
        raw_content,
        content_type,
    )


    RAW_HTML_FILE.write_text(
        html_text,
        encoding="utf-8",
    )


    print(
        f"  HTML mentve: "
        f"{RAW_HTML_FILE}"
    )


    # --------------------------------------------------------
    # ZIP URL KINYERÉSE
    # --------------------------------------------------------

    zip_urls = extract_zip_urls(
        html_text,
        final_url,
    )


    print()

    print(
        "============================================"
    )

    print(
        "ZIP URL KERESÉS"
    )

    print(
        "============================================"
    )


    print(
        f"Talált ZIP URL-ek: "
        f"{len(zip_urls)}"
    )


    for index, zip_url in enumerate(
        zip_urls,
        start=1,
    ):

        print(
            f"  {index}. {zip_url}"
        )


    if not zip_urls:

        print()

        print(
            "Nem sikerült ZIP URL-t felismerni."
        )


        print()

        print(
            "HTML response:"
        )


        print(
            html_text[:5000]
        )


        raise ValueError(
            "A Hydstra generálta az output oldalt, "
            "de a ZIP URL nem volt felismerhető."
        )


    # --------------------------------------------------------
    # ELSŐ ZIP LETÖLTÉSE
    # --------------------------------------------------------

    zip_bytes = download_zip_file(
        zip_urls[0],
        cookies,
        final_url,
    )


    # --------------------------------------------------------
    # ZIP KIBONTÁSA
    # --------------------------------------------------------

    extracted_files = safe_extract_zip(
        zip_bytes
    )


    # --------------------------------------------------------
    # CSV ELEMZÉSE
    # --------------------------------------------------------

    inspect_extracted_files(
        extracted_files
    )


# ------------------------------------------------------------
# 22. FŐPROGRAM
# ------------------------------------------------------------

def main() -> None:
    """
    Lefuttatja az első teljes MeteoTrentino
    historikus mérési adatlekérést:

        request
            ↓
        ZIP URL
            ↓
        ZIP download
            ↓
        CSV extraction
            ↓
        CSV inspection
    """

    print()

    print(
        "============================================"
    )

    print(
        "METEOTRENTINO TIMESERIES TESZT"
    )

    print(
        "============================================"
    )


    RAW_OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    # --------------------------------------------------------
    # 22.1. SESSION
    # --------------------------------------------------------

    cookies = initialise_session()


    # --------------------------------------------------------
    # 22.2. CUSTOM OUTPUT TAB
    # --------------------------------------------------------

    cf_url = initialise_custom_output(
        cookies
    )


    # --------------------------------------------------------
    # 22.3. VALÓDI MÉRÉSI ADAT + ZIP + CSV
    # --------------------------------------------------------

    request_temperature_timeseries(
        cookies,
        cf_url,
    )


    print()

    print(
        "============================================"
    )

    print(
        "TIMESERIES TESZT SIKERESEN BEFEJEZVE ✅"
    )

    print(
        "============================================"
    )


# ------------------------------------------------------------
# 23. SCRIPT INDÍTÁSA
# ------------------------------------------------------------

if __name__ == "__main__":
    main()