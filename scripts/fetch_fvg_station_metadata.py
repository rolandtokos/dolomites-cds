"""
Build the ARPA FVG / OSMER station metadata table used by the thesis.

The script combines two official OSMER metadata sources:

1. Historical station registry:
   https://dev.meteo.fvg.it/xml/anagrafica/anagrafe-OSMER.xlsx

   This workbook contains:
   - station name,
   - elevation,
   - Gauss-Boaga coordinates,
   - measurement start/end dates,
   - precipitation sensor information,
   - temperature/humidity sensor information.

2. Current developer station feed:
   https://dev.meteo.fvg.it/

   The developer page contains links to one XML document per currently
   published station. Each XML document provides:
   - current station code,
   - current station name,
   - station altitude,
   - currently available observed variables.

The historical registry coordinates are expressed in Gauss-Boaga
"fuso EST". They are transformed from EPSG:3004 to WGS84 EPSG:4326.

The resulting table is filtered to the Dolomites thesis study envelope
and every station is assigned to its nearest 0.25° ERA5 grid point.

Output:
    data/processed/stations/fvg/fvg_station_metadata_candidates.csv

Important scientific note
-------------------------
This script does NOT select the final validation stations.

It only creates the candidate metadata table.

Final station selection will later depend primarily on:
- 2010-2025 daily temperature coverage,
- 2010-2025 daily precipitation coverage,
- elevation representation,
- geographic representation,
- ERA5-grid distance.
"""

from __future__ import annotations

# ============================================================================
# 1. IMPORTS
# ============================================================================

import math
import re
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urljoin

import pandas as pd
import requests
from openpyxl import load_workbook
from pyproj import Transformer


# ============================================================================
# 2. PROJECT PATHS
# ============================================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

INPUT_XLSX = (
    PROJECT_ROOT
    / "data"
    / "raw"
    / "stations"
    / "fvg"
    / "anagrafe-OSMER.xlsx"
)

OUTPUT_DIR = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "stations"
    / "fvg"
)

OUTPUT_CSV = OUTPUT_DIR / "fvg_station_metadata_candidates.csv"


# ============================================================================
# 3. OFFICIAL OSMER SOURCES
# ============================================================================

DEVELOPER_PAGE_URL = "https://dev.meteo.fvg.it/"

STATION_XML_BASE_URL = "https://dev.meteo.fvg.it/xml/stazioni/"


# ============================================================================
# 4. STUDY DOMAIN
# ============================================================================
#
# These are the exterior limits already used by the thesis GIS/station
# selection workflow.
#
# The actual ERA5 grid centres start at:
#   latitude  = 45.75
#   longitude = 10.75
#
# and use a 0.25° spacing.
#
# The half-grid-cell exterior envelope is therefore slightly larger.

STUDY_LAT_MIN = 45.625
STUDY_LAT_MAX = 46.875

STUDY_LON_MIN = 10.625
STUDY_LON_MAX = 13.125


# ============================================================================
# 5. ERA5 GRID DEFINITION
# ============================================================================

ERA5_LATITUDES = [
    round(45.75 + 0.25 * i, 2)
    for i in range(5)
]

ERA5_LONGITUDES = [
    round(10.75 + 0.25 * i, 2)
    for i in range(10)
]

ERA5_GRID = [
    (lat, lon)
    for lat in ERA5_LATITUDES
    for lon in ERA5_LONGITUDES
]


# ============================================================================
# 6. COORDINATE TRANSFORMER
# ============================================================================
#
# OSMER identifies the historical registry coordinates as
# Gauss-Boaga "fuso EST".
#
# EPSG:3004:
#     Monte Mario / Italy zone 2
#
# EPSG:4326:
#     WGS84 latitude / longitude

GAUSS_BOAGA_TO_WGS84 = Transformer.from_crs(
    "EPSG:3004",
    "EPSG:4326",
    always_xy=True,
)


# ============================================================================
# 7. GENERAL HELPERS
# ============================================================================


def normalize_station_name(value: str | None) -> str:
    """
    Normalize station names so historical and current metadata can be matched.

    The operation deliberately remains conservative:

    - lowercase,
    - remove accents,
    - replace punctuation with spaces,
    - collapse repeated whitespace.

    No geographic assumptions are introduced here.
    """

    if value is None:
        return ""

    text = str(value).strip().lower()

    # Convert accented characters to their ASCII base form.
    text = unicodedata.normalize("NFKD", text)
    text = "".join(
        char
        for char in text
        if not unicodedata.combining(char)
    )

    # Replace punctuation with spaces.
    text = re.sub(r"[^a-z0-9]+", " ", text)

    # Collapse multiple spaces.
    text = re.sub(r"\s+", " ", text).strip()

    return text


def is_nonempty(value) -> bool:
    """
    Return True when an XLSX sensor field contains meaningful information.
    """

    if value is None:
        return False

    text = str(value).strip()

    return bool(text)


def haversine_km(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
) -> float:
    """
    Calculate great-circle distance between two WGS84 coordinates.

    Returns
    -------
    float
        Distance in kilometres.
    """

    earth_radius_km = 6371.0088

    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)

    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(delta_phi / 2.0) ** 2
        + math.cos(phi1)
        * math.cos(phi2)
        * math.sin(delta_lambda / 2.0) ** 2
    )

    c = 2.0 * math.atan2(
        math.sqrt(a),
        math.sqrt(1.0 - a),
    )

    return earth_radius_km * c


def classify_elevation(elevation_m: float | None) -> str | None:
    """
    Assign the same elevation bands used by the station-selection workflow.

    low:
        < 750 m

    mid:
        750-1499 m

    high:
        >= 1500 m
    """

    if elevation_m is None or pd.isna(elevation_m):
        return None

    if elevation_m < 750:
        return "low"

    if elevation_m < 1500:
        return "mid"

    return "high"


def nearest_era5_grid(
    station_lat: float,
    station_lon: float,
) -> dict:
    """
    Find the nearest ERA5 grid centre to a station.
    """

    best_lat = None
    best_lon = None
    best_distance = float("inf")

    for grid_lat, grid_lon in ERA5_GRID:

        distance = haversine_km(
            station_lat,
            station_lon,
            grid_lat,
            grid_lon,
        )

        if distance < best_distance:
            best_distance = distance
            best_lat = grid_lat
            best_lon = grid_lon

    return {
        "nearest_era5_lat": best_lat,
        "nearest_era5_lon": best_lon,
        "nearest_era5_grid_id": (
            f"{best_lat:.2f}_{best_lon:.2f}"
        ),
        "nearest_era5_distance_km": best_distance,
    }


# ============================================================================
# 8. READ HISTORICAL OSMER REGISTRY
# ============================================================================


def read_historical_registry() -> pd.DataFrame:
    """
    Read the official OSMER XLSX station registry.

    The first worksheet contains the historical station metadata.

    Coordinate transformation:
        Gauss-Boaga fuso EST / EPSG:3004
        ->
        WGS84 / EPSG:4326
    """

    if not INPUT_XLSX.exists():
        raise FileNotFoundError(
            f"OSMER metadata workbook not found:\n{INPUT_XLSX}"
        )

    workbook = load_workbook(
        INPUT_XLSX,
        read_only=True,
        data_only=True,
    )

    sheet = workbook[workbook.sheetnames[0]]

    rows = list(sheet.iter_rows(values_only=True))

    if not rows:
        raise RuntimeError(
            "The OSMER station workbook is empty."
        )

    header = rows[0]
    data_rows = rows[1:]

    raw_df = pd.DataFrame(
        data_rows,
        columns=header,
    )

    records = []

    for _, row in raw_df.iterrows():

        station_name = row.get("nome / località")

        if station_name is None:
            continue

        station_name = str(station_name).strip()

        elevation_m = row.get("quota m s.l.m.m.")

        gauss_east = row.get("coord. E (GAUSS)")
        gauss_north = row.get("coord. N (GAUSS)")

        latitude = None
        longitude = None

        # ------------------------------------------------------------------
        # Transform Gauss-Boaga coordinates to WGS84.
        # ------------------------------------------------------------------

        if gauss_east is not None and gauss_north is not None:

            try:
                gauss_east = float(gauss_east)
                gauss_north = float(gauss_north)

                longitude, latitude = GAUSS_BOAGA_TO_WGS84.transform(
                    gauss_east,
                    gauss_north,
                )

            except (TypeError, ValueError):
                latitude = None
                longitude = None

        precip_sensor = row.get(
            "presenza e rappresentatività del pluviometro (1)"
        )

        temperature_sensor = row.get(
            "presenza e rappresentatività del termometro / igrometro (sito)(2)"
        )

        record = {
            "station_name_registry": station_name,
            "station_name_normalized": normalize_station_name(
                station_name
            ),
            "elevation_m_registry": elevation_m,
            "site_position": row.get("giacitura"),
            "technology": row.get("tecnologia"),
            "gauss_boaga_east": gauss_east,
            "gauss_boaga_north": gauss_north,
            "latitude": latitude,
            "longitude": longitude,
            "measurement_start": row.get(
                "data inizio misure"
            ),
            "measurement_end": row.get(
                "data fine misure"
            ),
            "wmo_site_conformity": row.get(
                "conformità WMO del sito"
            ),
            "precip_sensor_registry": precip_sensor,
            "temperature_sensor_registry": temperature_sensor,
            "has_precip_sensor_registry": is_nonempty(
                precip_sensor
            ),
            "has_temperature_sensor_registry": is_nonempty(
                temperature_sensor
            ),
        }

        records.append(record)

    df = pd.DataFrame(records)

    return df


# ============================================================================
# 9. DISCOVER CURRENT OSMER STATION CODES
# ============================================================================


def discover_current_station_codes() -> list[str]:
    """
    Discover current station XML codes from the official developer page.

    The page contains links such as:

        xml/stazioni/C338.xml
        xml/stazioni/FSP.xml
        xml/stazioni/ZON.xml
        xml/stazioni/G010.xml

    Only unique station codes are returned.
    """

    response = requests.get(
        DEVELOPER_PAGE_URL,
        timeout=30,
    )

    response.raise_for_status()

    html = response.text

    codes = re.findall(
        r"xml/stazioni/([A-Za-z0-9_-]+)\.xml",
        html,
        flags=re.IGNORECASE,
    )

    # Preserve order while removing duplicates.
    unique_codes = list(dict.fromkeys(codes))

    if not unique_codes:
        raise RuntimeError(
            "No station XML codes were discovered on "
            "the OSMER developer page."
        )

    return unique_codes


# ============================================================================
# 10. READ CURRENT XML METADATA
# ============================================================================


def fetch_current_station_xml(
    station_code: str,
) -> dict | None:
    """
    Fetch one current OSMER station XML document.

    Only metadata needed for station matching is extracted.

    The current XML feed is NOT used as historical validation data.
    """

    xml_url = urljoin(
        STATION_XML_BASE_URL,
        f"{station_code}.xml",
    )

    try:

        response = requests.get(
            xml_url,
            timeout=20,
        )

        response.raise_for_status()

        root = ET.fromstring(response.content)

    except (
        requests.RequestException,
        ET.ParseError,
    ) as exc:

        print(
            f"WARNING: could not read {station_code}: {exc}"
        )

        return None

    meteo_data = root.find(".//meteo_data")

    if meteo_data is None:
        return None

    station_name = meteo_data.findtext(
        "station_name"
    )

    altitude_text = meteo_data.findtext(
        "station_altitude"
    )

    altitude = None

    if altitude_text:

        try:
            altitude = float(altitude_text)

        except ValueError:
            altitude = None

    # ----------------------------------------------------------------------
    # Detect whether the current XML exposes temperature and precipitation.
    #
    # This is only a current-network diagnostic. Historical coverage will
    # later be measured separately from the historical archive.
    # ----------------------------------------------------------------------

    has_current_precip = (
        meteo_data.find("rr") is not None
    )

    has_current_temperature = (
        meteo_data.find("t180") is not None
    )

    return {
        "station_code": station_code,
        "station_name_current": station_name,
        "station_name_normalized": normalize_station_name(
            station_name
        ),
        "elevation_m_current": altitude,
        "has_precip_current": has_current_precip,
        "has_temperature_current": has_current_temperature,
        "current_xml_url": xml_url,
    }


def build_current_station_table() -> pd.DataFrame:
    """
    Build a table of all currently published OSMER station XML feeds.
    """

    codes = discover_current_station_codes()

    print(
        f"Discovered current OSMER station XML codes: "
        f"{len(codes)}"
    )

    records = []

    for index, code in enumerate(codes, start=1):

        station = fetch_current_station_xml(code)

        if station is not None:
            records.append(station)

        if index % 25 == 0:
            print(
                f"  processed {index}/{len(codes)} XML feeds"
            )

    current_df = pd.DataFrame(records)

    print(
        f"Successfully parsed current XML stations: "
        f"{len(current_df)}"
    )

    return current_df


# ============================================================================
# 11. COMBINE HISTORICAL AND CURRENT METADATA
# ============================================================================


def combine_station_metadata(
    registry_df: pd.DataFrame,
    current_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Match historical registry stations to current XML stations.

    Matching is performed using the normalized station name.

    Important safeguards
    --------------------
    The current developer catalogue may contain auxiliary XML feeds or
    XML documents without a usable station name. These produce an empty
    normalized matching key and therefore must not participate in the merge.

    In addition, if multiple current XML feeds have the same normalized
    station name, the script does NOT arbitrarily choose one of them.
    Such ambiguous names are reported and excluded from automatic matching.

    This keeps the station identity mapping conservative and reproducible.
    """

    current_subset = current_df[
        [
            "station_code",
            "station_name_current",
            "station_name_normalized",
            "elevation_m_current",
            "has_precip_current",
            "has_temperature_current",
            "current_xml_url",
        ]
    ].copy()

    # ----------------------------------------------------------------------
    # 1. Remove current XML rows without a usable station name.
    #
    # normalize_station_name(None) and blank names become "".
    # Multiple such rows would violate the many-to-one merge constraint.
    # ----------------------------------------------------------------------

    normalized_names = (
        current_subset["station_name_normalized"]
        .fillna("")
        .astype(str)
        .str.strip()
    )

    empty_name_mask = normalized_names.eq("")

    empty_name_count = int(empty_name_mask.sum())

    if empty_name_count:
        print(
            "Current XML rows without usable station name: "
            f"{empty_name_count}"
        )

    current_valid = current_subset.loc[
        ~empty_name_mask
    ].copy()

    # ----------------------------------------------------------------------
    # 2. Detect genuinely duplicated station names.
    #
    # We deliberately do NOT use drop_duplicates() here because two
    # different station codes could theoretically share the same name.
    #
    # Ambiguous names are excluded from automatic matching and printed
    # for later manual inspection.
    # ----------------------------------------------------------------------

    duplicate_name_mask = current_valid.duplicated(
        subset=["station_name_normalized"],
        keep=False,
    )

    ambiguous_current = current_valid.loc[
        duplicate_name_mask
    ].copy()

    if not ambiguous_current.empty:

        print()
        print(
            "WARNING: ambiguous current station names "
            "excluded from automatic matching:"
        )

        print(
            ambiguous_current[
                [
                    "station_code",
                    "station_name_current",
                    "elevation_m_current",
                ]
            ]
            .sort_values(
                [
                    "station_name_current",
                    "station_code",
                ]
            )
            .to_string(index=False)
        )

        print()

    # Only names with exactly one current XML identity are safe
    # for automatic historical/current matching.
    current_unique = current_valid.loc[
        ~duplicate_name_mask
    ].copy()

    print(
        "Current XML stations usable for exact name matching: "
        f"{len(current_unique)}"
    )

    # ----------------------------------------------------------------------
    # 3. Merge historical metadata with the unambiguous current catalogue.
    #
    # m:1 means:
    #   - the historical registry may contain repeated historical entries,
    #   - but every matching current station name must identify at most
    #     one current XML station.
    # ----------------------------------------------------------------------

    merged = registry_df.merge(
        current_unique,
        on="station_name_normalized",
        how="left",
        validate="m:1",
    )

    # A station is considered currently published only when a current
    # developer-feed station code could be matched safely.
    merged["currently_published"] = (
        merged["station_code"].notna()
    )

    return merged


# ============================================================================
# 12. FILTER TO THESIS STUDY AREA
# ============================================================================


def filter_study_domain(
    df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Keep stations located inside the thesis exterior study envelope.
    """

    result = df[
        df["latitude"].between(
            STUDY_LAT_MIN,
            STUDY_LAT_MAX,
            inclusive="both",
        )
        & df["longitude"].between(
            STUDY_LON_MIN,
            STUDY_LON_MAX,
            inclusive="both",
        )
    ].copy()

    return result


# ============================================================================
# 13. ADD ELEVATION BAND AND ERA5 GRID MATCH
# ============================================================================


def enrich_candidates(
    df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Add elevation classes and nearest ERA5 grid information.
    """

    df = df.copy()

    df["elevation_band"] = df[
        "elevation_m_registry"
    ].apply(classify_elevation)

    grid_rows = []

    for _, row in df.iterrows():

        grid_rows.append(
            nearest_era5_grid(
                float(row["latitude"]),
                float(row["longitude"]),
            )
        )

    grid_df = pd.DataFrame(
        grid_rows,
        index=df.index,
    )

    df = pd.concat(
        [
            df,
            grid_df,
        ],
        axis=1,
    )

    return df


# ============================================================================
# 14. FINAL COLUMN ORDER
# ============================================================================


def reorder_columns(
    df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Make the resulting CSV easy to inspect manually.
    """

    preferred_columns = [
        "station_code",
        "station_name_registry",
        "station_name_current",
        "currently_published",
        "latitude",
        "longitude",
        "elevation_m_registry",
        "elevation_m_current",
        "elevation_band",
        "site_position",
        "technology",
        "measurement_start",
        "measurement_end",
        "has_temperature_sensor_registry",
        "has_precip_sensor_registry",
        "has_temperature_current",
        "has_precip_current",
        "temperature_sensor_registry",
        "precip_sensor_registry",
        "wmo_site_conformity",
        "nearest_era5_lat",
        "nearest_era5_lon",
        "nearest_era5_grid_id",
        "nearest_era5_distance_km",
        "gauss_boaga_east",
        "gauss_boaga_north",
        "current_xml_url",
    ]

    existing = [
        column
        for column in preferred_columns
        if column in df.columns
    ]

    remaining = [
        column
        for column in df.columns
        if column not in existing
    ]

    return df[
        existing + remaining
    ]


# ============================================================================
# 15. REPORT
# ============================================================================


def print_summary(
    full_registry: pd.DataFrame,
    current_df: pd.DataFrame,
    candidates: pd.DataFrame,
) -> None:
    """
    Print a compact diagnostic summary.
    """

    print()
    print("=" * 80)
    print("FVG / OSMER STATION METADATA SUMMARY")
    print("=" * 80)

    print(
        f"Historical registry stations: "
        f"{len(full_registry)}"
    )

    print(
        f"Current XML stations parsed: "
        f"{len(current_df)}"
    )

    print(
        f"Stations inside thesis envelope: "
        f"{len(candidates)}"
    )

    print()

    if len(candidates) == 0:
        return

    print("Elevation bands:")

    print(
        candidates["elevation_band"]
        .value_counts(dropna=False)
        .to_string()
    )

    print()

    print(
        "Currently published inside domain: "
        f"{int(candidates['currently_published'].sum())}"
    )

    print()

    joint_registry = (
        candidates[
            "has_temperature_sensor_registry"
        ]
        & candidates[
            "has_precip_sensor_registry"
        ]
    )

    print(
        "Registry stations with both temperature "
        f"and precipitation: {int(joint_registry.sum())}"
    )

    print()
    print("CANDIDATES")
    print("-" * 80)

    display_columns = [
        "station_code",
        "station_name_registry",
        "elevation_m_registry",
        "elevation_band",
        "measurement_start",
        "currently_published",
        "has_temperature_sensor_registry",
        "has_precip_sensor_registry",
        "nearest_era5_grid_id",
        "nearest_era5_distance_km",
    ]

    display = candidates[
        display_columns
    ].copy()

    display = display.sort_values(
        [
            "elevation_band",
            "station_name_registry",
        ]
    )

    print(
        display.to_string(
            index=False,
        )
    )


# ============================================================================
# 16. MAIN
# ============================================================================


def main() -> None:
    """
    Execute the complete FVG metadata preparation workflow.
    """

    print(
        "Reading historical OSMER station registry..."
    )

    registry_df = read_historical_registry()

    print(
        "Reading current OSMER station XML catalogue..."
    )

    current_df = build_current_station_table()

    print(
        "Matching historical and current station metadata..."
    )

    combined_df = combine_station_metadata(
        registry_df,
        current_df,
    )

    print(
        "Filtering stations to thesis study envelope..."
    )

    candidates = filter_study_domain(
        combined_df
    )

    candidates = enrich_candidates(
        candidates
    )

    candidates = reorder_columns(
        candidates
    )

    # Make output deterministic and easy to compare in Git.
    candidates = candidates.sort_values(
        [
            "elevation_m_registry",
            "station_name_registry",
        ],
        na_position="last",
    ).reset_index(drop=True)

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    candidates.to_csv(
        OUTPUT_CSV,
        index=False,
    )

    print_summary(
        registry_df,
        current_df,
        candidates,
    )

    print()
    print(
        f"Saved:\n{OUTPUT_CSV}"
    )


if __name__ == "__main__":
    main()