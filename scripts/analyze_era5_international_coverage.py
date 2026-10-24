from pathlib import Path

import shutil
import urllib.request
import zipfile

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import Point, box


# ------------------------------------------------------------
# 1. ERA5 RÁCS BEÁLLÍTÁSAI
# ------------------------------------------------------------

MIN_LAT = 45.75
MAX_LAT = 46.75

MIN_LON = 10.75
MAX_LON = 13.00

GRID_STEP = 0.25
HALF_GRID_STEP = GRID_STEP / 2.0

EXPECTED_GRID_POINTS = 50


# ------------------------------------------------------------
# 2. TÉRINFORMATIKAI BEÁLLÍTÁSOK
# ------------------------------------------------------------

WGS84_CRS = "EPSG:4326"

# Európai területszámításhoz megfelelő
# ETRS89 / LAEA Europe vetület.
AREA_CRS = "EPSG:3035"

MIN_INTERSECTION_AREA_KM2 = 0.01


# ------------------------------------------------------------
# 3. KÖNYVTÁRAK
# ------------------------------------------------------------

RAW_GIS_DIR = Path(
    "data/raw/gis/gisco_2024"
)

OUTPUT_DIR = Path(
    "data/processed/analytics/gis"
)


# ------------------------------------------------------------
# 4. EUROSTAT GISCO 2024 ADATFORRÁSOK
# ------------------------------------------------------------

COUNTRY_URL = (
    "https://gisco-services.ec.europa.eu/"
    "distribution/v2/countries/shp/"
    "CNTR_RG_01M_2024_4326.shp.zip"
)

NUTS2_URL = (
    "https://gisco-services.ec.europa.eu/"
    "distribution/v2/nuts/shp/"
    "NUTS_RG_01M_2024_4326_LEVL_2.shp.zip"
)

NUTS3_URL = (
    "https://gisco-services.ec.europa.eu/"
    "distribution/v2/nuts/shp/"
    "NUTS_RG_01M_2024_4326_LEVL_3.shp.zip"
)


COUNTRY_ZIP = (
    RAW_GIS_DIR
    /
    "CNTR_RG_01M_2024_4326.shp.zip"
)

NUTS2_ZIP = (
    RAW_GIS_DIR
    /
    "NUTS_RG_01M_2024_4326_LEVL_2.shp.zip"
)

NUTS3_ZIP = (
    RAW_GIS_DIR
    /
    "NUTS_RG_01M_2024_4326_LEVL_3.shp.zip"
)


COUNTRY_DIR = (
    RAW_GIS_DIR
    /
    "countries"
)

NUTS2_DIR = (
    RAW_GIS_DIR
    /
    "nuts2"
)

NUTS3_DIR = (
    RAW_GIS_DIR
    /
    "nuts3"
)


# ------------------------------------------------------------
# 5. SEGÉDFÜGGVÉNYEK
# ------------------------------------------------------------

def repair_text_encoding(
    value,
):
    """
    Egyszerű javítás az olyan hibásan dekódolt
    UTF-8 szövegekre, mint például:

        SÃ¼dtirol -> Südtirol

    Ha a szöveg nem javítható biztonságosan,
    az eredeti értéket tartjuk meg.
    """

    if not isinstance(
        value,
        str,
    ):

        return value


    suspicious_characters = (
        "Ã",
        "Â",
        "â",
    )


    if not any(
        character in value
        for character in suspicious_characters
    ):

        return value


    try:

        return (
            value
            .encode(
                "latin1"
            )
            .decode(
                "utf-8"
            )
        )

    except (
        UnicodeEncodeError,
        UnicodeDecodeError,
    ):

        return value


def repair_dataframe_text(
    dataframe: gpd.GeoDataFrame,
) -> gpd.GeoDataFrame:

    result = (
        dataframe
        .copy()
    )


    for column in result.columns:

        if column == "geometry":

            continue


        if (
            result[
                column
            ]
            .dtype
            ==
            "object"
        ):

            result[
                column
            ] = (
                result[
                    column
                ]
                .map(
                    repair_text_encoding
                )
            )


    return result


def find_column(
    dataframe: pd.DataFrame,
    candidates: list[str],
) -> str:

    for candidate in candidates:

        if candidate in dataframe.columns:

            return candidate


    raise ValueError(
        "Nem található megfelelő attribútumoszlop. "
        f"Próbált oszlopok: {candidates}. "
        f"Elérhető oszlopok: "
        f"{list(dataframe.columns)}"
    )


# ------------------------------------------------------------
# 6. LETÖLTÉS ÉS KITÖMÖRÍTÉS
# ------------------------------------------------------------

def download_file(
    url: str,
    destination: Path,
) -> None:

    destination.parent.mkdir(
        parents=True,
        exist_ok=True,
    )


    if destination.exists():

        print(
            f"  Már rendelkezésre áll: "
            f"{destination.name}"
        )

        return


    print(
        f"  Letöltés: "
        f"{destination.name}"
    )


    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0",
        },
    )


    with urllib.request.urlopen(
        request
    ) as response:

        with open(
            destination,
            "wb",
        ) as output_file:

            shutil.copyfileobj(
                response,
                output_file,
            )


def extract_zip(
    zip_path: Path,
    destination: Path,
) -> None:

    shapefiles = list(
        destination.rglob(
            "*.shp"
        )
    ) if destination.exists() else []


    if shapefiles:

        print(
            f"  Már ki van csomagolva: "
            f"{destination.name}"
        )

        return


    destination.mkdir(
        parents=True,
        exist_ok=True,
    )


    print(
        f"  Kicsomagolás: "
        f"{destination.name}"
    )


    with zipfile.ZipFile(
        zip_path,
        "r",
    ) as archive:

        archive.extractall(
            destination
        )


def prepare_gisco_data() -> None:

    RAW_GIS_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    print(
        "Eurostat GISCO országadatok előkészítése..."
    )

    download_file(
        COUNTRY_URL,
        COUNTRY_ZIP,
    )

    extract_zip(
        COUNTRY_ZIP,
        COUNTRY_DIR,
    )


    print(
        "Eurostat GISCO NUTS 2 adatok előkészítése..."
    )

    download_file(
        NUTS2_URL,
        NUTS2_ZIP,
    )

    extract_zip(
        NUTS2_ZIP,
        NUTS2_DIR,
    )


    print(
        "Eurostat GISCO NUTS 3 adatok előkészítése..."
    )

    download_file(
        NUTS3_URL,
        NUTS3_ZIP,
    )

    extract_zip(
        NUTS3_ZIP,
        NUTS3_DIR,
    )


# ------------------------------------------------------------
# 7. SHAPEFILE KERESÉSE
# ------------------------------------------------------------

def find_shapefile(
    directory: Path,
) -> Path:

    shapefiles = list(
        directory.rglob(
            "*.shp"
        )
    )


    if len(shapefiles) == 0:

        raise FileNotFoundError(
            f"Nem található shapefile: "
            f"{directory}"
        )


    if len(shapefiles) > 1:

        print(
            f"  Figyelem: több shapefile található "
            f"a könyvtárban, az elsőt használjuk: "
            f"{shapefiles[0]}"
        )


    return shapefiles[0]


# ------------------------------------------------------------
# 8. ERA5 RÁCSPONTOK
# ------------------------------------------------------------

def create_grid_points() -> gpd.GeoDataFrame:

    latitudes = np.arange(
        MIN_LAT,
        MAX_LAT + GRID_STEP / 2.0,
        GRID_STEP,
    )


    longitudes = np.arange(
        MIN_LON,
        MAX_LON + GRID_STEP / 2.0,
        GRID_STEP,
    )


    rows = []

    grid_id = 1


    for latitude in latitudes:

        for longitude in longitudes:

            rows.append(
                {
                    "grid_id": grid_id,

                    "latitude": round(
                        float(latitude),
                        2,
                    ),

                    "longitude": round(
                        float(longitude),
                        2,
                    ),

                    "geometry": Point(
                        float(longitude),
                        float(latitude),
                    ),
                }
            )

            grid_id += 1


    result = gpd.GeoDataFrame(
        rows,
        geometry="geometry",
        crs=WGS84_CRS,
    )


    if len(result) != EXPECTED_GRID_POINTS:

        raise ValueError(
            "Hibás ERA5-rácspontszám. "
            f"Várt: {EXPECTED_GRID_POINTS}; "
            f"kapott: {len(result)}"
        )


    return result


# ------------------------------------------------------------
# 9. ERA5 RÁCSCELLÁK
# ------------------------------------------------------------

def create_grid_cells(
    points: gpd.GeoDataFrame,
) -> gpd.GeoDataFrame:

    rows = []


    for row in points.itertuples():

        rows.append(
            {
                "grid_id": row.grid_id,

                "latitude": row.latitude,

                "longitude": row.longitude,

                "geometry": box(
                    row.longitude
                    -
                    HALF_GRID_STEP,

                    row.latitude
                    -
                    HALF_GRID_STEP,

                    row.longitude
                    +
                    HALF_GRID_STEP,

                    row.latitude
                    +
                    HALF_GRID_STEP,
                ),
            }
        )


    return gpd.GeoDataFrame(
        rows,
        geometry="geometry",
        crs=WGS84_CRS,
    )


# ------------------------------------------------------------
# 10. TELJES ERA5 LEFEDETTSÉG
# ------------------------------------------------------------

def create_coverage_geometry(
    cells: gpd.GeoDataFrame,
) -> gpd.GeoDataFrame:

    geometry = (
        cells
        .geometry
        .union_all()
    )


    return gpd.GeoDataFrame(
        {
            "coverage_name": [
                "ERA5 vizsgálati terület"
            ],
        },
        geometry=[
            geometry
        ],
        crs=WGS84_CRS,
    )


# ------------------------------------------------------------
# 11. GISCO ORSZÁGOK BETÖLTÉSE
# ------------------------------------------------------------

def load_countries() -> gpd.GeoDataFrame:

    path = find_shapefile(
        COUNTRY_DIR
    )


    print(
        f"Országhatárok: "
        f"{path}"
    )


    dataframe = gpd.read_file(
        path
    )


    dataframe = (
        dataframe
        .to_crs(
            WGS84_CRS
        )
    )


    dataframe = repair_dataframe_text(
        dataframe
    )


    code_column = find_column(
        dataframe,
        [
            "CNTR_ID",
            "CNTR_CODE",
            "ISO2_CODE",
        ],
    )


    name_column = find_column(
        dataframe,
        [
            "NAME_ENGL",
            "NAME_LATN",
            "CNTR_NAME",
            "NAME",
        ],
    )


    dataframe = (
        dataframe[
            [
                code_column,
                name_column,
                "geometry",
            ]
        ]
        .rename(
            columns={
                code_column: "country_code",
                name_column: "country_name",
            }
        )
    )


    return gpd.GeoDataFrame(
        dataframe,
        geometry="geometry",
        crs=WGS84_CRS,
    )


# ------------------------------------------------------------
# 12. GISCO NUTS BETÖLTÉSE
# ------------------------------------------------------------

def load_nuts(
    directory: Path,
    level: int,
) -> gpd.GeoDataFrame:

    path = find_shapefile(
        directory
    )


    print(
        f"NUTS {level} határok: "
        f"{path}"
    )


    dataframe = gpd.read_file(
        path
    )


    dataframe = (
        dataframe
        .to_crs(
            WGS84_CRS
        )
    )


    dataframe = repair_dataframe_text(
        dataframe
    )


    nuts_code_column = find_column(
        dataframe,
        [
            "NUTS_ID",
            "NUTS_CODE",
        ],
    )


    country_code_column = find_column(
        dataframe,
        [
            "CNTR_CODE",
            "CNTR_ID",
        ],
    )


    name_column = find_column(
        dataframe,
        [
            "NAME_LATN",
            "NUTS_NAME",
            "NAME",
        ],
    )


    result = (
        dataframe[
            [
                nuts_code_column,
                country_code_column,
                name_column,
                "geometry",
            ]
        ]
        .rename(
            columns={
                nuts_code_column: "nuts_code",
                country_code_column: "country_code",
                name_column: "nuts_name",
            }
        )
    )


    result[
        "nuts_level"
    ] = level


    return gpd.GeoDataFrame(
        result,
        geometry="geometry",
        crs=WGS84_CRS,
    )


# ------------------------------------------------------------
# 13. CSAK A VIZSGÁLATI TERÜLET KÖRNYÉKE
# ------------------------------------------------------------

def filter_to_study_area(
    polygons: gpd.GeoDataFrame,
) -> gpd.GeoDataFrame:

    study_bbox = box(
        MIN_LON
        -
        HALF_GRID_STEP
        -
        0.5,

        MIN_LAT
        -
        HALF_GRID_STEP
        -
        0.5,

        MAX_LON
        +
        HALF_GRID_STEP
        +
        0.5,

        MAX_LAT
        +
        HALF_GRID_STEP
        +
        0.5,
    )


    result = polygons[
        polygons
        .geometry
        .intersects(
            study_bbox
        )
    ].copy()


    return (
        result
        .reset_index(
            drop=True
        )
    )


# ------------------------------------------------------------
# 14. DOMINÁNS RÁCSCELLA-BESOROLÁS
# ------------------------------------------------------------

def calculate_dominant_cell_assignment(
    cells: gpd.GeoDataFrame,
    polygons: gpd.GeoDataFrame,
    code_column: str,
    name_column: str,
) -> pd.DataFrame:

    cells_projected = (
        cells
        .to_crs(
            AREA_CRS
        )
    )


    polygons_projected = (
        polygons
        .to_crs(
            AREA_CRS
        )
    )


    intersections = gpd.overlay(
        cells_projected,
        polygons_projected[
            [
                code_column,
                name_column,
                "geometry",
            ]
        ],
        how="intersection",
        keep_geom_type=False,
    )


    intersections[
        "intersection_area_km2"
    ] = (
        intersections
        .geometry
        .area
        /
        1_000_000.0
    )


    intersections = intersections[
        intersections[
            "intersection_area_km2"
        ]
        >
        MIN_INTERSECTION_AREA_KM2
    ]


    intersections = (
        intersections
        .sort_values(
            [
                "grid_id",
                "intersection_area_km2",
            ],
            ascending=[
                True,
                False,
            ],
        )
    )


    dominant = (
        intersections
        .drop_duplicates(
            subset=[
                "grid_id",
            ],
            keep="first",
        )
        [
            [
                "grid_id",
                code_column,
                name_column,
                "intersection_area_km2",
            ]
        ]
        .reset_index(
            drop=True
        )
    )


    return dominant


# ------------------------------------------------------------
# 15. RÁCSPONTOK BESOROLÁSA
# ------------------------------------------------------------

def assign_points_to_units(
    points: gpd.GeoDataFrame,
    cells: gpd.GeoDataFrame,
    polygons: gpd.GeoDataFrame,
    code_column: str,
    name_column: str,
    prefix: str,
) -> pd.DataFrame:

    joined = gpd.sjoin(
        points,
        polygons[
            [
                code_column,
                name_column,
                "geometry",
            ]
        ],
        how="left",
        predicate="within",
    )


    joined = (
        joined
        .drop(
            columns=[
                "index_right",
            ],
            errors="ignore",
        )
    )


    dominant = (
        calculate_dominant_cell_assignment(
            cells,
            polygons,
            code_column,
            name_column,
        )
    )


    rows = []


    for point in points.itertuples():

        matches = joined[
            joined[
                "grid_id"
            ]
            ==
            point.grid_id
        ]


        valid_matches = matches[
            matches[
                code_column
            ]
            .notna()
        ]


        unique_codes = (
            valid_matches[
                code_column
            ]
            .drop_duplicates()
        )


        if len(unique_codes) == 1:

            selected = (
                valid_matches
                .iloc[0]
            )


            rows.append(
                {
                    "grid_id": point.grid_id,

                    f"{prefix}_code": (
                        selected[
                            code_column
                        ]
                    ),

                    f"{prefix}_name": (
                        selected[
                            name_column
                        ]
                    ),

                    f"{prefix}_assignment_method": (
                        "rácspontközéppont"
                    ),
                }
            )


            continue


        fallback = dominant[
            dominant[
                "grid_id"
            ]
            ==
            point.grid_id
        ]


        if len(fallback) == 0:

            rows.append(
                {
                    "grid_id": point.grid_id,

                    f"{prefix}_code": None,

                    f"{prefix}_name": None,

                    f"{prefix}_assignment_method": (
                        "nem besorolható"
                    ),
                }
            )


            continue


        selected = (
            fallback
            .iloc[0]
        )


        rows.append(
            {
                "grid_id": point.grid_id,

                f"{prefix}_code": (
                    selected[
                        code_column
                    ]
                ),

                f"{prefix}_name": (
                    selected[
                        name_column
                    ]
                ),

                f"{prefix}_assignment_method": (
                    "domináns rácscella"
                ),
            }
        )


    return pd.DataFrame(
        rows
    )


# ------------------------------------------------------------
# 16. LEFEDETTSÉGI METSZÉSEK
# ------------------------------------------------------------

def calculate_coverage_summary(
    coverage: gpd.GeoDataFrame,
    cells: gpd.GeoDataFrame,
    polygons: gpd.GeoDataFrame,
    code_column: str,
    name_column: str,
    point_assignment: pd.DataFrame,
    assignment_code_column: str,
) -> tuple[
    pd.DataFrame,
    gpd.GeoDataFrame,
]:

    coverage_projected = (
        coverage
        .to_crs(
            AREA_CRS
        )
    )


    cells_projected = (
        cells
        .to_crs(
            AREA_CRS
        )
    )


    polygons_projected = (
        polygons
        .to_crs(
            AREA_CRS
        )
    )


    intersections = gpd.overlay(
        polygons_projected[
            [
                code_column,
                name_column,
                "geometry",
            ]
        ],
        coverage_projected,
        how="intersection",
        keep_geom_type=False,
    )


    intersections[
        "coverage_area_km2"
    ] = (
        intersections
        .geometry
        .area
        /
        1_000_000.0
    )


    intersections = intersections[
        intersections[
            "coverage_area_km2"
        ]
        >
        MIN_INTERSECTION_AREA_KM2
    ]


    total_coverage_area_km2 = float(
        coverage_projected
        .geometry
        .area
        .sum()
        /
        1_000_000.0
    )


    intersections[
        "coverage_share_percent"
    ] = (
        intersections[
            "coverage_area_km2"
        ]
        /
        total_coverage_area_km2
        *
        100.0
    )


    # --------------------------------------------------------
    # HÁNY RÁCSPONT KÖZÉPPONTJA TARTOZIK AZ EGYSÉGHEZ?
    # --------------------------------------------------------

    point_counts = (
        point_assignment
        .groupby(
            assignment_code_column,
            as_index=False,
            dropna=False,
        )
        .agg(
            grid_point_centers=(
                "grid_id",
                "nunique",
            )
        )
        .rename(
            columns={
                assignment_code_column: code_column,
            }
        )
    )


    # --------------------------------------------------------
    # HÁNY ERA5-CELLA METSZI?
    # --------------------------------------------------------

    cell_intersections = gpd.overlay(
        cells_projected,
        polygons_projected[
            [
                code_column,
                name_column,
                "geometry",
            ]
        ],
        how="intersection",
        keep_geom_type=False,
    )


    cell_intersections[
        "intersection_area_km2"
    ] = (
        cell_intersections
        .geometry
        .area
        /
        1_000_000.0
    )


    cell_intersections = cell_intersections[
        cell_intersections[
            "intersection_area_km2"
        ]
        >
        MIN_INTERSECTION_AREA_KM2
    ]


    cell_counts = (
        cell_intersections
        .groupby(
            code_column,
            as_index=False,
        )
        .agg(
            grid_cells_intersecting=(
                "grid_id",
                "nunique",
            )
        )
    )


    # --------------------------------------------------------
    # ÖSSZEFOGLALÓ
    # --------------------------------------------------------

    summary = (
        intersections[
            [
                code_column,
                name_column,
                "coverage_area_km2",
                "coverage_share_percent",
            ]
        ]
        .merge(
            point_counts,
            on=code_column,
            how="left",
        )
        .merge(
            cell_counts,
            on=code_column,
            how="left",
        )
    )


    summary[
        "grid_point_centers"
    ] = (
        summary[
            "grid_point_centers"
        ]
        .fillna(0)
        .astype(int)
    )


    summary[
        "grid_cells_intersecting"
    ] = (
        summary[
            "grid_cells_intersecting"
        ]
        .fillna(0)
        .astype(int)
    )


    summary[
        "coverage_area_km2"
    ] = (
        summary[
            "coverage_area_km2"
        ]
        .round(2)
    )


    summary[
        "coverage_share_percent"
    ] = (
        summary[
            "coverage_share_percent"
        ]
        .round(2)
    )


    summary = (
        summary
        .sort_values(
            "coverage_area_km2",
            ascending=False,
        )
        .reset_index(
            drop=True
        )
    )


    intersections = (
        intersections
        .to_crs(
            WGS84_CRS
        )
    )


    return (
        summary,
        intersections,
    )


# ------------------------------------------------------------
# 17. BESOROLÁS VALIDÁLÁSA
# ------------------------------------------------------------

def validate_assignment(
    dataframe: pd.DataFrame,
    column: str,
    label: str,
) -> None:

    missing = dataframe[
        dataframe[
            column
        ]
        .isna()
    ]


    if len(missing) > 0:

        missing_ids = (
            missing[
                "grid_id"
            ]
            .tolist()
        )


        raise ValueError(
            f"{label}: nem sikerült minden "
            "rácspontot besorolni. "
            f"Hiányzó grid_id-k: {missing_ids}"
        )


    if len(dataframe) != EXPECTED_GRID_POINTS:

        raise ValueError(
            f"{label}: hibás rácspontszám. "
            f"Várt: {EXPECTED_GRID_POINTS}; "
            f"kapott: {len(dataframe)}"
        )


# ------------------------------------------------------------
# 18. FŐPROGRAM
# ------------------------------------------------------------

def main() -> None:

    print()

    print(
        "============================================"
    )

    print(
        "ERA5 NEMZETKÖZI TERÜLETI LEFEDETTSÉG"
    )

    print(
        "============================================"
    )


    print(
        f"Rácspontok száma: "
        f"{EXPECTED_GRID_POINTS}"
    )


    print(
        f"ERA5-rácsfelbontás: "
        f"{GRID_STEP:.2f}°"
    )


    print(
        "Rácspontközéppontok:"
    )


    print(
        f"  szélesség: "
        f"{MIN_LAT:.2f}° – {MAX_LAT:.2f}°"
    )


    print(
        f"  hosszúság: "
        f"{MIN_LON:.2f}° – {MAX_LON:.2f}°"
    )


    print(
        "Teljes rácscella-lefedettség:"
    )


    print(
        f"  szélesség: "
        f"{MIN_LAT - HALF_GRID_STEP:.3f}° – "
        f"{MAX_LAT + HALF_GRID_STEP:.3f}°"
    )


    print(
        f"  hosszúság: "
        f"{MIN_LON - HALF_GRID_STEP:.3f}° – "
        f"{MAX_LON + HALF_GRID_STEP:.3f}°"
    )


    print(
        "============================================"
    )

    print()


    # --------------------------------------------------------
    # GISCO ADATOK
    # --------------------------------------------------------

    prepare_gisco_data()


    print()

    print(
        "GISCO térinformatikai rétegek beolvasása..."
    )


    countries = (
        filter_to_study_area(
            load_countries()
        )
    )


    nuts2 = (
        filter_to_study_area(
            load_nuts(
                NUTS2_DIR,
                2,
            )
        )
    )


    nuts3 = (
        filter_to_study_area(
            load_nuts(
                NUTS3_DIR,
                3,
            )
        )
    )


    # --------------------------------------------------------
    # ERA5 GEOMETRIÁK
    # --------------------------------------------------------

    print()

    print(
        "ERA5-rácspontok létrehozása..."
    )


    points = create_grid_points()


    print(
        "ERA5-rácscellák létrehozása..."
    )


    cells = create_grid_cells(
        points
    )


    coverage = create_coverage_geometry(
        cells
    )


    # --------------------------------------------------------
    # ORSZÁG BESOROLÁS
    # --------------------------------------------------------

    print(
        "Rácspontok ország szerinti besorolása..."
    )


    country_assignment = (
        assign_points_to_units(
            points,
            cells,
            countries,
            "country_code",
            "country_name",
            "country",
        )
    )


    validate_assignment(
        country_assignment,
        "country_code",
        "Országbesorolás",
    )


    # --------------------------------------------------------
    # NUTS 2 BESOROLÁS
    # --------------------------------------------------------

    print(
        "Rácspontok NUTS 2 szerinti besorolása..."
    )


    nuts2_assignment = (
        assign_points_to_units(
            points,
            cells,
            nuts2,
            "nuts_code",
            "nuts_name",
            "nuts2",
        )
    )


    validate_assignment(
        nuts2_assignment,
        "nuts2_code",
        "NUTS 2 besorolás",
    )


    # --------------------------------------------------------
    # NUTS 3 BESOROLÁS
    # --------------------------------------------------------

    print(
        "Rácspontok NUTS 3 szerinti besorolása..."
    )


    nuts3_assignment = (
        assign_points_to_units(
            points,
            cells,
            nuts3,
            "nuts_code",
            "nuts_name",
            "nuts3",
        )
    )


    validate_assignment(
        nuts3_assignment,
        "nuts3_code",
        "NUTS 3 besorolás",
    )


    # --------------------------------------------------------
    # TELJES RÁCSPONT-TÁBLA
    # --------------------------------------------------------

    point_assignment = (
        points[
            [
                "grid_id",
                "latitude",
                "longitude",
            ]
        ]
        .merge(
            country_assignment,
            on="grid_id",
            how="left",
        )
        .merge(
            nuts2_assignment,
            on="grid_id",
            how="left",
        )
        .merge(
            nuts3_assignment,
            on="grid_id",
            how="left",
        )
        .sort_values(
            "grid_id"
        )
        .reset_index(
            drop=True
        )
    )


    # --------------------------------------------------------
    # LEFEDETTSÉGI ÖSSZEFOGLALÓK
    # --------------------------------------------------------

    print(
        "Országok területi metszetének számítása..."
    )


    (
        country_summary,
        country_intersections,
    ) = calculate_coverage_summary(
        coverage,
        cells,
        countries,
        "country_code",
        "country_name",
        country_assignment,
        "country_code",
    )


    print(
        "NUTS 2 térségek területi metszetének számítása..."
    )


    (
        nuts2_summary,
        nuts2_intersections,
    ) = calculate_coverage_summary(
        coverage,
        cells,
        nuts2,
        "nuts_code",
        "nuts_name",
        nuts2_assignment,
        "nuts2_code",
    )


    print(
        "NUTS 3 térségek területi metszetének számítása..."
    )


    (
        nuts3_summary,
        nuts3_intersections,
    ) = calculate_coverage_summary(
        coverage,
        cells,
        nuts3,
        "nuts_code",
        "nuts_name",
        nuts3_assignment,
        "nuts3_code",
    )


    # --------------------------------------------------------
    # OUTPUT KÖNYVTÁR
    # --------------------------------------------------------

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    point_output = (
        OUTPUT_DIR
        /
        "era5_gridpoint_international_assignment.csv"
    )


    country_output = (
        OUTPUT_DIR
        /
        "era5_country_coverage.csv"
    )


    nuts2_output = (
        OUTPUT_DIR
        /
        "era5_nuts2_coverage.csv"
    )


    nuts3_output = (
        OUTPUT_DIR
        /
        "era5_nuts3_coverage.csv"
    )


    grid_cells_output = (
        OUTPUT_DIR
        /
        "era5_grid_cells.geojson"
    )


    coverage_output = (
        OUTPUT_DIR
        /
        "era5_grid_coverage_international.geojson"
    )


    country_geojson = (
        OUTPUT_DIR
        /
        "era5_country_intersections.geojson"
    )


    nuts2_geojson = (
        OUTPUT_DIR
        /
        "era5_nuts2_intersections.geojson"
    )


    nuts3_geojson = (
        OUTPUT_DIR
        /
        "era5_nuts3_intersections.geojson"
    )


    # --------------------------------------------------------
    # MENTÉS
    # --------------------------------------------------------

    point_assignment.to_csv(
        point_output,
        index=False,
    )


    country_summary.to_csv(
        country_output,
        index=False,
    )


    nuts2_summary.to_csv(
        nuts2_output,
        index=False,
    )


    nuts3_summary.to_csv(
        nuts3_output,
        index=False,
    )


    cells.to_file(
        grid_cells_output,
        driver="GeoJSON",
    )


    coverage.to_file(
        coverage_output,
        driver="GeoJSON",
    )


    country_intersections.to_file(
        country_geojson,
        driver="GeoJSON",
    )


    nuts2_intersections.to_file(
        nuts2_geojson,
        driver="GeoJSON",
    )


    nuts3_intersections.to_file(
        nuts3_geojson,
        driver="GeoJSON",
    )


    # --------------------------------------------------------
    # EREDMÉNYEK
    # --------------------------------------------------------

    print()

    print(
        "============================================"
    )

    print(
        "NEMZETKÖZI LEFEDETTSÉG ELKÉSZÜLT ✅"
    )

    print(
        "============================================"
    )


    print()

    print(
        "ÉRINTETT ORSZÁGOK:"
    )


    for row in country_summary.itertuples():

        print(
            f"  - {row.country_name}: "
            f"{row.coverage_area_km2:,.2f} km² "
            f"({row.coverage_share_percent:.2f}%), "
            f"{row.grid_point_centers} rácspontközéppont, "
            f"{row.grid_cells_intersecting} érintett ERA5-cella"
        )


    print()

    print(
        "ÉRINTETT NUTS 2 TÉRSÉGEK:"
    )


    for row in nuts2_summary.itertuples():

        print(
            f"  - {row.nuts_name} "
            f"[{row.nuts_code}]: "
            f"{row.coverage_area_km2:,.2f} km² "
            f"({row.coverage_share_percent:.2f}%), "
            f"{row.grid_point_centers} rácspontközéppont, "
            f"{row.grid_cells_intersecting} érintett ERA5-cella"
        )


    print()

    print(
        "ÉRINTETT NUTS 3 TÉRSÉGEK:"
    )


    for row in nuts3_summary.itertuples():

        print(
            f"  - {row.nuts_name} "
            f"[{row.nuts_code}]: "
            f"{row.coverage_area_km2:,.2f} km² "
            f"({row.coverage_share_percent:.2f}%), "
            f"{row.grid_point_centers} rácspontközéppont, "
            f"{row.grid_cells_intersecting} érintett ERA5-cella"
        )


    # --------------------------------------------------------
    # BESOROLÁSI ELLENŐRZÉS
    # --------------------------------------------------------

    country_assigned = int(
        point_assignment[
            "country_code"
        ]
        .notna()
        .sum()
    )


    nuts2_assigned = int(
        point_assignment[
            "nuts2_code"
        ]
        .notna()
        .sum()
    )


    nuts3_assigned = int(
        point_assignment[
            "nuts3_code"
        ]
        .notna()
        .sum()
    )


    print()

    print(
        "RÁCSPONT-BESOROLÁS:"
    )


    print(
        f"  Ország: "
        f"{country_assigned}/{EXPECTED_GRID_POINTS}"
    )


    print(
        f"  NUTS 2: "
        f"{nuts2_assigned}/{EXPECTED_GRID_POINTS}"
    )


    print(
        f"  NUTS 3: "
        f"{nuts3_assigned}/{EXPECTED_GRID_POINTS}"
    )


    print()

    print(
        "Kimenetek:"
    )


    for output_path in [
        point_output,
        country_output,
        nuts2_output,
        nuts3_output,
        grid_cells_output,
        coverage_output,
        country_geojson,
        nuts2_geojson,
        nuts3_geojson,
    ]:

        print(
            f"  {output_path}"
        )


    print(
        "============================================"
    )


if __name__ == "__main__":
    main()