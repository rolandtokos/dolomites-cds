from pathlib import Path

import numpy as np
import pandas as pd


GEE_FILE = Path(
    "data/processed/gee_historical/2025/"
    "era5_dolomites_daily_2025_01_01_to_2026_01_01.csv"
)

CDS_FILE = Path(
    "data/processed/yearly/"
    "gold_era5_dolomites_daily_grid_2025.parquet"
)

OUTPUT_DIR = Path(
    "reports/validation"
)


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


print("============================================")
print("TELJES 2025 GEE ↔ CDS GOLD VALIDÁCIÓ")
print("============================================")


gee = pd.read_csv(
    GEE_FILE
)

cds = pd.read_parquet(
    CDS_FILE
)


gee["date"] = pd.to_datetime(
    gee["date"]
)

cds["date"] = pd.to_datetime(
    cds["date"]
)


for dataframe in [gee, cds]:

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


metric_columns = [
    item[0]
    for item in METRICS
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


comparison = pd.merge(
    cds_compare,
    gee_compare,
    on=[
        "date",
        "latitude",
        "longitude",
    ],
    how="outer",
    validate="one_to_one",
    indicator=True,
)


print()
print("Merge állapot:")

print(
    comparison["_merge"]
    .value_counts()
)


if not (
    comparison["_merge"] == "both"
).all():

    raise ValueError(
        "Nem minden GEE és CDS rekord kapcsolódott össze."
    )


comparison = (
    comparison
    .drop(
        columns="_merge"
    )
)


print()
print(
    f"Összekapcsolt rekordok: "
    f"{len(comparison):,}"
)


if len(comparison) != 18250:

    raise ValueError(
        "A teljes 2025-ös összehasonlítás "
        "nem 18 250 rekordot tartalmaz."
    )


# ------------------------------------------------------------
# TELJES ÉVES METRIKÁK
# ------------------------------------------------------------

summary_rows = []


print()
print("============================================")
print("TELJES ÉVES VALIDÁCIÓS STATISZTIKÁK")
print("============================================")


for (
    column,
    name,
    unit,
) in METRICS:

    cds_column = f"cds_{column}"
    gee_column = f"gee_{column}"
    diff_column = f"diff_{column}"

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

    diff = (
        comparison[
            diff_column
        ]
        .to_numpy(
            dtype=float
        )
    )

    mae = float(
        np.mean(
            np.abs(diff)
        )
    )

    rmse = float(
        np.sqrt(
            np.mean(
                np.square(diff)
            )
        )
    )

    bias = float(
        np.mean(diff)
    )

    max_abs = float(
        np.max(
            np.abs(diff)
        )
    )

    correlation = float(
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
# NAPONKÉNTI METRIKÁK
# ------------------------------------------------------------

daily_rows = []


for day, group in comparison.groupby(
    "date",
    sort=True,
):

    row = {
        "date": day
    }


    for (
        column,
        name,
        unit,
    ) in METRICS:

        diff = (
            group[
                f"diff_{column}"
            ]
            .to_numpy(
                dtype=float
            )
        )


        row[
            f"{column}_mae"
        ] = float(
            np.mean(
                np.abs(diff)
            )
        )


        row[
            f"{column}_rmse"
        ] = float(
            np.sqrt(
                np.mean(
                    np.square(diff)
                )
            )
        )


        row[
            f"{column}_bias"
        ] = float(
            np.mean(diff)
        )


        row[
            f"{column}_max_abs"
        ] = float(
            np.max(
                np.abs(diff)
            )
        )


    daily_rows.append(
        row
    )


daily = pd.DataFrame(
    daily_rows
)


# ------------------------------------------------------------
# LEGNAGYOBB NAPI ELTÉRÉSEK
# ------------------------------------------------------------

print()
print("============================================")
print("TOP 10 NAP ÁTLAGHŐMÉRSÉKLET MAE SZERINT")
print("============================================")

print(
    daily[
        [
            "date",
            "avg_temp_c_mae",
            "avg_temp_c_rmse",
            "avg_temp_c_max_abs",
        ]
    ]
    .sort_values(
        "avg_temp_c_mae",
        ascending=False,
    )
    .head(10)
    .to_string(
        index=False
    )
)


print()
print("============================================")
print("TOP 10 NAP CSAPADÉK MAE SZERINT")
print("============================================")

print(
    daily[
        [
            "date",
            "daily_precipitation_mm_mae",
            "daily_precipitation_mm_rmse",
            "daily_precipitation_mm_max_abs",
        ]
    ]
    .sort_values(
        "daily_precipitation_mm_mae",
        ascending=False,
    )
    .head(10)
    .to_string(
        index=False
    )
)


# ------------------------------------------------------------
# JANUÁR ELEJE VS AZ ÉV TÖBBI RÉSZE
# ------------------------------------------------------------

early_january = daily[
    (
        daily["date"]
        >= pd.Timestamp(
            "2025-01-01"
        )
    )
    &
    (
        daily["date"]
        <= pd.Timestamp(
            "2025-01-04"
        )
    )
]


rest_of_year = daily[
    daily["date"]
    >= pd.Timestamp(
        "2025-01-05"
    )
]


print()
print("============================================")
print("JANUÁR 1–4 VS JANUÁR 5–DECEMBER 31")
print("============================================")

print(
    "Átlaghőmérséklet napi MAE "
    "átlaga 2025-01-01–04:"
)

print(
    f"  "
    f"{early_january['avg_temp_c_mae'].mean():.8f} °C"
)

print(
    "Átlaghőmérséklet napi MAE "
    "átlaga 2025-01-05–12-31:"
)

print(
    f"  "
    f"{rest_of_year['avg_temp_c_mae'].mean():.8f} °C"
)


# ------------------------------------------------------------
# MENTÉS
# ------------------------------------------------------------

OUTPUT_DIR.mkdir(
    parents=True,
    exist_ok=True,
)


comparison_file = (
    OUTPUT_DIR
    /
    "gee_historical_vs_cds_2025_full.csv"
)


summary_file = (
    OUTPUT_DIR
    /
    "gee_historical_vs_cds_2025_summary.csv"
)


daily_file = (
    OUTPUT_DIR
    /
    "gee_historical_vs_cds_2025_daily_metrics.csv"
)


comparison.to_csv(
    comparison_file,
    index=False,
)


pd.DataFrame(
    summary_rows
).to_csv(
    summary_file,
    index=False,
)


daily.to_csv(
    daily_file,
    index=False,
)


print()
print("============================================")
print("TELJES 2025 VALIDÁCIÓ BEFEJEZVE")
print("============================================")

print(
    f"Részletes összehasonlítás: "
    f"{comparison_file}"
)

print(
    f"Éves összefoglaló: "
    f"{summary_file}"
)

print(
    f"Napi metrikák: "
    f"{daily_file}"
)