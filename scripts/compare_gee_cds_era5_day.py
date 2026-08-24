# ------------------------------------------------------------
# GOOGLE EARTH ENGINE ↔ CDS ERA5 ÖSSZEHASONLÍTÁS
# DOLOMITOK VIZSGÁLATI RÉGIÓ
# ------------------------------------------------------------
#
# A script célja:
#
#   egy tetszőlegesen megadott napra,
#   ugyanarra az 50 ERA5 rácspontra,
#   ugyanazokat a meteorológiai változókat
#
# összehasonlítani:
#
#   1. a Copernicus Climate Data Store-ból
#      korábban letöltött és feldolgozott ERA5 adatokkal,
#
#   2. a Google Earth Engine-ben elérhető
#      ECMWF/ERA5/HOURLY gyűjteménnyel.
#
#
# ------------------------------------------------------------
# HASZNÁLAT
# ------------------------------------------------------------
#
# Példa:
#
#   python scripts/compare_gee_cds_era5_day.py \
#       --date 2025-04-01
#
#
# A --date paraméter formátuma:
#
#   YYYY-MM-DD
#
#
# Jelenleg a helyi CDS Silver dataset
# kizárólag 2025-öt tartalmaz.
#
# Emiatt a script jelenlegi verziójával
# 2025-ös dátumokat érdemes megadni.
#
#
# ------------------------------------------------------------
# VÁRT ADATMENNYISÉG
# ------------------------------------------------------------
#
# Egy teljes nap:
#
#   24 óra
#   ×
#   50 ERA5 rácspont
#   =
#   1200 összehasonlított rekord
#
#
# ------------------------------------------------------------
# ÖSSZEHASONLÍTOTT VÁLTOZÓK
# ------------------------------------------------------------
#
# CDS Silver:
#
#   t2m_c
#   tp_mm
#   sp
#   u10
#   v10
#
#
# Google Earth Engine:
#
#   temperature_2m
#   total_precipitation
#   surface_pressure
#   u_component_of_wind_10m
#   v_component_of_wind_10m
#
#
# ------------------------------------------------------------
# EGYSÉGKONVERZIÓK
# ------------------------------------------------------------
#
# temperature_2m:
#
#   Kelvin → Celsius
#
#
# total_precipitation:
#
#   méter → milliméter
#
#
# ------------------------------------------------------------


# ------------------------------------------------------------
# IMPORTOK
# ------------------------------------------------------------


# Argparse:
# parancssori argumentumok kezelésére.
#
# Ezzel tudjuk majd például megadni:
#
#   --date 2025-04-01
#
import argparse


# Pathlib:
# fájl- és mappaútvonalak kezelésére.
from pathlib import Path


# Pandas:
# a CDS Silver dataset kezelésére,
# dátumok kezelésére,
# valamint az összehasonlító táblák elkészítésére.
import pandas as pd


# Earth Engine Python API.
import ee


# ------------------------------------------------------------
# 1. ÁLLANDÓ ALAPBEÁLLÍTÁSOK
# ------------------------------------------------------------


# Google Cloud projekt,
# amelyhez az Earth Engine projekt
# regisztrálva lett.
GCP_PROJECT = "dolomites-weather-thesis-2026"


# Google Earth Engine ERA5 dataset.
GEE_DATASET = "ECMWF/ERA5/HOURLY"


# ------------------------------------------------------------
# CDS Silver dataset
# ------------------------------------------------------------
#
# Ez a jelenlegi validált,
# teljes 2025-ös Dolomitok Silver dataset.

CDS_SILVER_FILE = Path(
    "data/processed/yearly/"
    "silver_era5_dolomites_hourly_grid_2025.parquet"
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
# Várt órák száma egy teljes napban
# ------------------------------------------------------------

EXPECTED_HOURS = 24


# ------------------------------------------------------------
# Várt rekordmennyiség
# ------------------------------------------------------------

EXPECTED_ROWS = (
    EXPECTED_GRID_POINTS
    *
    EXPECTED_HOURS
)


# ------------------------------------------------------------
# 2. PARANCSSORI ARGUMENTUMOK
# ------------------------------------------------------------

def parse_arguments() -> argparse.Namespace:
    """
    Beolvassa a script parancssori argumentumait.

    Kötelező argumentum:

        --date YYYY-MM-DD

    Példa:

        python scripts/compare_gee_cds_era5_day.py \
            --date 2025-04-01
    """


    parser = argparse.ArgumentParser(

        description=(
            "Egy megadott nap ERA5 adatainak "
            "összehasonlítása Google Earth Engine "
            "és a helyi CDS Silver dataset között."
        )
    )


    # --------------------------------------------------------
    # Tesztnap
    # --------------------------------------------------------

    parser.add_argument(

        "--date",

        required=True,

        help=(
            "Az összehasonlítandó nap "
            "YYYY-MM-DD formátumban. "
            "Példa: 2025-04-01"
        ),
    )


    return parser.parse_args()


# ------------------------------------------------------------
# 3. DÁTUM VALIDÁLÁSA
# ------------------------------------------------------------

def validate_test_date(
    date_string: str,
) -> pd.Timestamp:
    """
    Ellenőrzi a megadott dátumot.

    A dátumnak YYYY-MM-DD formátumúnak kell lennie.

    A jelenlegi helyi Silver dataset
    2025-ös adatokat tartalmaz,
    ezért jelenleg csak 2025-ös dátumot
    fogadunk el.
    """


    # --------------------------------------------------------
    # Dátum parse
    # --------------------------------------------------------

    try:

        test_date = pd.Timestamp(
            date_string
        )

    except Exception as exc:

        raise ValueError(
            f"Hibás dátumformátum: {date_string}. "
            "A várt formátum: YYYY-MM-DD"
        ) from exc


    # --------------------------------------------------------
    # Ellenőrizzük, hogy a felhasználó
    # valóban csak dátumot adott-e meg.
    # --------------------------------------------------------

    normalized_string = (
        test_date.strftime(
            "%Y-%m-%d"
        )
    )


    if normalized_string != date_string:

        raise ValueError(
            f"Hibás dátumformátum: {date_string}. "
            "A várt formátum: YYYY-MM-DD"
        )


    # --------------------------------------------------------
    # A jelenlegi CDS dataset 2025-ös.
    # --------------------------------------------------------

    if test_date.year != 2025:

        raise ValueError(
            "A jelenlegi CDS Silver dataset "
            "csak a 2025-ös évet tartalmazza. "
            f"Megadott dátum: {date_string}"
        )


    return test_date


# ------------------------------------------------------------
# 4. GEE DÁTUMTARTOMÁNY ELŐÁLLÍTÁSA
# ------------------------------------------------------------

def create_gee_date_range(
    test_date: pd.Timestamp,
) -> tuple[str, str]:
    """
    Elkészíti a GEE filterDate számára
    szükséges kezdő és záró dátumot.

    Earth Engine esetén a filterDate
    záró dátuma kizárólagos.

    Példa:

        tesztnap:
            2025-04-01

        GEE start:
            2025-04-01

        GEE end:
            2025-04-02

    Ez pontosan 24 órát jelent.
    """


    gee_start_date = (
        test_date.strftime(
            "%Y-%m-%d"
        )
    )


    next_day = (
        test_date
        +
        pd.Timedelta(
            days=1
        )
    )


    gee_end_date = (
        next_day.strftime(
            "%Y-%m-%d"
        )
    )


    return (
        gee_start_date,
        gee_end_date,
    )


# ------------------------------------------------------------
# 5. KIMENETI CSV NÉV ELŐÁLLÍTÁSA
# ------------------------------------------------------------

def create_output_file(
    test_date: pd.Timestamp,
) -> Path:
    """
    A megadott dátum alapján
    létrehozza a validációs CSV nevét.

    Példa:

        2025-04-01

        →

        reports/validation/
        gee_vs_cds_era5_2025_04_01.csv
    """


    date_slug = (
        test_date.strftime(
            "%Y_%m_%d"
        )
    )


    output_file = (
        OUTPUT_DIR
        /
        f"gee_vs_cds_era5_{date_slug}.csv"
    )


    return output_file


# ------------------------------------------------------------
# 6. EARTH ENGINE INICIALIZÁLÁSA
# ------------------------------------------------------------

def initialize_earth_engine() -> None:
    """
    Inicializálja a Google Earth Engine API-t
    a projekt GCP project ID-jával.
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
# 7. CDS SILVER ADATOK BETÖLTÉSE
# ------------------------------------------------------------

def load_cds_day(
    test_date: pd.Timestamp,
) -> pd.DataFrame:
    """
    Beolvassa a teljes 2025-ös Dolomitok
    Silver datasetet, majd kiválasztja
    a megadott nap 24 órás adatait.
    """


    # --------------------------------------------------------
    # Fájl meglétének ellenőrzése
    # --------------------------------------------------------

    if not CDS_SILVER_FILE.exists():

        raise FileNotFoundError(
            f"Hiányzó CDS Silver dataset: "
            f"{CDS_SILVER_FILE}"
        )


    print()

    print(
        f"CDS Silver betöltése: "
        f"{CDS_SILVER_FILE}"
    )


    # --------------------------------------------------------
    # Parquet beolvasása
    # --------------------------------------------------------

    df = pd.read_parquet(
        CDS_SILVER_FILE
    )


    # --------------------------------------------------------
    # Időbélyeg normalizálása
    # --------------------------------------------------------
    #
    # Minden timestamp UTC lesz.
    #
    # Ez fontos, mert az Earth Engine
    # ERA5 időbélyegei is UTC-ben vannak.

    df["valid_time"] = pd.to_datetime(
        df["valid_time"],
        utc=True,
    )


    # --------------------------------------------------------
    # Tesztnap kezdete UTC-ben
    # --------------------------------------------------------

    start = pd.Timestamp(
        test_date.strftime(
            "%Y-%m-%d"
        ),
        tz="UTC",
    )


    # --------------------------------------------------------
    # Következő nap kezdete
    # --------------------------------------------------------

    end = (
        start
        +
        pd.Timedelta(
            days=1
        )
    )


    # --------------------------------------------------------
    # Egy teljes nap kiválasztása
    # --------------------------------------------------------

    day_df = df[
        (df["valid_time"] >= start)
        &
        (df["valid_time"] < end)
    ].copy()


    # --------------------------------------------------------
    # Stabil rendezés
    # --------------------------------------------------------

    day_df = day_df.sort_values(
        [
            "valid_time",
            "latitude",
            "longitude",
        ]
    ).reset_index(
        drop=True
    )


    print(
        f"CDS napi rekordok száma: "
        f"{len(day_df):,}"
    )


    # --------------------------------------------------------
    # Elvárt rekordmennyiség
    # --------------------------------------------------------

    if len(day_df) != EXPECTED_ROWS:

        raise ValueError(
            f"Hibás CDS rekordmennyiség: "
            f"{len(day_df):,}; "
            f"várt: {EXPECTED_ROWS:,}"
        )


    # --------------------------------------------------------
    # Egyedi rácspontok
    # --------------------------------------------------------

    grid_points = (
        day_df[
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


    print(
        f"CDS rácspontok száma: "
        f"{len(grid_points)}"
    )


    if len(grid_points) != EXPECTED_GRID_POINTS:

        raise ValueError(
            f"Hibás CDS rácspontszám: "
            f"{len(grid_points)}; "
            f"várt: {EXPECTED_GRID_POINTS}"
        )


    # --------------------------------------------------------
    # Egyedi időpontok száma
    # --------------------------------------------------------

    unique_hours = (
        day_df[
            "valid_time"
        ]
        .nunique()
    )


    print(
        f"CDS órák száma: "
        f"{unique_hours}"
    )


    if unique_hours != EXPECTED_HOURS:

        raise ValueError(
            f"Hibás CDS óraszám: "
            f"{unique_hours}; "
            f"várt: {EXPECTED_HOURS}"
        )


    return day_df


# ------------------------------------------------------------
# 8. ERA5 RÁCSPONTOK KINYERÉSE
# ------------------------------------------------------------

def get_grid_points(
    cds_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    A CDS napi datasetből kinyeri
    az 50 egyedi ERA5 latitude / longitude
    koordinátapárt.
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
# 9. EARTH ENGINE FEATURECOLLECTION
# ------------------------------------------------------------

def create_gee_points(
    grid_points: pd.DataFrame,
) -> ee.FeatureCollection:
    """
    A CDS-ből származó 50 ERA5 koordinátából
    Earth Engine FeatureCollectiont készít.

    FONTOS:

    Nem generálunk új koordinátákat.

    Pontosan ugyanazokat a latitude / longitude
    értékeket használjuk, amelyek a CDS Silver
    datasetben szerepelnek.
    """


    features = []


    # --------------------------------------------------------
    # Minden ERA5 koordinátából
    # Earth Engine pont készül.
    # --------------------------------------------------------

    for _, row in grid_points.iterrows():

        latitude = float(
            row["latitude"]
        )

        longitude = float(
            row["longitude"]
        )


        # ----------------------------------------------------
        # Earth Engine Point
        # ----------------------------------------------------

        point = ee.Geometry.Point(
            [
                longitude,
                latitude,
            ]
        )


        # ----------------------------------------------------
        # Earth Engine Feature
        # ----------------------------------------------------
        #
        # A latitude és longitude értéket
        # property-ként is eltároljuk.
        #
        # Így a mintavétel után egyszerűen
        # vissza tudjuk kapcsolni az adatokat
        # a CDS táblához.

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
# 10. GEE ERA5 COLLECTION BETÖLTÉSE
# ------------------------------------------------------------

def load_gee_collection(
    gee_start_date: str,
    gee_end_date: str,
) -> ee.ImageCollection:
    """
    Betölti a megadott nap 24 órás
    ERA5 ImageCollectionjét.
    """


    # --------------------------------------------------------
    # Használt ERA5 bandek
    # --------------------------------------------------------

    bands = [
        "temperature_2m",
        "total_precipitation",
        "surface_pressure",
        "u_component_of_wind_10m",
        "v_component_of_wind_10m",
    ]


    # --------------------------------------------------------
    # ERA5 ImageCollection
    # --------------------------------------------------------

    collection = (
        ee.ImageCollection(
            GEE_DATASET
        )
        .filterDate(
            gee_start_date,
            gee_end_date,
        )
        .select(
            bands
        )
        .sort(
            "system:time_start"
        )
    )


    # --------------------------------------------------------
    # Képek számának lekérdezése
    # --------------------------------------------------------

    image_count = (
        collection
        .size()
        .getInfo()
    )


    print()

    print(
        f"GEE ERA5 képek száma: "
        f"{image_count}"
    )


    if image_count != EXPECTED_HOURS:

        raise ValueError(
            f"Hibás GEE képszám: "
            f"{image_count}; "
            f"várt: {EXPECTED_HOURS}"
        )


    return collection


# ------------------------------------------------------------
# 11. GEE ADATOK MINTAVÉTELE
# ------------------------------------------------------------

def sample_gee_data(
    collection: ee.ImageCollection,
    gee_points: ee.FeatureCollection,
) -> pd.DataFrame:
    """
    A 24 órás GEE ERA5 collectionből
    minden órára mintát vesz az 50
    CDS ERA5 koordinátán.

    Összesen:

        24 × 50 = 1200 rekord

    várható.
    """


    print()

    print(
        "GEE ERA5 adatok mintavétele..."
    )


    # --------------------------------------------------------
    # ImageCollection → List
    # --------------------------------------------------------
    #
    # Egyetlen tesztnap esetén
    # pontosan 24 image van.
    #
    # Ezért validációs célra
    # egyszerű Python ciklust használunk.

    image_list = collection.toList(
        EXPECTED_HOURS
    )


    # --------------------------------------------------------
    # Timestamp-ek egyszeri lekérése
    # --------------------------------------------------------

    timestamps_ms = (
        collection
        .aggregate_array(
            "system:time_start"
        )
        .getInfo()
    )


    rows = []


    # --------------------------------------------------------
    # 24 óra feldolgozása
    # --------------------------------------------------------

    for index in range(
        EXPECTED_HOURS
    ):

        # ----------------------------------------------------
        # Aktuális ERA5 image
        # ----------------------------------------------------

        image = ee.Image(
            image_list.get(
                index
            )
        )


        # ----------------------------------------------------
        # Aktuális UTC idő
        # ----------------------------------------------------

        valid_time = pd.to_datetime(
            timestamps_ms[index],
            unit="ms",
            utc=True,
        )


        print(
            f"Mintavétel: "
            f"{valid_time}"
        )


        # ----------------------------------------------------
        # Natív ERA5 projekció
        # --------------------------------------------------------
        #
        # A mintavételt az ERA5 saját
        # projekcióján végezzük.

        projection = (
            image
            .select(
                "temperature_2m"
            )
            .projection()
        )


        # ----------------------------------------------------
        # 50 pont mintavétele
        # ----------------------------------------------------

        sampled = image.sampleRegions(

            collection=gee_points,

            properties=[
                "latitude",
                "longitude",
            ],

            projection=projection,

            geometries=False,
        )


        # ----------------------------------------------------
        # Earth Engine → Python
        # ----------------------------------------------------

        sampled_info = (
            sampled
            .getInfo()
        )


        features = sampled_info[
            "features"
        ]


        # ----------------------------------------------------
        # 50 pont ellenőrzése
        # ----------------------------------------------------

        if len(features) != EXPECTED_GRID_POINTS:

            raise ValueError(
                f"Hibás GEE rácspontszám "
                f"{valid_time} időpontban: "
                f"{len(features)}; "
                f"várt: {EXPECTED_GRID_POINTS}"
            )


        # ----------------------------------------------------
        # Feature-ek feldolgozása
        # ----------------------------------------------------

        for feature in features:

            props = feature[
                "properties"
            ]


            # ------------------------------------------------
            # HŐMÉRSÉKLET
            #
            # Kelvin → Celsius
            # ------------------------------------------------

            temperature_c = (
                float(
                    props[
                        "temperature_2m"
                    ]
                )
                -
                273.15
            )


            # ------------------------------------------------
            # CSAPADÉK
            #
            # méter → milliméter
            # ------------------------------------------------

            precipitation_mm = (
                float(
                    props[
                        "total_precipitation"
                    ]
                )
                *
                1000.0
            )


            # ------------------------------------------------
            # Egy rekord összeállítása
            # ------------------------------------------------

            rows.append(
                {
                    "valid_time": valid_time,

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

                    "gee_t2m_c": temperature_c,

                    "gee_tp_mm": precipitation_mm,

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


    # --------------------------------------------------------
    # Pandas DataFrame
    # --------------------------------------------------------

    gee_df = pd.DataFrame(
        rows
    )


    # --------------------------------------------------------
    # Stabil rendezés
    # --------------------------------------------------------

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
        f"GEE minták száma: "
        f"{len(gee_df):,}"
    )


    # --------------------------------------------------------
    # Rekordmennyiség ellenőrzése
    # --------------------------------------------------------

    if len(gee_df) != EXPECTED_ROWS:

        raise ValueError(
            f"Hibás GEE rekordmennyiség: "
            f"{len(gee_df):,}; "
            f"várt: {EXPECTED_ROWS:,}"
        )


    return gee_df


# ------------------------------------------------------------
# 12. CDS ÉS GEE ÖSSZEKAPCSOLÁSA
# ------------------------------------------------------------

def merge_datasets(
    cds_df: pd.DataFrame,
    gee_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    A CDS és GEE adatokat összekapcsolja:

        valid_time
        latitude
        longitude

    kulcsok alapján.
    """


    # --------------------------------------------------------
    # CDS összehasonlításhoz szükséges oszlopok
    # --------------------------------------------------------

    cds_compare = cds_df[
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
    # CDS oszlopok átnevezése
    # --------------------------------------------------------

    cds_compare = cds_compare.rename(
        columns={
            "t2m_c": "cds_t2m_c",
            "tp_mm": "cds_tp_mm",
            "sp": "cds_sp",
            "u10": "cds_u10",
            "v10": "cds_v10",
        }
    )


    # --------------------------------------------------------
    # Merge
    # --------------------------------------------------------

    comparison = pd.merge(

        cds_compare,

        gee_df,

        on=[
            "valid_time",
            "latitude",
            "longitude",
        ],

        how="inner",

        validate="one_to_one",
    )


    print()

    print(
        f"Összekapcsolt rekordok száma: "
        f"{len(comparison):,}"
    )


    # --------------------------------------------------------
    # Merge eredmény ellenőrzése
    # --------------------------------------------------------

    if len(comparison) != EXPECTED_ROWS:

        raise ValueError(
            f"Hibás merge rekordmennyiség: "
            f"{len(comparison):,}; "
            f"várt: {EXPECTED_ROWS:,}"
        )


    return comparison


# ------------------------------------------------------------
# 13. ELTÉRÉSEK SZÁMÍTÁSA
# ------------------------------------------------------------

def calculate_differences(
    comparison: pd.DataFrame,
) -> pd.DataFrame:
    """
    Kiszámítja a GEE és CDS közötti
    numerikus különbségeket.

    Definíció:

        különbség = GEE - CDS
    """


    result = comparison.copy()


    # --------------------------------------------------------
    # Hőmérséklet
    # --------------------------------------------------------

    result["diff_t2m_c"] = (
        result["gee_t2m_c"]
        -
        result["cds_t2m_c"]
    )


    # --------------------------------------------------------
    # Csapadék
    # --------------------------------------------------------

    result["diff_tp_mm"] = (
        result["gee_tp_mm"]
        -
        result["cds_tp_mm"]
    )


    # --------------------------------------------------------
    # Felszíni légnyomás
    # --------------------------------------------------------

    result["diff_sp"] = (
        result["gee_sp"]
        -
        result["cds_sp"]
    )


    # --------------------------------------------------------
    # U szélkomponens
    # --------------------------------------------------------

    result["diff_u10"] = (
        result["gee_u10"]
        -
        result["cds_u10"]
    )


    # --------------------------------------------------------
    # V szélkomponens
    # --------------------------------------------------------

    result["diff_v10"] = (
        result["gee_v10"]
        -
        result["cds_v10"]
    )


    return result


# ------------------------------------------------------------
# 14. VALIDÁCIÓS STATISZTIKÁK
# ------------------------------------------------------------

def print_validation_summary(
    comparison: pd.DataFrame,
) -> None:
    """
    Kiírja a CDS ↔ GEE eltérések
    fő statisztikáit.

    Minden változó esetében:

        - átlagos abszolút eltérés,
        - maximum abszolút eltérés,
        - átlagos előjeles eltérés.

    kerül megjelenítésre.
    """


    print()

    print(
        "============================================"
    )

    print(
        "GEE ↔ CDS ERA5 ÖSSZEHASONLÍTÁS"
    )

    print(
        "============================================"
    )


    # --------------------------------------------------------
    # Segédfüggvény
    # --------------------------------------------------------

    def print_metric(
        name: str,
        diff_column: str,
        unit: str,
    ) -> None:

        diff = comparison[
            diff_column
        ]


        # ----------------------------------------------------
        # Mean Absolute Error
        # ----------------------------------------------------

        mean_absolute_error = (
            diff
            .abs()
            .mean()
        )


        # ----------------------------------------------------
        # Maximum abszolút eltérés
        # ----------------------------------------------------

        max_absolute_error = (
            diff
            .abs()
            .max()
        )


        # ----------------------------------------------------
        # Átlagos előjeles eltérés
        # ----------------------------------------------------

        mean_difference = (
            diff
            .mean()
        )


        print()

        print(
            name
        )


        print(
            f"  Átlagos abszolút eltérés: "
            f"{mean_absolute_error:.8f} "
            f"{unit}"
        )


        print(
            f"  Maximum abszolút eltérés: "
            f"{max_absolute_error:.8f} "
            f"{unit}"
        )


        print(
            f"  Átlagos előjeles eltérés: "
            f"{mean_difference:.8f} "
            f"{unit}"
        )


    # --------------------------------------------------------
    # Hőmérséklet
    # --------------------------------------------------------

    print_metric(
        "Hőmérséklet",
        "diff_t2m_c",
        "°C",
    )


    # --------------------------------------------------------
    # Csapadék
    # --------------------------------------------------------

    print_metric(
        "Órás csapadék",
        "diff_tp_mm",
        "mm",
    )


    # --------------------------------------------------------
    # Felszíni légnyomás
    # --------------------------------------------------------

    print_metric(
        "Felszíni légnyomás",
        "diff_sp",
        "Pa",
    )


    # --------------------------------------------------------
    # U szélkomponens
    # --------------------------------------------------------

    print_metric(
        "U szélkomponens",
        "diff_u10",
        "m/s",
    )


    # --------------------------------------------------------
    # V szélkomponens
    # --------------------------------------------------------

    print_metric(
        "V szélkomponens",
        "diff_v10",
        "m/s",
    )


    print()

    print(
        "============================================"
    )


# ------------------------------------------------------------
# 15. ÓRÁNKÉNTI ELTÉRÉSEK
# ------------------------------------------------------------

def print_hourly_summary(
    comparison: pd.DataFrame,
) -> None:
    """
    Óránként kiszámítja az átlagos
    abszolút eltérést mind az öt változóra.

    Ezt korábban külön terminálparanccsal
    vizsgáltuk.

    Mostantól a script automatikusan
    kiírja ezt is minden tesztnaphoz.
    """


    hourly_df = comparison.copy()


    # --------------------------------------------------------
    # Óra kinyerése
    # --------------------------------------------------------

    hourly_df["hour"] = (
        hourly_df[
            "valid_time"
        ]
        .dt
        .hour
    )


    # --------------------------------------------------------
    # Vizsgált diff oszlopok
    # --------------------------------------------------------

    diff_columns = [
        "diff_t2m_c",
        "diff_tp_mm",
        "diff_sp",
        "diff_u10",
        "diff_v10",
    ]


    # --------------------------------------------------------
    # Óránkénti MAE
    # --------------------------------------------------------

    hourly_summary = (
        hourly_df
        .groupby(
            "hour"
        )[
            diff_columns
        ]
        .agg(
            lambda values:
            values.abs().mean()
        )
    )


    print()

    print(
        "============================================"
    )

    print(
        "ÓRÁNKÉNTI ÁTLAGOS ABSZOLÚT ELTÉRÉS"
    )

    print(
        "============================================"
    )

    print(
        hourly_summary.to_string()
    )

    print(
        "============================================"
    )


# ------------------------------------------------------------
# 16. CSV MENTÉSE
# ------------------------------------------------------------

def save_comparison(
    comparison: pd.DataFrame,
    output_file: Path,
) -> None:
    """
    A teljes 1200 soros összehasonlítást
    CSV fájlba menti.
    """


    # --------------------------------------------------------
    # Kimeneti mappa létrehozása
    # --------------------------------------------------------

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    # --------------------------------------------------------
    # CSV mentése
    # --------------------------------------------------------

    comparison.to_csv(
        output_file,
        index=False,
    )


    print()

    print(
        f"Összehasonlítás mentve: "
        f"{output_file}"
    )


# ------------------------------------------------------------
# 17. MAIN
# ------------------------------------------------------------

def main() -> None:
    """
    Teljes CDS ↔ GEE ERA5
    egynapos validációs folyamat.
    """


    # --------------------------------------------------------
    # Parancssori argumentumok
    # --------------------------------------------------------

    args = parse_arguments()


    # --------------------------------------------------------
    # Tesztdátum ellenőrzése
    # --------------------------------------------------------

    test_date = validate_test_date(
        args.date
    )


    # --------------------------------------------------------
    # GEE dátumtartomány
    # --------------------------------------------------------

    (
        gee_start_date,
        gee_end_date,
    ) = create_gee_date_range(
        test_date
    )


    # --------------------------------------------------------
    # Kimeneti CSV
    # --------------------------------------------------------

    output_file = create_output_file(
        test_date
    )


    print()

    print(
        "============================================"
    )

    print(
        "ERA5 GOOGLE EARTH ENGINE ↔ CDS VALIDÁCIÓ"
    )

    print(
        f"Tesztnap: "
        f"{test_date.strftime('%Y-%m-%d')}"
    )

    print(
        "============================================"
    )


    # --------------------------------------------------------
    # Earth Engine inicializálása
    # --------------------------------------------------------

    initialize_earth_engine()


    # --------------------------------------------------------
    # CDS adatok betöltése
    # --------------------------------------------------------

    cds_df = load_cds_day(
        test_date
    )


    # --------------------------------------------------------
    # 50 ERA5 koordináta
    # --------------------------------------------------------

    grid_points = get_grid_points(
        cds_df
    )


    # --------------------------------------------------------
    # Earth Engine pontok
    # --------------------------------------------------------

    gee_points = create_gee_points(
        grid_points
    )


    # --------------------------------------------------------
    # GEE ERA5 collection
    # --------------------------------------------------------

    gee_collection = load_gee_collection(
        gee_start_date,
        gee_end_date,
    )


    # --------------------------------------------------------
    # GEE mintavétel
    # --------------------------------------------------------

    gee_df = sample_gee_data(
        gee_collection,
        gee_points,
    )


    # --------------------------------------------------------
    # CDS ↔ GEE merge
    # --------------------------------------------------------

    comparison = merge_datasets(
        cds_df,
        gee_df,
    )


    # --------------------------------------------------------
    # Különbségek kiszámítása
    # --------------------------------------------------------

    comparison = calculate_differences(
        comparison
    )


    # --------------------------------------------------------
    # Teljes napi statisztikák
    # --------------------------------------------------------

    print_validation_summary(
        comparison
    )


    # --------------------------------------------------------
    # Óránkénti statisztikák
    # --------------------------------------------------------

    print_hourly_summary(
        comparison
    )


    # --------------------------------------------------------
    # CSV mentés
    # --------------------------------------------------------

    save_comparison(
        comparison,
        output_file,
    )


    # --------------------------------------------------------
    # Záró összefoglaló
    # --------------------------------------------------------

    print()

    print(
        "============================================"
    )

    print(
        "VALIDÁCIÓS FUTÁS BEFEJEZŐDÖTT"
    )

    print(
        "============================================"
    )


    print(
        f"Összehasonlított rekordok: "
        f"{len(comparison):,}"
    )


    print(
        f"Tesztnap: "
        f"{test_date.strftime('%Y-%m-%d')}"
    )


    print(
        f"CSV: "
        f"{output_file}"
    )


    print(
        "============================================"
    )

    print()


# ------------------------------------------------------------
# 18. SCRIPT BELÉPÉSI PONT
# ------------------------------------------------------------

if __name__ == "__main__":
    main()