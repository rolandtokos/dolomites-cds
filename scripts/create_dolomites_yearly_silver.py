# ------------------------------------------------------------
# ERA5 ÉVES SILVER DATASET KÉSZÍTÉSE
# TELJES DOLOMITOK RÉGIÓ – PARAMÉTEREZHETŐ ÉV
# ------------------------------------------------------------
#
# Példa:
#
#   python scripts/create_dolomites_yearly_silver.py --year 1976
#
# Bemenet:
#
#   era5_monthly_dolomites/
#       1976_01/
#           data_stream-oper_stepType-instant.nc
#           data_stream-oper_stepType-accum.nc
#       ...
#       1976_12/
#
# Kimenet:
#
#   data/processed/yearly/
#       silver_era5_dolomites_hourly_grid_1976.parquet
#
# A script:
#   - feldolgozza az adott év 12 hónapját,
#   - Kelvinből Celsius-fokot számol,
#   - méterből milliméter csapadékot számol,
#   - kiszámítja a 10 m-es szélsebességet,
#   - éves Silver Parquet datasetet készít,
#   - validálja az elkészült adatokat.
# ------------------------------------------------------------

from pathlib import Path
import argparse
import calendar

import numpy as np
import pandas as pd
import xarray as xr
from tqdm import tqdm


# ------------------------------------------------------------
# 1. ALAPBEÁLLÍTÁSOK
# ------------------------------------------------------------

# A teljes Dolomitok havi NetCDF adatainak gyökérmappája.
MONTHLY_DIR = Path(
    "era5_monthly_dolomites"
)


# Feldolgozott éves adatok célmappája.
YEARLY_OUTPUT_DIR = Path(
    "data/processed/yearly"
)


# A jelenlegi Dolomitok bounding box
# 5 latitude × 10 longitude = 50 ERA5 rácspont.
EXPECTED_GRID_POINTS = 50


# ------------------------------------------------------------
# 2. PARANCSSORI ARGUMENTUMOK
# ------------------------------------------------------------

def parse_arguments() -> argparse.Namespace:
    """
    Feldolgozza a parancssori argumentumokat.

    Kötelező argumentum:

        --year

    Példa:

        python scripts/create_dolomites_yearly_silver.py --year 1976
    """

    parser = argparse.ArgumentParser(
        description="ERA5 Dolomitok éves Silver dataset készítése"
    )

    parser.add_argument(
        "--year",
        type=int,
        required=True,
        help="A feldolgozandó év, például: 1976",
    )

    return parser.parse_args()


# ------------------------------------------------------------
# 3. KIMENETI ÚTVONAL
# ------------------------------------------------------------

def get_silver_output(
    year: int,
) -> Path:
    """
    Visszaadja az adott évhez tartozó
    Silver Parquet kimeneti útvonalat.
    """

    return (
        YEARLY_OUTPUT_DIR
        / f"silver_era5_dolomites_hourly_grid_{year}.parquet"
    )


# ------------------------------------------------------------
# 4. HAVI ERA5 ADAT FELDOLGOZÁSA
# ------------------------------------------------------------

def process_month(
    year: int,
    month: int,
) -> pd.DataFrame:
    """
    Beolvassa és Silver formátumra alakítja
    az adott év adott hónapjának ERA5 NetCDF adatait.

    Az instant és accumulated NetCDF fájlokat
    valid_time / latitude / longitude koordináták mentén
    összeilleszti.

    Ezután:

      - Kelvin -> Celsius konverzió
      - méter -> milliméter csapadékkonverzió
      - szélsebesség számítása
      - pandas DataFrame készítése
    """

    # --------------------------------------------------------
    # Havi mappa
    # --------------------------------------------------------

    # Példa:
    #
    #   era5_monthly_dolomites/1976_01/
    month_dir = (
        MONTHLY_DIR
        / f"{year}_{month:02d}"
    )


    # --------------------------------------------------------
    # NetCDF fájlok
    # --------------------------------------------------------

    instant_file = (
        month_dir
        / "data_stream-oper_stepType-instant.nc"
    )

    accum_file = (
        month_dir
        / "data_stream-oper_stepType-accum.nc"
    )


    # --------------------------------------------------------
    # Fájlok meglétének ellenőrzése
    # --------------------------------------------------------

    if not instant_file.exists():

        raise FileNotFoundError(
            f"Hiányzó instant NetCDF: "
            f"{instant_file}"
        )


    if not accum_file.exists():

        raise FileNotFoundError(
            f"Hiányzó accumulated NetCDF: "
            f"{accum_file}"
        )


    # A finally blokk miatt akkor is lezárjuk a dataseteket,
    # ha feldolgozás közben hiba történik.
    instant_ds = None
    accum_ds = None
    merged_ds = None


    try:

        # ----------------------------------------------------
        # NetCDF fájlok megnyitása
        # ----------------------------------------------------

        instant_ds = xr.open_dataset(
            instant_file,
            engine="netcdf4",
        )

        accum_ds = xr.open_dataset(
            accum_file,
            engine="netcdf4",
        )


        # ----------------------------------------------------
        # Datasetek összeillesztése
        # ----------------------------------------------------

        merged_ds = xr.merge(
            [
                instant_ds,
                accum_ds,
            ],
            compat="override",
        )


        # ----------------------------------------------------
        # DataFrame konverzió
        # ----------------------------------------------------

        df = (
            merged_ds
            .to_dataframe()
            .reset_index()
        )


        # ----------------------------------------------------
        # Kötelező ERA5 mezők ellenőrzése
        # ----------------------------------------------------

        required_columns = {
            "valid_time",
            "latitude",
            "longitude",
            "t2m",
            "sp",
            "u10",
            "v10",
            "tp",
        }


        missing_columns = (
            required_columns
            - set(df.columns)
        )


        if missing_columns:

            raise ValueError(
                "Hiányzó ERA5 mezők: "
                + ", ".join(
                    sorted(missing_columns)
                )
            )


        # ----------------------------------------------------
        # Hőmérséklet
        # Kelvin -> Celsius
        # ----------------------------------------------------

        df["t2m_c"] = (
            df["t2m"]
            - 273.15
        )


        # ----------------------------------------------------
        # Csapadék
        # méter -> milliméter
        # ----------------------------------------------------

        df["tp_mm"] = (
            df["tp"]
            * 1000.0
        )


        # ----------------------------------------------------
        # 10 méteres szélsebesség
        # sqrt(u² + v²)
        # ----------------------------------------------------

        df["wind_speed_10m"] = np.sqrt(
            df["u10"] ** 2
            + df["v10"] ** 2
        )


        # ----------------------------------------------------
        # Időbélyeg UTC normalizálása
        # ----------------------------------------------------

        df["valid_time"] = pd.to_datetime(
            df["valid_time"],
            utc=True,
        )


        # ----------------------------------------------------
        # Silver oszlopok
        # ----------------------------------------------------

        silver_columns = [
            "valid_time",
            "latitude",
            "longitude",
            "t2m_c",
            "sp",
            "u10",
            "v10",
            "wind_speed_10m",
            "tp_mm",
        ]


        df = df[
            silver_columns
        ]


        # ----------------------------------------------------
        # Rendezés
        # ----------------------------------------------------

        df = (
            df
            .sort_values(
                by=[
                    "valid_time",
                    "latitude",
                    "longitude",
                ]
            )
            .reset_index(
                drop=True
            )
        )


        return df


    finally:

        # ----------------------------------------------------
        # NetCDF fájlok lezárása
        # ----------------------------------------------------

        if merged_ds is not None:
            merged_ds.close()

        if instant_ds is not None:
            instant_ds.close()

        if accum_ds is not None:
            accum_ds.close()


# ------------------------------------------------------------
# 5. TELJES ÉVES SILVER DATASET KÉSZÍTÉSE
# ------------------------------------------------------------

def create_yearly_silver(
    year: int,
) -> pd.DataFrame:
    """
    Feldolgozza az adott év mind a 12 hónapját,
    majd egyetlen éves Silver DataFrame-be
    fűzi össze őket.
    """

    monthly_frames = []


    # --------------------------------------------------------
    # 12 hónap feldolgozása
    # --------------------------------------------------------

    for month in tqdm(
        range(1, 13),
        desc=f"ERA5 Dolomitok Silver feldolgozás – {year}",
        unit="hónap",
    ):

        month_df = process_month(
            year,
            month,
        )

        monthly_frames.append(
            month_df
        )


    # --------------------------------------------------------
    # Havi DataFrame-ek összefűzése
    # --------------------------------------------------------

    yearly_df = pd.concat(
        monthly_frames,
        ignore_index=True,
    )


    # --------------------------------------------------------
    # Végső rendezés
    # --------------------------------------------------------

    yearly_df = (
        yearly_df
        .sort_values(
            by=[
                "valid_time",
                "latitude",
                "longitude",
            ]
        )
        .reset_index(
            drop=True
        )
    )


    return yearly_df


# ------------------------------------------------------------
# 6. ÉVES SILVER DATASET VALIDÁLÁSA
# ------------------------------------------------------------

def validate_yearly_silver(
    df: pd.DataFrame,
    year: int,
) -> None:
    """
    Ellenőrzi a teljes éves Dolomitok Silver datasetet.

    Vizsgáljuk:

      - napok számát
      - rácspontok számát
      - teljes rekordszámot
      - első és utolsó időpontot
      - hiányzó értékeket
      - duplikált tér-idő rekordokat
    """

    # --------------------------------------------------------
    # Várt napok száma
    # --------------------------------------------------------

    expected_days = (
        366
        if calendar.isleap(year)
        else 365
    )


    # --------------------------------------------------------
    # Egyedi napok száma
    # --------------------------------------------------------

    unique_days = (
        df["valid_time"]
        .dt.date
        .nunique()
    )


    if unique_days != expected_days:

        raise ValueError(
            f"Hibás napszám: "
            f"{unique_days} "
            f"(várt: {expected_days})"
        )


    # --------------------------------------------------------
    # Rácspontok száma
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
            f"Hibás rácspontszám: "
            f"{grid_points} "
            f"(várt: {EXPECTED_GRID_POINTS})"
        )


    # --------------------------------------------------------
    # Várt teljes rekordszám
    # --------------------------------------------------------

    expected_rows = (
        expected_days
        * 24
        * EXPECTED_GRID_POINTS
    )


    if len(df) != expected_rows:

        raise ValueError(
            f"Hibás Silver rekordszám: "
            f"{len(df):,} "
            f"(várt: {expected_rows:,})"
        )


    # --------------------------------------------------------
    # Hiányzó értékek
    # --------------------------------------------------------

    missing_values = (
        df
        .isna()
        .sum()
        .sum()
    )


    if missing_values > 0:

        raise ValueError(
            f"A Silver dataset "
            f"{missing_values} "
            f"hiányzó értéket tartalmaz."
        )


    # --------------------------------------------------------
    # Duplikált tér-idő rekordok
    # --------------------------------------------------------

    duplicate_rows = (
        df
        .duplicated(
            subset=[
                "valid_time",
                "latitude",
                "longitude",
            ]
        )
        .sum()
    )


    if duplicate_rows > 0:

        raise ValueError(
            f"Duplikált Silver rekordok száma: "
            f"{duplicate_rows}"
        )


    # --------------------------------------------------------
    # Első időpont ellenőrzése
    # --------------------------------------------------------

    expected_start = pd.Timestamp(
        f"{year}-01-01 00:00:00",
        tz="UTC",
    )


    actual_start = (
        df["valid_time"]
        .min()
    )


    if actual_start != expected_start:

        raise ValueError(
            f"Hibás első időpont: "
            f"{actual_start} "
            f"(várt: {expected_start})"
        )


    # --------------------------------------------------------
    # Utolsó időpont ellenőrzése
    # --------------------------------------------------------

    expected_end = pd.Timestamp(
        f"{year}-12-31 23:00:00",
        tz="UTC",
    )


    actual_end = (
        df["valid_time"]
        .max()
    )


    if actual_end != expected_end:

        raise ValueError(
            f"Hibás utolsó időpont: "
            f"{actual_end} "
            f"(várt: {expected_end})"
        )


# ------------------------------------------------------------
# 7. MAIN
# ------------------------------------------------------------

def main() -> None:
    """
    A kiválasztott év teljes Dolomitok
    éves Silver pipeline-jának futtatása.
    """

    # --------------------------------------------------------
    # Argumentumok
    # --------------------------------------------------------

    args = parse_arguments()

    year = args.year


    # --------------------------------------------------------
    # Kimeneti fájl
    # --------------------------------------------------------

    silver_output = get_silver_output(
        year
    )


    # --------------------------------------------------------
    # Fejléc
    # --------------------------------------------------------

    print()
    print("============================================")
    print(
        f"ERA5 DOLOMITOK ÉVES SILVER – {year}"
    )
    print("============================================")
    print()


    # --------------------------------------------------------
    # Éves Silver elkészítése
    # --------------------------------------------------------

    yearly_df = create_yearly_silver(
        year
    )


    # --------------------------------------------------------
    # Validáció
    # --------------------------------------------------------

    validate_yearly_silver(
        yearly_df,
        year,
    )


    # --------------------------------------------------------
    # Kimeneti mappa biztosítása
    # --------------------------------------------------------

    YEARLY_OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    # --------------------------------------------------------
    # Parquet mentése
    # --------------------------------------------------------

    yearly_df.to_parquet(
        silver_output,
        index=False,
    )


    # --------------------------------------------------------
    # Összefoglaló statisztikák
    # --------------------------------------------------------

    unique_days = (
        yearly_df["valid_time"]
        .dt.date
        .nunique()
    )


    grid_points = (
        yearly_df[
            [
                "latitude",
                "longitude",
            ]
        ]
        .drop_duplicates()
        .shape[0]
    )


    # --------------------------------------------------------
    # Eredmény
    # --------------------------------------------------------

    print()
    print("============================================")
    print("DOLOMITOK ÉVES SILVER DATASET ELKÉSZÜLT")
    print("============================================")


    print(
        f"Év: "
        f"{year}"
    )


    print(
        f"Napok száma: "
        f"{unique_days:,}"
    )


    print(
        f"Rácspontok száma: "
        f"{grid_points:,}"
    )


    print(
        f"Silver sorok száma: "
        f"{len(yearly_df):,}"
    )


    print(
        f"Első időpont: "
        f"{yearly_df['valid_time'].min()}"
    )


    print(
        f"Utolsó időpont: "
        f"{yearly_df['valid_time'].max()}"
    )


    print(
        f"Kimenet: "
        f"{silver_output}"
    )


    print("============================================")
    print()


# ------------------------------------------------------------
# 8. SCRIPT BELÉPÉSI PONT
# ------------------------------------------------------------

if __name__ == "__main__":
    main()