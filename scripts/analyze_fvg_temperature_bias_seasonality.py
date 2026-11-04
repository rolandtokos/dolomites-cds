"""
FVG ERA5 hőmérsékleti bias szezonális vizsgálata
=================================================

Cél
---
A kiválasztott ARPA FVG / OSMER állomások és az ERA5 közötti
hőmérsékleti eltérés szezonális szerkezetének vizsgálata.

A korábbi elevation-correction sensitivity teszt alapján a két
elsődleges FVG referenciaállomás:

    ENE - Enemonzo
    PIA - Piancavallo

napi középhőmérsékletére a legjobb tesztelt közös érték:

    6.0 °C/km

volt.

Ebben a scriptben ezt az értéket RÖGZÍTJÜK.

Nem keresünk külön optimális lapse rate-et:

    - télre;
    - tavaszra;
    - nyárra;
    - őszre.

Ennek oka
--------
Ha évszakonként külön optimalizálnánk, akkor a vizsgálat részben
utólagos paraméterhangolássá válna.

Itt ehelyett azt szeretnénk megvizsgálni:

    egyetlen, korábban meghatározott közös korrekció
    mennyire stabil különböző évszakokban.

Vizsgált állomások
------------------
PRIMARY:

    ENE - Enemonzo
    PIA - Piancavallo

SENSITIVITY:

    FSP - Forni di Sopra

Vizsgált hőmérsékleti változók
------------------------------
    Tmin
    Tmean
    Tmax

Évszakok
--------
    DJF = december, január, február
    MAM = március, április, május
    JJA = június, július, augusztus
    SON = szeptember, október, november

Az ALL kategória a teljes éves adatsort jelenti.

Magasságkorrekció
-----------------
A korrekció:

    corrected ERA5 temperature
        =
    raw ERA5 temperature
        +
    lapse_rate
        *
    (ERA5 elevation - station elevation) / 1000

A használt közös lapse-rate sensitivity paraméter:

    6.0 °C/km

FONTOS
------
A 6.0 °C/km értéket nem tekintjük:

    - univerzális fizikai lapse rate-nek;
    - ténylegesen mért vertikális légköri gradiensnek;
    - minden alpesi térségre alkalmazható állandónak.

Ez az FVG validációs mintán numerikusan jól teljesítő
sensitivity-paraméter.

Scope-ok
--------
1. station:
       ENE
       PIA
       FSP

2. PRIMARY_POOLED:
       ENE + PIA

3. ALL_WITH_SENSITIVITY:
       ENE + PIA + FSP

Metrikák
--------
RAW és elevation-corrected ERA5 esetében:

    n
    MAE
    RMSE
    bias
    Pearson r

Továbbá:

    RMSE improvement
    RMSE improvement %
    MAE improvement
    abszolút bias csökkenés

Bias definíció
--------------
    bias = ERA5 - station

Negatív:
    ERA5 hidegebb.

Pozitív:
    ERA5 melegebb.

Kimenet
-------
data/processed/stations/fvg/validation/
    fvg_temperature_seasonal_raw_vs_corrected_2010_2025.csv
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

VALIDACIOS_KONYVTAR = (
    PROJEKT_GYOKER
    / "data"
    / "processed"
    / "stations"
    / "fvg"
    / "validation"
)

ILLESZTETT_NAPI_FAJL = (
    VALIDACIOS_KONYVTAR
    / "fvg_era5_aligned_daily_2010_2025.parquet"
)

MAGASSAG_FAJL = (
    VALIDACIOS_KONYVTAR
    / "fvg_era5_elevation_mismatch.csv"
)

KIMENET_FAJL = (
    VALIDACIOS_KONYVTAR
    / "fvg_temperature_seasonal_raw_vs_corrected_2010_2025.csv"
)


# ============================================================================
# 3. RÖGZÍTETT ELEVATION-CORRECTION PARAMÉTER
# ============================================================================
#
# Ez a PRIMARY_POOLED Tmean sensitivity tesztben kapott
# legjobb TESZTELT közös érték.
#
# Nem optimalizáljuk újra évszakonként.

LAPSE_RATE_C_PER_KM = 6.0


# ============================================================================
# 4. ÁLLOMÁSCSOPORTOK
# ============================================================================

PRIMARY_ALLOMASOK = [
    "ENE",
    "PIA",
]

SENSITIVITY_ALLOMASOK = [
    "FSP",
]

OSSZES_ALLOMAS = (
    PRIMARY_ALLOMASOK
    + SENSITIVITY_ALLOMASOK
)


# ============================================================================
# 5. HŐMÉRSÉKLETI VÁLTOZÓK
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
# 6. ÉVSZAKOK
# ============================================================================

EVSZAK_SORREND = [
    "ALL",
    "DJF",
    "MAM",
    "JJA",
    "SON",
]


def evszak_meghatarozasa(
    honap: int,
) -> str:
    """
    Naptári hónapból meteorológiai évszakot készít.

    DJF:
        december, január, február

    MAM:
        március, április, május

    JJA:
        június, július, augusztus

    SON:
        szeptember, október, november
    """

    if honap in (
        12,
        1,
        2,
    ):

        return "DJF"

    if honap in (
        3,
        4,
        5,
    ):

        return "MAM"

    if honap in (
        6,
        7,
        8,
    ):

        return "JJA"

    if honap in (
        9,
        10,
        11,
    ):

        return "SON"

    raise ValueError(
        f"Érvénytelen hónap: {honap}"
    )


# ============================================================================
# 7. ÁLTALÁNOS METRIKÁK
# ============================================================================


def metrikak_szamitasa(
    megfigyelt: pd.Series,
    becsult: pd.Series,
) -> dict:
    """
    Kiszámítja az alap hőmérsékleti validációs metrikákat.

    Bias:

        becsült - megfigyelt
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
            "station_mean_c": np.nan,
            "era5_mean_c": np.nan,
            "mae_c": np.nan,
            "rmse_c": np.nan,
            "bias_c": np.nan,
            "pearson_r": np.nan,
        }

    hiba = (
        parok["era5"]
        - parok["station"]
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
        and parok["station"].nunique() >= 2
        and parok["era5"].nunique() >= 2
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
        "n": len(parok),

        "station_mean_c": float(
            parok[
                "station"
            ].mean()
        ),

        "era5_mean_c": float(
            parok[
                "era5"
            ].mean()
        ),

        "mae_c": mae,

        "rmse_c": rmse,

        "bias_c": bias,

        "pearson_r": pearson_r,
    }


def biztonsagos_szazalek(
    javulas: float,
    baseline: float,
) -> float:
    """
    Javulás százalékos értéke.

    Ha a baseline nulla vagy hiányzó, NaN-t ad vissza.
    """

    if (
        pd.isna(
            baseline
        )
        or baseline == 0
    ):

        return float(
            "nan"
        )

    return (
        javulas
        / baseline
        * 100.0
    )


# ============================================================================
# 8. NAPI ADATOK BETÖLTÉSE
# ============================================================================


def napi_adatok_betoltese() -> pd.DataFrame:
    """
    Betölti a már elkészült FVG ↔ ERA5 napi illesztett állományt.
    """

    if not ILLESZTETT_NAPI_FAJL.exists():

        raise FileNotFoundError(
            "Nem található az illesztett FVG napi fájl:\n"
            f"{ILLESZTETT_NAPI_FAJL}"
        )

    adat = pd.read_parquet(
        ILLESZTETT_NAPI_FAJL
    )

    szukseges_oszlopok = {
        "station_code",
        "station_name",
        "validation_role",
        "date",
        "month",
        "temp_min_c",
        "temp_mean_c",
        "temp_max_c",
        "era5_temp_min_c",
        "era5_temp_mean_c",
        "era5_temp_max_c",
    }

    hianyzo_oszlopok = (
        szukseges_oszlopok
        - set(
            adat.columns
        )
    )

    if hianyzo_oszlopok:

        raise RuntimeError(
            "Az illesztett napi állományból hiányoznak "
            "a következő oszlopok: "
            f"{sorted(hianyzo_oszlopok)}"
        )

    adat = adat[
        adat[
            "station_code"
        ].isin(
            OSSZES_ALLOMAS
        )
    ].copy()

    if adat.empty:

        raise RuntimeError(
            "Az FVG napi állomány üres."
        )

    adat["season"] = (
        adat["month"]
        .astype(int)
        .apply(
            evszak_meghatarozasa
        )
    )

    return adat


# ============================================================================
# 9. ELEVATION MISMATCH BETÖLTÉSE
# ============================================================================


def magassag_adatok_betoltese() -> pd.DataFrame:
    """
    Betölti a korábban kiszámított station ↔ ERA5 modellmagasság
    összehasonlítást.
    """

    if not MAGASSAG_FAJL.exists():

        raise FileNotFoundError(
            "Nem található az elevation mismatch fájl:\n"
            f"{MAGASSAG_FAJL}"
        )

    adat = pd.read_csv(
        MAGASSAG_FAJL
    )

    szukseges_oszlopok = {
        "station_code",
        "station_elevation_m",
        "era5_elevation_m",
        "elevation_difference_m",
    }

    hianyzo_oszlopok = (
        szukseges_oszlopok
        - set(
            adat.columns
        )
    )

    if hianyzo_oszlopok:

        raise RuntimeError(
            "Az elevation mismatch fájlból hiányoznak "
            "a következő oszlopok: "
            f"{sorted(hianyzo_oszlopok)}"
        )

    adat = adat[
        adat[
            "station_code"
        ].isin(
            OSSZES_ALLOMAS
        )
    ].copy()

    if adat[
        "station_code"
    ].duplicated().any():

        raise RuntimeError(
            "Duplikált station_code található "
            "az elevation mismatch fájlban."
        )

    return adat


# ============================================================================
# 10. ELEVATION ADATOK HOZZÁRENDELÉSE
# ============================================================================


def magassag_hozzarendelese(
    napi_adat: pd.DataFrame,
    magassag: pd.DataFrame,
) -> pd.DataFrame:
    """
    A napi ERA5 ↔ station sorokhoz hozzáadja a station és ERA5
    modellmagasságot.
    """

    magassag = magassag[
        [
            "station_code",
            "station_elevation_m",
            "era5_elevation_m",
            "elevation_difference_m",
        ]
    ].copy()

    eredmeny = napi_adat.merge(
        magassag,
        on="station_code",
        how="left",
        validate="m:1",
    )

    hianyzo = (
        eredmeny[
            "elevation_difference_m"
        ].isna()
    )

    if hianyzo.any():

        allomasok = sorted(
            eredmeny.loc[
                hianyzo,
                "station_code",
            ]
            .unique()
            .tolist()
        )

        raise RuntimeError(
            "Hiányzó elevation mismatch: "
            f"{allomasok}"
        )

    return eredmeny


# ============================================================================
# 11. ELEVATION-CORRECTED HŐMÉRSÉKLETEK
# ============================================================================


def korrigalt_homersekletek_letrehozasa(
    adat: pd.DataFrame,
) -> pd.DataFrame:
    """
    Elkészíti a 6.0 °C/km-es fix elevation correctionnel korrigált
    ERA5 Tmin / Tmean / Tmax értékeket.

    Ugyanazt a magasságkorrekciót adjuk mindhárom napi
    hőmérsékleti változóhoz.
    """

    eredmeny = adat.copy()

    eredmeny[
        "elevation_correction_c"
    ] = (
        LAPSE_RATE_C_PER_KM
        * eredmeny[
            "elevation_difference_m"
        ]
        / 1000.0
    )

    for valtozo, definicio in (
        HOMERSEKLETI_VALTOZOK.items()
    ):

        era5_oszlop = (
            definicio[
                "era5"
            ]
        )

        korrigalt_oszlop = (
            f"era5_{valtozo}_corrected_c"
        )

        eredmeny[
            korrigalt_oszlop
        ] = (
            eredmeny[
                era5_oszlop
            ]
            + eredmeny[
                "elevation_correction_c"
            ]
        )

    return eredmeny


# ============================================================================
# 12. EGY SCOPE × VÁLTOZÓ × ÉVSZAK KIÉRTÉKELÉSE
# ============================================================================


def egy_kombinacio_kiertekelese(
    adat: pd.DataFrame,
    scope: str,
    scope_id: str,
    valtozo: str,
    season: str,
) -> dict:
    """
    Egy adott adatrészre összehasonlítja:

        RAW ERA5
        vs.
        elevation-corrected ERA5

    eredményeit.
    """

    if season == "ALL":

        reszadat = adat.copy()

    else:

        reszadat = adat[
            adat[
                "season"
            ]
            == season
        ].copy()

    definicio = (
        HOMERSEKLETI_VALTOZOK[
            valtozo
        ]
    )

    station_oszlop = (
        definicio[
            "station"
        ]
    )

    raw_era5_oszlop = (
        definicio[
            "era5"
        ]
    )

    corrected_era5_oszlop = (
        f"era5_{valtozo}_corrected_c"
    )

    raw = metrikak_szamitasa(
        megfigyelt=reszadat[
            station_oszlop
        ],
        becsult=reszadat[
            raw_era5_oszlop
        ],
    )

    corrected = metrikak_szamitasa(
        megfigyelt=reszadat[
            station_oszlop
        ],
        becsult=reszadat[
            corrected_era5_oszlop
        ],
    )

    if (
        raw["n"]
        != corrected["n"]
    ):

        raise RuntimeError(
            "RAW és corrected elemszám eltér "
            f"({scope_id}, {valtozo}, {season})."
        )

    rmse_javulas = (
        raw["rmse_c"]
        - corrected["rmse_c"]
    )

    mae_javulas = (
        raw["mae_c"]
        - corrected["mae_c"]
    )

    abszolut_bias_csokkenes = (
        abs(
            raw["bias_c"]
        )
        - abs(
            corrected["bias_c"]
        )
    )

    return {
        "scope": scope,
        "scope_id": scope_id,
        "variable": valtozo,
        "season": season,
        "lapse_rate_c_per_km": (
            LAPSE_RATE_C_PER_KM
        ),

        "n": raw["n"],

        "station_mean_c": (
            raw[
                "station_mean_c"
            ]
        ),

        "raw_era5_mean_c": (
            raw[
                "era5_mean_c"
            ]
        ),

        "corrected_era5_mean_c": (
            corrected[
                "era5_mean_c"
            ]
        ),

        "raw_mae_c": (
            raw[
                "mae_c"
            ]
        ),

        "corrected_mae_c": (
            corrected[
                "mae_c"
            ]
        ),

        "mae_improvement_c": (
            mae_javulas
        ),

        "mae_improvement_pct": (
            biztonsagos_szazalek(
                mae_javulas,
                raw[
                    "mae_c"
                ],
            )
        ),

        "raw_rmse_c": (
            raw[
                "rmse_c"
            ]
        ),

        "corrected_rmse_c": (
            corrected[
                "rmse_c"
            ]
        ),

        "rmse_improvement_c": (
            rmse_javulas
        ),

        "rmse_improvement_pct": (
            biztonsagos_szazalek(
                rmse_javulas,
                raw[
                    "rmse_c"
                ],
            )
        ),

        "raw_bias_c": (
            raw[
                "bias_c"
            ]
        ),

        "corrected_bias_c": (
            corrected[
                "bias_c"
            ]
        ),

        "absolute_bias_reduction_c": (
            abszolut_bias_csokkenes
        ),

        "raw_pearson_r": (
            raw[
                "pearson_r"
            ]
        ),

        "corrected_pearson_r": (
            corrected[
                "pearson_r"
            ]
        ),

        "pearson_r_change": (
            corrected[
                "pearson_r"
            ]
            - raw[
                "pearson_r"
            ]
        ),
    }


# ============================================================================
# 13. TELJES SZEZONÁLIS ELEMZÉS
# ============================================================================


def szezonalis_elemzes(
    adat: pd.DataFrame,
) -> pd.DataFrame:
    """
    Elkészíti a teljes station + pooled szezonális elemzést.
    """

    rekordok = []

    # ----------------------------------------------------------------------
    # A) Egyedi állomások
    # ----------------------------------------------------------------------

    for allomas_kod in (
        OSSZES_ALLOMAS
    ):

        allomas_adat = adat[
            adat[
                "station_code"
            ]
            == allomas_kod
        ].copy()

        if allomas_adat.empty:

            raise RuntimeError(
                f"Nincs adat ehhez az állomáshoz: {allomas_kod}"
            )

        for valtozo in (
            HOMERSEKLETI_VALTOZOK
        ):

            for season in (
                EVSZAK_SORREND
            ):

                rekordok.append(
                    egy_kombinacio_kiertekelese(
                        adat=allomas_adat,
                        scope="station",
                        scope_id=allomas_kod,
                        valtozo=valtozo,
                        season=season,
                    )
                )

    # ----------------------------------------------------------------------
    # B) PRIMARY_POOLED
    #
    # Csak ENE + PIA.
    # ----------------------------------------------------------------------

    primary_adat = adat[
        adat[
            "station_code"
        ].isin(
            PRIMARY_ALLOMASOK
        )
    ].copy()

    for valtozo in (
        HOMERSEKLETI_VALTOZOK
    ):

        for season in (
            EVSZAK_SORREND
        ):

            rekordok.append(
                egy_kombinacio_kiertekelese(
                    adat=primary_adat,
                    scope="pooled",
                    scope_id="PRIMARY_POOLED",
                    valtozo=valtozo,
                    season=season,
                )
            )

    # ----------------------------------------------------------------------
    # C) PRIMARY + SENSITIVITY
    # ----------------------------------------------------------------------

    for valtozo in (
        HOMERSEKLETI_VALTOZOK
    ):

        for season in (
            EVSZAK_SORREND
        ):

            rekordok.append(
                egy_kombinacio_kiertekelese(
                    adat=adat,
                    scope="pooled",
                    scope_id="ALL_WITH_SENSITIVITY",
                    valtozo=valtozo,
                    season=season,
                )
            )

    eredmeny = pd.DataFrame(
        rekordok
    )

    eredmeny[
        "season"
    ] = pd.Categorical(
        eredmeny[
            "season"
        ],
        categories=EVSZAK_SORREND,
        ordered=True,
    )

    eredmeny = (
        eredmeny
        .sort_values(
            [
                "scope",
                "scope_id",
                "variable",
                "season",
            ]
        )
        .reset_index(
            drop=True
        )
    )

    # CSV-be normál stringként szeretnénk írni.
    eredmeny[
        "season"
    ] = (
        eredmeny[
            "season"
        ].astype(
            str
        )
    )

    return eredmeny


# ============================================================================
# 14. DIAGNOSZTIKAI ELLENŐRZÉS
# ============================================================================


def bemenet_ellenorzese(
    adat: pd.DataFrame,
) -> None:
    """
    Ellenőrzi a szezonális elemzés fő bemeneti feltételeit.
    """

    print()
    print("=" * 110)
    print("BEMENET ELLENŐRZÉSE")
    print("=" * 110)

    print(
        f"Napi sorok: {len(adat):,}"
    )

    print(
        f"Állomások: "
        f"{', '.join(sorted(adat['station_code'].unique()))}"
    )

    print(
        f"Dátumtartomány: "
        f"{adat['date'].min().date()} -> "
        f"{adat['date'].max().date()}"
    )

    print()

    print(
        "Elevation correction állomásonként:"
    )

    korrekciok = (
        adat[
            [
                "station_code",
                "station_elevation_m",
                "era5_elevation_m",
                "elevation_difference_m",
                "elevation_correction_c",
            ]
        ]
        .drop_duplicates()
        .sort_values(
            "station_code"
        )
    )

    print(
        korrekciok.to_string(
            index=False
        )
    )

    print()

    print(
        "Napi sorok évszakonként:"
    )

    print(
        adat.groupby(
            "season"
        )
        .size()
        .reindex(
            [
                "DJF",
                "MAM",
                "JJA",
                "SON",
            ]
        )
        .to_string()
    )


# ============================================================================
# 15. EREDMÉNYEK KIÍRÁSA
# ============================================================================


def eredmenyek_kiirasa(
    eredmeny: pd.DataFrame,
) -> None:
    """
    Kiírja a dolgozat szempontjából legfontosabb szezonális táblákat.
    """

    # ----------------------------------------------------------------------
    # 1. FŐ EREDMÉNY:
    # PRIMARY_POOLED Tmean
    # ----------------------------------------------------------------------

    primary_tmean = eredmeny[
        (
            eredmeny[
                "scope_id"
            ]
            == "PRIMARY_POOLED"
        )
        & (
            eredmeny[
                "variable"
            ]
            == "tmean"
        )
    ].copy()

    print()
    print("=" * 110)
    print("PRIMARY_POOLED TMEAN — RAW VS ELEVATION-CORRECTED")
    print("=" * 110)

    print(
        primary_tmean[
            [
                "season",
                "n",
                "raw_mae_c",
                "corrected_mae_c",
                "raw_rmse_c",
                "corrected_rmse_c",
                "rmse_improvement_pct",
                "raw_bias_c",
                "corrected_bias_c",
                "raw_pearson_r",
                "corrected_pearson_r",
            ]
        ].to_string(
            index=False
        )
    )

    # ----------------------------------------------------------------------
    # 2. ÁLLOMÁSONKÉNTI Tmean évszakos eredmények
    # ----------------------------------------------------------------------

    station_tmean = eredmeny[
        (
            eredmeny[
                "scope"
            ]
            == "station"
        )
        & (
            eredmeny[
                "variable"
            ]
            == "tmean"
        )
        & (
            eredmeny[
                "season"
            ]
            != "ALL"
        )
    ].copy()

    print()
    print("=" * 110)
    print("STATION TMEAN — SZEZONÁLIS RAW VS CORRECTED BIAS")
    print("=" * 110)

    print(
        station_tmean[
            [
                "scope_id",
                "season",
                "n",
                "raw_rmse_c",
                "corrected_rmse_c",
                "raw_bias_c",
                "corrected_bias_c",
            ]
        ].to_string(
            index=False
        )
    )

    # ----------------------------------------------------------------------
    # 3. PRIMARY_POOLED Tmin / Tmean / Tmax évszakos bias
    # ----------------------------------------------------------------------

    primary_evszakos = eredmeny[
        (
            eredmeny[
                "scope_id"
            ]
            == "PRIMARY_POOLED"
        )
        & (
            eredmeny[
                "season"
            ]
            != "ALL"
        )
    ].copy()

    print()
    print("=" * 110)
    print("PRIMARY_POOLED — TMIN / TMEAN / TMAX SZEZONÁLIS BIAS")
    print("=" * 110)

    print(
        primary_evszakos[
            [
                "variable",
                "season",
                "raw_bias_c",
                "corrected_bias_c",
                "raw_rmse_c",
                "corrected_rmse_c",
            ]
        ].to_string(
            index=False
        )
    )

    # ----------------------------------------------------------------------
    # 4. Stabilitási diagnosztika
    #
    # Megnézzük, volt-e olyan PRIMARY_POOLED Tmean évszak,
    # ahol a fix korrekció rontotta az RMSE-t.
    # ----------------------------------------------------------------------

    evszakos_tmean = primary_tmean[
        primary_tmean[
            "season"
        ]
        != "ALL"
    ]

    romlo = evszakos_tmean[
        evszakos_tmean[
            "rmse_improvement_c"
        ]
        < 0
    ]

    print()
    print("=" * 110)
    print("SZEZONÁLIS STABILITÁSI ELLENŐRZÉS")
    print("=" * 110)

    if romlo.empty:

        print(
            "A 6.0 °C/km-es közös korrekció minden évszakban "
            "csökkentette a PRIMARY_POOLED Tmean RMSE-t."
        )

    else:

        print(
            "FIGYELEM: a korrekció a következő évszak(ok)ban "
            "növelte a PRIMARY_POOLED Tmean RMSE-t:"
        )

        print(
            romlo[
                [
                    "season",
                    "raw_rmse_c",
                    "corrected_rmse_c",
                    "rmse_improvement_c",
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
    Lefuttatja a teljes FVG szezonális hőmérsékleti vizsgálatot.
    """

    print("=" * 110)

    print(
        "FVG ERA5 HŐMÉRSÉKLETI BIAS SZEZONÁLIS VIZSGÁLATA"
    )

    print("=" * 110)

    print()

    print(
        "Rögzített elevation-correction sensitivity paraméter: "
        f"{LAPSE_RATE_C_PER_KM:.1f} °C/km"
    )

    print()

    print(
        "Illesztett napi ERA5 ↔ FVG adatok betöltése..."
    )

    napi_adat = (
        napi_adatok_betoltese()
    )

    print(
        "Elevation mismatch betöltése..."
    )

    magassag = (
        magassag_adatok_betoltese()
    )

    print(
        "Elevation mismatch hozzárendelése..."
    )

    adat = magassag_hozzarendelese(
        napi_adat=napi_adat,
        magassag=magassag,
    )

    print(
        "Korrigált ERA5 hőmérsékletek létrehozása..."
    )

    adat = (
        korrigalt_homersekletek_letrehozasa(
            adat
        )
    )

    bemenet_ellenorzese(
        adat
    )

    print()

    print(
        "Szezonális metrikák számítása..."
    )

    eredmeny = szezonalis_elemzes(
        adat
    )

    VALIDACIOS_KONYVTAR.mkdir(
        parents=True,
        exist_ok=True,
    )

    eredmeny.to_csv(
        KIMENET_FAJL,
        index=False,
    )

    eredmenyek_kiirasa(
        eredmeny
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
        "FVG SZEZONÁLIS HŐMÉRSÉKLETI VIZSGÁLAT BEFEJEZVE ✅"
    )


if __name__ == "__main__":
    main()