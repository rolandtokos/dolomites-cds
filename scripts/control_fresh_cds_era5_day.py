# ------------------------------------------------------------
# FRISS CDS ↔ HELYI CDS ↔ GOOGLE EARTH ENGINE
# ERA5 HÁROMOLDALÚ KONTROLL
# ------------------------------------------------------------
#
# A script célja:
#
#   egy adott nap ERA5 adatait három forrás között
#   összehasonlítani:
#
#       1. FRISS CDS
#          - közvetlenül a Copernicus CDS-ből lekérve
#
#       2. HELYI CDS
#          - a korábban elkészített Silver dataset
#
#       3. GOOGLE EARTH ENGINE
#          - ECMWF/ERA5/HOURLY
#
#
# ------------------------------------------------------------
# MIÉRT FONTOS?
# ------------------------------------------------------------
#
# 2025 január elején eltérést találtunk
# a helyi CDS és a Google Earth Engine között.
#
# A kontroll célja annak eldöntése, hogy:
#
#   - a jelenlegi CDS a helyi CDS-sel egyezik,
#
# vagy
#
#   - a jelenlegi CDS a GEE-vel egyezik.
#
#
# ------------------------------------------------------------
# HASZNÁLAT
# ------------------------------------------------------------
#
# Normál futás:
#
#   python scripts/control_fresh_cds_era5_day.py \
#       --date 2025-01-04
#
#
# Ha mindenképpen újra akarjuk tölteni
# a CDS kontrollfájlt:
#
#   python scripts/control_fresh_cds_era5_day.py \
#       --date 2025-01-04 \
#       --refresh
#
#
# ------------------------------------------------------------
# CDS ZIP KEZELÉS
# ------------------------------------------------------------
#
# A CDS ugyanazon kérésen belül külön fájlba teheti:
#
#   stepType=instant
#
# és
#
#   stepType=accum
#
# változókat.
#
# Ebben az esetben a letöltött fájl valójában ZIP,
# még akkor is, ha a fájlnév .nc végződésű.
#
# Például:
#
#   data_stream-oper_stepType-instant.nc
#   data_stream-oper_stepType-accum.nc
#
# Ez a script automatikusan:
#
#   1. felismeri a ZIP-et,
#   2. kibontja,
#   3. megkeresi a változókat a NetCDF-ek között,
#   4. egységes DataFrame-be kapcsolja őket.
#
# ------------------------------------------------------------


# ------------------------------------------------------------
# IMPORTOK
# ------------------------------------------------------------

import argparse
import shutil
import zipfile

from pathlib import Path

import cdsapi
import ee
import numpy as np
import pandas as pd
import xarray as xr


# ------------------------------------------------------------
# 1. ALAPBEÁLLÍTÁSOK
# ------------------------------------------------------------


# Google Cloud projekt,
# amelyhez az Earth Engine hozzáférés tartozik.
GCP_PROJECT = "dolomites-weather-thesis-2026"


# Google Earth Engine ERA5 órás dataset.
GEE_DATASET = "ECMWF/ERA5/HOURLY"


# Copernicus CDS ERA5 Single Levels dataset.
CDS_DATASET = "reanalysis-era5-single-levels"


# ------------------------------------------------------------
# Dolomitok munkaterület
# ------------------------------------------------------------
#
# CDS sorrend:
#
#   North
#   West
#   South
#   East
#
AREA = [
    46.75,
    10.75,
    45.75,
    13.00,
]


# ------------------------------------------------------------
# Korábban elkészített CDS Silver dataset
# ------------------------------------------------------------

LOCAL_CDS_SILVER_FILE = Path(
    "data/processed/yearly/"
    "silver_era5_dolomites_hourly_grid_2025.parquet"
)


# ------------------------------------------------------------
# Friss CDS kontroll letöltések
# ------------------------------------------------------------

DOWNLOAD_DIR = Path(
    "downloads_validation/cds_control"
)


# ------------------------------------------------------------
# Validációs riportok
# ------------------------------------------------------------

OUTPUT_DIR = Path(
    "reports/validation"
)


# ------------------------------------------------------------
# Várt adatméretek
# ------------------------------------------------------------

EXPECTED_GRID_POINTS = 50

EXPECTED_HOURS = 24

EXPECTED_ROWS = (
    EXPECTED_GRID_POINTS
    *
    EXPECTED_HOURS
)


# ------------------------------------------------------------
# CDS változók
# ------------------------------------------------------------

CDS_VARIABLES = [
    "2m_temperature",
    "total_precipitation",
    "surface_pressure",
    "10m_u_component_of_wind",
    "10m_v_component_of_wind",
]


# ------------------------------------------------------------
# 24 órás időlista
# ------------------------------------------------------------

CDS_TIMES = [
    f"{hour:02d}:00"
    for hour in range(24)
]


# ------------------------------------------------------------
# 2. PARANCSSORI ARGUMENTUMOK
# ------------------------------------------------------------

def parse_arguments() -> argparse.Namespace:
    """
    Parancssori argumentumok kezelése.

    Kötelező:

        --date YYYY-MM-DD

    Opcionális:

        --refresh

    A --refresh használatakor
    a CDS kontrollfájlt újra letöltjük.
    """


    parser = argparse.ArgumentParser(

        description=(
            "Friss CDS ERA5 összehasonlítása "
            "a helyi CDS Silver és a "
            "Google Earth Engine ERA5 adataival."
        )
    )


    parser.add_argument(

        "--date",

        required=True,

        help=(
            "Kontroll dátum YYYY-MM-DD formátumban. "
            "Példa: 2025-01-04"
        ),
    )


    parser.add_argument(

        "--refresh",

        action="store_true",

        help=(
            "A már meglévő friss CDS kontrollfájl "
            "figyelmen kívül hagyása és új letöltés."
        ),
    )


    return parser.parse_args()


# ------------------------------------------------------------
# 3. DÁTUM VALIDÁLÁSA
# ------------------------------------------------------------

def validate_date(
    date_string: str,
) -> pd.Timestamp:
    """
    Ellenőrzi a megadott dátumot.

    A jelenlegi helyi CDS Silver
    2025-ös adatokat tartalmaz.
    """


    try:

        test_date = pd.Timestamp(
            date_string
        )

    except Exception as exc:

        raise ValueError(
            f"Hibás dátum: {date_string}. "
            "Elvárt formátum: YYYY-MM-DD"
        ) from exc


    normalized = test_date.strftime(
        "%Y-%m-%d"
    )


    if normalized != date_string:

        raise ValueError(
            f"Hibás dátumformátum: {date_string}. "
            "Elvárt: YYYY-MM-DD"
        )


    if test_date.year != 2025:

        raise ValueError(
            "A jelenlegi helyi CDS Silver dataset "
            "csak 2025-ös adatokat tartalmaz."
        )


    return test_date


# ------------------------------------------------------------
# 4. FÁJLUTAK
# ------------------------------------------------------------

def create_paths(
    test_date: pd.Timestamp,
) -> dict[str, Path]:
    """
    Elkészíti az adott kontrollnaphoz
    tartozó fájlutakat.
    """


    date_slug = test_date.strftime(
        "%Y_%m_%d"
    )


    # --------------------------------------------------------
    # FONTOS:
    #
    # A CDS ezt a fájlt NetCDF-ként kérjük,
    # de előfordulhat, hogy ZIP-et ad vissza.
    #
    # A meglévő fájlnév kompatibilitása miatt
    # megtartjuk a .nc végződést.
    # --------------------------------------------------------

    fresh_download = (
        DOWNLOAD_DIR
        /
        f"fresh_cds_era5_{date_slug}.nc"
    )


    extracted_dir = (
        DOWNLOAD_DIR
        /
        f"fresh_cds_era5_{date_slug}_extracted"
    )


    return {

        "fresh_download": fresh_download,

        "extracted_dir": extracted_dir,

        "comparison_csv": (
            OUTPUT_DIR
            /
            f"fresh_cds_vs_local_vs_gee_{date_slug}.csv"
        ),

        "summary_csv": (
            OUTPUT_DIR
            /
            f"fresh_cds_vs_local_vs_gee_{date_slug}_summary.csv"
        ),

        "hourly_csv": (
            OUTPUT_DIR
            /
            f"fresh_cds_vs_local_vs_gee_{date_slug}_hourly.csv"
        ),
    }


# ------------------------------------------------------------
# 5. FRISS CDS ADAT LETÖLTÉSE
# ------------------------------------------------------------

def download_fresh_cds(
    test_date: pd.Timestamp,
    target_file: Path,
    refresh: bool,
) -> None:
    """
    Letölti az adott nap teljes ERA5
    kontrolladatát a CDS-ből.

    Ha már létezik a fájl és
    --refresh NINCS megadva,
    akkor a meglévő fájlt használjuk.

    Ez most különösen hasznos,
    mert a január 4-i kontrollfájlt
    már sikeresen letöltöttük.
    """


    DOWNLOAD_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    # --------------------------------------------------------
    # Meglévő fájl újrahasználata
    # --------------------------------------------------------

    if (
        target_file.exists()
        and
        not refresh
    ):

        print()

        print(
            "Meglévő friss CDS kontrollfájl használata:"
        )

        print(
            f"  {target_file}"
        )

        return


    # --------------------------------------------------------
    # --refresh esetén régi fájl törlése
    # --------------------------------------------------------

    if target_file.exists():

        print()

        print(
            f"Korábbi kontrollfájl törlése: "
            f"{target_file}"
        )

        target_file.unlink()


    # --------------------------------------------------------
    # CDS request
    # --------------------------------------------------------

    request = {

        "product_type": [
            "reanalysis"
        ],

        "variable": CDS_VARIABLES,

        "year": [
            test_date.strftime("%Y")
        ],

        "month": [
            test_date.strftime("%m")
        ],

        "day": [
            test_date.strftime("%d")
        ],

        "time": CDS_TIMES,

        "data_format": "netcdf",

        "download_format": "unarchived",

        "area": AREA,
    }


    print()

    print(
        "============================================"
    )

    print(
        "FRISS CDS ERA5 LETÖLTÉS"
    )

    print(
        "============================================"
    )


    print(
        f"Dátum: "
        f"{test_date.strftime('%Y-%m-%d')}"
    )


    print(
        f"Dataset: "
        f"{CDS_DATASET}"
    )


    print(
        f"Terület: "
        f"{AREA}"
    )


    print(
        f"Változók száma: "
        f"{len(CDS_VARIABLES)}"
    )


    print(
        f"Órák száma: "
        f"{len(CDS_TIMES)}"
    )


    print()

    print(
        "CDS kérés elküldése..."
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


    if not target_file.exists():

        raise FileNotFoundError(
            "A CDS letöltés után "
            "nem található a fájl: "
            f"{target_file}"
        )


    print()

    print(
        f"Friss CDS fájl: "
        f"{target_file}"
    )


# ------------------------------------------------------------
# 6. FRISS CDS FÁJL FORMÁTUMÁNAK FELISMERÉSE
# ------------------------------------------------------------

def prepare_fresh_cds_netcdf_files(
    download_file: Path,
    extracted_dir: Path,
) -> list[Path]:
    """
    Meghatározza, hogy a CDS letöltés:

        - közvetlen NetCDF,

    vagy

        - ZIP archívum több NetCDF-fel.

    ZIP esetén automatikusan kibontja
    az összes .nc fájlt.
    """


    print()

    print(
        "============================================"
    )

    print(
        "CDS LETÖLTÉS FORMÁTUMÁNAK ELLENŐRZÉSE"
    )

    print(
        "============================================"
    )


    # --------------------------------------------------------
    # ZIP felismerése a fájl TARTALMA alapján.
    #
    # Nem a fájlkiterjesztést nézzük,
    # mert jelenleg a .nc fájl valójában ZIP.
    # --------------------------------------------------------

    if zipfile.is_zipfile(
        download_file
    ):

        print(
            "A CDS letöltés ZIP archívum."
        )


        # ----------------------------------------------------
        # Korábbi kibontott mappa törlése
        # ----------------------------------------------------

        if extracted_dir.exists():

            shutil.rmtree(
                extracted_dir
            )


        extracted_dir.mkdir(
            parents=True,
            exist_ok=True,
        )


        # ----------------------------------------------------
        # ZIP kibontása
        # ----------------------------------------------------

        with zipfile.ZipFile(
            download_file,
            "r",
        ) as archive:

            archive.extractall(
                extracted_dir
            )


        # ----------------------------------------------------
        # Minden NetCDF megkeresése
        # ----------------------------------------------------

        netcdf_files = sorted(
            extracted_dir.rglob(
                "*.nc"
            )
        )


        if not netcdf_files:

            raise FileNotFoundError(
                "A CDS ZIP archívumban "
                "nem található NetCDF fájl."
            )


        print()

        print(
            f"Kibontott NetCDF fájlok: "
            f"{len(netcdf_files)}"
        )


        for file_path in netcdf_files:

            print(
                f"  - {file_path.name}"
            )


        return netcdf_files


    # --------------------------------------------------------
    # Ha nem ZIP, megpróbáljuk közvetlen
    # NetCDF-ként kezelni.
    # --------------------------------------------------------

    print(
        "A CDS letöltés közvetlen NetCDF fájl."
    )


    return [
        download_file
    ]


# ------------------------------------------------------------
# 7. NETCDF DATASETEK MEGNYITÁSA
# ------------------------------------------------------------

def open_netcdf_datasets(
    netcdf_files: list[Path],
) -> list[xr.Dataset]:
    """
    Megnyitja az összes CDS NetCDF fájlt.

    Explicit netcdf4 engine-t használunk,
    mert ez már telepítve van a környezetben.
    """


    datasets = []


    print()

    print(
        "NetCDF fájlok megnyitása..."
    )


    for file_path in netcdf_files:

        print(
            f"  {file_path.name}"
        )


        dataset = xr.open_dataset(

            file_path,

            engine="netcdf4",
        )


        print(
            f"    változók: "
            f"{list(dataset.data_vars)}"
        )


        datasets.append(
            dataset
        )


    return datasets


# ------------------------------------------------------------
# 8. VÁLTOZÓ KERESÉSE A NETCDF-EK KÖZÖTT
# ------------------------------------------------------------

def find_dataarray(
    datasets: list[xr.Dataset],
    candidates: list[str],
) -> tuple[xr.DataArray, str]:
    """
    Megkeresi a kívánt meteorológiai változót
    az összes megnyitott NetCDF dataset között.

    Ez szükséges, mert például:

        t2m / sp / u10 / v10

    az instant.nc-ben,

    míg:

        tp

    az accum.nc-ben lehet.
    """


    for dataset in datasets:

        for candidate in candidates:

            if candidate in dataset.data_vars:

                return (
                    dataset[
                        candidate
                    ],
                    candidate,
                )


    available_variables = []


    for dataset in datasets:

        available_variables.extend(
            list(
                dataset.data_vars
            )
        )


    raise KeyError(
        "Nem található egyik várt változónév sem: "
        f"{candidates}. "
        "Elérhető változók: "
        f"{available_variables}"
    )


# ------------------------------------------------------------
# 9. DATAARRAY → DATAFRAME
# ------------------------------------------------------------

def extract_dataarray_to_dataframe(
    data_array: xr.DataArray,
    output_column: str,
) -> pd.DataFrame:
    """
    Egy xarray DataArray-ből egységes
    Pandas DataFrame-et készít.

    A kimeneti kulcsok mindig:

        valid_time
        latitude
        longitude

    A függvény kezeli az esetleges
    extra dimenziókat is, például:

        expver
        number
    """


    # --------------------------------------------------------
    # Időkoordináta felismerése
    # --------------------------------------------------------

    if (
        "valid_time" in data_array.coords
        or
        "valid_time" in data_array.dims
    ):

        time_name = "valid_time"

    elif (
        "time" in data_array.coords
        or
        "time" in data_array.dims
    ):

        time_name = "time"

    else:

        raise KeyError(
            "A NetCDF változóhoz nem található "
            "valid_time vagy time koordináta."
        )


    # --------------------------------------------------------
    # DataFrame
    # --------------------------------------------------------

    df = (
        data_array
        .to_dataframe(
            name=output_column
        )
        .reset_index()
    )


    # --------------------------------------------------------
    # Szükséges koordináták ellenőrzése
    # --------------------------------------------------------

    required_columns = [
        time_name,
        "latitude",
        "longitude",
        output_column,
    ]


    for column in required_columns:

        if column not in df.columns:

            raise KeyError(
                f"Hiányzó NetCDF oszlop: "
                f"{column}"
            )


    # --------------------------------------------------------
    # Extra dimenziók eldobása
    # --------------------------------------------------------
    #
    # Például:
    #
    #   expver
    #   number
    #
    # --------------------------------------------------------

    df = df[
        required_columns
    ].copy()


    # --------------------------------------------------------
    # Hiányzó értékek eltávolítása
    # --------------------------------------------------------

    df = df.dropna(
        subset=[
            output_column
        ]
    )


    # --------------------------------------------------------
    # Időoszlop egységesítése
    # --------------------------------------------------------

    if time_name != "valid_time":

        df = df.rename(
            columns={
                time_name: "valid_time"
            }
        )


    # --------------------------------------------------------
    # UTC konverzió
    # --------------------------------------------------------

    df[
        "valid_time"
    ] = pd.to_datetime(
        df[
            "valid_time"
        ],
        utc=True,
    )


    # --------------------------------------------------------
    # Koordináták egységesítése
    # --------------------------------------------------------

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


    # --------------------------------------------------------
    # Ha például expver miatt ugyanaz a
    # valid_time / lat / lon több rekordként
    # jelent meg, egyetlen nem hiányzó
    # értékre redukáljuk.
    # --------------------------------------------------------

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
# 10. FRISS CDS ADAT FELDOLGOZÁSA
# ------------------------------------------------------------

def load_fresh_cds(
    netcdf_files: list[Path],
) -> pd.DataFrame:
    """
    Betölti a friss CDS NetCDF fájlokat,
    megtalálja bennük az öt vizsgált változót,
    majd közös DataFrame-be kapcsolja őket.
    """


    print()

    print(
        "============================================"
    )

    print(
        "FRISS CDS NETCDF FELDOLGOZÁS"
    )

    print(
        "============================================"
    )


    datasets = open_netcdf_datasets(
        netcdf_files
    )


    try:

        # ----------------------------------------------------
        # Hőmérséklet
        # ----------------------------------------------------

        t2m_array, t2m_name = find_dataarray(

            datasets,

            [
                "t2m",
                "temperature_2m",
                "2m_temperature",
            ],
        )


        # ----------------------------------------------------
        # Csapadék
        # ----------------------------------------------------

        tp_array, tp_name = find_dataarray(

            datasets,

            [
                "tp",
                "total_precipitation",
            ],
        )


        # ----------------------------------------------------
        # Felszíni légnyomás
        # ----------------------------------------------------

        sp_array, sp_name = find_dataarray(

            datasets,

            [
                "sp",
                "surface_pressure",
            ],
        )


        # ----------------------------------------------------
        # U szélkomponens
        # ----------------------------------------------------

        u10_array, u10_name = find_dataarray(

            datasets,

            [
                "u10",
                "u_component_of_wind_10m",
                "10m_u_component_of_wind",
            ],
        )


        # ----------------------------------------------------
        # V szélkomponens
        # ----------------------------------------------------

        v10_array, v10_name = find_dataarray(

            datasets,

            [
                "v10",
                "v_component_of_wind_10m",
                "10m_v_component_of_wind",
            ],
        )


        print()

        print(
            "Felismert meteorológiai változók:"
        )

        print(
            f"  Hőmérséklet: {t2m_name}"
        )

        print(
            f"  Csapadék:    {tp_name}"
        )

        print(
            f"  Légnyomás:   {sp_name}"
        )

        print(
            f"  U szél:      {u10_name}"
        )

        print(
            f"  V szél:      {v10_name}"
        )


        # ----------------------------------------------------
        # DataFrame-ek létrehozása
        # ----------------------------------------------------

        t2m_df = extract_dataarray_to_dataframe(
            t2m_array,
            "fresh_t2m_k",
        )


        tp_df = extract_dataarray_to_dataframe(
            tp_array,
            "fresh_tp_m",
        )


        sp_df = extract_dataarray_to_dataframe(
            sp_array,
            "fresh_sp",
        )


        u10_df = extract_dataarray_to_dataframe(
            u10_array,
            "fresh_u10",
        )


        v10_df = extract_dataarray_to_dataframe(
            v10_array,
            "fresh_v10",
        )


        # ----------------------------------------------------
        # Közös kulcsok
        # ----------------------------------------------------

        keys = [
            "valid_time",
            "latitude",
            "longitude",
        ]


        # ----------------------------------------------------
        # Változók összekapcsolása
        # ----------------------------------------------------

        fresh_df = t2m_df.merge(

            tp_df,

            on=keys,

            how="inner",

            validate="one_to_one",
        )


        fresh_df = fresh_df.merge(

            sp_df,

            on=keys,

            how="inner",

            validate="one_to_one",
        )


        fresh_df = fresh_df.merge(

            u10_df,

            on=keys,

            how="inner",

            validate="one_to_one",
        )


        fresh_df = fresh_df.merge(

            v10_df,

            on=keys,

            how="inner",

            validate="one_to_one",
        )


        # ----------------------------------------------------
        # EGYSÉGKONVERZIÓK
        # ----------------------------------------------------
        #
        # K → °C
        #
        # m → mm
        #
        # ----------------------------------------------------

        fresh_df[
            "fresh_t2m_c"
        ] = (
            fresh_df[
                "fresh_t2m_k"
            ]
            -
            273.15
        )


        fresh_df[
            "fresh_tp_mm"
        ] = (
            fresh_df[
                "fresh_tp_m"
            ]
            *
            1000.0
        )


        # ----------------------------------------------------
        # Nyers mértékegységű oszlopok eldobása
        # ----------------------------------------------------

        fresh_df = fresh_df.drop(
            columns=[
                "fresh_t2m_k",
                "fresh_tp_m",
            ]
        )


        # ----------------------------------------------------
        # Rendezés
        # ----------------------------------------------------

        fresh_df = fresh_df.sort_values(
            keys
        ).reset_index(
            drop=True
        )


    finally:

        # ----------------------------------------------------
        # NetCDF fájlok bezárása
        # ----------------------------------------------------

        for dataset in datasets:

            dataset.close()


    # --------------------------------------------------------
    # Adatméret ellenőrzése
    # --------------------------------------------------------

    grid_count = (
        fresh_df[
            [
                "latitude",
                "longitude",
            ]
        ]
        .drop_duplicates()
        .shape[0]
    )


    hour_count = (
        fresh_df[
            "valid_time"
        ]
        .nunique()
    )


    print()

    print(
        f"Friss CDS rekordok: "
        f"{len(fresh_df):,}"
    )


    print(
        f"Friss CDS rácspontok: "
        f"{grid_count}"
    )


    print(
        f"Friss CDS órák: "
        f"{hour_count}"
    )


    if len(fresh_df) != EXPECTED_ROWS:

        raise ValueError(
            f"Hibás friss CDS rekordmennyiség: "
            f"{len(fresh_df):,}; "
            f"várt: {EXPECTED_ROWS:,}"
        )


    if grid_count != EXPECTED_GRID_POINTS:

        raise ValueError(
            f"Hibás friss CDS rácspontszám: "
            f"{grid_count}; "
            f"várt: {EXPECTED_GRID_POINTS}"
        )


    if hour_count != EXPECTED_HOURS:

        raise ValueError(
            f"Hibás friss CDS óraszám: "
            f"{hour_count}; "
            f"várt: {EXPECTED_HOURS}"
        )


    return fresh_df


# ------------------------------------------------------------
# 11. HELYI CDS SILVER BETÖLTÉSE
# ------------------------------------------------------------

def load_local_cds(
    test_date: pd.Timestamp,
) -> pd.DataFrame:
    """
    Betölti az adott nap korábbi,
    helyi CDS Silver adatait.
    """


    if not LOCAL_CDS_SILVER_FILE.exists():

        raise FileNotFoundError(
            f"Hiányzik a helyi CDS Silver: "
            f"{LOCAL_CDS_SILVER_FILE}"
        )


    print()

    print(
        "============================================"
    )

    print(
        "HELYI CDS SILVER"
    )

    print(
        "============================================"
    )


    print(
        f"Fájl: "
        f"{LOCAL_CDS_SILVER_FILE}"
    )


    df = pd.read_parquet(
        LOCAL_CDS_SILVER_FILE
    )


    df[
        "valid_time"
    ] = pd.to_datetime(
        df[
            "valid_time"
        ],
        utc=True,
    )


    start = pd.Timestamp(
        test_date.strftime(
            "%Y-%m-%d"
        ),
        tz="UTC",
    )


    end = (
        start
        +
        pd.Timedelta(
            days=1
        )
    )


    df = df[
        (
            df[
                "valid_time"
            ]
            >=
            start
        )
        &
        (
            df[
                "valid_time"
            ]
            <
            end
        )
    ].copy()


    # --------------------------------------------------------
    # Koordináták
    # --------------------------------------------------------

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


    # --------------------------------------------------------
    # Szükséges oszlopok
    # --------------------------------------------------------

    df = df[
        [
            "valid_time",
            "latitude",
            "longitude",
            "t2m_c",
            "tp_mm",
            "sp",
            "u10",
            "v10",
        ]
    ].copy()


    # --------------------------------------------------------
    # Prefix
    # --------------------------------------------------------

    df = df.rename(
        columns={
            "t2m_c": "local_t2m_c",
            "tp_mm": "local_tp_mm",
            "sp": "local_sp",
            "u10": "local_u10",
            "v10": "local_v10",
        }
    )


    df = df.sort_values(
        [
            "valid_time",
            "latitude",
            "longitude",
        ]
    ).reset_index(
        drop=True
    )


    print(
        f"Helyi CDS rekordok: "
        f"{len(df):,}"
    )


    if len(df) != EXPECTED_ROWS:

        raise ValueError(
            f"Hibás helyi CDS rekordmennyiség: "
            f"{len(df):,}"
        )


    return df


# ------------------------------------------------------------
# 12. GEE RÁCSPONTOK
# ------------------------------------------------------------

def create_gee_points(
    local_df: pd.DataFrame,
) -> ee.FeatureCollection:
    """
    Pontosan ugyanazt az 50 rácspontot
    használja, mint a helyi CDS Silver.
    """


    points_df = (
        local_df[
            [
                "latitude",
                "longitude",
            ]
        ]
        .drop_duplicates()
        .sort_values(
            [
                "latitude",
                "longitude",
            ]
        )
    )


    if len(points_df) != EXPECTED_GRID_POINTS:

        raise ValueError(
            f"Hibás rácspontszám: "
            f"{len(points_df)}"
        )


    features = []


    for _, row in points_df.iterrows():

        latitude = float(
            row[
                "latitude"
            ]
        )

        longitude = float(
            row[
                "longitude"
            ]
        )


        geometry = ee.Geometry.Point(
            [
                longitude,
                latitude,
            ]
        )


        feature = ee.Feature(
            geometry,
            {
                "latitude": latitude,
                "longitude": longitude,
            },
        )


        features.append(
            feature
        )


    return ee.FeatureCollection(
        features
    )


# ------------------------------------------------------------
# 13. GOOGLE EARTH ENGINE ADATOK
# ------------------------------------------------------------

def load_gee_day(
    test_date: pd.Timestamp,
    local_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Lekéri ugyanazon nap 24 óráját
    ugyanazon 50 ERA5 rácsponton
    Google Earth Engineből.
    """


    print()

    print(
        "============================================"
    )

    print(
        "GOOGLE EARTH ENGINE"
    )

    print(
        "============================================"
    )


    print(
        "Google Earth Engine inicializálása..."
    )


    ee.Initialize(
        project=GCP_PROJECT
    )


    print(
        "Google Earth Engine kapcsolat: OK"
    )


    start_date = test_date.strftime(
        "%Y-%m-%d"
    )


    end_date = (
        test_date
        +
        pd.Timedelta(
            days=1
        )
    ).strftime(
        "%Y-%m-%d"
    )


    collection = (
        ee.ImageCollection(
            GEE_DATASET
        )
        .filterDate(
            start_date,
            end_date,
        )
        .select(
            [
                "temperature_2m",
                "total_precipitation",
                "surface_pressure",
                "u_component_of_wind_10m",
                "v_component_of_wind_10m",
            ]
        )
        .sort(
            "system:time_start"
        )
    )


    image_count = (
        collection
        .size()
        .getInfo()
    )


    print(
        f"GEE ERA5 képek száma: "
        f"{image_count}"
    )


    if image_count != EXPECTED_HOURS:

        raise ValueError(
            f"Hibás GEE képszám: "
            f"{image_count}"
        )


    gee_points = create_gee_points(
        local_df
    )


    image_list = collection.toList(
        EXPECTED_HOURS
    )


    timestamps = (
        collection
        .aggregate_array(
            "system:time_start"
        )
        .getInfo()
    )


    rows = []


    print()

    print(
        "GEE mintavétel..."
    )


    for index in range(
        EXPECTED_HOURS
    ):

        image = ee.Image(
            image_list.get(
                index
            )
        )


        valid_time = pd.to_datetime(
            timestamps[index],
            unit="ms",
            utc=True,
        )


        print(
            f"  {valid_time}"
        )


        projection = (
            image
            .select(
                "temperature_2m"
            )
            .projection()
        )


        sampled = image.sampleRegions(

            collection=gee_points,

            properties=[
                "latitude",
                "longitude",
            ],

            projection=projection,

            geometries=False,
        )


        features = (
            sampled
            .getInfo()[
                "features"
            ]
        )


        if len(features) != EXPECTED_GRID_POINTS:

            raise ValueError(
                f"Hibás GEE pontszám "
                f"{valid_time}: "
                f"{len(features)}"
            )


        for feature in features:

            props = feature[
                "properties"
            ]


            rows.append(
                {
                    "valid_time": valid_time,

                    "latitude": round(
                        float(
                            props[
                                "latitude"
                            ]
                        ),
                        6,
                    ),

                    "longitude": round(
                        float(
                            props[
                                "longitude"
                            ]
                        ),
                        6,
                    ),

                    "gee_t2m_c": (
                        float(
                            props[
                                "temperature_2m"
                            ]
                        )
                        -
                        273.15
                    ),

                    "gee_tp_mm": (
                        float(
                            props[
                                "total_precipitation"
                            ]
                        )
                        *
                        1000.0
                    ),

                    "gee_sp": float(
                        props[
                            "surface_pressure"
                        ]
                    ),

                    "gee_u10": float(
                        props[
                            "u_component_of_wind_10m"
                        ]
                    ),

                    "gee_v10": float(
                        props[
                            "v_component_of_wind_10m"
                        ]
                    ),
                }
            )


    gee_df = pd.DataFrame(
        rows
    )


    gee_df = gee_df.sort_values(
        [
            "valid_time",
            "latitude",
            "longitude",
        ]
    ).reset_index(
        drop=True
    )


    print()

    print(
        f"GEE rekordok: "
        f"{len(gee_df):,}"
    )


    if len(gee_df) != EXPECTED_ROWS:

        raise ValueError(
            f"Hibás GEE rekordmennyiség: "
            f"{len(gee_df):,}"
        )


    return gee_df


# ------------------------------------------------------------
# 14. HÁROM ADATFORRÁS ÖSSZEKAPCSOLÁSA
# ------------------------------------------------------------

def merge_all_sources(
    fresh_df: pd.DataFrame,
    local_df: pd.DataFrame,
    gee_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Összekapcsolja a három adatforrást:

        friss CDS
        helyi CDS
        GEE

    ugyanazon:

        valid_time
        latitude
        longitude

    kulcsok alapján.
    """


    keys = [
        "valid_time",
        "latitude",
        "longitude",
    ]


    comparison = pd.merge(

        fresh_df,

        local_df,

        on=keys,

        how="inner",

        validate="one_to_one",
    )


    comparison = pd.merge(

        comparison,

        gee_df,

        on=keys,

        how="inner",

        validate="one_to_one",
    )


    comparison = comparison.sort_values(
        keys
    ).reset_index(
        drop=True
    )


    print()

    print(
        f"Háromoldalúan összekapcsolt rekordok: "
        f"{len(comparison):,}"
    )


    if len(comparison) != EXPECTED_ROWS:

        raise ValueError(
            f"Hibás merge rekordmennyiség: "
            f"{len(comparison):,}; "
            f"várt: {EXPECTED_ROWS:,}"
        )


    return comparison


# ------------------------------------------------------------
# 15. METEOROLÓGIAI VÁLTOZÓ DEFINÍCIÓK
# ------------------------------------------------------------

def get_metrics() -> list[dict]:
    """
    Az öt összehasonlított ERA5 változó.
    """


    return [

        {
            "name": "Hőmérséklet",
            "fresh": "fresh_t2m_c",
            "local": "local_t2m_c",
            "gee": "gee_t2m_c",
            "unit": "°C",
            "slug": "t2m_c",
        },

        {
            "name": "Órás csapadék",
            "fresh": "fresh_tp_mm",
            "local": "local_tp_mm",
            "gee": "gee_tp_mm",
            "unit": "mm",
            "slug": "tp_mm",
        },

        {
            "name": "Felszíni légnyomás",
            "fresh": "fresh_sp",
            "local": "local_sp",
            "gee": "gee_sp",
            "unit": "Pa",
            "slug": "sp",
        },

        {
            "name": "U szélkomponens",
            "fresh": "fresh_u10",
            "local": "local_u10",
            "gee": "gee_u10",
            "unit": "m/s",
            "slug": "u10",
        },

        {
            "name": "V szélkomponens",
            "fresh": "fresh_v10",
            "local": "local_v10",
            "gee": "gee_v10",
            "unit": "m/s",
            "slug": "v10",
        },
    ]


# ------------------------------------------------------------
# 16. ELTÉRÉSEK
# ------------------------------------------------------------

def calculate_differences(
    comparison: pd.DataFrame,
) -> pd.DataFrame:
    """
    Kiszámítja:

        FRISS CDS - HELYI CDS

    és

        FRISS CDS - GEE

    különbségeket.
    """


    result = comparison.copy()


    for metric in get_metrics():

        slug = metric[
            "slug"
        ]


        result[
            f"diff_fresh_minus_local_{slug}"
        ] = (
            result[
                metric[
                    "fresh"
                ]
            ]
            -
            result[
                metric[
                    "local"
                ]
            ]
        )


        result[
            f"diff_fresh_minus_gee_{slug}"
        ] = (
            result[
                metric[
                    "fresh"
                ]
            ]
            -
            result[
                metric[
                    "gee"
                ]
            ]
        )


    return result


# ------------------------------------------------------------
# 17. STATISZTIKAI SEGÉDFÜGGVÉNY
# ------------------------------------------------------------

def calculate_stats(
    differences: pd.Series,
) -> dict:
    """
    Egy eltéréssorozatra kiszámítja:

        MAE
        RMSE
        Bias
        Maximum abszolút eltérés
    """


    clean = differences.dropna()


    mae = (
        clean
        .abs()
        .mean()
    )


    rmse = float(
        np.sqrt(
            np.mean(
                np.square(
                    clean
                )
            )
        )
    )


    bias = (
        clean
        .mean()
    )


    max_abs = (
        clean
        .abs()
        .max()
    )


    return {
        "mae": mae,
        "rmse": rmse,
        "bias": bias,
        "max_abs": max_abs,
    }


# ------------------------------------------------------------
# 18. ÖSSZESÍTETT STATISZTIKA
# ------------------------------------------------------------

def create_summary(
    comparison: pd.DataFrame,
) -> pd.DataFrame:
    """
    Minden változóra összeveti:

        FRISS CDS ↔ HELYI CDS

    és

        FRISS CDS ↔ GEE

    eltéréseit.
    """


    rows = []


    for metric in get_metrics():

        slug = metric[
            "slug"
        ]


        local_diff_column = (
            f"diff_fresh_minus_local_{slug}"
        )


        gee_diff_column = (
            f"diff_fresh_minus_gee_{slug}"
        )


        local_stats = calculate_stats(
            comparison[
                local_diff_column
            ]
        )


        gee_stats = calculate_stats(
            comparison[
                gee_diff_column
            ]
        )


        # ----------------------------------------------------
        # Melyik adatsor egyezik jobban
        # a frissen lekért CDS-sel?
        # ----------------------------------------------------

        if np.isclose(
            local_stats[
                "mae"
            ],
            gee_stats[
                "mae"
            ],
            rtol=1e-6,
            atol=1e-12,
        ):

            closer = "közel azonos"

        elif (
            local_stats[
                "mae"
            ]
            <
            gee_stats[
                "mae"
            ]
        ):

            closer = "HELYI CDS"

        else:

            closer = "GEE"


        rows.append(
            {
                "metric": metric["name"],

                "unit": metric["unit"],

                "fresh_vs_local_mae":
                    local_stats["mae"],

                "fresh_vs_local_rmse":
                    local_stats["rmse"],

                "fresh_vs_local_bias":
                    local_stats["bias"],

                "fresh_vs_local_max_abs":
                    local_stats["max_abs"],

                "fresh_vs_gee_mae":
                    gee_stats["mae"],

                "fresh_vs_gee_rmse":
                    gee_stats["rmse"],

                "fresh_vs_gee_bias":
                    gee_stats["bias"],

                "fresh_vs_gee_max_abs":
                    gee_stats["max_abs"],

                "closer_to_fresh_cds":
                    closer,
            }
        )


    return pd.DataFrame(
        rows
    )


# ------------------------------------------------------------
# 19. ÖSSZESÍTÉS KIÍRÁSA
# ------------------------------------------------------------

def print_summary(
    summary_df: pd.DataFrame,
) -> None:
    """
    A legfontosabb háromoldalú
    validációs eredményeket kiírja.
    """


    print()

    print(
        "============================================"
    )

    print(
        "FRISS CDS ↔ HELYI CDS ↔ GEE"
    )

    print(
        "ÖSSZESÍTETT KONTROLL"
    )

    print(
        "============================================"
    )


    for _, row in summary_df.iterrows():

        print()

        print(
            row[
                "metric"
            ]
        )


        print(
            "  FRISS CDS ↔ HELYI CDS"
        )


        print(
            f"    MAE: "
            f"{row['fresh_vs_local_mae']:.8f} "
            f"{row['unit']}"
        )


        print(
            f"    RMSE: "
            f"{row['fresh_vs_local_rmse']:.8f} "
            f"{row['unit']}"
        )


        print(
            f"    Bias: "
            f"{row['fresh_vs_local_bias']:.8f} "
            f"{row['unit']}"
        )


        print(
            f"    Max abs: "
            f"{row['fresh_vs_local_max_abs']:.8f} "
            f"{row['unit']}"
        )


        print(
            "  FRISS CDS ↔ GEE"
        )


        print(
            f"    MAE: "
            f"{row['fresh_vs_gee_mae']:.8f} "
            f"{row['unit']}"
        )


        print(
            f"    RMSE: "
            f"{row['fresh_vs_gee_rmse']:.8f} "
            f"{row['unit']}"
        )


        print(
            f"    Bias: "
            f"{row['fresh_vs_gee_bias']:.8f} "
            f"{row['unit']}"
        )


        print(
            f"    Max abs: "
            f"{row['fresh_vs_gee_max_abs']:.8f} "
            f"{row['unit']}"
        )


        print(
            f"  → A FRISS CDS-hez közelebb áll: "
            f"{row['closer_to_fresh_cds']}"
        )


    print()

    print(
        "============================================"
    )


# ------------------------------------------------------------
# 20. ÓRÁNKÉNTI MAE
# ------------------------------------------------------------

def create_hourly_summary(
    comparison: pd.DataFrame,
) -> pd.DataFrame:
    """
    Minden órára kiszámítja a MAE-t:

        friss CDS ↔ helyi CDS

        friss CDS ↔ GEE

    mind az öt meteorológiai változóra.
    """


    df = comparison.copy()


    df[
        "hour"
    ] = (
        df[
            "valid_time"
        ]
        .dt
        .hour
    )


    rows = []


    for hour, hour_df in df.groupby(
        "hour"
    ):

        row = {
            "hour": int(hour)
        }


        for metric in get_metrics():

            slug = metric[
                "slug"
            ]


            local_column = (
                f"diff_fresh_minus_local_{slug}"
            )


            gee_column = (
                f"diff_fresh_minus_gee_{slug}"
            )


            row[
                f"fresh_vs_local_mae_{slug}"
            ] = (
                hour_df[
                    local_column
                ]
                .abs()
                .mean()
            )


            row[
                f"fresh_vs_gee_mae_{slug}"
            ] = (
                hour_df[
                    gee_column
                ]
                .abs()
                .mean()
            )


        rows.append(
            row
        )


    return pd.DataFrame(
        rows
    )


# ------------------------------------------------------------
# 21. ÓRÁNKÉNTI HŐMÉRSÉKLETI TÁBLA
# ------------------------------------------------------------

def print_hourly_temperature_summary(
    hourly_df: pd.DataFrame,
) -> None:
    """
    Külön kiírja a hőmérséklet
    óránkénti MAE értékeit.

    A januári eltérésnél ez a
    legfontosabb diagnosztikai nézet.
    """


    table = hourly_df[
        [
            "hour",
            "fresh_vs_local_mae_t2m_c",
            "fresh_vs_gee_mae_t2m_c",
        ]
    ]


    print()

    print(
        "============================================"
    )

    print(
        "ÓRÁNKÉNTI HŐMÉRSÉKLETI MAE"
    )

    print(
        "============================================"
    )


    print(
        table.to_string(
            index=False
        )
    )


    print(
        "============================================"
    )


# ------------------------------------------------------------
# 22. TOP HŐMÉRSÉKLETI ELTÉRÉSEK
# ------------------------------------------------------------

def print_largest_temperature_differences(
    comparison: pd.DataFrame,
    top_n: int = 10,
) -> None:
    """
    Megkeresi azokat a rekordokat,
    ahol a friss CDS és a helyi CDS
    között a legnagyobb a hőmérsékleti eltérés.

    Ugyanazon sorban a GEE érték is látható.
    """


    diff_column = (
        "diff_fresh_minus_local_t2m_c"
    )


    indices = (
        comparison[
            diff_column
        ]
        .abs()
        .nlargest(
            top_n
        )
        .index
    )


    table = comparison.loc[
        indices,
        [
            "valid_time",
            "latitude",
            "longitude",

            "fresh_t2m_c",
            "local_t2m_c",
            "gee_t2m_c",

            "diff_fresh_minus_local_t2m_c",
            "diff_fresh_minus_gee_t2m_c",
        ],
    ]


    print()

    print(
        "============================================"
    )

    print(
        f"TOP {top_n} HŐMÉRSÉKLETI KONTROLLREKORD"
    )

    print(
        "============================================"
    )


    print(
        table.to_string(
            index=False
        )
    )


    print(
        "============================================"
    )


# ------------------------------------------------------------
# 23. ADATMINŐSÉGI KONTROLL
# ------------------------------------------------------------

def print_quality_summary(
    comparison: pd.DataFrame,
) -> None:
    """
    Ellenőrzi a háromoldalú összehasonlítás
    szerkezeti épségét.
    """


    missing = (
        comparison
        .isna()
        .sum()
        .sum()
    )


    duplicates = (
        comparison
        .duplicated(
            subset=[
                "valid_time",
                "latitude",
                "longitude",
            ]
        )
        .sum()
    )


    hours = (
        comparison[
            "valid_time"
        ]
        .nunique()
    )


    points = (
        comparison[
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
        "============================================"
    )

    print(
        "ADATMINŐSÉGI KONTROLL"
    )

    print(
        "============================================"
    )


    print(
        f"Rekordok: "
        f"{len(comparison):,} / {EXPECTED_ROWS:,}"
    )


    print(
        f"Órák: "
        f"{hours} / {EXPECTED_HOURS}"
    )


    print(
        f"Rácspontok: "
        f"{points} / {EXPECTED_GRID_POINTS}"
    )


    print(
        f"Hiányzó értékek: "
        f"{missing}"
    )


    print(
        f"Duplikált rekordok: "
        f"{duplicates}"
    )


    print(
        "============================================"
    )


# ------------------------------------------------------------
# 24. EREDMÉNYEK MENTÉSE
# ------------------------------------------------------------

def save_results(
    comparison: pd.DataFrame,
    summary_df: pd.DataFrame,
    hourly_df: pd.DataFrame,
    paths: dict[str, Path],
) -> None:
    """
    Elmenti:

        teljes összehasonlítást
        összesített statisztikát
        óránkénti statisztikát
    """


    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    comparison.to_csv(
        paths[
            "comparison_csv"
        ],
        index=False,
    )


    summary_df.to_csv(
        paths[
            "summary_csv"
        ],
        index=False,
    )


    hourly_df.to_csv(
        paths[
            "hourly_csv"
        ],
        index=False,
    )


    print()

    print(
        "Eredmények elmentve:"
    )


    print(
        f"  Teljes összehasonlítás:"
        f"\n    {paths['comparison_csv']}"
    )


    print(
        f"  Összesített statisztika:"
        f"\n    {paths['summary_csv']}"
    )


    print(
        f"  Óránkénti statisztika:"
        f"\n    {paths['hourly_csv']}"
    )


# ------------------------------------------------------------
# 25. MAIN
# ------------------------------------------------------------

def main() -> None:
    """
    Teljes háromoldalú ERA5 kontroll.
    """


    # --------------------------------------------------------
    # Argumentumok
    # --------------------------------------------------------

    args = parse_arguments()


    # --------------------------------------------------------
    # Dátum
    # --------------------------------------------------------

    test_date = validate_date(
        args.date
    )


    # --------------------------------------------------------
    # Fájlutak
    # --------------------------------------------------------

    paths = create_paths(
        test_date
    )


    print()

    print(
        "============================================"
    )

    print(
        "ERA5 HÁROMOLDALÚ KONTROLL"
    )

    print(
        "FRISS CDS ↔ HELYI CDS ↔ GEE"
    )

    print(
        f"Dátum: "
        f"{test_date.strftime('%Y-%m-%d')}"
    )

    print(
        "============================================"
    )


    # --------------------------------------------------------
    # 1. CDS letöltés vagy meglévő fájl
    # --------------------------------------------------------

    download_fresh_cds(

        test_date,

        paths[
            "fresh_download"
        ],

        args.refresh,
    )


    # --------------------------------------------------------
    # 2. ZIP / NetCDF felismerés
    # --------------------------------------------------------

    netcdf_files = prepare_fresh_cds_netcdf_files(

        paths[
            "fresh_download"
        ],

        paths[
            "extracted_dir"
        ],
    )


    # --------------------------------------------------------
    # 3. Friss CDS feldolgozása
    # --------------------------------------------------------

    fresh_df = load_fresh_cds(
        netcdf_files
    )


    # --------------------------------------------------------
    # 4. Régi helyi CDS
    # --------------------------------------------------------

    local_df = load_local_cds(
        test_date
    )


    # --------------------------------------------------------
    # 5. Google Earth Engine
    # --------------------------------------------------------

    gee_df = load_gee_day(
        test_date,
        local_df,
    )


    # --------------------------------------------------------
    # 6. Háromoldalú merge
    # --------------------------------------------------------

    comparison = merge_all_sources(
        fresh_df,
        local_df,
        gee_df,
    )


    # --------------------------------------------------------
    # 7. Különbségek
    # --------------------------------------------------------

    comparison = calculate_differences(
        comparison
    )


    # --------------------------------------------------------
    # 8. Adatminőség
    # --------------------------------------------------------

    print_quality_summary(
        comparison
    )


    # --------------------------------------------------------
    # 9. Összesített statisztikák
    # --------------------------------------------------------

    summary_df = create_summary(
        comparison
    )


    print_summary(
        summary_df
    )


    # --------------------------------------------------------
    # 10. Óránkénti statisztikák
    # --------------------------------------------------------

    hourly_df = create_hourly_summary(
        comparison
    )


    print_hourly_temperature_summary(
        hourly_df
    )


    # --------------------------------------------------------
    # 11. Legnagyobb hőmérsékleti eltérések
    # --------------------------------------------------------

    print_largest_temperature_differences(
        comparison,
        top_n=10,
    )


    # --------------------------------------------------------
    # 12. Mentés
    # --------------------------------------------------------

    save_results(
        comparison,
        summary_df,
        hourly_df,
        paths,
    )


    # --------------------------------------------------------
    # ZÁRÓ ÖSSZEFOGLALÓ
    # --------------------------------------------------------

    print()

    print(
        "============================================"
    )

    print(
        "KONTROLL SIKERESEN BEFEJEZŐDÖTT"
    )

    print(
        "============================================"
    )


    print(
        f"Dátum: "
        f"{test_date.strftime('%Y-%m-%d')}"
    )


    print(
        f"Összehasonlított rekordok: "
        f"{len(comparison):,}"
    )


    print()

    print(
        "A döntéshez a legfontosabb:"
    )


    print(
        "  FRISS CDS ↔ HELYI CDS MAE"
    )


    print(
        "  FRISS CDS ↔ GEE MAE"
    )


    print()

    print(
        "Amelyik közelebb van nullához,"
    )


    print(
        "az egyezik jobban a CDS jelenlegi "
        "adatállapotával."
    )


    print(
        "============================================"
    )

    print()


# ------------------------------------------------------------
# 26. SCRIPT BELÉPÉSI PONT
# ------------------------------------------------------------

if __name__ == "__main__":
    main()