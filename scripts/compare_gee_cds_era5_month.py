# ------------------------------------------------------------
# GOOGLE EARTH ENGINE ↔ CDS ERA5 HAVI VALIDÁCIÓ
# DOLOMITOK VIZSGÁLATI RÉGIÓ
# ------------------------------------------------------------
#
# A script célja:
#
#   egy teljes hónapra,
#   napi aggregációban,
#   ugyanazon 50 ERA5 rácsponton
#
# összehasonlítani:
#
#   1. a helyi CDS-alapú, már validált
#      Daily Gold Grid datasetet,
#
#   2. a Google Earth Engine
#      ECMWF/ERA5/HOURLY adatforrásából
#      szerveroldalon előállított napi adatokat.
#
#
# ------------------------------------------------------------
# MIÉRT NAPI AGGREGÁCIÓ?
# ------------------------------------------------------------
#
# Egy teljes januári hónap esetén az órás adat:
#
#   31 nap
#   ×
#   24 óra
#   ×
#   50 rácspont
#   =
#   37 200 rekord
#
#
# Nem szükséges azonban mind a 744 órás ERA5 image-et
# külön-külön letölteni Pythonba.
#
# Ehelyett:
#
#   ERA5 HOURLY
#       │
#       ▼
#   GEE szerveroldali napi aggregáció
#       │
#       ▼
#   31 × 50 napi rekord
#       │
#       ▼
#   CDS Daily Gold Grid összehasonlítás
#
#
# Január esetén:
#
#   31 nap × 50 rácspont = 1550 rekord
#
#
# Ez sokkal hatékonyabb, és közelebb áll
# a későbbi több évtizedes feldolgozás
# tényleges architektúrájához.
#
#
# ------------------------------------------------------------
# HASZNÁLAT
# ------------------------------------------------------------
#
# Példa:
#
#   python scripts/compare_gee_cds_era5_month.py \
#       --month 2025-01
#
#
# A --month paraméter formátuma:
#
#   YYYY-MM
#
#
# Jelenleg a helyi CDS Daily Gold Grid
# 2025-ös adatokat tartalmaz,
# ezért jelenleg 2025-ös hónapokat tesztelünk.
#
#
# ------------------------------------------------------------
# ÖSSZEHASONLÍTOTT NAPI VÁLTOZÓK
# ------------------------------------------------------------
#
# Hőmérséklet:
#
#   avg_temp_c
#   min_temp_c
#   max_temp_c
#
#
# Csapadék:
#
#   daily_precipitation_mm
#
#
# Szél:
#
#   avg_wind_speed_10m
#   max_wind_speed_10m
#   avg_u10
#   avg_v10
#
#
# Felszíni légnyomás:
#
#   avg_surface_pressure_pa
#
#
# ------------------------------------------------------------
# STATISZTIKÁK
# ------------------------------------------------------------
#
# Minden változóra automatikusan számítjuk:
#
#   - MAE
#   - RMSE
#   - Bias
#   - Maximum abszolút eltérés
#   - Pearson-korreláció
#
#
# Emellett:
#
#   - naponta is kiszámítjuk az MAE értékeket,
#   - ellenőrizzük a rekordok számát,
#   - ellenőrizzük a hiányzó adatokat,
#   - ellenőrizzük a duplikációkat,
#   - ellenőrizzük a 24 órás CDS aggregációt,
#   - kiírjuk a legnagyobb eltéréseket,
#   - CSV fájlokba mentjük az eredményeket.
#
# ------------------------------------------------------------


# ------------------------------------------------------------
# IMPORTOK
# ------------------------------------------------------------


# Argparse:
# parancssori argumentumok kezelésére.
import argparse


# Pathlib:
# fájl- és mappaútvonalak kezelésére.
from pathlib import Path


# NumPy:
# RMSE és egyéb numerikus műveletekhez.
import numpy as np


# Pandas:
# CDS adatok betöltésére,
# dátumkezelésre,
# összehasonlításokra,
# statisztikai táblákra.
import pandas as pd


# Google Earth Engine Python API.
import ee


# ------------------------------------------------------------
# 1. ÁLLANDÓ ALAPBEÁLLÍTÁSOK
# ------------------------------------------------------------


# Google Cloud projekt.
GCP_PROJECT = "dolomites-weather-thesis-2026"


# Google Earth Engine ERA5 dataset.
GEE_DATASET = "ECMWF/ERA5/HOURLY"


# ------------------------------------------------------------
# CDS napi Gold Grid
# ------------------------------------------------------------
#
# A már validált 2025-ös napi Dolomitok dataset.

CDS_GOLD_FILE = Path(
    "data/processed/yearly/"
    "gold_era5_dolomites_daily_grid_2025.parquet"
)


# ------------------------------------------------------------
# Validációs eredmények mappája
# ------------------------------------------------------------

OUTPUT_DIR = Path(
    "reports/validation"
)


# ------------------------------------------------------------
# Várt ERA5 rácspontok száma
# ------------------------------------------------------------

EXPECTED_GRID_POINTS = 50


# ------------------------------------------------------------
# Egy teljes nap óráinak száma
# ------------------------------------------------------------

EXPECTED_HOURS_PER_DAY = 24


# ------------------------------------------------------------
# 2. PARANCSSORI ARGUMENTUMOK
# ------------------------------------------------------------

def parse_arguments() -> argparse.Namespace:
    """
    Beolvassa a parancssori argumentumokat.

    Kötelező argumentum:

        --month YYYY-MM

    Példa:

        python scripts/compare_gee_cds_era5_month.py \
            --month 2025-01
    """


    parser = argparse.ArgumentParser(

        description=(
            "Google Earth Engine ERA5 és "
            "CDS ERA5 havi napi aggregált "
            "adatainak összehasonlítása."
        )
    )


    parser.add_argument(

        "--month",

        required=True,

        help=(
            "Az összehasonlítandó hónap "
            "YYYY-MM formátumban. "
            "Példa: 2025-01"
        ),
    )


    return parser.parse_args()


# ------------------------------------------------------------
# 3. HÓNAP VALIDÁLÁSA
# ------------------------------------------------------------

def validate_month(
    month_string: str,
) -> pd.Period:
    """
    Ellenőrzi a megadott hónapot.

    Elvárt formátum:

        YYYY-MM

    Jelenleg csak 2025 fogadható el,
    mert a helyi CDS Gold Grid
    ezt az évet tartalmazza.
    """


    # --------------------------------------------------------
    # Formátum ellenőrzése
    # --------------------------------------------------------

    try:

        month = pd.Period(
            month_string,
            freq="M",
        )

    except Exception as exc:

        raise ValueError(
            f"Hibás hónapformátum: {month_string}. "
            "A várt formátum: YYYY-MM"
        ) from exc


    # --------------------------------------------------------
    # Ellenőrizzük, hogy pontosan YYYY-MM
    # formátumban érkezett-e.
    # --------------------------------------------------------

    normalized_string = (
        month.strftime(
            "%Y-%m"
        )
    )


    if normalized_string != month_string:

        raise ValueError(
            f"Hibás hónapformátum: {month_string}. "
            "A várt formátum: YYYY-MM"
        )


    # --------------------------------------------------------
    # Jelenlegi helyi dataset: 2025
    # --------------------------------------------------------

    if month.year != 2025:

        raise ValueError(
            "A jelenlegi CDS Daily Gold Grid "
            "csak 2025-ös adatokat tartalmaz. "
            f"Megadott hónap: {month_string}"
        )


    return month


# ------------------------------------------------------------
# 4. KIMENETI FÁJLNEVEK
# ------------------------------------------------------------

def create_output_files(
    month: pd.Period,
) -> dict[str, Path]:
    """
    Elkészíti az adott hónaphoz tartozó
    validációs fájlneveket.

    Példa:

        2025-01

    →

        gee_vs_cds_era5_2025_01_daily.csv

        gee_vs_cds_era5_2025_01_summary.csv

        gee_vs_cds_era5_2025_01_daily_mae.csv
    """


    month_slug = (
        month.strftime(
            "%Y_%m"
        )
    )


    return {

        "comparison": (
            OUTPUT_DIR
            /
            f"gee_vs_cds_era5_{month_slug}_daily.csv"
        ),

        "summary": (
            OUTPUT_DIR
            /
            f"gee_vs_cds_era5_{month_slug}_summary.csv"
        ),

        "daily_mae": (
            OUTPUT_DIR
            /
            f"gee_vs_cds_era5_{month_slug}_daily_mae.csv"
        ),
    }


# ------------------------------------------------------------
# 5. EARTH ENGINE INICIALIZÁLÁSA
# ------------------------------------------------------------

def initialize_earth_engine() -> None:
    """
    Inicializálja a Google Earth Engine API-t
    a GCP projekt használatával.
    """


    print(
        "Google Earth Engine inicializálása..."
    )


    ee.Initialize(
        project=GCP_PROJECT
    )


    print(
        "Google Earth Engine kapcsolat: OK"
    )


# ------------------------------------------------------------
# 6. CDS HAVI GOLD GRID BETÖLTÉSE
# ------------------------------------------------------------

def load_cds_month(
    month: pd.Period,
) -> pd.DataFrame:
    """
    Beolvassa a teljes 2025-ös
    Daily Gold Grid datasetet,
    majd kiválasztja a megadott hónapot.
    """


    # --------------------------------------------------------
    # Fájl meglétének ellenőrzése
    # --------------------------------------------------------

    if not CDS_GOLD_FILE.exists():

        raise FileNotFoundError(
            f"Hiányzó CDS Daily Gold Grid: "
            f"{CDS_GOLD_FILE}"
        )


    print()

    print(
        f"CDS Gold Grid betöltése: "
        f"{CDS_GOLD_FILE}"
    )


    # --------------------------------------------------------
    # Parquet beolvasása
    # --------------------------------------------------------

    df = pd.read_parquet(
        CDS_GOLD_FILE
    )


    # --------------------------------------------------------
    # Dátum egységesítése
    # --------------------------------------------------------

    df["date_timestamp"] = pd.to_datetime(
        df["date"]
    )


    # --------------------------------------------------------
    # Hónap kiválasztása
    # --------------------------------------------------------

    month_mask = (
        df[
            "date_timestamp"
        ]
        .dt
        .to_period(
            "M"
        )
        ==
        month
    )


    month_df = df[
        month_mask
    ].copy()


    # --------------------------------------------------------
    # Merge-hez egységes date string
    # --------------------------------------------------------

    month_df["date"] = (
        month_df[
            "date_timestamp"
        ]
        .dt
        .strftime(
            "%Y-%m-%d"
        )
    )


    # --------------------------------------------------------
    # Segédoszlop már nem szükséges
    # --------------------------------------------------------

    month_df = month_df.drop(
        columns=[
            "date_timestamp"
        ]
    )


    # --------------------------------------------------------
    # Stabil rendezés
    # --------------------------------------------------------

    month_df = month_df.sort_values(
        [
            "date",
            "latitude",
            "longitude",
        ]
    ).reset_index(
        drop=True
    )


    # --------------------------------------------------------
    # Elvárt napok száma
    # --------------------------------------------------------

    expected_days = (
        month.days_in_month
    )


    # --------------------------------------------------------
    # Elvárt rekordmennyiség
    # --------------------------------------------------------

    expected_rows = (
        expected_days
        *
        EXPECTED_GRID_POINTS
    )


    print(
        f"CDS hónap: "
        f"{month.strftime('%Y-%m')}"
    )


    print(
        f"Napok száma: "
        f"{expected_days}"
    )


    print(
        f"CDS rekordok száma: "
        f"{len(month_df):,}"
    )


    print(
        f"Várt rekordok száma: "
        f"{expected_rows:,}"
    )


    # --------------------------------------------------------
    # Rekordmennyiség ellenőrzése
    # --------------------------------------------------------

    if len(month_df) != expected_rows:

        raise ValueError(
            f"Hibás CDS havi rekordmennyiség: "
            f"{len(month_df):,}; "
            f"várt: {expected_rows:,}"
        )


    # --------------------------------------------------------
    # Napok számának ellenőrzése
    # --------------------------------------------------------

    unique_days = (
        month_df[
            "date"
        ]
        .nunique()
    )


    if unique_days != expected_days:

        raise ValueError(
            f"Hibás CDS napszám: "
            f"{unique_days}; "
            f"várt: {expected_days}"
        )


    # --------------------------------------------------------
    # Rácspontok száma
    # --------------------------------------------------------

    grid_points = (
        month_df[
            [
                "latitude",
                "longitude",
            ]
        ]
        .drop_duplicates()
    )


    grid_point_count = len(
        grid_points
    )


    print(
        f"CDS rácspontok száma: "
        f"{grid_point_count}"
    )


    if grid_point_count != EXPECTED_GRID_POINTS:

        raise ValueError(
            f"Hibás CDS rácspontszám: "
            f"{grid_point_count}; "
            f"várt: {EXPECTED_GRID_POINTS}"
        )


    # --------------------------------------------------------
    # Duplikáció ellenőrzése
    # --------------------------------------------------------

    duplicate_count = (
        month_df
        .duplicated(
            subset=[
                "date",
                "latitude",
                "longitude",
            ]
        )
        .sum()
    )


    print(
        f"CDS duplikált napi rekordok: "
        f"{duplicate_count}"
    )


    if duplicate_count != 0:

        raise ValueError(
            "Duplikált CDS napi rekordok találhatók."
        )


    # --------------------------------------------------------
    # Hiányzó értékek
    # --------------------------------------------------------

    required_columns = [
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


    missing_count = (
        month_df[
            required_columns
        ]
        .isna()
        .sum()
        .sum()
    )


    print(
        f"CDS hiányzó értékek: "
        f"{missing_count}"
    )


    if missing_count != 0:

        raise ValueError(
            "Hiányzó érték található "
            "a CDS havi Gold Grid datasetben."
        )


    # --------------------------------------------------------
    # 24 órás napi aggregáció ellenőrzése
    # --------------------------------------------------------

    invalid_hour_count = (
        month_df[
            month_df[
                "hour_count"
            ]
            !=
            EXPECTED_HOURS_PER_DAY
        ]
        .shape[0]
    )


    print(
        f"Nem 24 órából készült CDS rekordok: "
        f"{invalid_hour_count}"
    )


    if invalid_hour_count != 0:

        raise ValueError(
            "Nem minden CDS napi Gold rekord "
            "24 órából készült."
        )


    return month_df


# ------------------------------------------------------------
# 7. ERA5 RÁCSPONTOK KINYERÉSE
# ------------------------------------------------------------

def get_grid_points(
    cds_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    A CDS Gold Gridből kinyeri
    az 50 egyedi ERA5 koordinátát.
    """


    grid_points = (
        cds_df[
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
        .reset_index(
            drop=True
        )
    )


    return grid_points


# ------------------------------------------------------------
# 8. GEE FEATURECOLLECTION LÉTREHOZÁSA
# ------------------------------------------------------------

def create_gee_points(
    grid_points: pd.DataFrame,
) -> ee.FeatureCollection:
    """
    A CDS-ben szereplő pontos ERA5
    koordinátákból Earth Engine
    FeatureCollectiont készít.

    Nem generálunk új rácsot.

    Pontosan ugyanazt az 50 koordinátát
    használjuk, amely a CDS datasetben van.
    """


    features = []


    for _, row in grid_points.iterrows():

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


        # ----------------------------------------------------
        # Pontgeometria
        # ----------------------------------------------------

        point = ee.Geometry.Point(
            [
                longitude,
                latitude,
            ]
        )


        # ----------------------------------------------------
        # Feature
        # ----------------------------------------------------

        feature = ee.Feature(
            point,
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
# 9. SZÉLSEBESSÉG BAND HOZZÁADÁSA
# ------------------------------------------------------------

def add_wind_speed_band(
    image: ee.Image,
) -> ee.Image:
    """
    Az U és V szélkomponensekből
    kiszámítja a 10 méteres
    horizontális szélsebességet.

    Képlet:

        sqrt(u10² + v10²)
    """


    u = image.select(
        "u_component_of_wind_10m"
    )


    v = image.select(
        "v_component_of_wind_10m"
    )


    wind_speed = (
        u
        .pow(2)
        .add(
            v.pow(2)
        )
        .sqrt()
        .rename(
            "wind_speed_10m"
        )
    )


    return image.addBands(
        wind_speed
    )


# ------------------------------------------------------------
# 10. GEE NAPI IMAGE ELŐÁLLÍTÁSA
# ------------------------------------------------------------

def create_daily_gee_image(
    day_start: str,
    day_end: str,
) -> ee.Image:
    """
    Egyetlen nap 24 órás ERA5 adatából
    napi aggregált Earth Engine image-et készít.

    Előállított bandek:

        gee_avg_temp_c
        gee_min_temp_c
        gee_max_temp_c
        gee_daily_precipitation_mm
        gee_avg_wind_speed_10m
        gee_max_wind_speed_10m
        gee_avg_u10
        gee_avg_v10
        gee_avg_surface_pressure_pa
    """


    # --------------------------------------------------------
    # Órás ERA5 collection
    # --------------------------------------------------------

    collection = (
        ee.ImageCollection(
            GEE_DATASET
        )
        .filterDate(
            day_start,
            day_end,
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


    # --------------------------------------------------------
    # 24 órás teljesség ellenőrzése
    # --------------------------------------------------------

    image_count = (
        collection
        .size()
        .getInfo()
    )


    if image_count != EXPECTED_HOURS_PER_DAY:

        raise ValueError(
            f"Hibás GEE óraszám "
            f"{day_start} napon: "
            f"{image_count}; "
            f"várt: {EXPECTED_HOURS_PER_DAY}"
        )


    # --------------------------------------------------------
    # Az eredeti ERA5 projekció
    # --------------------------------------------------------
    #
    # Ezt később a mintavételhez is használjuk.

    first_image = ee.Image(
        collection.first()
    )


    native_projection = (
        first_image
        .select(
            "temperature_2m"
        )
        .projection()
    )


    # --------------------------------------------------------
    # HŐMÉRSÉKLET
    # --------------------------------------------------------
    #
    # ERA5:
    # Kelvin
    #
    # Gold:
    # Celsius
    #
    # Ezért 273.15 K levonása szükséges.

    temperature_collection = (
        collection.select(
            "temperature_2m"
        )
    )


    avg_temp_c = (
        temperature_collection
        .mean()
        .subtract(
            273.15
        )
        .rename(
            "gee_avg_temp_c"
        )
    )


    min_temp_c = (
        temperature_collection
        .min()
        .subtract(
            273.15
        )
        .rename(
            "gee_min_temp_c"
        )
    )


    max_temp_c = (
        temperature_collection
        .max()
        .subtract(
            273.15
        )
        .rename(
            "gee_max_temp_c"
        )
    )


    # --------------------------------------------------------
    # CSAPADÉK
    # --------------------------------------------------------
    #
    # Az órás total_precipitation értékeket
    # napi szinten ÖSSZEADJUK.
    #
    # Nem átlagoljuk.
    #
    # ERA5:
    # méter
    #
    # Gold:
    # milliméter
    #
    # ezért ×1000.

    daily_precipitation_mm = (
        collection
        .select(
            "total_precipitation"
        )
        .sum()
        .multiply(
            1000.0
        )
        .rename(
            "gee_daily_precipitation_mm"
        )
    )


    # --------------------------------------------------------
    # FELSZÍNI LÉGNYOMÁS
    # --------------------------------------------------------

    avg_surface_pressure_pa = (
        collection
        .select(
            "surface_pressure"
        )
        .mean()
        .rename(
            "gee_avg_surface_pressure_pa"
        )
    )


    # --------------------------------------------------------
    # ÁTLAGOS U SZÉLKOMPONENS
    # --------------------------------------------------------

    avg_u10 = (
        collection
        .select(
            "u_component_of_wind_10m"
        )
        .mean()
        .rename(
            "gee_avg_u10"
        )
    )


    # --------------------------------------------------------
    # ÁTLAGOS V SZÉLKOMPONENS
    # --------------------------------------------------------

    avg_v10 = (
        collection
        .select(
            "v_component_of_wind_10m"
        )
        .mean()
        .rename(
            "gee_avg_v10"
        )
    )


    # --------------------------------------------------------
    # SZÉLSEBESSÉG
    # --------------------------------------------------------
    #
    # Előbb minden órára kiszámítjuk:
    #
    #   sqrt(u² + v²)
    #
    # majd ezekből készítünk:
    #
    #   napi átlagot
    #   napi maximumot.
    #
    # Ez megfelel a CDS Gold pipeline logikájának.
    # Nem a napi átlagos U és V komponensből
    # számolunk egyetlen szélsebességet.

    wind_collection = (
        collection.map(
            add_wind_speed_band
        )
    )


    avg_wind_speed = (
        wind_collection
        .select(
            "wind_speed_10m"
        )
        .mean()
        .rename(
            "gee_avg_wind_speed_10m"
        )
    )


    max_wind_speed = (
        wind_collection
        .select(
            "wind_speed_10m"
        )
        .max()
        .rename(
            "gee_max_wind_speed_10m"
        )
    )


    # --------------------------------------------------------
    # NAPI IMAGE ÖSSZEÁLLÍTÁSA
    # --------------------------------------------------------

    daily_image = ee.Image.cat(
        [
            avg_temp_c,
            min_temp_c,
            max_temp_c,
            daily_precipitation_mm,
            avg_wind_speed,
            max_wind_speed,
            avg_u10,
            avg_v10,
            avg_surface_pressure_pa,
        ]
    )


    # --------------------------------------------------------
    # Natív ERA5 projekció megőrzése
    # --------------------------------------------------------

    daily_image = (
        daily_image
        .setDefaultProjection(
            native_projection
        )
    )


    return daily_image


# ------------------------------------------------------------
# 11. GEE HAVI NAPI ADATOK MINTAVÉTELE
# ------------------------------------------------------------

def sample_gee_month(
    month: pd.Period,
    gee_points: ee.FeatureCollection,
) -> pd.DataFrame:
    """
    A megadott hónap minden napjára
    elkészíti a napi aggregált ERA5 image-et,
    majd mintát vesz az 50 CDS rácsponton.
    """


    print()

    print(
        "GEE havi napi aggregáció és mintavétel..."
    )


    rows = []


    # --------------------------------------------------------
    # Hónap első napja
    # --------------------------------------------------------

    month_start = (
        month.start_time
        .normalize()
    )


    # --------------------------------------------------------
    # Napok feldolgozása
    # --------------------------------------------------------

    for day_index in range(
        month.days_in_month
    ):


        # ----------------------------------------------------
        # Aktuális nap
        # ----------------------------------------------------

        current_day = (
            month_start
            +
            pd.Timedelta(
                days=day_index
            )
        )


        # ----------------------------------------------------
        # Következő nap
        # ----------------------------------------------------

        next_day = (
            current_day
            +
            pd.Timedelta(
                days=1
            )
        )


        # ----------------------------------------------------
        # GEE dátumformátum
        # ----------------------------------------------------

        day_start = (
            current_day
            .strftime(
                "%Y-%m-%d"
            )
        )


        day_end = (
            next_day
            .strftime(
                "%Y-%m-%d"
            )
        )


        print(
            f"GEE napi aggregáció: "
            f"{day_start}"
        )


        # ----------------------------------------------------
        # Napi aggregált ERA5 image
        # ----------------------------------------------------

        daily_image = create_daily_gee_image(
            day_start,
            day_end,
        )


        # ----------------------------------------------------
        # ERA5 projekció
        # ----------------------------------------------------

        projection = (
            daily_image
            .select(
                "gee_avg_temp_c"
            )
            .projection()
        )


        # ----------------------------------------------------
        # 50 rácspont mintavétele
        # ----------------------------------------------------

        sampled = (
            daily_image
            .sampleRegions(

                collection=gee_points,

                properties=[
                    "latitude",
                    "longitude",
                ],

                projection=projection,

                geometries=False,
            )
        )


        # ----------------------------------------------------
        # Earth Engine → Python
        # ----------------------------------------------------

        sampled_info = (
            sampled
            .getInfo()
        )


        features = (
            sampled_info[
                "features"
            ]
        )


        # ----------------------------------------------------
        # Pontszám ellenőrzése
        # ----------------------------------------------------

        if len(features) != EXPECTED_GRID_POINTS:

            raise ValueError(
                f"Hibás GEE rácspontszám "
                f"{day_start} napon: "
                f"{len(features)}; "
                f"várt: {EXPECTED_GRID_POINTS}"
            )


        # ----------------------------------------------------
        # Feature-ek DataFrame rekordokká alakítása
        # ----------------------------------------------------

        for feature in features:

            props = (
                feature[
                    "properties"
                ]
            )


            rows.append(
                {
                    "date": day_start,

                    "latitude": float(
                        props[
                            "latitude"
                        ]
                    ),

                    "longitude": float(
                        props[
                            "longitude"
                        ]
                    ),

                    "gee_avg_temp_c": float(
                        props[
                            "gee_avg_temp_c"
                        ]
                    ),

                    "gee_min_temp_c": float(
                        props[
                            "gee_min_temp_c"
                        ]
                    ),

                    "gee_max_temp_c": float(
                        props[
                            "gee_max_temp_c"
                        ]
                    ),

                    "gee_daily_precipitation_mm": float(
                        props[
                            "gee_daily_precipitation_mm"
                        ]
                    ),

                    "gee_avg_wind_speed_10m": float(
                        props[
                            "gee_avg_wind_speed_10m"
                        ]
                    ),

                    "gee_max_wind_speed_10m": float(
                        props[
                            "gee_max_wind_speed_10m"
                        ]
                    ),

                    "gee_avg_u10": float(
                        props[
                            "gee_avg_u10"
                        ]
                    ),

                    "gee_avg_v10": float(
                        props[
                            "gee_avg_v10"
                        ]
                    ),

                    "gee_avg_surface_pressure_pa": float(
                        props[
                            "gee_avg_surface_pressure_pa"
                        ]
                    ),
                }
            )


    # --------------------------------------------------------
    # DataFrame
    # --------------------------------------------------------

    gee_df = pd.DataFrame(
        rows
    )


    # --------------------------------------------------------
    # Stabil rendezés
    # --------------------------------------------------------

    gee_df = gee_df.sort_values(
        [
            "date",
            "latitude",
            "longitude",
        ]
    ).reset_index(
        drop=True
    )


    # --------------------------------------------------------
    # Elvárt rekordmennyiség
    # --------------------------------------------------------

    expected_rows = (
        month.days_in_month
        *
        EXPECTED_GRID_POINTS
    )


    print()

    print(
        f"GEE napi rekordok száma: "
        f"{len(gee_df):,}"
    )


    print(
        f"Várt GEE napi rekordok száma: "
        f"{expected_rows:,}"
    )


    if len(gee_df) != expected_rows:

        raise ValueError(
            f"Hibás GEE rekordmennyiség: "
            f"{len(gee_df):,}; "
            f"várt: {expected_rows:,}"
        )


    # --------------------------------------------------------
    # Hiányzó értékek
    # --------------------------------------------------------

    missing_count = (
        gee_df
        .isna()
        .sum()
        .sum()
    )


    print(
        f"GEE hiányzó értékek: "
        f"{missing_count}"
    )


    if missing_count != 0:

        raise ValueError(
            "Hiányzó érték található "
            "a GEE havi napi datasetben."
        )


    # --------------------------------------------------------
    # Duplikáció
    # --------------------------------------------------------

    duplicate_count = (
        gee_df
        .duplicated(
            subset=[
                "date",
                "latitude",
                "longitude",
            ]
        )
        .sum()
    )


    print(
        f"GEE duplikált rekordok: "
        f"{duplicate_count}"
    )


    if duplicate_count != 0:

        raise ValueError(
            "Duplikált GEE napi rekordok találhatók."
        )


    return gee_df


# ------------------------------------------------------------
# 12. CDS ÉS GEE ÖSSZEKAPCSOLÁSA
# ------------------------------------------------------------

def merge_datasets(
    cds_df: pd.DataFrame,
    gee_df: pd.DataFrame,
    month: pd.Period,
) -> pd.DataFrame:
    """
    A CDS és GEE napi dataseteket összekapcsolja:

        date
        latitude
        longitude

    alapján.
    """


    # --------------------------------------------------------
    # CDS összehasonlításhoz szükséges oszlopok
    # --------------------------------------------------------

    cds_compare = cds_df[
        [
            "date",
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
        ]
    ].copy()


    # --------------------------------------------------------
    # CDS oszlopnevek egyértelműsítése
    # --------------------------------------------------------

    cds_compare = cds_compare.rename(
        columns={
            "avg_temp_c":
                "cds_avg_temp_c",

            "min_temp_c":
                "cds_min_temp_c",

            "max_temp_c":
                "cds_max_temp_c",

            "daily_precipitation_mm":
                "cds_daily_precipitation_mm",

            "avg_wind_speed_10m":
                "cds_avg_wind_speed_10m",

            "max_wind_speed_10m":
                "cds_max_wind_speed_10m",

            "avg_u10":
                "cds_avg_u10",

            "avg_v10":
                "cds_avg_v10",

            "avg_surface_pressure_pa":
                "cds_avg_surface_pressure_pa",
        }
    )


    # --------------------------------------------------------
    # Merge
    # --------------------------------------------------------

    comparison = pd.merge(

        cds_compare,

        gee_df,

        on=[
            "date",
            "latitude",
            "longitude",
        ],

        how="inner",

        validate="one_to_one",
    )


    # --------------------------------------------------------
    # Elvárt rekordmennyiség
    # --------------------------------------------------------

    expected_rows = (
        month.days_in_month
        *
        EXPECTED_GRID_POINTS
    )


    print()

    print(
        f"Összekapcsolt rekordok száma: "
        f"{len(comparison):,}"
    )


    if len(comparison) != expected_rows:

        raise ValueError(
            f"Hibás merge rekordmennyiség: "
            f"{len(comparison):,}; "
            f"várt: {expected_rows:,}"
        )


    return comparison


# ------------------------------------------------------------
# 13. ELTÉRÉSEK KISZÁMÍTÁSA
# ------------------------------------------------------------

def calculate_differences(
    comparison: pd.DataFrame,
) -> pd.DataFrame:
    """
    Kiszámítja a GEE - CDS különbségeket
    minden vizsgált napi változóra.
    """


    result = comparison.copy()


    # --------------------------------------------------------
    # Átlaghőmérséklet
    # --------------------------------------------------------

    result[
        "diff_avg_temp_c"
    ] = (
        result[
            "gee_avg_temp_c"
        ]
        -
        result[
            "cds_avg_temp_c"
        ]
    )


    # --------------------------------------------------------
    # Minimum hőmérséklet
    # --------------------------------------------------------

    result[
        "diff_min_temp_c"
    ] = (
        result[
            "gee_min_temp_c"
        ]
        -
        result[
            "cds_min_temp_c"
        ]
    )


    # --------------------------------------------------------
    # Maximum hőmérséklet
    # --------------------------------------------------------

    result[
        "diff_max_temp_c"
    ] = (
        result[
            "gee_max_temp_c"
        ]
        -
        result[
            "cds_max_temp_c"
        ]
    )


    # --------------------------------------------------------
    # Napi csapadék
    # --------------------------------------------------------

    result[
        "diff_daily_precipitation_mm"
    ] = (
        result[
            "gee_daily_precipitation_mm"
        ]
        -
        result[
            "cds_daily_precipitation_mm"
        ]
    )


    # --------------------------------------------------------
    # Átlagos szélsebesség
    # --------------------------------------------------------

    result[
        "diff_avg_wind_speed_10m"
    ] = (
        result[
            "gee_avg_wind_speed_10m"
        ]
        -
        result[
            "cds_avg_wind_speed_10m"
        ]
    )


    # --------------------------------------------------------
    # Maximum szélsebesség
    # --------------------------------------------------------

    result[
        "diff_max_wind_speed_10m"
    ] = (
        result[
            "gee_max_wind_speed_10m"
        ]
        -
        result[
            "cds_max_wind_speed_10m"
        ]
    )


    # --------------------------------------------------------
    # Átlagos U komponens
    # --------------------------------------------------------

    result[
        "diff_avg_u10"
    ] = (
        result[
            "gee_avg_u10"
        ]
        -
        result[
            "cds_avg_u10"
        ]
    )


    # --------------------------------------------------------
    # Átlagos V komponens
    # --------------------------------------------------------

    result[
        "diff_avg_v10"
    ] = (
        result[
            "gee_avg_v10"
        ]
        -
        result[
            "cds_avg_v10"
        ]
    )


    # --------------------------------------------------------
    # Átlagos felszíni légnyomás
    # --------------------------------------------------------

    result[
        "diff_avg_surface_pressure_pa"
    ] = (
        result[
            "gee_avg_surface_pressure_pa"
        ]
        -
        result[
            "cds_avg_surface_pressure_pa"
        ]
    )


    return result


# ------------------------------------------------------------
# 14. METRIKA DEFINÍCIÓK
# ------------------------------------------------------------

def get_metric_definitions() -> list[dict]:
    """
    Egy központi listában definiálja
    az összes összehasonlított változót.

    Így ugyanazt a listát használhatjuk:

        - havi statisztikákhoz,
        - napi MAE táblához,
        - CSV mentéshez,
        - legnagyobb eltérésekhez.
    """


    return [

        {
            "name": "Átlaghőmérséklet",
            "cds": "cds_avg_temp_c",
            "gee": "gee_avg_temp_c",
            "diff": "diff_avg_temp_c",
            "unit": "°C",
        },

        {
            "name": "Minimum hőmérséklet",
            "cds": "cds_min_temp_c",
            "gee": "gee_min_temp_c",
            "diff": "diff_min_temp_c",
            "unit": "°C",
        },

        {
            "name": "Maximum hőmérséklet",
            "cds": "cds_max_temp_c",
            "gee": "gee_max_temp_c",
            "diff": "diff_max_temp_c",
            "unit": "°C",
        },

        {
            "name": "Napi csapadék",
            "cds": "cds_daily_precipitation_mm",
            "gee": "gee_daily_precipitation_mm",
            "diff": "diff_daily_precipitation_mm",
            "unit": "mm",
        },

        {
            "name": "Átlagos szélsebesség",
            "cds": "cds_avg_wind_speed_10m",
            "gee": "gee_avg_wind_speed_10m",
            "diff": "diff_avg_wind_speed_10m",
            "unit": "m/s",
        },

        {
            "name": "Maximum szélsebesség",
            "cds": "cds_max_wind_speed_10m",
            "gee": "gee_max_wind_speed_10m",
            "diff": "diff_max_wind_speed_10m",
            "unit": "m/s",
        },

        {
            "name": "Átlagos U szélkomponens",
            "cds": "cds_avg_u10",
            "gee": "gee_avg_u10",
            "diff": "diff_avg_u10",
            "unit": "m/s",
        },

        {
            "name": "Átlagos V szélkomponens",
            "cds": "cds_avg_v10",
            "gee": "gee_avg_v10",
            "diff": "diff_avg_v10",
            "unit": "m/s",
        },

        {
            "name": "Átlagos felszíni légnyomás",
            "cds": "cds_avg_surface_pressure_pa",
            "gee": "gee_avg_surface_pressure_pa",
            "diff": "diff_avg_surface_pressure_pa",
            "unit": "Pa",
        },
    ]


# ------------------------------------------------------------
# 15. HAVI STATISZTIKAI ÖSSZEFOGLALÓ
# ------------------------------------------------------------

def calculate_monthly_summary(
    comparison: pd.DataFrame,
) -> pd.DataFrame:
    """
    Minden meteorológiai változóra kiszámítja:

        MAE
        RMSE
        Bias
        Maximum abszolút eltérés
        Korreláció
    """


    summary_rows = []


    for metric in get_metric_definitions():

        diff = (
            comparison[
                metric[
                    "diff"
                ]
            ]
        )


        cds_values = (
            comparison[
                metric[
                    "cds"
                ]
            ]
        )


        gee_values = (
            comparison[
                metric[
                    "gee"
                ]
            ]
        )


        # ----------------------------------------------------
        # MAE
        # ----------------------------------------------------

        mae = (
            diff
            .abs()
            .mean()
        )


        # ----------------------------------------------------
        # RMSE
        # ----------------------------------------------------

        rmse = float(
            np.sqrt(
                np.mean(
                    np.square(
                        diff
                    )
                )
            )
        )


        # ----------------------------------------------------
        # Bias
        #
        # GEE - CDS
        # ----------------------------------------------------

        bias = (
            diff
            .mean()
        )


        # ----------------------------------------------------
        # Maximum abszolút eltérés
        # ----------------------------------------------------

        max_abs = (
            diff
            .abs()
            .max()
        )


        # ----------------------------------------------------
        # Pearson-korreláció
        # ----------------------------------------------------

        correlation = (
            cds_values
            .corr(
                gee_values
            )
        )


        summary_rows.append(
            {
                "metric": metric["name"],
                "unit": metric["unit"],
                "mae": mae,
                "rmse": rmse,
                "bias": bias,
                "max_abs_difference": max_abs,
                "correlation": correlation,
            }
        )


    return pd.DataFrame(
        summary_rows
    )


# ------------------------------------------------------------
# 16. HAVI ÖSSZEFOGLALÓ KIÍRÁSA
# ------------------------------------------------------------

def print_monthly_summary(
    summary_df: pd.DataFrame,
) -> None:
    """
    Kiírja a teljes havi validáció
    fő statisztikai eredményeit.
    """


    print()

    print(
        "============================================"
    )

    print(
        "HAVi GEE ↔ CDS VALIDÁCIÓS STATISZTIKÁK"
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
            f"  MAE: "
            f"{row['mae']:.8f} "
            f"{row['unit']}"
        )


        print(
            f"  RMSE: "
            f"{row['rmse']:.8f} "
            f"{row['unit']}"
        )


        print(
            f"  Bias (GEE - CDS): "
            f"{row['bias']:.8f} "
            f"{row['unit']}"
        )


        print(
            f"  Maximum abszolút eltérés: "
            f"{row['max_abs_difference']:.8f} "
            f"{row['unit']}"
        )


        correlation = (
            row[
                "correlation"
            ]
        )


        if pd.isna(
            correlation
        ):

            correlation_text = "N/A"

        else:

            correlation_text = (
                f"{correlation:.10f}"
            )


        print(
            f"  Pearson-korreláció: "
            f"{correlation_text}"
        )


    print()

    print(
        "============================================"
    )


# ------------------------------------------------------------
# 17. NAPONKÉNTI MAE
# ------------------------------------------------------------

def calculate_daily_mae(
    comparison: pd.DataFrame,
) -> pd.DataFrame:
    """
    Naponta kiszámítja az átlagos
    abszolút eltérést minden változóra.

    Ez segít észrevenni például azt,
    ha egy konkrét napon nagyobb
    GEE ↔ CDS eltérés jelenik meg.
    """


    df = comparison.copy()


    # --------------------------------------------------------
    # Diff oszlopok abszolút értéke
    # --------------------------------------------------------

    diff_columns = [
        metric["diff"]
        for metric in get_metric_definitions()
    ]


    for column in diff_columns:

        df[
            column
        ] = (
            df[
                column
            ]
            .abs()
        )


    # --------------------------------------------------------
    # Naponta átlag
    # --------------------------------------------------------

    daily_mae = (
        df
        .groupby(
            "date"
        )[
            diff_columns
        ]
        .mean()
        .reset_index()
    )


    return daily_mae


# ------------------------------------------------------------
# 18. NAPONKÉNTI MAE KIÍRÁSA
# ------------------------------------------------------------

def print_daily_mae(
    daily_mae: pd.DataFrame,
) -> None:
    """
    Kiírja a napi MAE értékeket.

    A táblázat minden napra megmutatja,
    hogy átlagosan mekkora volt
    a GEE és CDS eltérése.
    """


    print()

    print(
        "============================================"
    )

    print(
        "NAPONKÉNTI ÁTLAGOS ABSZOLÚT ELTÉRÉS"
    )

    print(
        "============================================"
    )


    print(
        daily_mae.to_string(
            index=False
        )
    )


    print(
        "============================================"
    )


# ------------------------------------------------------------
# 19. LEGNAGYOBB ELTÉRÉSEK
# ------------------------------------------------------------

def print_largest_differences(
    comparison: pd.DataFrame,
    top_n: int = 5,
) -> None:
    """
    Minden vizsgált változóra kiírja
    az öt legnagyobb abszolút eltérést.

    Így nem kell külön python -c
    parancsokkal keresgélni a szélső értékeket.
    """


    print()

    print(
        "============================================"
    )

    print(
        f"LEGNAGYOBB ELTÉRÉSEK – TOP {top_n}"
    )

    print(
        "============================================"
    )


    for metric in get_metric_definitions():

        print()

        print(
            metric[
                "name"
            ]
        )


        # ----------------------------------------------------
        # Legnagyobb abszolút diff indexek
        # ----------------------------------------------------

        largest_indices = (
            comparison[
                metric[
                    "diff"
                ]
            ]
            .abs()
            .nlargest(
                top_n
            )
            .index
        )


        table = (
            comparison
            .loc[
                largest_indices,
                [
                    "date",
                    "latitude",
                    "longitude",
                    metric["cds"],
                    metric["gee"],
                    metric["diff"],
                ]
            ]
            .copy()
        )


        print(
            table.to_string(
                index=False
            )
        )


    print()

    print(
        "============================================"
    )


# ------------------------------------------------------------
# 20. ADATMINŐSÉGI ÖSSZEFOGLALÓ
# ------------------------------------------------------------

def print_quality_summary(
    comparison: pd.DataFrame,
    month: pd.Period,
) -> None:
    """
    Kiírja a havi validáció
    szerkezeti adatminőségi összefoglalóját.
    """


    expected_rows = (
        month.days_in_month
        *
        EXPECTED_GRID_POINTS
    )


    missing_values = (
        comparison
        .isna()
        .sum()
        .sum()
    )


    duplicate_rows = (
        comparison
        .duplicated(
            subset=[
                "date",
                "latitude",
                "longitude",
            ]
        )
        .sum()
    )


    unique_days = (
        comparison[
            "date"
        ]
        .nunique()
    )


    unique_points = (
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
        "ADATMINŐSÉGI ÖSSZEFOGLALÓ"
    )

    print(
        "============================================"
    )


    print(
        f"Vizsgált hónap: "
        f"{month.strftime('%Y-%m')}"
    )


    print(
        f"Napok száma: "
        f"{unique_days}"
    )


    print(
        f"ERA5 rácspontok: "
        f"{unique_points}"
    )


    print(
        f"Várt rekordok: "
        f"{expected_rows:,}"
    )


    print(
        f"Összekapcsolt rekordok: "
        f"{len(comparison):,}"
    )


    print(
        f"Hiányzó értékek: "
        f"{missing_values}"
    )


    print(
        f"Duplikált rekordok: "
        f"{duplicate_rows}"
    )


    print(
        "============================================"
    )


# ------------------------------------------------------------
# 21. EREDMÉNYEK MENTÉSE
# ------------------------------------------------------------

def save_results(
    comparison: pd.DataFrame,
    summary_df: pd.DataFrame,
    daily_mae: pd.DataFrame,
    output_files: dict[str, Path],
) -> None:
    """
    Elmenti a havi validáció eredményeit.
    """


    # --------------------------------------------------------
    # Kimeneti mappa
    # --------------------------------------------------------

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    # --------------------------------------------------------
    # Teljes napi összehasonlítás
    # --------------------------------------------------------

    comparison.to_csv(
        output_files[
            "comparison"
        ],
        index=False,
    )


    # --------------------------------------------------------
    # Havi statisztikai összefoglaló
    # --------------------------------------------------------

    summary_df.to_csv(
        output_files[
            "summary"
        ],
        index=False,
    )


    # --------------------------------------------------------
    # Naponkénti MAE
    # --------------------------------------------------------

    daily_mae.to_csv(
        output_files[
            "daily_mae"
        ],
        index=False,
    )


    print()

    print(
        "Validációs fájlok elmentve:"
    )


    print(
        f"  Részletes összehasonlítás: "
        f"{output_files['comparison']}"
    )


    print(
        f"  Havi összefoglaló: "
        f"{output_files['summary']}"
    )


    print(
        f"  Napi MAE: "
        f"{output_files['daily_mae']}"
    )


# ------------------------------------------------------------
# 22. MAIN
# ------------------------------------------------------------

def main() -> None:
    """
    A teljes havi
    GEE ↔ CDS ERA5 validációs folyamat.
    """


    # --------------------------------------------------------
    # Parancssori argumentumok
    # --------------------------------------------------------

    args = parse_arguments()


    # --------------------------------------------------------
    # Hónap validálása
    # --------------------------------------------------------

    month = validate_month(
        args.month
    )


    # --------------------------------------------------------
    # Kimeneti fájlok
    # --------------------------------------------------------

    output_files = create_output_files(
        month
    )


    print()

    print(
        "============================================"
    )

    print(
        "ERA5 GOOGLE EARTH ENGINE ↔ CDS"
    )

    print(
        "HAVi NAPI AGGREGÁLT VALIDÁCIÓ"
    )

    print(
        f"Hónap: "
        f"{month.strftime('%Y-%m')}"
    )

    print(
        "============================================"
    )


    # --------------------------------------------------------
    # Earth Engine
    # --------------------------------------------------------

    initialize_earth_engine()


    # --------------------------------------------------------
    # CDS Gold Grid
    # --------------------------------------------------------

    cds_df = load_cds_month(
        month
    )


    # --------------------------------------------------------
    # ERA5 koordináták
    # --------------------------------------------------------

    grid_points = get_grid_points(
        cds_df
    )


    # --------------------------------------------------------
    # GEE pontok
    # --------------------------------------------------------

    gee_points = create_gee_points(
        grid_points
    )


    # --------------------------------------------------------
    # GEE havi napi adatok
    # --------------------------------------------------------

    gee_df = sample_gee_month(
        month,
        gee_points,
    )


    # --------------------------------------------------------
    # CDS ↔ GEE merge
    # --------------------------------------------------------

    comparison = merge_datasets(
        cds_df,
        gee_df,
        month,
    )


    # --------------------------------------------------------
    # Eltérések
    # --------------------------------------------------------

    comparison = calculate_differences(
        comparison
    )


    # --------------------------------------------------------
    # Adatminőség
    # --------------------------------------------------------

    print_quality_summary(
        comparison,
        month,
    )


    # --------------------------------------------------------
    # Havi metrikák
    # --------------------------------------------------------

    summary_df = calculate_monthly_summary(
        comparison
    )


    print_monthly_summary(
        summary_df
    )


    # --------------------------------------------------------
    # Naponkénti MAE
    # --------------------------------------------------------

    daily_mae = calculate_daily_mae(
        comparison
    )


    print_daily_mae(
        daily_mae
    )


    # --------------------------------------------------------
    # Legnagyobb eltérések
    # --------------------------------------------------------

    print_largest_differences(
        comparison,
        top_n=5,
    )


    # --------------------------------------------------------
    # Fájlok mentése
    # --------------------------------------------------------

    save_results(
        comparison,
        summary_df,
        daily_mae,
        output_files,
    )


    # --------------------------------------------------------
    # Záró összefoglaló
    # --------------------------------------------------------

    print()

    print(
        "============================================"
    )

    print(
        "HAVi VALIDÁCIÓ SIKERESEN BEFEJEZŐDÖTT"
    )

    print(
        "============================================"
    )


    print(
        f"Hónap: "
        f"{month.strftime('%Y-%m')}"
    )


    print(
        f"Napok: "
        f"{month.days_in_month}"
    )


    print(
        f"Rácspontok: "
        f"{EXPECTED_GRID_POINTS}"
    )


    print(
        f"Összehasonlított napi rekordok: "
        f"{len(comparison):,}"
    )


    print(
        "============================================"
    )

    print()


# ------------------------------------------------------------
# 23. SCRIPT BELÉPÉSI PONT
# ------------------------------------------------------------

if __name__ == "__main__":
    main()