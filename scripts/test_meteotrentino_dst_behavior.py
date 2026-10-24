"""
MeteoTrentino Passo Rolle DST / óraátállítás vizsgálata
========================================================

Mit csinál ez a script?
-----------------------
A MeteoTrentino historikus Hydstra rendszerből két rövid
Passo Rolle hőmérsékleti idősort tölt le:

1. a 2025-ös tavaszi óraátállítás környékéről;
2. a 2025-ös őszi óraátállítás környékéről.

A cél annak empirikus megállapítása, hogy a Hydstra
timestampjei milyen időkezelést használnak.

Miért fontos?
-------------
A MeteoTrentino nyers hőmérsékleti adata 15 perces.

Normál civil napon ezért:

    24 × 4 = 96 mérés

Ha a timestamp helyi civil időt követ és a DST is
megjelenik benne, akkor várható:

    tavaszi óraátállítás:
        23 óra -> 92 mérés

    őszi óraátállítás:
        25 óra -> 100 mérés

Az őszi visszaállítás esetén az is előfordulhat,
hogy azonos lokális timestamp kétszer szerepel.

Viszont ezt NEM feltételezzük.

Lehetséges az is, hogy a Hydstra:

- fix helyi időt;
- standard időt;
- UTC-t;
- vagy valamilyen belső normalizált időskálát

használ.

Ezért a tényleges adatokból állapítjuk meg a működést.

Tesztablakok
------------
Tavasz:

    d1 = 29/03/2025
    d2 = 01/04/2025

Ez a következő teljes napokat adja:

    2025-03-29
    2025-03-30
    2025-03-31

Ősz:

    d1 = 25/10/2025
    d2 = 28/10/2025

Ez a következő teljes napokat adja:

    2025-10-25
    2025-10-26
    2025-10-27

A már korábban igazolt d2-viselkedés miatt a d2 a
következő nap 00:00 időpontja.

A script:
---------
1. anonim Hydstra sessiont inicializál;
2. mindkét DST időablakra létrehozza a Download kérést;
3. megkeresi a generált ZIP URL-t;
4. letölti és memóriában kibontja a CSV-t;
5. felismeri a valódi mérési sorokat;
6. naponta megszámolja a mérési pontokat;
7. megkeresi a duplikált lokális timestampet;
8. megvizsgálja a timestamp különbségeket;
9. külön kiírja a 01:00–04:00 közötti adatokat
   az óraátállítás napján.

Fontos:
-------
Ez diagnosztikai script.

Nem készít még végleges station Silver adatot.
"""

from collections import Counter
from pathlib import Path

import csv
import io
import re
import urllib.parse
import urllib.request
import zipfile

import pandas as pd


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
# 2. ÁLLOMÁS ÉS VÁLTOZÓ
# ------------------------------------------------------------

STATION_ID = "T0103"

STATION_NAME = "Passo Rolle"

CATEGORY = "rs"

GROUP_LEVEL = 1


TEMPERATURE_VARIABLE_ID = (
    "400.00_400.00"
)

TEMPERATURE_VARIABLE_NAME = (
    "Temperatura aria (gradi Celsius)"
)


# ------------------------------------------------------------
# 3. HYDSTRA CUSTOM OUTPUT PARAMÉTEREK
# ------------------------------------------------------------

PERIOD_VALUE = (
    "Altro,1,1,custom,1"
)

OUTPUT_VALUE = (
    "Download,download"
)

INTERVAL_VALUE = (
    "Tutte le misure,Point,1"
)


# ------------------------------------------------------------
# 4. DST TESZTIDŐSZAKOK
# ------------------------------------------------------------

TEST_PERIODS = [
    {
        "name": "spring_dst",
        "start_date": "29/03/2025",
        "end_date": "01/04/2025",
        "transition_date": "2025-03-30",
    },
    {
        "name": "autumn_dst",
        "start_date": "25/10/2025",
        "end_date": "28/10/2025",
        "transition_date": "2025-10-26",
    },
]


# ------------------------------------------------------------
# 5. CSV TIMESTAMP
# ------------------------------------------------------------

TIMESTAMP_FORMAT = (
    "%H:%M:%S %d/%m/%Y"
)


# ------------------------------------------------------------
# 6. OUTPUT
# ------------------------------------------------------------

OUTPUT_DIR = Path(
    "data/raw/stations/meteotrentino/"
    "dst_diagnostics"
)


# ------------------------------------------------------------
# 7. HTTP SEGÉDFÜGGVÉNY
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

    Visszaadja:

    - végleges URL;
    - HTTP status;
    - response headerek;
    - raw body.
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
    MeteoTrentino szöveges response dekódolása.
    """

    charset_match = re.search(
        r"charset=([A-Za-z0-9_-]+)",
        content_type,
        flags=re.IGNORECASE,
    )


    candidate_encodings = []


    if charset_match:

        candidate_encodings.append(
            charset_match.group(1)
        )


    candidate_encodings.extend(
        [
            "utf-8",
            "ISO-8859-1",
            "cp1252",
        ]
    )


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


    return raw_content.decode(
        "ISO-8859-1",
        errors="replace",
    )


# ------------------------------------------------------------
# 9. SESSION INICIALIZÁLÁSA
# ------------------------------------------------------------

def initialise_session() -> dict:
    """
    Lekéri a ?menu oldalt és kinyeri az anonim
    Hydstra cookie-kat.
    """

    (
        final_url,
        status,
        headers,
        raw_content,
    ) = download(
        MENU_URL
    )


    html_text = decode_text(
        raw_content,
        headers.get(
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
        f"Session inicializálva: "
        f"HTTP {status}"
    )


    print(
        f"Userid: "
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
    HTTP Cookie fejléc összeállítása.
    """

    return "; ".join(
        f"{name}={value}"
        for name, value
        in cookies.items()
    )


# ------------------------------------------------------------
# 11. CUSTOM OUTPUT TAB
# ------------------------------------------------------------

def initialise_custom_output(
    cookies: dict,
) -> str:
    """
    Megnyitja Passo Rolle Custom Output tabját.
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
        headers,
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
            f"Custom Output HTTP hiba: "
            f"{status}"
        )


    return final_url


# ------------------------------------------------------------
# 12. TIMESERIES URL
# ------------------------------------------------------------

def build_timeseries_url(
    start_date: str,
    end_date: str,
) -> str:
    """
    Egy konkrét DST tesztidőszak Download URL-jét
    készíti el.
    """

    parameters = {
        "co": STATION_ID,
        "v": TEMPERATURE_VARIABLE_ID,
        "vn": TEMPERATURE_VARIABLE_NAME,
        "p": PERIOD_VALUE,
        "o": OUTPUT_VALUE,
        "i": INTERVAL_VALUE,
        "cat": CATEGORY,
        "d1": start_date,
        "d2": end_date,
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
    A Hydstra response JavaScriptjéből kinyeri
    a generált ZIP URL-t.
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
            "a Hydstra response-ban."
        )


    return matches[0]


# ------------------------------------------------------------
# 14. CSV KINYERÉSE ZIP-BŐL
# ------------------------------------------------------------

def extract_csv_from_zip(
    zip_bytes: bytes,
) -> bytes:
    """
    A generált ZIP-ből kiolvassa a CSV tartalmát.
    """

    with zipfile.ZipFile(
        io.BytesIO(
            zip_bytes
        )
    ) as archive:

        csv_names = [
            name
            for name in archive.namelist()
            if name.lower().endswith(
                ".csv"
            )
        ]


        if len(csv_names) != 1:

            raise ValueError(
                "A ZIP-ben nem pontosan egy CSV található."
            )


        return archive.read(
            csv_names[0]
        )


# ------------------------------------------------------------
# 15. METEOTRENTINO CSV PARSER
# ------------------------------------------------------------

def parse_temperature_csv(
    csv_bytes: bytes,
) -> pd.DataFrame:
    """
    A már validált MeteoTrentino CSV struktúrát
    DataFrame-é alakítja.

    A négysoros fejlécet és a metadata-oszlopot
    automatikusan figyelmen kívül hagyja.
    """

    csv_text = decode_text(
        csv_bytes,
        "text/plain; charset=ISO-8859-1",
    )


    rows = []


    reader = csv.reader(
        io.StringIO(
            csv_text
        )
    )


    for line_number, row in enumerate(
        reader,
        start=1,
    ):

        if len(row) < 3:

            continue


        timestamp_text = (
            row[0].strip()
        )


        try:

            timestamp = pd.to_datetime(
                timestamp_text,
                format=TIMESTAMP_FORMAT,
            )


        except (
            ValueError,
            TypeError,
        ):

            continue


        # Üres timestamp pandasban NaT lehet,
        # ezért explicit ellenőrzés szükséges.
        if pd.isna(
            timestamp
        ):

            continue


        value_text = (
            row[1].strip()
        )


        quality_text = (
            row[2].strip()
        )


        try:

            temperature = float(
                value_text
            )

        except ValueError:

            temperature = None


        try:

            quality = int(
                quality_text
            )

        except ValueError:

            quality = None


        rows.append(
            {
                "timestamp_local_raw": timestamp,
                "temperature_c": temperature,
                "quality_code": quality,
                "source_line_number": line_number,
            }
        )


    return pd.DataFrame(
        rows
    )


# ------------------------------------------------------------
# 16. EGY TESZTIDŐSZAK LETÖLTÉSE
# ------------------------------------------------------------

def download_test_period(
    cookies: dict,
    cf_url: str,
    test_period: dict,
) -> pd.DataFrame:
    """
    Letölti és feldolgozza az egyik DST időablakot.
    """

    name = test_period[
        "name"
    ]


    url = build_timeseries_url(
        test_period[
            "start_date"
        ],
        test_period[
            "end_date"
        ],
    )


    print()

    print(
        "============================================"
    )

    print(
        f"LETÖLTÉS: {name}"
    )

    print(
        "============================================"
    )


    print(
        f"d1 = "
        f"{test_period['start_date']}"
    )


    print(
        f"d2 = "
        f"{test_period['end_date']}"
    )


    (
        final_url,
        status,
        headers,
        raw_content,
    ) = download(
        url,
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
            f"Hydstra export HTTP hiba: {status}"
        )


    html_text = decode_text(
        raw_content,
        headers.get(
            "Content-Type",
            "",
        ),
    )


    zip_url = extract_zip_url(
        html_text
    )


    print(
        f"ZIP:"
    )


    print(
        f"  {zip_url}"
    )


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


    if (
        zip_status != 200
        or
        not zip_bytes.startswith(
            b"PK"
        )
    ):

        raise RuntimeError(
            "A generált ZIP nem tölthető le."
        )


    # Raw ZIP megőrzése diagnosztikai célból.
    zip_file = (
        OUTPUT_DIR
        /
        f"{STATION_ID}_{name}.zip"
    )


    zip_file.write_bytes(
        zip_bytes
    )


    csv_bytes = extract_csv_from_zip(
        zip_bytes
    )


    csv_file = (
        OUTPUT_DIR
        /
        f"{STATION_ID}_{name}.csv"
    )


    csv_file.write_bytes(
        csv_bytes
    )


    dataframe = parse_temperature_csv(
        csv_bytes
    )


    print(
        f"Mérési pontok: "
        f"{len(dataframe):,}"
    )


    return dataframe


# ------------------------------------------------------------
# 17. NAPI PONTSZÁM
# ------------------------------------------------------------

def inspect_daily_counts(
    dataframe: pd.DataFrame,
) -> None:
    """
    Megmutatja, hány mérés található naponként.
    """

    working = dataframe.copy()


    working[
        "date"
    ] = working[
        "timestamp_local_raw"
    ].dt.date


    daily_counts = (
        working
        .groupby(
            "date"
        )
        .size()
    )


    print()

    print(
        "NAPI MÉRÉSI PONTSZÁM:"
    )


    for date, count in daily_counts.items():

        print(
            f"  {date}: "
            f"{count} pont"
        )


# ------------------------------------------------------------
# 18. DUPLIKÁLT TIMESTAMPEK
# ------------------------------------------------------------

def inspect_duplicate_timestamps(
    dataframe: pd.DataFrame,
) -> None:
    """
    Megkeresi az azonos lokális timestampet.

    Ez különösen az őszi visszaállításnál fontos.
    """

    duplicate_mask = dataframe[
        "timestamp_local_raw"
    ].duplicated(
        keep=False
    )


    duplicates = dataframe[
        duplicate_mask
    ].sort_values(
        "timestamp_local_raw"
    )


    print()

    print(
        "DUPLIKÁLT TIMESTAMPEK:"
    )


    print(
        f"  Sorok száma: "
        f"{len(duplicates)}"
    )


    if not duplicates.empty:

        print()

        print(
            duplicates.to_string(
                index=False
            )
        )


# ------------------------------------------------------------
# 19. TIMESTAMP KÜLÖNBSÉGEK
# ------------------------------------------------------------

def inspect_time_differences(
    dataframe: pd.DataFrame,
) -> None:
    """
    Megvizsgálja az egymást követő naive timestamp
    különbségeket.
    """

    ordered = dataframe.sort_values(
        "timestamp_local_raw"
    ).copy()


    differences = (
        ordered[
            "timestamp_local_raw"
        ]
        .diff()
        .dt.total_seconds()
        .div(
            60
        )
    )


    counts = Counter(
        differences
        .dropna()
        .tolist()
    )


    print()

    print(
        "TIMESTAMP KÜLÖNBSÉGEK:"
    )


    for minutes, count in sorted(
        counts.items()
    ):

        print(
            f"  {minutes:g} perc: "
            f"{count} alkalom"
        )


# ------------------------------------------------------------
# 20. ÓRAÁTÁLLÍTÁSI ABLAK
# ------------------------------------------------------------

def inspect_transition_hours(
    dataframe: pd.DataFrame,
    transition_date: str,
) -> None:
    """
    Kiírja az óraátállítás napjának 01:00–04:00
    közötti méréseit.

    Ebből vizuálisan is egyértelmű lesz:

    - hiányzik-e valamelyik óra;
    - ismétlődik-e valamelyik óra;
    - folyamatos-e a timestamp.
    """

    transition_day = pd.Timestamp(
        transition_date
    ).date()


    mask = (
        (
            dataframe[
                "timestamp_local_raw"
            ].dt.date
            ==
            transition_day
        )
        &
        (
            dataframe[
                "timestamp_local_raw"
            ].dt.hour
            >=
            1
        )
        &
        (
            dataframe[
                "timestamp_local_raw"
            ].dt.hour
            <=
            4
        )
    )


    subset = dataframe[
        mask
    ]


    print()

    print(
        "ÓRAÁTÁLLÍTÁSI ABLAK "
        "(01:00–04:59):"
    )


    print(
        subset.to_string(
            index=False
        )
    )


# ------------------------------------------------------------
# 21. TESZT ELEMZÉSE
# ------------------------------------------------------------

def analyze_test_period(
    dataframe: pd.DataFrame,
    test_period: dict,
) -> None:
    """
    Lefuttatja egy DST időszak összes diagnosztikáját.
    """

    print()

    print(
        "============================================"
    )

    print(
        f"ELEMZÉS: {test_period['name']}"
    )

    print(
        "============================================"
    )


    print(
        f"Első timestamp: "
        f"{dataframe['timestamp_local_raw'].min()}"
    )


    print(
        f"Utolsó timestamp: "
        f"{dataframe['timestamp_local_raw'].max()}"
    )


    inspect_daily_counts(
        dataframe
    )


    inspect_duplicate_timestamps(
        dataframe
    )


    inspect_time_differences(
        dataframe
    )


    inspect_transition_hours(
        dataframe,
        test_period[
            "transition_date"
        ],
    )


# ------------------------------------------------------------
# 22. FŐPROGRAM
# ------------------------------------------------------------

def main() -> None:
    """
    Lefuttatja a tavaszi és őszi DST tesztet.
    """

    print()

    print(
        "============================================"
    )

    print(
        "METEOTRENTINO DST VIZSGÁLAT"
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
    # DST TESZTEK
    # --------------------------------------------------------

    for test_period in TEST_PERIODS:

        dataframe = download_test_period(
            cookies,
            cf_url,
            test_period,
        )


        analyze_test_period(
            dataframe,
            test_period,
        )


    print()

    print(
        "============================================"
    )

    print(
        "DST VIZSGÁLAT BEFEJEZVE ✅"
    )

    print(
        "============================================"
    )


# ------------------------------------------------------------
# 23. SCRIPT INDÍTÁSA
# ------------------------------------------------------------

if __name__ == "__main__":
    main()