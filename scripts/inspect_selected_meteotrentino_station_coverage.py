"""
A kiválasztott MeteoTrentino állomások coverage-vizsgálata
===========================================================

Cél
---
A station-selection coverage scan után három állomást
választottunk ki a Trentino tartomány ERA5-validációjához:

LOW:
    T0179 / Tione
    533 m

MID:
    T0032 / Lavarone
    1155 m

HIGH:
    T0103 / Passo Rolle
    2012 m

Ez a script már NEM tölt le új adatot.

A korábban elkészített éves és napi coverage fájlokat
vizsgálja meg részletesebben.

A cél annak ellenőrzése, hogy:

- mely években van gyengébb coverage;
- van-e problémás teljes év;
- pontosan mikor vannak a hosszabb adathiányok;
- a hiány hőmérsékletből, csapadékból vagy mindkettőből ered-e.

Ez az utolsó quality-control lépés a tényleges
station ↔ ERA5 validáció előtt.
"""

from pathlib import Path

import pandas as pd


# ============================================================
# 1. KIVÁLASZTOTT ÁLLOMÁSOK
# ============================================================

SELECTED_STATIONS = {
    "T0179": "Tione",
    "T0032": "Lavarone",
    "T0103": "Passo Rolle",
}


# ============================================================
# 2. INPUTOK
# ============================================================

BASE_DIR = Path(
    "data/processed/analytics/stations/meteotrentino"
)


YEARLY_FILE = (
    BASE_DIR
    /
    "station_coverage_by_year_2010_2025.csv"
)


DAILY_DIR = (
    BASE_DIR
    /
    "coverage_daily"
)


# ============================================================
# 3. HIÁNYZÓ SZAKASZOK FELISMERÉSE
# ============================================================

def find_missing_streaks(
    dataframe: pd.DataFrame,
    usable_column: str,
) -> pd.DataFrame:
    """
    Megkeresi az egymást követő nem használható
    napokból álló szakaszokat.

    Visszaadja:

        start_date
        end_date
        days
    """

    data = dataframe[
        [
            "observation_date",
            usable_column,
        ]
    ].copy()


    data[
        "observation_date"
    ] = pd.to_datetime(
        data[
            "observation_date"
        ]
    )


    data = data.sort_values(
        "observation_date"
    ).reset_index(
        drop=True
    )


    missing = (
        ~data[
            usable_column
        ].astype(
            bool
        )
    )


    # Új csoport indul, amikor a missing állapot változik.
    groups = (
        missing
        !=
        missing.shift()
    ).cumsum()


    records = []


    for _, group in data.groupby(
        groups
    ):

        if bool(
            group[
                usable_column
            ].iloc[0]
        ):

            continue


        records.append(
            {
                "start_date": (
                    group[
                        "observation_date"
                    ].min()
                ),

                "end_date": (
                    group[
                        "observation_date"
                    ].max()
                ),

                "days": (
                    len(
                        group
                    )
                ),
            }
        )


    result = pd.DataFrame(
        records
    )


    if not result.empty:

        result = result.sort_values(
            "days",
            ascending=False,
        ).reset_index(
            drop=True
        )


    return result


# ============================================================
# 4. ÉVES COVERAGE
# ============================================================

def inspect_yearly_coverage(
    station_id: str,
    station_name: str,
    yearly: pd.DataFrame,
) -> None:
    """
    Kiírja az állomás éves completeness értékeit.
    """

    station_yearly = yearly[
        yearly[
            "station_id"
        ]
        ==
        station_id
    ].copy()


    print()

    print(
        "------------------------------------------------------------"
    )

    print(
        f"{station_id} / {station_name} – éves coverage"
    )

    print(
        "------------------------------------------------------------"
    )


    columns = [
        "year",
        "temperature_completeness_pct",
        "precipitation_completeness_pct",
        "joint_completeness_pct",
    ]


    print(
        station_yearly[
            columns
        ].to_string(
            index=False
        )
    )


    # A 95% alatti éveket külön kiemeljük.
    problematic = station_yearly[
        station_yearly[
            "joint_completeness_pct"
        ]
        <
        95.0
    ]


    print()

    print(
        "95% alatti joint coverage évek:"
    )


    if problematic.empty:

        print(
            "  nincs ✅"
        )


    else:

        print(
            problematic[
                [
                    "year",
                    "joint_completeness_pct",
                ]
            ].to_string(
                index=False
            )
        )


# ============================================================
# 5. NAPI COVERAGE
# ============================================================

def inspect_daily_coverage(
    station_id: str,
    station_name: str,
) -> None:
    """
    Megvizsgálja a station napi coverage fájlját és
    megkeresi a leghosszabb hiányzó időszakokat.
    """

    daily_file = (
        DAILY_DIR
        /
        f"{station_id}_coverage_2010_2025.csv"
    )


    if not daily_file.exists():

        raise FileNotFoundError(
            f"Nem található: {daily_file}"
        )


    dataframe = pd.read_csv(
        daily_file,
        parse_dates=[
            "observation_date"
        ],
    )


    print()

    print(
        "------------------------------------------------------------"
    )

    print(
        f"{station_id} / {station_name} – hiányzó szakaszok"
    )

    print(
        "------------------------------------------------------------"
    )


    variables = [
        (
            "temperature_usable",
            "HŐMÉRSÉKLET",
        ),

        (
            "precipitation_usable",
            "CSAPADÉK",
        ),

        (
            "joint_usable",
            "JOINT",
        ),
    ]


    for column, label in variables:

        streaks = find_missing_streaks(
            dataframe,
            column,
        )


        print()

        print(
            f"{label} – 10 leghosszabb gap:"
        )


        if streaks.empty:

            print(
                "  nincs hiányzó szakasz ✅"
            )


            continue


        print(
            streaks.head(
                10
            ).to_string(
                index=False
            )
        )


# ============================================================
# 6. FŐPROGRAM
# ============================================================

def main() -> None:
    """
    Lefuttatja a három kiválasztott állomás részletes
    coverage quality-control vizsgálatát.
    """

    print()

    print(
        "============================================================"
    )

    print(
        "KIVÁLASZTOTT METEOTRENTINO ÁLLOMÁSOK QC"
    )

    print(
        "============================================================"
    )


    yearly = pd.read_csv(
        YEARLY_FILE
    )


    for station_id, station_name in (
        SELECTED_STATIONS.items()
    ):

        print()

        print(
            "============================================================"
        )

        print(
            f"{station_id} / {station_name}"
        )

        print(
            "============================================================"
        )


        inspect_yearly_coverage(
            station_id,
            station_name,
            yearly,
        )


        inspect_daily_coverage(
            station_id,
            station_name,
        )


    print()

    print(
        "============================================================"
    )

    print(
        "SELECTED STATION QC BEFEJEZVE ✅"
    )

    print(
        "============================================================"
    )


if __name__ == "__main__":

    main()