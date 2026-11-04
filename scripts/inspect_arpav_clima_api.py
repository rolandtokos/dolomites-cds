"""
Inspect ARPAV Clima API v2
==========================

Cél
---
Az ARPAV új, hivatalos Clima API v2 felületének feltérképezése.

A régi:

    meteo.arpa.veneto.it/.../xml/

endpoint a lokális környezetből connect timeoutot adott.

Ezért a további station-metadata munkához az ARPAV által
ajánlott új API v2 interfészt vizsgáljuk:

    https://clima.arpa.veneto.it/api/v2

Első célok
----------
1. OpenAPI specification letöltése.
2. /base endpoint ellenőrzése.
3. /observations/stations endpoint lekérése.
4. Station payload szerkezetének feltérképezése.
5. Keresés néhány fontos Veneto/Dolomites állomásra:
   - Arabba
   - Malga Ciapela
   - Misurina
   - Passo Falzarego
   - Passo Pordoi
   - Passo Valles

Ez még inspection script.
A következő lépésben ebből készül majd:

    fetch_arpav_station_metadata.py
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import requests


# ============================================================
# 1. CONFIGURATION
# ============================================================

API_BASE = (
    "https://clima.arpa.veneto.it/api/v2"
)

OPENAPI_URL = (
    f"{API_BASE}/openapi.json"
)

BASE_ENDPOINT = (
    f"{API_BASE}/base"
)

STATIONS_ENDPOINT = (
    f"{API_BASE}/observations/stations"
)


RAW_OUTPUT_DIR = Path(
    "data/raw/stations/arpav/api_inspection"
)


TEST_STATION_NAMES = [
    "Arabba",
    "Malga Ciapela",
    "Misurina",
    "Passo Falzarego",
    "Passo Pordoi",
    "Passo Valles",
]


# ============================================================
# 2. HTTP SESSION
# ============================================================

def create_session() -> requests.Session:
    """
    Create reusable HTTP session.

    The API is public, but a normal browser User-Agent makes
    debugging institutional web infrastructure easier.
    """

    session = requests.Session()

    session.headers.update(
        {
            "User-Agent": (
                "Mozilla/5.0 "
                "(X11; Linux x86_64) "
                "AppleWebKit/537.36 "
                "(KHTML, like Gecko) "
                "Chrome/154.0 Safari/537.36"
            ),
            "Accept": "application/json",
        }
    )

    return session


# ============================================================
# 3. DOWNLOAD JSON
# ============================================================

def download_json(
    session: requests.Session,
    url: str,
) -> Any:
    """
    Download and parse one JSON endpoint.
    """

    print()

    print(
        f"GET {url}"
    )

    response = session.get(
        url,
        timeout=60,
    )

    print(
        f"HTTP {response.status_code}"
    )

    print(
        "Content-Type:",
        response.headers.get(
            "content-type"
        ),
    )

    print(
        "Bytes:",
        f"{len(response.content):,}",
    )

    response.raise_for_status()

    try:
        return response.json()

    except requests.JSONDecodeError:

        print()

        print(
            "Response is not valid JSON."
        )

        print(
            "First 1000 characters:"
        )

        print(
            response.text[:1000]
        )

        raise


# ============================================================
# 4. SAVE RAW JSON
# ============================================================

def save_json(
    data: Any,
    filename: str,
) -> Path:
    """
    Save downloaded JSON in readable form.
    """

    RAW_OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    path = (
        RAW_OUTPUT_DIR
        /
        filename
    )

    path.write_text(
        json.dumps(
            data,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    return path


# ============================================================
# 5. COMPACT OBJECT PREVIEW
# ============================================================

def print_preview(
    value: Any,
    max_chars: int = 4000,
) -> None:
    """
    Pretty-print a JSON object but limit terminal spam.
    """

    text = json.dumps(
        value,
        ensure_ascii=False,
        indent=2,
    )

    if len(text) > max_chars:
        text = (
            text[:max_chars]
            +
            "\n... OUTPUT TRUNCATED ..."
        )

    print(
        text
    )


# ============================================================
# 6. INSPECT OPENAPI STATION ENDPOINTS
# ============================================================

def inspect_openapi(
    openapi: dict,
) -> None:
    """
    Print the OpenAPI definitions related to observation stations.

    This tells us:
    - endpoint paths;
    - supported query parameters;
    - response schema names;
    - pagination/filter options, if any.
    """

    print()

    print(
        "=" * 100
    )

    print(
        "OPENAPI — OBSERVATION STATION ENDPOINTS"
    )

    print(
        "=" * 100
    )

    paths = openapi.get(
        "paths",
        {},
    )

    found = False

    for path, definition in paths.items():

        if "observations/stations" not in path:
            continue

        found = True

        print()

        print(
            f"PATH: {path}"
        )

        print_preview(
            definition,
            max_chars=8000,
        )

    if not found:

        print(
            "No observations/stations endpoint found "
            "in OpenAPI paths."
        )


# ============================================================
# 7. RECURSIVE STATION RECORD DISCOVERY
# ============================================================

def find_station_like_records(
    value: Any,
) -> list[dict]:
    """
    Recursively discover dictionaries that look like station records.

    The first API inspection deliberately avoids assuming whether
    the response is:

    - a plain list;
    - a paginated object;
    - GeoJSON FeatureCollection;
    - another nested JSON structure.
    """

    records: list[dict] = []


    def visit(
        item: Any,
    ) -> None:

        if isinstance(
            item,
            dict,
        ):

            keys_lower = {
                str(key).lower()
                for key in item.keys()
            }

            station_hints = {
                "name",
                "station_name",
                "station_code",
                "code",
                "geometry",
                "coordinates",
                "elevation",
                "altitude",
                "quota",
            }

            if (
                len(
                    keys_lower
                    &
                    station_hints
                )
                >=
                2
            ):
                records.append(
                    item
                )

            for child in item.values():
                visit(
                    child
                )

        elif isinstance(
            item,
            list,
        ):

            for child in item:
                visit(
                    child
                )


    visit(
        value
    )

    return records


# ============================================================
# 8. CONVERT RECORD TO SEARCHABLE TEXT
# ============================================================

def record_to_text(
    record: dict,
) -> str:
    """
    Convert one station-like JSON object to lowercase search text.
    """

    return json.dumps(
        record,
        ensure_ascii=False,
    ).lower()


# ============================================================
# 9. SEARCH TEST STATIONS
# ============================================================

def search_test_stations(
    payload: Any,
) -> None:
    """
    Search the full station payload for known Dolomites stations.

    We do not assume exact field names yet.
    """

    print()

    print(
        "=" * 100
    )

    print(
        "SEARCH FOR TEST STATIONS"
    )

    print(
        "=" * 100
    )

    payload_text = json.dumps(
        payload,
        ensure_ascii=False,
    ).lower()

    for name in TEST_STATION_NAMES:

        found = (
            name.lower()
            in
            payload_text
        )

        print(
            f"{name:<25} "
            f"{'FOUND ✅' if found else 'not found'}"
        )


# ============================================================
# 10. PRINT MATCHING STATION-LIKE RECORDS
# ============================================================

def print_matching_records(
    payload: Any,
) -> None:
    """
    Print station-like records matching our test station names.
    """

    records = find_station_like_records(
        payload
    )

    print()

    print(
        "=" * 100
    )

    print(
        "STATION-LIKE RECORDS DISCOVERED"
    )

    print(
        "=" * 100
    )

    print(
        f"Candidate records found: "
        f"{len(records):,}"
    )


    printed_ids: set[int] = set()


    for station_name in TEST_STATION_NAMES:

        print()

        print(
            "-" * 100
        )

        print(
            station_name
        )

        print(
            "-" * 100
        )


        matches = []

        for record in records:

            if (
                station_name.lower()
                in
                record_to_text(
                    record
                )
            ):
                matches.append(
                    record
                )


        if not matches:

            print(
                "No station-like record found."
            )

            continue


        for record in matches[:5]:

            record_id = id(
                record
            )

            if record_id in printed_ids:
                continue

            printed_ids.add(
                record_id
            )

            print_preview(
                record,
                max_chars=5000,
            )

            print()


# ============================================================
# 11. RESPONSE STRUCTURE SUMMARY
# ============================================================

def inspect_station_payload(
    payload: Any,
) -> None:
    """
    Print high-level structure of the station-list response.
    """

    print()

    print(
        "=" * 100
    )

    print(
        "STATIONS RESPONSE STRUCTURE"
    )

    print(
        "=" * 100
    )


    print(
        f"Python type: "
        f"{type(payload).__name__}"
    )


    if isinstance(
        payload,
        dict,
    ):

        print(
            "Top-level keys:"
        )

        print(
            list(
                payload.keys()
            )
        )


        for key, value in payload.items():

            if isinstance(
                value,
                list,
            ):

                print(
                    f"List field "
                    f"{key!r}: "
                    f"{len(value):,} items"
                )


    elif isinstance(
        payload,
        list,
    ):

        print(
            f"Top-level list items: "
            f"{len(payload):,}"
        )


    print()

    print(
        "FIRST RESPONSE PREVIEW:"
    )

    print_preview(
        payload,
        max_chars=7000,
    )


# ============================================================
# 12. MAIN
# ============================================================

def main() -> None:
    """
    Inspect the modern ARPAV Clima API v2.
    """

    print()

    print(
        "=" * 100
    )

    print(
        "ARPAV CLIMA API V2 INSPECTION"
    )

    print(
        "=" * 100
    )


    session = create_session()


    # ========================================================
    # 13. OPENAPI
    # ========================================================

    openapi = download_json(
        session=session,
        url=OPENAPI_URL,
    )


    openapi_path = save_json(
        data=openapi,
        filename="openapi.json",
    )


    print(
        f"Saved: {openapi_path}"
    )


    inspect_openapi(
        openapi
    )


    # ========================================================
    # 14. BASE ENDPOINT
    # ========================================================

    base_info = download_json(
        session=session,
        url=BASE_ENDPOINT,
    )


    base_path = save_json(
        data=base_info,
        filename="base.json",
    )


    print()

    print(
        "=" * 100
    )

    print(
        "API BASE INFO"
    )

    print(
        "=" * 100
    )


    print_preview(
        base_info
    )


    print(
        f"Saved: {base_path}"
    )


    # ========================================================
    # 15. STATION LIST
    # ========================================================

    stations = download_json(
        session=session,
        url=STATIONS_ENDPOINT,
    )


    stations_path = save_json(
        data=stations,
        filename="stations.json",
    )


    print(
        f"Saved: {stations_path}"
    )


    inspect_station_payload(
        stations
    )


    search_test_stations(
        stations
    )


    print_matching_records(
        stations
    )


    print()

    print(
        "=" * 100
    )

    print(
        "ARPAV CLIMA API INSPECTION COMPLETE ✅"
    )

    print(
        "=" * 100
    )


if __name__ == "__main__":
    main()