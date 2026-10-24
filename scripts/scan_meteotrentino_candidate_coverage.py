"""
MeteoTrentino állomásjelöltek 2010–2025 coverage vizsgálata
============================================================

Cél
---
Ez a script a szakdolgozat MeteoTrentino station-selection
pipeline-jának első éles, többállomásos lépése.

A korábbi diagnosztikai tesztekből már empirikusan igazoltuk:

1. A MeteoTrentino Hydstra Custom Output API működését.
2. A normál automata hőmérséklet változó:
       400.00_400.00
3. A normál telemetriai csapadék változó:
       10.00_10.00
4. A Hydstra napi hőmérséklet output:
       Mean / Min / Max + quality
5. A Hydstra napi csapadék output:
       Total + quality
6. quality = 1:
       Dato buono / jó adat
7. quality = 255:
       No data
8. A MeteoTrentino timestamp egész évben folyamatos,
   DST-váltás nélkül.
9. A hőmérséklet napi Day output címkézése:

       Hydstra timestamp D
       -> D nap hőmérsékleti statisztikája

   A Point vs Day teszt alapján az aggregáció
   gyakorlatilag:

       (D 00:00, D+1 00:00]

10. A csapadék napi Day output címkézése ELTÉR:

       Hydstra timestamp D
       -> D-1 nap csapadékösszege

    Ezt Point vs Day összehasonlítás pontosan igazolta.

    Ezért:

       precipitation observation_date
       =
       hydstra_timestamp - 1 nap

Vizsgált időszak
----------------
    2010-01-01 – 2025-12-31

Ez 16 teljes naptári év:

    5844 nap

Vizsgált első állomáscsoport
----------------------------
LOW:
    T0179  Tione
    T0409  Pergine

MID:
    T0071  Mezzana
    T0032  Lavarone
    T0469  Castello Tesino

HIGH:
    T0103  Passo Rolle

Ez még nem feltétlenül a végleges 3 állomás.

A cél, hogy objektíven összehasonlítsuk őket.

Mit mérünk?
-----------
Állomásonként:

- hőmérséklet jó napok száma;
- hőmérséklet completeness;
- csapadék jó napok száma;
- csapadék completeness;
- közösen használható napok száma;
- közös completeness;
- első és utolsó jó mérési nap;
- leghosszabb teljes adathiány;
- leghosszabb belső adathiány;
- éves completeness;
- quality-code eloszlás;
- koordináták;
- állomásmagasság;
- legközelebbi ERA5 0.25° gridpont;
- állomás–ERA5 gridpont vízszintes távolsága.

Mi számít jó napnak?
--------------------
Hőmérséklet:

    Mean nem hiányzó
    ÉS
    Mean quality == 1

A Min/Max quality-t külön is megőrizzük, de az alap
ERA5 napi átlaghőmérséklet-validációhoz elsősorban
a napi Mean szükséges.

Csapadék:

    Total nem hiányzó
    ÉS
    quality == 1

Joint usable day:

    temperature usable
    ÉS
    precipitation usable

Miért használunk Day outputot?
------------------------------
A station-selection coverage vizsgálatához nem szükséges
az összes 15 perces hőmérsékleti és 5 perces
csapadékmérést letölteni.

A Hydstra Day outputot már külön Point vs Day teszttel
ellenőriztük.

Ez:

- kisebb adatforgalmat;
- gyorsabb feldolgozást;
- egyszerűbb coverage-vizsgálatot

tesz lehetővé.

A végső tudományos validációs pipeline ettől még külön
dönthet úgy, hogy bizonyos változókat Point adatokból
aggregál.

Outputok
--------
Raw:

    data/raw/stations/meteotrentino/coverage_scan/

Processed:

    data/processed/analytics/stations/meteotrentino/

Fő fájlok:

    station_coverage_summary_2010_2025.csv
    station_coverage_by_year_2010_2025.csv
    station_quality_summary_2010_2025.csv
    station_coverage_errors_2010_2025.csv

A script szándékosan NEM választ automatikusan
végleges állomásokat.

A végső döntéshez együtt nézzük majd:

    coverage
    + elevation band
    + térbeli eloszlás
    + ERA5 grid cell
    + horizontális távolság
    + később elevation mismatch
"""

from collections import Counter
from pathlib import Path

import csv
import io
import math
import re
import time
import urllib.parse
import urllib.request
import zipfile

import pandas as pd


# ============================================================
# 1. METEOTRENTINO URL-EK
# ============================================================

SITE_ROOT = (
    "http://storico.meteotrentino.it"
)

WEBHYD_URL = (
    f"{SITE_ROOT}/cgi/webhyd.pl"
)

MENU_URL = (
    f"{WEBHYD_URL}?menu"
)


# ============================================================
# 2. VIZSGÁLATI IDŐSZAK
# ============================================================

ANALYSIS_START = pd.Timestamp(
    "2010-01-01"
)

ANALYSIS_END = pd.Timestamp(
    "2025-12-31"
)


# Hydstra Custom Output olasz dátumformátuma.
HYDSTRA_START_DATE = (
    "01/01/2010"
)

HYDSTRA_END_DATE = (
    "31/12/2025"
)


EXPECTED_DAYS = len(
    pd.date_range(
        ANALYSIS_START,
        ANALYSIS_END,
        freq="D",
    )
)


# Biztonsági ellenőrzés:
# 16 év, ebből 4 szökőév -> 5844 nap.
assert EXPECTED_DAYS == 5844


# ============================================================
# 3. ÁLLOMÁSJELÖLTEK
# ============================================================

# Az elevation_band itt a korábbi station-selection terv
# alapján rögzített kategória.
#
# low:
#     < 800 m
#
# mid:
#     800–1599 m
#
# high:
#     >= 1600 m
#
# Az elevation értéket nem ebből a dictionaryből vesszük,
# hanem a Hydstra CSV metadata-jából olvassuk ki.
CANDIDATE_STATIONS = [
    {
        "station_id": "T0179",
        "station_name": "Tione",
        "elevation_band": "low",
    },
    {
        "station_id": "T0409",
        "station_name": "Pergine",
        "elevation_band": "low",
    },
    {
        "station_id": "T0071",
        "station_name": "Mezzana",
        "elevation_band": "mid",
    },
    {
        "station_id": "T0032",
        "station_name": "Lavarone",
        "elevation_band": "mid",
    },
    {
        "station_id": "T0469",
        "station_name": "Castello Tesino",
        "elevation_band": "mid",
    },
    {
        "station_id": "T0103",
        "station_name": "Passo Rolle",
        "elevation_band": "high",
    },
    {
        "station_id": "T0227",
        "station_name": "Cermis (Casere)",
        "elevation_band": "high",
    },
]


CATEGORY = "rs"

GROUP_LEVEL = 1


# ============================================================
# 4. METEOROLÓGIAI VÁLTOZÓK
# ============================================================

TEMPERATURE_VARIABLE_ID = (
    "400.00_400.00"
)

TEMPERATURE_VARIABLE_NAME = (
    "Temperatura aria (gradi Celsius)"
)


PRECIPITATION_VARIABLE_ID = (
    "10.00_10.00"
)

PRECIPITATION_VARIABLE_NAME = (
    "Pioggia (millimetri)"
)


# ============================================================
# 5. HYDSTRA CUSTOM OUTPUT PARAMÉTEREK
# ============================================================

PERIOD_VALUE = (
    "Altro,1,1,custom,1"
)

OUTPUT_VALUE = (
    "Download,download"
)

DAILY_INTERVAL_VALUE = (
    "Giornaliera,Day,1"
)


# ============================================================
# 6. TIMESTAMP
# ============================================================

TIMESTAMP_FORMAT = (
    "%H:%M:%S %d/%m/%Y"
)


# ============================================================
# 7. OUTPUT KÖNYVTÁRAK
# ============================================================

RAW_OUTPUT_DIR = Path(
    "data/raw/stations/meteotrentino/"
    "coverage_scan"
)


PROCESSED_OUTPUT_DIR = Path(
    "data/processed/analytics/stations/"
    "meteotrentino"
)


SUMMARY_OUTPUT_FILE = (
    PROCESSED_OUTPUT_DIR
    /
    "station_coverage_summary_2010_2025.csv"
)


YEARLY_OUTPUT_FILE = (
    PROCESSED_OUTPUT_DIR
    /
    "station_coverage_by_year_2010_2025.csv"
)


QUALITY_OUTPUT_FILE = (
    PROCESSED_OUTPUT_DIR
    /
    "station_quality_summary_2010_2025.csv"
)


ERROR_OUTPUT_FILE = (
    PROCESSED_OUTPUT_DIR
    /
    "station_coverage_errors_2010_2025.csv"
)


# ============================================================
# 8. ERA5 GRID
# ============================================================

# A szakdolgozatban használt 50 pontos ERA5 grid:
#
# latitude:
#     45.75 ... 46.75
#
# longitude:
#     10.75 ... 13.00
#
# mindkettő 0.25° lépéssel.
ERA5_LATITUDES = [
    45.75,
    46.00,
    46.25,
    46.50,
    46.75,
]


ERA5_LONGITUDES = [
    10.75,
    11.00,
    11.25,
    11.50,
    11.75,
    12.00,
    12.25,
    12.50,
    12.75,
    13.00,
]


# ============================================================
# 9. HTTP LETÖLTÉS
# ============================================================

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
        timeout=180,
    ) as response:

        return (
            response.geturl(),
            response.status,
            dict(
                response.headers.items()
            ),
            response.read(),
        )


# ============================================================
# 10. SZÖVEG DEKÓDOLÁSA
# ============================================================

def decode_text(
    raw_content: bytes,
    content_type: str = "",
) -> str:
    """
    MeteoTrentino szöveges response dekódolása.

    A régi Hydstra rendszer jellemzően ISO-8859-1
    karakterkódolást használ.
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


# ============================================================
# 11. ANONIM HYDSTRA SESSION
# ============================================================

def initialise_session() -> dict:
    """
    Inicializálja az anonim Hydstra sessiont.

    A ?menu oldal JavaScriptből hozza létre:

        username
        userid
        userclass
        is_admin

    cookie-kat.

    urllib nem futtat JavaScriptet, ezért ezeket
    közvetlenül a HTML-ből olvassuk ki.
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


    if "userid" not in cookies:

        raise RuntimeError(
            "Nem sikerült Hydstra userid cookie-t találni."
        )


    print(
        f"  HTTP: {status}"
    )


    print(
        f"  userid: {cookies['userid']}"
    )


    return cookies


# ============================================================
# 12. COOKIE HEADER
# ============================================================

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


# ============================================================
# 13. ÁLLOMÁS CUSTOM OUTPUT OLDAL
# ============================================================

def initialise_station_custom_output(
    cookies: dict,
    station_id: str,
) -> str:
    """
    Megnyitja az adott állomás Custom Output tabját.

    Ezzel reprodukáljuk a Hydstra frontend normál
    munkamenetét az export előtt.
    """

    query = urllib.parse.urlencode(
        {
            "cf": station_id,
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
            f"{station_id}: Custom Output HTTP "
            f"hiba: {status}"
        )


    return final_url


# ============================================================
# 14. EXPORT URL
# ============================================================

def build_daily_export_url(
    station_id: str,
    variable_id: str,
    variable_name: str,
) -> str:
    """
    Elkészíti egy teljes 2010–2025 napi export URL-jét.
    """

    parameters = {
        "co": station_id,

        "v": variable_id,

        "vn": variable_name,

        "p": PERIOD_VALUE,

        "o": OUTPUT_VALUE,

        "i": DAILY_INTERVAL_VALUE,

        "cat": CATEGORY,

        "d1": HYDSTRA_START_DATE,

        "d2": HYDSTRA_END_DATE,
    }


    return (
        f"{WEBHYD_URL}?"
        +
        urllib.parse.urlencode(
            parameters
        )
    )


# ============================================================
# 15. ZIP URL KINYERÉSE
# ============================================================

def extract_zip_url(
    html_text: str,
) -> str:
    """
    Kinyeri a Hydstra által generált ZIP URL-t.

    A régi frontend JavaScriptben adja vissza a linket:

        location.href='...zip?...'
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


# ============================================================
# 16. DAILY EXPORT LETÖLTÉSE
# ============================================================

def request_daily_export(
    cookies: dict,
    cf_url: str,
    station_id: str,
    variable_key: str,
    variable_id: str,
    variable_name: str,
) -> bytes:
    """
    Lekéri egy állomás teljes 2010–2025 napi exportját.

    A ZIP-et és a kibontott CSV-t raw formában is
    eltesszük reprodukálhatóság céljából.

    Visszatérés:
        kibontott CSV raw bytes
    """

    station_output_dir = (
        RAW_OUTPUT_DIR
        /
        station_id
    )


    station_output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )


    export_url = build_daily_export_url(
        station_id,
        variable_id,
        variable_name,
    )


    (
        final_url,
        status,
        response_headers,
        raw_content,
    ) = download(
        export_url,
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
            f"{station_id} / {variable_key}: "
            f"export HTTP {status}"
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


    print(
        f"    ZIP generálva."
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


    if zip_status != 200:

        raise RuntimeError(
            f"{station_id} / {variable_key}: "
            f"ZIP HTTP {zip_status}"
        )


    if not zip_bytes.startswith(
        b"PK"
    ):

        raise RuntimeError(
            f"{station_id} / {variable_key}: "
            f"a letöltött fájl nem ZIP."
        )


    zip_file = (
        station_output_dir
        /
        f"{station_id}_{variable_key}_"
        f"daily_2010_2025.zip"
    )


    zip_file.write_bytes(
        zip_bytes
    )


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
                f"{station_id} / {variable_key}: "
                f"a ZIP-ben {len(csv_files)} CSV van."
            )


        csv_bytes = archive.read(
            csv_files[0]
        )


    csv_file = (
        station_output_dir
        /
        f"{station_id}_{variable_key}_"
        f"daily_2010_2025.csv"
    )


    csv_file.write_bytes(
        csv_bytes
    )


    print(
        f"    CSV: {len(csv_bytes):,} byte"
    )


    return csv_bytes


# ============================================================
# 17. ÁLLOMÁS METADATA KINYERÉSE
# ============================================================

def extract_station_metadata(
    csv_bytes: bytes,
) -> dict:
    """
    Megkeresi a Hydstra CSV-be ágyazott állomásmetadata sort.

    Példa:

        T0103 - Passo Rolle
        Lat:46.297919
        Long:11.787124
        Elev:2012

    Visszatérés:
        latitude
        longitude
        elevation_m

    Ha valamiért nem található, None értékeket adunk.
    """

    text = decode_text(
        csv_bytes,
        "text/plain; charset=ISO-8859-1",
    )


    pattern = re.compile(
        r"""Lat:
            \s*
            (-?\d+(?:\.\d+)?)
            \s+
            Long:
            \s*
            (-?\d+(?:\.\d+)?)
            \s+
            Elev:
            \s*
            (-?\d+(?:\.\d+)?)
        """,
        flags=re.VERBOSE,
    )


    match = pattern.search(
        text
    )


    if not match:

        return {
            "latitude": None,
            "longitude": None,
            "elevation_m": None,
        }


    return {
        "latitude": float(
            match.group(1)
        ),

        "longitude": float(
            match.group(2)
        ),

        "elevation_m": float(
            match.group(3)
        ),
    }


# ============================================================
# 18. HŐMÉRSÉKLET DAILY PARSER
# ============================================================

def parse_temperature_daily(
    csv_bytes: bytes,
) -> pd.DataFrame:
    """
    Feldolgozza a Hydstra napi hőmérséklet CSV-t.

    Várt szerkezet:

        timestamp
        Mean
        Mean Qual
        Min
        Min Qual
        Max
        Max Qual

    A hőmérséklet observation_date közvetlenül
    a Hydstra timestamp dátuma.
    """

    text = decode_text(
        csv_bytes,
        "text/plain; charset=ISO-8859-1",
    )


    rows = []


    reader = csv.reader(
        io.StringIO(
            text
        )
    )


    for row in reader:

        if len(row) < 7:

            continue


        try:

            timestamp = pd.to_datetime(
                row[0].strip(),
                format=TIMESTAMP_FORMAT,
            )


        except (
            ValueError,
            TypeError,
        ):

            continue


        if pd.isna(
            timestamp
        ):

            continue


        try:

            mean_c = float(
                row[1].strip()
            )

        except ValueError:

            mean_c = None


        try:

            mean_quality = int(
                row[2].strip()
            )

        except ValueError:

            mean_quality = None


        try:

            min_c = float(
                row[3].strip()
            )

        except ValueError:

            min_c = None


        try:

            min_quality = int(
                row[4].strip()
            )

        except ValueError:

            min_quality = None


        try:

            max_c = float(
                row[5].strip()
            )

        except ValueError:

            max_c = None


        try:

            max_quality = int(
                row[6].strip()
            )

        except ValueError:

            max_quality = None


        rows.append(
            {
                "hydstra_timestamp": timestamp,

                "observation_date": (
                    timestamp.normalize()
                ),

                "temperature_mean_c": mean_c,

                "temperature_mean_quality": (
                    mean_quality
                ),

                "temperature_min_c": min_c,

                "temperature_min_quality": (
                    min_quality
                ),

                "temperature_max_c": max_c,

                "temperature_max_quality": (
                    max_quality
                ),
            }
        )


    dataframe = pd.DataFrame(
        rows
    )


    if dataframe.empty:

        return dataframe


    # Csak a szakdolgozat vizsgálati periódusát tartjuk meg.
    dataframe = dataframe[
        (
            dataframe[
                "observation_date"
            ]
            >=
            ANALYSIS_START
        )
        &
        (
            dataframe[
                "observation_date"
            ]
            <=
            ANALYSIS_END
        )
    ].copy()


    return dataframe


# ============================================================
# 19. CSAPADÉK DAILY PARSER
# ============================================================

def parse_precipitation_daily(
    csv_bytes: bytes,
) -> pd.DataFrame:
    """
    Feldolgozza a Hydstra napi csapadék CSV-t.

    A korábbi Point vs Day teszt alapján:

        Hydstra label D
        =
        előző nap csapadékösszege

    ezért:

        observation_date
        =
        hydstra_timestamp - 1 nap
    """

    text = decode_text(
        csv_bytes,
        "text/plain; charset=ISO-8859-1",
    )


    rows = []


    reader = csv.reader(
        io.StringIO(
            text
        )
    )


    for row in reader:

        if len(row) < 3:

            continue


        try:

            timestamp = pd.to_datetime(
                row[0].strip(),
                format=TIMESTAMP_FORMAT,
            )


        except (
            ValueError,
            TypeError,
        ):

            continue


        if pd.isna(
            timestamp
        ):

            continue


        try:

            precipitation_mm = float(
                row[1].strip()
            )

        except ValueError:

            precipitation_mm = None


        try:

            quality = int(
                row[2].strip()
            )

        except ValueError:

            quality = None


        rows.append(
            {
                "hydstra_timestamp": timestamp,

                # Nagyon fontos:
                # a Hydstra napi csapadék labelje
                # egy nappal későbbi.
                "observation_date": (
                    timestamp.normalize()
                    -
                    pd.Timedelta(
                        days=1
                    )
                ),

                "precipitation_mm": (
                    precipitation_mm
                ),

                "precipitation_quality": (
                    quality
                ),
            }
        )


    dataframe = pd.DataFrame(
        rows
    )


    if dataframe.empty:

        return dataframe


    dataframe = dataframe[
        (
            dataframe[
                "observation_date"
            ]
            >=
            ANALYSIS_START
        )
        &
        (
            dataframe[
                "observation_date"
            ]
            <=
            ANALYSIS_END
        )
    ].copy()


    return dataframe


# ============================================================
# 20. HAVERSINE TÁVOLSÁG
# ============================================================

def haversine_km(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
) -> float:
    """
    Két földrajzi koordináta közötti nagy kör
    távolság kilométerben.
    """

    earth_radius_km = 6371.0088


    phi1 = math.radians(
        lat1
    )

    phi2 = math.radians(
        lat2
    )


    delta_phi = math.radians(
        lat2 - lat1
    )

    delta_lambda = math.radians(
        lon2 - lon1
    )


    a = (
        math.sin(
            delta_phi / 2
        ) ** 2
        +
        math.cos(
            phi1
        )
        *
        math.cos(
            phi2
        )
        *
        math.sin(
            delta_lambda / 2
        ) ** 2
    )


    c = 2 * math.atan2(
        math.sqrt(
            a
        ),
        math.sqrt(
            1 - a
        ),
    )


    return (
        earth_radius_km
        *
        c
    )


# ============================================================
# 21. LEGKÖZELEBBI ERA5 GRIDPONT
# ============================================================

def find_nearest_era5_gridpoint(
    latitude: float | None,
    longitude: float | None,
) -> dict:
    """
    Megkeresi az állomáshoz legközelebbi ERA5
    gridpontot a szakdolgozat 50 pontos rácsán.

    Nem használunk mesterséges gridpoint ID-t.

    A stabil azonosító:
        latitude_longitude
    """

    if (
        latitude is None
        or
        longitude is None
    ):

        return {
            "era5_grid_lat": None,
            "era5_grid_lon": None,
            "era5_grid_key": None,
            "era5_distance_km": None,
        }


    candidates = []


    for grid_lat in ERA5_LATITUDES:

        for grid_lon in ERA5_LONGITUDES:

            distance = haversine_km(
                latitude,
                longitude,
                grid_lat,
                grid_lon,
            )


            candidates.append(
                {
                    "era5_grid_lat": (
                        grid_lat
                    ),

                    "era5_grid_lon": (
                        grid_lon
                    ),

                    "era5_grid_key": (
                        f"{grid_lat:.2f}_"
                        f"{grid_lon:.2f}"
                    ),

                    "era5_distance_km": (
                        distance
                    ),
                }
            )


    nearest = min(
        candidates,
        key=lambda item: (
            item[
                "era5_distance_km"
            ]
        ),
    )


    nearest[
        "era5_distance_km"
    ] = round(
        nearest[
            "era5_distance_km"
        ],
        3,
    )


    return nearest


# ============================================================
# 22. LEGHOSSZABB HIÁNYZÓ SZAKASZ
# ============================================================

def longest_false_streak(
    usable_series: pd.Series,
) -> int:
    """
    Meghatározza a leghosszabb egymást követő
    nem használható napok számát.

    usable_series:
        True  -> használható nap
        False -> hiányzó / nem megfelelő QC
    """

    longest = 0

    current = 0


    for usable in usable_series:

        if bool(
            usable
        ):

            current = 0


        else:

            current += 1

            longest = max(
                longest,
                current,
            )


    return longest


# ============================================================
# 23. TELJES NAPI COVERAGE TÁBLA
# ============================================================

def build_complete_calendar(
    temperature: pd.DataFrame,
    precipitation: pd.DataFrame,
) -> pd.DataFrame:
    """
    A teljes 5844 napos naptárra illeszti a station adatokat.

    Így az olyan napok is explicit megjelennek,
    amelyekhez a Hydstra egyáltalán nem adott sort.
    """

    calendar = pd.DataFrame(
        {
            "observation_date": pd.date_range(
                ANALYSIS_START,
                ANALYSIS_END,
                freq="D",
            )
        }
    )


    if not temperature.empty:

        temp_columns = [
            "observation_date",
            "temperature_mean_c",
            "temperature_mean_quality",
            "temperature_min_c",
            "temperature_min_quality",
            "temperature_max_c",
            "temperature_max_quality",
        ]


        calendar = calendar.merge(
            temperature[
                temp_columns
            ],
            on="observation_date",
            how="left",
        )


    else:

        calendar[
            "temperature_mean_c"
        ] = None

        calendar[
            "temperature_mean_quality"
        ] = None

        calendar[
            "temperature_min_c"
        ] = None

        calendar[
            "temperature_min_quality"
        ] = None

        calendar[
            "temperature_max_c"
        ] = None

        calendar[
            "temperature_max_quality"
        ] = None


    if not precipitation.empty:

        precipitation_columns = [
            "observation_date",
            "precipitation_mm",
            "precipitation_quality",
        ]


        calendar = calendar.merge(
            precipitation[
                precipitation_columns
            ],
            on="observation_date",
            how="left",
        )


    else:

        calendar[
            "precipitation_mm"
        ] = None

        calendar[
            "precipitation_quality"
        ] = None


    # --------------------------------------------------------
    # HASZNÁLHATÓ HŐMÉRSÉKLET
    # --------------------------------------------------------

    calendar[
        "temperature_usable"
    ] = (
        calendar[
            "temperature_mean_c"
        ].notna()
        &
        (
            calendar[
                "temperature_mean_quality"
            ]
            ==
            1
        )
    )


    # Az összes Mean/Min/Max statisztika jó-e.
    calendar[
        "temperature_all_stats_usable"
    ] = (
        calendar[
            "temperature_mean_c"
        ].notna()
        &
        calendar[
            "temperature_min_c"
        ].notna()
        &
        calendar[
            "temperature_max_c"
        ].notna()
        &
        (
            calendar[
                "temperature_mean_quality"
            ]
            ==
            1
        )
        &
        (
            calendar[
                "temperature_min_quality"
            ]
            ==
            1
        )
        &
        (
            calendar[
                "temperature_max_quality"
            ]
            ==
            1
        )
    )


    # --------------------------------------------------------
    # HASZNÁLHATÓ CSAPADÉK
    # --------------------------------------------------------

    calendar[
        "precipitation_usable"
    ] = (
        calendar[
            "precipitation_mm"
        ].notna()
        &
        (
            calendar[
                "precipitation_quality"
            ]
            ==
            1
        )
    )


    # --------------------------------------------------------
    # KÖZÖS HASZNÁLHATÓ NAP
    # --------------------------------------------------------

    calendar[
        "joint_usable"
    ] = (
        calendar[
            "temperature_usable"
        ]
        &
        calendar[
            "precipitation_usable"
        ]
    )


    calendar[
        "year"
    ] = (
        calendar[
            "observation_date"
        ].dt.year
    )


    return calendar


# ============================================================
# 24. BELSŐ HIÁNYZÓ SZAKASZ
# ============================================================

def calculate_internal_missing_streak(
    usable_series: pd.Series,
) -> int:
    """
    A leghosszabb hiányzó szakaszt csak az első és utolsó
    valóban használható nap között számolja.

    Ez különválasztja:

    - azt, ha egy állomás csak későn indult;
    - attól, ha a működési periódus közepén volt hosszú
      meghibásodás / adathiány.
    """

    usable_indices = [
        index
        for index, value
        in enumerate(
            usable_series
        )
        if bool(
            value
        )
    ]


    if not usable_indices:

        return len(
            usable_series
        )


    first_index = min(
        usable_indices
    )

    last_index = max(
        usable_indices
    )


    internal_series = usable_series.iloc[
        first_index:
        last_index + 1
    ]


    return longest_false_streak(
        internal_series
    )


# ============================================================
# 25. QUALITY CODE STATISZTIKA
# ============================================================

def collect_quality_counts(
    station_id: str,
    temperature: pd.DataFrame,
    precipitation: pd.DataFrame,
) -> list[dict]:
    """
    Quality code eloszlást készít station + változó szinten.

    A hiányzó naptári napok külön a completeness-ben
    jelennek meg; itt csak a Hydstra által ténylegesen
    visszaadott quality code-okat számoljuk.
    """

    records = []


    quality_columns = [
        (
            "temperature_mean",
            temperature,
            "temperature_mean_quality",
        ),
        (
            "temperature_min",
            temperature,
            "temperature_min_quality",
        ),
        (
            "temperature_max",
            temperature,
            "temperature_max_quality",
        ),
        (
            "precipitation",
            precipitation,
            "precipitation_quality",
        ),
    ]


    for (
        variable_name,
        dataframe,
        quality_column,
    ) in quality_columns:

        if (
            dataframe.empty
            or
            quality_column
            not in dataframe.columns
        ):

            continue


        counts = Counter(
            dataframe[
                quality_column
            ]
            .dropna()
            .astype(
                int
            )
            .tolist()
        )


        for quality_code, count in sorted(
            counts.items()
        ):

            records.append(
                {
                    "station_id": station_id,
                    "variable": variable_name,
                    "quality_code": quality_code,
                    "count": count,
                }
            )


    return records


# ============================================================
# 26. ÉVES COVERAGE
# ============================================================

def create_yearly_coverage(
    station: dict,
    calendar: pd.DataFrame,
) -> pd.DataFrame:
    """
    Évenkénti completeness táblát készít.

    Ez nagyon fontos lesz annak felismerésére, hogy például:

    - összességében jó egy állomás,
      de 2010–2013 között gyenge;
    - vagy csak néhány izolált problémás éve van.
    """

    records = []


    for year in range(
        ANALYSIS_START.year,
        ANALYSIS_END.year + 1,
    ):

        year_data = calendar[
            calendar[
                "year"
            ]
            ==
            year
        ]


        expected = len(
            year_data
        )


        temperature_good = int(
            year_data[
                "temperature_usable"
            ].sum()
        )


        precipitation_good = int(
            year_data[
                "precipitation_usable"
            ].sum()
        )


        joint_good = int(
            year_data[
                "joint_usable"
            ].sum()
        )


        records.append(
            {
                "station_id": (
                    station[
                        "station_id"
                    ]
                ),

                "station_name": (
                    station[
                        "station_name"
                    ]
                ),

                "elevation_band": (
                    station[
                        "elevation_band"
                    ]
                ),

                "year": year,

                "expected_days": (
                    expected
                ),

                "temperature_good_days": (
                    temperature_good
                ),

                "temperature_completeness_pct": round(
                    temperature_good
                    /
                    expected
                    *
                    100.0,
                    3,
                ),

                "precipitation_good_days": (
                    precipitation_good
                ),

                "precipitation_completeness_pct": round(
                    precipitation_good
                    /
                    expected
                    *
                    100.0,
                    3,
                ),

                "joint_good_days": (
                    joint_good
                ),

                "joint_completeness_pct": round(
                    joint_good
                    /
                    expected
                    *
                    100.0,
                    3,
                ),
            }
        )


    return pd.DataFrame(
        records
    )


# ============================================================
# 27. ELSŐ / UTOLSÓ HASZNÁLHATÓ DÁTUM
# ============================================================

def first_last_good_dates(
    calendar: pd.DataFrame,
    usable_column: str,
) -> tuple[
    str | None,
    str | None,
]:
    """
    Visszaadja egy usable flag első és utolsó jó napját.
    """

    good = calendar[
        calendar[
            usable_column
        ]
    ]


    if good.empty:

        return (
            None,
            None,
        )


    first_date = good[
        "observation_date"
    ].min()


    last_date = good[
        "observation_date"
    ].max()


    return (
        first_date.strftime(
            "%Y-%m-%d"
        ),

        last_date.strftime(
            "%Y-%m-%d"
        ),
    )


# ============================================================
# 28. ÁLLOMÁS ÖSSZEFOGLALÓ
# ============================================================

def create_station_summary(
    station: dict,
    metadata: dict,
    nearest_grid: dict,
    calendar: pd.DataFrame,
) -> dict:
    """
    Egyetlen állomás teljes 2010–2025 coverage
    összefoglalóját készíti el.
    """

    temperature_good = int(
        calendar[
            "temperature_usable"
        ].sum()
    )


    temperature_all_stats_good = int(
        calendar[
            "temperature_all_stats_usable"
        ].sum()
    )


    precipitation_good = int(
        calendar[
            "precipitation_usable"
        ].sum()
    )


    joint_good = int(
        calendar[
            "joint_usable"
        ].sum()
    )


    (
        first_temperature_date,
        last_temperature_date,
    ) = first_last_good_dates(
        calendar,
        "temperature_usable",
    )


    (
        first_precipitation_date,
        last_precipitation_date,
    ) = first_last_good_dates(
        calendar,
        "precipitation_usable",
    )


    (
        first_joint_date,
        last_joint_date,
    ) = first_last_good_dates(
        calendar,
        "joint_usable",
    )


    longest_joint_missing = (
        longest_false_streak(
            calendar[
                "joint_usable"
            ]
        )
    )


    longest_internal_joint_missing = (
        calculate_internal_missing_streak(
            calendar[
                "joint_usable"
            ]
        )
    )


    return {
        "station_id": (
            station[
                "station_id"
            ]
        ),

        "station_name": (
            station[
                "station_name"
            ]
        ),

        "elevation_band": (
            station[
                "elevation_band"
            ]
        ),

        "latitude": (
            metadata[
                "latitude"
            ]
        ),

        "longitude": (
            metadata[
                "longitude"
            ]
        ),

        "elevation_m": (
            metadata[
                "elevation_m"
            ]
        ),

        "era5_grid_lat": (
            nearest_grid[
                "era5_grid_lat"
            ]
        ),

        "era5_grid_lon": (
            nearest_grid[
                "era5_grid_lon"
            ]
        ),

        "era5_grid_key": (
            nearest_grid[
                "era5_grid_key"
            ]
        ),

        "era5_distance_km": (
            nearest_grid[
                "era5_distance_km"
            ]
        ),

        "expected_days": (
            EXPECTED_DAYS
        ),

        "temperature_good_days": (
            temperature_good
        ),

        "temperature_missing_days": (
            EXPECTED_DAYS
            -
            temperature_good
        ),

        "temperature_completeness_pct": round(
            temperature_good
            /
            EXPECTED_DAYS
            *
            100.0,
            3,
        ),

        "temperature_all_stats_good_days": (
            temperature_all_stats_good
        ),

        "temperature_all_stats_completeness_pct": round(
            temperature_all_stats_good
            /
            EXPECTED_DAYS
            *
            100.0,
            3,
        ),

        "precipitation_good_days": (
            precipitation_good
        ),

        "precipitation_missing_days": (
            EXPECTED_DAYS
            -
            precipitation_good
        ),

        "precipitation_completeness_pct": round(
            precipitation_good
            /
            EXPECTED_DAYS
            *
            100.0,
            3,
        ),

        "joint_good_days": (
            joint_good
        ),

        "joint_missing_days": (
            EXPECTED_DAYS
            -
            joint_good
        ),

        "joint_completeness_pct": round(
            joint_good
            /
            EXPECTED_DAYS
            *
            100.0,
            3,
        ),

        "first_temperature_good_date": (
            first_temperature_date
        ),

        "last_temperature_good_date": (
            last_temperature_date
        ),

        "first_precipitation_good_date": (
            first_precipitation_date
        ),

        "last_precipitation_good_date": (
            last_precipitation_date
        ),

        "first_joint_good_date": (
            first_joint_date
        ),

        "last_joint_good_date": (
            last_joint_date
        ),

        "longest_joint_missing_streak_days": (
            longest_joint_missing
        ),

        "longest_internal_joint_missing_streak_days": (
            longest_internal_joint_missing
        ),
    }


# ============================================================
# 29. EGY ÁLLOMÁS FELDOLGOZÁSA
# ============================================================

def process_station(
    cookies: dict,
    station: dict,
) -> tuple[
    dict,
    pd.DataFrame,
    list[dict],
]:
    """
    Egy teljes állomás coverage vizsgálata.

    Lépések:
        1. Custom Output inicializálás
        2. temperature Day export
        3. precipitation Day export
        4. parsing
        5. metadata
        6. ERA5 nearest grid
        7. teljes naptár
        8. summary
        9. yearly coverage
        10. quality statisztika
    """

    station_id = station[
        "station_id"
    ]


    station_name = station[
        "station_name"
    ]


    print()

    print(
        "============================================================"
    )

    print(
        f"{station_id} / {station_name}"
    )

    print(
        f"Elevation band: "
        f"{station['elevation_band']}"
    )

    print(
        "============================================================"
    )


    # --------------------------------------------------------
    # CUSTOM OUTPUT
    # --------------------------------------------------------

    print(
        "  Custom Output inicializálása..."
    )


    cf_url = initialise_station_custom_output(
        cookies,
        station_id,
    )


    # --------------------------------------------------------
    # TEMPERATURE
    # --------------------------------------------------------

    print(
        "  Hőmérséklet 2010–2025..."
    )


    temperature_csv = request_daily_export(
        cookies=cookies,
        cf_url=cf_url,
        station_id=station_id,
        variable_key="temperature",
        variable_id=TEMPERATURE_VARIABLE_ID,
        variable_name=TEMPERATURE_VARIABLE_NAME,
    )


    temperature = parse_temperature_daily(
        temperature_csv
    )


    print(
        f"    Parsed napi sorok: "
        f"{len(temperature):,}"
    )


    # --------------------------------------------------------
    # PRECIPITATION
    # --------------------------------------------------------

    # Rövid szünet a régi Hydstra szerver kímélése miatt.
    time.sleep(
        0.3
    )


    print(
        "  Csapadék 2010–2025..."
    )


    precipitation_csv = request_daily_export(
        cookies=cookies,
        cf_url=cf_url,
        station_id=station_id,
        variable_key="precipitation",
        variable_id=PRECIPITATION_VARIABLE_ID,
        variable_name=PRECIPITATION_VARIABLE_NAME,
    )


    precipitation = parse_precipitation_daily(
        precipitation_csv
    )


    print(
        f"    Parsed napi sorok: "
        f"{len(precipitation):,}"
    )


    # --------------------------------------------------------
    # METADATA
    # --------------------------------------------------------

    # Elsőként a temperature CSV-ből próbáljuk.
    metadata = extract_station_metadata(
        temperature_csv
    )


    # Ha valamiért nem volt benne metadata,
    # próbáljuk a precipitation CSV-ből is.
    if (
        metadata[
            "latitude"
        ]
        is None
    ):

        metadata = extract_station_metadata(
            precipitation_csv
        )


    nearest_grid = find_nearest_era5_gridpoint(
        metadata[
            "latitude"
        ],
        metadata[
            "longitude"
        ],
    )


    print(
        "  Metadata:"
    )


    print(
        f"    lat: "
        f"{metadata['latitude']}"
    )


    print(
        f"    lon: "
        f"{metadata['longitude']}"
    )


    print(
        f"    elev: "
        f"{metadata['elevation_m']} m"
    )


    print(
        f"    nearest ERA5: "
        f"{nearest_grid['era5_grid_key']}"
    )


    print(
        f"    distance: "
        f"{nearest_grid['era5_distance_km']} km"
    )


    # --------------------------------------------------------
    # COMPLETE CALENDAR
    # --------------------------------------------------------

    calendar = build_complete_calendar(
        temperature,
        precipitation,
    )


    if len(
        calendar
    ) != EXPECTED_DAYS:

        raise RuntimeError(
            f"{station_id}: hibás calendar méret: "
            f"{len(calendar)}"
        )


    # --------------------------------------------------------
    # SUMMARY
    # --------------------------------------------------------

    summary = create_station_summary(
        station,
        metadata,
        nearest_grid,
        calendar,
    )


    print()

    print(
        "  COVERAGE:"
    )


    print(
        f"    temperature: "
        f"{summary['temperature_good_days']:,}"
        f"/{EXPECTED_DAYS:,} "
        f"({summary['temperature_completeness_pct']:.3f}%)"
    )


    print(
        f"    precipitation: "
        f"{summary['precipitation_good_days']:,}"
        f"/{EXPECTED_DAYS:,} "
        f"({summary['precipitation_completeness_pct']:.3f}%)"
    )


    print(
        f"    joint: "
        f"{summary['joint_good_days']:,}"
        f"/{EXPECTED_DAYS:,} "
        f"({summary['joint_completeness_pct']:.3f}%)"
    )


    print(
        f"    longest internal joint gap: "
        f"{summary['longest_internal_joint_missing_streak_days']} nap"
    )


    # --------------------------------------------------------
    # YEARLY
    # --------------------------------------------------------

    yearly = create_yearly_coverage(
        station,
        calendar,
    )


    # --------------------------------------------------------
    # QUALITY
    # --------------------------------------------------------

    quality_records = collect_quality_counts(
        station_id,
        temperature,
        precipitation,
    )


    # --------------------------------------------------------
    # STATION DAILY DIAGNOSTIC OUTPUT
    # --------------------------------------------------------

    daily_output_file = (
        PROCESSED_OUTPUT_DIR
        /
        "coverage_daily"
        /
        f"{station_id}_coverage_2010_2025.csv"
    )


    daily_output_file.parent.mkdir(
        parents=True,
        exist_ok=True,
    )


    calendar.to_csv(
        daily_output_file,
        index=False,
    )


    return (
        summary,
        yearly,
        quality_records,
    )


# ============================================================
# 30. ÖSSZEFOGLALÓ RENDEZÉSE
# ============================================================

def sort_summary(
    summary: pd.DataFrame,
) -> pd.DataFrame:
    """
    Áttekinthető sorrendbe rakja az állomásokat.

    Nem készít mesterséges összpontszámot.

    Elsődlegesen elevation band szerint,
    azon belül joint completeness szerint rendezzük.

    A végső station selection külön döntési lépés lesz.
    """

    band_order = {
        "low": 1,
        "mid": 2,
        "high": 3,
    }


    result = summary.copy()


    result[
        "_band_order"
    ] = result[
        "elevation_band"
    ].map(
        band_order
    )


    result = result.sort_values(
        by=[
            "_band_order",
            "joint_completeness_pct",
            "longest_internal_joint_missing_streak_days",
            "era5_distance_km",
        ],
        ascending=[
            True,
            False,
            True,
            True,
        ],
    )


    # Egyszerű coverage-rank elevation banden belül.
    result[
        "coverage_rank_within_band"
    ] = (
        result
        .groupby(
            "elevation_band"
        )[
            "joint_completeness_pct"
        ]
        .rank(
            method="min",
            ascending=False,
        )
        .astype(
            int
        )
    )


    result = result.drop(
        columns=[
            "_band_order"
        ]
    )


    return result


# ============================================================
# 31. FŐPROGRAM
# ============================================================

def main() -> None:
    """
    Lefuttatja a teljes MeteoTrentino candidate
    coverage scan-t.
    """

    print()

    print(
        "============================================================"
    )

    print(
        "METEOTRENTINO CANDIDATE COVERAGE SCAN"
    )

    print(
        "============================================================"
    )


    print(
        f"Időszak: "
        f"{ANALYSIS_START.date()} -> "
        f"{ANALYSIS_END.date()}"
    )


    print(
        f"Elvárt napok: "
        f"{EXPECTED_DAYS:,}"
    )


    print(
        f"Állomások: "
        f"{len(CANDIDATE_STATIONS)}"
    )


    RAW_OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    PROCESSED_OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    # --------------------------------------------------------
    # SESSION
    # --------------------------------------------------------

    cookies = initialise_session()


    # --------------------------------------------------------
    # EREDMÉNYTÁROLÓK
    # --------------------------------------------------------

    summary_records = []

    yearly_frames = []

    quality_records = []

    error_records = []


    # --------------------------------------------------------
    # ÁLLOMÁSOK FELDOLGOZÁSA
    # --------------------------------------------------------

    for station in CANDIDATE_STATIONS:

        try:

            (
                summary,
                yearly,
                station_quality,
            ) = process_station(
                cookies,
                station,
            )


            summary_records.append(
                summary
            )


            yearly_frames.append(
                yearly
            )


            quality_records.extend(
                station_quality
            )


        except Exception as error:

            print()

            print(
                "  ❌ HIBA:"
            )


            print(
                f"    {type(error).__name__}: "
                f"{error}"
            )


            error_records.append(
                {
                    "station_id": (
                        station[
                            "station_id"
                        ]
                    ),

                    "station_name": (
                        station[
                            "station_name"
                        ]
                    ),

                    "elevation_band": (
                        station[
                            "elevation_band"
                        ]
                    ),

                    "error_type": (
                        type(
                            error
                        ).__name__
                    ),

                    "error_message": str(
                        error
                    ),
                }
            )


        # A régi szervert nem akarjuk túl agresszíven kérdezni.
        time.sleep(
            0.5
        )


    # --------------------------------------------------------
    # SUMMARY
    # --------------------------------------------------------

    if summary_records:

        summary_df = pd.DataFrame(
            summary_records
        )


        summary_df = sort_summary(
            summary_df
        )


        summary_df.to_csv(
            SUMMARY_OUTPUT_FILE,
            index=False,
        )


        print()

        print(
            "============================================================"
        )

        print(
            "COVERAGE ÖSSZEFOGLALÓ"
        )

        print(
            "============================================================"
        )


        display_columns = [
            "station_id",
            "station_name",
            "elevation_band",
            "elevation_m",
            "era5_grid_key",
            "era5_distance_km",
            "temperature_completeness_pct",
            "precipitation_completeness_pct",
            "joint_completeness_pct",
            "longest_internal_joint_missing_streak_days",
            "coverage_rank_within_band",
        ]


        print(
            summary_df[
                display_columns
            ].to_string(
                index=False
            )
        )


        print()

        print(
            f"Summary mentve:"
        )


        print(
            f"  {SUMMARY_OUTPUT_FILE}"
        )


    # --------------------------------------------------------
    # YEARLY
    # --------------------------------------------------------

    if yearly_frames:

        yearly_df = pd.concat(
            yearly_frames,
            ignore_index=True,
        )


        yearly_df.to_csv(
            YEARLY_OUTPUT_FILE,
            index=False,
        )


        print()

        print(
            f"Éves coverage mentve:"
        )


        print(
            f"  {YEARLY_OUTPUT_FILE}"
        )


    # --------------------------------------------------------
    # QUALITY
    # --------------------------------------------------------

    if quality_records:

        quality_df = pd.DataFrame(
            quality_records
        )


        quality_df.to_csv(
            QUALITY_OUTPUT_FILE,
            index=False,
        )


        print()

        print(
            f"Quality summary mentve:"
        )


        print(
            f"  {QUALITY_OUTPUT_FILE}"
        )


    # --------------------------------------------------------
    # ERRORS
    # --------------------------------------------------------

    error_df = pd.DataFrame(
        error_records
    )


    error_df.to_csv(
        ERROR_OUTPUT_FILE,
        index=False,
    )


    print()

    print(
        f"Hibalista mentve:"
    )


    print(
        f"  {ERROR_OUTPUT_FILE}"
    )


    # --------------------------------------------------------
    # ZÁRÓ ÖSSZEFOGLALÓ
    # --------------------------------------------------------

    print()

    print(
        "============================================================"
    )

    print(
        "COVERAGE SCAN BEFEJEZVE"
    )

    print(
        "============================================================"
    )


    print(
        f"Sikeres állomások: "
        f"{len(summary_records)}"
    )


    print(
        f"Hibás állomások: "
        f"{len(error_records)}"
    )


    if error_records:

        print()

        print(
            "Hibás állomások:"
        )


        for error in error_records:

            print(
                f"  {error['station_id']} / "
                f"{error['station_name']}: "
                f"{error['error_message']}"
            )


# ============================================================
# 32. SCRIPT INDÍTÁSA
# ============================================================

if __name__ == "__main__":
    main()