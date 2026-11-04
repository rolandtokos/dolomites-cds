"""
GeoSphere Austria órás állomás-coverage vizsgálat
==================================================

Cél
---
A `klima-v2-1h` GeoSphere Austria órás állomási datasetből
megvizsgálni, hogy a Dolomitok környezetében található
állomások mennyire teljesek a 2010–2025 validációs időszakban.

A korábbi metadata-inspekcióból már ismert:

    tl
        2 m léghőmérséklet, órás mérési érték

    tl_flag
        tl quality flag

    rr
        órás csapadékösszeg [mm]

    rr_flag
        rr quality flag

Miért órás adatok?
------------------
A projekt ERA5 Silver napi aggregációja UTC naptári napokon:

    00:00–23:00 UTC

alapul.

Az órás GeoSphere adatokból ugyanilyen definícióval készíthetünk
később napi:

    Tmin
    Tmean
    Tmax
    precipitation

értékeket.

Kanonikus állomássorozat
------------------------
Ugyanazon fizikai állomáshoz több station ID is tartozhat.

Ha rendelkezésre áll COMBINED sorozat:

    azt használjuk.

Ha nincs COMBINED:

    az önálló INDIVIDUAL sorozatot használjuk.

A fizikai állomást NEM név alapján azonosítjuk, mert például:

    St.Jakob im Defereggental
    St. Jakob im Defereggental

ugyanazt a helyet jelentheti.

Ezért a kulcs alapja:

    latitude
    longitude
    altitude

Quality flag
------------
Quality-checked flag-eknek tekintjük:

    10
    11
    12
    20
    21
    22

A 0 érték:

    ungeprüfte Daten

tehát külön számoljuk.

A coverage scan kétféle rendelkezésre állást mér:

RAW:
    az adat numerikusan jelen van;

QC:
    az adat jelen van ÉS quality-checked flag tartozik hozzá.

Napi teljesség
--------------
Egy nap strict complete, ha mind a 24 UTC órában rendelkezésre áll:

    tl

illetve külön:

    rr

A közös strict naphoz:

    24 tl
    ÉS
    24 rr

szükséges.

A későbbi napi validációhoz ez adja a legtisztább összehasonlítást.

API stratégia
-------------
Évenként kérjük le az adatokat.

Egy kérésben legfeljebb két állomás szerepel.

Ez csökkenti:

    - a request-size limit kockázatát;
    - a memóriaigényt;
    - az újraletöltési költséget.

Minden API-válasz cache-be kerül.

Kimenetek
---------
data/raw/stations/austria/geosphere_hourly_cache/

data/processed/stations/austria/
    geosphere_hourly_canonical_stations.csv
    geosphere_hourly_coverage_yearly_2010_2025.csv
    geosphere_hourly_coverage_2010_2025.csv
"""

from __future__ import annotations


# ============================================================================
# 1. IMPORTOK
# ============================================================================

import math
import time
from io import StringIO
from pathlib import Path

import numpy as np
import pandas as pd
import requests


# ============================================================================
# 2. API
# ============================================================================

API_URL = (
    "https://dataset.api.hub.geosphere.at/"
    "v1/station/historical/klima-v2-1h"
)

PARAMETEREK = [
    "tl",
    "tl_flag",
    "rr",
    "rr_flag",
]

KEZDO_EV = 2010
ZARO_EV = 2025

# Egyszerre maximum két station.
ALLOMAS_BATCH_MERET = 2

# 5 request / sec a hivatalos limit.
# 0.4 másodperccel biztonságosan ez alatt maradunk.
KERES_KOZTI_VARAKOZAS_MASODPERC = 0.4

HTTP_TIMEOUT_MASODPERC = 120

MAX_PROBALKOZAS = 4


# ============================================================================
# 3. QUALITY FLAG-EK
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
# 4. PROJEKTÚTVONALAK
# ============================================================================

PROJEKT_GYOKER = Path(
    __file__
).resolve().parents[1]

ALLOMAS_JELOLT_FAJL = (
    PROJEKT_GYOKER
    / "data"
    / "processed"
    / "stations"
    / "austria"
    / "geosphere_hourly_station_candidates.csv"
)

CACHE_KONYVTAR = (
    PROJEKT_GYOKER
    / "data"
    / "raw"
    / "stations"
    / "austria"
    / "geosphere_hourly_cache"
)

KIMENET_KONYVTAR = (
    PROJEKT_GYOKER
    / "data"
    / "processed"
    / "stations"
    / "austria"
)

KANONIKUS_ALLOMAS_FAJL = (
    KIMENET_KONYVTAR
    / "geosphere_hourly_canonical_stations.csv"
)

EVES_COVERAGE_FAJL = (
    KIMENET_KONYVTAR
    / "geosphere_hourly_coverage_yearly_2010_2025.csv"
)

OSSZES_COVERAGE_FAJL = (
    KIMENET_KONYVTAR
    / "geosphere_hourly_coverage_2010_2025.csv"
)


# ============================================================================
# 5. ÁLTALÁNOS SEGÉDFÜGGVÉNYEK
# ============================================================================


def biztonsagos_szazalek(
    szamlalo: int | float,
    nevezo: int | float,
) -> float:
    """
    Biztonságos százalékszámítás.
    """

    if (
        pd.isna(nevezo)
        or nevezo == 0
    ):

        return float(
            "nan"
        )

    return (
        float(szamlalo)
        / float(nevezo)
        * 100.0
    )


def varhato_orak_szama(
    ev: int,
) -> int:
    """
    Megadja az adott UTC naptári év várható óráinak számát.

    Normál év:
        8760

    Szökőév:
        8784
    """

    kezdet = pd.Timestamp(
        year=ev,
        month=1,
        day=1,
        tz="UTC",
    )

    veg = pd.Timestamp(
        year=ev + 1,
        month=1,
        day=1,
        tz="UTC",
    )

    return int(
        (
            veg
            - kezdet
        ).total_seconds()
        / 3600
    )


def varhato_napok_szama(
    ev: int,
) -> int:
    """
    Megadja az év napjainak számát.
    """

    return (
        varhato_orak_szama(
            ev
        )
        // 24
    )


# ============================================================================
# 6. STATION METADATA BETÖLTÉSE
# ============================================================================


def allomas_jeloltek_betoltese() -> pd.DataFrame:
    """
    Betölti a korábban előállított GeoSphere hourly candidate listát.
    """

    if not ALLOMAS_JELOLT_FAJL.exists():

        raise FileNotFoundError(
            "Nem található az Austria hourly candidate fájl:\n"
            f"{ALLOMAS_JELOLT_FAJL}"
        )

    adat = pd.read_csv(
        ALLOMAS_JELOLT_FAJL
    )

    szukseges = {
        "id",
        "type",
        "name",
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
            "Hiányzó station candidate oszlopok: "
            f"{sorted(hianyzo)}"
        )

    return adat


# ============================================================================
# 7. FIZIKAI ÁLLOMÁSKULCS
# ============================================================================


def fizikai_allomas_kulcs(
    sor: pd.Series,
) -> str:
    """
    Fizikai állomást azonosító kulcs.

    Szándékosan nem használ station nevet.

    A GeoSphere metadata ugyanazt a fizikai állomást COMBINED és
    INDIVIDUAL sorozatként kissé eltérő névvel is tartalmazhatja.

    A koordinátát 5 tizedesre, a magasságot 1 tizedesre kerekítjük.
    """

    return (
        f"{float(sor['lat']):.5f}|"
        f"{float(sor['lon']):.5f}|"
        f"{float(sor['altitude']):.1f}"
    )


# ============================================================================
# 8. KANONIKUS SOROZAT KIVÁLASZTÁSA
# ============================================================================


def kanonikus_allomasok_kivalasztasa(
    jeloltek: pd.DataFrame,
) -> pd.DataFrame:
    """
    Fizikai állomásonként egyetlen station ID-t választ.

    Prioritás:

    1. COMBINED
    2. ha nincs COMBINED, az önálló INDIVIDUAL sorozat

    Ha több azonos prioritású sor maradna, a legrégebbi valid_from,
    majd a kisebb station ID nyer.
    """

    adat = jeloltek.copy()

    adat[
        "physical_station_key"
    ] = adat.apply(
        fizikai_allomas_kulcs,
        axis=1,
    )

    adat[
        "_tipus_prioritas"
    ] = np.where(
        adat[
            "type"
        ].astype(
            str
        ).str.upper()
        == "COMBINED",
        0,
        1,
    )

    if (
        "valid_from"
        in adat.columns
    ):

        adat[
            "_valid_from_dt"
        ] = pd.to_datetime(
            adat[
                "valid_from"
            ],
            utc=True,
            errors="coerce",
        )

    else:

        adat[
            "_valid_from_dt"
        ] = pd.NaT

    adat = adat.sort_values(
        [
            "physical_station_key",
            "_tipus_prioritas",
            "_valid_from_dt",
            "id",
        ],
        na_position="last",
    )

    kanonikus = (
        adat
        .groupby(
            "physical_station_key",
            as_index=False,
        )
        .first()
    )

    kanonikus = kanonikus.drop(
        columns=[
            "_tipus_prioritas",
            "_valid_from_dt",
        ],
        errors="ignore",
    )

    kanonikus = (
        kanonikus
        .sort_values(
            [
                "nearest_era5_distance_km",
                "altitude",
            ]
        )
        .reset_index(
            drop=True
        )
    )

    return kanonikus


# ============================================================================
# 9. BATCH-EK
# ============================================================================


def batch_lista(
    ertekek: list[int],
    meret: int,
) -> list[list[int]]:
    """
    Egy listát fix méretű részekre bont.
    """

    return [
        ertekek[
            index:
            index + meret
        ]
        for index in range(
            0,
            len(ertekek),
            meret,
        )
    ]


# ============================================================================
# 10. CACHE FÁJLNÉV
# ============================================================================


def cache_fajl_utvonala(
    ev: int,
    station_id_k: list[int],
) -> Path:
    """
    Egy year × station batch cache fájlneve.
    """

    id_resz = "-".join(
        str(
            station_id
        )
        for station_id
        in station_id_k
    )

    return (
        CACHE_KONYVTAR
        / f"{ev}_{id_resz}.csv"
    )


# ============================================================================
# 11. API LEKÉRÉS
# ============================================================================


def eves_batch_lekerese(
    session: requests.Session,
    ev: int,
    station_id_k: list[int],
) -> pd.DataFrame:
    """
    Egy teljes naptári év órás tl / rr adatát lekéri maximum
    két GeoSphere állomásra.

    A GeoSphere `end` paraméter a próbalekérés alapján inkluzívnak
    viselkedik, ezért:

        YYYY-01-01 00:00
        ->
        YYYY-12-31 23:00

    intervallumot kérünk.
    """

    cache_fajl = cache_fajl_utvonala(
        ev,
        station_id_k,
    )

    if cache_fajl.exists():

        return pd.read_csv(
            cache_fajl
        )

    parameterek = {
        "parameters": ",".join(
            PARAMETEREK
        ),

        "station_ids": ",".join(
            str(
                station_id
            )
            for station_id
            in station_id_k
        ),

        "start": (
            f"{ev}-01-01T00:00"
        ),

        "end": (
            f"{ev}-12-31T23:00"
        ),

        "output_format": "csv",
    }

    utolso_hiba: Exception | None = None

    for probalkozas in range(
        1,
        MAX_PROBALKOZAS + 1,
    ):

        try:

            valasz = session.get(
                API_URL,
                params=parameterek,
                timeout=HTTP_TIMEOUT_MASODPERC,
            )

            if (
                valasz.status_code
                == 429
            ):

                reset = valasz.headers.get(
                    "ratelimit-reset"
                )

                if (
                    reset is not None
                    and str(
                        reset
                    ).isdigit()
                ):

                    varakozas = max(
                        float(reset),
                        2.0,
                    )

                else:

                    varakozas = (
                        5.0
                        * probalkozas
                    )

                print(
                    "  API rate limit; "
                    f"várakozás: {varakozas:.1f} s"
                )

                time.sleep(
                    varakozas
                )

                continue

            valasz.raise_for_status()

            szoveg = valasz.text

            tabla = pd.read_csv(
                StringIO(
                    szoveg
                )
            )

            cache_fajl.write_text(
                szoveg,
                encoding="utf-8",
            )

            datapoint_count = (
                valasz.headers.get(
                    "datapoint-count"
                )
            )

            print(
                f"  {ev} | "
                f"station={station_id_k} | "
                f"sor={len(tabla):,} | "
                f"datapoint-count={datapoint_count}"
            )

            time.sleep(
                KERES_KOZTI_VARAKOZAS_MASODPERC
            )

            return tabla

        except Exception as hiba:

            utolso_hiba = hiba

            print(
                f"  Hiba ({probalkozas}/{MAX_PROBALKOZAS}): "
                f"{hiba}"
            )

            if (
                probalkozas
                < MAX_PROBALKOZAS
            ):

                time.sleep(
                    2.0
                    * probalkozas
                )

    raise RuntimeError(
        f"Sikertelen GeoSphere lekérés: "
        f"év={ev}, station={station_id_k}"
    ) from utolso_hiba


# ============================================================================
# 12. API TÁBLA NORMALIZÁLÁSA
# ============================================================================


def api_tabla_normalizalasa(
    tabla: pd.DataFrame,
) -> pd.DataFrame:
    """
    Normalizálja az API órás táblát.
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
            tabla.columns
        )
    )

    if hianyzo:

        raise RuntimeError(
            "Hiányzó GeoSphere API oszlopok: "
            f"{sorted(hianyzo)}"
        )

    eredmeny = tabla.copy()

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
        "rr",
        "tl_flag",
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

    return eredmeny


# ============================================================================
# 13. EGY STATION × YEAR COVERAGE
# ============================================================================


def egy_allomas_ev_coverage(
    adat: pd.DataFrame,
    station_id: int,
    ev: int,
) -> dict:
    """
    Egy station × year kombináció órás és strict napi coverage
    metrikáit számítja.
    """

    station_adat = adat[
        adat[
            "station"
        ]
        == station_id
    ].copy()

    vart_orak = (
        varhato_orak_szama(
            ev
        )
    )

    vart_napok = (
        varhato_napok_szama(
            ev
        )
    )

    if station_adat.empty:

        return {
            "station_id": station_id,
            "year": ev,
            "expected_hours": vart_orak,
            "returned_rows": 0,
            "unique_hours": 0,

            "tl_present_hours": 0,
            "rr_present_hours": 0,

            "tl_qc_hours": 0,
            "rr_qc_hours": 0,

            "joint_qc_hours": 0,

            "expected_days": vart_napok,

            "tl_complete_days": 0,
            "rr_complete_days": 0,
            "joint_complete_days": 0,

            "tl_qc_complete_days": 0,
            "rr_qc_complete_days": 0,
            "joint_qc_complete_days": 0,

            "unverified_tl_hours": 0,
            "unverified_rr_hours": 0,
        }

    if station_adat[
        "time"
    ].duplicated().any():

        duplikalt = int(
            station_adat[
                "time"
            ].duplicated().sum()
        )

        raise RuntimeError(
            f"Duplikált timestamp: "
            f"station={station_id}, év={ev}, "
            f"darab={duplikalt}"
        )

    station_adat[
        "tl_present"
    ] = station_adat[
        "tl"
    ].notna()

    station_adat[
        "rr_present"
    ] = station_adat[
        "rr"
    ].notna()

    station_adat[
        "tl_qc"
    ] = (
        station_adat[
            "tl_present"
        ]
        &
        station_adat[
            "tl_flag"
        ].isin(
            ELLENORZOTT_FLAG_EK
        )
    )

    station_adat[
        "rr_qc"
    ] = (
        station_adat[
            "rr_present"
        ]
        &
        station_adat[
            "rr_flag"
        ].isin(
            ELLENORZOTT_FLAG_EK
        )
    )

    station_adat[
        "joint_qc"
    ] = (
        station_adat[
            "tl_qc"
        ]
        &
        station_adat[
            "rr_qc"
        ]
    )

    station_adat[
        "date"
    ] = station_adat[
        "time"
    ].dt.floor(
        "D"
    )

    napi = (
        station_adat
        .groupby(
            "date"
        )
        .agg(
            hour_rows=(
                "time",
                "size",
            ),

            tl_present_hours=(
                "tl_present",
                "sum",
            ),

            rr_present_hours=(
                "rr_present",
                "sum",
            ),

            tl_qc_hours=(
                "tl_qc",
                "sum",
            ),

            rr_qc_hours=(
                "rr_qc",
                "sum",
            ),

            joint_qc_hours=(
                "joint_qc",
                "sum",
            ),
        )
    )

    tl_complete_days = int(
        (
            napi[
                "tl_present_hours"
            ]
            == 24
        ).sum()
    )

    rr_complete_days = int(
        (
            napi[
                "rr_present_hours"
            ]
            == 24
        ).sum()
    )

    joint_complete_days = int(
        (
            (
                napi[
                    "tl_present_hours"
                ]
                == 24
            )
            &
            (
                napi[
                    "rr_present_hours"
                ]
                == 24
            )
        ).sum()
    )

    tl_qc_complete_days = int(
        (
            napi[
                "tl_qc_hours"
            ]
            == 24
        ).sum()
    )

    rr_qc_complete_days = int(
        (
            napi[
                "rr_qc_hours"
            ]
            == 24
        ).sum()
    )

    joint_qc_complete_days = int(
        (
            napi[
                "joint_qc_hours"
            ]
            == 24
        ).sum()
    )

    return {
        "station_id": (
            station_id
        ),

        "year": (
            ev
        ),

        "expected_hours": (
            vart_orak
        ),

        "returned_rows": int(
            len(
                station_adat
            )
        ),

        "unique_hours": int(
            station_adat[
                "time"
            ].nunique()
        ),

        "tl_present_hours": int(
            station_adat[
                "tl_present"
            ].sum()
        ),

        "rr_present_hours": int(
            station_adat[
                "rr_present"
            ].sum()
        ),

        "tl_qc_hours": int(
            station_adat[
                "tl_qc"
            ].sum()
        ),

        "rr_qc_hours": int(
            station_adat[
                "rr_qc"
            ].sum()
        ),

        "joint_qc_hours": int(
            station_adat[
                "joint_qc"
            ].sum()
        ),

        "expected_days": (
            vart_napok
        ),

        "tl_complete_days": (
            tl_complete_days
        ),

        "rr_complete_days": (
            rr_complete_days
        ),

        "joint_complete_days": (
            joint_complete_days
        ),

        "tl_qc_complete_days": (
            tl_qc_complete_days
        ),

        "rr_qc_complete_days": (
            rr_qc_complete_days
        ),

        "joint_qc_complete_days": (
            joint_qc_complete_days
        ),

        "unverified_tl_hours": int(
            (
                station_adat[
                    "tl_present"
                ]
                &
                (
                    station_adat[
                        "tl_flag"
                    ]
                    == 0
                )
            ).sum()
        ),

        "unverified_rr_hours": int(
            (
                station_adat[
                    "rr_present"
                ]
                &
                (
                    station_adat[
                        "rr_flag"
                    ]
                    == 0
                )
            ).sum()
        ),
    }


# ============================================================================
# 14. TELJES COVERAGE SCAN
# ============================================================================


def coverage_scan(
    allomasok: pd.DataFrame,
) -> pd.DataFrame:
    """
    Lefuttatja a teljes 2010–2025 coverage scant.
    """

    station_id_k = [
        int(
            station_id
        )
        for station_id
        in allomasok[
            "id"
        ].tolist()
    ]

    batchek = batch_lista(
        station_id_k,
        ALLOMAS_BATCH_MERET,
    )

    session = requests.Session()

    session.headers.update(
        {
            "User-Agent": (
                "dolomites-weather-thesis-2026/"
                "geosphere-hourly-coverage"
            )
        }
    )

    rekordok = []

    for ev in range(
        KEZDO_EV,
        ZARO_EV + 1,
    ):

        print()
        print("=" * 100)
        print(f"ÉV: {ev}")
        print("=" * 100)

        for batch in batchek:

            tabla = eves_batch_lekerese(
                session=session,
                ev=ev,
                station_id_k=batch,
            )

            tabla = (
                api_tabla_normalizalasa(
                    tabla
                )
            )

            for station_id in batch:

                rekordok.append(
                    egy_allomas_ev_coverage(
                        adat=tabla,
                        station_id=station_id,
                        ev=ev,
                    )
                )

    return pd.DataFrame(
        rekordok
    )


# ============================================================================
# 15. TELJES 2010–2025 ÖSSZESÍTÉS
# ============================================================================


def teljes_coverage_osszesites(
    eves: pd.DataFrame,
    allomasok: pd.DataFrame,
) -> pd.DataFrame:
    """
    Station szinten összesíti az éves coverage eredményeket.
    """

    osszegzendo = [
        "expected_hours",
        "returned_rows",
        "unique_hours",
        "tl_present_hours",
        "rr_present_hours",
        "tl_qc_hours",
        "rr_qc_hours",
        "joint_qc_hours",
        "expected_days",
        "tl_complete_days",
        "rr_complete_days",
        "joint_complete_days",
        "tl_qc_complete_days",
        "rr_qc_complete_days",
        "joint_qc_complete_days",
        "unverified_tl_hours",
        "unverified_rr_hours",
    ]

    osszes = (
        eves
        .groupby(
            "station_id",
            as_index=False,
        )[
            osszegzendo
        ]
        .sum()
    )

    meta = allomasok.rename(
        columns={
            "id": "station_id",
            "name": "station_name",
            "altitude": "elevation_m",
        }
    ).copy()

    meta_oszlopok = [
        "station_id",
        "type",
        "station_name",
        "state",
        "lat",
        "lon",
        "elevation_m",
        "elevation_band",
        "nearest_era5_grid_id",
        "nearest_era5_distance_km",
    ]

    meta_oszlopok = [
        oszlop
        for oszlop in meta_oszlopok
        if oszlop in meta.columns
    ]

    eredmeny = meta[
        meta_oszlopok
    ].merge(
        osszes,
        on="station_id",
        how="left",
        validate="1:1",
    )

    eredmeny[
        "tl_hourly_coverage_pct"
    ] = (
        eredmeny.apply(
            lambda sor:
            biztonsagos_szazalek(
                sor[
                    "tl_present_hours"
                ],
                sor[
                    "expected_hours"
                ],
            ),
            axis=1,
        )
    )

    eredmeny[
        "rr_hourly_coverage_pct"
    ] = (
        eredmeny.apply(
            lambda sor:
            biztonsagos_szazalek(
                sor[
                    "rr_present_hours"
                ],
                sor[
                    "expected_hours"
                ],
            ),
            axis=1,
        )
    )

    eredmeny[
        "tl_qc_hourly_coverage_pct"
    ] = (
        eredmeny.apply(
            lambda sor:
            biztonsagos_szazalek(
                sor[
                    "tl_qc_hours"
                ],
                sor[
                    "expected_hours"
                ],
            ),
            axis=1,
        )
    )

    eredmeny[
        "rr_qc_hourly_coverage_pct"
    ] = (
        eredmeny.apply(
            lambda sor:
            biztonsagos_szazalek(
                sor[
                    "rr_qc_hours"
                ],
                sor[
                    "expected_hours"
                ],
            ),
            axis=1,
        )
    )

    eredmeny[
        "joint_qc_hourly_coverage_pct"
    ] = (
        eredmeny.apply(
            lambda sor:
            biztonsagos_szazalek(
                sor[
                    "joint_qc_hours"
                ],
                sor[
                    "expected_hours"
                ],
            ),
            axis=1,
        )
    )

    eredmeny[
        "tl_complete_days_pct"
    ] = (
        eredmeny.apply(
            lambda sor:
            biztonsagos_szazalek(
                sor[
                    "tl_complete_days"
                ],
                sor[
                    "expected_days"
                ],
            ),
            axis=1,
        )
    )

    eredmeny[
        "rr_complete_days_pct"
    ] = (
        eredmeny.apply(
            lambda sor:
            biztonsagos_szazalek(
                sor[
                    "rr_complete_days"
                ],
                sor[
                    "expected_days"
                ],
            ),
            axis=1,
        )
    )

    eredmeny[
        "joint_complete_days_pct"
    ] = (
        eredmeny.apply(
            lambda sor:
            biztonsagos_szazalek(
                sor[
                    "joint_complete_days"
                ],
                sor[
                    "expected_days"
                ],
            ),
            axis=1,
        )
    )

    eredmeny[
        "joint_qc_complete_days_pct"
    ] = (
        eredmeny.apply(
            lambda sor:
            biztonsagos_szazalek(
                sor[
                    "joint_qc_complete_days"
                ],
                sor[
                    "expected_days"
                ],
            ),
            axis=1,
        )
    )

    # Éves minimum strict QC joint coverage.
    eves_tmp = eves.copy()

    eves_tmp[
        "joint_qc_complete_days_pct"
    ] = eves_tmp.apply(
        lambda sor:
        biztonsagos_szazalek(
            sor[
                "joint_qc_complete_days"
            ],
            sor[
                "expected_days"
            ],
        ),
        axis=1,
    )

    minimumok = (
        eves_tmp
        .groupby(
            "station_id",
            as_index=False,
        )
        .agg(
            min_annual_joint_qc_complete_days_pct=(
                "joint_qc_complete_days_pct",
                "min",
            )
        )
    )

    eredmeny = eredmeny.merge(
        minimumok,
        on="station_id",
        how="left",
        validate="1:1",
    )

    return (
        eredmeny
        .sort_values(
            [
                "joint_qc_complete_days_pct",
                "nearest_era5_distance_km",
            ],
            ascending=[
                False,
                True,
            ],
        )
        .reset_index(
            drop=True
        )
    )


# ============================================================================
# 16. EREDMÉNYEK KIÍRÁSA
# ============================================================================


def eredmenyek_kiirasa(
    allomasok: pd.DataFrame,
    coverage: pd.DataFrame,
) -> None:
    """
    Kiírja a végső station-selection szempontjából fontos táblát.
    """

    print()
    print("=" * 120)
    print("KANONIKUS GEOSPHERE ÁLLOMÁSOK")
    print("=" * 120)

    megjelenitendo = [
        oszlop
        for oszlop in [
            "id",
            "type",
            "name",
            "state",
            "altitude",
            "elevation_band",
            "nearest_era5_grid_id",
            "nearest_era5_distance_km",
        ]
        if oszlop in allomasok.columns
    ]

    print(
        allomasok[
            megjelenitendo
        ].to_string(
            index=False
        )
    )

    print()
    print("=" * 120)
    print("GEOSPHERE AUSTRIA 2010–2025 COVERAGE")
    print("=" * 120)

    oszlopok = [
        "station_id",
        "station_name",
        "type",
        "elevation_m",
        "elevation_band",
        "nearest_era5_distance_km",
        "tl_qc_hourly_coverage_pct",
        "rr_qc_hourly_coverage_pct",
        "joint_qc_hourly_coverage_pct",
        "joint_qc_complete_days_pct",
        "min_annual_joint_qc_complete_days_pct",
        "unverified_tl_hours",
        "unverified_rr_hours",
    ]

    oszlopok = [
        oszlop
        for oszlop in oszlopok
        if oszlop in coverage.columns
    ]

    print(
        coverage[
            oszlopok
        ].to_string(
            index=False
        )
    )


# ============================================================================
# 17. FŐPROGRAM
# ============================================================================


def main() -> None:
    """
    Lefuttatja a teljes GeoSphere Austria 2010–2025 coverage scant.
    """

    print("=" * 120)

    print(
        "GEOSPHERE AUSTRIA — 2010–2025 ÓRÁS COVERAGE SCAN"
    )

    print("=" * 120)

    CACHE_KONYVTAR.mkdir(
        parents=True,
        exist_ok=True,
    )

    KIMENET_KONYVTAR.mkdir(
        parents=True,
        exist_ok=True,
    )

    print()
    print(
        "Station candidate-ek betöltése..."
    )

    jeloltek = (
        allomas_jeloltek_betoltese()
    )

    print(
        f"Metadata sorok: {len(jeloltek)}"
    )

    print()

    print(
        "Fizikai állomások és kanonikus sorozatok kiválasztása..."
    )

    allomasok = (
        kanonikus_allomasok_kivalasztasa(
            jeloltek
        )
    )

    print(
        f"Kanonikus fizikai állomások: {len(allomasok)}"
    )

    allomasok.to_csv(
        KANONIKUS_ALLOMAS_FAJL,
        index=False,
    )

    eves = coverage_scan(
        allomasok
    )

    eves.to_csv(
        EVES_COVERAGE_FAJL,
        index=False,
    )

    coverage = (
        teljes_coverage_osszesites(
            eves=eves,
            allomasok=allomasok,
        )
    )

    coverage.to_csv(
        OSSZES_COVERAGE_FAJL,
        index=False,
    )

    eredmenyek_kiirasa(
        allomasok=allomasok,
        coverage=coverage,
    )

    print()
    print("=" * 120)
    print("MENTETT FÁJLOK")
    print("=" * 120)

    print(
        KANONIKUS_ALLOMAS_FAJL
    )

    print(
        EVES_COVERAGE_FAJL
    )

    print(
        OSSZES_COVERAGE_FAJL
    )

    print()

    print(
        "AUSTRIA COVERAGE SCAN BEFEJEZVE ✅"
    )


if __name__ == "__main__":
    main()