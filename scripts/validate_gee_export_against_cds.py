from pathlib import Path

import numpy as np
import pandas as pd


GEE_FILE = Path(
    "data/processed/gee_historical_test/"
    "era5_dolomites_daily_2025_04_01_to_2025_04_04.csv"
)

CDS_FILE = Path(
    "data/processed/yearly/"
    "gold_era5_dolomites_daily_grid_2025.parquet"
)

OUTPUT_DIR = Path(
    "reports/validation"
)

START_DATE = "2025-04-01"
END_DATE = "2025-04-04"


METRICS = [
    ("avg_temp_c", "Átlaghőmérséklet", "°C"),
    ("min_temp_c", "Minimum hőmérséklet", "°C"),
    ("max_temp_c", "Maximum hőmérséklet", "°C"),
    (
        "daily_precipitation_mm",
        "Napi csapadék",
        "mm",
    ),
    (
        "avg_wind_speed_10m",
        "Átlagos szélsebesség",
        "m/s",
    ),
    (
        "max_wind_speed_10m",
        "Maximum szélsebesség",
        "m/s",
    ),
    (
        "avg_u10",
        "Átlagos U szélkomponens",
        "m/s",
    ),
    (
        "avg_v10",
        "Átlagos V szélkomponens",
        "m/s",
    ),
    (
        "avg_surface_pressure_pa",
        "Átlagos felszíni légnyomás",
        "Pa",
    ),
]


print(
    "============================================"
)

print(
    "GEE HISTORICAL EXPORT ↔ CDS GOLD VALIDÁCIÓ"
)

print(
    "============================================"
)


# ------------------------------------------------------------
# GEE EXPORT BETÖLTÉSE
# ------------------------------------------------------------

gee = pd.read_csv(
    GEE_FILE
)

gee["date"] = pd.to_datetime(
    gee["date"]
)


# ------------------------------------------------------------
# CDS GOLD BETÖLTÉSE
# ------------------------------------------------------------

cds = pd.read_parquet(
    CDS_FILE
)

cds["date"] = pd.to_datetime(
    cds["date"]
)


# ------------------------------------------------------------
# CDS IDŐSZAK SZŰRÉSE
# ------------------------------------------------------------

cds = cds[
    (
        cds["date"]
        >= pd.Timestamp(START_DATE)
    )
    &
    (
        cds["date"]
        < pd.Timestamp(END_DATE)
    )
].copy()


# ------------------------------------------------------------
# KOORDINÁTÁK NORMALIZÁLÁSA
# ------------------------------------------------------------

for dataframe in [
    gee,
    cds,
]:

    dataframe["latitude"] = (
        dataframe["latitude"]
        .astype(float)
        .round(5)
    )

    dataframe["longitude"] = (
        dataframe["longitude"]
        .astype(float)
        .round(5)
    )


print(
    f"GEE rekordok: {len(gee):,}"
)

print(
    f"CDS rekordok: {len(cds):,}"
)


# ------------------------------------------------------------
# OSZLOPOK ELŐKÉSZÍTÉSE
# ------------------------------------------------------------

metric_columns = [
    metric[0]
    for metric in METRICS
]


gee_compare = gee[
    [
        "date",
        "latitude",
        "longitude",
        *metric_columns,
    ]
].copy()


cds_compare = cds[
    [
        "date",
        "latitude",
        "longitude",
        *metric_columns,
    ]
].copy()


gee_compare = gee_compare.rename(
    columns={
        column: f"gee_{column}"
        for column in metric_columns
    }
)


cds_compare = cds_compare.rename(
    columns={
        column: f"cds_{column}"
        for column in metric_columns
    }
)


# ------------------------------------------------------------
# MERGE
# ------------------------------------------------------------

comparison = pd.merge(

    cds_compare,

    gee_compare,

    on=[
        "date",
        "latitude",
        "longitude",
    ],

    how="inner",

    validate="one_to_one",
)


print(
    f"Összekapcsolt rekordok: "
    f"{len(comparison):,}"
)


if len(comparison) != 150:

    raise ValueError(
        "Nem 150 rekord kapcsolódott össze."
    )


# ------------------------------------------------------------
# METRIKÁK
# ------------------------------------------------------------

summary_rows = []


print()

print(
    "============================================"
)

print(
    "VALIDÁCIÓS STATISZTIKÁK"
)

print(
    "============================================"
)


for (
    column,
    name,
    unit,
) in METRICS:

    cds_column = (
        f"cds_{column}"
    )

    gee_column = (
        f"gee_{column}"
    )

    diff_column = (
        f"diff_{column}"
    )


    comparison[
        diff_column
    ] = (
        comparison[
            gee_column
        ]
        -
        comparison[
            cds_column
        ]
    )


    diff = comparison[
        diff_column
    ]


    mae = (
        diff
        .abs()
        .mean()
    )


    rmse = float(
        np.sqrt(
            np.mean(
                np.square(
                    diff
                )
            )
        )
    )


    bias = (
        diff
        .mean()
    )


    max_abs = (
        diff
        .abs()
        .max()
    )


    correlation = (
        comparison[
            cds_column
        ]
        .corr(
            comparison[
                gee_column
            ]
        )
    )


    summary_rows.append(
        {
            "metric": name,
            "unit": unit,
            "mae": mae,
            "rmse": rmse,
            "bias": bias,
            "max_abs_difference": max_abs,
            "correlation": correlation,
        }
    )


    print()

    print(name)

    print(
        f"  MAE: {mae:.8f} {unit}"
    )

    print(
        f"  RMSE: {rmse:.8f} {unit}"
    )

    print(
        f"  Bias (GEE - CDS): "
        f"{bias:.8f} {unit}"
    )

    print(
        f"  Maximum abszolút eltérés: "
        f"{max_abs:.8f} {unit}"
    )

    print(
        f"  Pearson-korreláció: "
        f"{correlation:.10f}"
    )


# ------------------------------------------------------------
# EREDMÉNYEK MENTÉSE
# ------------------------------------------------------------

OUTPUT_DIR.mkdir(
    parents=True,
    exist_ok=True,
)


comparison_file = (
    OUTPUT_DIR
    /
    "historical_export_vs_cds_"
    "2025_04_01_to_2025_04_03.csv"
)


summary_file = (
    OUTPUT_DIR
    /
    "historical_export_vs_cds_"
    "2025_04_01_to_2025_04_03_summary.csv"
)


comparison.to_csv(
    comparison_file,
    index=False,
)


summary = pd.DataFrame(
    summary_rows
)


summary.to_csv(
    summary_file,
    index=False,
)


print()

print(
    "============================================"
)

print(
    "VALIDÁCIÓ BEFEJEZVE"
)

print(
    "============================================"
)

print(
    f"Részletes eredmény: {comparison_file}"
)

print(
    f"Összefoglaló: {summary_file}"
)