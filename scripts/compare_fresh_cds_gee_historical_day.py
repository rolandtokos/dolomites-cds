# ------------------------------------------------------------
# FRISS CDS ↔ GOOGLE EARTH ENGINE
# HISTORIKUS ERA5 NAPI SPOT-CHECK
# ------------------------------------------------------------
#
# CÉL
# ------------------------------------------------------------
#
# Ez a script egy tetszőleges történelmi nap ERA5 adatait
# hasonlítja össze két külön adatforrásból:
#
#   1. Copernicus Climate Data Store (CDS)
#   2. Google Earth Engine (GEE)
#
#
# MIÉRT CSINÁLJUK?
# ------------------------------------------------------------
#
# A szakdolgozat hosszú távú, 50 éves meteorológiai
# adatfeldolgozását Google Earth Engine-re szeretnénk építeni.
#
# Tervezett vizsgálati időszak:
#
#   1976–2025
#
# Ez összesen 50 teljes naptári év.
#
#
# A GEE használatának előnye, hogy nem kell több évtizednyi
# órás ERA5 NetCDF adatot lokálisan letölteni és tárolni.
#
# Viszont tudományos szempontból ellenőrizni szeretnénk,
# hogy a GEE-ben található ERA5 adatok konzisztensen
# megegyeznek-e a jelenlegi CDS-ből közvetlenül lekért
# ERA5 adatokkal.
#
#
# A SCRIPT MŰKÖDÉSE
# ------------------------------------------------------------
#
# Egy kiválasztott nap esetén:
#
#   CDS
#    │
#    ├── friss ERA5 lekérés
#    │
#    ▼
#   24 óra × 50 rácspont
#
# és
#
#   GEE
#    │
#    ├── ECMWF/ERA5/HOURLY
#    │
#    ▼
#   24 óra × 50 rácspont
#
#
# Ezután a két datasetet összekapcsoljuk:
#
#   valid_time
#   latitude
#   longitude
#
# alapján.
#
#
# ELVÁRT REKORDSZÁM
# ------------------------------------------------------------
#
#   24 óra
#   ×
#   50 ERA5 rácspont
#   =
#   1200 rekord / adatforrás
#
#
# VIZSGÁLT VÁLTOZÓK
# ------------------------------------------------------------
#
# - 2 m levegőhőmérséklet
# - teljes csapadék
# - felszíni légnyomás
# - 10 m U szélkomponens
# - 10 m V szélkomponens
#
#
# SZÁMÍTOTT VALIDÁCIÓS METRIKÁK
# ------------------------------------------------------------
#
# - MAE
# - RMSE
# - Bias
# - Maximum abszolút eltérés
# - Pearson-korreláció
#
#
# HASZNÁLAT
# ------------------------------------------------------------
#
# Példa:
#
# python scripts/compare_fresh_cds_gee_historical_day.py \
#     --date 1976-04-15
#
#
# A CDS adat újbóli letöltéséhez:
#
# python scripts/compare_fresh_cds_gee_historical_day.py \
#     --date 1976-04-15 \
#     --refresh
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

# A Google Cloud / Earth Engine projekt azonosítója.

GCP_PROJECT = (
    "dolomites-weather-thesis-2026"
)


# Google Earth Engine ERA5 órás dataset.

GEE_DATASET = (
    "ECMWF/ERA5/HOURLY"
)


# Copernicus Climate Data Store ERA5 dataset.

CDS_DATASET = (
    "reanalysis-era5-single-levels"
)


# ------------------------------------------------------------
# 2. DOLOMITOK VIZSGÁLATI TERÜLET
# ------------------------------------------------------------
#
# CDS area formátum:
#
#   [
#       North,
#       West,
#       South,
#       East
#   ]
#
# Ez ugyanaz a bounding box, amelyet a teljes
# Dolomitok projektben használunk.
#
# ERA5 0.25° grid esetén:
#
#   5 latitude
#   ×
#   10 longitude
#   =
#   50 rácspont
# ------------------------------------------------------------

AREA = [
    46.75,     # North
    10.75,     # West
    45.75,     # South
    13.00,     # East
]


# ------------------------------------------------------------
# 3. VALIDÁCIÓS MAPPASTRUKTÚRA
# ------------------------------------------------------------

# Ide kerülnek az újonnan letöltött
# történelmi CDS kontrolladatok.

DOWNLOAD_DIR = Path(
    "downloads_validation/"
    "historical_cds_control"
)


# Ide kerülnek a validáció eredményei.

OUTPUT_DIR = Path(
    "reports/validation/"
    "historical_spotchecks"
)


# ------------------------------------------------------------
# 4. VÁRT ADATMÉRET
# ------------------------------------------------------------

EXPECTED_GRID_POINTS = 50

EXPECTED_HOURS = 24


# Egy nap esetén:
#
# 24 óra × 50 rácspont = 1200 rekord.

EXPECTED_ROWS = (
    EXPECTED_GRID_POINTS
    *
    EXPECTED_HOURS
)


# ------------------------------------------------------------
# 5. CDS VÁLTOZÓK
# ------------------------------------------------------------

CDS_VARIABLES = [
    "2m_temperature",
    "total_precipitation",
    "surface_pressure",
    "10m_u_component_of_wind",
    "10m_v_component_of_wind",
]


# Mind a 24 UTC órát lekérjük.

CDS_TIMES = [
    f"{hour:02d}:00"
    for hour in range(24)
]


# ------------------------------------------------------------
# 6. PARANCSSORI ARGUMENTUMOK
# ------------------------------------------------------------

def parse_arguments():
    """
    A parancssori argumentumok feldolgozása.

    Kötelező:
        --date YYYY-MM-DD

    Opcionális:
        --refresh

    A --refresh arra szolgál, hogy akkor is újra lekérjük
    a CDS adatot, ha az adott naphoz már van helyi
    kontrollfájl.
    """

    parser = argparse.ArgumentParser(
        description=(
            "Historikus ERA5 nap összehasonlítása "
            "friss CDS és Google Earth Engine között."
        )
    )

    parser.add_argument(
        "--date",
        required=True,
        help=(
            "Vizsgált nap YYYY-MM-DD formátumban."
        ),
    )

    parser.add_argument(
        "--refresh",
        action="store_true",
        help=(
            "A CDS kontrolladat kényszerített "
            "újraletöltése."
        ),
    )

    return parser.parse_args()


# ------------------------------------------------------------
# 7. DÁTUM ELLENŐRZÉSE
# ------------------------------------------------------------

def validate_date(
    date_string,
):
    """
    Ellenőrzi a felhasználó által megadott dátumot.

    Miért szükséges?

    Ha véletlenül hibás formátumot adunk meg, jobb már
    a program elején leállni, mint egy hibás CDS
    lekérést indítani.
    """

    try:

        test_date = pd.Timestamp(
            date_string
        )

    except Exception as exc:

        raise ValueError(
            "Hibás dátum. "
            "Elvárt formátum: YYYY-MM-DD"
        ) from exc


    # A pandas többféle dátumformátumot képes értelmezni.
    # Nekünk viszont reprodukálhatóság miatt pontosan
    # YYYY-MM-DD formátum kell.

    if (
        test_date.strftime(
            "%Y-%m-%d"
        )
        != date_string
    ):

        raise ValueError(
            "A dátum formátuma nem YYYY-MM-DD."
        )


    return test_date


# ------------------------------------------------------------
# 8. FÁJLUTAK ELŐÁLLÍTÁSA
# ------------------------------------------------------------

def create_paths(
    test_date,
):
    """
    Egy adott naphoz létrehozza a szükséges
    input/output fájlneveket.

    Így minden validáció könnyen reprodukálható,
    és az eredmények dátum szerint visszakereshetők.
    """

    date_slug = (
        test_date.strftime(
            "%Y_%m_%d"
        )
    )


    return {

        # A CDS API által letöltött eredeti válasz.
        #
        # Előfordulhat, hogy a fájl ZIP tartalmú,
        # még akkor is, ha .nc kiterjesztéssel mentjük.
        # A későbbi kód ezért a tényleges tartalmat
        # ellenőrzi.

        "download": (
            DOWNLOAD_DIR
            /
            f"fresh_cds_era5_{date_slug}.nc"
        ),


        # Ha ZIP-et kapunk, ide csomagoljuk ki.

        "extracted": (
            DOWNLOAD_DIR
            /
            f"fresh_cds_era5_"
            f"{date_slug}_extracted"
        ),


        # Rekordszintű összehasonlítás.

        "comparison": (
            OUTPUT_DIR
            /
            f"fresh_cds_vs_gee_"
            f"{date_slug}.csv"
        ),


        # Összesített hibametrikák.

        "summary": (
            OUTPUT_DIR
            /
            f"fresh_cds_vs_gee_"
            f"{date_slug}_summary.csv"
        ),
    }


# ------------------------------------------------------------
# 9. FRISS CDS ADAT LETÖLTÉSE
# ------------------------------------------------------------

def download_fresh_cds(
    test_date,
    target_file,
    refresh,
):
    """
    Lekéri az adott nap teljes 24 órás ERA5 adatát
    közvetlenül a Copernicus CDS-ből.

    Ha a fájl már létezik és nincs --refresh,
    akkor nem töltjük le újra.

    Ez:
    - gyorsabb,
    - kevesebb API requestet jelent,
    - reprodukálhatóbb fejlesztést tesz lehetővé.
    """

    DOWNLOAD_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    # --------------------------------------------------------
    # CACHE HASZNÁLATA
    # --------------------------------------------------------

    if (
        target_file.exists()
        and
        not refresh
    ):

        print(
            "Meglévő CDS kontrollfájl használata:"
        )

        print(
            f"  {target_file}"
        )

        return


    # Ha --refresh opciót használtunk,
    # a régi fájlt töröljük.

    if target_file.exists():

        target_file.unlink()


    # --------------------------------------------------------
    # CDS REQUEST
    # --------------------------------------------------------

    request = {

        "product_type": [
            "reanalysis"
        ],

        "variable": CDS_VARIABLES,

        "year": [
            test_date.strftime(
                "%Y"
            )
        ],

        "month": [
            test_date.strftime(
                "%m"
            )
        ],

        "day": [
            test_date.strftime(
                "%d"
            )
        ],

        "time": CDS_TIMES,

        "data_format": (
            "netcdf"
        ),

        "download_format": (
            "unarchived"
        ),

        "area": AREA,
    }


    print()

    print(
        "Friss CDS kontrolladat letöltése..."
    )

    print(
        f"Dátum: {test_date.date()}"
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
# 10. CDS VÁLASZ ELŐKÉSZÍTÉSE
# ------------------------------------------------------------

def prepare_netcdf_files(
    download_file,
    extracted_dir,
):
    """
    Megállapítja, hogy a CDS válasz:

    - közvetlen NetCDF
    vagy
    - ZIP archívum több NetCDF fájllal.

    Miért fontos?

    Az ERA5 Single Levels API bizonyos változókat
    eltérő step type miatt külön fájlba tehet.

    Például:

        instant:
            t2m
            sp
            u10
            v10

        accum:
            tp

    Ezért a scriptnek mindkét esetet kezelnie kell.
    """

    if zipfile.is_zipfile(
        download_file
    ):

        print(
            "A CDS válasz ZIP archívum."
        )


        # Régi kicsomagolt mappa törlése,
        # hogy ne keveredjenek fájlok.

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
                "A CDS ZIP archívumban "
                "nem található NetCDF fájl."
            )


        print(
            f"Kicsomagolt NetCDF fájlok: "
            f"{len(files)}"
        )


        return files


    # Ha nem ZIP, feltételezzük,
    # hogy közvetlen NetCDF választ kaptunk.

    print(
        "A CDS válasz közvetlen NetCDF."
    )

    return [
        download_file
    ]


# ------------------------------------------------------------
# 11. ERA5 VÁLTOZÓ MEGKERESÉSE
# ------------------------------------------------------------

def find_dataarray(
    datasets,
    candidates,
):
    """
    Megkeresi egy meteorológiai változó DataArray-jét
    a megnyitott NetCDF datasetekben.

    Miért vannak candidate nevek?

    Ugyanaz a változó különböző CDS/xarray verziókban
    rövid vagy hosszabb néven is előfordulhat.

    Például:

        t2m
        2m_temperature
    """

    for dataset in datasets:

        for candidate in candidates:

            if candidate in dataset.data_vars:

                return dataset[
                    candidate
                ]


    raise KeyError(
        "Nem található a várt ERA5 változó: "
        f"{candidates}"
    )


# ------------------------------------------------------------
# 12. XARRAY DATAARRAY → PANDAS DATAFRAME
# ------------------------------------------------------------

def dataarray_to_dataframe(
    data_array,
    output_column,
):
    """
    Egy ERA5 xarray DataArray-t tabuláris pandas
    DataFrame formátumra alakít.

    A végső kulcsok:

        valid_time
        latitude
        longitude

    Ezek alapján fogjuk később összekapcsolni
    a CDS és GEE rekordokat.
    """

    # --------------------------------------------------------
    # IDŐDIMENZIÓ FELISMERÉSE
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
            "Nem található időkoordináta "
            "a CDS NetCDF változóban."
        )


    # --------------------------------------------------------
    # DATAFRAME LÉTREHOZÁSA
    # --------------------------------------------------------

    df = (
        data_array
        .to_dataframe(
            name=output_column
        )
        .reset_index()
    )


    # Csak a valóban szükséges oszlopokat
    # tartjuk meg.

    df = df[
        [
            time_name,
            "latitude",
            "longitude",
            output_column,
        ]
    ].copy()


    # Esetleges NaN értékek eltávolítása.
    #
    # Ez különösen expver jellegű extra dimenzió
    # esetén lehet hasznos.

    df = df.dropna(
        subset=[
            output_column
        ]
    )


    # Egységes időoszlopnév.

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


    # --------------------------------------------------------
    # UTC IDŐ NORMALIZÁLÁSA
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
    # KOORDINÁTÁK NORMALIZÁLÁSA
    # --------------------------------------------------------
    #
    # A lebegőpontos tárolás miatt például:
    #
    #   46.25
    #
    # néha:
    #
    #   46.249999999
    #
    # formában jelenhet meg.
    #
    # A merge biztonsága miatt 6 tizedesre
    # kerekítjük a koordinátákat.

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
    # ESETLEGES EXTRA DIMENZIÓK KEZELÉSE
    # --------------------------------------------------------
    #
    # Ha például expver miatt ugyanaz az
    # idő/rácspont többször jelentkezik,
    # egyetlen nem-hiányzó rekordra redukáljuk.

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
# 13. FRISS CDS DATASET FELDOLGOZÁSA
# ------------------------------------------------------------

def load_fresh_cds(
    netcdf_files,
):
    """
    Betölti a CDS NetCDF fájlokat, megkeresi az öt
    szükséges meteorológiai változót, majd egyetlen
    órás DataFrame-be kapcsolja őket össze.
    """

    datasets = [
        xr.open_dataset(
            file,
            engine="netcdf4",
        )
        for file in netcdf_files
    ]


    try:

        # ----------------------------------------------------
        # VÁLTOZÓK KIKERESÉSE
        # ----------------------------------------------------

        t2m = find_dataarray(
            datasets,
            [
                "t2m",
                "2m_temperature",
            ],
        )


        tp = find_dataarray(
            datasets,
            [
                "tp",
                "total_precipitation",
            ],
        )


        sp = find_dataarray(
            datasets,
            [
                "sp",
                "surface_pressure",
            ],
        )


        u10 = find_dataarray(
            datasets,
            [
                "u10",
                "10m_u_component_of_wind",
            ],
        )


        v10 = find_dataarray(
            datasets,
            [
                "v10",
                "10m_v_component_of_wind",
            ],
        )


        # ----------------------------------------------------
        # MINDEN VÁLTOZÓT DATAFRAME-RE ALAKÍTUNK
        # ----------------------------------------------------

        frames = [

            dataarray_to_dataframe(
                t2m,
                "temperature_2m",
            ),

            dataarray_to_dataframe(
                tp,
                "total_precipitation",
            ),

            dataarray_to_dataframe(
                sp,
                "surface_pressure",
            ),

            dataarray_to_dataframe(
                u10,
                "u10",
            ),

            dataarray_to_dataframe(
                v10,
                "v10",
            ),
        ]


        # ----------------------------------------------------
        # ÖT VÁLTOZÓ ÖSSZEKAPCSOLÁSA
        # ----------------------------------------------------
        #
        # Minden változó ugyanazon:
        #
        #   valid_time
        #   latitude
        #   longitude
        #
        # kulcsokon kapcsolódik.

        cds = frames[0]


        for frame in frames[1:]:

            cds = cds.merge(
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

        # Minden megnyitott NetCDF-et bezárunk.

        for dataset in datasets:

            dataset.close()


    # --------------------------------------------------------
    # EGYSÉGKONVERZIÓK
    # --------------------------------------------------------

    # Hőmérséklet:
    #
    # Kelvin → Celsius

    cds[
        "temperature_2m"
    ] = (
        cds[
            "temperature_2m"
        ]
        -
        273.15
    )


    # Csapadék:
    #
    # méter → milliméter

    cds[
        "total_precipitation"
    ] = (
        cds[
            "total_precipitation"
        ]
        *
        1000.0
    )


    return cds


# ------------------------------------------------------------
# 14. AZ 50 ERA5 RÁCSPONT LÉTREHOZÁSA GEE-BEN
# ------------------------------------------------------------

def create_grid_points():
    """
    Létrehozza ugyanazt az 50 ERA5 rácspontot,
    amelyet a teljes Dolomitok pipeline használ.

    5 latitude × 10 longitude = 50 pont.
    """

    features = []


    latitudes = [
        46.75,
        46.50,
        46.25,
        46.00,
        45.75,
    ]


    longitudes = [
        10.75,
        11.00,
        11.25,
        11.50,
        11.75,
        12.00,
        12.25,
        12.50,
        12.75,
        13.00,
    ]


    for latitude in latitudes:

        for longitude in longitudes:

            point = ee.Geometry.Point(
                [
                    longitude,
                    latitude,
                ]
            )


            feature = ee.Feature(
                point,
                {
                    "latitude":
                    latitude,

                    "longitude":
                    longitude,
                },
            )


            features.append(
                feature
            )


    # Programozási hiba elleni extra ellenőrzés.

    if (
        len(features)
        !=
        EXPECTED_GRID_POINTS
    ):

        raise ValueError(
            "Hibás GEE rácspontszám: "
            f"{len(features)}"
        )


    return ee.FeatureCollection(
        features
    )


# ------------------------------------------------------------
# 15. GOOGLE EARTH ENGINE ÓRÁS ADAT BETÖLTÉSE
# ------------------------------------------------------------

def load_gee_day(
    test_date,
):
    """
    Lekéri az adott nap 24 órás ERA5 adatait
    Google Earth Engine-ből az 50 vizsgált rácsponton.

    A mintavétel Earth Engine oldalon történik.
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


    # --------------------------------------------------------
    # VIZSGÁLT NAP
    # --------------------------------------------------------

    start = ee.Date(
        test_date.strftime(
            "%Y-%m-%d"
        )
    )


    end = start.advance(
        1,
        "day",
    )


    # --------------------------------------------------------
    # ERA5 IMAGE COLLECTION
    # --------------------------------------------------------

    collection = (
        ee.ImageCollection(
            GEE_DATASET
        )
        .filterDate(
            start,
            end,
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
    # 24 ÓRA ELLENŐRZÉSE
    # --------------------------------------------------------

    image_count = (
        collection
        .size()
        .getInfo()
    )


    print(
        f"GEE órás image-ek: "
        f"{image_count}"
    )


    if (
        image_count
        !=
        EXPECTED_HOURS
    ):

        raise ValueError(
            "A GEE-ben nem 24 órás ERA5 "
            "image található az adott napra."
        )


    grid_points = (
        create_grid_points()
    )


    image_list = (
        collection.toList(
            image_count
        )
    )


    # --------------------------------------------------------
    # EGYETLEN ÓRÁS IMAGE MINTAVÉTELE
    # --------------------------------------------------------
    #
    # Minden óránál ugyanazon az 50 rácsponton
    # kérjük le az öt meteorológiai változót.

    def sample_image(
        index,
    ):

        image = ee.Image(
            image_list.get(
                index
            )
        )


        # Az ERA5 saját natív projekcióját használjuk.

        projection = (
            image
            .select(
                "temperature_2m"
            )
            .projection()
        )


        samples = (
            image
            .sampleRegions(

                collection=grid_points,

                properties=[
                    "latitude",
                    "longitude",
                ],

                projection=projection,

                geometries=False,
            )
        )


        # Az órás timestampet minden mintához hozzáadjuk.

        time_string = (
            image
            .date()
            .format(
                "YYYY-MM-dd'T'HH:mm:ss"
            )
        )


        def add_time(
            feature,
        ):

            return feature.set(
                "valid_time",
                time_string,
            )


        return samples.map(
            add_time
        )


    # --------------------------------------------------------
    # 24 ÓRA SZERVEROLDALI FELDOLGOZÁSA
    # --------------------------------------------------------

    feature_collections = (
        ee.List.sequence(
            0,
            image_count - 1,
        )
        .map(
            sample_image
        )
    )


    # A 24 FeatureCollectiont egyetlen
    # FeatureCollectionné lapítjuk.

    feature_collection = (
        ee.FeatureCollection(
            feature_collections
        )
        .flatten()
    )


    # Egyetlen kliensoldali letöltés.
    #
    # Egy napnál ez 1200 rekord, ezért ez még
    # teljesen kezelhető méret.

    features = (
        feature_collection
        .getInfo()
    )


    rows = [
        feature[
            "properties"
        ]
        for feature
        in features[
            "features"
        ]
    ]


    gee = pd.DataFrame(
        rows
    )


    # --------------------------------------------------------
    # GEE OSZLOPNEVEK EGYSÉGESÍTÉSE
    # --------------------------------------------------------

    gee = gee.rename(
        columns={
            (
                "u_component_of_wind_10m"
            ):
            "u10",

            (
                "v_component_of_wind_10m"
            ):
            "v10",
        }
    )


    # --------------------------------------------------------
    # IDŐ ÉS KOORDINÁTÁK NORMALIZÁLÁSA
    # --------------------------------------------------------

    gee[
        "valid_time"
    ] = pd.to_datetime(
        gee[
            "valid_time"
        ],
        utc=True,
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


    # --------------------------------------------------------
    # EGYSÉGKONVERZIÓK
    # --------------------------------------------------------

    # Kelvin → Celsius

    gee[
        "temperature_2m"
    ] = (
        gee[
            "temperature_2m"
        ]
        -
        273.15
    )


    # méter → milliméter

    gee[
        "total_precipitation"
    ] = (
        gee[
            "total_precipitation"
        ]
        *
        1000.0
    )


    return gee


# ------------------------------------------------------------
# 16. ADATMINŐSÉGI ELLENŐRZÉS
# ------------------------------------------------------------

def validate_source_dataframe(
    dataframe,
    source_name,
):
    """
    Ellenőrzi, hogy az adott adatforrás valóban:

        24 óra
        ×
        50 rácspont

    struktúrát tartalmaz-e.

    Emellett vizsgáljuk:
    - duplikációkat
    - hiányzó értékeket
    - órák számát
    - rácspontok számát
    """

    print()

    print(
        f"{source_name} adatminőségi ellenőrzés:"
    )


    row_count = len(
        dataframe
    )


    hour_count = (
        dataframe[
            "valid_time"
        ]
        .nunique()
    )


    grid_count = (
        dataframe[
            [
                "latitude",
                "longitude",
            ]
        ]
        .drop_duplicates()
        .shape[0]
    )


    duplicates = (
        dataframe
        .duplicated(
            subset=[
                "valid_time",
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


    print(
        f"  Rekordok: {row_count:,}"
    )

    print(
        f"  Órák: {hour_count}"
    )

    print(
        f"  Rácspontok: {grid_count}"
    )

    print(
        f"  Duplikációk: {duplicates}"
    )

    print(
        f"  Hiányzó értékek: {missing}"
    )


    if (
        row_count
        !=
        EXPECTED_ROWS
    ):

        raise ValueError(
            f"{source_name}: hibás rekordmennyiség."
        )


    if (
        hour_count
        !=
        EXPECTED_HOURS
    ):

        raise ValueError(
            f"{source_name}: "
            "nem 24 különböző óra található."
        )


    if (
        grid_count
        !=
        EXPECTED_GRID_POINTS
    ):

        raise ValueError(
            f"{source_name}: "
            "nem 50 ERA5 rácspont található."
        )


    if (
        duplicates
        !=
        0
    ):

        raise ValueError(
            f"{source_name}: "
            "duplikált rekordok találhatók."
        )


    if (
        missing
        !=
        0
    ):

        raise ValueError(
            f"{source_name}: "
            "hiányzó értékek találhatók."
        )


# ------------------------------------------------------------
# 17. VALIDÁCIÓS METRIKÁK SZÁMÍTÁSA
# ------------------------------------------------------------

def calculate_metrics(
    comparison,
):
    """
    Kiszámítja a CDS ↔ GEE eltéréseket
    mind az öt vizsgált meteorológiai változóra.

    A pandas merge során ezt használjuk:

        suffixes=("_cds", "_gee")

    Emiatt például:

        temperature_2m_cds
        temperature_2m_gee

    lesz az eredeti temperature_2m oszlopból.

    Ez volt az előző verzió hibája:
    ott tévesen gee_temperature_2m oszlopot kerestünk.
    """

    variables = [

        (
            "temperature_2m",
            "Hőmérséklet",
            "°C",
        ),

        (
            "total_precipitation",
            "Órás csapadék",
            "mm",
        ),

        (
            "surface_pressure",
            "Felszíni légnyomás",
            "Pa",
        ),

        (
            "u10",
            "U szélkomponens",
            "m/s",
        ),

        (
            "v10",
            "V szélkomponens",
            "m/s",
        ),
    ]


    summary_rows = []


    print()

    print(
        "============================================"
    )

    print(
        "FRISS CDS ↔ GEE VALIDÁCIÓS STATISZTIKÁK"
    )

    print(
        "============================================"
    )


    for (
        variable,
        label,
        unit,
    ) in variables:


        # ----------------------------------------------------
        # FONTOS:
        #
        # A merge utáni oszlopnevek:
        #
        #   <változó>_cds
        #   <változó>_gee
        #
        # például:
        #
        #   temperature_2m_cds
        #   temperature_2m_gee
        # ----------------------------------------------------

        cds_column = (
            f"{variable}_cds"
        )


        gee_column = (
            f"{variable}_gee"
        )


        # Biztonsági ellenőrzés:
        # ha valamelyik oszlop hiányzik,
        # érthető hibát kapjunk.

        if (
            cds_column
            not in comparison.columns
        ):

            raise KeyError(
                f"Hiányzó oszlop: {cds_column}"
            )


        if (
            gee_column
            not in comparison.columns
        ):

            raise KeyError(
                f"Hiányzó oszlop: {gee_column}"
            )


        # ----------------------------------------------------
        # GEE - CDS ELTÉRÉS
        # ----------------------------------------------------

        diff = (
            comparison[
                gee_column
            ]
            -
            comparison[
                cds_column
            ]
        )


        # ----------------------------------------------------
        # MAE
        #
        # Átlagos abszolút eltérés.
        # ----------------------------------------------------

        mae = float(
            diff
            .abs()
            .mean()
        )


        # ----------------------------------------------------
        # RMSE
        #
        # A nagyobb hibákat erősebben bünteti.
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
        # BIAS
        #
        # Pozitív:
        #   GEE átlagosan nagyobb.
        #
        # Negatív:
        #   GEE átlagosan kisebb.
        # ----------------------------------------------------

        bias = float(
            diff.mean()
        )


        # ----------------------------------------------------
        # MAXIMUM ABSZOLÚT ELTÉRÉS
        # ----------------------------------------------------

        max_abs = float(
            diff
            .abs()
            .max()
        )


        # ----------------------------------------------------
        # PEARSON KORRELÁCIÓ
        # ----------------------------------------------------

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


        # ----------------------------------------------------
        # REKORDSZINTŰ DIFF OSZLOP
        # ----------------------------------------------------
        #
        # A részletes CSV-be is elmentjük,
        # így később óránként/rácspontonként
        # visszakereshető az eltérés.

        diff_column = (
            f"diff_{variable}"
        )


        comparison[
            diff_column
        ] = diff


        # ----------------------------------------------------
        # TERMINÁL OUTPUT
        # ----------------------------------------------------

        print()

        print(
            label
        )


        print(
            f"  MAE: "
            f"{mae:.8f} {unit}"
        )


        print(
            f"  RMSE: "
            f"{rmse:.8f} {unit}"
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


        # ----------------------------------------------------
        # SUMMARY CSV SOR
        # ----------------------------------------------------

        summary_rows.append(
            {
                "variable":
                variable,

                "label":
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


    return pd.DataFrame(
        summary_rows
    )


# ------------------------------------------------------------
# 18. MAIN PROGRAM
# ------------------------------------------------------------

def main():
    """
    A teljes validációs folyamat vezérlése.
    """

    args = (
        parse_arguments()
    )


    test_date = (
        validate_date(
            args.date
        )
    )


    paths = (
        create_paths(
            test_date
        )
    )


    print(
        "============================================"
    )

    print(
        "HISTORIKUS ERA5 CDS ↔ GEE SPOT-CHECK"
    )

    print(
        "============================================"
    )

    print(
        f"Dátum: {test_date.date()}"
    )


    # --------------------------------------------------------
    # 1. FRISS CDS KONTROLL
    # --------------------------------------------------------

    download_fresh_cds(
        test_date,
        paths[
            "download"
        ],
        args.refresh,
    )


    # A CDS válasz lehet közvetlen NetCDF
    # vagy ZIP több NetCDF-fel.

    netcdf_files = (
        prepare_netcdf_files(
            paths[
                "download"
            ],
            paths[
                "extracted"
            ],
        )
    )


    cds = (
        load_fresh_cds(
            netcdf_files
        )
    )


    validate_source_dataframe(
        cds,
        "CDS",
    )


    # --------------------------------------------------------
    # 2. GOOGLE EARTH ENGINE
    # --------------------------------------------------------

    print()

    print(
        "Google Earth Engine adatok lekérése..."
    )


    gee = (
        load_gee_day(
            test_date
        )
    )


    validate_source_dataframe(
        gee,
        "GEE",
    )


    # --------------------------------------------------------
    # 3. CDS ↔ GEE ÖSSZEKAPCSOLÁS
    # --------------------------------------------------------
    #
    # Kulcs:
    #
    #   valid_time
    #   latitude
    #   longitude
    #
    # suffixes:
    #
    #   temperature_2m_cds
    #   temperature_2m_gee
    #
    # stb.

    comparison = pd.merge(

        cds,

        gee,

        on=[
            "valid_time",
            "latitude",
            "longitude",
        ],

        how="outer",

        suffixes=(
            "_cds",
            "_gee",
        ),

        validate=(
            "one_to_one"
        ),

        indicator=True,
    )


    # --------------------------------------------------------
    # 4. MERGE ELLENŐRZÉS
    # --------------------------------------------------------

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


    # Minden rekordnak mindkét adatforrásban
    # jelen kell lennie.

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
        comparison
        .drop(
            columns=[
                "_merge"
            ]
        )
    )


    print()

    print(
        f"Összekapcsolt rekordok: "
        f"{len(comparison):,}"
    )


    if (
        len(comparison)
        !=
        EXPECTED_ROWS
    ):

        raise ValueError(
            "A merge után nem 1200 rekord maradt."
        )


    # --------------------------------------------------------
    # 5. VALIDÁCIÓS METRIKÁK
    # --------------------------------------------------------

    summary = (
        calculate_metrics(
            comparison
        )
    )


    # --------------------------------------------------------
    # 6. EREDMÉNYEK MENTÉSE
    # --------------------------------------------------------

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    # Rekordszintű eredmény:
    #
    # minden óra × minden rácspont
    # + CDS érték
    # + GEE érték
    # + eltérés

    comparison.to_csv(
        paths[
            "comparison"
        ],
        index=False,
    )


    # Összesített metrikák.

    summary.to_csv(
        paths[
            "summary"
        ],
        index=False,
    )


    # --------------------------------------------------------
    # 7. VÉGSŐ ÖSSZEFOGLALÓ
    # --------------------------------------------------------

    print()

    print(
        "============================================"
    )

    print(
        "HISTORIKUS SPOT-CHECK SIKERESEN BEFEJEZVE"
    )

    print(
        "============================================"
    )


    print(
        "Dátum:"
    )

    print(
        f"  {test_date.date()}"
    )


    print(
        "Összehasonlított rekordok:"
    )

    print(
        f"  {len(comparison):,}"
    )


    print(
        "Részletes összehasonlítás:"
    )

    print(
        f"  {paths['comparison']}"
    )


    print(
        "Összefoglaló metrikák:"
    )

    print(
        f"  {paths['summary']}"
    )


# ------------------------------------------------------------
# 19. PROGRAM INDÍTÁSA
# ------------------------------------------------------------
#
# Ez biztosítja, hogy a main() csak akkor fusson le,
# ha közvetlenül ezt a Python fájlt indítjuk.
# ------------------------------------------------------------

if __name__ == "__main__":

    main()