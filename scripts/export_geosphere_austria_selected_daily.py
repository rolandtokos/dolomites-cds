"""
GeoSphere Austria kiválasztott állomások napi exportja
======================================================

Cél
---
A GeoSphere Austria `klima-v2-1h` órás cache-ből előállítani
a kiválasztott osztrák referenciaállomások 2010–2025 közötti
napi állományát.

Kiválasztott állomások
----------------------
PRIMARY:

    55   Lienz
         661 m

    130  Sillian
         1081.4 m

SENSITIVITY:

    185  St. Jakob im Defereggental
         1383 m

BACKUP, jelenleg nem exportáljuk:

    19   Dellach
         628.2 m

Miért ezt a három állomást használjuk?
--------------------------------------
Lienz:
    - kiváló coverage;
    - közel a study ERA5 gridhez;
    - alacsonyabb magassági referencia.

Sillian:
    - kiváló coverage;
    - mindössze ~5.8 km-re van a hozzárendelt ERA5 gridponttól;
    - középmagas referencia.

St. Jakob:
    - továbbra is nagyon jó coverage;
    - 1383 m-es magasságával növeli az orográfiai kontrasztot;
    - sensitivity állomásként használjuk.

Napi aggregáció
---------------
A projekt ERA5 Silver rétegéhez igazodva minden nap:

    00:00 UTC
        ...
    23:00 UTC

óráit használjuk.

Hőmérséklet
------------
Az órás:

    tl

változóból:

    Tmin  = napi minimum
    Tmean = napi átlag
    Tmax  = napi maximum

Csak akkor készítünk napi hőmérsékleti értéket, ha az adott
UTC napon mind a 24 órához quality-checked `tl` adat áll
rendelkezésre.

Csapadék
--------
Az órás:

    rr

értékeket napi összeggé aggregáljuk.

Csak akkor készítünk napi csapadékértéket, ha az adott UTC
napon mind a 24 órához quality-checked `rr` adat áll
rendelkezésre.

Elfogadott quality flag-ek
--------------------------
    10
    11
    12
    20
    21
    22

A 0 érték:

    ungeprüfte Daten

ezért nem használjuk a validáció napi aggregációjában.

FONTOS
------
A hiányos napokat NEM dobjuk el.

A teljes 2010–2025 naptárt megtartjuk, és az adott napi
meteorológiai változó NaN lesz, ha nincs meg mind a 24
ellenőrzött órás érték.

Így:

    - a coverage explicit marad;
    - nincs időbeli szelekció elrejtve;
    - a későbbi ERA5 illesztés egyszerű és reprodukálható.

Kimenetek
---------
data/processed/stations/austria/

    geosphere_selected_daily_2010_2025.csv

    geosphere_selected_daily_2010_2025.parquet

    geosphere_selected_daily_summary_2010_2025.csv

    geosphere_selected_daily_yearly_coverage_2010_2025.csv
"""

from __future__ import annotations


# ============================================================================
# 1. IMPORTOK
# ============================================================================

from pathlib import Path

import numpy as np
import pandas as pd


# ============================================================================
# 2. IDŐSZAK
# ============================================================================

KEZDO_EV = 2010
ZARO_EV = 2025

KEZDO_DATUM = pd.Timestamp(
    "2010-01-01",
    tz="UTC",
)

ZARO_DATUM = pd.Timestamp(
    "2025-12-31",
    tz="UTC",
)


# ============================================================================
# 3. KIVÁLASZTOTT ÁLLOMÁSOK
# ============================================================================

KIVALASZTOTT_ALLOMASOK = {
    55: {
        "validation_role": "primary",
    },

    130: {
        "validation_role": "primary",
    },

    185: {
        "validation_role": "sensitivity",
    },
}

KIVALASZTOTT_ID_K = set(
    KIVALASZTOTT_ALLOMASOK.keys()
)


# ============================================================================
# 4. QUALITY FLAG-EK
# ============================================================================

ELLENORZOTT_FLAG_EK = {
    10,
    11,
    12,
    20,
    21,
    22,
}


# ============================================================================
# 5. PROJEKTÚTVONALAK
# ============================================================================

PROJEKT_GYOKER = Path(
    __file__
).resolve().parents[1]

CACHE_KONYVTAR = (
    PROJEKT_GYOKER
    / "data"
    / "raw"
    / "stations"
    / "austria"
    / "geosphere_hourly_cache"
)

KANONIKUS_METAADAT_FAJL = (
    PROJEKT_GYOKER
    / "data"
    / "processed"
    / "stations"
    / "austria"
    / "geosphere_hourly_canonical_stations.csv"
)

KIMENET_KONYVTAR = (
    PROJEKT_GYOKER
    / "data"
    / "processed"
    / "stations"
    / "austria"
)

NAPI_CSV_FAJL = (
    KIMENET_KONYVTAR
    / "geosphere_selected_daily_2010_2025.csv"
)

NAPI_PARQUET_FAJL = (
    KIMENET_KONYVTAR
    / "geosphere_selected_daily_2010_2025.parquet"
)

OSSZESITO_FAJL = (
    KIMENET_KONYVTAR
    / "geosphere_selected_daily_summary_2010_2025.csv"
)

EVES_COVERAGE_FAJL = (
    KIMENET_KONYVTAR
    / "geosphere_selected_daily_yearly_coverage_2010_2025.csv"
)


# ============================================================================
# 6. SZÁZALÉKSZÁMÍTÁS
# ============================================================================


def biztonsagos_szazalek(
    szamlalo: int | float,
    nevezo: int | float,
) -> float:
    """
    Biztonságos százalékszámítás.
    """

    if (
        pd.isna(
            nevezo
        )
        or nevezo == 0
    ):

        return float(
            "nan"
        )

    return (
        float(
            szamlalo
        )
        / float(
            nevezo
        )
        * 100.0
    )


# ============================================================================
# 7. METAADAT BETÖLTÉSE
# ============================================================================


def metaadat_betoltese() -> pd.DataFrame:
    """
    Betölti a coverage scan során kiválasztott kanonikus
    GeoSphere állomás-metaadatokat.
    """

    if not KANONIKUS_METAADAT_FAJL.exists():

        raise FileNotFoundError(
            "Nem található a kanonikus GeoSphere station metadata:\n"
            f"{KANONIKUS_METAADAT_FAJL}"
        )

    adat = pd.read_csv(
        KANONIKUS_METAADAT_FAJL
    )

    szukseges = {
        "id",
        "name",
        "state",
        "lat",
        "lon",
        "altitude",
        "elevation_band",
        "nearest_era5_grid_id",
        "nearest_era5_distance_km",
    }

    hianyzo = (
        szukseges
        - set(
            adat.columns
        )
    )

    if hianyzo:

        raise RuntimeError(
            "Hiányzó station metadata oszlopok: "
            f"{sorted(hianyzo)}"
        )

    adat = adat[
        adat[
            "id"
        ].isin(
            KIVALASZTOTT_ID_K
        )
    ].copy()

    megtalalt = set(
        adat[
            "id"
        ]
        .astype(
            int
        )
        .tolist()
    )

    hianyzo_allomasok = (
        KIVALASZTOTT_ID_K
        - megtalalt
    )

    if hianyzo_allomasok:

        raise RuntimeError(
            "A kiválasztott station ID-k közül hiányzik: "
            f"{sorted(hianyzo_allomasok)}"
        )

    adat[
        "validation_role"
    ] = adat[
        "id"
    ].map(
        lambda station_id:
        KIVALASZTOTT_ALLOMASOK[
            int(
                station_id
            )
        ][
            "validation_role"
        ]
    )

    return adat


# ============================================================================
# 8. CACHE BETÖLTÉSE
# ============================================================================


def cache_adatok_betoltese() -> pd.DataFrame:
    """
    A korábbi coverage scan cache fájljaiból betölti csak a
    kiválasztott három állomás 2010–2025 adatait.

    Nincs új hálózati kérés.
    """

    if not CACHE_KONYVTAR.exists():

        raise FileNotFoundError(
            "Nem található a GeoSphere hourly cache:\n"
            f"{CACHE_KONYVTAR}"
        )

    reszek = []

    for ev in range(
        KEZDO_EV,
        ZARO_EV + 1,
    ):

        fajlok = sorted(
            CACHE_KONYVTAR.glob(
                f"{ev}_*.csv"
            )
        )

        if not fajlok:

            raise RuntimeError(
                f"Nincs cache fájl ehhez az évhez: {ev}"
            )

        eves_reszek = []

        for fajl in fajlok:

            tabla = pd.read_csv(
                fajl
            )

            if (
                "station"
                not in tabla.columns
            ):

                raise RuntimeError(
                    f"Hiányzó station oszlop: {fajl}"
                )

            tabla[
                "station"
            ] = pd.to_numeric(
                tabla[
                    "station"
                ],
                errors="coerce",
            )

            tabla = tabla[
                tabla[
                    "station"
                ].isin(
                    KIVALASZTOTT_ID_K
                )
            ].copy()

            if not tabla.empty:

                eves_reszek.append(
                    tabla
                )

        if not eves_reszek:

            raise RuntimeError(
                f"Egyetlen kiválasztott állomás sem található "
                f"a {ev}. évi cache-ben."
            )

        eves = pd.concat(
            eves_reszek,
            ignore_index=True,
        )

        reszek.append(
            eves
        )

    adat = pd.concat(
        reszek,
        ignore_index=True,
    )

    return adat


# ============================================================================
# 9. ÓRÁS ADAT NORMALIZÁLÁSA
# ============================================================================


def oras_adat_normalizalasa(
    adat: pd.DataFrame,
) -> pd.DataFrame:
    """
    Normalizálja és ellenőrzi az órás GeoSphere adatokat.
    """

    szukseges = {
        "time",
        "station",
        "tl",
        "tl_flag",
        "rr",
        "rr_flag",
    }

    hianyzo = (
        szukseges
        - set(
            adat.columns
        )
    )

    if hianyzo:

        raise RuntimeError(
            "Hiányzó GeoSphere hourly oszlopok: "
            f"{sorted(hianyzo)}"
        )

    eredmeny = adat.copy()

    eredmeny[
        "time"
    ] = pd.to_datetime(
        eredmeny[
            "time"
        ],
        utc=True,
        errors="coerce",
    )

    eredmeny[
        "station"
    ] = pd.to_numeric(
        eredmeny[
            "station"
        ],
        errors="coerce",
    ).astype(
        "Int64"
    )

    for oszlop in [
        "tl",
        "tl_flag",
        "rr",
        "rr_flag",
    ]:

        eredmeny[
            oszlop
        ] = pd.to_numeric(
            eredmeny[
                oszlop
            ],
            errors="coerce",
        )

    eredmeny = eredmeny.dropna(
        subset=[
            "time",
            "station",
        ]
    )

    eredmeny = eredmeny[
        (
            eredmeny[
                "time"
            ]
            >= KEZDO_DATUM
        )
        &
        (
            eredmeny[
                "time"
            ]
            < (
                ZARO_DATUM
                + pd.Timedelta(
                    days=1
                )
            )
        )
    ].copy()

    # ----------------------------------------------------------------------
    # Azonos API-adat több cache fájlban is előfordulhat, ha valaki
    # később más batch felosztással újrafuttatta a coverage scant.
    #
    # Az egzakt duplikációkat eltávolítjuk.
    # ----------------------------------------------------------------------

    duplikacio_oszlopok = [
        oszlop
        for oszlop in [
            "time",
            "station",
            "tl",
            "tl_flag",
            "rr",
            "rr_flag",
            "substation",
        ]
        if oszlop in eredmeny.columns
    ]

    eredmeny = eredmeny.drop_duplicates(
        subset=duplikacio_oszlopok
    )

    # ----------------------------------------------------------------------
    # Egy station × UTC timestamp csak egyszer szerepelhet.
    # ----------------------------------------------------------------------

    duplikalt_idopont = (
        eredmeny.duplicated(
            subset=[
                "station",
                "time",
            ],
            keep=False,
        )
    )

    if duplikalt_idopont.any():

        minta = (
            eredmeny.loc[
                duplikalt_idopont,
                [
                    "station",
                    "time",
                    "tl",
                    "tl_flag",
                    "rr",
                    "rr_flag",
                ],
            ]
            .head(
                20
            )
        )

        raise RuntimeError(
            "Nem egyértelmű duplikált station × time rekordok "
            "maradtak a cache-ben.\n\n"
            f"{minta.to_string(index=False)}"
        )

    # ----------------------------------------------------------------------
    # Negatív órás csapadék diagnosztika.
    #
    # A `klima-v2-1h` rr órás csapadékösszeg.
    # Negatív értéket nem alakítunk át automatikusan.
    # ----------------------------------------------------------------------

    negativ_rr = eredmeny[
        eredmeny[
            "rr"
        ]
        < 0
    ]

    if not negativ_rr.empty:

        raise RuntimeError(
            "Negatív órás rr értéket találtunk. "
            "Ezt a napi aggregáció előtt külön meg kell vizsgálni.\n\n"
            + negativ_rr[
                [
                    "time",
                    "station",
                    "rr",
                    "rr_flag",
                ]
            ]
            .head(
                20
            )
            .to_string(
                index=False
            )
        )

    eredmeny = (
        eredmeny
        .sort_values(
            [
                "station",
                "time",
            ]
        )
        .reset_index(
            drop=True
        )
    )

    return eredmeny


# ============================================================================
# 10. TELJES ÓRÁS UTC RÁCS ELŐÁLLÍTÁSA
# ============================================================================


def teljes_oras_racs(
    station_id: int,
) -> pd.DataFrame:
    """
    Egy station teljes 2010–2025 UTC órarácsa.

    Így az API-ból teljesen hiányzó órák is explicit sorokká válnak.
    """

    idopontok = pd.date_range(
        start=KEZDO_DATUM,
        end=(
            ZARO_DATUM
            + pd.Timedelta(
                hours=23
            )
        ),
        freq="h",
        tz="UTC",
    )

    return pd.DataFrame(
        {
            "station": (
                station_id
            ),
            "time": (
                idopontok
            ),
        }
    )


# ============================================================================
# 11. EGY ÁLLOMÁS NAPI AGGREGÁCIÓJA
# ============================================================================


def egy_allomas_napi_aggregacio(
    oras_adat: pd.DataFrame,
    meta_sor: pd.Series,
) -> pd.DataFrame:
    """
    Egy kiválasztott GeoSphere állomás órás adataiból elkészíti
    a teljes 2010–2025 napi UTC idősorát.
    """

    station_id = int(
        meta_sor[
            "id"
        ]
    )

    allomas_adat = oras_adat[
        oras_adat[
            "station"
        ]
        == station_id
    ].copy()

    oras_racs = teljes_oras_racs(
        station_id
    )

    allomas_adat = oras_racs.merge(
        allomas_adat,
        on=[
            "station",
            "time",
        ],
        how="left",
        validate="1:1",
    )

    # ----------------------------------------------------------------------
    # RAW jelenlét.
    # ----------------------------------------------------------------------

    allomas_adat[
        "tl_present"
    ] = allomas_adat[
        "tl"
    ].notna()

    allomas_adat[
        "rr_present"
    ] = allomas_adat[
        "rr"
    ].notna()

    # ----------------------------------------------------------------------
    # QC jelenlét.
    # ----------------------------------------------------------------------

    allomas_adat[
        "tl_qc"
    ] = (
        allomas_adat[
            "tl_present"
        ]
        &
        allomas_adat[
            "tl_flag"
        ].isin(
            ELLENORZOTT_FLAG_EK
        )
    )

    allomas_adat[
        "rr_qc"
    ] = (
        allomas_adat[
            "rr_present"
        ]
        &
        allomas_adat[
            "rr_flag"
        ].isin(
            ELLENORZOTT_FLAG_EK
        )
    )

    # ----------------------------------------------------------------------
    # Csak quality-checked értékek kerülhetnek a napi aggregációba.
    # ----------------------------------------------------------------------

    allomas_adat[
        "tl_qc_value"
    ] = allomas_adat[
        "tl"
    ].where(
        allomas_adat[
            "tl_qc"
        ]
    )

    allomas_adat[
        "rr_qc_value"
    ] = allomas_adat[
        "rr"
    ].where(
        allomas_adat[
            "rr_qc"
        ]
    )

    allomas_adat[
        "date"
    ] = allomas_adat[
        "time"
    ].dt.floor(
        "D"
    )

    # ----------------------------------------------------------------------
    # Napi aggregáció.
    # ----------------------------------------------------------------------

    napi = (
        allomas_adat
        .groupby(
            "date",
            as_index=False,
        )
        .agg(
            temp_raw_hour_count=(
                "tl_present",
                "sum",
            ),

            precip_raw_hour_count=(
                "rr_present",
                "sum",
            ),

            temp_qc_hour_count=(
                "tl_qc",
                "sum",
            ),

            precip_qc_hour_count=(
                "rr_qc",
                "sum",
            ),

            temp_min_candidate_c=(
                "tl_qc_value",
                "min",
            ),

            temp_mean_candidate_c=(
                "tl_qc_value",
                "mean",
            ),

            temp_max_candidate_c=(
                "tl_qc_value",
                "max",
            ),

            precip_candidate_mm=(
                "rr_qc_value",
                "sum",
            ),
        )
    )

    # ----------------------------------------------------------------------
    # STRICT napi értékek.
    #
    # Csak 24 ellenőrzött óra esetén marad meteorológiai érték.
    # ----------------------------------------------------------------------

    teljes_homerseklet = (
        napi[
            "temp_qc_hour_count"
        ]
        == 24
    )

    teljes_csapadek = (
        napi[
            "precip_qc_hour_count"
        ]
        == 24
    )

    napi[
        "temp_min_c"
    ] = napi[
        "temp_min_candidate_c"
    ].where(
        teljes_homerseklet
    )

    napi[
        "temp_mean_c"
    ] = napi[
        "temp_mean_candidate_c"
    ].where(
        teljes_homerseklet
    )

    napi[
        "temp_max_c"
    ] = napi[
        "temp_max_candidate_c"
    ].where(
        teljes_homerseklet
    )

    napi[
        "precip_mm"
    ] = napi[
        "precip_candidate_mm"
    ].where(
        teljes_csapadek
    )

    napi[
        "temp_complete"
    ] = teljes_homerseklet

    napi[
        "precip_complete"
    ] = teljes_csapadek

    napi[
        "joint_complete"
    ] = (
        teljes_homerseklet
        &
        teljes_csapadek
    )

    # ----------------------------------------------------------------------
    # Segéd candidate oszlopok törlése.
    # ----------------------------------------------------------------------

    napi = napi.drop(
        columns=[
            "temp_min_candidate_c",
            "temp_mean_candidate_c",
            "temp_max_candidate_c",
            "precip_candidate_mm",
        ]
    )

    # ----------------------------------------------------------------------
    # Station metadata.
    # ----------------------------------------------------------------------

    napi.insert(
        0,
        "station_id",
        station_id,
    )

    napi.insert(
        1,
        "station_name",
        str(
            meta_sor[
                "name"
            ]
        ),
    )

    napi.insert(
        2,
        "validation_role",
        str(
            meta_sor[
                "validation_role"
            ]
        ),
    )

    napi.insert(
        3,
        "state",
        str(
            meta_sor[
                "state"
            ]
        ),
    )

    napi.insert(
        4,
        "latitude",
        float(
            meta_sor[
                "lat"
            ]
        ),
    )

    napi.insert(
        5,
        "longitude",
        float(
            meta_sor[
                "lon"
            ]
        ),
    )

    napi.insert(
        6,
        "elevation_m",
        float(
            meta_sor[
                "altitude"
            ]
        ),
    )

    napi.insert(
        7,
        "elevation_band",
        str(
            meta_sor[
                "elevation_band"
            ]
        ),
    )

    napi.insert(
        8,
        "nearest_era5_grid_id",
        str(
            meta_sor[
                "nearest_era5_grid_id"
            ]
        ),
    )

    napi.insert(
        9,
        "nearest_era5_distance_km",
        float(
            meta_sor[
                "nearest_era5_distance_km"
            ]
        ),
    )

    napi[
        "year"
    ] = napi[
        "date"
    ].dt.year

    napi[
        "month"
    ] = napi[
        "date"
    ].dt.month

    napi[
        "day"
    ] = napi[
        "date"
    ].dt.day

    # A napi dátum maga UTC napot reprezentál.
    napi[
        "date"
    ] = napi[
        "date"
    ].dt.tz_localize(
        None
    )

    oszlop_sorrend = [
        "station_id",
        "station_name",
        "validation_role",
        "state",
        "latitude",
        "longitude",
        "elevation_m",
        "elevation_band",
        "nearest_era5_grid_id",
        "nearest_era5_distance_km",
        "date",
        "year",
        "month",
        "day",
        "precip_mm",
        "temp_min_c",
        "temp_mean_c",
        "temp_max_c",
        "temp_raw_hour_count",
        "precip_raw_hour_count",
        "temp_qc_hour_count",
        "precip_qc_hour_count",
        "temp_complete",
        "precip_complete",
        "joint_complete",
    ]

    return napi[
        oszlop_sorrend
    ]


# ============================================================================
# 12. ÖSSZES ÁLLOMÁS NAPI EXPORTJA
# ============================================================================


def napi_export(
    oras_adat: pd.DataFrame,
    metaadat: pd.DataFrame,
) -> pd.DataFrame:
    """
    Elkészíti mindhárom kiválasztott station napi állományát.
    """

    reszek = []

    for station_id in [
        55,
        130,
        185,
    ]:

        meta = metaadat[
            metaadat[
                "id"
            ]
            == station_id
        ]

        if len(
            meta
        ) != 1:

            raise RuntimeError(
                f"Nem egyértelmű metadata station={station_id}"
            )

        print()

        print(
            "Napi aggregáció: "
            f"{meta.iloc[0]['name']} "
            f"({station_id})"
        )

        napi = egy_allomas_napi_aggregacio(
            oras_adat=oras_adat,
            meta_sor=meta.iloc[0],
        )

        reszek.append(
            napi
        )

    eredmeny = pd.concat(
        reszek,
        ignore_index=True,
    )

    return (
        eredmeny
        .sort_values(
            [
                "station_id",
                "date",
            ]
        )
        .reset_index(
            drop=True
        )
    )


# ============================================================================
# 13. ÖSSZESÍTŐ
# ============================================================================


def osszesito_keszitese(
    napi: pd.DataFrame,
) -> pd.DataFrame:
    """
    Station szintű 2010–2025 coverage összesítő.
    """

    rekordok = []

    for station_id, adat in napi.groupby(
        "station_id"
    ):

        elso = adat.iloc[0]

        vart_napok = len(
            adat
        )

        temp_napok = int(
            adat[
                "temp_complete"
            ].sum()
        )

        precip_napok = int(
            adat[
                "precip_complete"
            ].sum()
        )

        joint_napok = int(
            adat[
                "joint_complete"
            ].sum()
        )

        rekordok.append(
            {
                "station_id": (
                    int(
                        station_id
                    )
                ),

                "station_name": (
                    elso[
                        "station_name"
                    ]
                ),

                "validation_role": (
                    elso[
                        "validation_role"
                    ]
                ),

                "state": (
                    elso[
                        "state"
                    ]
                ),

                "latitude": (
                    elso[
                        "latitude"
                    ]
                ),

                "longitude": (
                    elso[
                        "longitude"
                    ]
                ),

                "elevation_m": (
                    elso[
                        "elevation_m"
                    ]
                ),

                "elevation_band": (
                    elso[
                        "elevation_band"
                    ]
                ),

                "nearest_era5_grid_id": (
                    elso[
                        "nearest_era5_grid_id"
                    ]
                ),

                "nearest_era5_distance_km": (
                    elso[
                        "nearest_era5_distance_km"
                    ]
                ),

                "expected_days": (
                    vart_napok
                ),

                "temperature_complete_days": (
                    temp_napok
                ),

                "precipitation_complete_days": (
                    precip_napok
                ),

                "joint_complete_days": (
                    joint_napok
                ),

                "temperature_coverage_pct": (
                    biztonsagos_szazalek(
                        temp_napok,
                        vart_napok,
                    )
                ),

                "precipitation_coverage_pct": (
                    biztonsagos_szazalek(
                        precip_napok,
                        vart_napok,
                    )
                ),

                "joint_coverage_pct": (
                    biztonsagos_szazalek(
                        joint_napok,
                        vart_napok,
                    )
                ),
            }
        )

    return pd.DataFrame(
        rekordok
    )


# ============================================================================
# 14. ÉVES COVERAGE
# ============================================================================


def eves_coverage_keszitese(
    napi: pd.DataFrame,
) -> pd.DataFrame:
    """
    Station × year coverage tábla.
    """

    rekordok = []

    for (
        station_id,
        ev,
    ), adat in napi.groupby(
        [
            "station_id",
            "year",
        ]
    ):

        vart_napok = len(
            adat
        )

        temp_napok = int(
            adat[
                "temp_complete"
            ].sum()
        )

        precip_napok = int(
            adat[
                "precip_complete"
            ].sum()
        )

        joint_napok = int(
            adat[
                "joint_complete"
            ].sum()
        )

        rekordok.append(
            {
                "station_id": (
                    int(
                        station_id
                    )
                ),

                "station_name": (
                    adat.iloc[0][
                        "station_name"
                    ]
                ),

                "year": (
                    int(
                        ev
                    )
                ),

                "expected_days": (
                    vart_napok
                ),

                "temperature_complete_days": (
                    temp_napok
                ),

                "precipitation_complete_days": (
                    precip_napok
                ),

                "joint_complete_days": (
                    joint_napok
                ),

                "temperature_coverage_pct": (
                    biztonsagos_szazalek(
                        temp_napok,
                        vart_napok,
                    )
                ),

                "precipitation_coverage_pct": (
                    biztonsagos_szazalek(
                        precip_napok,
                        vart_napok,
                    )
                ),

                "joint_coverage_pct": (
                    biztonsagos_szazalek(
                        joint_napok,
                        vart_napok,
                    )
                ),
            }
        )

    return (
        pd.DataFrame(
            rekordok
        )
        .sort_values(
            [
                "station_id",
                "year",
            ]
        )
        .reset_index(
            drop=True
        )
    )


# ============================================================================
# 15. DIAGNOSZTIKA
# ============================================================================


def eredmenyek_kiirasa(
    napi: pd.DataFrame,
    osszesito: pd.DataFrame,
    eves: pd.DataFrame,
) -> None:
    """
    Kiírja a napi export fő ellenőrzési eredményeit.
    """

    print()
    print("=" * 120)
    print("AUSTRIA SELECTED DAILY — ÖSSZESÍTŐ")
    print("=" * 120)

    print(
        f"Teljes napi sorok: {len(napi):,}"
    )

    print(
        "Várt sorok: "
        f"{3 * 5844:,}"
    )

    duplikalt = int(
        napi.duplicated(
            subset=[
                "station_id",
                "date",
            ]
        ).sum()
    )

    print(
        f"Duplikált station-date: {duplikalt}"
    )

    print()

    print(
        osszesito[
            [
                "station_id",
                "station_name",
                "validation_role",
                "elevation_m",
                "nearest_era5_grid_id",
                "nearest_era5_distance_km",
                "expected_days",
                "temperature_complete_days",
                "precipitation_complete_days",
                "joint_complete_days",
                "temperature_coverage_pct",
                "precipitation_coverage_pct",
                "joint_coverage_pct",
            ]
        ].to_string(
            index=False
        )
    )

    print()
    print("=" * 120)
    print("LEGROSSZABB ÉVES JOINT COVERAGE")
    print("=" * 120)

    legrosszabb_index = (
        eves
        .groupby(
            "station_id"
        )[
            "joint_coverage_pct"
        ]
        .idxmin()
    )

    legrosszabb = (
        eves.loc[
            legrosszabb_index
        ]
        .sort_values(
            "station_id"
        )
    )

    print(
        legrosszabb[
            [
                "station_id",
                "station_name",
                "year",
                "expected_days",
                "joint_complete_days",
                "joint_coverage_pct",
            ]
        ].to_string(
            index=False
        )
    )

    print()

    if (
        len(napi)
        == 3 * 5844
        and duplikalt == 0
    ):

        print(
            "Naptári konzisztencia: RENDBEN ✅"
        )

    else:

        print(
            "Naptári konzisztencia: ELLENŐRIZENDŐ ⚠️"
        )


# ============================================================================
# 16. FŐPROGRAM
# ============================================================================


def main() -> None:
    """
    Lefuttatja a kiválasztott osztrák stationök napi exportját.
    """

    print("=" * 120)

    print(
        "GEOSPHERE AUSTRIA — KIVÁLASZTOTT ÁLLOMÁSOK NAPI EXPORTJA"
    )

    print("=" * 120)

    print()

    print(
        "Station metadata betöltése..."
    )

    metaadat = (
        metaadat_betoltese()
    )

    print(
        metaadat[
            [
                "id",
                "name",
                "validation_role",
                "altitude",
                "nearest_era5_grid_id",
                "nearest_era5_distance_km",
            ]
        ].to_string(
            index=False
        )
    )

    print()

    print(
        "Órás adatok betöltése a meglévő cache-ből..."
    )

    oras_adat = (
        cache_adatok_betoltese()
    )

    print(
        f"Cache-ből kiválasztott nyers sorok: "
        f"{len(oras_adat):,}"
    )

    print()

    print(
        "Órás adatok normalizálása..."
    )

    oras_adat = (
        oras_adat_normalizalasa(
            oras_adat
        )
    )

    print(
        f"Normalizált órás sorok: "
        f"{len(oras_adat):,}"
    )

    print()

    print(
        "UTC napi aggregáció..."
    )

    napi = napi_export(
        oras_adat=oras_adat,
        metaadat=metaadat,
    )

    osszesito = (
        osszesito_keszitese(
            napi
        )
    )

    eves = (
        eves_coverage_keszitese(
            napi
        )
    )

    KIMENET_KONYVTAR.mkdir(
        parents=True,
        exist_ok=True,
    )

    napi.to_csv(
        NAPI_CSV_FAJL,
        index=False,
    )

    napi.to_parquet(
        NAPI_PARQUET_FAJL,
        index=False,
    )

    osszesito.to_csv(
        OSSZESITO_FAJL,
        index=False,
    )

    eves.to_csv(
        EVES_COVERAGE_FAJL,
        index=False,
    )

    eredmenyek_kiirasa(
        napi=napi,
        osszesito=osszesito,
        eves=eves,
    )

    print()
    print("=" * 120)
    print("MENTETT FÁJLOK")
    print("=" * 120)

    print(
        NAPI_CSV_FAJL
    )

    print(
        NAPI_PARQUET_FAJL
    )

    print(
        OSSZESITO_FAJL
    )

    print(
        EVES_COVERAGE_FAJL
    )

    print()

    print(
        "AUSTRIA DAILY EXPORT BEFEJEZVE ✅"
    )


if __name__ == "__main__":
    main()