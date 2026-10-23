# ------------------------------------------------------------
# GEE ERA5 – TELJES HISTORIKUS SILVER DATASET
# DOLOMITOK, 1976–2025
# ------------------------------------------------------------
#
# BEMENET:
#
#   data/processed/gee_historical/<év>/
#       era5_dolomites_daily_*.csv
#
# KIMENET:
#
#   data/processed/historical/
#       silver_era5_dolomites_daily_1976_2025.parquet
#
#
# BRONZE:
#   Az eredeti GEE CSV-k változatlanok maradnak.
#
# SILVER:
#   - 50 év összefűzése
#   - adattípusok egységesítése
#   - dátumdimenziók hozzáadása
#   - apró negatív precipitation -> 0.0 mm
#   - rendezés
#   - teljes minőségellenőrzés
#
# ------------------------------------------------------------

from pathlib import Path

import argparse
import calendar

import pandas as pd


# ------------------------------------------------------------
# 1. ALAPBEÁLLÍTÁSOK
# ------------------------------------------------------------

DEFAULT_START_YEAR = 1976
DEFAULT_END_YEAR = 2025

EXPECTED_GRID_POINTS = 50
EXPECTED_HOURS_PER_DAY = 24

PRECIPITATION_TOLERANCE_MM = -0.001

BRONZE_BASE_DIR = Path(
    "data/processed/gee_historical"
)

SILVER_OUTPUT_DIR = Path(
    "data/processed/historical"
)


# ------------------------------------------------------------
# 2. SILVER OSZLOPOK
# ------------------------------------------------------------

METEOROLOGICAL_COLUMNS = [
    "avg_temp_c",
    "min_temp_c",
    "max_temp_c",
    "daily_precipitation_mm",
    "avg_wind_speed_10m",
    "max_wind_speed_10m",
    "avg_u10",
    "avg_v10",
    "avg_surface_pressure_pa",
]


REQUIRED_BRONZE_COLUMNS = [
    "date",
    "latitude",
    "longitude",
    *METEOROLOGICAL_COLUMNS,
    "hour_count",
]


# ------------------------------------------------------------
# 3. ARGUMENTUMOK
# ------------------------------------------------------------

def parse_arguments() -> argparse.Namespace:

    parser = argparse.ArgumentParser(
        description=(
            "GEE ERA5 historikus Silver dataset készítése."
        )
    )

    parser.add_argument(
        "--start-year",
        type=int,
        default=DEFAULT_START_YEAR,
        help="Első év. Alapértelmezés: 1976",
    )

    parser.add_argument(
        "--end-year",
        type=int,
        default=DEFAULT_END_YEAR,
        help="Utolsó év. Alapértelmezés: 2025",
    )

    return parser.parse_args()


# ------------------------------------------------------------
# 4. SEGÉDFÜGGVÉNYEK
# ------------------------------------------------------------

def get_expected_days(
    year: int,
) -> int:

    return (
        366
        if calendar.isleap(year)
        else 365
    )


def get_expected_rows(
    year: int,
) -> int:

    return (
        get_expected_days(year)
        *
        EXPECTED_GRID_POINTS
    )


def get_year_directory(
    year: int,
) -> Path:

    return (
        BRONZE_BASE_DIR
        /
        str(year)
    )


def get_year_file_pattern(
    year: int,
) -> str:

    return (
        f"era5_dolomites_daily_"
        f"{year}_01_01_to_"
        f"{year + 1}_01_01*.csv"
    )


def get_output_path(
    start_year: int,
    end_year: int,
) -> Path:

    return (
        SILVER_OUTPUT_DIR
        /
        (
            "silver_era5_dolomites_daily_"
            f"{start_year}_{end_year}.parquet"
        )
    )


# ------------------------------------------------------------
# 5. EGY ÉV BRONZE FÁJLJAINAK BETÖLTÉSE
# ------------------------------------------------------------

def load_bronze_year(
    year: int,
) -> tuple[
    pd.DataFrame,
    int,
    float | None,
]:

    year_directory = (
        get_year_directory(
            year
        )
    )

    files = sorted(
        year_directory.glob(
            get_year_file_pattern(
                year
            )
        )
    )

    if not files:

        raise FileNotFoundError(
            f"{year}: nem található Bronze CSV."
        )


    frames = []


    for file in files:

        df_part = pd.read_csv(
            file
        )

        missing_columns = [
            column
            for column
            in REQUIRED_BRONZE_COLUMNS
            if column
            not in df_part.columns
        ]

        if missing_columns:

            raise ValueError(
                f"{year}: hiányzó oszlopok "
                f"a következő fájlban:\n"
                f"{file}\n"
                f"{missing_columns}"
            )

        frames.append(
            df_part[
                REQUIRED_BRONZE_COLUMNS
            ].copy()
        )


    df = pd.concat(
        frames,
        ignore_index=True,
    )


    # --------------------------------------------------------
    # DÁTUM
    # --------------------------------------------------------

    df["date"] = pd.to_datetime(
        df["date"],
        errors="raise",
    )


    # --------------------------------------------------------
    # NUMERIKUS TÍPUSOK
    # --------------------------------------------------------

    numeric_columns = [
        "latitude",
        "longitude",
        *METEOROLOGICAL_COLUMNS,
        "hour_count",
    ]


    for column in numeric_columns:

        df[column] = pd.to_numeric(
            df[column],
            errors="raise",
        )


    # --------------------------------------------------------
    # NEGATÍV CSAPADÉK ELLENŐRZÉSE
    # --------------------------------------------------------

    significant_negative = (
        df[
            "daily_precipitation_mm"
        ]
        <
        PRECIPITATION_TOLERANCE_MM
    )


    if significant_negative.any():

        minimum = (
            df[
                "daily_precipitation_mm"
            ]
            .min()
        )

        raise ValueError(
            f"{year}: érdemi negatív "
            "csapadékérték található. "
            f"Minimum: {minimum:.12f} mm"
        )


    # --------------------------------------------------------
    # APRÓ NUMERIKUS ZAJ
    # --------------------------------------------------------

    negative_mask = (
        df[
            "daily_precipitation_mm"
        ]
        < 0
    )


    negative_count = int(
        negative_mask.sum()
    )


    minimum_negative = None


    if negative_count > 0:

        minimum_negative = float(
            df.loc[
                negative_mask,
                "daily_precipitation_mm",
            ]
            .min()
        )


        # SILVER CLEANING:
        #
        # meteorológiailag a negatív csapadék
        # értelmetlen, ezek csak numerikus zajok.

        df.loc[
            negative_mask,
            "daily_precipitation_mm",
        ] = 0.0


    # --------------------------------------------------------
    # IDŐDIMENZIÓK
    # --------------------------------------------------------

    df["year"] = (
        df["date"]
        .dt.year
        .astype("int16")
    )


    df["month"] = (
        df["date"]
        .dt.month
        .astype("int8")
    )


    df["day"] = (
        df["date"]
        .dt.day
        .astype("int8")
    )


    df["day_of_year"] = (
        df["date"]
        .dt.dayofyear
        .astype("int16")
    )


    # --------------------------------------------------------
    # HOUR COUNT
    # --------------------------------------------------------

    df["hour_count"] = (
        df["hour_count"]
        .astype("int8")
    )


    return (
        df,
        negative_count,
        minimum_negative,
    )


# ------------------------------------------------------------
# 6. EGY ÉV VALIDÁLÁSA
# ------------------------------------------------------------

def validate_year(
    df: pd.DataFrame,
    year: int,
) -> None:

    expected_days = (
        get_expected_days(
            year
        )
    )

    expected_rows = (
        get_expected_rows(
            year
        )
    )


    # --------------------------------------------------------
    # REKORDSZÁM
    # --------------------------------------------------------

    if len(df) != expected_rows:

        raise ValueError(
            f"{year}: hibás rekordszám: "
            f"{len(df):,}; "
            f"várt: {expected_rows:,}"
        )


    # --------------------------------------------------------
    # DÁTUMOK
    # --------------------------------------------------------

    if df["date"].nunique() != expected_days:

        raise ValueError(
            f"{year}: hibás napszám."
        )


    if (
        df["date"].min()
        !=
        pd.Timestamp(
            f"{year}-01-01"
        )
    ):

        raise ValueError(
            f"{year}: hibás első dátum."
        )


    if (
        df["date"].max()
        !=
        pd.Timestamp(
            f"{year}-12-31"
        )
    ):

        raise ValueError(
            f"{year}: hibás utolsó dátum."
        )


    # --------------------------------------------------------
    # YEAR COLUMN
    # --------------------------------------------------------

    if not (
        df["year"]
        ==
        year
    ).all():

        raise ValueError(
            f"{year}: hibás year mező."
        )


    # --------------------------------------------------------
    # RÁCSPONTOK
    # --------------------------------------------------------

    grid_points = (
        df[
            [
                "latitude",
                "longitude",
            ]
        ]
        .drop_duplicates()
        .shape[0]
    )


    if grid_points != EXPECTED_GRID_POINTS:

        raise ValueError(
            f"{year}: hibás rácspontszám: "
            f"{grid_points}"
        )


    # --------------------------------------------------------
    # 50 REKORD / NAP
    # --------------------------------------------------------

    rows_per_day = (
        df
        .groupby(
            "date"
        )
        .size()
    )


    if not (
        rows_per_day
        ==
        EXPECTED_GRID_POINTS
    ).all():

        raise ValueError(
            f"{year}: nem minden nap "
            "tartalmaz 50 rácspontot."
        )


    # --------------------------------------------------------
    # 24 ÓRA
    # --------------------------------------------------------

    if not (
        df["hour_count"]
        ==
        EXPECTED_HOURS_PER_DAY
    ).all():

        raise ValueError(
            f"{year}: nem minden rekord "
            "24 órából készült."
        )


    # --------------------------------------------------------
    # DUPLIKÁCIÓ
    # --------------------------------------------------------

    duplicate_count = (
        df
        .duplicated(
            subset=[
                "date",
                "latitude",
                "longitude",
            ]
        )
        .sum()
    )


    if duplicate_count > 0:

        raise ValueError(
            f"{year}: "
            f"{duplicate_count:,} "
            "duplikált rekord."
        )


    # --------------------------------------------------------
    # HIÁNYZÓ ÉRTÉKEK
    # --------------------------------------------------------

    missing_values = (
        df
        .isna()
        .sum()
        .sum()
    )


    if missing_values > 0:

        raise ValueError(
            f"{year}: "
            f"{missing_values:,} "
            "hiányzó érték."
        )


    # --------------------------------------------------------
    # CSAPADÉK
    # --------------------------------------------------------

    if (
        df[
            "daily_precipitation_mm"
        ]
        < 0
    ).any():

        raise ValueError(
            f"{year}: Silverben negatív "
            "csapadék maradt."
        )


    # --------------------------------------------------------
    # SZÉLSEBESSÉG
    # --------------------------------------------------------

    if (
        df[
            "avg_wind_speed_10m"
        ]
        < 0
    ).any():

        raise ValueError(
            f"{year}: negatív átlagos "
            "szélsebesség."
        )


    if (
        df[
            "max_wind_speed_10m"
        ]
        < 0
    ).any():

        raise ValueError(
            f"{year}: negatív maximum "
            "szélsebesség."
        )


    # --------------------------------------------------------
    # HŐMÉRSÉKLET LOGIKA
    # --------------------------------------------------------

    invalid_temperature = (
        (
            df["min_temp_c"]
            >
            df["avg_temp_c"]
        )
        |
        (
            df["avg_temp_c"]
            >
            df["max_temp_c"]
        )
    )


    if invalid_temperature.any():

        raise ValueError(
            f"{year}: hibás "
            "min/avg/max hőmérsékleti sorrend."
        )


    # --------------------------------------------------------
    # LÉGNYOMÁS
    # --------------------------------------------------------

    if (
        df[
            "avg_surface_pressure_pa"
        ]
        <= 0
    ).any():

        raise ValueError(
            f"{year}: hibás felszíni légnyomás."
        )


# ------------------------------------------------------------
# 7. TELJES 50 ÉVES SILVER VALIDÁCIÓ
# ------------------------------------------------------------

def validate_full_silver(
    df: pd.DataFrame,
    start_year: int,
    end_year: int,
) -> None:

    years = range(
        start_year,
        end_year + 1,
    )


    expected_days = sum(
        get_expected_days(
            year
        )
        for year
        in years
    )


    expected_rows = (
        expected_days
        *
        EXPECTED_GRID_POINTS
    )


    # --------------------------------------------------------
    # TELJES REKORDSZÁM
    # --------------------------------------------------------

    if len(df) != expected_rows:

        raise ValueError(
            "Hibás teljes Silver rekordszám: "
            f"{len(df):,}; "
            f"várt: {expected_rows:,}"
        )


    # --------------------------------------------------------
    # NAPOK
    # --------------------------------------------------------

    unique_days = (
        df["date"]
        .nunique()
    )


    if unique_days != expected_days:

        raise ValueError(
            "Hibás teljes napszám: "
            f"{unique_days:,}; "
            f"várt: {expected_days:,}"
        )


    # --------------------------------------------------------
    # ÉVEK
    # --------------------------------------------------------

    unique_years = (
        df["year"]
        .nunique()
    )


    expected_year_count = (
        end_year
        -
        start_year
        +
        1
    )


    if unique_years != expected_year_count:

        raise ValueError(
            f"Hibás évszám: "
            f"{unique_years}; "
            f"várt: {expected_year_count}"
        )


    # --------------------------------------------------------
    # DÁTUMTARTOMÁNY
    # --------------------------------------------------------

    if (
        df["date"].min()
        !=
        pd.Timestamp(
            f"{start_year}-01-01"
        )
    ):

        raise ValueError(
            "Hibás teljes kezdődátum."
        )


    if (
        df["date"].max()
        !=
        pd.Timestamp(
            f"{end_year}-12-31"
        )
    ):

        raise ValueError(
            "Hibás teljes záródátum."
        )


    # --------------------------------------------------------
    # RÁCSPONTOK
    # --------------------------------------------------------

    grid_points = (
        df[
            [
                "latitude",
                "longitude",
            ]
        ]
        .drop_duplicates()
        .shape[0]
    )


    if grid_points != EXPECTED_GRID_POINTS:

        raise ValueError(
            f"Hibás teljes rácspontszám: "
            f"{grid_points}"
        )


    # --------------------------------------------------------
    # DUPLIKÁCIÓ
    # --------------------------------------------------------

    duplicate_count = (
        df
        .duplicated(
            subset=[
                "date",
                "latitude",
                "longitude",
            ]
        )
        .sum()
    )


    if duplicate_count > 0:

        raise ValueError(
            f"{duplicate_count:,} "
            "duplikált rekord "
            "a teljes Silverben."
        )


    # --------------------------------------------------------
    # 50 RÁCSPONT / NAP
    # --------------------------------------------------------

    rows_per_day = (
        df
        .groupby(
            "date"
        )
        .size()
    )


    if not (
        rows_per_day
        ==
        EXPECTED_GRID_POINTS
    ).all():

        raise ValueError(
            "Nem minden nap tartalmaz "
            "pontosan 50 rekordot."
        )


    # --------------------------------------------------------
    # HIÁNYZÓ ÉRTÉKEK
    # --------------------------------------------------------

    missing_values = (
        df
        .isna()
        .sum()
        .sum()
    )


    if missing_values > 0:

        raise ValueError(
            f"{missing_values:,} "
            "hiányzó érték található "
            "a teljes Silverben."
        )


# ------------------------------------------------------------
# 8. MAIN
# ------------------------------------------------------------

def main() -> None:

    args = parse_arguments()

    start_year = args.start_year
    end_year = args.end_year


    if end_year < start_year:

        raise ValueError(
            "Az end-year nem lehet kisebb "
            "a start-year értékénél."
        )


    years = list(
        range(
            start_year,
            end_year + 1,
        )
    )


    total_years = len(
        years
    )


    expected_days = sum(
        get_expected_days(
            year
        )
        for year
        in years
    )


    expected_rows = (
        expected_days
        *
        EXPECTED_GRID_POINTS
    )


    output_path = (
        get_output_path(
            start_year,
            end_year,
        )
    )


    print()

    print(
        "============================================"
    )

    print(
        "GEE ERA5 HISTORIKUS SILVER DATASET"
    )

    print(
        "============================================"
    )

    print(
        f"Időszak: "
        f"{start_year}–{end_year}"
    )

    print(
        f"Évek: "
        f"{total_years}"
    )

    print(
        f"Napok: "
        f"{expected_days:,}"
    )

    print(
        f"Várt rekordok: "
        f"{expected_rows:,}"
    )

    print(
        "============================================"
    )

    print()


    silver_frames = []

    total_cleaned_precipitation = 0


    # --------------------------------------------------------
    # ÉVEK BETÖLTÉSE
    # --------------------------------------------------------

    for index, year in enumerate(
        years,
        start=1,
    ):

        (
            year_df,
            cleaned_precipitation,
            minimum_negative,
        ) = load_bronze_year(
            year
        )


        validate_year(
            year_df,
            year,
        )


        total_cleaned_precipitation += (
            cleaned_precipitation
        )


        silver_frames.append(
            year_df
        )


        percentage = (
            index
            /
            total_years
            *
            100.0
        )


        message = (
            f"[{index:02d}/{total_years:02d} | "
            f"{percentage:5.1f}%] "
            f"{year} ✅ "
            f"{len(year_df):,} rekord"
        )


        if cleaned_precipitation > 0:

            message += (
                f" | precip->0: "
                f"{cleaned_precipitation:,}"
            )


            if minimum_negative is not None:

                message += (
                    f" | min: "
                    f"{minimum_negative:.12f} mm"
                )


        print(
            message,
            flush=True,
        )


    # --------------------------------------------------------
    # ÖSSZEFŰZÉS
    # --------------------------------------------------------

    print()

    print(
        "50 éves dataset összefűzése..."
    )


    silver_df = pd.concat(
        silver_frames,
        ignore_index=True,
    )


    # --------------------------------------------------------
    # OSZLOPSORREND
    # --------------------------------------------------------

    silver_columns = [
        "date",
        "year",
        "month",
        "day",
        "day_of_year",
        "latitude",
        "longitude",
        "avg_temp_c",
        "min_temp_c",
        "max_temp_c",
        "daily_precipitation_mm",
        "avg_wind_speed_10m",
        "max_wind_speed_10m",
        "avg_u10",
        "avg_v10",
        "avg_surface_pressure_pa",
        "hour_count",
    ]


    silver_df = (
        silver_df[
            silver_columns
        ]
        .sort_values(
            by=[
                "date",
                "latitude",
                "longitude",
            ]
        )
        .reset_index(
            drop=True
        )
    )


    # --------------------------------------------------------
    # TELJES VALIDÁCIÓ
    # --------------------------------------------------------

    print(
        "Teljes Silver validálása..."
    )


    validate_full_silver(
        silver_df,
        start_year,
        end_year,
    )


    # --------------------------------------------------------
    # MENTÉS
    # --------------------------------------------------------

    SILVER_OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    print(
        "Parquet mentése..."
    )


    silver_df.to_parquet(
        output_path,
        index=False,
        compression="snappy",
    )


    # --------------------------------------------------------
    # FÁJLMÉRET
    # --------------------------------------------------------

    file_size_mb = (
        output_path.stat().st_size
        /
        1024
        /
        1024
    )


    # --------------------------------------------------------
    # VÉGSŐ EREDMÉNY
    # --------------------------------------------------------

    print()

    print(
        "============================================"
    )

    print(
        "HISTORIKUS SILVER ELKÉSZÜLT ✅"
    )

    print(
        "============================================"
    )

    print(
        f"Időszak: "
        f"{start_year}–{end_year}"
    )

    print(
        f"Évek száma: "
        f"{silver_df['year'].nunique()}"
    )

    print(
        f"Napok száma: "
        f"{silver_df['date'].nunique():,}"
    )

    print(
        f"Rácspontok száma: "
        f"{silver_df[['latitude', 'longitude']].drop_duplicates().shape[0]}"
    )

    print(
        f"Silver rekordok: "
        f"{len(silver_df):,}"
    )

    print(
        f"Első dátum: "
        f"{silver_df['date'].min().date()}"
    )

    print(
        f"Utolsó dátum: "
        f"{silver_df['date'].max().date()}"
    )

    print(
        "0-ra normalizált apró negatív "
        f"csapadékértékek: "
        f"{total_cleaned_precipitation:,}"
    )

    print(
        f"Parquet méret: "
        f"{file_size_mb:.2f} MB"
    )

    print(
        f"Kimenet: "
        f"{output_path}"
    )

    print(
        "============================================"
    )


# ------------------------------------------------------------
# 9. INDÍTÁS
# ------------------------------------------------------------

if __name__ == "__main__":
    main()