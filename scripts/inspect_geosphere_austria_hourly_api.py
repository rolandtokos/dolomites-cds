"""
GeoSphere Austria órás klíma API feltérképezése
================================================

Cél
---
A GeoSphere Austria hivatalos:

    klima-v2-1h

órás állomási datasetjének feltérképezése.

Miért az órás dataset?
----------------------
A napi `klima-v2-1d` dataset több fontos változója nem 00–24 UTC
naptári napot reprezentál.

Például:

- a napi csapadék eltérő 24 órás mérési ablakot használ;
- a napi Tmin / Tmax szintén eltérő időablakból készül;
- a napi Tmean a Tmin és Tmax átlagából származik.

A projekt ERA5 napi Silver rétege viszont UTC naptári nap szerint
készült.

Ezért az osztrák validációhoz módszertanilag tisztább megoldás:

    GeoSphere órás adat
        ->
    saját 00–24 UTC napi aggregáció
        ->
    ERA5 napi 00–24 UTC összehasonlítás

Ebben a scriptben még NEM töltünk le 2010–2025 meteorológiai
idősorokat.

Feladatok
---------
1. GeoSphere `klima-v2-1h` metadata lekérése.
2. Station registry mentése.
3. Parameter registry mentése.
4. 2010–2025 időszakot lefedő, földrajzilag releváns
   állomásjelöltek előszűrése.
5. ERA5 grid hozzárendelése.
6. Azonos fizikai állomáshoz tartozó több sorozat felismerése.
7. Hőmérséklet- és csapadékparaméterek listázása.

Kimenetek
---------
data/raw/stations/austria/geosphere_hourly_metadata/
    dataset_metadata.json
    stations_metadata.csv
    parameters_metadata.csv

data/processed/stations/austria/
    geosphere_hourly_station_candidates.csv
    geosphere_hourly_relevant_parameters.csv
"""

from __future__ import annotations


# ============================================================================
# 1. IMPORTOK
# ============================================================================

import json
import math
import re
import unicodedata
from pathlib import Path

import pandas as pd
import requests


# ============================================================================
# 2. GEOSPHERE API
# ============================================================================

API_ALAP = (
    "https://dataset.api.hub.geosphere.at/"
    "v1/station/historical/klima-v2-1h"
)

METAADAT_URL = (
    f"{API_ALAP}/metadata"
)

KERES_TIMEOUT_MASODPERC = 60

FEJLECEK = {
    "User-Agent": (
        "dolomites-weather-thesis-2026/"
        "geosphere-hourly-inspector"
    ),
    "Accept": "application/json",
}


# ============================================================================
# 3. PROJEKTÚTVONALAK
# ============================================================================

PROJEKT_GYOKER = Path(
    __file__
).resolve().parents[1]

NYERS_KONYVTAR = (
    PROJEKT_GYOKER
    / "data"
    / "raw"
    / "stations"
    / "austria"
    / "geosphere_hourly_metadata"
)

FELDOLGOZOTT_KONYVTAR = (
    PROJEKT_GYOKER
    / "data"
    / "processed"
    / "stations"
    / "austria"
)

METAADAT_JSON_FAJL = (
    NYERS_KONYVTAR
    / "dataset_metadata.json"
)

ALLOMAS_METAADAT_FAJL = (
    NYERS_KONYVTAR
    / "stations_metadata.csv"
)

PARAMETER_METAADAT_FAJL = (
    NYERS_KONYVTAR
    / "parameters_metadata.csv"
)

ALLOMAS_JELOLT_KIMENET = (
    FELDOLGOZOTT_KONYVTAR
    / "geosphere_hourly_station_candidates.csv"
)

PARAMETER_KIMENET = (
    FELDOLGOZOTT_KONYVTAR
    / "geosphere_hourly_relevant_parameters.csv"
)


# ============================================================================
# 4. VALIDÁCIÓS IDŐSZAK
# ============================================================================

VALIDACIO_KEZDETE = pd.Timestamp(
    "2010-01-01",
    tz="UTC",
)

VALIDACIO_VEGE = pd.Timestamp(
    "2025-12-31",
    tz="UTC",
)


# ============================================================================
# 5. FÖLDRAJZI ELŐSZŰRÉS
# ============================================================================

LATITUDE_MIN = 46.40
LATITUDE_MAX = 47.10

LONGITUDE_MIN = 11.40
LONGITUDE_MAX = 13.50

MAX_ERA5_TAVOLSAG_KM = 35.0


# ============================================================================
# 6. ERA5 STUDY GRID
# ============================================================================

ERA5_LATITUDE_ERTEKEK = [
    45.75,
    46.00,
    46.25,
    46.50,
    46.75,
]

ERA5_LONGITUDE_ERTEKEK = [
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


# ============================================================================
# 7. SZÖVEGNORMALIZÁLÁS
# ============================================================================


def szoveg_normalizalasa(
    ertek: object,
) -> str:
    """
    Kereséshez egyszerű normalizált szöveget készít.
    """

    if pd.isna(
        ertek
    ):

        return ""

    szoveg = str(
        ertek
    ).lower()

    szoveg = unicodedata.normalize(
        "NFKD",
        szoveg,
    )

    szoveg = "".join(
        karakter
        for karakter in szoveg
        if not unicodedata.combining(
            karakter
        )
    )

    szoveg = re.sub(
        r"\s+",
        " ",
        szoveg,
    )

    return szoveg.strip()


# ============================================================================
# 8. HAVERSINE
# ============================================================================


def haversine_km(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
) -> float:
    """
    Két koordináta közötti nagy kör menti távolság km-ben.
    """

    fold_sugara_km = 6371.0088

    lat1_rad = math.radians(
        lat1
    )

    lat2_rad = math.radians(
        lat2
    )

    delta_lat = math.radians(
        lat2 - lat1
    )

    delta_lon = math.radians(
        lon2 - lon1
    )

    a = (
        math.sin(
            delta_lat / 2.0
        ) ** 2
        +
        math.cos(
            lat1_rad
        )
        * math.cos(
            lat2_rad
        )
        * math.sin(
            delta_lon / 2.0
        ) ** 2
    )

    c = 2.0 * math.atan2(
        math.sqrt(
            a
        ),
        math.sqrt(
            1.0 - a
        ),
    )

    return (
        fold_sugara_km
        * c
    )


# ============================================================================
# 9. LEGKÖZELEBBI ERA5 GRID
# ============================================================================


def legkozelebbi_era5_grid(
    latitude: float,
    longitude: float,
) -> tuple[str, float, float, float]:
    """
    Megkeresi a legközelebbi projekt-ERA5 gridpontot.
    """

    legjobb: tuple[
        str,
        float,
        float,
        float,
    ] | None = None

    for grid_lat in (
        ERA5_LATITUDE_ERTEKEK
    ):

        for grid_lon in (
            ERA5_LONGITUDE_ERTEKEK
        ):

            tavolsag = haversine_km(
                latitude,
                longitude,
                grid_lat,
                grid_lon,
            )

            if (
                legjobb is None
                or tavolsag
                < legjobb[3]
            ):

                legjobb = (
                    (
                        f"{grid_lat:.2f}_"
                        f"{grid_lon:.2f}"
                    ),
                    grid_lat,
                    grid_lon,
                    tavolsag,
                )

    if legjobb is None:

        raise RuntimeError(
            "Nem sikerült ERA5 gridpontot találni."
        )

    return legjobb


# ============================================================================
# 10. MAGASSÁGI KATEGÓRIA
# ============================================================================


def magassagi_kategoria(
    magassag_m: float,
) -> str:
    """
    Projektben használt gyakorlati magassági kategória.
    """

    if magassag_m < 800:

        return "low"

    if magassag_m < 1600:

        return "mid"

    return "high"


# ============================================================================
# 11. METAADAT LEKÉRÉSE
# ============================================================================


def metadata_lekerese() -> dict:
    """
    Lekéri a `klima-v2-1h` teljes metadata JSON-t.
    """

    print(
        f"Lekérés: {METAADAT_URL}"
    )

    valasz = requests.get(
        METAADAT_URL,
        headers=FEJLECEK,
        timeout=KERES_TIMEOUT_MASODPERC,
    )

    print(
        f"HTTP státusz: {valasz.status_code}"
    )

    print(
        f"Válasz mérete: {len(valasz.content):,} byte"
    )

    valasz.raise_for_status()

    try:

        adat = valasz.json()

    except Exception as hiba:

        raise RuntimeError(
            "A GeoSphere hourly metadata nem érvényes JSON."
        ) from hiba

    return adat


# ============================================================================
# 12. METAADAT TÁBLÁK LÉTREHOZÁSA
# ============================================================================


def metadata_tablak(
    metadata: dict,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    A metadata JSON station és parameter listájából DataFrame-et készít.
    """

    stations = metadata.get(
        "stations"
    )

    parameters = metadata.get(
        "parameters"
    )

    if not isinstance(
        stations,
        list,
    ):

        raise RuntimeError(
            "A metadata nem tartalmaz érvényes stations listát."
        )

    if not isinstance(
        parameters,
        list,
    ):

        raise RuntimeError(
            "A metadata nem tartalmaz érvényes parameters listát."
        )

    allomasok = pd.json_normalize(
        stations
    )

    parameterek = pd.json_normalize(
        parameters
    )

    return (
        allomasok,
        parameterek,
    )


# ============================================================================
# 13. ÁLLOMÁSJELÖLTEK SZŰRÉSE
# ============================================================================


def allomas_jeloltek(
    allomasok: pd.DataFrame,
) -> pd.DataFrame:
    """
    2010–2025 validációra és földrajzilag alkalmas állomások előszűrése.

    Még nem választunk a COMBINED / egyedi sorozatok között.
    """

    szukseges = {
        "id",
        "name",
        "lat",
        "lon",
        "altitude",
        "valid_from",
        "valid_to",
    }

    hianyzo = (
        szukseges
        - set(
            allomasok.columns
        )
    )

    if hianyzo:

        raise RuntimeError(
            "Hiányzó hourly station metadata oszlopok: "
            f"{sorted(hianyzo)}"
        )

    adat = allomasok.copy()

    adat[
        "valid_from"
    ] = pd.to_datetime(
        adat[
            "valid_from"
        ],
        utc=True,
        errors="coerce",
    )

    adat[
        "valid_to"
    ] = pd.to_datetime(
        adat[
            "valid_to"
        ],
        utc=True,
        errors="coerce",
    )

    adat = adat.dropna(
        subset=[
            "lat",
            "lon",
            "altitude",
            "valid_from",
            "valid_to",
        ]
    ).copy()

    # Földrajzi box.
    adat = adat[
        adat[
            "lat"
        ].between(
            LATITUDE_MIN,
            LATITUDE_MAX,
        )
        &
        adat[
            "lon"
        ].between(
            LONGITUDE_MIN,
            LONGITUDE_MAX,
        )
    ].copy()

    # Metaadat szerint teljes 2010–2025 lefedés.
    adat = adat[
        (
            adat[
                "valid_from"
            ]
            <= VALIDACIO_KEZDETE
        )
        &
        (
            adat[
                "valid_to"
            ]
            >= VALIDACIO_VEGE
        )
    ].copy()

    grid_rekordok = []

    for _, sor in (
        adat.iterrows()
    ):

        (
            grid_id,
            grid_lat,
            grid_lon,
            tavolsag,
        ) = legkozelebbi_era5_grid(
            latitude=float(
                sor["lat"]
            ),
            longitude=float(
                sor["lon"]
            ),
        )

        grid_rekordok.append(
            {
                "id": int(
                    sor["id"]
                ),
                "nearest_era5_grid_id": (
                    grid_id
                ),
                "era5_grid_latitude": (
                    grid_lat
                ),
                "era5_grid_longitude": (
                    grid_lon
                ),
                "nearest_era5_distance_km": (
                    tavolsag
                ),
            }
        )

    if grid_rekordok:

        grid_tabla = pd.DataFrame(
            grid_rekordok
        )

        adat = adat.merge(
            grid_tabla,
            on="id",
            how="left",
            validate="1:1",
        )

    else:

        adat[
            "nearest_era5_grid_id"
        ] = pd.Series(
            dtype="string"
        )

        adat[
            "era5_grid_latitude"
        ] = pd.Series(
            dtype="float64"
        )

        adat[
            "era5_grid_longitude"
        ] = pd.Series(
            dtype="float64"
        )

        adat[
            "nearest_era5_distance_km"
        ] = pd.Series(
            dtype="float64"
        )

    adat = adat[
        adat[
            "nearest_era5_distance_km"
        ]
        <= MAX_ERA5_TAVOLSAG_KM
    ].copy()

    adat[
        "elevation_band"
    ] = adat[
        "altitude"
    ].apply(
        magassagi_kategoria
    )

    # ----------------------------------------------------------------------
    # Fizikai állomás kulcs.
    #
    # Azonos név + közel azonos koordináta segítségével megmutatjuk,
    # ha ugyanaz a hely COMBINED és/vagy több belső station ID alatt
    # is szerepel.
    # ----------------------------------------------------------------------

    adat[
        "physical_station_key"
    ] = (
        adat[
            "name"
        ].astype(
            str
        )
        + "|"
        + adat[
            "lat"
        ].round(
            5
        ).astype(
            str
        )
        + "|"
        + adat[
            "lon"
        ].round(
            5
        ).astype(
            str
        )
    )

    adat[
        "series_count_at_location"
    ] = (
        adat.groupby(
            "physical_station_key"
        )[
            "id"
        ]
        .transform(
            "count"
        )
    )

    elvart_oszlopok = [
        "id",
        "type",
        "group_id",
        "name",
        "state",
        "lat",
        "lon",
        "altitude",
        "valid_from",
        "valid_to",
        "is_active",
        "elevation_band",
        "nearest_era5_grid_id",
        "nearest_era5_distance_km",
        "physical_station_key",
        "series_count_at_location",
    ]

    # Egyes metadata mezők esetleg hiányozhatnak.
    # Csak a ténylegesen létezőket tartjuk meg.
    oszlopok = [
        oszlop
        for oszlop in elvart_oszlopok
        if oszlop in adat.columns
    ]

    adat = adat[
        oszlopok
    ]

    return (
        adat
        .sort_values(
            [
                "nearest_era5_distance_km",
                "altitude",
                "id",
            ]
        )
        .reset_index(
            drop=True
        )
    )


# ============================================================================
# 14. RELEVÁNS ÓRÁS PARAMÉTEREK
# ============================================================================


def relevans_parameterek(
    parameterek: pd.DataFrame,
) -> pd.DataFrame:
    """
    Kikeresi az órás hőmérsékleti és csapadékparamétereket.

    Szándékosan tág keresést használunk.
    A tényleges paraméterkódot a kimenet alapján választjuk ki.
    """

    szukseges = {
        "name",
        "long_name",
        "description",
        "unit",
    }

    hianyzo = (
        szukseges
        - set(
            parameterek.columns
        )
    )

    if hianyzo:

        raise RuntimeError(
            "Hiányzó parameter metadata mezők: "
            f"{sorted(hianyzo)}"
        )

    adat = parameterek.copy()

    adat[
        "_kereses"
    ] = (
        adat[
            "name"
        ].fillna("")
        + " "
        + adat[
            "long_name"
        ].fillna("")
        + " "
        + adat[
            "description"
        ].fillna("")
    ).apply(
        szoveg_normalizalasa
    )

    kulcsszavak = [
        "temperatur",
        "lufttemperatur",
        "temperature",
        "niederschlag",
        "precipitation",
        "regen",
        "rain",
    ]

    minta = "|".join(
        re.escape(
            szo
        )
        for szo in kulcsszavak
    )

    adat = adat[
        adat[
            "_kereses"
        ].str.contains(
            minta,
            regex=True,
            na=False,
        )
    ].copy()

    adat = adat.drop(
        columns=[
            "_kereses"
        ]
    )

    return (
        adat
        .sort_values(
            "name"
        )
        .reset_index(
            drop=True
        )
    )


# ============================================================================
# 15. EREDMÉNYEK KIÍRÁSA
# ============================================================================


def eredmenyek_kiirasa(
    metadata: dict,
    allomasok: pd.DataFrame,
    jeloltek: pd.DataFrame,
    parameterek: pd.DataFrame,
    relevans: pd.DataFrame,
) -> None:
    """
    A következő döntéshez szükséges fő információkat kiírja.
    """

    print()
    print("=" * 110)
    print("KLIMA-V2-1H DATASET")
    print("=" * 110)

    print(
        f"Cím: {metadata.get('title')}"
    )

    print(
        f"Frekvencia: {metadata.get('frequency')}"
    )

    print(
        f"Kezdet: {metadata.get('start_time')}"
    )

    print(
        f"Vége: {metadata.get('end_time')}"
    )

    print(
        f"Station registry: {len(allomasok):,}"
    )

    print(
        f"Parameter registry: {len(parameterek):,}"
    )

    print()
    print("=" * 110)
    print("ÓRÁS STATION CANDIDATE-EK")
    print("=" * 110)

    print(
        f"Jelöltek: {len(jeloltek)}"
    )

    if not jeloltek.empty:

        megjelenitendo = [
            oszlop
            for oszlop in [
                "id",
                "type",
                "group_id",
                "name",
                "state",
                "lat",
                "lon",
                "altitude",
                "elevation_band",
                "nearest_era5_grid_id",
                "nearest_era5_distance_km",
                "valid_from",
                "valid_to",
                "series_count_at_location",
            ]
            if oszlop in jeloltek.columns
        ]

        print()

        print(
            jeloltek[
                megjelenitendo
            ].to_string(
                index=False
            )
        )

        duplikalt_helyek = jeloltek[
            jeloltek[
                "series_count_at_location"
            ]
            > 1
        ].copy()

        print()
        print("=" * 110)
        print("TÖBB SOROZATTAL RENDELKEZŐ FIZIKAI ÁLLOMÁSOK")
        print("=" * 110)

        if duplikalt_helyek.empty:

            print(
                "Nincs több sorozattal rendelkező fizikai állomás."
            )

        else:

            duplikalt_oszlopok = [
                oszlop
                for oszlop in [
                    "id",
                    "type",
                    "group_id",
                    "name",
                    "altitude",
                    "valid_from",
                    "valid_to",
                ]
                if oszlop in duplikalt_helyek.columns
            ]

            print(
                duplikalt_helyek[
                    duplikalt_oszlopok
                ].to_string(
                    index=False
                )
            )

    print()
    print("=" * 110)
    print("ÓRÁS HŐMÉRSÉKLET / CSAPADÉK PARAMÉTERJELÖLTEK")
    print("=" * 110)

    print(
        f"Találatok: {len(relevans)}"
    )

    if not relevans.empty:

        print()

        print(
            relevans[
                [
                    "name",
                    "long_name",
                    "description",
                    "unit",
                ]
            ].to_string(
                index=False
            )
        )


# ============================================================================
# 16. FŐPROGRAM
# ============================================================================


def main() -> None:
    """
    Lefuttatja a GeoSphere hourly metadata-inspekciót.
    """

    print("=" * 110)

    print(
        "GEOSPHERE AUSTRIA — KLIMA-V2-1H METAADAT INSPEKCIÓ"
    )

    print("=" * 110)

    NYERS_KONYVTAR.mkdir(
        parents=True,
        exist_ok=True,
    )

    FELDOLGOZOTT_KONYVTAR.mkdir(
        parents=True,
        exist_ok=True,
    )

    metadata = (
        metadata_lekerese()
    )

    METAADAT_JSON_FAJL.write_text(
        json.dumps(
            metadata,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    (
        allomasok,
        parameterek,
    ) = metadata_tablak(
        metadata
    )

    allomasok.to_csv(
        ALLOMAS_METAADAT_FAJL,
        index=False,
    )

    parameterek.to_csv(
        PARAMETER_METAADAT_FAJL,
        index=False,
    )

    jeloltek = allomas_jeloltek(
        allomasok
    )

    relevans = relevans_parameterek(
        parameterek
    )

    jeloltek.to_csv(
        ALLOMAS_JELOLT_KIMENET,
        index=False,
        date_format="%Y-%m-%dT%H:%M:%SZ",
    )

    relevans.to_csv(
        PARAMETER_KIMENET,
        index=False,
    )

    eredmenyek_kiirasa(
        metadata=metadata,
        allomasok=allomasok,
        jeloltek=jeloltek,
        parameterek=parameterek,
        relevans=relevans,
    )

    print()
    print("=" * 110)
    print("MENTETT FÁJLOK")
    print("=" * 110)

    print(
        METAADAT_JSON_FAJL
    )

    print(
        ALLOMAS_METAADAT_FAJL
    )

    print(
        PARAMETER_METAADAT_FAJL
    )

    print(
        ALLOMAS_JELOLT_KIMENET
    )

    print(
        PARAMETER_KIMENET
    )

    print()

    print(
        "GEOSPHERE AUSTRIA HOURLY METAADAT INSPEKCIÓ BEFEJEZVE ✅"
    )


if __name__ == "__main__":
    main()