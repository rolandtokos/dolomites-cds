"""
ERA5 ↔ GeoSphere Austria napi validáció
========================================

Cél
---
A kiválasztott osztrák GeoSphere állomások és az ERA5 napi
Silver adatok összehasonlítása 2010–2025 között.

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

Időbeli illesztés
-----------------
A GeoSphere állomásadatokat a korábbi scriptben órás adatokból
saját magunk aggregáltuk:

    00:00 UTC ... 23:00 UTC

naptári napokra.

Az ERA5 Silver napi adatok ugyanezt a UTC naptári napot
reprezentálják.

Ezért:

    station date D
        ↔
    ERA5 date D

közvetlenül illeszthető.

Nincs:

    - napeltolás;
    - precipitation lag;
    - 06–06 UTC korrekció;
    - lokális időzóna-konverzió.

Hőmérsékleti validáció
----------------------
Vizsgált változók:

    Tmin
    Tmean
    Tmax

Metrikák:

    n
    station mean
    ERA5 mean
    MAE
    RMSE
    bias
    Pearson r

Bias:

    ERA5 - station

Negatív:
    ERA5 hidegebb.

Pozitív:
    ERA5 melegebb.

Csapadék-validáció
------------------
Folytonos metrikák:

    n
    station mean
    ERA5 mean
    MAE
    RMSE
    bias
    Pearson r

Eseményküszöbök:

    0.1 mm
    1 mm
    5 mm
    10 mm
    20 mm

Eseménymetrikák:

    hits
    misses
    false alarms
    correct negatives
    POD
    FAR
    CSI
    Frequency Bias

Frequency Bias:

    forecast event count
    --------------------
    observed event count

Értelmezés:

    > 1:
        ERA5 túl sok eseményt jelez.

    < 1:
        ERA5 túl kevés eseményt jelez.

Az observed-event amount bias:

    ERA5 precipitation - station precipitation

csak azokon a napokon, amikor az állomás elérte az adott
küszöbértéket.

Scope-ok
--------
STATION:
    külön Lienz, Sillian és St. Jakob.

PRIMARY_POOLED:
    Lienz + Sillian.

ALL_WITH_SENSITIVITY:
    Lienz + Sillian + St. Jakob.

A dolgozat fő osztrák pooled eredménye:

    PRIMARY_POOLED

lesz.

Kimenetek
---------
data/processed/stations/austria/validation/

    austria_era5_aligned_daily_2010_2025.parquet

    austria_era5_temperature_metrics_2010_2025.csv

    austria_era5_precipitation_metrics_2010_2025.csv

    austria_era5_precipitation_threshold_metrics_2010_2025.csv
"""

from __future__ import annotations


# ============================================================================
# 1. IMPORTOK
# ============================================================================

import math
from pathlib import Path

import numpy as np
import pandas as pd


# ============================================================================
# 2. PROJEKTÚTVONALAK
# ============================================================================

PROJEKT_GYOKER = Path(
    __file__
).resolve().parents[1]

AUSTRIA_NAPI_FAJL = (
    PROJEKT_GYOKER
    / "data"
    / "processed"
    / "stations"
    / "austria"
    / "geosphere_selected_daily_2010_2025.parquet"
)

ERA5_SILVER_FAJL = (
    PROJEKT_GYOKER
    / "data"
    / "processed"
    / "historical"
    / "silver_era5_dolomites_daily_1976_2025.parquet"
)

KIMENET_KONYVTAR = (
    PROJEKT_GYOKER
    / "data"
    / "processed"
    / "stations"
    / "austria"
    / "validation"
)

ILLESZTETT_FAJL = (
    KIMENET_KONYVTAR
    / "austria_era5_aligned_daily_2010_2025.parquet"
)

HOMERSEKLET_METRIKA_FAJL = (
    KIMENET_KONYVTAR
    / "austria_era5_temperature_metrics_2010_2025.csv"
)

CSAPADEK_METRIKA_FAJL = (
    KIMENET_KONYVTAR
    / "austria_era5_precipitation_metrics_2010_2025.csv"
)

CSAPADEK_KUSZOB_FAJL = (
    KIMENET_KONYVTAR
    / "austria_era5_precipitation_threshold_metrics_2010_2025.csv"
)


# ============================================================================
# 3. VALIDÁCIÓS IDŐSZAK
# ============================================================================

KEZDO_DATUM = pd.Timestamp(
    "2010-01-01"
)

ZARO_DATUM = pd.Timestamp(
    "2025-12-31"
)


# ============================================================================
# 4. ÁLLOMÁSCSOPORTOK
# ============================================================================

PRIMARY_ALLOMASOK = [
    55,
    130,
]

SENSITIVITY_ALLOMASOK = [
    185,
]

OSSZES_ALLOMAS = (
    PRIMARY_ALLOMASOK
    + SENSITIVITY_ALLOMASOK
)


# ============================================================================
# 5. CSAPADÉKKÜSZÖBÖK
# ============================================================================

CSAPADEK_KUSZOBOK_MM = [
    0.1,
    1.0,
    5.0,
    10.0,
    20.0,
]


# ============================================================================
# 6. HŐMÉRSÉKLETI VÁLTOZÓK
# ============================================================================

HOMERSEKLETI_VALTOZOK = {
    "tmin": {
        "station": "temp_min_c",
        "era5": "era5_temp_min_c",
    },

    "tmean": {
        "station": "temp_mean_c",
        "era5": "era5_temp_mean_c",
    },

    "tmax": {
        "station": "temp_max_c",
        "era5": "era5_temp_max_c",
    },
}


# ============================================================================
# 7. SEGÉDFÜGGVÉNYEK
# ============================================================================


def biztonsagos_osztas(
    szamlalo: float,
    nevezo: float,
) -> float:
    """
    Nullával való osztás ellen védett hányados.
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
    )


def folytonos_metrikak(
    megfigyelt: pd.Series,
    becsult: pd.Series,
) -> dict:
    """
    Folytonos validációs metrikák számítása.

    Bias:

        ERA5 - station
    """

    parok = pd.DataFrame(
        {
            "station": megfigyelt,
            "era5": becsult,
        }
    ).dropna()

    if parok.empty:

        return {
            "n": 0,
            "station_mean": np.nan,
            "era5_mean": np.nan,
            "mae": np.nan,
            "rmse": np.nan,
            "bias": np.nan,
            "pearson_r": np.nan,
        }

    hiba = (
        parok[
            "era5"
        ]
        - parok[
            "station"
        ]
    )

    mae = float(
        hiba.abs().mean()
    )

    rmse = float(
        math.sqrt(
            (
                hiba ** 2
            ).mean()
        )
    )

    bias = float(
        hiba.mean()
    )

    if (
        len(parok) >= 2
        and parok[
            "station"
        ].nunique() >= 2
        and parok[
            "era5"
        ].nunique() >= 2
    ):

        pearson_r = float(
            parok[
                "station"
            ].corr(
                parok[
                    "era5"
                ]
            )
        )

    else:

        pearson_r = np.nan

    return {
        "n": int(
            len(
                parok
            )
        ),

        "station_mean": float(
            parok[
                "station"
            ].mean()
        ),

        "era5_mean": float(
            parok[
                "era5"
            ].mean()
        ),

        "mae": mae,
        "rmse": rmse,
        "bias": bias,
        "pearson_r": pearson_r,
    }


# ============================================================================
# 8. AUSTRIA NAPI ADATOK BETÖLTÉSE
# ============================================================================


def austria_adatok_betoltese() -> pd.DataFrame:
    """
    Betölti a kiválasztott GeoSphere állomások napi UTC adatait.
    """

    if not AUSTRIA_NAPI_FAJL.exists():

        raise FileNotFoundError(
            "Nem található az Austria napi station fájl:\n"
            f"{AUSTRIA_NAPI_FAJL}"
        )

    adat = pd.read_parquet(
        AUSTRIA_NAPI_FAJL
    )

    szukseges = {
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
        "precip_mm",
        "temp_min_c",
        "temp_mean_c",
        "temp_max_c",
    }

    hianyzo = (
        szukseges
        - set(
            adat.columns
        )
    )

    if hianyzo:

        raise RuntimeError(
            "Hiányzó Austria napi oszlopok: "
            f"{sorted(hianyzo)}"
        )

    adat[
        "date"
    ] = pd.to_datetime(
        adat[
            "date"
        ],
        errors="coerce",
    )

    adat = adat[
        adat[
            "station_id"
        ].isin(
            OSSZES_ALLOMAS
        )
    ].copy()

    adat = adat[
        (
            adat[
                "date"
            ]
            >= KEZDO_DATUM
        )
        &
        (
            adat[
                "date"
            ]
            <= ZARO_DATUM
        )
    ].copy()

    return adat


# ============================================================================
# 9. ERA5 BETÖLTÉSE
# ============================================================================


def era5_adatok_betoltese() -> pd.DataFrame:
    """
    Betölti az ERA5 napi Silver adatokat.

    Csak a validációhoz szükséges 2010–2025 időszakot és
    meteorológiai változókat tartjuk meg.
    """

    if not ERA5_SILVER_FAJL.exists():

        raise FileNotFoundError(
            "Nem található az ERA5 Silver fájl:\n"
            f"{ERA5_SILVER_FAJL}"
        )

    adat = pd.read_parquet(
        ERA5_SILVER_FAJL
    )

    szukseges = {
        "date",
        "latitude",
        "longitude",
        "avg_temp_c",
        "min_temp_c",
        "max_temp_c",
        "daily_precipitation_mm",
        "hour_count",
    }

    hianyzo = (
        szukseges
        - set(
            adat.columns
        )
    )

    if hianyzo:

        raise RuntimeError(
            "Hiányzó ERA5 Silver oszlopok: "
            f"{sorted(hianyzo)}"
        )

    adat[
        "date"
    ] = pd.to_datetime(
        adat[
            "date"
        ],
        errors="coerce",
    )

    adat = adat[
        (
            adat[
                "date"
            ]
            >= KEZDO_DATUM
        )
        &
        (
            adat[
                "date"
            ]
            <= ZARO_DATUM
        )
    ].copy()

    return adat[
        [
            "date",
            "latitude",
            "longitude",
            "avg_temp_c",
            "min_temp_c",
            "max_temp_c",
            "daily_precipitation_mm",
            "hour_count",
        ]
    ]


# ============================================================================
# 10. ERA5 GRID ID FELDOLGOZÁSA
# ============================================================================


def era5_grid_koordinatak(
    grid_id: str,
) -> tuple[
    float,
    float,
]:
    """
    Példa:

        46.75_12.50

    ->

        latitude  = 46.75
        longitude = 12.50
    """

    reszek = str(
        grid_id
    ).split(
        "_"
    )

    if len(
        reszek
    ) != 2:

        raise ValueError(
            f"Érvénytelen ERA5 grid ID: {grid_id}"
        )

    return (
        float(
            reszek[0]
        ),
        float(
            reszek[1]
        ),
    )


# ============================================================================
# 11. STATION ↔ ERA5 NAPI ILLESZTÉS
# ============================================================================


def napi_adatok_illesztese(
    station: pd.DataFrame,
    era5: pd.DataFrame,
) -> pd.DataFrame:
    """
    Minden station-date sorhoz hozzákapcsolja a stationhöz rendelt
    ERA5 grid azonos napi értékét.

    Időeltolás:

        0 nap
    """

    station = station.copy()

    grid_koordinatak = (
        station[
            "nearest_era5_grid_id"
        ]
        .apply(
            era5_grid_koordinatak
        )
    )

    station[
        "era5_grid_latitude"
    ] = [
        ertek[0]
        for ertek
        in grid_koordinatak
    ]

    station[
        "era5_grid_longitude"
    ] = [
        ertek[1]
        for ertek
        in grid_koordinatak
    ]

    # ----------------------------------------------------------------------
    # Biztonsági kerekítés.
    #
    # A Silver grid koordinátái egzakt 0.25° értékek, de merge előtt
    # explicit kerekítünk a lebegőpontos reprezentáció miatt.
    # ----------------------------------------------------------------------

    station[
        "_grid_lat"
    ] = station[
        "era5_grid_latitude"
    ].round(
        5
    )

    station[
        "_grid_lon"
    ] = station[
        "era5_grid_longitude"
    ].round(
        5
    )

    era5 = era5.copy()

    era5[
        "_grid_lat"
    ] = era5[
        "latitude"
    ].round(
        5
    )

    era5[
        "_grid_lon"
    ] = era5[
        "longitude"
    ].round(
        5
    )

    era5 = era5.rename(
        columns={
            "avg_temp_c": (
                "era5_temp_mean_c"
            ),
            "min_temp_c": (
                "era5_temp_min_c"
            ),
            "max_temp_c": (
                "era5_temp_max_c"
            ),
            "daily_precipitation_mm": (
                "era5_precip_mm"
            ),
            "hour_count": (
                "era5_hour_count"
            ),
        }
    )

    era5_szukitett = era5[
        [
            "date",
            "_grid_lat",
            "_grid_lon",
            "era5_temp_min_c",
            "era5_temp_mean_c",
            "era5_temp_max_c",
            "era5_precip_mm",
            "era5_hour_count",
        ]
    ].copy()

    if era5_szukitett.duplicated(
        subset=[
            "date",
            "_grid_lat",
            "_grid_lon",
        ]
    ).any():

        raise RuntimeError(
            "Duplikált ERA5 date × grid rekord található."
        )

    eredmeny = station.merge(
        era5_szukitett,
        on=[
            "date",
            "_grid_lat",
            "_grid_lon",
        ],
        how="left",
        validate="m:1",
    )

    eredmeny = eredmeny.drop(
        columns=[
            "_grid_lat",
            "_grid_lon",
        ]
    )

    hianyzo_era5 = int(
        eredmeny[
            "era5_hour_count"
        ].isna().sum()
    )

    print(
        "ERA5 nélküli station-date sorok: "
        f"{hianyzo_era5}"
    )

    return eredmeny


# ============================================================================
# 12. SCOPE DEFINÍCIÓK
# ============================================================================


def scope_lista(
    adat: pd.DataFrame,
) -> list[
    tuple[
        str,
        str,
        pd.DataFrame,
    ]
]:
    """
    Visszaadja az összes validációs scope-ot.
    """

    eredmeny = []

    # ----------------------------------------------------------------------
    # Egyedi állomások.
    # ----------------------------------------------------------------------

    for station_id in (
        OSSZES_ALLOMAS
    ):

        station_adat = adat[
            adat[
                "station_id"
            ]
            == station_id
        ].copy()

        eredmeny.append(
            (
                "station",
                str(
                    station_id
                ),
                station_adat,
            )
        )

    # ----------------------------------------------------------------------
    # Fő pooled eredmény.
    # ----------------------------------------------------------------------

    primary = adat[
        adat[
            "station_id"
        ].isin(
            PRIMARY_ALLOMASOK
        )
    ].copy()

    eredmeny.append(
        (
            "pooled",
            "PRIMARY_POOLED",
            primary,
        )
    )

    # ----------------------------------------------------------------------
    # Sensitivity állomással együtt.
    # ----------------------------------------------------------------------

    minden = adat[
        adat[
            "station_id"
        ].isin(
            OSSZES_ALLOMAS
        )
    ].copy()

    eredmeny.append(
        (
            "pooled",
            "ALL_WITH_SENSITIVITY",
            minden,
        )
    )

    return eredmeny


# ============================================================================
# 13. HŐMÉRSÉKLETI METRIKÁK
# ============================================================================


def homersekleti_metrikak(
    adat: pd.DataFrame,
) -> pd.DataFrame:
    """
    Station és pooled hőmérsékleti validáció.
    """

    rekordok = []

    for (
        scope,
        scope_id,
        reszadat,
    ) in scope_lista(
        adat
    ):

        if (
            scope
            == "station"
        ):

            meta = reszadat.iloc[
                0
            ]

            station_id = int(
                meta[
                    "station_id"
                ]
            )

            station_name = str(
                meta[
                    "station_name"
                ]
            )

            validation_role = str(
                meta[
                    "validation_role"
                ]
            )

        else:

            station_id = np.nan
            station_name = scope_id
            validation_role = (
                "pooled"
            )

        for (
            valtozo,
            definicio,
        ) in (
            HOMERSEKLETI_VALTOZOK.items()
        ):

            metrikak = (
                folytonos_metrikak(
                    megfigyelt=reszadat[
                        definicio[
                            "station"
                        ]
                    ],

                    becsult=reszadat[
                        definicio[
                            "era5"
                        ]
                    ],
                )
            )

            rekordok.append(
                {
                    "scope": scope,
                    "scope_id": scope_id,
                    "station_id": station_id,
                    "station_name": station_name,
                    "validation_role": (
                        validation_role
                    ),
                    "variable": valtozo,
                    **metrikak,
                }
            )

    return pd.DataFrame(
        rekordok
    )


# ============================================================================
# 14. FOLYTONOS CSAPADÉKMETRIKÁK
# ============================================================================


def csapadek_metrikak(
    adat: pd.DataFrame,
) -> pd.DataFrame:
    """
    Station és pooled folyamatos csapadék-validáció.
    """

    rekordok = []

    for (
        scope,
        scope_id,
        reszadat,
    ) in scope_lista(
        adat
    ):

        if (
            scope
            == "station"
        ):

            meta = reszadat.iloc[
                0
            ]

            station_id = int(
                meta[
                    "station_id"
                ]
            )

            station_name = str(
                meta[
                    "station_name"
                ]
            )

            validation_role = str(
                meta[
                    "validation_role"
                ]
            )

        else:

            station_id = np.nan
            station_name = scope_id
            validation_role = (
                "pooled"
            )

        metrikak = (
            folytonos_metrikak(
                megfigyelt=reszadat[
                    "precip_mm"
                ],

                becsult=reszadat[
                    "era5_precip_mm"
                ],
            )
        )

        rekordok.append(
            {
                "scope": scope,
                "scope_id": scope_id,
                "station_id": station_id,
                "station_name": station_name,
                "validation_role": (
                    validation_role
                ),
                **metrikak,
            }
        )

    return pd.DataFrame(
        rekordok
    )


# ============================================================================
# 15. CSAPADÉK ESEMÉNYMETRIKÁK
# ============================================================================


def kuszob_metrikak(
    station_csapadek: pd.Series,
    era5_csapadek: pd.Series,
    kuszob_mm: float,
) -> dict:
    """
    Egy adott csapadékküszöbre esemény-validációs metrikák.
    """

    parok = pd.DataFrame(
        {
            "station": station_csapadek,
            "era5": era5_csapadek,
        }
    ).dropna()

    if parok.empty:

        return {
            "n": 0,
            "observed_events": 0,
            "era5_events": 0,
            "hits": 0,
            "misses": 0,
            "false_alarms": 0,
            "correct_negatives": 0,
            "pod": np.nan,
            "far": np.nan,
            "csi": np.nan,
            "frequency_bias": np.nan,
            "observed_event_station_mean_mm": np.nan,
            "observed_event_era5_mean_mm": np.nan,
            "observed_event_amount_bias_mm": np.nan,
        }

    megfigyelt_esemeny = (
        parok[
            "station"
        ]
        >= kuszob_mm
    )

    era5_esemeny = (
        parok[
            "era5"
        ]
        >= kuszob_mm
    )

    hits = int(
        (
            megfigyelt_esemeny
            &
            era5_esemeny
        ).sum()
    )

    misses = int(
        (
            megfigyelt_esemeny
            &
            ~era5_esemeny
        ).sum()
    )

    false_alarms = int(
        (
            ~megfigyelt_esemeny
            &
            era5_esemeny
        ).sum()
    )

    correct_negatives = int(
        (
            ~megfigyelt_esemeny
            &
            ~era5_esemeny
        ).sum()
    )

    observed_events = int(
        megfigyelt_esemeny.sum()
    )

    era5_events = int(
        era5_esemeny.sum()
    )

    pod = biztonsagos_osztas(
        hits,
        hits + misses,
    )

    far = biztonsagos_osztas(
        false_alarms,
        hits + false_alarms,
    )

    csi = biztonsagos_osztas(
        hits,
        (
            hits
            + misses
            + false_alarms
        ),
    )

    frequency_bias = (
        biztonsagos_osztas(
            era5_events,
            observed_events,
        )
    )

    # ----------------------------------------------------------------------
    # Amount bias csak a station által megfigyelt eseménynapokon.
    # ----------------------------------------------------------------------

    megfigyelt_esemenyek = parok[
        megfigyelt_esemeny
    ]

    if megfigyelt_esemenyek.empty:

        station_event_mean = np.nan
        era5_event_mean = np.nan
        amount_bias = np.nan

    else:

        station_event_mean = float(
            megfigyelt_esemenyek[
                "station"
            ].mean()
        )

        era5_event_mean = float(
            megfigyelt_esemenyek[
                "era5"
            ].mean()
        )

        amount_bias = float(
            (
                megfigyelt_esemenyek[
                    "era5"
                ]
                -
                megfigyelt_esemenyek[
                    "station"
                ]
            ).mean()
        )

    return {
        "n": int(
            len(
                parok
            )
        ),

        "observed_events": (
            observed_events
        ),

        "era5_events": (
            era5_events
        ),

        "hits": hits,
        "misses": misses,
        "false_alarms": false_alarms,
        "correct_negatives": (
            correct_negatives
        ),

        "pod": pod,
        "far": far,
        "csi": csi,
        "frequency_bias": (
            frequency_bias
        ),

        "observed_event_station_mean_mm": (
            station_event_mean
        ),

        "observed_event_era5_mean_mm": (
            era5_event_mean
        ),

        "observed_event_amount_bias_mm": (
            amount_bias
        ),
    }


def csapadek_kuszob_metrikak(
    adat: pd.DataFrame,
) -> pd.DataFrame:
    """
    Station és pooled precipitation threshold validáció.
    """

    rekordok = []

    for (
        scope,
        scope_id,
        reszadat,
    ) in scope_lista(
        adat
    ):

        if (
            scope
            == "station"
        ):

            meta = reszadat.iloc[
                0
            ]

            station_id = int(
                meta[
                    "station_id"
                ]
            )

            station_name = str(
                meta[
                    "station_name"
                ]
            )

            validation_role = str(
                meta[
                    "validation_role"
                ]
            )

        else:

            station_id = np.nan
            station_name = scope_id
            validation_role = (
                "pooled"
            )

        for kuszob_mm in (
            CSAPADEK_KUSZOBOK_MM
        ):

            metrikak = (
                kuszob_metrikak(
                    station_csapadek=reszadat[
                        "precip_mm"
                    ],

                    era5_csapadek=reszadat[
                        "era5_precip_mm"
                    ],

                    kuszob_mm=kuszob_mm,
                )
            )

            rekordok.append(
                {
                    "scope": scope,
                    "scope_id": scope_id,
                    "station_id": station_id,
                    "station_name": station_name,
                    "validation_role": (
                        validation_role
                    ),
                    "threshold_mm": (
                        kuszob_mm
                    ),
                    **metrikak,
                }
            )

    return pd.DataFrame(
        rekordok
    )


# ============================================================================
# 16. EREDMÉNYEK KIÍRÁSA
# ============================================================================


def eredmenyek_kiirasa(
    aligned: pd.DataFrame,
    homerseklet: pd.DataFrame,
    csapadek: pd.DataFrame,
    kuszob: pd.DataFrame,
) -> None:
    """
    Kiírja a legfontosabb baseline validációs eredményeket.
    """

    print()
    print("=" * 120)
    print("AUSTRIA ↔ ERA5 ILLESZTÉS")
    print("=" * 120)

    print(
        f"Illesztett station-date sorok: "
        f"{len(aligned):,}"
    )

    print(
        "Duplikált station-date: "
        f"{aligned.duplicated(['station_id', 'date']).sum()}"
    )

    print()
    print("=" * 120)
    print("HŐMÉRSÉKLET — STATION BASELINE")
    print("=" * 120)

    station_homerseklet = homerseklet[
        homerseklet[
            "scope"
        ]
        == "station"
    ]

    print(
        station_homerseklet[
            [
                "station_id",
                "station_name",
                "validation_role",
                "variable",
                "n",
                "station_mean",
                "era5_mean",
                "mae",
                "rmse",
                "bias",
                "pearson_r",
            ]
        ].to_string(
            index=False
        )
    )

    print()
    print("=" * 120)
    print("HŐMÉRSÉKLET — POOLED")
    print("=" * 120)

    pooled_homerseklet = homerseklet[
        homerseklet[
            "scope"
        ]
        == "pooled"
    ]

    print(
        pooled_homerseklet[
            [
                "scope_id",
                "variable",
                "n",
                "mae",
                "rmse",
                "bias",
                "pearson_r",
            ]
        ].to_string(
            index=False
        )
    )

    print()
    print("=" * 120)
    print("CSAPADÉK — FOLYTONOS BASELINE")
    print("=" * 120)

    print(
        csapadek[
            [
                "scope_id",
                "station_name",
                "validation_role",
                "n",
                "station_mean",
                "era5_mean",
                "mae",
                "rmse",
                "bias",
                "pearson_r",
            ]
        ].to_string(
            index=False
        )
    )

    print()
    print("=" * 120)
    print("CSAPADÉK — PRIMARY_POOLED THRESHOLD METRICS")
    print("=" * 120)

    primary_kuszob = kuszob[
        kuszob[
            "scope_id"
        ]
        == "PRIMARY_POOLED"
    ]

    print(
        primary_kuszob[
            [
                "threshold_mm",
                "n",
                "observed_events",
                "era5_events",
                "pod",
                "far",
                "csi",
                "frequency_bias",
                "observed_event_station_mean_mm",
                "observed_event_era5_mean_mm",
                "observed_event_amount_bias_mm",
            ]
        ].to_string(
            index=False
        )
    )

    print()
    print("=" * 120)
    print("CSAPADÉK — STATION THRESHOLD METRICS")
    print("=" * 120)

    station_kuszob = kuszob[
        kuszob[
            "scope"
        ]
        == "station"
    ]

    print(
        station_kuszob[
            [
                "station_id",
                "station_name",
                "threshold_mm",
                "observed_events",
                "era5_events",
                "pod",
                "far",
                "csi",
                "frequency_bias",
                "observed_event_amount_bias_mm",
            ]
        ].to_string(
            index=False
        )
    )


# ============================================================================
# 17. FŐPROGRAM
# ============================================================================


def main() -> None:
    """
    Lefuttatja az Austria ↔ ERA5 baseline validációt.
    """

    print("=" * 120)

    print(
        "ERA5 ↔ GEOSPHERE AUSTRIA BASELINE VALIDÁCIÓ"
    )

    print("=" * 120)

    print()

    print(
        "GeoSphere napi station adatok betöltése..."
    )

    station = (
        austria_adatok_betoltese()
    )

    print(
        f"Station napi sorok: {len(station):,}"
    )

    print()

    print(
        "ERA5 Silver betöltése..."
    )

    era5 = (
        era5_adatok_betoltese()
    )

    print(
        f"ERA5 napi grid sorok 2010–2025: "
        f"{len(era5):,}"
    )

    print()

    print(
        "Station ↔ ERA5 azonos UTC nap illesztése..."
    )

    aligned = napi_adatok_illesztese(
        station=station,
        era5=era5,
    )

    print()

    print(
        "Hőmérsékleti metrikák..."
    )

    homerseklet = (
        homersekleti_metrikak(
            aligned
        )
    )

    print(
        "Folytonos csapadékmetrikák..."
    )

    csapadek = (
        csapadek_metrikak(
            aligned
        )
    )

    print(
        "Csapadékküszöb-metrikák..."
    )

    kuszob = (
        csapadek_kuszob_metrikak(
            aligned
        )
    )

    KIMENET_KONYVTAR.mkdir(
        parents=True,
        exist_ok=True,
    )

    aligned.to_parquet(
        ILLESZTETT_FAJL,
        index=False,
    )

    homerseklet.to_csv(
        HOMERSEKLET_METRIKA_FAJL,
        index=False,
    )

    csapadek.to_csv(
        CSAPADEK_METRIKA_FAJL,
        index=False,
    )

    kuszob.to_csv(
        CSAPADEK_KUSZOB_FAJL,
        index=False,
    )

    eredmenyek_kiirasa(
        aligned=aligned,
        homerseklet=homerseklet,
        csapadek=csapadek,
        kuszob=kuszob,
    )

    print()
    print("=" * 120)
    print("MENTETT FÁJLOK")
    print("=" * 120)

    print(
        ILLESZTETT_FAJL
    )

    print(
        HOMERSEKLET_METRIKA_FAJL
    )

    print(
        CSAPADEK_METRIKA_FAJL
    )

    print(
        CSAPADEK_KUSZOB_FAJL
    )

    print()

    print(
        "AUSTRIA BASELINE VALIDÁCIÓ BEFEJEZVE ✅"
    )


if __name__ == "__main__":
    main()