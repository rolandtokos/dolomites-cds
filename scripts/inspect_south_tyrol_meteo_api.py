"""
South Tyrol / Alto Adige Meteo OpenData API inspection
=======================================================

Cél
---
A Provincia autonoma di Bolzano / Südtirol hivatalos
meteorológiai OpenData API-jának első feltérképezése.

Ebben a lépésben még NEM választunk ki állomásokat és
NEM töltünk le teljes historikus idősorokat.

Először meg akarjuk tudni:

1. működik-e jelenleg a station API;
2. milyen JSON struktúrát ad vissza;
3. milyen mezők tartoznak egy állomáshoz;
4. szerepel-e:
   - station code,
   - station name,
   - latitude,
   - longitude,
   - elevation;
5. hány állomás érhető el.

Miért külön inspection script?
------------------------------
Nem akarjuk előre feltételezni az API mezőneveit.

Ha először megnézzük a valódi response struktúrát,
utána stabilan fel tudjuk építeni:

    fetch_south_tyrol_station_metadata.py

majd a station coverage scan-t és végül az ERA5
validációs pipeline-t.

Hivatalos station endpoint
--------------------------
https://geoservices.buergernetz.bz.it/services/meteo/v1/stations

A raw válasz elmentésre kerül, hogy később is
vissza tudjuk nézni az API struktúráját.
"""

from pathlib import Path

import json
from typing import Any

import requests


# ============================================================
# 1. API ENDPOINT
# ============================================================

STATIONS_URL = (
    "https://geoservices.buergernetz.bz.it/"
    "services/meteo/v1/stations"
)


# ============================================================
# 2. OUTPUT
# ============================================================

OUTPUT_FILE = Path(
    "data/raw/stations/south_tyrol/"
    "south_tyrol_station_api_raw.json"
)


# ============================================================
# 3. HTTP BEÁLLÍTÁSOK
# ============================================================

REQUEST_TIMEOUT_SECONDS = 30


# ============================================================
# 4. API LEKÉRÉS
# ============================================================

def fetch_station_response() -> Any:
    """
    Lekéri a South Tyrol Meteo station endpoint válaszát.

    Elsőként a hivatalosan publikált station URL-t
    próbáljuk közvetlenül.

    Ha a response nem értelmezhető JSON-ként,
    második próbálkozásként explicit JSON output
    paramétert küldünk.
    """

    print(
        "Station API lekérése..."
    )

    print(
        f"URL: {STATIONS_URL}"
    )


    # --------------------------------------------------------
    # Első próbálkozás:
    # hivatalos station endpoint paraméter nélkül.
    # --------------------------------------------------------

    response = requests.get(
        STATIONS_URL,
        timeout=REQUEST_TIMEOUT_SECONDS,
    )


    print(
        f"HTTP status: {response.status_code}"
    )

    print(
        "Content-Type:",
        response.headers.get(
            "Content-Type"
        ),
    )


    response.raise_for_status()


    try:

        return response.json()

    except requests.exceptions.JSONDecodeError:

        print()

        print(
            "Az első válasz nem volt JSON."
        )

        print(
            "Újrapróbáljuk explicit "
            "output_format=JSON paraméterrel..."
        )


    # --------------------------------------------------------
    # Második próbálkozás:
    # explicit JSON output.
    # --------------------------------------------------------

    response = requests.get(
        STATIONS_URL,
        params={
            "output_format": "JSON",
        },
        timeout=REQUEST_TIMEOUT_SECONDS,
    )


    print(
        f"HTTP status: {response.status_code}"
    )

    print(
        "Content-Type:",
        response.headers.get(
            "Content-Type"
        ),
    )


    response.raise_for_status()


    return response.json()


# ============================================================
# 5. RECORD LISTA FELISMERÉSE
# ============================================================

def find_record_list(
    payload: Any,
) -> tuple[str, list]:
    """
    Megpróbálja automatikusan megtalálni az állomásokat
    tartalmazó listát.

    Több gyakori API struktúrát támogat:

        [...]
        {"features": [...]}
        {"data": [...]}
        {"stations": [...]}

    Ha ezek egyike sem található, akkor a legnagyobb
    list típusú top-level mezőt választjuk.

    Ez csak inspection célú logika.
    A végleges metadata downloaderben már a tényleges
    API struktúrát fogjuk explicit módon kezelni.
    """

    # --------------------------------------------------------
    # Ha maga a root egy lista.
    # --------------------------------------------------------

    if isinstance(
        payload,
        list,
    ):

        return (
            "<root>",
            payload,
        )


    # --------------------------------------------------------
    # Ha dictionary a root.
    # --------------------------------------------------------

    if not isinstance(
        payload,
        dict,
    ):

        return (
            "<not-found>",
            [],
        )


    # --------------------------------------------------------
    # Gyakori API kulcsok.
    # --------------------------------------------------------

    preferred_keys = [
        "features",
        "data",
        "stations",
        "results",
        "items",
    ]


    for key in preferred_keys:

        value = payload.get(
            key
        )


        if isinstance(
            value,
            list,
        ):

            return (
                key,
                value,
            )


    # --------------------------------------------------------
    # Ha nem ismert a kulcsnév, megkeressük a legnagyobb
    # top-level listát.
    # --------------------------------------------------------

    list_candidates = []


    for key, value in payload.items():

        if isinstance(
            value,
            list,
        ):

            list_candidates.append(
                (
                    key,
                    value,
                )
            )


    if not list_candidates:

        return (
            "<not-found>",
            [],
        )


    list_candidates.sort(
        key=lambda item: len(
            item[1]
        ),
        reverse=True,
    )


    return list_candidates[
        0
    ]


# ============================================================
# 6. EGY RECORD INSPECTION
# ============================================================

def print_record_structure(
    record: Any,
    record_number: int,
) -> None:
    """
    Kiírja egy állomás-record szerkezetét.

    GeoJSON esetén külön megmutatjuk:

    - properties
    - geometry

    Normál JSON dictionary esetén pedig a teljes
    top-level kulcslistát.
    """

    print()

    print(
        "------------------------------------------------------------"
    )

    print(
        f"MINTA RECORD #{record_number}"
    )

    print(
        "------------------------------------------------------------"
    )


    if not isinstance(
        record,
        dict,
    ):

        print(
            record
        )

        return


    print(
        "Top-level keys:"
    )

    print(
        sorted(
            record.keys()
        )
    )


    # --------------------------------------------------------
    # GeoJSON properties
    # --------------------------------------------------------

    properties = record.get(
        "properties"
    )


    if isinstance(
        properties,
        dict,
    ):

        print()

        print(
            "Properties keys:"
        )

        print(
            sorted(
                properties.keys()
            )
        )


        print()

        print(
            "Properties:"
        )

        print(
            json.dumps(
                properties,
                indent=2,
                ensure_ascii=False,
            )
        )


    # --------------------------------------------------------
    # GeoJSON geometry
    # --------------------------------------------------------

    geometry = record.get(
        "geometry"
    )


    if geometry is not None:

        print()

        print(
            "Geometry:"
        )

        print(
            json.dumps(
                geometry,
                indent=2,
                ensure_ascii=False,
            )
        )


    # --------------------------------------------------------
    # Nem GeoJSON esetén teljes record.
    # --------------------------------------------------------

    if (
        properties is None
        and
        geometry is None
    ):

        print()

        print(
            "Record:"
        )

        print(
            json.dumps(
                record,
                indent=2,
                ensure_ascii=False,
            )
        )


# ============================================================
# 7. FŐPROGRAM
# ============================================================

def main() -> None:
    """
    Lefuttatja a South Tyrol station API inspectiont.
    """

    print()

    print(
        "============================================================"
    )

    print(
        "SOUTH TYROL METEO API INSPECTION"
    )

    print(
        "============================================================"
    )

    print()


    # ========================================================
    # 8. API LEKÉRÉS
    # ========================================================

    payload = fetch_station_response()


    # ========================================================
    # 9. RAW JSON MENTÉS
    # ========================================================

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )


    with OUTPUT_FILE.open(
        "w",
        encoding="utf-8",
    ) as file:

        json.dump(
            payload,
            file,
            indent=2,
            ensure_ascii=False,
        )


    print()

    print(
        f"Raw response mentve:"
    )

    print(
        f"  {OUTPUT_FILE}"
    )


    # ========================================================
    # 10. ROOT STRUKTÚRA
    # ========================================================

    print()

    print(
        "ROOT STRUKTÚRA"
    )

    print(
        "------------------------------------------------------------"
    )


    print(
        f"Python type: {type(payload).__name__}"
    )


    if isinstance(
        payload,
        dict,
    ):

        print(
            "Top-level keys:"
        )

        print(
            sorted(
                payload.keys()
            )
        )


    # ========================================================
    # 11. STATION RECORD LISTA FELISMERÉSE
    # ========================================================

    record_key, records = (
        find_record_list(
            payload
        )
    )


    print()

    print(
        "RECORD LISTA"
    )

    print(
        "------------------------------------------------------------"
    )


    print(
        f"Felismert lista kulcs: {record_key}"
    )

    print(
        f"Recordok száma: {len(records)}"
    )


    if not records:

        print()

        print(
            "Nem sikerült automatikusan felismerni "
            "az állomáslistát."
        )

        print(
            "A raw JSON fájl alapján külön "
            "megnézzük a struktúrát."
        )

        return


    # ========================================================
    # 12. ELSŐ HÁROM RECORD
    # ========================================================

    sample_size = min(
        3,
        len(
            records
        ),
    )


    for index in range(
        sample_size
    ):

        print_record_structure(
            records[
                index
            ],
            index + 1,
        )


    # ========================================================
    # 13. KÉSZ
    # ========================================================

    print()

    print(
        "============================================================"
    )

    print(
        "SOUTH TYROL API INSPECTION BEFEJEZVE ✅"
    )

    print(
        "============================================================"
    )


if __name__ == "__main__":

    main()