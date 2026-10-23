# ------------------------------------------------------------
# TELJES ÉVES FRISS CDS ↔ GOOGLE EARTH ENGINE VALIDÁCIÓ
# ------------------------------------------------------------
#
# CÉL
# ------------------------------------------------------------
#
# Ez a script egy teljes év Google Earth Engine-ből
# előállított napi ERA5 datasetét hasonlítja össze
# a Copernicus Climate Data Store-ból FRISSEN lekért
# ERA5 adatokkal.
#
#
# MIÉRT VAN ERRE SZÜKSÉG?
# ------------------------------------------------------------
#
# A szakdolgozat hosszú távú historikus feldolgozását
# GEE-re építjük:
#
#     1976–2025 = 50 teljes év
#
# A GEE gyors és jól skálázható, de tudományos
# reprodukálhatóság miatt ellenőrizni szeretnénk,
# hogy a GEE ERA5 adatai konzisztensen egyeznek-e
# a közvetlen CDS ERA5 adatokkal.
#
#
# A 2025-ös teljes évnél már megtaláltuk a
# január 1–4-i adatforrás-inkonzisztenciát.
#
# Most ugyanezt a módszert alkalmazzuk 1976-ra,
# vagy később bármely más történelmi évre.
#
#
# A FELDOLGOZÁS MENETE
# ------------------------------------------------------------
#
# 1. A CDS adatokat havonta kérjük le.
#
#    Miért havonta?
#
#    - kisebb CDS requestek
#    - stabilabb feldolgozás
#    - könnyebb újraindítás
#    - egy sikertelen hónap miatt nem kell az egész
#      évet újra letölteni
#
#
# 2. A havi CDS órás adatokat ugyanazzal a logikával
#    aggregáljuk napi szintre, mint a projekt Gold
#    datasetjénél.
#
#
# 3. Az egész év CDS daily adatait összefűzzük.
#
#
# 4. Összehasonlítjuk az éves GEE historical exporttal.
#
#
# 5. Kiszámítjuk:
#
#    - MAE
#    - RMSE
#    - Bias
#    - Maximum abszolút eltérés
#    - Pearson-korreláció
#
#
# 6. Napi hibametrikákat is készítünk, hogy
#    időben lokalizálható legyen bármilyen eltérés.
#
#
# HASZNÁLAT
# ------------------------------------------------------------
#
# 1976:
#
# python scripts/validate_gee_year_against_fresh_cds.py \
#     --year 1976
#
#
# CDS újraletöltés kényszerítése:
#
# python scripts/validate_gee_year_against_fresh_cds.py \
#     --year 1976 \
#     --refresh
#
# ------------------------------------------------------------


import argparse
import calendar
import shutil
import zipfile

from pathlib import Path

import cdsapi
import numpy as np
import pandas as pd
import xarray as xr


# ------------------------------------------------------------
# 1. CDS DATASET
# ------------------------------------------------------------

CDS_DATASET = (
    "reanalysis-era5-single-levels"
)


# ------------------------------------------------------------
# 2. DOLOMITOK VIZSGÁLATI TERÜLET
# ------------------------------------------------------------
#
# CDS area sorrend:
#
#   North
#   West
#   South
#   East
#
# Ez pontosan ugyanaz a terület,
# amelyet az egész projekt használ.
# ------------------------------------------------------------

AREA = [
    46.75,
    10.75,
    45.75,
    13.00,
]


# ------------------------------------------------------------
# 3. CDS-BŐL LEKÉRT VÁLTOZÓK
# ------------------------------------------------------------

CDS_VARIABLES = [
    "2m_temperature",
    "total_precipitation",
    "surface_pressure",
    "10m_u_component_of_wind",
    "10m_v_component_of_wind",
]


# ------------------------------------------------------------
# 4. MIND A 24 UTC ÓRA
# ------------------------------------------------------------

CDS_TIMES = [
    f"{hour:02d}:00"
    for hour in range(24)
]


# ------------------------------------------------------------
# 5. NAPI ÖSSZEHASONLÍTÁSI METRIKÁK
# ------------------------------------------------------------
#
# Ezek pontosan megfelelnek a GEE historical
# napi export oszlopainak.
# ------------------------------------------------------------

METRICS = [

    (
        "avg_temp_c",
        "Átlaghőmérséklet",
        "°C",
    ),

    (
        "min_temp_c",
        "Minimum hőmérséklet",
        "°C",
    ),

    (
        "max_temp_c",
        "Maximum hőmérséklet",
        "°C",
    ),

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


# ------------------------------------------------------------
# 6. PARANCSSORI ARGUMENTUMOK
# ------------------------------------------------------------

def parse_arguments():

    parser = argparse.ArgumentParser(
        description=(
            "Teljes éves friss CDS ↔ "
            "GEE ERA5 validáció."
        )
    )

    parser.add_argument(
        "--year",
        type=int,
        required=True,
        help=(
            "A vizsgált év, például 1976."
        ),
    )

    parser.add_argument(
        "--refresh",
        action="store_true",
        help=(
            "Minden CDS havi kontrollfájl "
            "újraletöltése."
        ),
    )

    return parser.parse_args()


# ------------------------------------------------------------
# 7. EGY HÓNAP FÁJLÚTJAI
# ------------------------------------------------------------

def month_paths(
    year,
    month,
):

    # Minden év külön könyvtárat kap.

    base = (
        Path(
            "downloads_validation/"
            "historical_yearly_cds"
        )
        /
        str(year)
    )


    stem = (
        f"fresh_cds_era5_"
        f"{year}_{month:02d}"
    )


    return (

        # CDS eredeti válasz.

        base
        /
        f"{stem}.nc",


        # Ha a CDS valójában ZIP-et küld,
        # ide csomagoljuk ki.

        base
        /
        f"{stem}_extracted",
    )


# ------------------------------------------------------------
# 8. EGY TELJES HÓNAP LETÖLTÉSE CDS-BŐL
# ------------------------------------------------------------

def download_month(
    year,
    month,
    target_file,
    refresh,
):

    target_file.parent.mkdir(
        parents=True,
        exist_ok=True,
    )


    # --------------------------------------------------------
    # CACHE
    # --------------------------------------------------------
    #
    # Ha már letöltöttük ezt a hónapot,
    # ne kérjük le újra feleslegesen.
    # --------------------------------------------------------

    if (
        target_file.exists()
        and
        not refresh
    ):

        print(
            f"Meglévő CDS havi fájl: "
            f"{target_file}"
        )

        return


    if target_file.exists():

        target_file.unlink()


    # --------------------------------------------------------
    # HÓNAP NAPJAINAK SZÁMA
    # --------------------------------------------------------
    #
    # calendar.monthrange automatikusan kezeli
    # a februárt és a szökőéveket is.
    # --------------------------------------------------------

    days_in_month = (
        calendar.monthrange(
            year,
            month,
        )[1]
    )


    days = [
        f"{day:02d}"
        for day in range(
            1,
            days_in_month + 1,
        )
    ]


    # --------------------------------------------------------
    # CDS REQUEST
    # --------------------------------------------------------

    request = {

        "product_type": [
            "reanalysis"
        ],

        "variable":
        CDS_VARIABLES,

        "year": [
            f"{year:04d}"
        ],

        "month": [
            f"{month:02d}"
        ],

        "day":
        days,

        "time":
        CDS_TIMES,

        "data_format":
        "netcdf",

        "download_format":
        "unarchived",

        "area":
        AREA,
    }


    print()

    print(
        "--------------------------------------------"
    )

    print(
        f"CDS letöltés: "
        f"{year}-{month:02d}"
    )

    print(
        "--------------------------------------------"
    )


    client = cdsapi.Client()


    result = client.retrieve(
        CDS_DATASET,
        request,
    )


    result.download(
        str(
            target_file
        )
    )


# ------------------------------------------------------------
# 9. CDS VÁLASZ ELŐKÉSZÍTÉSE
# ------------------------------------------------------------

def prepare_netcdf_files(
    download_file,
    extracted_dir,
):
    """
    A CDS bizonyos ERA5 requestek esetén több
    NetCDF fájlt tartalmazó ZIP-et küldhet.

    Ezért nem a fájl kiterjesztését nézzük,
    hanem azt, hogy ténylegesen ZIP-e.
    """

    if zipfile.is_zipfile(
        download_file
    ):

        if extracted_dir.exists():

            shutil.rmtree(
                extracted_dir
            )


        extracted_dir.mkdir(
            parents=True,
            exist_ok=True,
        )


        with zipfile.ZipFile(
            download_file,
            "r",
        ) as archive:

            archive.extractall(
                extracted_dir
            )


        files = sorted(
            extracted_dir.rglob(
                "*.nc"
            )
        )


        if not files:

            raise FileNotFoundError(
                "A CDS ZIP-ben nem található "
                "NetCDF fájl."
            )


        return files


    return [
        download_file
    ]


# ------------------------------------------------------------
# 10. ERA5 VÁLTOZÓ MEGKERESÉSE
# ------------------------------------------------------------

def find_dataarray(
    datasets,
    candidates,
):
    """
    Megkeresi a szükséges meteorológiai változót
    a CDS NetCDF fájlok között.

    Rövid és hosszabb változónevet is kezelünk,
    például:

        t2m
        2m_temperature
    """

    for dataset in datasets:

        for candidate in candidates:

            if (
                candidate
                in dataset.data_vars
            ):

                return dataset[
                    candidate
                ]


    raise KeyError(
        "Nem található ERA5 változó: "
        f"{candidates}"
    )


# ------------------------------------------------------------
# 11. XARRAY → PANDAS
# ------------------------------------------------------------

def dataarray_to_dataframe(
    data_array,
    output_column,
):
    """
    Egy NetCDF változót tabuláris formára alakít.

    A kulcsok:

        valid_time
        latitude
        longitude
    """

    # --------------------------------------------------------
    # IDŐKOORDINÁTA FELISMERÉSE
    # --------------------------------------------------------

    if (
        "valid_time"
        in data_array.coords
        or
        "valid_time"
        in data_array.dims
    ):

        time_name = (
            "valid_time"
        )

    elif (
        "time"
        in data_array.coords
        or
        "time"
        in data_array.dims
    ):

        time_name = (
            "time"
        )

    else:

        raise KeyError(
            "Nem található időkoordináta."
        )


    # --------------------------------------------------------
    # DATAFRAME
    # --------------------------------------------------------

    df = (
        data_array
        .to_dataframe(
            name=output_column
        )
        .reset_index()
    )


    df = df[
        [
            time_name,
            "latitude",
            "longitude",
            output_column,
        ]
    ].copy()


    df = df.dropna(
        subset=[
            output_column
        ]
    )


    if (
        time_name
        !=
        "valid_time"
    ):

        df = df.rename(
            columns={
                time_name:
                "valid_time"
            }
        )


    # UTC timestamp.

    df[
        "valid_time"
    ] = pd.to_datetime(
        df[
            "valid_time"
        ],
        utc=True,
    )


    # Lebegőpontos koordináták normalizálása.

    df[
        "latitude"
    ] = (
        df[
            "latitude"
        ]
        .astype(float)
        .round(6)
    )


    df[
        "longitude"
    ] = (
        df[
            "longitude"
        ]
        .astype(float)
        .round(6)
    )


    # Esetleges expver vagy más extra dimenzió
    # miatt létrejött ismétlődések kezelése.

    df = (
        df
        .groupby(
            [
                "valid_time",
                "latitude",
                "longitude",
            ],
            as_index=False,
        )[
            output_column
        ]
        .first()
    )


    return df


# ------------------------------------------------------------
# 12. EGY CDS HÓNAP BETÖLTÉSE
# ------------------------------------------------------------

def load_cds_month(
    netcdf_files,
):

    datasets = [
        xr.open_dataset(
            file,
            engine="netcdf4",
        )
        for file
        in netcdf_files
    ]


    try:

        arrays = {

            "temperature_2m":
            find_dataarray(
                datasets,
                [
                    "t2m",
                    "2m_temperature",
                ],
            ),

            "total_precipitation":
            find_dataarray(
                datasets,
                [
                    "tp",
                    "total_precipitation",
                ],
            ),

            "surface_pressure":
            find_dataarray(
                datasets,
                [
                    "sp",
                    "surface_pressure",
                ],
            ),

            "u10":
            find_dataarray(
                datasets,
                [
                    "u10",
                    "10m_u_component_of_wind",
                ],
            ),

            "v10":
            find_dataarray(
                datasets,
                [
                    "v10",
                    "10m_v_component_of_wind",
                ],
            ),
        }


        frames = [

            dataarray_to_dataframe(
                array,
                name,
            )

            for name, array
            in arrays.items()
        ]


        # ----------------------------------------------------
        # AZ ÖT VÁLTOZÓ ÖSSZEKAPCSOLÁSA
        # ----------------------------------------------------

        hourly = frames[0]


        for frame in frames[1:]:

            hourly = hourly.merge(

                frame,

                on=[
                    "valid_time",
                    "latitude",
                    "longitude",
                ],

                how="inner",

                validate="one_to_one",
            )


    finally:

        for dataset in datasets:

            dataset.close()


    # --------------------------------------------------------
    # EGYSÉGKONVERZIÓK
    # --------------------------------------------------------

    # Kelvin → Celsius

    hourly[
        "temperature_2m"
    ] = (
        hourly[
            "temperature_2m"
        ]
        -
        273.15
    )


    # méter → milliméter

    hourly[
        "total_precipitation"
    ] = (
        hourly[
            "total_precipitation"
        ]
        *
        1000.0
    )


    # --------------------------------------------------------
    # SZÉLSEBESSÉG
    # --------------------------------------------------------
    #
    # Az instantaneous wind speed:
    #
    # sqrt(u² + v²)
    #
    # Ebből később napi átlag és napi maximum
    # készül.
    # --------------------------------------------------------

    hourly[
        "wind_speed_10m"
    ] = np.sqrt(

        hourly[
            "u10"
        ] ** 2

        +

        hourly[
            "v10"
        ] ** 2
    )


    # --------------------------------------------------------
    # NAPTÁRI NAP
    # --------------------------------------------------------

    hourly[
        "date"
    ] = (
        hourly[
            "valid_time"
        ]
        .dt
        .tz_convert(
            "UTC"
        )
        .dt
        .tz_localize(
            None
        )
        .dt
        .normalize()
    )


    return hourly


# ------------------------------------------------------------
# 13. ÓRÁS CDS → NAPI CDS AGGREGÁCIÓ
# ------------------------------------------------------------

def aggregate_daily(
    hourly,
):
    """
    Ugyanazokat a napi mezőket állítjuk elő,
    mint amelyeket a GEE historical pipeline
    exportál.
    """

    daily = (

        hourly

        .groupby(
            [
                "date",
                "latitude",
                "longitude",
            ],
            as_index=False,
        )

        .agg(

            # Napi hőmérséklet.

            avg_temp_c=(
                "temperature_2m",
                "mean",
            ),

            min_temp_c=(
                "temperature_2m",
                "min",
            ),

            max_temp_c=(
                "temperature_2m",
                "max",
            ),


            # Napi csapadékösszeg.

            daily_precipitation_mm=(
                "total_precipitation",
                "sum",
            ),


            # Szélsebesség.

            avg_wind_speed_10m=(
                "wind_speed_10m",
                "mean",
            ),

            max_wind_speed_10m=(
                "wind_speed_10m",
                "max",
            ),


            # Szélkomponensek.

            avg_u10=(
                "u10",
                "mean",
            ),

            avg_v10=(
                "v10",
                "mean",
            ),


            # Felszíni légnyomás.

            avg_surface_pressure_pa=(
                "surface_pressure",
                "mean",
            ),


            # Adatminőségi kontroll.

            hour_count=(
                "valid_time",
                "nunique",
            ),
        )
    )


    return daily


# ------------------------------------------------------------
# 14. GEE TELJES ÉVES DAILY EXPORT BETÖLTÉSE
# ------------------------------------------------------------

def load_gee_daily(
    year,
):

    folder = (
        Path(
            "data/processed/"
            "gee_historical"
        )
        /
        str(year)
    )


    pattern = (
        f"era5_dolomites_daily_"
        f"{year}_01_01_to_"
        f"{year + 1}_01_01*.csv"
    )


    files = sorted(
        folder.glob(
            pattern
        )
    )


    if not files:

        raise FileNotFoundError(
            "Nem található a GEE éves export:\n"
            f"{folder / pattern}"
        )


    gee = pd.concat(

        [
            pd.read_csv(
                file
            )
            for file
            in files
        ],

        ignore_index=True,
    )


    gee[
        "date"
    ] = pd.to_datetime(
        gee[
            "date"
        ]
    )


    gee[
        "latitude"
    ] = (
        gee[
            "latitude"
        ]
        .astype(float)
        .round(6)
    )


    gee[
        "longitude"
    ] = (
        gee[
            "longitude"
        ]
        .astype(float)
        .round(6)
    )


    return gee


# ------------------------------------------------------------
# 15. NAPI DATASET SZERKEZETI VALIDÁCIÓJA
# ------------------------------------------------------------

def validate_daily_structure(
    dataframe,
    year,
    label,
):

    # Szökőév automatikus kezelése.

    expected_days = (
        366
        if calendar.isleap(
            year
        )
        else
        365
    )


    expected_rows = (
        expected_days
        *
        50
    )


    duplicates = (
        dataframe
        .duplicated(
            subset=[
                "date",
                "latitude",
                "longitude",
            ]
        )
        .sum()
    )


    missing = int(
        dataframe
        .isna()
        .sum()
        .sum()
    )


    grid_points = (
        dataframe[
            [
                "latitude",
                "longitude",
            ]
        ]
        .drop_duplicates()
        .shape[0]
    )


    print()

    print(
        f"{label}:"
    )

    print(
        f"  Rekordok: "
        f"{len(dataframe):,}"
    )

    print(
        f"  Napok: "
        f"{dataframe['date'].nunique()}"
    )

    print(
        f"  Rácspontok: "
        f"{grid_points}"
    )

    print(
        f"  Duplikációk: "
        f"{duplicates}"
    )

    print(
        f"  Hiányzó értékek: "
        f"{missing}"
    )


    if (
        len(dataframe)
        !=
        expected_rows
    ):

        raise ValueError(
            f"{label}: hibás rekordszám. "
            f"Várt: {expected_rows:,}"
        )


    if (
        dataframe[
            "date"
        ].nunique()
        !=
        expected_days
    ):

        raise ValueError(
            f"{label}: hibás napszám."
        )


    if (
        grid_points
        !=
        50
    ):

        raise ValueError(
            f"{label}: nem 50 rácspont."
        )


    if (
        duplicates
        !=
        0
    ):

        raise ValueError(
            f"{label}: duplikált rekordok."
        )


    if (
        missing
        !=
        0
    ):

        raise ValueError(
            f"{label}: hiányzó értékek."
        )


    if (
        set(
            dataframe[
                "hour_count"
            ].unique()
        )
        !=
        {24}
    ):

        raise ValueError(
            f"{label}: nem minden nap "
            "24 órából készült."
        )


# ------------------------------------------------------------
# 16. TELJES ÉVES CDS ↔ GEE ÖSSZEHASONLÍTÁS
# ------------------------------------------------------------

def compare_year(
    cds,
    gee,
):

    metric_columns = [
        item[0]
        for item
        in METRICS
    ]


    # --------------------------------------------------------
    # FORRÁSNEVEK HOZZÁADÁSA
    # --------------------------------------------------------

    cds_compare = cds[
        [
            "date",
            "latitude",
            "longitude",
            *metric_columns,
        ]
    ].copy()


    gee_compare = gee[
        [
            "date",
            "latitude",
            "longitude",
            *metric_columns,
        ]
    ].copy()


    cds_compare = (
        cds_compare.rename(
            columns={
                column:
                f"cds_{column}"

                for column
                in metric_columns
            }
        )
    )


    gee_compare = (
        gee_compare.rename(
            columns={
                column:
                f"gee_{column}"

                for column
                in metric_columns
            }
        )
    )


    # --------------------------------------------------------
    # ONE-TO-ONE MERGE
    # --------------------------------------------------------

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

    print(
        "Merge állapot:"
    )


    print(
        comparison[
            "_merge"
        ]
        .value_counts()
    )


    if not (
        comparison[
            "_merge"
        ]
        ==
        "both"
    ).all():

        raise ValueError(
            "Nem minden CDS és GEE rekord "
            "kapcsolódott össze."
        )


    comparison = (
        comparison.drop(
            columns=[
                "_merge"
            ]
        )
    )


    # --------------------------------------------------------
    # ÉVES METRIKÁK
    # --------------------------------------------------------

    summary_rows = []


    for (
        column,
        label,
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


        diff = (
            comparison[
                diff_column
            ]
        )


        mae = float(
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


        bias = float(
            diff.mean()
        )


        max_abs = float(
            diff
            .abs()
            .max()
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
                "metric":
                label,

                "unit":
                unit,

                "mae":
                mae,

                "rmse":
                rmse,

                "bias":
                bias,

                "max_abs_difference":
                max_abs,

                "correlation":
                correlation,
            }
        )


    summary = pd.DataFrame(
        summary_rows
    )


    # --------------------------------------------------------
    # NAPONKÉNTI HIBAMETRIKÁK
    # --------------------------------------------------------
    #
    # Ezekből később automatikusan ki tudjuk szúrni
    # az esetleges időbeli adatforrás-anomáliákat.
    # --------------------------------------------------------

    daily_rows = []


    for (
        date,
        group,
    ) in comparison.groupby(
        "date",
        sort=True,
    ):

        row = {
            "date":
            date
        }


        for (
            column,
            _,
            _,
        ) in METRICS:

            diff = (
                group[
                    f"diff_{column}"
                ]
            )


            row[
                f"{column}_mae"
            ] = float(
                diff
                .abs()
                .mean()
            )


            row[
                f"{column}_rmse"
            ] = float(
                np.sqrt(
                    np.mean(
                        np.square(
                            diff
                        )
                    )
                )
            )


            row[
                f"{column}_max_abs"
            ] = float(
                diff
                .abs()
                .max()
            )


        daily_rows.append(
            row
        )


    daily = pd.DataFrame(
        daily_rows
    )


    return (
        comparison,
        summary,
        daily,
    )


# ------------------------------------------------------------
# 17. MAIN
# ------------------------------------------------------------

def main():

    args = (
        parse_arguments()
    )


    year = (
        args.year
    )


    print(
        "============================================"
    )

    print(
        "TELJES ÉVES FRISS CDS ↔ GEE VALIDÁCIÓ"
    )

    print(
        "============================================"
    )

    print(
        f"Vizsgált év: {year}"
    )


    # --------------------------------------------------------
    # 1. MIND A 12 CDS HÓNAP FELDOLGOZÁSA
    # --------------------------------------------------------

    monthly_daily = []


    for month in range(
        1,
        13,
    ):

        (
            download_file,
            extracted_dir,
        ) = month_paths(
            year,
            month,
        )


        download_month(
            year,
            month,
            download_file,
            args.refresh,
        )


        netcdf_files = (
            prepare_netcdf_files(
                download_file,
                extracted_dir,
            )
        )


        hourly = (
            load_cds_month(
                netcdf_files
            )
        )


        # ----------------------------------------------------
        # HAVI ÓRÁS REKORDSZÁM ELLENŐRZÉSE
        # ----------------------------------------------------

        days_in_month = (
            calendar.monthrange(
                year,
                month,
            )[1]
        )


        expected_hourly_rows = (
            days_in_month
            *
            24
            *
            50
        )


        if (
            len(hourly)
            !=
            expected_hourly_rows
        ):

            raise ValueError(
                f"{year}-{month:02d}: "
                f"{len(hourly):,} órás rekord, "
                f"várt: "
                f"{expected_hourly_rows:,}"
            )


        # ----------------------------------------------------
        # NAPI AGGREGÁCIÓ
        # ----------------------------------------------------

        daily = (
            aggregate_daily(
                hourly
            )
        )


        monthly_daily.append(
            daily
        )


        print(
            f"{year}-{month:02d}: OK | "
            f"{len(hourly):,} órás → "
            f"{len(daily):,} napi rekord"
        )


    # --------------------------------------------------------
    # 2. TELJES ÉVES FRISS CDS DAILY DATASET
    # --------------------------------------------------------

    cds_daily = (
        pd.concat(
            monthly_daily,
            ignore_index=True,
        )
        .sort_values(
            [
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
    # 3. GEE DAILY DATASET
    # --------------------------------------------------------

    gee_daily = (
        load_gee_daily(
            year
        )
    )


    # --------------------------------------------------------
    # 4. MINDKÉT FORRÁS STRUKTURÁLIS VALIDÁCIÓJA
    # --------------------------------------------------------

    validate_daily_structure(
        cds_daily,
        year,
        "Friss CDS daily",
    )


    validate_daily_structure(
        gee_daily,
        year,
        "GEE historical daily",
    )


    # --------------------------------------------------------
    # 5. TELJES ÉVES ÖSSZEHASONLÍTÁS
    # --------------------------------------------------------

    (
        comparison,
        summary,
        daily_metrics,
    ) = compare_year(
        cds_daily,
        gee_daily,
    )


    # --------------------------------------------------------
    # 6. ÉVES STATISZTIKÁK KIÍRÁSA
    # --------------------------------------------------------

    print()

    print(
        "============================================"
    )

    print(
        f"{year} TELJES ÉVES "
        "CDS ↔ GEE STATISZTIKÁK"
    )

    print(
        "============================================"
    )


    print(
        summary.to_string(
            index=False
        )
    )


    # --------------------------------------------------------
    # 7. LEGNAGYOBB NAPI HŐMÉRSÉKLETI ELTÉRÉSEK
    # --------------------------------------------------------

    print()

    print(
        "============================================"
    )

    print(
        "TOP 10 NAP ÁTLAGHŐMÉRSÉKLET MAE SZERINT"
    )

    print(
        "============================================"
    )


    print(

        daily_metrics[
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

        .head(
            10
        )

        .to_string(
            index=False
        )
    )


    # --------------------------------------------------------
    # 8. EREDMÉNYEK MENTÉSE
    # --------------------------------------------------------

    report_dir = Path(
        "reports/validation/"
        "historical_yearly"
    )


    report_dir.mkdir(
        parents=True,
        exist_ok=True,
    )


    # A friss CDS napi referenciaadatot is elmentjük,
    # mert később újra felhasználható.

    cds_output_dir = (
        Path(
            "data/processed/"
            "cds_validation"
        )
        /
        str(year)
    )


    cds_output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )


    cds_daily.to_parquet(

        cds_output_dir
        /
        f"fresh_cds_daily_{year}.parquet",

        index=False,
    )


    comparison.to_csv(

        report_dir
        /
        f"fresh_cds_vs_gee_{year}_full.csv",

        index=False,
    )


    summary.to_csv(

        report_dir
        /
        f"fresh_cds_vs_gee_{year}_summary.csv",

        index=False,
    )


    daily_metrics.to_csv(

        report_dir
        /
        f"fresh_cds_vs_gee_{year}_daily_metrics.csv",

        index=False,
    )


    print()

    print(
        "============================================"
    )

    print(
        "TELJES ÉVES VALIDÁCIÓ BEFEJEZVE"
    )

    print(
        "============================================"
    )


    print(
        "Friss CDS napi referencia:"
    )

    print(
        f"  "
        f"{cds_output_dir}/"
        f"fresh_cds_daily_{year}.parquet"
    )


    print(
        "Éves összefoglaló:"
    )

    print(
        f"  "
        f"{report_dir}/"
        f"fresh_cds_vs_gee_{year}_summary.csv"
    )


    print(
        "Napi validációs metrikák:"
    )

    print(
        f"  "
        f"{report_dir}/"
        f"fresh_cds_vs_gee_{year}_daily_metrics.csv"
    )


# ------------------------------------------------------------
# 18. PROGRAM INDÍTÁSA
# ------------------------------------------------------------

if __name__ == "__main__":

    main()