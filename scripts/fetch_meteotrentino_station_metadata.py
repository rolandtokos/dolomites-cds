"""
MeteoTrentino meteorológiai állomás-metaadatok begyűjtése
==========================================================

Mit csinál ez a script?
-----------------------
A script a MeteoTrentino hivatalos webszolgáltatásából letölti
a Trento autonóm provincia meteorológiai állomásainak metaadatait.

A letöltött állomásokból csak azokat tartja meg, amelyek
beleesnek a szakdolgozatban használt ERA5 vizsgálati területbe.

Minden állomáshoz meghatározza:

- az állomás hivatalos azonosítóját,
- az állomás nevét,
- földrajzi koordinátáit,
- tengerszint feletti magasságát,
- működésének kezdő és záró időpontját,
- egy gyakorlati magassági kategóriát,
- a hozzá legközelebb található ERA5-rácspontot,
- az állomás és az ERA5-rácspont közötti távolságot.

Miért van erre szükség?
-----------------------
A projekt következő nagy lépése az ERA5-adatok validálása
valódi meteorológiai állomásmérésekkel.

Nem szeretnénk kézzel, szubjektíven három trentinói állomást
kiválasztani. Először létrehozunk egy reprodukálható
állomásjelölt-adatbázist.

Ebből később olyan három állomást választunk, amelyek:

1. a vizsgálati ERA5-területen belül találhatók,
2. megfelelő hosszúságú historikus adatsorral rendelkeznek,
3. eltérő tengerszint feletti magasságot reprezentálnak,
4. megfelelő meteorológiai változókat mérnek,
5. térben is megfelelően reprezentálják Trentino területét.

A script tehát még NEM végleges állomásválasztást végez.
Az állomásjelöltek metaadatainak szabványosított előkészítése
a feladata.

Hivatalos adatforrás:
MeteoTrentino Web Service
https://dati.meteotrentino.it/

A script a listaStazioniXml végpontot használja.
"""

from pathlib import Path

import math
import urllib.request
import xml.etree.ElementTree as ET

import geopandas as gpd
import pandas as pd
from shapely.geometry import Point


# ------------------------------------------------------------
# 1. ADATFORRÁS
# ------------------------------------------------------------

# A MeteoTrentino hivatalos webservice-végpontja.
#
# Ez az XML-végpont tartalmazza az automata meteorológiai
# állomások alapvető metaadatait:
#
# - codice       = állomáskód
# - nome         = állomás neve
# - nomebreve    = rövid név
# - quota        = tengerszint feletti magasság
# - latitudine   = földrajzi szélesség
# - longitudine  = földrajzi hosszúság
# - inizio       = működés kezdete
# - fine         = működés vége
METEOTRENTINO_STATION_URL = (
    "https://dati.meteotrentino.it/"
    "service.asmx/listaStazioniXml"
)


# ------------------------------------------------------------
# 2. PROJEKTFÁJLOK
# ------------------------------------------------------------

# A korábbi GIS-lépésben létrehozott teljes
# ERA5-vizsgálati terület.
ERA5_COVERAGE_FILE = Path(
    "data/processed/analytics/gis/"
    "era5_grid_coverage_international.geojson"
)


# Az 50 ERA5-rácspont koordinátáit és földrajzi
# besorolását tartalmazó fájl.
ERA5_GRIDPOINT_FILE = Path(
    "data/processed/analytics/gis/"
    "era5_gridpoint_international_assignment.csv"
)


# A MeteoTrentino eredeti XML-válaszát külön is megőrizzük.
#
# Ez Bronze / Raw jellegű adat:
# változtatás nélkül tároljuk a hivatalos forrásból
# kapott eredeti metaadatot.
RAW_OUTPUT_DIR = Path(
    "data/raw/stations/meteotrentino"
)

RAW_XML_FILE = (
    RAW_OUTPUT_DIR
    /
    "meteotrentino_station_metadata.xml"
)


# A feldolgozott állomásjelölt-lista helye.
PROCESSED_OUTPUT_DIR = Path(
    "data/processed/analytics/stations"
)

PROCESSED_OUTPUT_FILE = (
    PROCESSED_OUTPUT_DIR
    /
    "meteotrentino_station_candidates.csv"
)


# ------------------------------------------------------------
# 3. PROJEKTBEÁLLÍTÁSOK
# ------------------------------------------------------------

EXPECTED_ERA5_GRID_POINTS = 50


# ------------------------------------------------------------
# 4. MAGASSÁGI KATEGÓRIÁK
# ------------------------------------------------------------

# Ezek a kategóriák NEM meteorológiai szabványos
# magassági osztályok.
#
# Kizárólag az állomásválasztást segítő gyakorlati
# kategóriák a szakdolgozat validációs mintájához.
#
# A végleges állomásválasztásnál nem csak ezekre,
# hanem a térbeli helyzetre és az adatsor hosszára
# is figyelni fogunk.
VALLEY_MAX_ELEVATION_M = 800
MID_ELEVATION_MAX_M = 1600


# ------------------------------------------------------------
# 5. SEGÉDFÜGGVÉNY: XML-MEZŐ KIOLVASÁSA
# ------------------------------------------------------------

def get_xml_text(
    element: ET.Element,
    field_name: str,
) -> str | None:
    """
    Biztonságosan kiolvassa egy MeteoTrentino XML-mező értékét.

    A MeteoTrentino XML namespace-t használ, ezért a {*}
    wildcard segítségével nem kell a namespace pontos
    szövegét külön kezelnünk.
    """

    child = element.find(
        f"{{*}}{field_name}"
    )

    # Ha a mező nem található, None értéket adunk vissza.
    if child is None:
        return None

    # Ha maga az XML-elem létezik, de nincs benne szöveg,
    # szintén None értékkel térünk vissza.
    if child.text is None:
        return None

    # A fölösleges whitespace karaktereket eltávolítjuk.
    return child.text.strip()


# ------------------------------------------------------------
# 6. SEGÉDFÜGGVÉNY: SZÁMMÁ ALAKÍTÁS
# ------------------------------------------------------------

def safe_float(
    value: str | None,
) -> float | None:
    """
    Szöveges értéket lebegőpontos számmá alakít.

    Hibás vagy hiányzó érték esetén nem állítjuk le
    a teljes feldolgozást, hanem None értéket adunk vissza.
    """

    if value is None:
        return None

    try:

        # Biztonsági okból az esetleges olasz tizedesvesszőt
        # is tizedesponttá alakítjuk.
        return float(
            value.replace(
                ",",
                ".",
            )
        )

    except ValueError:

        return None


def safe_int(
    value: str | None,
) -> int | None:
    """
    Szöveges magassági értéket egész számmá alakít.

    Egyes források a magasságot lebegőpontos formában
    is megadhatják, ezért először float-tá alakítjuk.
    """

    numeric_value = safe_float(
        value
    )

    if numeric_value is None:
        return None

    return int(
        round(
            numeric_value
        )
    )


# ------------------------------------------------------------
# 7. METEOTRENTINO XML LETÖLTÉSE
# ------------------------------------------------------------

def download_station_metadata() -> Path:
    """
    Letölti a MeteoTrentino hivatalos állomáslistáját.

    Az eredeti XML-fájlt eltesszük a data/raw könyvtárba,
    így a feldolgozás később reprodukálható és auditálható.
    """

    RAW_OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    print(
        "MeteoTrentino állomás-metaadatok letöltése..."
    )

    # User-Agent fejlécet használunk, mert egyes
    # webszerverek blokkolják az alapértelmezett
    # Python urllib kéréseket.
    request = urllib.request.Request(
        METEOTRENTINO_STATION_URL,
        headers={
            "User-Agent": (
                "Mozilla/5.0 "
                "dolomites-cds-thesis"
            ),
        },
    )

    # A teljes HTTP-választ binárisan olvassuk be.
    with urllib.request.urlopen(
        request,
        timeout=60,
    ) as response:

        content = response.read()


    # Az eredeti XML-t módosítás nélkül eltároljuk.
    with open(
        RAW_XML_FILE,
        "wb",
    ) as output_file:

        output_file.write(
            content
        )


    print(
        f"  Mentve: {RAW_XML_FILE}"
    )

    return RAW_XML_FILE


# ------------------------------------------------------------
# 8. XML ÁLLOMÁSLISTA FELDOLGOZÁSA
# ------------------------------------------------------------

def parse_station_metadata(
    xml_file: Path,
) -> pd.DataFrame:
    """
    Feldolgozza a MeteoTrentino XML állomáslistáját,
    és pandas DataFrame-et készít belőle.
    """

    print(
        "MeteoTrentino XML feldolgozása..."
    )

    # Beolvassuk az XML dokumentumot.
    tree = ET.parse(
        xml_file
    )

    root = tree.getroot()


    # A dokumentumban minden <site> elem
    # egy meteorológiai állomást reprezentál.
    sites = root.findall(
        ".//{*}site"
    )


    if not sites:

        raise ValueError(
            "A MeteoTrentino XML-ben nem találhatók "
            "<site> állomáselemek."
        )


    rows = []


    for site in sites:

        # A hivatalos állomásazonosító.
        station_id = get_xml_text(
            site,
            "codice",
        )

        # Teljes állomásnév.
        station_name = get_xml_text(
            site,
            "nome",
        )

        # Rövidített állomásnév.
        station_short_name = get_xml_text(
            site,
            "nomebreve",
        )

        # Tengerszint feletti magasság méterben.
        elevation_m = safe_int(
            get_xml_text(
                site,
                "quota",
            )
        )

        # WGS84 földrajzi koordináták.
        latitude = safe_float(
            get_xml_text(
                site,
                "latitudine",
            )
        )

        longitude = safe_float(
            get_xml_text(
                site,
                "longitudine",
            )
        )

        # Az állomás működési időszakának
        # MeteoTrentino által közölt kezdete és vége.
        start_raw = get_xml_text(
            site,
            "inizio",
        )

        end_raw = get_xml_text(
            site,
            "fine",
        )


        rows.append(
            {
                "station_id": station_id,
                "station_name": station_name,
                "station_short_name": station_short_name,
                "latitude": latitude,
                "longitude": longitude,
                "elevation_m": elevation_m,
                "operation_start_raw": start_raw,
                "operation_end_raw": end_raw,
                "provider": "MeteoTrentino",
                "country": "Italy",
                "nuts3_name": "Trento",
                "nuts3_code": "ITH20",
            }
        )


    stations = pd.DataFrame(
        rows
    )


    # --------------------------------------------------------
    # ALAPVETŐ ADATMINŐSÉGI ELLENŐRZÉS
    # --------------------------------------------------------

    # Koordináta nélkül az állomást nem tudnánk
    # térinformatikailag kezelni vagy ERA5-rácshoz rendelni.
    missing_coordinates = stations[
        stations[
            [
                "latitude",
                "longitude",
            ]
        ]
        .isna()
        .any(
            axis=1
        )
    ]


    if len(missing_coordinates) > 0:

        print(
            "  Figyelem: "
            f"{len(missing_coordinates)} állomásnak "
            "hiányzik a koordinátája."
        )


    print(
        f"  MeteoTrentino állomások száma: "
        f"{len(stations)}"
    )

    return stations


# ------------------------------------------------------------
# 9. MAGASSÁGI KATEGÓRIA
# ------------------------------------------------------------

def classify_elevation(
    elevation_m,
) -> str:
    """
    Gyakorlati magassági kategóriát rendel az állomáshoz.

    A kategóriák az állomásválasztást segítik,
    nem hivatalos klimatológiai osztályok.
    """

    if pd.isna(
        elevation_m
    ):

        return "ismeretlen"


    if elevation_m < VALLEY_MAX_ELEVATION_M:

        return "völgyi / alacsony"


    if elevation_m < MID_ELEVATION_MAX_M:

        return "középmagas"


    return "magashegyi"


# ------------------------------------------------------------
# 10. ERA5 VIZSGÁLATI TERÜLET BETÖLTÉSE
# ------------------------------------------------------------

def load_era5_coverage():
    """
    Beolvassa a teljes ERA5 vizsgálati terület GeoJSON-ját.
    """

    if not ERA5_COVERAGE_FILE.exists():

        raise FileNotFoundError(
            "Nem található az ERA5 lefedettségi GeoJSON: "
            f"{ERA5_COVERAGE_FILE}"
        )


    coverage = gpd.read_file(
        ERA5_COVERAGE_FILE
    )


    # Biztosítjuk, hogy a koordinátarendszer WGS84 legyen,
    # mert a MeteoTrentino koordinátái is földrajzi
    # szélesség/hosszúság formában érkeznek.
    coverage = coverage.to_crs(
        "EPSG:4326"
    )


    # A korábbi script ugyan egyetlen összefüggő geometriát
    # készített, de union_all használatával akkor is működik,
    # ha később több geometria kerülne a fájlba.
    coverage_geometry = (
        coverage
        .geometry
        .union_all()
    )


    return coverage_geometry


# ------------------------------------------------------------
# 11. ÁLLOMÁSOK SZŰRÉSE AZ ERA5 DOMAINRE
# ------------------------------------------------------------

def filter_stations_to_era5_domain(
    stations: pd.DataFrame,
    coverage_geometry,
) -> pd.DataFrame:
    """
    Csak a tényleges ERA5-vizsgálati területen belül
    található meteorológiai állomásokat tartja meg.
    """

    rows = []


    for row in stations.itertuples():

        # Koordináta nélküli állomást nem tudunk
        # térinformatikailag besorolni.
        if (
            pd.isna(
                row.latitude
            )
            or
            pd.isna(
                row.longitude
            )
        ):

            continue


        point = Point(
            float(
                row.longitude
            ),
            float(
                row.latitude
            ),
        )


        # intersects-t használunk a contains helyett,
        # így a pontosan a domain határára eső állomás
        # sem marad ki.
        if coverage_geometry.intersects(
            point
        ):

            rows.append(
                row._asdict()
            )


    result = pd.DataFrame(
        rows
    )


    print(
        "  ERA5-domainbe eső MeteoTrentino állomások: "
        f"{len(result)}"
    )


    if result.empty:

        raise ValueError(
            "Egyetlen MeteoTrentino állomás sem esik "
            "az ERA5 vizsgálati területre."
        )


    return result


# ------------------------------------------------------------
# 12. ERA5 RÁCSPONTOK BETÖLTÉSE
# ------------------------------------------------------------

def load_era5_gridpoints() -> pd.DataFrame:
    """
    Beolvassa az 50 ERA5-rácspont koordinátáit.
    """

    if not ERA5_GRIDPOINT_FILE.exists():

        raise FileNotFoundError(
            "Nem található az ERA5-rácspont fájl: "
            f"{ERA5_GRIDPOINT_FILE}"
        )


    gridpoints = pd.read_csv(
        ERA5_GRIDPOINT_FILE
    )


    required_columns = {
        "grid_id",
        "latitude",
        "longitude",
    }


    missing_columns = (
        required_columns
        -
        set(
            gridpoints.columns
        )
    )


    if missing_columns:

        raise ValueError(
            "Hiányzó ERA5-rácspont oszlopok: "
            f"{sorted(missing_columns)}"
        )


    # Ellenőrizzük, hogy továbbra is pontosan
    # az 50 pontos vizsgálati ráccsal dolgozunk.
    if len(gridpoints) != EXPECTED_ERA5_GRID_POINTS:

        raise ValueError(
            "Hibás ERA5-rácspontszám. "
            f"Várt: {EXPECTED_ERA5_GRID_POINTS}; "
            f"kapott: {len(gridpoints)}"
        )


    return gridpoints[
        [
            "grid_id",
            "latitude",
            "longitude",
        ]
    ].copy()


# ------------------------------------------------------------
# 13. HAVERSINE TÁVOLSÁG
# ------------------------------------------------------------

def haversine_distance_km(
    latitude_1: float,
    longitude_1: float,
    latitude_2: float,
    longitude_2: float,
) -> float:
    """
    Két WGS84 koordináta közötti közelítő
    nagykörtávolságot számít kilométerben.

    Erre azért van szükség, hogy minden meteorológiai
    állomáshoz megtaláljuk a legközelebbi ERA5-rácspontot.
    """

    earth_radius_km = 6371.0088


    lat1 = math.radians(
        latitude_1
    )

    lon1 = math.radians(
        longitude_1
    )

    lat2 = math.radians(
        latitude_2
    )

    lon2 = math.radians(
        longitude_2
    )


    delta_lat = (
        lat2
        -
        lat1
    )

    delta_lon = (
        lon2
        -
        lon1
    )


    a = (
        math.sin(
            delta_lat / 2.0
        )
        ** 2
        +
        math.cos(
            lat1
        )
        *
        math.cos(
            lat2
        )
        *
        math.sin(
            delta_lon / 2.0
        )
        ** 2
    )


    c = (
        2.0
        *
        math.atan2(
            math.sqrt(
                a
            ),
            math.sqrt(
                1.0 - a
            ),
        )
    )


    return (
        earth_radius_km
        *
        c
    )


# ------------------------------------------------------------
# 14. LEGKÖZELEBBI ERA5-RÁCSPONT HOZZÁRENDELÉSE
# ------------------------------------------------------------

def assign_nearest_era5_gridpoint(
    stations: pd.DataFrame,
    gridpoints: pd.DataFrame,
) -> pd.DataFrame:
    """
    Minden meteorológiai állomáshoz megkeresi
    a földrajzilag legközelebbi ERA5-rácspontot.
    """

    output_rows = []


    for station in stations.itertuples():

        nearest_grid_id = None
        nearest_grid_latitude = None
        nearest_grid_longitude = None
        nearest_distance_km = None


        # Az állomást mind az 50 ERA5-rácsponttal
        # összehasonlítjuk.
        for gridpoint in gridpoints.itertuples():

            distance_km = haversine_distance_km(
                float(
                    station.latitude
                ),
                float(
                    station.longitude
                ),
                float(
                    gridpoint.latitude
                ),
                float(
                    gridpoint.longitude
                ),
            )


            # Az első pont automatikusan az aktuális
            # legközelebbi pont lesz.
            #
            # Ezután csak akkor cseréljük le,
            # ha kisebb távolságot találunk.
            if (
                nearest_distance_km is None
                or
                distance_km
                <
                nearest_distance_km
            ):

                nearest_grid_id = (
                    gridpoint.grid_id
                )

                nearest_grid_latitude = (
                    gridpoint.latitude
                )

                nearest_grid_longitude = (
                    gridpoint.longitude
                )

                nearest_distance_km = (
                    distance_km
                )


        station_dict = (
            station._asdict()
        )


        # Az állomás eredeti metaadatait kiegészítjük
        # a legközelebbi ERA5-rácspont információival.
        station_dict.update(
            {
                "nearest_era5_grid_id": (
                    nearest_grid_id
                ),

                "nearest_era5_latitude": (
                    nearest_grid_latitude
                ),

                "nearest_era5_longitude": (
                    nearest_grid_longitude
                ),

                "nearest_era5_distance_km": round(
                    nearest_distance_km,
                    3,
                ),
            }
        )


        output_rows.append(
            station_dict
        )


    return pd.DataFrame(
        output_rows
    )


# ------------------------------------------------------------
# 15. FŐPROGRAM
# ------------------------------------------------------------

def main() -> None:
    """
    Lefuttatja a teljes MeteoTrentino
    állomás-metaadat feldolgozási folyamatot.
    """

    print()

    print(
        "============================================"
    )

    print(
        "METEOTRENTINO ÁLLOMÁSJELÖLTEK"
    )

    print(
        "============================================"
    )


    # --------------------------------------------------------
    # 15.1. HIVATALOS ÁLLOMÁSLISTA LETÖLTÉSE
    # --------------------------------------------------------

    xml_file = (
        download_station_metadata()
    )


    # --------------------------------------------------------
    # 15.2. XML FELDOLGOZÁSA
    # --------------------------------------------------------

    stations = (
        parse_station_metadata(
            xml_file
        )
    )


    # --------------------------------------------------------
    # 15.3. ERA5 LEFEDETTSÉG BETÖLTÉSE
    # --------------------------------------------------------

    coverage_geometry = (
        load_era5_coverage()
    )


    # --------------------------------------------------------
    # 15.4. ÁLLOMÁSOK TÉRBELI SZŰRÉSE
    # --------------------------------------------------------

    stations = (
        filter_stations_to_era5_domain(
            stations,
            coverage_geometry,
        )
    )


    # --------------------------------------------------------
    # 15.5. MAGASSÁGI KATEGÓRIA
    # --------------------------------------------------------

    # A kategória segít majd kiválasztani egy völgyi,
    # egy középmagas és egy magashegyi állomást.
    stations[
        "elevation_band"
    ] = (
        stations[
            "elevation_m"
        ]
        .apply(
            classify_elevation
        )
    )


    # --------------------------------------------------------
    # 15.6. ERA5 RÁCSPONT HOZZÁRENDELÉSE
    # --------------------------------------------------------

    gridpoints = (
        load_era5_gridpoints()
    )


    stations = (
        assign_nearest_era5_gridpoint(
            stations,
            gridpoints,
        )
    )


    # --------------------------------------------------------
    # 15.7. RENDEZÉS
    # --------------------------------------------------------

    # Elsősorban magasság szerint rendezzük a jelölteket.
    #
    # Ez most azért praktikus, mert rögtön láthatjuk,
    # mennyire széles magassági tartományból tudunk választani.
    stations = (
        stations
        .sort_values(
            [
                "elevation_m",
                "station_name",
            ],
            ascending=[
                True,
                True,
            ],
            na_position="last",
        )
        .reset_index(
            drop=True
        )
    )


    # --------------------------------------------------------
    # 15.8. OUTPUT KÖNYVTÁR
    # --------------------------------------------------------

    PROCESSED_OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    # --------------------------------------------------------
    # 15.9. CSV MENTÉS
    # --------------------------------------------------------

    stations.to_csv(
        PROCESSED_OUTPUT_FILE,
        index=False,
    )


    # --------------------------------------------------------
    # 15.10. TERMINÁL ÖSSZEFOGLALÓ
    # --------------------------------------------------------

    print()

    print(
        "METEOTRENTINO ÁLLOMÁSJELÖLTEK ELKÉSZÜLTEK ✅"
    )

    print()


    print(
        f"ERA5-domainbe eső állomások: "
        f"{len(stations)}"
    )


    # Magassági kategóriánként összesítjük,
    # hány állomás áll rendelkezésünkre.
    elevation_counts = (
        stations[
            "elevation_band"
        ]
        .value_counts()
    )


    print()

    print(
        "MAGASSÁGI KATEGÓRIÁK:"
    )


    for category, count in elevation_counts.items():

        print(
            f"  - {category}: "
            f"{count} állomás"
        )


    print()

    print(
        "MAGASSÁGI TARTOMÁNY:"
    )


    valid_elevations = (
        stations[
            "elevation_m"
        ]
        .dropna()
    )


    if not valid_elevations.empty:

        print(
            f"  legalacsonyabb: "
            f"{int(valid_elevations.min())} m"
        )

        print(
            f"  legmagasabb: "
            f"{int(valid_elevations.max())} m"
        )


    print()

    print(
        "LEGKÖZELEBBI ERA5-PONT TÁVOLSÁGA:"
    )


    print(
        f"  átlag: "
        f"{stations['nearest_era5_distance_km'].mean():.2f} km"
    )

    print(
        f"  minimum: "
        f"{stations['nearest_era5_distance_km'].min():.2f} km"
    )

    print(
        f"  maximum: "
        f"{stations['nearest_era5_distance_km'].max():.2f} km"
    )


    print()

    print(
        "ÁLLOMÁSJELÖLTEK:"
    )


    # A terminálban rövid, áttekinthető listát írunk ki.
    for row in stations.itertuples():

        elevation_text = (
            f"{int(row.elevation_m)} m"
            if pd.notna(
                row.elevation_m
            )
            else
            "ismeretlen magasság"
        )


        print(
            f"  - {row.station_name} "
            f"[{row.station_id}] | "
            f"{elevation_text} | "
            f"{row.elevation_band} | "
            f"ERA5 #{row.nearest_era5_grid_id} | "
            f"{row.nearest_era5_distance_km:.2f} km"
        )


    print()

    print(
        f"Kimenet: "
        f"{PROCESSED_OUTPUT_FILE}"
    )


    print(
        "============================================"
    )


# ------------------------------------------------------------
# 16. SCRIPT INDÍTÁSA
# ------------------------------------------------------------

# A main() csak közvetlen scriptfuttatáskor indul el.
# Importálás esetén a feldolgozás nem fut automatikusan.
if __name__ == "__main__":
    main()