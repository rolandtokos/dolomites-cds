"""
GeoSphere Austria COMBINED ↔ INDIVIDUAL órás sorozatok vizsgálata
=================================================================

Cél
---
Kis mintán ellenőrizni, hogy ugyanazon fizikai GeoSphere állomás
COMBINED és INDIVIDUAL station ID-ja milyen adatot szolgáltat.

Vizsgált párok
--------------
Sillian:
    COMBINED   = 130
    INDIVIDUAL = 19505

Lienz:
    COMBINED   = 55
    INDIVIDUAL = 17901

Vizsgált paraméterek
--------------------
    tl
    tl_flag
    rr
    rr_flag

Időszak
-------
2025-01-01 -> 2025-01-04

Ez csak rövid API-diagnosztika.

Kimenet
-------
data/raw/stations/austria/geosphere_hourly_probe/
    combined_individual_sample.csv
"""

from __future__ import annotations

from io import StringIO
from pathlib import Path

import pandas as pd
import requests


# ============================================================================
# 1. API
# ============================================================================

API_URL = (
    "https://dataset.api.hub.geosphere.at/"
    "v1/station/historical/klima-v2-1h"
)

ALLOMAS_ID_K = [
    130,    # Sillian COMBINED
    19505,  # Sillian INDIVIDUAL
    55,     # Lienz COMBINED
    17901,  # Lienz INDIVIDUAL
]

PARAMETEREK = [
    "tl",
    "tl_flag",
    "rr",
    "rr_flag",
]

KEZDET = "2025-01-01T00:00"

VEGE = "2025-01-04T00:00"


# ============================================================================
# 2. KIMENET
# ============================================================================

PROJEKT_GYOKER = Path(
    __file__
).resolve().parents[1]

KIMENET_KONYVTAR = (
    PROJEKT_GYOKER
    / "data"
    / "raw"
    / "stations"
    / "austria"
    / "geosphere_hourly_probe"
)

KIMENET_FAJL = (
    KIMENET_KONYVTAR
    / "combined_individual_sample.csv"
)


# ============================================================================
# 3. LEKÉRÉS
# ============================================================================


def adat_lekerese() -> requests.Response:
    """
    Rövid órás mintát kér le a GeoSphere API-ból.
    """

    params = {
        "parameters": ",".join(
            PARAMETEREK
        ),
        "station_ids": ",".join(
            str(azonosito)
            for azonosito in ALLOMAS_ID_K
        ),
        "start": KEZDET,
        "end": VEGE,
        "output_format": "csv",
    }

    print(
        "GeoSphere órás próbalekérés..."
    )

    print(
        f"Állomások: {params['station_ids']}"
    )

    print(
        f"Paraméterek: {params['parameters']}"
    )

    print(
        f"Időszak: {KEZDET} -> {VEGE}"
    )

    valasz = requests.get(
        API_URL,
        params=params,
        timeout=60,
        headers={
            "User-Agent": (
                "dolomites-weather-thesis-2026/"
                "geosphere-series-inspector"
            )
        },
    )

    print()

    print(
        f"HTTP státusz: {valasz.status_code}"
    )

    print(
        "Content-Type: "
        f"{valasz.headers.get('Content-Type')}"
    )

    print(
        f"Válaszméret: {len(valasz.content):,} byte"
    )

    print(
        "GeoSphere datapoint-count: "
        f"{valasz.headers.get('datapoint-count')}"
    )

    valasz.raise_for_status()

    return valasz


# ============================================================================
# 4. CSV FELDOLGOZÁS
# ============================================================================


def csv_feldolgozasa(
    valasz: requests.Response,
) -> pd.DataFrame:
    """
    Feldolgozza az API CSV válaszát.

    Először nem feltételezzük előre a pontos oszlopstruktúrát.
    """

    tabla = pd.read_csv(
        StringIO(
            valasz.text
        )
    )

    print()
    print("=" * 110)
    print("API CSV STRUKTÚRA")
    print("=" * 110)

    print(
        f"Shape: {tabla.shape}"
    )

    print()

    print(
        "Oszlopok:"
    )

    for oszlop in tabla.columns:

        print(
            f"  {oszlop}: {tabla[oszlop].dtype}"
        )

    print()
    print(
        "Első 20 sor:"
    )

    print(
        tabla.head(
            20
        ).to_string(
            index=False
        )
    )

    return tabla


# ============================================================================
# 5. ÁLLOMÁSONKÉNTI ÖSSZEFOGLALÓ
# ============================================================================


def tabla_diagnosztika(
    tabla: pd.DataFrame,
) -> None:
    """
    Megpróbálja azonosítani az állomás- és időoszlopokat, majd
    egyszerű teljességi diagnosztikát készít.

    A pontos schema későbbi feldolgozását a mostani kimenet alapján
    fogjuk véglegesíteni.
    """

    print()
    print("=" * 110)
    print("ÁLTALÁNOS DIAGNOSZTIKA")
    print("=" * 110)

    print(
        f"Sorok: {len(tabla):,}"
    )

    print(
        f"Oszlopok: {len(tabla.columns)}"
    )

    print()

    # ----------------------------------------------------------------------
    # Az oszlopneveket kisbetűsen is megvizsgáljuk.
    # ----------------------------------------------------------------------

    for oszlop in tabla.columns:

        kisbetus = str(
            oszlop
        ).lower()

        if any(
            kulcsszo in kisbetus
            for kulcsszo in [
                "station",
                "id",
                "time",
                "date",
                "tl",
                "rr",
            ]
        ):

            print(
                f"Lehetséges releváns oszlop: {oszlop}"
            )

    print()

    print(
        "Hiányzó értékek oszloponként:"
    )

    print(
        tabla
        .isna()
        .sum()
        .to_string()
    )


# ============================================================================
# 6. FŐPROGRAM
# ============================================================================


def main() -> None:
    """
    Lefuttatja a rövid COMBINED ↔ INDIVIDUAL diagnosztikát.
    """

    print("=" * 110)

    print(
        "GEOSPHERE AUSTRIA — COMBINED ↔ INDIVIDUAL SOROZATVIZSGÁLAT"
    )

    print("=" * 110)

    KIMENET_KONYVTAR.mkdir(
        parents=True,
        exist_ok=True,
    )

    valasz = (
        adat_lekerese()
    )

    tabla = (
        csv_feldolgozasa(
            valasz
        )
    )

    tabla.to_csv(
        KIMENET_FAJL,
        index=False,
    )

    tabla_diagnosztika(
        tabla
    )

    print()
    print("=" * 110)
    print("KIMENET")
    print("=" * 110)

    print(
        KIMENET_FAJL
    )

    print()

    print(
        "SOROZATDIAGNOSZTIKA BEFEJEZVE ✅"
    )


if __name__ == "__main__":
    main()