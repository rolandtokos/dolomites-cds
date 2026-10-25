"""
South Tyrol corrected daily candidate coverage scan
====================================================

Cél
---
A 8 megmaradt South Tyrol candidate állomás hivatalos,
kézzel korrigált napi historikus adatainak automatikus
letöltése és coverage-vizsgálata.

Candidate-ek
------------
LOW
    83200MS  Bozen / Bolzano
    22210MS  St. Martin in Passeier
    88820MS  Salurn / Salorno

MID
    75600MS  Völs am Schlern / Fiè allo Sciliar
    41000MS  Toblach / Dobbiaco
    79300MS  Ritten Siffian / Siffiano-Renon

HIGH
    11400MS  Hintermartell / Alta Val Martello
    74200MS  Seiser Alm - Zallinger

Adatforrás
----------
Provincia Autonoma di Bolzano / Südtirol

A corrected daily archívum:

    - manuálisan korrigált napi adatok;
    - Tmin;
    - Tmax;
    - napi csapadék;
    - egyes állomásoknál 1981-től.

FONTOS IDŐDEFINÍCIÓ
-------------------
Temperature:
    00:00 - 24:00

Precipitation:
    előző nap 09:00 UTC+1
        ->
    aktuális nap 09:00 UTC+1

Ezért a corrected precipitation későbbi ERA5-validációjánál
külön időablak-kezelés szükséges.

Ebben a scriptben most csak DATA COVERAGE-et vizsgálunk.

Validation period
-----------------
2010-01-01
    ->
2025-12-31

Nincs imputáció.

Egy nap:

    temperature usable
        =
    Tmin és Tmax is rendelkezésre áll

    precipitation usable
        =
    precipitation rendelkezésre áll

    joint usable
        =
    temperature + precipitation usable

Output
------
data/processed/stations/south_tyrol/corrected_daily/

    south_tyrol_corrected_daily_coverage_summary_2010_2025.csv

    south_tyrol_corrected_daily_coverage_by_year_2010_2025.csv

    south_tyrol_corrected_daily_coverage_errors_2010_2025.csv

    normalized/
        <station_code>_corrected_daily.csv
"""

from __future__ import annotations

import json
import re

from html.parser import HTMLParser
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


# ============================================================
# 1. VALIDATION PERIOD
# ============================================================

START_YEAR = 2010
END_YEAR = 2025


# ============================================================
# 2. INPUT
# ============================================================

KONTENT_JSON_FILE = Path(
    "data/raw/stations/south_tyrol/corrected_daily/"
    "download-dati-kontent.json"
)

METADATA_FILE = Path(
    "data/processed/stations/south_tyrol/"
    "south_tyrol_station_metadata.csv"
)


# ============================================================
# 3. OUTPUT
# ============================================================

RAW_XLSX_DIR = Path(
    "data/raw/stations/south_tyrol/corrected_daily/xlsx"
)

NORMALIZED_DIR = Path(
    "data/processed/stations/south_tyrol/"
    "corrected_daily/normalized"
)

OUTPUT_DIR = Path(
    "data/processed/stations/south_tyrol/corrected_daily"
)


SUMMARY_FILE = (
    OUTPUT_DIR
    /
    "south_tyrol_corrected_daily_coverage_summary_2010_2025.csv"
)

YEARLY_FILE = (
    OUTPUT_DIR
    /
    "south_tyrol_corrected_daily_coverage_by_year_2010_2025.csv"
)

ERROR_FILE = (
    OUTPUT_DIR
    /
    "south_tyrol_corrected_daily_coverage_errors_2010_2025.csv"
)


# ============================================================
# 4. CANDIDATE STATIONS
# ============================================================

CANDIDATE_CODES = [
    # LOW
    "83200MS",
    "22210MS",
    "88820MS",

    # MID
    "75600MS",
    "41000MS",
    "79300MS",

    # HIGH
    "11400MS",
    "74200MS",
]


# ============================================================
# 5. HTTP
# ============================================================

REQUEST_TIMEOUT_SECONDS = 120


# ============================================================
# 6. DAILY HTML TABLE PARSER
# ============================================================

class DailyTableParser(HTMLParser):
    """
    A corrected daily HTML táblázat sorait olvassa.

    Minden <tr> sorból eltároljuk:

        - a látható szöveget;
        - az összes href linket.

    A station kiválasztása később NEM név alapján,
    hanem station code alapján történik.

    Ez fontos például 22210MS esetében, ahol az olasz /
    német állomásnév formázása eltérhet.
    """

    def __init__(self) -> None:
        super().__init__()

        self.in_row = False

        self.current_text: list[str] = []
        self.current_links: list[str] = []

        self.rows: list[dict] = []


    def handle_starttag(
        self,
        tag: str,
        attrs: list[tuple[str, str | None]],
    ) -> None:

        if tag.lower() == "tr":

            self.in_row = True

            self.current_text = []
            self.current_links = []

            return


        if (
            self.in_row
            and
            tag.lower() == "a"
        ):

            href = dict(
                attrs
            ).get(
                "href"
            )


            if href:

                self.current_links.append(
                    href
                )


    def handle_data(
        self,
        data: str,
    ) -> None:

        if not self.in_row:

            return


        cleaned = " ".join(
            data.split()
        )


        if cleaned:

            self.current_text.append(
                cleaned
            )


    def handle_endtag(
        self,
        tag: str,
    ) -> None:

        if (
            tag.lower() != "tr"
            or
            not self.in_row
        ):

            return


        self.rows.append(
            {
                "text": (
                    " ".join(
                        self.current_text
                    )
                ),

                "links": (
                    list(
                        dict.fromkeys(
                            self.current_links
                        )
                    )
                ),
            }
        )


        self.in_row = False

        self.current_text = []
        self.current_links = []


# ============================================================
# 7. RETRY-KÉPES HTTP SESSION
# ============================================================

def create_http_session() -> requests.Session:
    """
    Retry-képes HTTP session.

    Ha egy XLSX letöltése közben átmeneti 429 / 5xx hiba
    történik, a script automatikusan újrapróbálkozik.
    """

    retry = Retry(
        total=5,
        connect=5,
        read=5,
        backoff_factor=1.0,
        status_forcelist=[
            429,
            500,
            502,
            503,
            504,
        ],
        allowed_methods=frozenset(
            [
                "GET",
            ]
        ),
        raise_on_status=False,
    )


    adapter = HTTPAdapter(
        max_retries=retry
    )


    session = requests.Session()


    session.mount(
        "https://",
        adapter,
    )


    session.mount(
        "http://",
        adapter,
    )


    return session


# ============================================================
# 8. KONTENT JSON BETÖLTÉS
# ============================================================

def load_kontent_json() -> dict:
    """
    Betölti a korábban letöltött download-dati Kontent JSON-t.
    """

    if not KONTENT_JSON_FILE.exists():

        raise FileNotFoundError(
            f"Hiányzik a Kontent JSON:\n"
            f"{KONTENT_JSON_FILE}"
        )


    return json.loads(
        KONTENT_JSON_FILE.read_text(
            encoding="utf-8"
        )
    )


# ============================================================
# 9. CORRECTED DAILY HTML BLOKK
# ============================================================

def find_corrected_daily_html(
    data: dict,
) -> str:
    """
    Megkeresi a kézzel korrigált DAILY temperature +
    precipitation HTML táblázatot.

    A blokkot két jellegzetes szöveggel azonosítjuk:

        "valori di precipitazione e di temperatura"

        "09:00 UTC+1"

    Így nem függünk egy véletlenszerű Kontent UUID-tól.
    """

    for item in (
        data
        .get(
            "modular_content",
            {},
        )
        .values()
    ):

        if (
            item
            .get(
                "system",
                {},
            )
            .get(
                "type"
            )
            !=
            "html"
        ):

            continue


        value = (
            item
            .get(
                "elements",
                {},
            )
            .get(
                "html",
                {},
            )
            .get(
                "value",
                "",
            )
        )


        if (
            "valori di precipitazione e di temperatura"
            in
            value
            and
            "09:00 UTC+1"
            in
            value
        ):

            return value


    raise RuntimeError(
        "Nem található a corrected daily HTML blokk "
        "a Kontent JSON-ban."
    )


# ============================================================
# 10. XLSX LINK KINYERÉS
# ============================================================

def extract_candidate_xlsx_links(
    daily_html: str,
) -> dict[str, str]:
    """
    Megkeresi a 8 candidate corrected daily XLSX linkjét.

    FONTOS:
    --------
    Nem station name alapján keresünk.

    A hivatalos filename tartalmazza a station code-ot:

        83200MS-...
        41000MS-...
        stb.

    Ez sokkal stabilabb.
    """

    parser = DailyTableParser()

    parser.feed(
        daily_html
    )


    result: dict[str, str] = {}


    for station_code in CANDIDATE_CODES:

        matching_links: list[str] = []


        for row in parser.rows:

            for link in row[
                "links"
            ]:

                if (
                    station_code.lower()
                    in
                    link.lower()
                ):

                    matching_links.append(
                        link
                    )


        xlsx_links = [
            link
            for link
            in matching_links
            if
            ".xlsx"
            in
            link.lower()
        ]


        xlsx_links = list(
            dict.fromkeys(
                xlsx_links
            )
        )


        if len(
            xlsx_links
        ) == 1:

            result[
                station_code
            ] = (
                xlsx_links[
                    0
                ]
            )


        elif len(
            xlsx_links
        ) == 0:

            print(
                f"⚠️ {station_code}: "
                f"nem található corrected daily XLSX link."
            )


        else:

            print(
                f"⚠️ {station_code}: "
                f"több corrected daily XLSX link található; "
                f"az elsőt használjuk."
            )


            result[
                station_code
            ] = (
                xlsx_links[
                    0
                ]
            )


    return result


# ============================================================
# 11. XLSX LETÖLTÉS
# ============================================================

def download_xlsx(
    session: requests.Session,
    station_code: str,
    url: str,
) -> Path:
    """
    Letölti a corrected daily XLSX-et.

    Ha a fájl már létezik és életszerű méretű,
    nem töltjük le újra.
    """

    output_path = (
        RAW_XLSX_DIR
        /
        f"{station_code}_corrected_daily.xlsx"
    )


    if (
        output_path.exists()
        and
        output_path.stat().st_size
        >
        10_000
    ):

        print(
            f"    XLSX már létezik: "
            f"{output_path.name} "
            f"({output_path.stat().st_size:,} bytes)"
        )


        return output_path


    response = session.get(
        url,
        timeout=REQUEST_TIMEOUT_SECONDS,
    )


    response.raise_for_status()


    content_type = (
        response
        .headers
        .get(
            "Content-Type",
            "",
        )
        .lower()
    )


    content = response.content


    # --------------------------------------------------------
    # Egy normális multiannual XLSX több tíz/száz KB.
    #
    # Ha néhány száz bájt érkezne, az valószínűleg egy
    # HTML/404 error page lenne.
    # --------------------------------------------------------

    if len(
        content
    ) < 10_000:

        raise RuntimeError(
            f"{station_code}: gyanúsan kicsi XLSX válasz "
            f"({len(content)} bytes, "
            f"Content-Type={content_type})."
        )


    output_path.write_bytes(
        content
    )


    print(
        f"    XLSX letöltve: "
        f"{output_path.name} "
        f"({len(content):,} bytes)"
    )


    return output_path


# ============================================================
# 12. HEADER NORMALIZÁLÁS
# ============================================================

def normalize_header_text(
    value: object,
) -> str:
    """
    Workbook header cellák egyszerű normalizálása.
    """

    if pd.isna(
        value
    ):

        return ""


    return (
        str(
            value
        )
        .replace(
            "\n",
            " ",
        )
        .replace(
            "\r",
            " ",
        )
        .strip()
        .lower()
    )


# ============================================================
# 13. DÁTUMOSZLOP AUTOMATIKUS FELISMERÉSE
# ============================================================

def detect_date_column(
    raw: pd.DataFrame,
) -> int:
    """
    A workbook első 50 sorában keresi a:

        Datum
        Data
        Datum / Data

    fejlécet.

    Bolzanónál ez a C oszlop volt, de nem hardcode-oljuk,
    hátha egy másik workbook szerkezete kissé eltér.
    """

    rows_to_scan = min(
        50,
        len(
            raw
        ),
    )


    for row_index in range(
        rows_to_scan
    ):

        for column_index in range(
            raw.shape[
                1
            ]
        ):

            text = normalize_header_text(
                raw.iat[
                    row_index,
                    column_index,
                ]
            )


            if not text:

                continue


            if (
                "datum"
                in
                text
                or
                text
                ==
                "data"
                or
                "datum data"
                in
                text
            ):

                return column_index


    raise RuntimeError(
        "Nem sikerült automatikusan felismerni "
        "a dátumoszlopot."
    )


# ============================================================
# 14. DÁTUM CELLÁK PARSOLÁSA
# ============================================================

def parse_possible_date(
    value: object,
) -> pd.Timestamp | pd.NaT:
    """
    Egy workbook celláról eldönti, hogy valódi dátum-e.

    Kezeli:

        - pandas Timestamp
        - Python datetime
        - dd.mm.yyyy string
        - Excel serial date

    Header cellákat nem fog tévesen dátumként kezelni.
    """

    if isinstance(
        value,
        pd.Timestamp,
    ):

        return value.normalize()


    if (
        hasattr(
            value,
            "year",
        )
        and
        hasattr(
            value,
            "month",
        )
        and
        hasattr(
            value,
            "day",
        )
    ):

        try:

            return pd.Timestamp(
                value
            ).normalize()

        except Exception:

            return pd.NaT


    if isinstance(
        value,
        str,
    ):

        cleaned = value.strip()


        if not cleaned:

            return pd.NaT


        if not re.search(
            r"\d",
            cleaned,
        ):

            return pd.NaT


        parsed = pd.to_datetime(
            cleaned,
            errors="coerce",
            dayfirst=True,
        )


        if pd.isna(
            parsed
        ):

            return pd.NaT


        return pd.Timestamp(
            parsed
        ).normalize()


    # --------------------------------------------------------
    # Excel serial date fallback.
    # --------------------------------------------------------

    if isinstance(
        value,
        (
            int,
            float,
            np.integer,
            np.floating,
        ),
    ):

        if pd.isna(
            value
        ):

            return pd.NaT


        numeric = float(
            value
        )


        if (
            20_000
            <=
            numeric
            <=
            80_000
        ):

            try:

                return (
                    pd.Timestamp(
                        "1899-12-30"
                    )
                    +
                    pd.to_timedelta(
                        numeric,
                        unit="D",
                    )
                ).normalize()

            except Exception:

                return pd.NaT


    return pd.NaT


# ============================================================
# 15. ELSŐ ADATSOR
# ============================================================

def detect_first_data_row(
    raw: pd.DataFrame,
    date_column: int,
) -> int:
    """
    Megkeresi az első valódi meteorológiai adatsort.

    FONTOS
    -------
    A workbook metadata részében is lehet dátum, például:

        erstellt am / creato il
        12.08.2026

    Ez NEM observation date.

    Ezért először megkeressük a tényleges
    "Datum / Data" táblázatfejlécet, és csak az
    EZ UTÁNI sorok között keresünk valódi dátumot.
    """

    header_row = None

    # --------------------------------------------------------
    # 1. A valódi napi adattábla dátumfejlécének keresése.
    # --------------------------------------------------------

    for row_index in range(
        min(
            100,
            len(raw),
        )
    ):

        text = normalize_header_text(
            raw.iat[
                row_index,
                date_column,
            ]
        )

        if not text:
            continue

        if (
            "datum" in text
            or
            text == "data"
            or
            "datum data" in text
        ):

            header_row = row_index

            break


    if header_row is None:

        raise RuntimeError(
            "Nem található a Datum / Data "
            "napi táblázatfejléc."
        )


    # --------------------------------------------------------
    # 2. Csak a header UTÁN keresünk observation date-et.
    #
    # Így például a metadata részben szereplő
    # 'creato il 12.08.2026' nem kerülhet bele.
    # --------------------------------------------------------

    for row_index in range(
        header_row + 1,
        len(raw),
    ):

        parsed = parse_possible_date(
            raw.iat[
                row_index,
                date_column,
            ]
        )


        if pd.notna(
            parsed
        ):

            return row_index


    raise RuntimeError(
        "Nem található első meteorológiai napi adat "
        "a Datum / Data fejléc után."
    )


# ============================================================
# 16. WORKBOOK PARSING
# ============================================================

def parse_corrected_daily_workbook(
    xlsx_path: Path,
) -> tuple[
    pd.DataFrame,
    dict,
]:
    """
    Corrected daily XLSX -> standard dataframe.

    Output columns:

        observation_date
        precipitation_mm
        tmin_c
        tmax_c

    A workbook szerkezetét automatikusan felismerjük.
    """

    excel = pd.ExcelFile(
        xlsx_path,
        engine="openpyxl",
    )


    if not excel.sheet_names:

        raise RuntimeError(
            f"{xlsx_path.name}: "
            f"nincs worksheet."
        )


    # --------------------------------------------------------
    # Ha van "daily" nevű sheet, azt választjuk.
    #
    # Bolzano:
    #     N_LT_daily
    # --------------------------------------------------------

    daily_sheet_candidates = [
        name
        for name
        in excel.sheet_names
        if
        "daily"
        in
        name.lower()
    ]


    sheet_name = (
        daily_sheet_candidates[
            0
        ]
        if
        daily_sheet_candidates
        else
        excel.sheet_names[
            0
        ]
    )


    raw = pd.read_excel(
        xlsx_path,
        sheet_name=sheet_name,
        header=None,
        engine="openpyxl",
    )


    date_column = detect_date_column(
        raw
    )


    first_data_row = (
        detect_first_data_row(
            raw,
            date_column,
        )
    )


    required_last_column = (
        date_column
        +
        3
    )


    if (
        required_last_column
        >=
        raw.shape[
            1
        ]
    ):

        raise RuntimeError(
            f"{xlsx_path.name}: "
            f"a dátumoszlop után nincs meg a "
            f"precip/Tmin/Tmax három oszlop."
        )


    # --------------------------------------------------------
    # A hivatalos daily struktúra:
    #
    # date
    # precipitation sum
    # Tmin
    # Tmax
    # --------------------------------------------------------

    data = raw.iloc[
        first_data_row:,
        [
            date_column,
            date_column + 1,
            date_column + 2,
            date_column + 3,
        ],
    ].copy()


    data.columns = [
        "observation_date",
        "precipitation_mm",
        "tmin_c",
        "tmax_c",
    ]


    data[
        "observation_date"
    ] = (
        data[
            "observation_date"
        ]
        .apply(
            parse_possible_date
        )
    )


    for column in [
        "precipitation_mm",
        "tmin_c",
        "tmax_c",
    ]:

        data[
            column
        ] = pd.to_numeric(
            data[
                column
            ],
            errors="coerce",
        )


    # --------------------------------------------------------
    # Footnote-ok és üres trailing sorok kiesnek,
    # mert nincs bennük értelmezhető dátum.
    # --------------------------------------------------------

    data = (
        data[
            data[
                "observation_date"
            ]
            .notna()
        ]
        .sort_values(
            "observation_date"
        )
        .reset_index(
            drop=True
        )
    )


    duplicate_rows = int(
        data[
            "observation_date"
        ]
        .duplicated(
            keep=False
        )
        .sum()
    )


    metadata = {
        "sheet_name": (
            sheet_name
        ),

        "date_column_index": (
            date_column
        ),

        "first_data_row_index": (
            first_data_row
        ),

        "duplicate_date_rows": (
            duplicate_rows
        ),

        "first_date": (
            data[
                "observation_date"
            ].min()
            if
            not data.empty
            else
            pd.NaT
        ),

        "last_date": (
            data[
                "observation_date"
            ].max()
            if
            not data.empty
            else
            pd.NaT
        ),
    }


    return (
        data,
        metadata,
    )


# ============================================================
# 17. LEGHOSSZABB HIÁNYZÓ SZAKASZ
# ============================================================

def longest_false_run(
    series: pd.Series,
) -> int:
    """
    Megkeresi a leghosszabb egymást követő unusable
    periódust napokban.
    """

    values = (
        series
        .astype(
            bool
        )
        .to_numpy()
    )


    longest = 0
    current = 0


    for value in values:

        if value:

            current = 0

        else:

            current += 1

            longest = max(
                longest,
                current,
            )


    return longest


# ============================================================
# 18. CANDIDATE METADATA
# ============================================================

def load_candidate_metadata() -> pd.DataFrame:
    """
    Betölti a korábban létrehozott South Tyrol
    station metadata táblát.
    """

    if not METADATA_FILE.exists():

        raise FileNotFoundError(
            f"Hiányzik a station metadata:\n"
            f"{METADATA_FILE}"
        )


    metadata = pd.read_csv(
        METADATA_FILE
    )


    candidates = metadata[
        metadata[
            "station_code"
        ]
        .isin(
            CANDIDATE_CODES
        )
    ].copy()


    missing = (
        set(
            CANDIDATE_CODES
        )
        -
        set(
            candidates[
                "station_code"
            ]
        )
    )


    if missing:

        raise RuntimeError(
            f"Hiányzó candidate-ek a metadata CSV-ből: "
            f"{sorted(missing)}"
        )


    order = {
        code: index
        for (
            index,
            code,
        )
        in enumerate(
            CANDIDATE_CODES
        )
    }


    candidates[
        "candidate_order"
    ] = (
        candidates[
            "station_code"
        ]
        .map(
            order
        )
    )


    return (
        candidates
        .sort_values(
            "candidate_order"
        )
        .reset_index(
            drop=True
        )
    )


# ============================================================
# 19. MAIN
# ============================================================

def main() -> None:
    """
    Lefuttatja a teljes 8-station corrected daily
    coverage scant.
    """

    print()

    print(
        "=" * 80
    )

    print(
        "SOUTH TYROL CORRECTED DAILY COVERAGE SCAN"
    )

    print(
        "=" * 80
    )


    print(
        f"Validation period: "
        f"{START_YEAR}-{END_YEAR}"
    )


    # ========================================================
    # 20. OUTPUT FOLDEREK
    # ========================================================

    RAW_XLSX_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    NORMALIZED_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    # ========================================================
    # 21. CMS + LINK INVENTORY
    # ========================================================

    kontent_data = load_kontent_json()


    daily_html = find_corrected_daily_html(
        kontent_data
    )


    xlsx_links = extract_candidate_xlsx_links(
        daily_html
    )


    print()

    print(
        "Corrected daily XLSX links found:"
    )


    for station_code in CANDIDATE_CODES:

        print(
            f"  {station_code}: "
            f"{'YES' if station_code in xlsx_links else 'NO'}"
        )


    # ========================================================
    # 22. STATION METADATA
    # ========================================================

    metadata = load_candidate_metadata()


    session = create_http_session()


    summary_records: list[dict] = []

    yearly_records: list[dict] = []

    error_records: list[dict] = []


    period_start = pd.Timestamp(
        f"{START_YEAR}-01-01"
    )


    period_end = pd.Timestamp(
        f"{END_YEAR}-12-31"
    )


    # ========================================================
    # 23. STATION LOOP
    # ========================================================

    for (
        index,
        station,
    ) in metadata.iterrows():

        station_code = (
            station[
                "station_code"
            ]
        )


        station_name = (
            station[
                "station_name_de"
            ]
        )


        print()

        print(
            "=" * 80
        )

        print(
            f"[{index + 1}/{len(metadata)}] "
            f"{station_code} / {station_name}"
        )

        print(
            "=" * 80
        )


        try:

            # =================================================
            # 24. LINK
            # =================================================

            if (
                station_code
                not in
                xlsx_links
            ):

                raise RuntimeError(
                    "Nem található corrected daily XLSX link "
                    "a station code alapján."
                )


            xlsx_url = (
                xlsx_links[
                    station_code
                ]
            )


            print(
                f"    URL: "
                f"{xlsx_url}"
            )


            # =================================================
            # 25. DOWNLOAD
            # =================================================

            xlsx_path = download_xlsx(
                session=session,
                station_code=station_code,
                url=xlsx_url,
            )


            # =================================================
            # 26. PARSING
            # =================================================

            (
                daily,
                workbook_info,
            ) = (
                parse_corrected_daily_workbook(
                    xlsx_path
                )
            )


            print(
                f"    Sheet: "
                f"{workbook_info['sheet_name']}"
            )


            print(
                f"    Range: "
                f"{workbook_info['first_date'].date()} "
                f"-> "
                f"{workbook_info['last_date'].date()}"
            )


            print(
                f"    Duplicate date rows: "
                f"{workbook_info['duplicate_date_rows']}"
            )


            # =================================================
            # 27. NORMALIZED CSV
            # =================================================

            normalized_file = (
                NORMALIZED_DIR
                /
                f"{station_code}_corrected_daily.csv"
            )


            daily.to_csv(
                normalized_file,
                index=False,
            )


            # =================================================
            # 28. 2010-2025 FULL CALENDAR
            # =================================================

            period_calendar = pd.DataFrame(
                {
                    "observation_date": (
                        pd.date_range(
                            start=period_start,
                            end=period_end,
                            freq="D",
                        )
                    )
                }
            )


            period = period_calendar.merge(
                daily,
                on="observation_date",
                how="left",
            )


            # =================================================
            # 29. USABILITY FLAGS
            # =================================================

            period[
                "temperature_usable"
            ] = (
                period[
                    "tmin_c"
                ].notna()
                &
                period[
                    "tmax_c"
                ].notna()
            )


            period[
                "precipitation_usable"
            ] = (
                period[
                    "precipitation_mm"
                ].notna()
            )


            period[
                "joint_usable"
            ] = (
                period[
                    "temperature_usable"
                ]
                &
                period[
                    "precipitation_usable"
                ]
            )


            # =================================================
            # 30. OVERALL COVERAGE
            # =================================================

            expected_days = len(
                period
            )


            temperature_days = int(
                period[
                    "temperature_usable"
                ].sum()
            )


            precipitation_days = int(
                period[
                    "precipitation_usable"
                ].sum()
            )


            joint_days = int(
                period[
                    "joint_usable"
                ].sum()
            )


            # =================================================
            # 31. YEARLY COVERAGE
            # =================================================

            period[
                "year"
            ] = (
                period[
                    "observation_date"
                ]
                .dt
                .year
            )


            yearly = (
                period
                .groupby(
                    "year",
                    as_index=False,
                )
                .agg(
                    expected_days=(
                        "observation_date",
                        "size",
                    ),

                    temperature_usable_days=(
                        "temperature_usable",
                        "sum",
                    ),

                    precipitation_usable_days=(
                        "precipitation_usable",
                        "sum",
                    ),

                    joint_usable_days=(
                        "joint_usable",
                        "sum",
                    ),
                )
            )


            yearly[
                "temperature_coverage_pct"
            ] = (
                yearly[
                    "temperature_usable_days"
                ]
                /
                yearly[
                    "expected_days"
                ]
                *
                100.0
            )


            yearly[
                "precipitation_coverage_pct"
            ] = (
                yearly[
                    "precipitation_usable_days"
                ]
                /
                yearly[
                    "expected_days"
                ]
                *
                100.0
            )


            yearly[
                "joint_coverage_pct"
            ] = (
                yearly[
                    "joint_usable_days"
                ]
                /
                yearly[
                    "expected_days"
                ]
                *
                100.0
            )


            for (
                _,
                year_row,
            ) in yearly.iterrows():

                yearly_records.append(
                    {
                        "station_code": (
                            station_code
                        ),

                        "station_name": (
                            station_name
                        ),

                        "elevation_m": (
                            station[
                                "elevation_m"
                            ]
                        ),

                        "elevation_band": (
                            station[
                                "elevation_band"
                            ]
                        ),

                        "year": (
                            int(
                                year_row[
                                    "year"
                                ]
                            )
                        ),

                        "expected_days": (
                            int(
                                year_row[
                                    "expected_days"
                                ]
                            )
                        ),

                        "temperature_usable_days": (
                            int(
                                year_row[
                                    "temperature_usable_days"
                                ]
                            )
                        ),

                        "temperature_coverage_pct": (
                            float(
                                year_row[
                                    "temperature_coverage_pct"
                                ]
                            )
                        ),

                        "precipitation_usable_days": (
                            int(
                                year_row[
                                    "precipitation_usable_days"
                                ]
                            )
                        ),

                        "precipitation_coverage_pct": (
                            float(
                                year_row[
                                    "precipitation_coverage_pct"
                                ]
                            )
                        ),

                        "joint_usable_days": (
                            int(
                                year_row[
                                    "joint_usable_days"
                                ]
                            )
                        ),

                        "joint_coverage_pct": (
                            float(
                                year_row[
                                    "joint_coverage_pct"
                                ]
                            )
                        ),
                    }
                )


            # =================================================
            # 32. FULL HISTORICAL RANGE CHECK
            # =================================================

            full_expected_days = (
                (
                    workbook_info[
                        "last_date"
                    ]
                    -
                    workbook_info[
                        "first_date"
                    ]
                ).days
                +
                1
            )


            full_unique_days = int(
                daily[
                    "observation_date"
                ]
                .nunique()
            )


            full_missing_calendar_days = (
                full_expected_days
                -
                full_unique_days
            )


            # =================================================
            # 33. SUMMARY
            # =================================================

            summary_records.append(
                {
                    "station_code": (
                        station_code
                    ),

                    "station_name_de": (
                        station[
                            "station_name_de"
                        ]
                    ),

                    "station_name_it": (
                        station[
                            "station_name_it"
                        ]
                    ),

                    "elevation_m": (
                        station[
                            "elevation_m"
                        ]
                    ),

                    "elevation_band": (
                        station[
                            "elevation_band"
                        ]
                    ),

                    "latitude": (
                        station[
                            "latitude"
                        ]
                    ),

                    "longitude": (
                        station[
                            "longitude"
                        ]
                    ),

                    "nearest_era5_grid_id": (
                        station[
                            "nearest_era5_grid_id"
                        ]
                    ),

                    "distance_to_era5_grid_km": (
                        station[
                            "distance_to_era5_grid_km"
                        ]
                    ),

                    "xlsx_url": (
                        xlsx_url
                    ),

                    "sheet_name": (
                        workbook_info[
                            "sheet_name"
                        ]
                    ),

                    "first_date": (
                        workbook_info[
                            "first_date"
                        ]
                    ),

                    "last_date": (
                        workbook_info[
                            "last_date"
                        ]
                    ),

                    "duplicate_date_rows": (
                        workbook_info[
                            "duplicate_date_rows"
                        ]
                    ),

                    "full_period_expected_calendar_days": (
                        full_expected_days
                    ),

                    "full_period_unique_date_rows": (
                        full_unique_days
                    ),

                    "full_period_missing_calendar_days": (
                        full_missing_calendar_days
                    ),

                    "full_period_missing_precipitation_values": (
                        int(
                            daily[
                                "precipitation_mm"
                            ]
                            .isna()
                            .sum()
                        )
                    ),

                    "full_period_missing_tmin_values": (
                        int(
                            daily[
                                "tmin_c"
                            ]
                            .isna()
                            .sum()
                        )
                    ),

                    "full_period_missing_tmax_values": (
                        int(
                            daily[
                                "tmax_c"
                            ]
                            .isna()
                            .sum()
                        )
                    ),

                    "validation_expected_days": (
                        expected_days
                    ),

                    "temperature_usable_days": (
                        temperature_days
                    ),

                    "temperature_coverage_pct": (
                        temperature_days
                        /
                        expected_days
                        *
                        100.0
                    ),

                    "precipitation_usable_days": (
                        precipitation_days
                    ),

                    "precipitation_coverage_pct": (
                        precipitation_days
                        /
                        expected_days
                        *
                        100.0
                    ),

                    "joint_usable_days": (
                        joint_days
                    ),

                    "joint_coverage_pct": (
                        joint_days
                        /
                        expected_days
                        *
                        100.0
                    ),

                    "max_temperature_gap_days": (
                        longest_false_run(
                            period[
                                "temperature_usable"
                            ]
                        )
                    ),

                    "max_precipitation_gap_days": (
                        longest_false_run(
                            period[
                                "precipitation_usable"
                            ]
                        )
                    ),

                    "max_joint_gap_days": (
                        longest_false_run(
                            period[
                                "joint_usable"
                            ]
                        )
                    ),
                }
            )


            print(
                f"    2010-2025 temperature: "
                f"{temperature_days}/{expected_days} "
                f"("
                f"{temperature_days / expected_days * 100:.3f}%"
                f")"
            )


            print(
                f"    2010-2025 precipitation: "
                f"{precipitation_days}/{expected_days} "
                f"("
                f"{precipitation_days / expected_days * 100:.3f}%"
                f")"
            )


            print(
                f"    2010-2025 joint: "
                f"{joint_days}/{expected_days} "
                f"("
                f"{joint_days / expected_days * 100:.3f}%"
                f")"
            )


        except Exception as exception:

            print(
                f"    ❌ ERROR: "
                f"{exception}"
            )


            error_records.append(
                {
                    "station_code": (
                        station_code
                    ),

                    "station_name": (
                        station_name
                    ),

                    "error": (
                        str(
                            exception
                        )
                    ),
                }
            )


    # ========================================================
    # 34. OUTPUT DATAFRAMES
    # ========================================================

    summary = pd.DataFrame(
        summary_records
    )


    yearly_output = pd.DataFrame(
        yearly_records
    )


    errors = pd.DataFrame(
        error_records,
        columns=[
            "station_code",
            "station_name",
            "error",
        ],
    )


    # ========================================================
    # 35. RANKING
    # ========================================================
    #
    # Elevation banden belül:
    #
    # 1. magasabb joint coverage
    # 2. kisebb ERA5 grid-distance
    #
    # Ez még nem automatikusan "scientific final selection",
    # de jó objektív shortlist.
    # ========================================================

    if not summary.empty:

        band_order = {
            "low": 0,
            "mid": 1,
            "high": 2,
        }


        summary[
            "_band_order"
        ] = (
            summary[
                "elevation_band"
            ]
            .map(
                band_order
            )
            .fillna(
                99
            )
        )


        summary = (
            summary
            .sort_values(
                [
                    "_band_order",
                    "joint_coverage_pct",
                    "distance_to_era5_grid_km",
                ],
                ascending=[
                    True,
                    False,
                    True,
                ],
            )
            .drop(
                columns=[
                    "_band_order",
                ]
            )
            .reset_index(
                drop=True
            )
        )


    # ========================================================
    # 36. CSV SAVE
    # ========================================================

    summary.to_csv(
        SUMMARY_FILE,
        index=False,
    )


    yearly_output.to_csv(
        YEARLY_FILE,
        index=False,
    )


    errors.to_csv(
        ERROR_FILE,
        index=False,
    )


    # ========================================================
    # 37. TERMINAL SUMMARY
    # ========================================================

    print()

    print(
        "=" * 80
    )

    print(
        "FINAL CORRECTED DAILY COVERAGE SUMMARY"
    )

    print(
        "=" * 80
    )


    if summary.empty:

        print(
            "Nincs sikeresen feldolgozott station."
        )


    else:

        print(
            summary[
                [
                    "station_code",
                    "station_name_de",
                    "elevation_m",
                    "elevation_band",
                    "first_date",
                    "last_date",
                    "temperature_coverage_pct",
                    "precipitation_coverage_pct",
                    "joint_coverage_pct",
                    "max_joint_gap_days",
                    "distance_to_era5_grid_km",
                ]
            ].to_string(
                index=False,
                float_format=lambda value: (
                    f"{value:.3f}"
                ),
            )
        )


    # ========================================================
    # 38. NEM 100%-OS ÉVEK
    # ========================================================

    print()

    print(
        "=" * 80
    )

    print(
        "YEARS WITH JOINT COVERAGE < 100%"
    )

    print(
        "=" * 80
    )


    weak_years = yearly_output[
        yearly_output[
            "joint_coverage_pct"
        ]
        <
        100.0
    ].copy()


    if weak_years.empty:

        print(
            "Minden sikeresen feldolgozott station "
            "minden évben 100%. ✅"
        )


    else:

        print(
            weak_years[
                [
                    "station_code",
                    "station_name",
                    "year",
                    "temperature_coverage_pct",
                    "precipitation_coverage_pct",
                    "joint_coverage_pct",
                ]
            ].to_string(
                index=False,
                float_format=lambda value: (
                    f"{value:.3f}"
                ),
            )
        )


    # ========================================================
    # 39. ERRORS
    # ========================================================

    print()

    print(
        "=" * 80
    )

    print(
        "API / DOWNLOAD / PARSING ERRORS"
    )

    print(
        "=" * 80
    )


    if errors.empty:

        print(
            "0 ✅"
        )


    else:

        print(
            errors.to_string(
                index=False
            )
        )


    # ========================================================
    # 40. OUTPUT PATHS
    # ========================================================

    print()

    print(
        "Output:"
    )


    print(
        f"  {SUMMARY_FILE}"
    )


    print(
        f"  {YEARLY_FILE}"
    )


    print(
        f"  {ERROR_FILE}"
    )


    print(
        f"  {NORMALIZED_DIR}/"
    )


    print()

    print(
        "=" * 80
    )

    print(
        "SOUTH TYROL CORRECTED DAILY COVERAGE SCAN COMPLETE ✅"
    )

    print(
        "=" * 80
    )


if __name__ == "__main__":

    main()