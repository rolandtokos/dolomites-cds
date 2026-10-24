"""
ERA5 ↔ MeteoTrentino validáció inputjainak ellenőrzése
=======================================================

Cél
---
A tényleges station-validation pipeline megírása előtt
ellenőrizzük a bemeneti fájlok valódi sémáját.

Vizsgált inputok:

1. ERA5 historical Silver:
   data/processed/historical/
   silver_era5_dolomites_daily_1976_2025.parquet

2. A három kiválasztott MeteoTrentino állomás napi
   coverage fájlja:

   T0179 / Tione
   T0032 / Lavarone
   T0103 / Passo Rolle

A script csak olvas és diagnosztikai információt ír ki.
Nem módosít semmilyen adatot.
"""

from pathlib import Path

import pandas as pd


# ============================================================
# 1. INPUTOK
# ============================================================

ERA5_FILE = Path(
    "data/processed/historical/"
    "silver_era5_dolomites_daily_1976_2025.parquet"
)


STATION_DIR = Path(
    "data/processed/analytics/stations/"
    "meteotrentino/coverage_daily"
)


SELECTED_STATIONS = {
    "T0179": "Tione",
    "T0032": "Lavarone",
    "T0103": "Passo Rolle",
}


# ============================================================
# 2. DATAFRAME KIÍRÁSI SEGÉD
# ============================================================

def inspect_dataframe(
    name: str,
    dataframe: pd.DataFrame,
) -> None:
    """
    Kiírja egy DataFrame fő strukturális jellemzőit.

    Megmutatjuk:
    - sor- és oszlopszámot;
    - oszlopneveket;
    - adattípusokat;
    - az első 5 sort.
    """

    print()

    print(
        "============================================================"
    )

    print(
        name
    )

    print(
        "============================================================"
    )


    print(
        f"Sorok: {len(dataframe):,}"
    )


    print(
        f"Oszlopok: {len(dataframe.columns)}"
    )


    print()

    print(
        "OSZLOPNEVEK:"
    )


    for column in dataframe.columns:

        print(
            f"  - {column}"
        )


    print()

    print(
        "ADATTÍPUSOK:"
    )


    print(
        dataframe.dtypes.to_string()
    )


    print()

    print(
        "ELSŐ 5 SOR:"
    )


    print(
        dataframe.head().to_string(
            index=False
        )
    )


# ============================================================
# 3. ERA5 SILVER
# ============================================================

def inspect_era5() -> None:
    """
    Beolvassa és ellenőrzi a teljes historical ERA5 Silver
    fájl sémáját.

    A teljes fájlt nem elemezzük még; most csak azt akarjuk
    tudni, mely oszlopokkal dolgozhat a validation pipeline.
    """

    if not ERA5_FILE.exists():

        raise FileNotFoundError(
            f"Nem található ERA5 input: {ERA5_FILE}"
        )


    dataframe = pd.read_parquet(
        ERA5_FILE
    )


    inspect_dataframe(
        "ERA5 HISTORICAL SILVER",
        dataframe,
    )


# ============================================================
# 4. METEOTRENTINO ÁLLOMÁSOK
# ============================================================

def inspect_stations() -> None:
    """
    Beolvassa a három kiválasztott MeteoTrentino állomás
    napi coverage fájlját.

    Ellenőrizzük, hogy rendelkezésre állnak-e a későbbi
    validációhoz szükséges mezők:

    - observation_date
    - temperature_mean_c
    - precipitation_mm
    - quality / usable flag-ek
    """

    for station_id, station_name in (
        SELECTED_STATIONS.items()
    ):

        station_file = (
            STATION_DIR
            /
            f"{station_id}_coverage_2010_2025.csv"
        )


        if not station_file.exists():

            raise FileNotFoundError(
                f"Nem található station input: "
                f"{station_file}"
            )


        dataframe = pd.read_csv(
            station_file
        )


        inspect_dataframe(
            (
                f"METEOTRENTINO "
                f"{station_id} / {station_name}"
            ),
            dataframe,
        )


# ============================================================
# 5. FŐPROGRAM
# ============================================================

def main() -> None:
    """
    Lefuttatja az ERA5 és station inputok
    schema-inspection lépését.
    """

    print()

    print(
        "============================================================"
    )

    print(
        "STATION VALIDATION INPUT INSPECTION"
    )

    print(
        "============================================================"
    )


    inspect_era5()


    inspect_stations()


    print()

    print(
        "============================================================"
    )

    print(
        "INPUT INSPECTION BEFEJEZVE ✅"
    )

    print(
        "============================================================"
    )


if __name__ == "__main__":

    main()