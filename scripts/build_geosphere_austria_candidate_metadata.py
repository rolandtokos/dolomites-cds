"""
GeoSphere Austria állomásjelöltek és releváns paraméterek előkészítése
======================================================================

Cél
---
A korábban letöltött GeoSphere Austria `klima-v2-1d` metaadatokból:

1. kiválasztjuk a Dolomitok / Osttirol / felső-karintiai térséghez
   földrajzilag releváns állomásokat;

2. csak olyan állomásokat tartunk meg, amelyek metaadatai alapján
   lefedik a teljes 2010–2025 validációs időszakot;

3. minden állomáshoz hozzárendeljük a projekt 50 ERA5 gridpontjából
   a legközelebbit;

4. kiszámítjuk az állomás ↔ ERA5 gridközéppont távolságát;

5. gyakorlati magassági kategóriát rendelünk;

6. a parameter metadata-ból kikeressük a hőmérséklethez és
   csapadékhoz kapcsolódó változókat.

FONTOS
------
Ez még NEM végleges állomásválasztás.

A tényleges döntés előtt külön 2010–2025 coverage scan következik,
hasonlóan az FVG workflow-hoz.

Bemenetek
---------
data/raw/stations/austria/geosphere_metadata/
    stations_metadata.csv
    parameters_metadata.csv

Kimenetek
---------
data/processed/stations/austria/
    geosphere_station_candidates.csv
    geosphere_relevant_parameters.csv
"""

from __future__ import annotations


# ============================================================================
# 1. IMPORTOK
# ============================================================================

import math
import re
import unicodedata
from pathlib import Path

import pandas as pd


# ============================================================================
# 2. PROJEKTÚTVONALAK
# ============================================================================

PROJEKT_GYOKER = Path(
    __file__
).resolve().parents[1]

METAADAT_KONYVTAR = (
    PROJEKT_GYOKER
    / "data"
    / "raw"
    / "stations"
    / "austria"
    / "geosphere_metadata"
)

ALLOMAS_METAADAT_FAJL = (
    METAADAT_KONYVTAR
    / "stations_metadata.csv"
)

PARAMETER_METAADAT_FAJL = (
    METAADAT_KONYVTAR
    / "parameters_metadata.csv"
)

KIMENET_KONYVTAR = (
    PROJEKT_GYOKER
    / "data"
    / "processed"
    / "stations"
    / "austria"
)

ALLOMAS_KIMENET = (
    KIMENET_KONYVTAR
    / "geosphere_station_candidates.csv"
)

PARAMETER_KIMENET = (
    KIMENET_KONYVTAR
    / "geosphere_relevant_parameters.csv"
)


# ============================================================================
# 3. VALIDÁCIÓS IDŐSZAK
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
# 4. FÖLDRAJZI ELŐSZŰRÉS
# ============================================================================
#
# Elsősorban Osttirol és a Dolomitokhoz közeli felső-karintiai térség
# érdekel bennünket.
#
# Ez szándékosan valamivel nagyobb térség, mint maga az ERA5 study
# envelope. A tényleges reprezentativitást később a legközelebbi
# ERA5 gridpont távolsága alapján is ellenőrizzük.

LATITUDE_MIN = 46.40
LATITUDE_MAX = 47.10

LONGITUDE_MIN = 11.40
LONGITUDE_MAX = 13.50


# ============================================================================
# 5. MAXIMÁLIS ERA5 GRIDTÁVOLSÁG
# ============================================================================
#
# A jelöltállomás ne legyen túl messze a projekt tényleges ERA5
# rácsterületétől.
#
# Ez még csak candidate-szűrés.
# A 35 km-es határ később módosítható, ha indokolt.

MAX_ERA5_TAVOLSAG_KM = 35.0


# ============================================================================
# 6. ERA5 STUDY GRID
# ============================================================================
#
# A projektben használt 50 gridpont:
#
# latitude:
#     45.75
#     46.00
#     46.25
#     46.50
#     46.75
#
# longitude:
#     10.75 ... 13.00
#
# 0.25° felbontással.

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
    Kereséshez normalizált kisbetűs szöveget készít.

    Az ékezeteket eltávolítjuk, hogy például:

        Niederschlag
        Temperatur

    mellett más írásmódok keresése is egyszerűbb legyen.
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
# 8. HAVERSINE TÁVOLSÁG
# ============================================================================


def haversine_km(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
) -> float:
    """
    Két földrajzi pont nagy kör menti távolsága kilométerben.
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
        *
        math.cos(
            lat2_rad
        )
        *
        math.sin(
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
# 9. LEGKÖZELEBBI ERA5 GRIDPONT
# ============================================================================


def legkozelebbi_era5_grid(
    latitude: float,
    longitude: float,
) -> tuple[
    str,
    float,
    float,
    float,
]:
    """
    Megkeresi a projekt 50 ERA5 gridpontja közül a legközelebbit.

    Returns
    -------
    tuple:
        grid_id,
        grid_latitude,
        grid_longitude,
        distance_km
    """

    legjobb_grid_id = None
    legjobb_lat = None
    legjobb_lon = None
    legjobb_tavolsag = None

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
                legjobb_tavolsag is None
                or tavolsag
                < legjobb_tavolsag
            ):

                legjobb_tavolsag = (
                    tavolsag
                )

                legjobb_lat = (
                    grid_lat
                )

                legjobb_lon = (
                    grid_lon
                )

                legjobb_grid_id = (
                    f"{grid_lat:.2f}_"
                    f"{grid_lon:.2f}"
                )

    if (
        legjobb_grid_id is None
        or legjobb_lat is None
        or legjobb_lon is None
        or legjobb_tavolsag is None
    ):

        raise RuntimeError(
            "Nem sikerült legközelebbi "
            "ERA5 gridpontot találni."
        )

    return (
        legjobb_grid_id,
        legjobb_lat,
        legjobb_lon,
        legjobb_tavolsag,
    )


# ============================================================================
# 10. MAGASSÁGI KATEGÓRIA
# ============================================================================


def magassagi_kategoria(
    magassag_m: float,
) -> str:
    """
    Gyakorlati magassági kategória az állomásválasztáshoz.

    LOW:
        < 800 m

    MID:
        800–1599 m

    HIGH:
        >= 1600 m
    """

    if magassag_m < 800:

        return "low"

    if magassag_m < 1600:

        return "mid"

    return "high"


# ============================================================================
# 11. ÁLLOMÁSMETAADAT BETÖLTÉSE
# ============================================================================


def allomasok_betoltese() -> pd.DataFrame:
    """
    Betölti a GeoSphere station metadata CSV-t.
    """

    if not ALLOMAS_METAADAT_FAJL.exists():

        raise FileNotFoundError(
            "Nem található a GeoSphere station metadata:\n"
            f"{ALLOMAS_METAADAT_FAJL}"
        )

    adat = pd.read_csv(
        ALLOMAS_METAADAT_FAJL
    )

    szukseges_oszlopok = {
        "id",
        "Stationsname",
        "Länge [°E]",
        "Breite [°N]",
        "Höhe [m]",
        "Startdatum",
        "Enddatum",
        "Bundesland",
        "zusammengesetzt",
    }

    hianyzo = (
        szukseges_oszlopok
        - set(
            adat.columns
        )
    )

    if hianyzo:

        raise RuntimeError(
            "Hiányzó station metadata oszlopok: "
            f"{sorted(hianyzo)}"
        )

    return adat


# ============================================================================
# 12. STATION CANDIDATE-EK ELŐÁLLÍTÁSA
# ============================================================================


def allomas_jeloltek_keszitese(
    adat: pd.DataFrame,
) -> pd.DataFrame:
    """
    GeoSphere station metadata-ból előállítja a 2010–2025
    validációra potenciálisan alkalmas állomásokat.
    """

    eredmeny = adat.copy()

    eredmeny[
        "valid_from"
    ] = pd.to_datetime(
        eredmeny[
            "Startdatum"
        ],
        utc=True,
        errors="coerce",
    )

    eredmeny[
        "valid_to"
    ] = pd.to_datetime(
        eredmeny[
            "Enddatum"
        ],
        utc=True,
        errors="coerce",
    )

    # ----------------------------------------------------------------------
    # Csak értelmezhető koordinátával és magassággal rendelkező sorok.
    # ----------------------------------------------------------------------

    eredmeny = eredmeny.dropna(
        subset=[
            "Länge [°E]",
            "Breite [°N]",
            "Höhe [m]",
            "valid_from",
            "valid_to",
        ]
    ).copy()

    # ----------------------------------------------------------------------
    # Földrajzi előszűrés.
    # ----------------------------------------------------------------------

    eredmeny = eredmeny[
        eredmeny[
            "Breite [°N]"
        ].between(
            LATITUDE_MIN,
            LATITUDE_MAX,
            inclusive="both",
        )
        &
        eredmeny[
            "Länge [°E]"
        ].between(
            LONGITUDE_MIN,
            LONGITUDE_MAX,
            inclusive="both",
        )
    ].copy()

    # ----------------------------------------------------------------------
    # Teljes 2010–2025 időszak metaadat szerinti lefedése.
    #
    # Ez még nem bizonyítja, hogy minden napi meteorológiai érték
    # ténylegesen rendelkezésre áll.
    #
    # Erre később külön coverage scan készül.
    # ----------------------------------------------------------------------

    eredmeny = eredmeny[
        (
            eredmeny[
                "valid_from"
            ]
            <= VALIDACIO_KEZDETE
        )
        &
        (
            eredmeny[
                "valid_to"
            ]
            >= VALIDACIO_VEGE
        )
    ].copy()

    # ----------------------------------------------------------------------
    # ERA5 grid hozzárendelés.
    # ----------------------------------------------------------------------

    grid_adatok = []

    for _, sor in (
        eredmeny.iterrows()
    ):

        (
            grid_id,
            grid_lat,
            grid_lon,
            tavolsag_km,
        ) = legkozelebbi_era5_grid(
            latitude=float(
                sor[
                    "Breite [°N]"
                ]
            ),
            longitude=float(
                sor[
                    "Länge [°E]"
                ]
            ),
        )

        grid_adatok.append(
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
                    tavolsag_km
                ),
            }
        )

    grid_tabla = pd.DataFrame(
        grid_adatok
    )

    eredmeny = eredmeny.merge(
        grid_tabla,
        on="id",
        how="left",
        validate="1:1",
    )

    # ----------------------------------------------------------------------
    # Csak a study ERA5 gridhez ésszerűen közeli állomások.
    # ----------------------------------------------------------------------

    eredmeny = eredmeny[
        eredmeny[
            "nearest_era5_distance_km"
        ]
        <= MAX_ERA5_TAVOLSAG_KM
    ].copy()

    eredmeny[
        "elevation_band"
    ] = eredmeny[
        "Höhe [m]"
    ].apply(
        magassagi_kategoria
    )

    # ----------------------------------------------------------------------
    # Stabil, angol output schema.
    # ----------------------------------------------------------------------

    eredmeny = eredmeny.rename(
        columns={
            "id": "station_id",
            "Stationsname": (
                "station_name"
            ),
            "Länge [°E]": (
                "longitude"
            ),
            "Breite [°N]": (
                "latitude"
            ),
            "Höhe [m]": (
                "elevation_m"
            ),
            "Bundesland": (
                "state"
            ),
            "zusammengesetzt": (
                "is_combined_series"
            ),
        }
    )

    oszlopok = [
        "station_id",
        "station_name",
        "state",
        "latitude",
        "longitude",
        "elevation_m",
        "elevation_band",
        "valid_from",
        "valid_to",
        "is_combined_series",
        "nearest_era5_grid_id",
        "era5_grid_latitude",
        "era5_grid_longitude",
        "nearest_era5_distance_km",
    ]

    eredmeny = eredmeny[
        oszlopok
    ]

    return (
        eredmeny
        .sort_values(
            [
                "elevation_band",
                "elevation_m",
                "nearest_era5_distance_km",
            ]
        )
        .reset_index(
            drop=True
        )
    )


# ============================================================================
# 13. PARAMÉTERMETAADAT BETÖLTÉSE
# ============================================================================


def parameterek_betoltese() -> pd.DataFrame:
    """
    Betölti a GeoSphere parameter metadata CSV-t.
    """

    if not PARAMETER_METAADAT_FAJL.exists():

        raise FileNotFoundError(
            "Nem található a parameter metadata:\n"
            f"{PARAMETER_METAADAT_FAJL}"
        )

    adat = pd.read_csv(
        PARAMETER_METAADAT_FAJL
    )

    szukseges_oszlopok = {
        "Parameterkürzel",
        "Kurzbeschreibung",
        "Beschreibung",
        "Einheit",
    }

    hianyzo = (
        szukseges_oszlopok
        - set(
            adat.columns
        )
    )

    if hianyzo:

        raise RuntimeError(
            "Hiányzó parameter metadata oszlopok: "
            f"{sorted(hianyzo)}"
        )

    return adat


# ============================================================================
# 14. RELEVÁNS METEOROLÓGIAI PARAMÉTEREK
# ============================================================================


def relevans_parameterek_keresese(
    adat: pd.DataFrame,
) -> pd.DataFrame:
    """
    Kikeresi a hőmérséklethez és csapadékhoz kapcsolódó paramétereket.

    Szándékosan tág keresést végzünk.

    A következő lépésben a találatok alapján választjuk ki a
    pontos napi paraméterkódokat.
    """

    eredmeny = adat.copy()

    eredmeny[
        "_keresesi_szoveg"
    ] = (
        eredmeny[
            "Parameterkürzel"
        ].fillna("")
        + " "
        + eredmeny[
            "Kurzbeschreibung"
        ].fillna("")
        + " "
        + eredmeny[
            "Beschreibung"
        ].fillna("")
    ).apply(
        szoveg_normalizalasa
    )

    kulcsszavak = [
        "temperatur",
        "lufttemperatur",
        "tagesmittel",
        "minimum",
        "maximum",
        "niederschlag",
        "niederschlagssumme",
        "tagessumme",
    ]

    minta = "|".join(
        re.escape(
            szo
        )
        for szo in kulcsszavak
    )

    maszk = eredmeny[
        "_keresesi_szoveg"
    ].str.contains(
        minta,
        regex=True,
        na=False,
    )

    eredmeny = eredmeny[
        maszk
    ].copy()

    # Quality flag-eket megtartjuk.
    # Fontos lesz tudni, hogy melyik mérési változóhoz milyen
    # ellenőrzési mező tartozik.

    eredmeny = eredmeny.drop(
        columns=[
            "_keresesi_szoveg"
        ]
    )

    return (
        eredmeny
        .sort_values(
            "Parameterkürzel"
        )
        .reset_index(
            drop=True
        )
    )


# ============================================================================
# 15. EREDMÉNYEK KIÍRÁSA
# ============================================================================


def eredmenyek_kiirasa(
    allomasok: pd.DataFrame,
    parameterek: pd.DataFrame,
) -> None:
    """
    Kiírja a következő állomásválasztási lépéshez szükséges
    információkat.
    """

    print()
    print("=" * 110)
    print("GEOSPHERE AUSTRIA — 2010–2025 STATION CANDIDATE-EK")
    print("=" * 110)

    print(
        f"Jelöltek száma: {len(allomasok)}"
    )

    print()

    if allomasok.empty:

        print(
            "Nincs állomás a jelenlegi szűrési feltételekkel."
        )

    else:

        print(
            allomasok[
                [
                    "station_id",
                    "station_name",
                    "state",
                    "latitude",
                    "longitude",
                    "elevation_m",
                    "elevation_band",
                    "nearest_era5_grid_id",
                    "nearest_era5_distance_km",
                    "valid_from",
                    "valid_to",
                ]
            ].to_string(
                index=False
            )
        )

        print()
        print(
            "Magassági kategóriák:"
        )

        print(
            allomasok[
                "elevation_band"
            ]
            .value_counts()
            .reindex(
                [
                    "low",
                    "mid",
                    "high",
                ],
                fill_value=0,
            )
            .to_string()
        )

        print()
        print(
            "Bundesland szerint:"
        )

        print(
            allomasok[
                "state"
            ]
            .value_counts()
            .to_string()
        )

    print()
    print("=" * 110)
    print("HŐMÉRSÉKLET / CSAPADÉK PARAMÉTERJELÖLTEK")
    print("=" * 110)

    print(
        f"Találatok: {len(parameterek)}"
    )

    print()

    print(
        parameterek[
            [
                "Parameterkürzel",
                "Kurzbeschreibung",
                "Beschreibung",
                "Einheit",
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
    Elkészíti az Austria candidate metadata állományokat.
    """

    print("=" * 110)

    print(
        "GEOSPHERE AUSTRIA ÁLLOMÁSJELÖLTEK ELŐKÉSZÍTÉSE"
    )

    print("=" * 110)

    KIMENET_KONYVTAR.mkdir(
        parents=True,
        exist_ok=True,
    )

    print()
    print(
        "Station metadata betöltése..."
    )

    allomas_metaadat = (
        allomasok_betoltese()
    )

    print(
        f"Teljes station registry: "
        f"{len(allomas_metaadat):,}"
    )

    print(
        "2010–2025 + földrajzi + ERA5-távolság "
        "szűrés..."
    )

    allomas_jeloltek = (
        allomas_jeloltek_keszitese(
            allomas_metaadat
        )
    )

    print()
    print(
        "Parameter metadata betöltése..."
    )

    parameter_metaadat = (
        parameterek_betoltese()
    )

    print(
        f"Teljes parameter registry: "
        f"{len(parameter_metaadat):,}"
    )

    relevans_parameterek = (
        relevans_parameterek_keresese(
            parameter_metaadat
        )
    )

    allomas_jeloltek.to_csv(
        ALLOMAS_KIMENET,
        index=False,
        date_format="%Y-%m-%dT%H:%M:%SZ",
    )

    relevans_parameterek.to_csv(
        PARAMETER_KIMENET,
        index=False,
    )

    eredmenyek_kiirasa(
        allomasok=allomas_jeloltek,
        parameterek=relevans_parameterek,
    )

    print()
    print("=" * 110)
    print("MENTETT FÁJLOK")
    print("=" * 110)

    print(
        ALLOMAS_KIMENET
    )

    print(
        PARAMETER_KIMENET
    )

    print()

    print(
        "AUSTRIA CANDIDATE METAADATA ELŐKÉSZÍTÉS BEFEJEZVE ✅"
    )


if __name__ == "__main__":
    main()