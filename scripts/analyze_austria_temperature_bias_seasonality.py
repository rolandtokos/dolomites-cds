"""
Austria ERA5 hőmérsékleti bias szezonális vizsgálata
=====================================================

Cél
---
A kiválasztott GeoSphere Austria állomások és az ERA5 közötti
hőmérsékleti eltérés szezonális szerkezetének vizsgálata.

A korábbi elevation-correction sensitivity teszt alapján a két
elsődleges osztrák referenciaállomás:

    Lienz
    Sillian

napi középhőmérsékletére a legjobb tesztelt közös érték:

    5.5 °C/km

volt.

Ebben a scriptben ezt az értéket RÖGZÍTJÜK.

Nem keresünk külön optimális lapse-rate sensitivity paramétert:

    - télre;
    - tavaszra;
    - nyárra;
    - őszre.

Célunk annak vizsgálata, hogy az egyszer meghatározott közös
5.5 °C/km korrekció mennyire stabil az év különböző részeiben.

Vizsgált állomások
------------------
PRIMARY:

    55  Lienz
    130 Sillian

SENSITIVITY:

    185 St. Jakob im Defereggental

Vizsgált változók
-----------------
    Tmin
    Tmean
    Tmax

Évszakok
--------
    DJF = december, január, február
    MAM = március, április, május
    JJA = június, július, augusztus
    SON = szeptember, október, november

Az ALL kategória a teljes 2010–2025 időszakot jelenti.

Korrekció
---------
    corrected ERA5
        =
    raw ERA5
        +
    lapse_rate
        *
    elevation_difference_m / 1000

ahol:

    elevation_difference_m
        =
    ERA5 elevation - station elevation

Rögzített közös sensitivity-paraméter:

    5.5 °C/km

FONTOS
------
Az 5.5 °C/km érték:

    - nem univerzális fizikai lapse rate;
    - nem közvetlenül mért légköri vertikális gradiens;
    - az Austria PRIMARY validációs mintán numerikusan jól
      teljesítő elevation-correction sensitivity paraméter.

Scope-ok
--------
station:
    Lienz
    Sillian
    St. Jakob

PRIMARY_POOLED:
    Lienz + Sillian

ALL_WITH_SENSITIVITY:
    Lienz + Sillian + St. Jakob

Metrikák
--------
RAW és corrected ERA5:

    n
    MAE
    RMSE
    bias
    Pearson r

Továbbá:

    MAE improvement
    MAE improvement %
    RMSE improvement
    RMSE improvement %
    abszolút bias csökkenés

Bias definíció
--------------
    ERA5 - station

Kimenet
-------
data/processed/stations/austria/validation/
    austria_temperature_seasonal_raw_vs_corrected_2010_2025.csv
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
    / "austria"
    / "validation"
)

ILLESZTETT_NAPI_FAJL = (
    VALIDACIOS_KONYVTAR
    / "austria_era5_aligned_daily_2010_2025.parquet"
)

MAGASSAG_FAJL = (
    VALIDACIOS_KONYVTAR
    / "austria_era5_elevation_mismatch.csv"
)

KIMENET_FAJL = (
    VALIDACIOS_KONYVTAR
    / "austria_temperature_seasonal_raw_vs_corrected_2010_2025.csv"
)


# ============================================================================
# 3. RÖGZÍTETT KÖZÖS PARAMÉTER
# ============================================================================

LAPSE_RATE_C_PER_KM = 5.5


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
    Meteorológiai évszak meghatározása naptári hónapból.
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
# 7. METRIKÁK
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
            "station_mean_c": np.nan,
            "era5_mean_c": np.nan,
            "mae_c": np.nan,
            "rmse_c": np.nan,
            "bias_c": np.nan,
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
    Betölti az Austria ↔ ERA5 aligned napi állományt.
    """

    if not ILLESZTETT_NAPI_FAJL.exists():

        raise FileNotFoundError(
            "Nem található az Austria aligned napi fájl:\n"
            f"{ILLESZTETT_NAPI_FAJL}"
        )

    adat = pd.read_parquet(
        ILLESZTETT_NAPI_FAJL
    )

    szukseges_oszlopok = {
        "station_id",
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
            "Hiányzó aligned napi oszlopok: "
            f"{sorted(hianyzo)}"
        )

    adat[
        "station_id"
    ] = pd.to_numeric(
        adat[
            "station_id"
        ],
        errors="coerce",
    ).astype(
        "Int64"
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

    adat[
        "month"
    ] = adat[
        "date"
    ].dt.month

    adat[
        "season"
    ] = adat[
        "month"
    ].apply(
        evszak_meghatarozasa
    )

    return adat


# ============================================================================
# 9. MAGASSÁGADATOK BETÖLTÉSE
# ============================================================================


def magassag_adatok_betoltese() -> pd.DataFrame:
    """
    Betölti az Austria station ↔ ERA5 elevation mismatch táblát.
    """

    if not MAGASSAG_FAJL.exists():

        raise FileNotFoundError(
            "Nem található az Austria elevation mismatch fájl:\n"
            f"{MAGASSAG_FAJL}"
        )

    adat = pd.read_csv(
        MAGASSAG_FAJL
    )

    szukseges_oszlopok = {
        "station_id",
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
            "Hiányzó elevation mismatch oszlopok: "
            f"{sorted(hianyzo)}"
        )

    adat[
        "station_id"
    ] = pd.to_numeric(
        adat[
            "station_id"
        ],
        errors="coerce",
    ).astype(
        "Int64"
    )

    adat = adat[
        adat[
            "station_id"
        ].isin(
            OSSZES_ALLOMAS
        )
    ].copy()

    if adat[
        "station_id"
    ].duplicated().any():

        raise RuntimeError(
            "Duplikált station_id az elevation mismatch fájlban."
        )

    return adat


# ============================================================================
# 10. MAGASSÁG HOZZÁRENDELÉSE
# ============================================================================


def magassag_hozzarendelese(
    napi: pd.DataFrame,
    magassag: pd.DataFrame,
) -> pd.DataFrame:
    """
    Hozzárendeli az elevation difference értéket minden napi sorhoz.
    """

    eredmeny = napi.merge(
        magassag[
            [
                "station_id",
                "station_elevation_m",
                "era5_elevation_m",
                "elevation_difference_m",
            ]
        ],
        on="station_id",
        how="left",
        validate="m:1",
    )

    if eredmeny[
        "elevation_difference_m"
    ].isna().any():

        hianyzo_allomasok = (
            eredmeny.loc[
                eredmeny[
                    "elevation_difference_m"
                ].isna(),
                "station_id",
            ]
            .dropna()
            .unique()
            .tolist()
        )

        raise RuntimeError(
            "Hiányzó elevation mismatch: "
            f"{hianyzo_allomasok}"
        )

    return eredmeny


# ============================================================================
# 11. KORRIGÁLT HŐMÉRSÉKLETEK
# ============================================================================


def korrigalt_homersekletek(
    adat: pd.DataFrame,
) -> pd.DataFrame:
    """
    Elkészíti az 5.5 °C/km közös paraméterrel korrigált
    ERA5 Tmin / Tmean / Tmax értékeket.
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

    for (
        valtozo,
        definicio,
    ) in HOMERSEKLETI_VALTOZOK.items():

        eredmeny[
            f"era5_{valtozo}_corrected_c"
        ] = (
            eredmeny[
                definicio[
                    "era5"
                ]
            ]
            + eredmeny[
                "elevation_correction_c"
            ]
        )

    return eredmeny


# ============================================================================
# 12. EGY KOMBINÁCIÓ KIÉRTÉKELÉSE
# ============================================================================


def egy_kombinacio_kiertekelese(
    adat: pd.DataFrame,
    scope: str,
    scope_id: str,
    valtozo: str,
    season: str,
) -> dict:
    """
    Egy scope × variable × season kombináció RAW és corrected
    eredményeit számítja ki.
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

    raw_oszlop = (
        definicio[
            "era5"
        ]
    )

    corrected_oszlop = (
        f"era5_{valtozo}_corrected_c"
    )

    raw = metrikak_szamitasa(
        megfigyelt=reszadat[
            station_oszlop
        ],
        becsult=reszadat[
            raw_oszlop
        ],
    )

    corrected = metrikak_szamitasa(
        megfigyelt=reszadat[
            station_oszlop
        ],
        becsult=reszadat[
            corrected_oszlop
        ],
    )

    if raw[
        "n"
    ] != corrected[
        "n"
    ]:

        raise RuntimeError(
            "RAW és corrected elemszám eltér: "
            f"{scope_id}, {valtozo}, {season}"
        )

    mae_javulas = (
        raw[
            "mae_c"
        ]
        - corrected[
            "mae_c"
        ]
    )

    rmse_javulas = (
        raw[
            "rmse_c"
        ]
        - corrected[
            "rmse_c"
        ]
    )

    abszolut_bias_csokkenes = (
        abs(
            raw[
                "bias_c"
            ]
        )
        - abs(
            corrected[
                "bias_c"
            ]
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

        "n": raw[
            "n"
        ],

        "station_mean_c": raw[
            "station_mean_c"
        ],

        "raw_era5_mean_c": raw[
            "era5_mean_c"
        ],

        "corrected_era5_mean_c": corrected[
            "era5_mean_c"
        ],

        "raw_mae_c": raw[
            "mae_c"
        ],

        "corrected_mae_c": corrected[
            "mae_c"
        ],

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

        "raw_rmse_c": raw[
            "rmse_c"
        ],

        "corrected_rmse_c": corrected[
            "rmse_c"
        ],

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

        "raw_bias_c": raw[
            "bias_c"
        ],

        "corrected_bias_c": corrected[
            "bias_c"
        ],

        "absolute_bias_reduction_c": (
            abszolut_bias_csokkenes
        ),

        "raw_pearson_r": raw[
            "pearson_r"
        ],

        "corrected_pearson_r": corrected[
            "pearson_r"
        ],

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
    Elkészíti a station + pooled szezonális elemzést.
    """

    rekordok = []

    # ----------------------------------------------------------------------
    # Egyedi állomások.
    # ----------------------------------------------------------------------

    for station_id in (
        OSSZES_ALLOMAS
    ):

        allomas_adat = adat[
            adat[
                "station_id"
            ]
            == station_id
        ].copy()

        if allomas_adat.empty:

            raise RuntimeError(
                f"Nincs adat ehhez az állomáshoz: {station_id}"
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
                        scope_id=str(
                            station_id
                        ),
                        valtozo=valtozo,
                        season=season,
                    )
                )

    # ----------------------------------------------------------------------
    # PRIMARY_POOLED
    # ----------------------------------------------------------------------

    primary = adat[
        adat[
            "station_id"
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
                    adat=primary,
                    scope="pooled",
                    scope_id="PRIMARY_POOLED",
                    valtozo=valtozo,
                    season=season,
                )
            )

    # ----------------------------------------------------------------------
    # PRIMARY + SENSITIVITY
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

    eredmeny[
        "season"
    ] = eredmeny[
        "season"
    ].astype(
        str
    )

    return eredmeny


# ============================================================================
# 14. BEMENET ELLENŐRZÉSE
# ============================================================================


def bemenet_ellenorzese(
    adat: pd.DataFrame,
) -> None:
    """
    Kiírja a fő elevation-correction paramétereket.
    """

    print()
    print("=" * 120)
    print("BEMENET ELLENŐRZÉSE")
    print("=" * 120)

    print(
        f"Napi sorok: {len(adat):,}"
    )

    print(
        "Állomások: "
        + ", ".join(
            str(
                ertek
            )
            for ertek
            in sorted(
                adat[
                    "station_id"
                ]
                .dropna()
                .unique()
            )
        )
    )

    print(
        f"Dátumtartomány: "
        f"{adat['date'].min().date()} -> "
        f"{adat['date'].max().date()}"
    )

    print()

    print(
        "Fix elevation correction állomásonként:"
    )

    tabla = (
        adat[
            [
                "station_id",
                "station_name",
                "station_elevation_m",
                "era5_elevation_m",
                "elevation_difference_m",
                "elevation_correction_c",
            ]
        ]
        .drop_duplicates()
        .sort_values(
            "station_id"
        )
    )

    print(
        tabla.to_string(
            index=False
        )
    )


# ============================================================================
# 15. EREDMÉNYEK KIÍRÁSA
# ============================================================================


def eredmenyek_kiirasa(
    eredmeny: pd.DataFrame,
) -> None:
    """
    A dolgozat szempontjából fontos szezonális eredmények.
    """

    primary_tmean = eredmeny[
        (
            eredmeny[
                "scope_id"
            ]
            == "PRIMARY_POOLED"
        )
        &
        (
            eredmeny[
                "variable"
            ]
            == "tmean"
        )
    ].copy()

    print()
    print("=" * 120)
    print("PRIMARY_POOLED TMEAN — RAW VS ELEVATION-CORRECTED")
    print("=" * 120)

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
    # Egyedi állomások Tmean.
    # ----------------------------------------------------------------------

    station_tmean = eredmeny[
        (
            eredmeny[
                "scope"
            ]
            == "station"
        )
        &
        (
            eredmeny[
                "variable"
            ]
            == "tmean"
        )
        &
        (
            eredmeny[
                "season"
            ]
            != "ALL"
        )
    ].copy()

    print()
    print("=" * 120)
    print("STATION TMEAN — SZEZONÁLIS RAW VS CORRECTED")
    print("=" * 120)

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
    # PRIMARY Tmin / Tmean / Tmax.
    # ----------------------------------------------------------------------

    primary_evszakos = eredmeny[
        (
            eredmeny[
                "scope_id"
            ]
            == "PRIMARY_POOLED"
        )
        &
        (
            eredmeny[
                "season"
            ]
            != "ALL"
        )
    ].copy()

    print()
    print("=" * 120)
    print("PRIMARY_POOLED — TMIN / TMEAN / TMAX SZEZONÁLIS BIAS")
    print("=" * 120)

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
    # Stabilitási ellenőrzés.
    # ----------------------------------------------------------------------

    evszakos = primary_tmean[
        primary_tmean[
            "season"
        ]
        != "ALL"
    ]

    romlo = evszakos[
        evszakos[
            "rmse_improvement_c"
        ]
        < 0
    ]

    print()
    print("=" * 120)
    print("SZEZONÁLIS STABILITÁSI ELLENŐRZÉS")
    print("=" * 120)

    if romlo.empty:

        print(
            "Az 5.5 °C/km-es közös korrekció minden évszakban "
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
    Lefuttatja az Austria szezonális hőmérsékleti vizsgálatot.
    """

    print("=" * 120)

    print(
        "AUSTRIA ERA5 HŐMÉRSÉKLETI BIAS SZEZONÁLIS VIZSGÁLATA"
    )

    print("=" * 120)

    print()

    print(
        "Rögzített elevation-correction sensitivity paraméter: "
        f"{LAPSE_RATE_C_PER_KM:.1f} °C/km"
    )

    print()

    print(
        "Austria ↔ ERA5 napi adatok betöltése..."
    )

    napi = napi_adatok_betoltese()

    print(
        "Elevation mismatch betöltése..."
    )

    magassag = magassag_adatok_betoltese()

    adat = magassag_hozzarendelese(
        napi=napi,
        magassag=magassag,
    )

    adat = korrigalt_homersekletek(
        adat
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

    eredmeny.to_csv(
        KIMENET_FAJL,
        index=False,
    )

    eredmenyek_kiirasa(
        eredmeny
    )

    print()
    print("=" * 120)
    print("KIMENET")
    print("=" * 120)

    print(
        KIMENET_FAJL
    )

    print()

    print(
        "AUSTRIA SZEZONÁLIS HŐMÉRSÉKLETI VIZSGÁLAT BEFEJEZVE ✅"
    )


if __name__ == "__main__":
    main()