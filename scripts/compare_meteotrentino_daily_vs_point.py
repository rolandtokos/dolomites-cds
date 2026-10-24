"""
MeteoTrentino Hydstra Point vs Day összehasonlítás
===================================================

Cél
---
A MeteoTrentino historikus Hydstra rendszer napi aggregációjának
pontos időbeli jelentését vizsgálja Passo Rolle (T0103) esetén.

A korábbi tesztekből már tudjuk:

- a hőmérséklet 15 perces Point sorozata stabil;
- quality=1 = jó adat;
- a timestamp egész évben folyamatos, DST nélkül;
- a Day output hőmérsékletre Mean / Min / Max értéket ad;
- a Day output csapadékra Total értéket ad.

Viszont két fontos kérdés maradt:

1. A hőmérséklet napi aggregáció pontosan mely pontokat használja?

   Például:

       [00:00, következő 00:00)

   vagy:

       [00:00, következő 00:00]

   vagy esetleg:

       (előző 00:00, aktuális 00:00]

2. A csapadék napi Total timestampje melyik naphoz tartozik?

   A korábbi eredményben:

       d1 = 01/01/2025
       d2 = 08/01/2025

   mellett a csapadék Day output:

       02/01/2025
       ...
       09/01/2025

   dátumokat adott.

   Ez arra utal, hogy a csapadék napi összegét
   a periódus végével címkézi.

Mit csinál a script?
--------------------
1. letölti ugyanarra az időszakra:

   - hőmérséklet Point adatot;
   - hőmérséklet Day adatot;
   - csapadék Point adatot;
   - csapadék Day adatot;

2. feldolgozza a CSV-ket;

3. több nap-határ konvenciót tesztel;

4. hőmérsékletnél összehasonlítja:

   - mean;
   - min;
   - max;

5. csapadéknál összehasonlítja:

   - napi Point összeg;
   - Hydstra Day Total;

6. kiszámítja az eltéréseket;

7. megmutatja, melyik időablak-konvenció reprodukálja
   legjobban a Hydstra napi outputját.

Ez diagnosztikai script.

A cél nem az, hogy kötelezően a Hydstra napi aggregációját
használjuk, hanem hogy pontosan megértsük annak jelentését.
"""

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

SITE_ROOT = "http://storico.meteotrentino.it"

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
# 3. VÁLTOZÓK
# ------------------------------------------------------------

VARIABLES = {
    "temperature": {
        "variable_id": "400.00_400.00",
        "variable_name": (
            "Temperatura aria (gradi Celsius)"
        ),
    },

    "precipitation": {
        "variable_id": "10.00_10.00",
        "variable_name": (
            "Pioggia (millimetri)"
        ),
    },
}


# ------------------------------------------------------------
# 4. TESZTIDŐSZAK
# ------------------------------------------------------------

# A Point adathoz január 9. 00:00-ig kérünk adatot.
#
# Így január 1–8. minden teljes 15 perces periódusához
# rendelkezésre áll a következő nap 00:00 határpontja is.
POINT_START_DATE = "01/01/2025"

POINT_END_DATE = "09/01/2025"


# A már ismert Day outputot január 1–8. dátumokra kérjük.
DAY_START_DATE = "01/01/2025"

DAY_END_DATE = "08/01/2025"


# ------------------------------------------------------------
# 5. HYDSTRA PARAMÉTEREK
# ------------------------------------------------------------

PERIOD_VALUE = (
    "Altro,1,1,custom,1"
)

OUTPUT_VALUE = (
    "Download,download"
)

POINT_INTERVAL = (
    "Tutte le misure,Point,1"
)

DAY_INTERVAL = (
    "Giornaliera,Day,1"
)


# ------------------------------------------------------------
# 6. TIMESTAMP FORMÁTUM
# ------------------------------------------------------------

TIMESTAMP_FORMAT = (
    "%H:%M:%S %d/%m/%Y"
)


# ------------------------------------------------------------
# 7. OUTPUT
# ------------------------------------------------------------

OUTPUT_DIR = Path(
    "data/raw/stations/meteotrentino/"
    "daily_vs_point_diagnostics"
)


# ------------------------------------------------------------
# 8. HTTP LETÖLTÉS
# ------------------------------------------------------------

def download(
    url: str,
    headers: dict | None = None,
) -> tuple[str, int, dict, bytes]:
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
# 9. SZÖVEG DEKÓDOLÁSA
# ------------------------------------------------------------

def decode_text(
    raw_content: bytes,
    content_type: str = "",
) -> str:
    """
    MeteoTrentino szöveges tartalom dekódolása.

    A régi Hydstra rendszer jellemzően ISO-8859-1.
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
# 10. SESSION
# ------------------------------------------------------------

def initialise_session() -> dict:
    """
    Inicializálja az anonim Hydstra sessiont.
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
        f"Session: HTTP {status}"
    )


    print(
        f"Userid: "
        f"{cookies.get('userid')}"
    )


    return cookies


# ------------------------------------------------------------
# 11. COOKIE HEADER
# ------------------------------------------------------------

def build_cookie_header(
    cookies: dict,
) -> str:
    """
    Cookie dictionaryből HTTP Cookie header.
    """

    return "; ".join(
        f"{name}={value}"
        for name, value
        in cookies.items()
    )


# ------------------------------------------------------------
# 12. CUSTOM OUTPUT TAB
# ------------------------------------------------------------

def initialise_custom_output(
    cookies: dict,
) -> str:
    """
    Megnyitja Passo Rolle Custom Output oldalát.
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
            f"Custom Output HTTP hiba: {status}"
        )


    return final_url


# ------------------------------------------------------------
# 13. EXPORT URL
# ------------------------------------------------------------

def build_export_url(
    variable: dict,
    interval: str,
    start_date: str,
    end_date: str,
) -> str:
    """
    Elkészíti a Hydstra co=... export URL-t.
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

        "i": interval,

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
# 14. ZIP URL
# ------------------------------------------------------------

def extract_zip_url(
    html_text: str,
) -> str:
    """
    A Hydstra JavaScript response-ból kiolvassa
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
            "Nem található ZIP URL."
        )


    return matches[0]


# ------------------------------------------------------------
# 15. EXPORT LETÖLTÉS
# ------------------------------------------------------------

def request_export(
    cookies: dict,
    cf_url: str,
    variable_key: str,
    interval: str,
    start_date: str,
    end_date: str,
    output_suffix: str,
) -> bytes:
    """
    Lekéri a Hydstra exportot, majd visszaadja
    a kibontott CSV raw tartalmát.
    """

    variable = VARIABLES[
        variable_key
    ]


    url = build_export_url(
        variable,
        interval,
        start_date,
        end_date,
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

            "Referer": cf_url,
        },
    )


    if status != 200:

        raise RuntimeError(
            f"Hydstra export HTTP hiba: {status}"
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
            "Hibás Hydstra ZIP."
        )


    zip_file = (
        OUTPUT_DIR
        /
        f"{STATION_ID}_{variable_key}_{output_suffix}.zip"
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
                "A ZIP nem pontosan egy CSV-t tartalmaz."
            )


        csv_bytes = archive.read(
            csv_files[0]
        )


    csv_file = (
        OUTPUT_DIR
        /
        f"{STATION_ID}_{variable_key}_{output_suffix}.csv"
    )


    csv_file.write_bytes(
        csv_bytes
    )


    print(
        f"{variable_key} / {output_suffix}: "
        f"{len(csv_bytes):,} byte"
    )


    return csv_bytes


# ------------------------------------------------------------
# 16. POINT PARSER
# ------------------------------------------------------------

def parse_point_csv(
    csv_bytes: bytes,
    value_name: str,
) -> pd.DataFrame:
    """
    A Point CSV valódi mérési sorait olvassa be.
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

            value = float(
                row[1].strip()
            )


        except ValueError:

            value = None


        try:

            quality = int(
                row[2].strip()
            )


        except ValueError:

            quality = None


        rows.append(
            {
                "timestamp": timestamp,
                value_name: value,
                "quality": quality,
            }
        )


    return pd.DataFrame(
        rows
    )


# ------------------------------------------------------------
# 17. HŐMÉRSÉKLET DAY PARSER
# ------------------------------------------------------------

def parse_temperature_day_csv(
    csv_bytes: bytes,
) -> pd.DataFrame:
    """
    A hőmérséklet Day CSV Mean / Min / Max
    oszlopait dolgozza fel.
    """

    csv_text = decode_text(
        csv_bytes,
        "text/plain; charset=ISO-8859-1",
    )


    rows = []


    for row in csv.reader(
        io.StringIO(
            csv_text
        )
    ):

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


        rows.append(
            {
                "timestamp": timestamp,

                "hydstra_mean": float(
                    row[1].strip()
                ),

                "mean_quality": int(
                    row[2].strip()
                ),

                "hydstra_min": float(
                    row[3].strip()
                ),

                "min_quality": int(
                    row[4].strip()
                ),

                "hydstra_max": float(
                    row[5].strip()
                ),

                "max_quality": int(
                    row[6].strip()
                ),
            }
        )


    return pd.DataFrame(
        rows
    )


# ------------------------------------------------------------
# 18. CSAPADÉK DAY PARSER
# ------------------------------------------------------------

def parse_precipitation_day_csv(
    csv_bytes: bytes,
) -> pd.DataFrame:
    """
    A csapadék Day CSV Total értékeit olvassa be.
    """

    csv_text = decode_text(
        csv_bytes,
        "text/plain; charset=ISO-8859-1",
    )


    rows = []


    for row in csv.reader(
        io.StringIO(
            csv_text
        )
    ):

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


        rows.append(
            {
                "timestamp": timestamp,

                "hydstra_total": float(
                    row[1].strip()
                ),

                "quality": int(
                    row[2].strip()
                ),
            }
        )


    return pd.DataFrame(
        rows
    )


# ------------------------------------------------------------
# 19. HŐMÉRSÉKLET ABLAK STATISZTIKA
# ------------------------------------------------------------

def temperature_window_stats(
    point_data: pd.DataFrame,
    start: pd.Timestamp,
    end: pd.Timestamp,
    mode: str,
) -> dict:
    """
    Egy adott időablakból mean/min/max értéket számol.

    mode:

        half_open
            [start, end)

        closed
            [start, end]

        right_closed
            (start, end]
    """

    if mode == "half_open":

        mask = (
            (point_data["timestamp"] >= start)
            &
            (point_data["timestamp"] < end)
        )


    elif mode == "closed":

        mask = (
            (point_data["timestamp"] >= start)
            &
            (point_data["timestamp"] <= end)
        )


    elif mode == "right_closed":

        mask = (
            (point_data["timestamp"] > start)
            &
            (point_data["timestamp"] <= end)
        )


    else:

        raise ValueError(
            f"Ismeretlen mode: {mode}"
        )


    subset = point_data[
        mask
        &
        (point_data["quality"] == 1)
    ]


    return {
        "n": len(subset),

        "mean": subset[
            "temperature"
        ].mean(),

        "min": subset[
            "temperature"
        ].min(),

        "max": subset[
            "temperature"
        ].max(),
    }


# ------------------------------------------------------------
# 20. HŐMÉRSÉKLET ÖSSZEHASONLÍTÁS
# ------------------------------------------------------------

def compare_temperature(
    point_data: pd.DataFrame,
    day_data: pd.DataFrame,
) -> None:
    """
    Több nap-határ konvenciót összehasonlít
    a Hydstra Day eredménnyel.
    """

    print()

    print(
        "============================================"
    )

    print(
        "HŐMÉRSÉKLET: POINT vs DAY"
    )

    print(
        "============================================"
    )


    results = []


    for _, row in day_data.iterrows():

        day = row[
            "timestamp"
        ]


        next_day = (
            day
            +
            pd.Timedelta(
                days=1
            )
        )


        previous_day = (
            day
            -
            pd.Timedelta(
                days=1
            )
        )


        conventions = {
            "current_[D,D+1)": (
                day,
                next_day,
                "half_open",
            ),

            "current_[D,D+1]": (
                day,
                next_day,
                "closed",
            ),

            "current_(D,D+1]": (
                day,
                next_day,
                "right_closed",
            ),

            "previous_(D-1,D]": (
                previous_day,
                day,
                "right_closed",
            ),
        }


        for name, (
            start,
            end,
            mode,
        ) in conventions.items():

            stats = temperature_window_stats(
                point_data,
                start,
                end,
                mode,
            )


            results.append(
                {
                    "hydstra_date": day.date(),

                    "convention": name,

                    "n": stats["n"],

                    "hydstra_mean": (
                        row["hydstra_mean"]
                    ),

                    "point_mean": (
                        stats["mean"]
                    ),

                    "mean_abs_error": abs(
                        stats["mean"]
                        -
                        row["hydstra_mean"]
                    ),

                    "hydstra_min": (
                        row["hydstra_min"]
                    ),

                    "point_min": (
                        stats["min"]
                    ),

                    "min_abs_error": abs(
                        stats["min"]
                        -
                        row["hydstra_min"]
                    ),

                    "hydstra_max": (
                        row["hydstra_max"]
                    ),

                    "point_max": (
                        stats["max"]
                    ),

                    "max_abs_error": abs(
                        stats["max"]
                        -
                        row["hydstra_max"]
                    ),
                }
            )


    comparison = pd.DataFrame(
        results
    )


    summary = (
        comparison
        .groupby(
            "convention"
        )
        .agg(
            mean_mae=(
                "mean_abs_error",
                "mean",
            ),
            min_mae=(
                "min_abs_error",
                "mean",
            ),
            max_mae=(
                "max_abs_error",
                "mean",
            ),
            mean_n=(
                "n",
                "mean",
            ),
        )
        .reset_index()
    )


    summary[
        "combined_mae"
    ] = (
        summary[
            [
                "mean_mae",
                "min_mae",
                "max_mae",
            ]
        ]
        .mean(
            axis=1
        )
    )


    summary = summary.sort_values(
        "combined_mae"
    )


    print(
        summary.to_string(
            index=False
        )
    )


    print()

    print(
        "LEGJOBB KONVENCIÓ:"
    )


    print(
        summary.iloc[
            0
        ].to_string()
    )


# ------------------------------------------------------------
# 21. CSAPADÉK ABLAK ÖSSZEG
# ------------------------------------------------------------

def precipitation_window_sum(
    point_data: pd.DataFrame,
    start: pd.Timestamp,
    end: pd.Timestamp,
    mode: str,
) -> tuple[int, float]:
    """
    Egy időablak Point csapadékértékeit összegzi.
    """

    if mode == "half_open":

        mask = (
            (point_data["timestamp"] >= start)
            &
            (point_data["timestamp"] < end)
        )


    elif mode == "right_closed":

        mask = (
            (point_data["timestamp"] > start)
            &
            (point_data["timestamp"] <= end)
        )


    else:

        raise ValueError(
            f"Ismeretlen mode: {mode}"
        )


    subset = point_data[
        mask
        &
        (point_data["quality"] == 1)
    ]


    return (
        len(subset),

        subset[
            "precipitation"
        ].sum()
    )


# ------------------------------------------------------------
# 22. CSAPADÉK ÖSSZEHASONLÍTÁS
# ------------------------------------------------------------

def compare_precipitation(
    point_data: pd.DataFrame,
    day_data: pd.DataFrame,
) -> None:
    """
    Meghatározza, melyik 24 órás Point időablak
    reprodukálja a Hydstra napi csapadékösszeget.
    """

    print()

    print(
        "============================================"
    )

    print(
        "CSAPADÉK: POINT vs DAY"
    )

    print(
        "============================================"
    )


    results = []


    for _, row in day_data.iterrows():

        label = row[
            "timestamp"
        ]


        previous_day = (
            label
            -
            pd.Timedelta(
                days=1
            )
        )


        next_day = (
            label
            +
            pd.Timedelta(
                days=1
            )
        )


        conventions = {
            "label_day_[D,D+1)": (
                label,
                next_day,
                "half_open",
            ),

            "previous_[D-1,D)": (
                previous_day,
                label,
                "half_open",
            ),

            "previous_(D-1,D]": (
                previous_day,
                label,
                "right_closed",
            ),
        }


        for name, (
            start,
            end,
            mode,
        ) in conventions.items():

            n, total = (
                precipitation_window_sum(
                    point_data,
                    start,
                    end,
                    mode,
                )
            )


            results.append(
                {
                    "hydstra_label": (
                        label.date()
                    ),

                    "convention": name,

                    "n": n,

                    "hydstra_total": (
                        row[
                            "hydstra_total"
                        ]
                    ),

                    "point_total": total,

                    "abs_error": abs(
                        total
                        -
                        row[
                            "hydstra_total"
                        ]
                    ),
                }
            )


    comparison = pd.DataFrame(
        results
    )


    summary = (
        comparison
        .groupby(
            "convention"
        )
        .agg(
            mae=(
                "abs_error",
                "mean",
            ),
            max_error=(
                "abs_error",
                "max",
            ),
            mean_n=(
                "n",
                "mean",
            ),
        )
        .reset_index()
        .sort_values(
            "mae"
        )
    )


    print(
        summary.to_string(
            index=False
        )
    )


    print()

    print(
        "LEGJOBB KONVENCIÓ:"
    )


    print(
        summary.iloc[
            0
        ].to_string()
    )


    print()

    print(
        "RÉSZLETES ELSŐ 12 ÖSSZEHASONLÍTÁS:"
    )


    print(
        comparison.head(
            12
        ).to_string(
            index=False
        )
    )


# ------------------------------------------------------------
# 23. FŐPROGRAM
# ------------------------------------------------------------

def main() -> None:
    """
    Letölti a négy szükséges adatcsomagot és
    összehasonlítja a Hydstra napi aggregációt
    a 15 perces Point adatokkal.
    """

    print()

    print(
        "============================================"
    )

    print(
        "METEOTRENTINO POINT vs DAY VIZSGÁLAT"
    )

    print(
        "============================================"
    )


    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    cookies = initialise_session()


    cf_url = initialise_custom_output(
        cookies
    )


    # --------------------------------------------------------
    # HŐMÉRSÉKLET POINT
    # --------------------------------------------------------

    temp_point_bytes = request_export(
        cookies=cookies,
        cf_url=cf_url,
        variable_key="temperature",
        interval=POINT_INTERVAL,
        start_date=POINT_START_DATE,
        end_date=POINT_END_DATE,
        output_suffix="point",
    )


    # --------------------------------------------------------
    # HŐMÉRSÉKLET DAY
    # --------------------------------------------------------

    temp_day_bytes = request_export(
        cookies=cookies,
        cf_url=cf_url,
        variable_key="temperature",
        interval=DAY_INTERVAL,
        start_date=DAY_START_DATE,
        end_date=DAY_END_DATE,
        output_suffix="day",
    )


    # --------------------------------------------------------
    # CSAPADÉK POINT
    # --------------------------------------------------------

    precip_point_bytes = request_export(
        cookies=cookies,
        cf_url=cf_url,
        variable_key="precipitation",
        interval=POINT_INTERVAL,
        start_date=POINT_START_DATE,
        end_date=POINT_END_DATE,
        output_suffix="point",
    )


    # --------------------------------------------------------
    # CSAPADÉK DAY
    # --------------------------------------------------------

    precip_day_bytes = request_export(
        cookies=cookies,
        cf_url=cf_url,
        variable_key="precipitation",
        interval=DAY_INTERVAL,
        start_date=DAY_START_DATE,
        end_date=DAY_END_DATE,
        output_suffix="day",
    )


    # --------------------------------------------------------
    # PARSING
    # --------------------------------------------------------

    temperature_point = parse_point_csv(
        temp_point_bytes,
        "temperature",
    )


    temperature_day = (
        parse_temperature_day_csv(
            temp_day_bytes
        )
    )


    precipitation_point = parse_point_csv(
        precip_point_bytes,
        "precipitation",
    )


    precipitation_day = (
        parse_precipitation_day_csv(
            precip_day_bytes
        )
    )


    # --------------------------------------------------------
    # ALAPVETŐ MÉRETEK
    # --------------------------------------------------------

    print()

    print(
        "ADATMÉRETEK:"
    )


    print(
        f"  Temperature Point: "
        f"{len(temperature_point)}"
    )


    print(
        f"  Temperature Day: "
        f"{len(temperature_day)}"
    )


    print(
        f"  Precipitation Point: "
        f"{len(precipitation_point)}"
    )


    print(
        f"  Precipitation Day: "
        f"{len(precipitation_day)}"
    )


    # --------------------------------------------------------
    # ÖSSZEHASONLÍTÁS
    # --------------------------------------------------------

    compare_temperature(
        temperature_point,
        temperature_day,
    )


    compare_precipitation(
        precipitation_point,
        precipitation_day,
    )


    print()

    print(
        "============================================"
    )

    print(
        "POINT vs DAY VIZSGÁLAT BEFEJEZVE ✅"
    )

    print(
        "============================================"
    )


if __name__ == "__main__":

    main()