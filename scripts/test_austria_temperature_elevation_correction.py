"""
Austria ERA5 hőmérsékleti elevation-correction sensitivity
===========================================================

Cél
---
Annak vizsgálata, hogy az ERA5 és a GeoSphere Austria
állomások közötti hőmérsékleti eltérés milyen mértékben
csökkenthető az ERA5 modellmagasság és az állomásmagasság
különbségének figyelembevételével.

Vizsgált állomások
------------------
PRIMARY:

    55  Lienz
    130 Sillian

SENSITIVITY:

    185 St. Jakob im Defereggental

Korrekció
---------
A korrigált ERA5 hőmérséklet:

    corrected_era5
        =
    raw_era5
        +
    lapse_rate
        *
    elevation_difference_m / 1000

ahol:

    elevation_difference_m
        =
    ERA5 elevation
        -
    station elevation

Ha az ERA5 modellfelszín magasabban van az állomásnál,
a korrekció pozitív, tehát melegíti az ERA5 hőmérsékletet.

Tesztelt sensitivity-paraméterek
--------------------------------
    0.0 ... 8.0 °C/km

0.5 °C/km lépésközzel.

FONTOS
------
Az itt numerikusan optimális érték:

    - nem univerzális fizikai lapse rate;
    - nem közvetlen atmoszférikus vertikális gradiensmérés;
    - kizárólag az adott validációs mintán vizsgált
      elevation-correction sensitivity paraméter.

Vizsgált változók
-----------------
    Tmin
    Tmean
    Tmax

Scope-ok
--------
STATION:
    Lienz
    Sillian
    St. Jakob

PRIMARY_POOLED:
    Lienz + Sillian

ALL_WITH_SENSITIVITY:
    Lienz + Sillian + St. Jakob

Fő optimalizációs kritérium
---------------------------
A dolgozat szempontjából a fő sensitivity eredmény:

    PRIMARY_POOLED
    Tmean
    minimum RMSE

Kimenetek
---------
data/processed/stations/austria/validation/

    austria_temperature_elevation_correction_sensitivity.csv

    austria_temperature_elevation_correction_best.csv
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd


# ============================================================================
# 1. PROJEKTÚTVONALAK
# ============================================================================

PROJEKT_GYOKER = Path(
    __file__
).resolve().parents[1]

VALIDACIOS_KONYVTAR = (
    PROJEKT_GYOKER
    / "data"
    / "processed"
    / "stations"
    / "austria"
    / "validation"
)

ILLESZTETT_FAJL = (
    VALIDACIOS_KONYVTAR
    / "austria_era5_aligned_daily_2010_2025.parquet"
)

MAGASSAG_FAJL = (
    VALIDACIOS_KONYVTAR
    / "austria_era5_elevation_mismatch.csv"
)

SENSITIVITY_KIMENET = (
    VALIDACIOS_KONYVTAR
    / "austria_temperature_elevation_correction_sensitivity.csv"
)

BEST_KIMENET = (
    VALIDACIOS_KONYVTAR
    / "austria_temperature_elevation_correction_best.csv"
)


# ============================================================================
# 2. ÁLLOMÁSCSOPORTOK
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
# 3. TESZTELT LAPSE-RATE ÉRTÉKEK
# ============================================================================

LAPSE_RATE_ERTEKEK = [
    ertek / 2.0
    for ertek
    in range(
        0,
        17,
    )
]


# ============================================================================
# 4. HŐMÉRSÉKLETI VÁLTOZÓK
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
# 5. METRIKÁK
# ============================================================================


def metrikak_szamitasa(
    megfigyelt: pd.Series,
    becsult: pd.Series,
) -> dict:
    """
    Folytonos hőmérsékleti validációs metrikák.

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
            "mae": np.nan,
            "rmse": np.nan,
            "bias": np.nan,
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
            parok["station"].corr(
                parok["era5"]
            )
        )

    else:

        pearson_r = np.nan

    return {
        "n": int(
            len(parok)
        ),
        "mae": mae,
        "rmse": rmse,
        "bias": bias,
        "pearson_r": pearson_r,
    }


# ============================================================================
# 6. ADATOK BETÖLTÉSE
# ============================================================================


def adatok_betoltese() -> pd.DataFrame:
    """
    Betölti az Austria ↔ ERA5 napi illesztett adatokat és hozzáadja
    az ERA5-grid ↔ station elevation difference értékét.
    """

    if not ILLESZTETT_FAJL.exists():

        raise FileNotFoundError(
            "Nem található az Austria aligned napi fájl:\n"
            f"{ILLESZTETT_FAJL}"
        )

    if not MAGASSAG_FAJL.exists():

        raise FileNotFoundError(
            "Nem található az Austria elevation mismatch fájl:\n"
            f"{MAGASSAG_FAJL}"
        )

    napi = pd.read_parquet(
        ILLESZTETT_FAJL
    )

    magassag = pd.read_csv(
        MAGASSAG_FAJL
    )

    napi[
        "station_id"
    ] = pd.to_numeric(
        napi[
            "station_id"
        ],
        errors="coerce",
    ).astype(
        "Int64"
    )

    magassag[
        "station_id"
    ] = pd.to_numeric(
        magassag[
            "station_id"
        ],
        errors="coerce",
    ).astype(
        "Int64"
    )

    szukseges_napi = {
        "station_id",
        "station_name",
        "validation_role",
        "temp_min_c",
        "temp_mean_c",
        "temp_max_c",
        "era5_temp_min_c",
        "era5_temp_mean_c",
        "era5_temp_max_c",
    }

    hianyzo_napi = (
        szukseges_napi
        - set(
            napi.columns
        )
    )

    if hianyzo_napi:

        raise RuntimeError(
            "Hiányzó aligned napi oszlopok: "
            f"{sorted(hianyzo_napi)}"
        )

    szukseges_magassag = {
        "station_id",
        "station_elevation_m",
        "era5_elevation_m",
        "elevation_difference_m",
    }

    hianyzo_magassag = (
        szukseges_magassag
        - set(
            magassag.columns
        )
    )

    if hianyzo_magassag:

        raise RuntimeError(
            "Hiányzó elevation mismatch oszlopok: "
            f"{sorted(hianyzo_magassag)}"
        )

    napi = napi[
        napi[
            "station_id"
        ].isin(
            OSSZES_ALLOMAS
        )
    ].copy()

    magassag = magassag[
        magassag[
            "station_id"
        ].isin(
            OSSZES_ALLOMAS
        )
    ][
        [
            "station_id",
            "station_elevation_m",
            "era5_elevation_m",
            "elevation_difference_m",
        ]
    ].copy()

    if magassag[
        "station_id"
    ].duplicated().any():

        raise RuntimeError(
            "Duplikált station_id az elevation mismatch fájlban."
        )

    eredmeny = napi.merge(
        magassag,
        on="station_id",
        how="left",
        validate="m:1",
    )

    if eredmeny[
        "elevation_difference_m"
    ].isna().any():

        raise RuntimeError(
            "Hiányzó elevation_difference_m található."
        )

    return eredmeny


# ============================================================================
# 7. SCOPE LISTA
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
    Validációs scope-ok előállítása.
    """

    scope_ok = []

    for station_id in (
        OSSZES_ALLOMAS
    ):

        reszadat = adat[
            adat[
                "station_id"
            ]
            == station_id
        ].copy()

        scope_ok.append(
            (
                "station",
                str(
                    station_id
                ),
                reszadat,
            )
        )

    primary = adat[
        adat[
            "station_id"
        ].isin(
            PRIMARY_ALLOMASOK
        )
    ].copy()

    scope_ok.append(
        (
            "pooled",
            "PRIMARY_POOLED",
            primary,
        )
    )

    minden = adat[
        adat[
            "station_id"
        ].isin(
            OSSZES_ALLOMAS
        )
    ].copy()

    scope_ok.append(
        (
            "pooled",
            "ALL_WITH_SENSITIVITY",
            minden,
        )
    )

    return scope_ok


# ============================================================================
# 8. TELJES SENSITIVITY TESZT
# ============================================================================


def sensitivity_elemzes(
    adat: pd.DataFrame,
) -> pd.DataFrame:
    """
    Minden scope × hőmérsékleti változó × lapse-rate kombinációra
    kiszámítja a validációs metrikákat.
    """

    rekordok = []

    for (
        scope,
        scope_id,
        reszadat,
    ) in scope_lista(
        adat
    ):

        if scope == "station":

            meta = reszadat.iloc[
                0
            ]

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

            station_oszlop = (
                definicio[
                    "station"
                ]
            )

            era5_oszlop = (
                definicio[
                    "era5"
                ]
            )

            for lapse_rate in (
                LAPSE_RATE_ERTEKEK
            ):

                korrigalt = (
                    reszadat[
                        era5_oszlop
                    ]
                    +
                    lapse_rate
                    * reszadat[
                        "elevation_difference_m"
                    ]
                    / 1000.0
                )

                metrikak = (
                    metrikak_szamitasa(
                        megfigyelt=reszadat[
                            station_oszlop
                        ],
                        becsult=korrigalt,
                    )
                )

                rekordok.append(
                    {
                        "scope": scope,
                        "scope_id": scope_id,
                        "station_name": (
                            station_name
                        ),
                        "validation_role": (
                            validation_role
                        ),
                        "variable": valtozo,
                        "lapse_rate_c_per_km": (
                            lapse_rate
                        ),
                        **metrikak,
                    }
                )

    return pd.DataFrame(
        rekordok
    )


# ============================================================================
# 9. LEGJOBB ÉRTÉKEK
# ============================================================================


def legjobb_ertekek(
    sensitivity: pd.DataFrame,
) -> pd.DataFrame:
    """
    Minden scope × variable kombinációhoz kiválasztja a minimum
    RMSE-t adó tesztelt sensitivity-paramétert.

    A baseline a 0.0 °C/km sor.
    """

    rekordok = []

    csoportok = sensitivity.groupby(
        [
            "scope",
            "scope_id",
            "variable",
        ],
        sort=False,
    )

    for (
        scope,
        scope_id,
        variable,
    ), tabla in csoportok:

        tabla = tabla.sort_values(
            [
                "rmse",
                "lapse_rate_c_per_km",
            ]
        )

        best = tabla.iloc[
            0
        ]

        baseline_sor = tabla[
            tabla[
                "lapse_rate_c_per_km"
            ]
            == 0.0
        ]

        if len(
            baseline_sor
        ) != 1:

            raise RuntimeError(
                "Nem található egyértelmű 0.0 °C/km baseline."
            )

        baseline = baseline_sor.iloc[
            0
        ]

        rmse_javulas = (
            baseline[
                "rmse"
            ]
            - best[
                "rmse"
            ]
        )

        mae_javulas = (
            baseline[
                "mae"
            ]
            - best[
                "mae"
            ]
        )

        rmse_javulas_pct = (
            rmse_javulas
            / baseline[
                "rmse"
            ]
            * 100.0
        )

        mae_javulas_pct = (
            mae_javulas
            / baseline[
                "mae"
            ]
            * 100.0
        )

        rekordok.append(
            {
                "scope": scope,
                "scope_id": scope_id,
                "station_name": best[
                    "station_name"
                ],
                "validation_role": best[
                    "validation_role"
                ],
                "variable": variable,

                "best_lapse_rate_c_per_km": (
                    best[
                        "lapse_rate_c_per_km"
                    ]
                ),

                "n": int(
                    best[
                        "n"
                    ]
                ),

                "baseline_mae": (
                    baseline[
                        "mae"
                    ]
                ),

                "corrected_mae": (
                    best[
                        "mae"
                    ]
                ),

                "mae_improvement": (
                    mae_javulas
                ),

                "mae_improvement_pct": (
                    mae_javulas_pct
                ),

                "baseline_rmse": (
                    baseline[
                        "rmse"
                    ]
                ),

                "corrected_rmse": (
                    best[
                        "rmse"
                    ]
                ),

                "rmse_improvement": (
                    rmse_javulas
                ),

                "rmse_improvement_pct": (
                    rmse_javulas_pct
                ),

                "baseline_bias": (
                    baseline[
                        "bias"
                    ]
                ),

                "corrected_bias": (
                    best[
                        "bias"
                    ]
                ),

                "baseline_pearson_r": (
                    baseline[
                        "pearson_r"
                    ]
                ),

                "corrected_pearson_r": (
                    best[
                        "pearson_r"
                    ]
                ),
            }
        )

    return pd.DataFrame(
        rekordok
    )


# ============================================================================
# 10. EREDMÉNYEK KIÍRÁSA
# ============================================================================


def eredmenyek_kiirasa(
    sensitivity: pd.DataFrame,
    best: pd.DataFrame,
) -> None:
    """
    A dolgozat szempontjából fontos sensitivity eredményeket írja ki.
    """

    # ----------------------------------------------------------------------
    # PRIMARY_POOLED Tmean teljes görbe.
    # ----------------------------------------------------------------------

    primary_tmean = sensitivity[
        (
            sensitivity[
                "scope_id"
            ]
            == "PRIMARY_POOLED"
        )
        &
        (
            sensitivity[
                "variable"
            ]
            == "tmean"
        )
    ].sort_values(
        "lapse_rate_c_per_km"
    )

    print()
    print("=" * 120)
    print("PRIMARY_POOLED TMEAN — TELJES SENSITIVITY")
    print("=" * 120)

    print(
        primary_tmean[
            [
                "lapse_rate_c_per_km",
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

    # ----------------------------------------------------------------------
    # Station × variable optimum.
    # ----------------------------------------------------------------------

    station_best = best[
        best[
            "scope"
        ]
        == "station"
    ].copy()

    print()
    print("=" * 120)
    print("LEGJOBB STATION × VARIABLE EREDMÉNYEK")
    print("=" * 120)

    print(
        station_best[
            [
                "scope_id",
                "station_name",
                "variable",
                "best_lapse_rate_c_per_km",
                "baseline_mae",
                "corrected_mae",
                "baseline_rmse",
                "corrected_rmse",
                "baseline_bias",
                "corrected_bias",
            ]
        ].to_string(
            index=False
        )
    )

    # ----------------------------------------------------------------------
    # Pooled optimumok.
    # ----------------------------------------------------------------------

    pooled_best = best[
        best[
            "scope"
        ]
        == "pooled"
    ].copy()

    print()
    print("=" * 120)
    print("LEGJOBB POOLED EREDMÉNYEK")
    print("=" * 120)

    print(
        pooled_best[
            [
                "scope_id",
                "variable",
                "best_lapse_rate_c_per_km",
                "baseline_mae",
                "corrected_mae",
                "mae_improvement_pct",
                "baseline_rmse",
                "corrected_rmse",
                "rmse_improvement_pct",
                "baseline_bias",
                "corrected_bias",
            ]
        ].to_string(
            index=False
        )
    )

    # ----------------------------------------------------------------------
    # Fő eredmény.
    # ----------------------------------------------------------------------

    fo_eredmeny = best[
        (
            best[
                "scope_id"
            ]
            == "PRIMARY_POOLED"
        )
        &
        (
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
            "Nem található egyértelmű PRIMARY_POOLED Tmean optimum."
        )

    fo = fo_eredmeny.iloc[
        0
    ]

    print()
    print("=" * 120)
    print("FŐ AUSTRIA ELEVATION-CORRECTION EREDMÉNY")
    print("=" * 120)

    print(
        "PRIMARY_POOLED Tmean"
    )

    print(
        "Legjobb tesztelt közös sensitivity-paraméter: "
        f"{fo['best_lapse_rate_c_per_km']:.1f} °C/km"
    )

    print(
        "RMSE: "
        f"{fo['baseline_rmse']:.4f} "
        "-> "
        f"{fo['corrected_rmse']:.4f} °C"
    )

    print(
        "RMSE javulás: "
        f"{fo['rmse_improvement_pct']:.2f}%"
    )

    print(
        "MAE: "
        f"{fo['baseline_mae']:.4f} "
        "-> "
        f"{fo['corrected_mae']:.4f} °C"
    )

    print(
        "MAE javulás: "
        f"{fo['mae_improvement_pct']:.2f}%"
    )

    print(
        "Bias: "
        f"{fo['baseline_bias']:+.4f} "
        "-> "
        f"{fo['corrected_bias']:+.4f} °C"
    )

    print()

    if (
        fo[
            "best_lapse_rate_c_per_km"
        ]
        in {
            min(
                LAPSE_RATE_ERTEKEK
            ),
            max(
                LAPSE_RATE_ERTEKEK
            ),
        }
    ):

        print(
            "FIGYELEM: az optimum a tesztelt tartomány "
            "határára esik."
        )

    else:

        print(
            "Az optimum nem a tesztelt tartomány határán van."
        )


# ============================================================================
# 11. FŐPROGRAM
# ============================================================================


def main() -> None:
    """
    Lefuttatja az Austria elevation-correction sensitivity tesztet.
    """

    print("=" * 120)

    print(
        "AUSTRIA ERA5 HŐMÉRSÉKLETI ELEVATION-CORRECTION SENSITIVITY"
    )

    print("=" * 120)

    print()

    print(
        "Austria ↔ ERA5 illesztett napi adatok betöltése..."
    )

    adat = adatok_betoltese()

    print(
        f"Napi sorok: {len(adat):,}"
    )

    print()

    print(
        "Tesztelt lapse-rate sensitivity értékek:"
    )

    print(
        ", ".join(
            f"{ertek:.1f}"
            for ertek
            in LAPSE_RATE_ERTEKEK
        )
        + " °C/km"
    )

    print()

    print(
        "Sensitivity metrikák számítása..."
    )

    sensitivity = sensitivity_elemzes(
        adat
    )

    print(
        "Legjobb értékek kiválasztása..."
    )

    best = legjobb_ertekek(
        sensitivity
    )

    VALIDACIOS_KONYVTAR.mkdir(
        parents=True,
        exist_ok=True,
    )

    sensitivity.to_csv(
        SENSITIVITY_KIMENET,
        index=False,
    )

    best.to_csv(
        BEST_KIMENET,
        index=False,
    )

    eredmenyek_kiirasa(
        sensitivity=sensitivity,
        best=best,
    )

    print()
    print("=" * 120)
    print("MENTETT FÁJLOK")
    print("=" * 120)

    print(
        SENSITIVITY_KIMENET
    )

    print(
        BEST_KIMENET
    )

    print()

    print(
        "AUSTRIA ELEVATION-CORRECTION SENSITIVITY BEFEJEZVE ✅"
    )


if __name__ == "__main__":
    main()