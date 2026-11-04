"""
FVG ERA5 hőmérséklet magasságkorrekciós sensitivity teszt
==========================================================

Cél
---
Megvizsgálni, hogy az ARPA FVG / OSMER állomások és a hozzájuk rendelt
ERA5 gridcellák közötti modellmagasság-különbség figyelembevétele
mennyire csökkenti a napi hőmérsékleti hibát.

Vizsgált állomások
------------------
PRIMARY:
    ENE  Enemonzo
    PIA  Piancavallo

SENSITIVITY:
    FSP  Forni di Sopra

Kiinduló magasságkülönbség
--------------------------
A korábban elkészített diagnosztika szerint:

    elevation_difference_m
        =
    ERA5 elevation - station elevation

Pozitív érték:
    az ERA5 modellfelszín magasabban van az állomásnál.

Negatív érték:
    az ERA5 modellfelszín alacsonyabban van az állomásnál.

Magasságkorrekció
-----------------
A sensitivity tesztben:

    corrected_era5_temperature
        =
    raw_era5_temperature
        +
    lapse_rate_c_per_km
        *
    elevation_difference_m / 1000

Példa:

    station elevation = 500 m
    ERA5 elevation    = 1500 m

    elevation difference = +1000 m

Ha a lapse rate 6 °C/km:

    corrected ERA5 = raw ERA5 + 6 °C

Ez azért helyes előjelű, mert a magasabban fekvő ERA5 modellfelszín
nyers hőmérséklete várhatóan hidegebb a lentebb fekvő állomásnál.

FONTOS
------
Ez sensitivity vizsgálat.

A numerikusan legjobb lapse rate:

    - NEM tekintendő univerzális fizikai lapse rate-nek;
    - NEM tekintendő lokálisan mért légköri hőmérsékleti gradiensnek;
    - azt mutatja meg, milyen egyszerű magasságkorrekció csökkenti
      legjobban az ERA5 ↔ állomás eltérést ebben az adathalmazban.

Tesztelt lapse rate-ek
----------------------
0.0 ... 8.0 °C/km, 0.5 °C/km lépésközzel.

A 0.0 °C/km eredmény a nyers baseline.

Vizsgált változók
-----------------
    Tmin
    Tmean
    Tmax

Metrikák
--------
    n
    MAE
    RMSE
    bias
    Pearson r

Scope-ok
--------
1. Egyedi állomások:
       ENE
       PIA
       FSP

2. PRIMARY_POOLED:
       ENE + PIA

   Ez a fő FVG eredmény, mivel ez a két elsődleges referenciaállomás.

3. ALL_WITH_SENSITIVITY:
       ENE + PIA + FSP

   Ez külön érzékenységi összesítés.

Fő optimalizációs eredmény
--------------------------
A script a PRIMARY_POOLED Tmean RMSE minimumát használja a fő
"best tested lapse rate" meghatározására.

Kimenetek
---------
data/processed/stations/fvg/validation/
    fvg_temperature_elevation_correction_sensitivity.csv

data/processed/stations/fvg/validation/
    fvg_temperature_elevation_correction_best.csv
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
# 2. BEMENETI ÉS KIMENETI FÁJLOK
# ============================================================================

PROJEKT_GYOKER = Path(__file__).resolve().parents[1]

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

SENSITIVITY_KIMENET = (
    VALIDACIOS_KONYVTAR
    / "fvg_temperature_elevation_correction_sensitivity.csv"
)

BEST_KIMENET = (
    VALIDACIOS_KONYVTAR
    / "fvg_temperature_elevation_correction_best.csv"
)


# ============================================================================
# 3. ÁLLOMÁSCSOPORTOK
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
# 4. TESZTELT LAPSE RATE ÉRTÉKEK
# ============================================================================
#
# 0.0:
#     baseline, nincs magasságkorrekció
#
# 0.5 °C/km-es lépésközzel megyünk 8.0 °C/km-ig.
#
# Ez kellően sűrű sensitivity grid ahhoz, hogy lássuk az optimum
# környezetét, miközben nem sugall hamis fizikai pontosságot.

LAPSE_RATE_EK = [
    round(
        index * 0.5,
        1,
    )
    for index in range(17)
]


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
# 6. METRIKASZÁMÍTÁS
# ============================================================================


def metrikak_szamitasa(
    megfigyelt: pd.Series,
    becsult: pd.Series,
) -> dict:
    """
    Folytonos hőmérsékleti validációs metrikák számítása.

    Bias definíció:

        bias = ERA5 - station

    A korrigált ERA5 esetében természetesen:

        bias = corrected ERA5 - station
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

        korrelacio = float(
            parok[
                "station"
            ].corr(
                parok[
                    "era5"
                ]
            )
        )

    else:

        korrelacio = np.nan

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

        "pearson_r": korrelacio,
    }


# ============================================================================
# 7. BEMENETEK BETÖLTÉSE
# ============================================================================


def napi_adatok_betoltese() -> pd.DataFrame:
    """
    Betölti az ERA5 és FVG station adatok már elkészült,
    napi szinten illesztett állományát.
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
        "temp_min_c",
        "temp_mean_c",
        "temp_max_c",
        "era5_temp_min_c",
        "era5_temp_mean_c",
        "era5_temp_max_c",
    }

    hianyzo = (
        szukseges_oszlopok
        - set(
            adat.columns
        )
    )

    if hianyzo:

        raise RuntimeError(
            "Hiányzó oszlopok az illesztett napi adatokból: "
            f"{sorted(hianyzo)}"
        )

    adat = adat[
        adat[
            "station_code"
        ].isin(
            OSSZES_ALLOMAS
        )
    ].copy()

    return adat


def magassag_adatok_betoltese() -> pd.DataFrame:
    """
    Betölti a station ↔ ERA5 modellmagasság diagnosztikát.
    """

    if not MAGASSAG_FAJL.exists():

        raise FileNotFoundError(
            "Nem található az FVG elevation mismatch fájl:\n"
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

    hianyzo = (
        szukseges_oszlopok
        - set(
            adat.columns
        )
    )

    if hianyzo:

        raise RuntimeError(
            "Hiányzó elevation oszlopok: "
            f"{sorted(hianyzo)}"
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
# 8. MAGASSÁG ADATOK HOZZÁRENDELÉSE A NAPI SOROKHOZ
# ============================================================================


def magassag_hozzarendelese(
    napi_adat: pd.DataFrame,
    magassag: pd.DataFrame,
) -> pd.DataFrame:
    """
    A napi station–ERA5 párokhoz hozzáadja a station és ERA5
    modellmagasságot, valamint a kettő különbségét.
    """

    magassag_szukitett = magassag[
        [
            "station_code",
            "station_elevation_m",
            "era5_elevation_m",
            "elevation_difference_m",
        ]
    ].copy()

    eredmeny = napi_adat.merge(
        magassag_szukitett,
        on="station_code",
        how="left",
        validate="m:1",
    )

    hianyzo_magassag = (
        eredmeny[
            "elevation_difference_m"
        ].isna()
    )

    if hianyzo_magassag.any():

        hianyzo_allomasok = sorted(
            eredmeny.loc[
                hianyzo_magassag,
                "station_code",
            ]
            .unique()
            .tolist()
        )

        raise RuntimeError(
            "Hiányzó elevation mismatch a következő "
            f"állomásokhoz: {hianyzo_allomasok}"
        )

    return eredmeny


# ============================================================================
# 9. MAGASSÁGKORREKCIÓ
# ============================================================================


def korrigalt_era5(
    nyers_era5: pd.Series,
    magassagkulonbseg_m: pd.Series,
    lapse_rate_c_per_km: float,
) -> pd.Series:
    """
    Egyszerű elevation sensitivity korrekció.

    Képlet:

        corrected ERA5
            =
        raw ERA5
            +
        lapse rate
            *
        (ERA5 elevation - station elevation) / 1000

    A képlet előjele fontos.

    Ha az ERA5 modellfelszín magasabb az állomásnál:

        elevation_difference > 0

    akkor a nyers ERA5 jellemzően hidegebb lehet, ezért pozitív
    hőmérsékleti korrekciót alkalmazunk.
    """

    korrekcio = (
        lapse_rate_c_per_km
        * magassagkulonbseg_m
        / 1000.0
    )

    return (
        nyers_era5
        + korrekcio
    )


# ============================================================================
# 10. EGY ADATCSOPORT KIÉRTÉKELÉSE
# ============================================================================


def csoport_kiertekelese(
    adat: pd.DataFrame,
    scope: str,
    scope_id: str,
    valtozo: str,
    lapse_rate: float,
) -> dict:
    """
    Egy adott:

        scope × változó × lapse rate

    kombinációra kiszámítja a korrigált ERA5 metrikákat.
    """

    valtozo_definicio = (
        HOMERSEKLETI_VALTOZOK[
            valtozo
        ]
    )

    station_oszlop = (
        valtozo_definicio[
            "station"
        ]
    )

    era5_oszlop = (
        valtozo_definicio[
            "era5"
        ]
    )

    korrigalt = korrigalt_era5(
        nyers_era5=adat[
            era5_oszlop
        ],

        magassagkulonbseg_m=adat[
            "elevation_difference_m"
        ],

        lapse_rate_c_per_km=(
            lapse_rate
        ),
    )

    metrikak = metrikak_szamitasa(
        megfigyelt=adat[
            station_oszlop
        ],
        becsult=korrigalt,
    )

    return {
        "scope": scope,
        "scope_id": scope_id,
        "variable": valtozo,
        "lapse_rate_c_per_km": (
            lapse_rate
        ),
        **metrikak,
    }


# ============================================================================
# 11. TELJES SENSITIVITY TESZT
# ============================================================================


def sensitivity_teszt(
    adat: pd.DataFrame,
) -> pd.DataFrame:
    """
    Lefuttatja az összes lapse rate-et:

    - állomásonként;
    - PRIMARY_POOLED scope-on;
    - ALL_WITH_SENSITIVITY scope-on;
    - Tmin / Tmean / Tmax változókra.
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
                "Nincs napi adat a következő állomáshoz: "
                f"{allomas_kod}"
            )

        for valtozo in (
            HOMERSEKLETI_VALTOZOK
        ):

            for lapse_rate in (
                LAPSE_RATE_EK
            ):

                rekordok.append(
                    csoport_kiertekelese(
                        adat=allomas_adat,
                        scope="station",
                        scope_id=allomas_kod,
                        valtozo=valtozo,
                        lapse_rate=lapse_rate,
                    )
                )

    # ----------------------------------------------------------------------
    # B) Elsődleges állomások pooled eredménye
    #
    # ENE + PIA
    #
    # Ez lesz a fő FVG sensitivity eredmény.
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

        for lapse_rate in (
            LAPSE_RATE_EK
        ):

            rekordok.append(
                csoport_kiertekelese(
                    adat=primary_adat,
                    scope="pooled",
                    scope_id="PRIMARY_POOLED",
                    valtozo=valtozo,
                    lapse_rate=lapse_rate,
                )
            )

    # ----------------------------------------------------------------------
    # C) Primary + sensitivity együtt
    #
    # ENE + PIA + FSP
    #
    # Ezt külön tartjuk, hogy FSP ne változtassa meg észrevétlenül
    # a két elsődleges állomás fő eredményét.
    # ----------------------------------------------------------------------

    for valtozo in (
        HOMERSEKLETI_VALTOZOK
    ):

        for lapse_rate in (
            LAPSE_RATE_EK
        ):

            rekordok.append(
                csoport_kiertekelese(
                    adat=adat,
                    scope="pooled",
                    scope_id="ALL_WITH_SENSITIVITY",
                    valtozo=valtozo,
                    lapse_rate=lapse_rate,
                )
            )

    return pd.DataFrame(
        rekordok
    )


# ============================================================================
# 12. LEGJOBB TESZTELT LAPSE RATE-EK
# ============================================================================


def legjobb_ertekek(
    eredmenyek: pd.DataFrame,
) -> pd.DataFrame:
    """
    Minden scope × variable kombinációra kiválasztja a legkisebb
    RMSE-t adó tesztelt lapse rate-et.

    Döntetlen esetén a kisebb lapse rate marad.
    """

    rendezett = (
        eredmenyek
        .sort_values(
            [
                "scope",
                "scope_id",
                "variable",
                "rmse_c",
                "lapse_rate_c_per_km",
            ]
        )
    )

    legjobb = (
        rendezett
        .groupby(
            [
                "scope",
                "scope_id",
                "variable",
            ],
            as_index=False,
        )
        .first()
    )

    return legjobb


# ============================================================================
# 13. BASELINE ↔ BEST JAVULÁS
# ============================================================================


def best_javulas_kiegeszitese(
    teljes: pd.DataFrame,
    legjobb: pd.DataFrame,
) -> pd.DataFrame:
    """
    A legjobb eredmények mellé hozzáadja a 0.0 °C/km baseline
    MAE / RMSE / bias értékeket és a javulás mértékét.
    """

    baseline = teljes[
        teljes[
            "lapse_rate_c_per_km"
        ]
        == 0.0
    ][
        [
            "scope",
            "scope_id",
            "variable",
            "mae_c",
            "rmse_c",
            "bias_c",
        ]
    ].copy()

    baseline = baseline.rename(
        columns={
            "mae_c": "baseline_mae_c",
            "rmse_c": "baseline_rmse_c",
            "bias_c": "baseline_bias_c",
        }
    )

    eredmeny = legjobb.merge(
        baseline,
        on=[
            "scope",
            "scope_id",
            "variable",
        ],
        how="left",
        validate="1:1",
    )

    eredmeny[
        "rmse_improvement_c"
    ] = (
        eredmeny[
            "baseline_rmse_c"
        ]
        - eredmeny[
            "rmse_c"
        ]
    )

    eredmeny[
        "mae_improvement_c"
    ] = (
        eredmeny[
            "baseline_mae_c"
        ]
        - eredmeny[
            "mae_c"
        ]
    )

    eredmeny[
        "absolute_bias_reduction_c"
    ] = (
        eredmeny[
            "baseline_bias_c"
        ].abs()
        - eredmeny[
            "bias_c"
        ].abs()
    )

    return eredmeny


# ============================================================================
# 14. EREDMÉNYEK KIÍRÁSA
# ============================================================================


def eredmenyek_kiirasa(
    teljes: pd.DataFrame,
    best: pd.DataFrame,
) -> None:
    """
    A sensitivity teszt legfontosabb eredményeinek kiírása.
    """

    print()
    print("=" * 110)
    print("FVG TEMPERATURE ELEVATION-CORRECTION SENSITIVITY")
    print("=" * 110)

    print()

    print(
        "Tesztelt lapse rate-ek:"
    )

    print(
        ", ".join(
            f"{ertek:.1f}"
            for ertek in LAPSE_RATE_EK
        )
        + " °C/km"
    )

    # ----------------------------------------------------------------------
    # Tmean teljes sensitivity görbe a két fő pooled scope-ra.
    # ----------------------------------------------------------------------

    print()
    print("=" * 110)
    print("PRIMARY_POOLED TMEAN SENSITIVITY")
    print("=" * 110)

    primary_tmean = teljes[
        (
            teljes[
                "scope_id"
            ]
            == "PRIMARY_POOLED"
        )
        & (
            teljes[
                "variable"
            ]
            == "tmean"
        )
    ]

    print(
        primary_tmean[
            [
                "lapse_rate_c_per_km",
                "n",
                "mae_c",
                "rmse_c",
                "bias_c",
                "pearson_r",
            ]
        ].to_string(
            index=False
        )
    )

    print()
    print("=" * 110)
    print("BEST LAPSE RATE — STATION × VARIABLE")
    print("=" * 110)

    station_best = best[
        best[
            "scope"
        ]
        == "station"
    ]

    print(
        station_best[
            [
                "scope_id",
                "variable",
                "lapse_rate_c_per_km",
                "baseline_mae_c",
                "mae_c",
                "baseline_rmse_c",
                "rmse_c",
                "baseline_bias_c",
                "bias_c",
            ]
        ].to_string(
            index=False
        )
    )

    print()
    print("=" * 110)
    print("BEST LAPSE RATE — POOLED")
    print("=" * 110)

    pooled_best = best[
        best[
            "scope"
        ]
        == "pooled"
    ]

    print(
        pooled_best[
            [
                "scope_id",
                "variable",
                "lapse_rate_c_per_km",
                "baseline_mae_c",
                "mae_c",
                "baseline_rmse_c",
                "rmse_c",
                "baseline_bias_c",
                "bias_c",
                "rmse_improvement_c",
            ]
        ].to_string(
            index=False
        )
    )

    # ----------------------------------------------------------------------
    # A dolgozat szempontjából fő FVG eredmény:
    #
    # PRIMARY_POOLED + Tmean.
    # ----------------------------------------------------------------------

    fo_eredmeny = best[
        (
            best[
                "scope_id"
            ]
            == "PRIMARY_POOLED"
        )
        & (
            best[
                "variable"
            ]
            == "tmean"
        )
    ]

    if len(
        fo_eredmeny
    ) != 1:

        raise RuntimeError(
            "Nem található egyértelmű PRIMARY_POOLED "
            "Tmean best eredmény."
        )

    sor = fo_eredmeny.iloc[0]

    print()
    print("=" * 110)
    print("FŐ FVG LAPSE-RATE EREDMÉNY")
    print("=" * 110)

    print(
        "Primary állomások: ENE + PIA"
    )

    print(
        "Változó: Tmean"
    )

    print(
        "Legjobb tesztelt lapse rate: "
        f"{sor['lapse_rate_c_per_km']:.1f} °C/km"
    )

    print(
        "Baseline RMSE: "
        f"{sor['baseline_rmse_c']:.4f} °C"
    )

    print(
        "Korrigált RMSE: "
        f"{sor['rmse_c']:.4f} °C"
    )

    print(
        "RMSE javulás: "
        f"{sor['rmse_improvement_c']:.4f} °C"
    )

    print(
        "Baseline bias: "
        f"{sor['baseline_bias_c']:+.4f} °C"
    )

    print(
        "Korrigált bias: "
        f"{sor['bias_c']:+.4f} °C"
    )

    print()

    print(
        "FONTOS: a legjobb numerikus lapse rate sensitivity-paraméter, "
        "nem univerzális vagy fizikailag mért légköri lapse rate."
    )


# ============================================================================
# 15. FŐPROGRAM
# ============================================================================


def main() -> None:
    """
    Lefuttatja az FVG elevation-correction sensitivity tesztet.
    """

    print("=" * 110)

    print(
        "FVG ERA5 HŐMÉRSÉKLET MAGASSÁGKORREKCIÓS SENSITIVITY TESZT"
    )

    print("=" * 110)

    print()

    print(
        "Illesztett napi ERA5 ↔ FVG adatok betöltése..."
    )

    napi_adat = (
        napi_adatok_betoltese()
    )

    print(
        f"Napi sorok: {len(napi_adat):,}"
    )

    print()

    print(
        "Station ↔ ERA5 elevation mismatch betöltése..."
    )

    magassag = (
        magassag_adatok_betoltese()
    )

    print()

    print(
        magassag[
            [
                "station_code",
                "station_elevation_m",
                "era5_elevation_m",
                "elevation_difference_m",
            ]
        ].to_string(
            index=False
        )
    )

    print()

    print(
        "Magasságadatok hozzárendelése..."
    )

    adat = magassag_hozzarendelese(
        napi_adat=napi_adat,
        magassag=magassag,
    )

    print(
        "Sensitivity teszt futtatása..."
    )

    teljes_eredmeny = (
        sensitivity_teszt(
            adat
        )
    )

    best = (
        legjobb_ertekek(
            teljes_eredmeny
        )
    )

    best = (
        best_javulas_kiegeszitese(
            teljes=teljes_eredmeny,
            legjobb=best,
        )
    )

    VALIDACIOS_KONYVTAR.mkdir(
        parents=True,
        exist_ok=True,
    )

    teljes_eredmeny.to_csv(
        SENSITIVITY_KIMENET,
        index=False,
    )

    best.to_csv(
        BEST_KIMENET,
        index=False,
    )

    eredmenyek_kiirasa(
        teljes=teljes_eredmeny,
        best=best,
    )

    print()
    print("=" * 110)
    print("MENTETT FÁJLOK")
    print("=" * 110)

    print(
        SENSITIVITY_KIMENET
    )

    print(
        BEST_KIMENET
    )

    print()

    print(
        "FVG ELEVATION-CORRECTION SENSITIVITY TESZT BEFEJEZVE ✅"
    )


if __name__ == "__main__":
    main()