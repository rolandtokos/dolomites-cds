"""
Inspect South Tyrol ERA5 ↔ corrected station validation inputs
===============================================================

Cél
---
A három végleges South Tyrol referenciaállomás validation inputjainak
ellenőrzése a tényleges ERA5 ↔ station összehasonlítás előtt.

Végleges állomások
------------------
LOW:
    22210MS  St. Martin in Passeier

MID:
    41000MS  Toblach / Dobbiaco

HIGH:
    11400MS  Hintermartell / Alta Val Martello

Miért kell ez a külön inspection?
---------------------------------
A South Tyrol corrected daily dataset idődefiníciója eltér a korábbi
MeteoTrentino source-tól.

Corrected temperature:
    daily Tmin / Tmax
    00:00 - 24:00

Corrected precipitation:
    previous day 09:00 UTC+1
        ->
    current day 09:00 UTC+1

Ezért:

1. Tmin/Tmax baseline validation mehet elsőként.
2. Precipitation NEM hasonlítható vakon az ERA5 UTC napi
   precipitation értékhez.
3. A precipitation alignmenthez később ERA5 órás adatokból
   ugyanazt a 09:00 -> 09:00 időablakot fogjuk előállítani.

Ebben a scriptben NEM számolunk még MAE/RMSE/bias/correlation metricet.

Most csak ellenőrizzük:
    - station metadata
    - station corrected CSV-k
    - ERA5 historical Silver schema
    - nearest ERA5 gridpontok
    - 2010-2025 overlap
    - duplikációk
    - temperature column candidate-ek
    - precipitation column candidate-ek

Output
------
Ez egy inspection script, ezért fő outputja a terminál.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd


# ============================================================
# 1. VALIDATION PERIOD
# ============================================================

START_DATE = pd.Timestamp("2010-01-01")
END_DATE = pd.Timestamp("2025-12-31")


# ============================================================
# 2. FINAL SOUTH TYROL STATIONS
# ============================================================

FINAL_STATIONS = {
    "22210MS": {
        "role": "low",
        "expected_name": "St. Martin in Passeier",
    },

    "41000MS": {
        "role": "mid",
        "expected_name": "Toblach",
    },

    "11400MS": {
        "role": "high",
        "expected_name": "Hintermartell",
    },
}


# ============================================================
# 3. INPUT PATHS
# ============================================================

STATION_METADATA_FILE = Path(
    "data/processed/stations/south_tyrol/"
    "south_tyrol_station_metadata.csv"
)

STATION_NORMALIZED_DIR = Path(
    "data/processed/stations/south_tyrol/"
    "corrected_daily/normalized"
)

ERA5_SILVER_FILE = Path(
    "data/processed/historical/"
    "silver_era5_dolomites_daily_1976_2025.parquet"
)


# ============================================================
# 4. DATE COLUMN CANDIDATES
# ============================================================

DATE_COLUMN_CANDIDATES = [
    "observation_date",
    "date",
    "valid_date",
    "day",
    "datetime",
    "timestamp",
]


# ============================================================
# 5. GRID-ID COLUMN CANDIDATES
# ============================================================

GRID_COLUMN_CANDIDATES = [
    "grid_id",
    "grid_point_id",
    "era5_grid_id",
    "point_id",
]


# ============================================================
# 6. TEMPERATURE COLUMN HINTS
# ============================================================

TEMPERATURE_HINTS = [
    "temp",
    "temperature",
    "tmin",
    "tmax",
]


# ============================================================
# 7. PRECIPITATION COLUMN HINTS
# ============================================================

PRECIPITATION_HINTS = [
    "precip",
    "rain",
]


# ============================================================
# 8. COLUMN DETECTION HELPERS
# ============================================================

def find_first_existing_column(
    columns: list[str],
    candidates: list[str],
) -> str | None:
    """
    Megkeresi az első olyan candidate column nevet,
    amely ténylegesen szerepel a dataframe-ben.
    """

    column_lookup = {
        column.lower(): column
        for column in columns
    }


    for candidate in candidates:

        if candidate.lower() in column_lookup:

            return column_lookup[
                candidate.lower()
            ]


    return None


def find_columns_by_keyword(
    columns: list[str],
    keywords: list[str],
) -> list[str]:
    """
    Megkeresi azokat az oszlopokat, amelyek neve
    valamelyik megadott kulcsszót tartalmazza.
    """

    matches = []


    for column in columns:

        normalized = column.lower()


        if any(
            keyword.lower() in normalized
            for keyword in keywords
        ):

            matches.append(
                column
            )


    return matches


# ============================================================
# 9. STATION METADATA INSPECTION
# ============================================================

def inspect_station_metadata() -> pd.DataFrame:
    """
    Betölti a South Tyrol station metadata táblát és
    kiválasztja a három végleges állomást.
    """

    if not STATION_METADATA_FILE.exists():

        raise FileNotFoundError(
            f"Station metadata nem található:\n"
            f"{STATION_METADATA_FILE}"
        )


    metadata = pd.read_csv(
        STATION_METADATA_FILE
    )


    selected = metadata[
        metadata[
            "station_code"
        ].isin(
            FINAL_STATIONS
        )
    ].copy()


    missing_codes = (
        set(
            FINAL_STATIONS
        )
        -
        set(
            selected[
                "station_code"
            ]
        )
    )


    if missing_codes:

        raise RuntimeError(
            "Hiányzó végleges station code-ok "
            f"a metadata CSV-ből: {sorted(missing_codes)}"
        )


    selected[
        "validation_role"
    ] = (
        selected[
            "station_code"
        ]
        .map(
            {
                code: config["role"]
                for code, config
                in FINAL_STATIONS.items()
            }
        )
    )


    role_order = {
        "low": 0,
        "mid": 1,
        "high": 2,
    }


    selected[
        "_role_order"
    ] = (
        selected[
            "validation_role"
        ]
        .map(
            role_order
        )
    )


    selected = (
        selected
        .sort_values(
            "_role_order"
        )
        .drop(
            columns=[
                "_role_order",
            ]
        )
        .reset_index(
            drop=True
        )
    )


    print()

    print(
        "=" * 100
    )

    print(
        "FINAL SOUTH TYROL STATION METADATA"
    )

    print(
        "=" * 100
    )


    columns_to_show = [
        "station_code",
        "station_name_de",
        "station_name_it",
        "validation_role",
        "elevation_m",
        "latitude",
        "longitude",
        "nearest_era5_grid_id",
        "distance_to_era5_grid_km",
    ]


    existing_columns = [
        column
        for column
        in columns_to_show
        if column in selected.columns
    ]


    print(
        selected[
            existing_columns
        ].to_string(
            index=False
        )
    )


    return selected


# ============================================================
# 10. CORRECTED STATION CSV INSPECTION
# ============================================================

def inspect_station_corrected_data(
    station_metadata: pd.DataFrame,
) -> None:
    """
    Ellenőrzi a három normalized corrected daily station CSV-t.
    """

    print()

    print(
        "=" * 100
    )

    print(
        "CORRECTED DAILY STATION INPUTS"
    )

    print(
        "=" * 100
    )


    for _, station in station_metadata.iterrows():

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


        csv_file = (
            STATION_NORMALIZED_DIR
            /
            f"{station_code}_corrected_daily.csv"
        )


        print()

        print(
            "-" * 100
        )

        print(
            f"{station_code} / {station_name}"
        )

        print(
            "-" * 100
        )


        if not csv_file.exists():

            print(
                f"❌ Missing file: {csv_file}"
            )

            continue


        data = pd.read_csv(
            csv_file
        )


        print(
            f"File: {csv_file}"
        )


        print(
            f"Rows: {len(data):,}"
        )


        print(
            f"Columns: {list(data.columns)}"
        )


        required_columns = [
            "observation_date",
            "precipitation_mm",
            "tmin_c",
            "tmax_c",
        ]


        missing_columns = [
            column
            for column
            in required_columns
            if column not in data.columns
        ]


        if missing_columns:

            print(
                "❌ Missing required columns: "
                f"{missing_columns}"
            )

            continue


        data[
            "observation_date"
        ] = pd.to_datetime(
            data[
                "observation_date"
            ],
            errors="coerce",
        )


        invalid_dates = int(
            data[
                "observation_date"
            ]
            .isna()
            .sum()
        )


        duplicates = int(
            data[
                "observation_date"
            ]
            .duplicated(
                keep=False
            )
            .sum()
        )


        validation = data[
            data[
                "observation_date"
            ]
            .between(
                START_DATE,
                END_DATE,
            )
        ].copy()


        print(
            f"Date range: "
            f"{data['observation_date'].min().date()} "
            f"-> "
            f"{data['observation_date'].max().date()}"
        )


        print(
            f"Invalid dates: {invalid_dates}"
        )


        print(
            f"Duplicate date rows: {duplicates}"
        )


        print(
            f"2010-2025 rows: "
            f"{len(validation):,}"
        )


        print(
            "2010-2025 missing values:"
        )


        print(
            validation[
                [
                    "precipitation_mm",
                    "tmin_c",
                    "tmax_c",
                ]
            ]
            .isna()
            .sum()
            .to_string()
        )


        print()

        print(
            "Sample:"
        )


        print(
            validation[
                [
                    "observation_date",
                    "precipitation_mm",
                    "tmin_c",
                    "tmax_c",
                ]
            ]
            .head(
                3
            )
            .to_string(
                index=False
            )
        )


# ============================================================
# 11. ERA5 SILVER INSPECTION
# ============================================================

def inspect_era5_silver(
    station_metadata: pd.DataFrame,
) -> None:
    """
    Megvizsgálja a historical ERA5 Silver parquet tényleges
    schema-ját és a három kiválasztott station nearest gridpontját.
    """

    if not ERA5_SILVER_FILE.exists():

        raise FileNotFoundError(
            f"ERA5 historical Silver nem található:\n"
            f"{ERA5_SILVER_FILE}"
        )


    print()

    print(
        "=" * 100
    )

    print(
        "ERA5 HISTORICAL SILVER"
    )

    print(
        "=" * 100
    )


    era5 = pd.read_parquet(
        ERA5_SILVER_FILE
    )


    print(
        f"File: {ERA5_SILVER_FILE}"
    )


    print(
        f"Rows: {len(era5):,}"
    )


    print(
        f"Columns ({len(era5.columns)}):"
    )


    for column in era5.columns:

        print(
            f"  {column:<40} "
            f"{era5[column].dtype}"
        )


    # ========================================================
    # 12. AUTO-DETECT DATE + GRID COLUMN
    # ========================================================

    date_column = find_first_existing_column(
        list(
            era5.columns
        ),
        DATE_COLUMN_CANDIDATES,
    )


    grid_column = find_first_existing_column(
        list(
            era5.columns
        ),
        GRID_COLUMN_CANDIDATES,
    )


    temperature_columns = (
        find_columns_by_keyword(
            list(
                era5.columns
            ),
            TEMPERATURE_HINTS,
        )
    )


    precipitation_columns = (
        find_columns_by_keyword(
            list(
                era5.columns
            ),
            PRECIPITATION_HINTS,
        )
    )


    print()

    print(
        "=" * 100
    )

    print(
        "ERA5 COLUMN DETECTION"
    )

    print(
        "=" * 100
    )


    print(
        f"Detected date column: "
        f"{date_column}"
    )


    print(
        f"Detected grid column: "
        f"{grid_column}"
    )


    print(
        f"Temperature-like columns: "
        f"{temperature_columns}"
    )


    print(
        f"Precipitation-like columns: "
        f"{precipitation_columns}"
    )


    if date_column is None:

        print()

        print(
            "❌ Nem sikerült automatikusan felismerni "
            "az ERA5 date column-t."
        )

        print(
            "A fent kiírt schema alapján ezt kézzel "
            "beállítjuk a következő lépésben."
        )

        return


    if grid_column is None:

        print()

        print(
            "❌ Nem sikerült automatikusan felismerni "
            "az ERA5 grid ID column-t."
        )

        print(
            "A fent kiírt schema alapján ezt kézzel "
            "beállítjuk a következő lépésben."
        )

        return


    # ========================================================
    # 13. DATE NORMALIZATION
    # ========================================================

    era5[
        date_column
    ] = pd.to_datetime(
        era5[
            date_column
        ],
        errors="coerce",
    )


    # ========================================================
    # 14. DUPLICATE GRID-DATE CHECK
    # ========================================================

    duplicate_grid_dates = int(
        era5[
            [
                grid_column,
                date_column,
            ]
        ]
        .duplicated(
            keep=False
        )
        .sum()
    )


    print()

    print(
        f"Duplicate grid-date rows "
        f"in full Silver: "
        f"{duplicate_grid_dates:,}"
    )


    # ========================================================
    # 15. FINAL STATION GRIDPOINTS
    # ========================================================

    print()

    print(
        "=" * 100
    )

    print(
        "FINAL STATION ↔ ERA5 GRID INPUT CHECK"
    )

    print(
        "=" * 100
    )


    for _, station in station_metadata.iterrows():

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


        grid_id = (
            station[
                "nearest_era5_grid_id"
            ]
        )


        print()

        print(
            "-" * 100
        )

        print(
            f"{station_code} / {station_name}"
        )

        print(
            f"Nearest ERA5 grid: {grid_id}"
        )

        print(
            "-" * 100
        )


        grid = era5[
            era5[
                grid_column
            ].astype(
                str
            )
            ==
            str(
                grid_id
            )
        ].copy()


        if grid.empty:

            print(
                "❌ Nincs ERA5 row ehhez a grid ID-hoz."
            )

            continue


        validation = grid[
            grid[
                date_column
            ]
            .between(
                START_DATE,
                END_DATE,
            )
        ].copy()


        print(
            f"Full grid rows: "
            f"{len(grid):,}"
        )


        print(
            f"Full date range: "
            f"{grid[date_column].min().date()} "
            f"-> "
            f"{grid[date_column].max().date()}"
        )


        print(
            f"2010-2025 rows: "
            f"{len(validation):,}"
        )


        grid_duplicates = int(
            validation[
                date_column
            ]
            .duplicated(
                keep=False
            )
            .sum()
        )


        print(
            f"2010-2025 duplicate dates: "
            f"{grid_duplicates}"
        )


        relevant_columns = (
            [
                date_column,
                grid_column,
            ]
            +
            temperature_columns
            +
            precipitation_columns
        )


        # ----------------------------------------------------
        # Duplikált column nevek eltávolítása.
        # ----------------------------------------------------

        relevant_columns = list(
            dict.fromkeys(
                relevant_columns
            )
        )


        relevant_columns = [
            column
            for column
            in relevant_columns
            if column in validation.columns
        ]


        print()

        print(
            "Missing values in relevant ERA5 columns:"
        )


        if relevant_columns:

            print(
                validation[
                    relevant_columns
                ]
                .isna()
                .sum()
                .to_string()
            )


        print()

        print(
            "ERA5 sample:"
        )


        print(
            validation[
                relevant_columns
            ]
            .head(
                3
            )
            .to_string(
                index=False
            )
        )


# ============================================================
# 16. MAIN
# ============================================================

def main() -> None:
    """
    South Tyrol validation input inspection.
    """

    print()

    print(
        "=" * 100
    )

    print(
        "SOUTH TYROL ERA5 ↔ STATION VALIDATION INPUT INSPECTION"
    )

    print(
        "=" * 100
    )


    print(
        f"Validation period: "
        f"{START_DATE.date()} -> {END_DATE.date()}"
    )


    station_metadata = (
        inspect_station_metadata()
    )


    inspect_station_corrected_data(
        station_metadata
    )


    inspect_era5_silver(
        station_metadata
    )


    print()

    print(
        "=" * 100
    )

    print(
        "INSPECTION COMPLETE ✅"
    )

    print(
        "=" * 100
    )


    print()

    print(
        "Next methodological step:"
    )


    print(
        "  1. ERA5 Tmin/Tmax ↔ corrected station Tmin/Tmax"
    )


    print(
        "  2. precipitation separately, using matched "
        "09:00 UTC+1 -> 09:00 UTC+1 ERA5 accumulation"
    )


if __name__ == "__main__":

    main()