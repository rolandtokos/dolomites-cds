"""
MeteoTrentino napi (Day) output teszt
=====================================

Mit csinál ez a script?
-----------------------
A MeteoTrentino historikus Hydstra rendszer napi aggregált
outputját vizsgálja Passo Rolle (T0103) állomás esetén.

Két meteorológiai változót tesztelünk külön:

1. léghőmérséklet
   Hydstra változókód:
       400.00_400.00

2. csapadék
   Hydstra változókód:
       10.00_10.00

Mindkét esetben:

    időszak:
        2025-01-01 – 2025-01-07 teljes napok

    Hydstra lekérdezés:
        d1 = 01/01/2025
        d2 = 08/01/2025

    interval:
        Giornaliera,Day,1

    output:
        Download,download

Miért d2 = 08/01/2025?
----------------------
A korábbi Point teszt empirikusan bizonyította, hogy a
Hydstra d2 paramétere felső időhatárként működik.

A következő kérés:

    d1 = 01/01/2025
    d2 = 07/01/2025

ezt adta:

    2025-01-01 00:00
        ...
    2025-01-07 00:00

Vagyis január 7. teljes napja nem szerepelt.

Ezért hét TELJES naphoz:

    d1 = 01/01/2025
    d2 = 08/01/2025

értékeket használunk.

Miért fontos a napi output?
---------------------------
A végső station-validationhez napi adatokra van szükség.

Ha a MeteoTrentino saját Hydstra aggregációja megfelelően
adja:

- hőmérséklet napi átlagát;
- csapadék napi összegét;
- quality flaget;

akkor a station coverage-vizsgálathoz és a későbbi
2010–2025 feldolgozáshoz nem szükséges minden állomás
teljes 15 perces nyers idősorát letölteni.

Ez nagyságrendekkel kisebb és egyszerűbb adatfolyamot ad.

Fontos tudományos kérdés
------------------------
Nem feltételezzük előre, hogy:

    400.00 + Day = napi átlag

vagy hogy:

    10.00 + Day = napi csapadékösszeg.

A Hydstra által generált CSV fejlécéből és adataiból
ellenőrizzük ezt.

A script ezért szándékosan kiírja:

- a teljes CSV fejlécet;
- az első adatokat;
- a quality kódokat;
- a timestampet;
- a sorok számát.

A csapadéknál különösen fontos, hogy a 10.00 változó a
telemetriai "Pioggia" sor, nem pedig a külön Annale
Idrologico 10.50 változó.

A script kizárólag publikus adatot olvas.
"""

from pathlib import Path

import csv
import io
import re
import urllib.parse
import urllib.request
import zipfile


# ------------------------------------------------------------
# 1. METEOTRENTINO URL-EK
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
# 3. TESZTELENDŐ VÁLTOZÓK
# ------------------------------------------------------------

# A Hydstra cfT0103.xml alapján:
#
# 400.00_400.00
#     Temperatura aria
#     gradi Celsius
#
# 10.00_10.00
#     Pioggia
#     millimetri
#
# Fontos:
# a 10.50_10.50 külön Annale Idrologico sor,
# ezért azt most NEM használjuk.
VARIABLES = [
    {
        "key": "temperature",
        "variable_id": "400.00_400.00",
        "variable_name": (
            "Temperatura aria (gradi Celsius)"
        ),
    },
    {
        "key": "precipitation",
        "variable_id": "10.00_10.00",
        "variable_name": (
            "Pioggia (millimetri)"
        ),
    },
]


# ------------------------------------------------------------
# 4. TESZTIDŐSZAK
# ------------------------------------------------------------

# Hét teljes nap:
#
# 2025-01-01
# ...
# 2025-01-07
#
# A d2 felső határként működik, ezért január 8-at kérünk.
START_DATE = "01/01/2025"

END_DATE = "08/01/2025"


# ------------------------------------------------------------
# 5. HYDSTRA OUTPUT PARAMÉTEREK
# ------------------------------------------------------------

# Egyedi dátumtartomány.
PERIOD_VALUE = (
    "Altro,1,1,custom,1"
)


# Fájlként generált output.
OUTPUT_VALUE = (
    "Download,download"
)


# Most nem a 15 perces Point adatokat kérjük,
# hanem a Hydstra napi aggregációját.
INTERVAL_VALUE = (
    "Giornaliera,Day,1"
)


# ------------------------------------------------------------
# 6. OUTPUT KÖNYVTÁR
# ------------------------------------------------------------

OUTPUT_DIR = Path(
    "data/raw/stations/meteotrentino/"
    "daily_output_test"
)


# ------------------------------------------------------------
# 7. HTTP KÉRÉS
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
    HTTP GET kérést hajt végre.

    Visszatérés:
        final_url
        status
        response_headers
        raw_content
    """

    request_headers = {
        "User-Agent": (
            "Mozilla/5.0 "
            "(X11; Linux x86_64) "
            "AppleWebKit/537.36 "
            "Chrome/154.0 Safari/537.36"
        ),
        "Accept": "*/*",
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

        return (
            response.geturl(),
            response.status,
            dict(
                response.headers.items()
            ),
            response.read(),
        )


# ------------------------------------------------------------
# 8. SZÖVEG DEKÓDOLÁSA
# ------------------------------------------------------------

def decode_text(
    raw_content: bytes,
    content_type: str = "",
) -> str:
    """
    Szöveges Hydstra response dekódolása.

    A MeteoTrentino historikus rendszerében az
    ISO-8859-1 gyakori, ezért fallbackként azt használjuk.
    """

    charset_match = re.search(
        r"charset=([A-Za-z0-9_-]+)",
        content_type,
        flags=re.IGNORECASE,
    )


    encodings = []


    if charset_match:

        encodings.append(
            charset_match.group(1)
        )


    encodings.extend(
        [
            "utf-8",
            "ISO-8859-1",
            "cp1252",
        ]
    )


    for encoding in encodings:

        try:

            return raw_content.decode(
                encoding
            )


        except (
            UnicodeDecodeError,
            LookupError,
        ):

            continue


    return raw_content.decode(
        "ISO-8859-1",
        errors="replace",
    )


# ------------------------------------------------------------
# 9. SESSION INICIALIZÁLÁSA
# ------------------------------------------------------------

def initialise_session() -> dict:
    """
    Lekéri a MeteoTrentino ?menu oldalt és kiolvassa
    az anonim Hydstra session-cookie-kat.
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


    html_text = decode_text(
        raw_content,
        response_headers.get(
            "Content-Type",
            "",
        ),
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
        f"  userid: "
        f"{cookies.get('userid')}"
    )


    return cookies


# ------------------------------------------------------------
# 10. COOKIE HEADER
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
# 11. CUSTOM OUTPUT TAB INICIALIZÁLÁSA
# ------------------------------------------------------------

def initialise_custom_output(
    cookies: dict,
) -> str:
    """
    Megnyitja Passo Rolle Custom Output tabját.

    Ezzel ugyanazt a sorrendet reprodukáljuk,
    mint a böngészős frontend.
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


    if status != 200:

        raise RuntimeError(
            f"Custom Output HTTP hiba: {status}"
        )


    print(
        f"Custom Output inicializálva: "
        f"{len(raw_content):,} byte"
    )


    return final_url


# ------------------------------------------------------------
# 12. NAPI ADATLEKÉRÉSI URL
# ------------------------------------------------------------

def build_daily_url(
    variable: dict,
) -> str:
    """
    Elkészíti az adott meteorológiai változó napi
    Hydstra lekérdezési URL-jét.
    """

    parameters = {
        "co": STATION_ID,

        "v": (
            variable[
                "variable_id"
            ]
        ),

        "vn": (
            variable[
                "variable_name"
            ]
        ),

        "p": PERIOD_VALUE,

        "o": OUTPUT_VALUE,

        "i": INTERVAL_VALUE,

        "cat": CATEGORY,

        "d1": START_DATE,

        "d2": END_DATE,
    }


    return (
        f"{WEBHYD_URL}?"
        +
        urllib.parse.urlencode(
            parameters
        )
    )


# ------------------------------------------------------------
# 13. ZIP URL KINYERÉSE
# ------------------------------------------------------------

def extract_zip_url(
    html_text: str,
) -> str:
    """
    A Hydstra generált output HTML/JavaScript
    válaszából kinyeri a ZIP URL-t.
    """

    pattern = re.compile(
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


    matches = pattern.findall(
        html_text
    )


    if not matches:

        raise ValueError(
            "Nem található ZIP URL "
            "a Hydstra output response-ban."
        )


    return matches[0]


# ------------------------------------------------------------
# 14. CSV KINYERÉSE ZIP-BŐL
# ------------------------------------------------------------

def extract_csv_from_zip(
    zip_bytes: bytes,
) -> tuple[
    str,
    bytes,
]:
    """
    A Hydstra ZIP-ből kiolvassa az egyetlen CSV fájlt.

    Visszatérés:
        CSV fájlnév
        CSV raw bytes
    """

    with zipfile.ZipFile(
        io.BytesIO(
            zip_bytes
        )
    ) as archive:

        csv_files = [
            name
            for name in archive.namelist()
            if name.lower().endswith(
                ".csv"
            )
        ]


        if len(csv_files) != 1:

            raise ValueError(
                "A Hydstra ZIP-ben nem pontosan "
                "egy CSV fájl található."
            )


        filename = csv_files[0]


        return (
            filename,
            archive.read(
                filename
            ),
        )


# ------------------------------------------------------------
# 15. EGY VÁLTOZÓ LETÖLTÉSE
# ------------------------------------------------------------

def download_daily_variable(
    cookies: dict,
    cf_url: str,
    variable: dict,
) -> Path:
    """
    Lekéri egy meteorológiai változó napi Hydstra outputját,
    majd elmenti a ZIP-et és a kibontott CSV-t.
    """

    key = variable[
        "key"
    ]


    print()

    print(
        "============================================"
    )

    print(
        f"NAPI OUTPUT: {key.upper()}"
    )

    print(
        "============================================"
    )


    print(
        f"Variable ID: "
        f"{variable['variable_id']}"
    )


    print(
        f"Időszak: "
        f"{START_DATE} -> {END_DATE}"
    )


    print(
        f"Interval: "
        f"{INTERVAL_VALUE}"
    )


    daily_url = build_daily_url(
        variable
    )


    (
        final_url,
        status,
        response_headers,
        raw_content,
    ) = download(
        daily_url,
        headers={
            "Cookie": (
                build_cookie_header(
                    cookies
                )
            ),
            "Referer": cf_url,
        },
    )


    if status != 200:

        raise RuntimeError(
            f"Hydstra export HTTP hiba: "
            f"{status}"
        )


    html_text = decode_text(
        raw_content,
        response_headers.get(
            "Content-Type",
            "",
        ),
    )


    zip_url = extract_zip_url(
        html_text
    )


    print()

    print(
        "Generált ZIP:"
    )


    print(
        f"  {zip_url}"
    )


    # --------------------------------------------------------
    # ZIP LETÖLTÉS
    # --------------------------------------------------------

    (
        zip_final_url,
        zip_status,
        zip_headers,
        zip_bytes,
    ) = download(
        zip_url,
        headers={
            "Cookie": (
                build_cookie_header(
                    cookies
                )
            ),
            "Referer": final_url,
        },
    )


    if zip_status != 200:

        raise RuntimeError(
            f"ZIP HTTP hiba: "
            f"{zip_status}"
        )


    if not zip_bytes.startswith(
        b"PK"
    ):

        raise RuntimeError(
            "A letöltött fájl nem érvényes ZIP."
        )


    zip_output_file = (
        OUTPUT_DIR
        /
        f"{STATION_ID}_{key}_daily_test.zip"
    )


    zip_output_file.write_bytes(
        zip_bytes
    )


    # --------------------------------------------------------
    # CSV KIBONTÁS
    # --------------------------------------------------------

    (
        original_csv_name,
        csv_bytes,
    ) = extract_csv_from_zip(
        zip_bytes
    )


    csv_output_file = (
        OUTPUT_DIR
        /
        f"{STATION_ID}_{key}_daily_test.csv"
    )


    csv_output_file.write_bytes(
        csv_bytes
    )


    print(
        f"ZIP méret: "
        f"{len(zip_bytes):,} byte"
    )


    print(
        f"CSV eredeti neve: "
        f"{original_csv_name}"
    )


    print(
        f"CSV méret: "
        f"{len(csv_bytes):,} byte"
    )


    print(
        f"CSV mentve:"
    )


    print(
        f"  {csv_output_file}"
    )


    return csv_output_file


# ------------------------------------------------------------
# 16. CSV VIZSGÁLATA
# ------------------------------------------------------------

def inspect_csv(
    csv_file: Path,
) -> None:
    """
    Kiírja a napi Hydstra CSV szerkezetét.

    Szándékosan nem erőltetünk még végleges parser-logikát.

    Először meg akarjuk látni:

    - hogyan nevezi a Hydstra a napi aggregációt;
    - milyen timestampet használ;
    - milyen quality code jelenik meg;
    - hány napi sor keletkezik.
    """

    raw_content = csv_file.read_bytes()


    csv_text = decode_text(
        raw_content,
        "text/plain; charset=ISO-8859-1",
    )


    lines = csv_text.splitlines()


    print()

    print(
        "--------------------------------------------"
    )

    print(
        "RAW CSV ELSŐ 30 SOR"
    )

    print(
        "--------------------------------------------"
    )


    for line_number, line in enumerate(
        lines[:30],
        start=1,
    ):

        print(
            f"{line_number:>3}: {line}"
        )


    print()

    print(
        f"Összes CSV sor: "
        f"{len(lines)}"
    )


    # --------------------------------------------------------
    # EGYSZERŰ STRUKTURÁLIS VIZSGÁLAT
    # --------------------------------------------------------

    reader = csv.reader(
        io.StringIO(
            csv_text
        )
    )


    rows = list(
        reader
    )


    print()

    print(
        "CSV első 15 sora mezőkre bontva:"
    )


    for index, row in enumerate(
        rows[:15],
        start=1,
    ):

        print(
            f"  {index:>2}: {row!r}"
        )


# ------------------------------------------------------------
# 17. FŐPROGRAM
# ------------------------------------------------------------

def main() -> None:
    """
    Lefuttatja Passo Rolle napi hőmérséklet- és
    csapadék-output tesztjét.
    """

    print()

    print(
        "============================================"
    )

    print(
        "METEOTRENTINO DAILY OUTPUT TESZT"
    )

    print(
        "============================================"
    )


    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    # --------------------------------------------------------
    # SESSION
    # --------------------------------------------------------

    cookies = initialise_session()


    # --------------------------------------------------------
    # CUSTOM OUTPUT TAB
    # --------------------------------------------------------

    cf_url = initialise_custom_output(
        cookies
    )


    # --------------------------------------------------------
    # HŐMÉRSÉKLET + CSAPADÉK
    # --------------------------------------------------------

    for variable in VARIABLES:

        csv_file = download_daily_variable(
            cookies,
            cf_url,
            variable,
        )


        inspect_csv(
            csv_file
        )


    print()

    print(
        "============================================"
    )

    print(
        "DAILY OUTPUT TESZT BEFEJEZVE ✅"
    )

    print(
        "============================================"
    )


# ------------------------------------------------------------
# 18. SCRIPT INDÍTÁSA
# ------------------------------------------------------------

if __name__ == "__main__":
    main()