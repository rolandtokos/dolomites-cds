
"""
Régióközi ERA5–állomás validáció: magyar szakdolgozati táblák (2010–2025).

Elsődleges állomások:
    - Trentino: 3
    - Dél-Tirol: 3
    - Friuli–Venezia Giulia: 2
    - Ausztria (Kelet-Tirol): 2

Az FVG érzékenységvizsgálati FSP állomása nem kerül a fő mintába.

Dél-Tirolban a hőmérsékleti magasságkorrekció Tmin+Tmax,
a többi régióban Tmean alapján készült.

A magasságkorrekciós együtthatók az adott mintán optimalizált,
empirikus érzékenységvizsgálati paraméterek.

Torzítás definíciója:
    ERA5 − állomási megfigyelés
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd


# =============================================================================
# 1. KÖNYVTÁRAK ÉS FORRÁSOK
# =============================================================================

GYOKER = Path(__file__).resolve().parents[1]

KIMENET = (
    GYOKER
    / "data/processed/stations/cross_region"
)

TR = (
    GYOKER
    / "data/processed/analytics/stations/meteotrentino/validation"
)

ST = (
    GYOKER
    / "reports/validation/south_tyrol"
)

FV = (
    GYOKER
    / "data/processed/stations/fvg/validation"
)

AT = (
    GYOKER
    / "data/processed/stations/austria/validation"
)

FORRASOK = {
    "tr_napi": TR / "era5_vs_meteotrentino_daily_pairs_2010_2025.csv",
    "tr_kor": TR / "era5_temperature_elevation_correction_test.csv",
    "tr_kuszob": TR / "era5_vs_meteotrentino_precipitation_threshold_skill.csv",

    "st_napi": ST / "south_tyrol_temperature_validation_daily_pairs_2010_2025.csv",
    "st_kor": ST / "south_tyrol_temperature_elevation_correction_best.csv",
    "st_csap": ST / "south_tyrol_precipitation_validation_summary_2010_2025.csv",
    "st_kuszob": ST / "south_tyrol_precipitation_threshold_skill_2010_2025.csv",

    "fv_napi": FV / "fvg_era5_aligned_daily_2010_2025.parquet",
    "fv_hom": FV / "fvg_era5_temperature_metrics_2010_2025.csv",
    "fv_kor": FV / "fvg_temperature_elevation_correction_best.csv",
    "fv_csap": FV / "fvg_era5_precipitation_metrics_2010_2025.csv",
    "fv_kuszob": FV / "fvg_era5_precipitation_threshold_metrics_2010_2025.csv",

    "at_hom": AT / "austria_era5_temperature_metrics_2010_2025.csv",
    "at_kor": AT / "austria_temperature_elevation_correction_best.csv",
    "at_csap": AT / "austria_era5_precipitation_metrics_2010_2025.csv",
    "at_kuszob": AT / "austria_era5_precipitation_threshold_metrics_2010_2025.csv",
}


# =============================================================================
# 2. RÉGIÓK ÉS ÁLLOMÁSOK
# =============================================================================

REGIOK = [
    "Trentino",
    "Dél-Tirol",
    "Friuli–Venezia Giulia",
    "Ausztria (Kelet-Tirol)",
]

ALLOMASOK = {
    REGIOK[0]: "Tione; Lavarone; Passo Rolle",
    REGIOK[1]: "St. Martin in Passeier; Toblach; Hintermartell",
    REGIOK[2]: "Enemonzo; Piancavallo",
    REGIOK[3]: "Lienz; Sillian",
}

TR_ID = {"T0179", "T0032", "T0103"}
ST_ID = {"22210MS", "41000MS", "11400MS"}
FV_ID = {"ENE", "PIA"}

KUSZOBOK = {0.1, 1.0, 5.0, 10.0, 20.0}

VALTOZOK = {
    "tmin": "Napi minimum-hőmérséklet (Tmin)",
    "tmean": "Napi középhőmérséklet (Tmean)",
    "tmax": "Napi maximum-hőmérséklet (Tmax)",
}


# =============================================================================
# 3. FORRÁSADATOK BETÖLTÉSE
# =============================================================================

def betoltes() -> dict[str, pd.DataFrame]:
    """Az előre meghatározott forrásadatok betöltése."""

    adatok = {}

    for nev, fajl in FORRASOK.items():

        if not fajl.is_file():
            raise FileNotFoundError(
                f"Hiányzó forrásfájl: {fajl}"
            )

        if fajl.suffix == ".parquet":
            adatok[nev] = pd.read_parquet(fajl)
        else:
            adatok[nev] = pd.read_csv(fajl)

        print(
            f"  {nev}: {len(adatok[nev])} sor"
        )

    return adatok


# =============================================================================
# 4. ÁLTALÁNOS SEGÉDFÜGGVÉNYEK
# =============================================================================

def egy_sor(
    adat: pd.DataFrame,
    megnevezes: str,
) -> pd.Series:
    """Pontosan egy eredménysort várunk."""

    if len(adat) != 1:
        raise ValueError(
            f"{megnevezes}: 1 sort vártunk, "
            f"talált: {len(adat)}"
        )

    return adat.iloc[0]


def mezo(
    sor: pd.Series,
    *nevek: str,
) -> float:
    """Eltérő technikai oszlopnevek kezelése."""

    for nev in nevek:
        if nev in sor.index and pd.notna(sor[nev]):
            return float(sor[nev])

    raise KeyError(
        f"Hiányzó metrika: {nevek}. "
        f"Létező mezők: {list(sor.index)}"
    )


def parok(
    megfigyelt: pd.Series,
    era5: pd.Series,
) -> pd.DataFrame:
    """Érvényes napi állomás–ERA5 párok előállítása."""

    adat = pd.DataFrame(
        {
            "megfigyelt": pd.to_numeric(
                megfigyelt,
                errors="coerce",
            ).to_numpy(),

            "era5": pd.to_numeric(
                era5,
                errors="coerce",
            ).to_numpy(),
        }
    )

    adat = (
        adat
        .replace([np.inf, -np.inf], np.nan)
        .dropna()
    )

    if adat.empty:
        raise ValueError(
            "Nincs érvényes napi összehasonlítás."
        )

    return adat


# =============================================================================
# 5. FOLYTONOS VALIDÁCIÓS METRIKÁK
# =============================================================================

def napi_metrikak(
    megfigyelt: pd.Series,
    era5: pd.Series,
) -> dict:
    """
    MAE, RMSE, torzítás és Pearson-korreláció számítása
    közvetlenül az érvényes napi párokból.
    """

    adat = parok(megfigyelt, era5)

    hiba = (
        adat["era5"]
        - adat["megfigyelt"]
    )

    if (
        len(adat) > 1
        and adat["megfigyelt"].nunique() > 1
        and adat["era5"].nunique() > 1
    ):
        r = adat["megfigyelt"].corr(
            adat["era5"]
        )
    else:
        r = np.nan

    return {
        "n": len(adat),

        "megfigyelt_atlag": float(
            adat["megfigyelt"].mean()
        ),

        "era5_atlag": float(
            adat["era5"].mean()
        ),

        "mae": float(
            hiba.abs().mean()
        ),

        "rmse": float(
            np.sqrt(
                (hiba ** 2).mean()
            )
        ),

        "bias": float(
            hiba.mean()
        ),

        "pearson_r": float(r),
    }


# =============================================================================
# 6. ÁLLOMÁSI ÖSSZESÍTŐK AGGREGÁLÁSA
# =============================================================================

def summary_aggregalas(
    adat: pd.DataFrame,
) -> dict:
    """
    Állomási metrikák matematikailag helyes aggregálása.

    MAE és torzítás:
        elemszámmal súlyozott átlag

    RMSE:
        négyzetes hibákból súlyozott újraszámítás

    Pearson-r:
        nem átlagolható az állomási korrelációkból;
        külön, napi párokból számítjuk.
    """

    oszlopok = [
        "n",
        "station_mean",
        "era5_mean",
        "mae",
        "rmse",
        "bias",
    ]

    if (
        adat.empty
        or adat[oszlopok].isna().any().any()
    ):
        raise ValueError(
            "Hiányzó állomási metrika."
        )

    n = adat["n"].to_numpy(
        dtype=float
    )

    if (n <= 0).any():
        raise ValueError(
            "Érvénytelen elemszám."
        )

    suly = n / n.sum()

    def atlag(nev: str) -> float:
        return float(
            np.dot(
                suly,
                adat[nev].to_numpy(dtype=float),
            )
        )

    rmse = adat["rmse"].to_numpy(
        dtype=float
    )

    return {
        "n": int(n.sum()),

        "megfigyelt_atlag": atlag(
            "station_mean"
        ),

        "era5_atlag": atlag(
            "era5_mean"
        ),

        "mae": atlag(
            "mae"
        ),

        "rmse": float(
            np.sqrt(
                np.dot(
                    suly,
                    rmse ** 2,
                )
            )
        ),

        "bias": atlag(
            "bias"
        ),

        "pearson_r": np.nan,
    }


# =============================================================================
# 7. FVG ELSŐDLEGES ÁLLOMÁSOK
# =============================================================================

def fvg_primary(
    adat: pd.DataFrame,
    valtozo: str | None = None,
) -> pd.DataFrame:
    """
    Csak Enemonzo (ENE) és Piancavallo (PIA).

    A Forni di Sopra (FSP) sensitivity állomás,
    ezért nem kerül a fő pooled összehasonlításba.
    """

    feltetel = (
        adat["scope"].eq("station")
        &
        adat["station_code"].isin(FV_ID)
    )

    if valtozo is not None:
        feltetel &= (
            adat["variable"].eq(valtozo)
        )

    resz = adat.loc[
        feltetel
    ].copy()

    if (
        len(resz) != 2
        or set(resz["station_code"]) != FV_ID
    ):
        raise ValueError(
            "FVG primary állomássorok "
            f"nem egyértelműek: {valtozo}"
        )

    return resz


# =============================================================================
# 8. PRIMARY_POOLED EREDMÉNYEK
# =============================================================================

def pooled(
    adat: pd.DataFrame,
    regio: str,
    valtozo: str | None = None,
) -> pd.Series:
    """PRIMARY_POOLED eredmény kiválasztása."""

    if "scope_id" not in adat:
        raise KeyError(
            f"{regio}: hiányzik a scope_id oszlop. "
            f"Oszlopok: {list(adat.columns)}"
        )

    resz = adat[
        adat["scope_id"]
        .astype(str)
        .eq("PRIMARY_POOLED")
    ]

    if valtozo is not None:
        resz = resz[
            resz["variable"].eq(valtozo)
        ]

    return egy_sor(
        resz,
        f"{regio} PRIMARY_POOLED {valtozo or ''}",
    )


# =============================================================================
# 9. FVG POOLED PEARSON-KORRELÁCIÓK — ÚJ FUNKCIÓ
# =============================================================================

def fvg_korrelaciok(
    f: dict[str, pd.DataFrame],
) -> dict[str, float]:
    """
    Az FVG pooled Pearson-korrelációinak számítása
    a meglévő, 2010–2025 közötti napi Parquet adatokból.

    Változók:
        - Tmin
        - Tmean
        - Tmax
        - csapadék

    Állomások:
        - ENE
        - PIA

    Minden állomás és változó esetében ellenőrizzük,
    hogy a napi párok száma megegyezik-e a korábbi,
    validált állomási summary fájl elemszámával.

    Ha eltérés van, a script hibával megáll.
    """

    napi = f["fv_napi"]

    napi = napi[
        napi["station_code"].isin(FV_ID)
        &
        napi["validation_role"].eq("primary")
    ].copy()

    if set(napi["station_code"]) != FV_ID:
        raise ValueError(
            "Az FVG Parquet nem tartalmazza "
            "mindkét elsődleges állomást."
        )

    # Csak teljes ERA5-napokat használunk.
    if "hour_count" in napi.columns:
        napi = napi[
            napi["hour_count"].eq(24)
        ].copy()

    definiciok = {
        "tmin": (
            "temp_min_c",
            "era5_temp_min_c",
            "fv_hom",
        ),

        "tmean": (
            "temp_mean_c",
            "era5_temp_mean_c",
            "fv_hom",
        ),

        "tmax": (
            "temp_max_c",
            "era5_temp_max_c",
            "fv_hom",
        ),

        "csapadek": (
            "precip_mm",
            "era5_precip_mm",
            "fv_csap",
        ),
    }

    eredmeny = {}

    for valtozo, (
        obs,
        era,
        tabla_nev,
    ) in definiciok.items():

        summary = f[tabla_nev]

        if valtozo == "csapadek":
            summary = fvg_primary(summary)
        else:
            summary = fvg_primary(
                summary,
                valtozo,
            )

        ervenyes_parok = []

        for kod in sorted(FV_ID):

            resz = napi[
                napi["station_code"].eq(kod)
            ]

            par = parok(
                resz[obs],
                resz[era],
            )

            station_summary = egy_sor(
                summary[
                    summary["station_code"].eq(kod)
                ],
                f"FVG {kod} {valtozo}",
            )

            vart = int(
                station_summary["n"]
            )

            # Lényeges módszertani ellenőrzés.
            if len(par) != vart:
                raise ValueError(
                    f"FVG {kod}, {valtozo}: "
                    f"a Parquet {len(par)} érvényes napi "
                    f"párja nem egyezik a validációs "
                    f"CSV {vart} elemével. "
                    "Ellenőrizni kell a minőségszűrést."
                )

            ervenyes_parok.append(par)

        egyutt = pd.concat(
            ervenyes_parok,
            ignore_index=True,
        )

        r = float(
            egyutt["megfigyelt"].corr(
                egyutt["era5"]
            )
        )

        if not np.isfinite(r):
            raise ValueError(
                "Nem számítható FVG pooled "
                f"Pearson-korreláció: {valtozo}"
            )

        eredmeny[valtozo] = r

        print(
            f"  FVG {valtozo}: "
            f"n={len(egyutt)}, "
            f"Pearson-r={r:.6f}"
        )

    return eredmeny


# =============================================================================
# 10. TÁBLÁK RENDEZÉSE
# =============================================================================

def rendez(
    adat: pd.DataFrame,
    valtozo: bool = False,
    kuszob: bool = False,
) -> pd.DataFrame:
    """Egységes régió- és változósorrend."""

    tabla = adat.copy()

    tabla["_regio"] = pd.Categorical(
        tabla["regio"],
        categories=REGIOK,
        ordered=True,
    )

    sorrend = ["_regio"]

    if valtozo:
        tabla["_valtozo"] = pd.Categorical(
            tabla["valtozo"],
            categories=["tmin", "tmean", "tmax"],
            ordered=True,
        )

        sorrend.append("_valtozo")

    if kuszob:
        sorrend.append("threshold_mm")

    tabla = tabla.sort_values(
        sorrend
    )

    seged = [
        oszlop
        for oszlop in ("_regio", "_valtozo")
        if oszlop in tabla
    ]

    return (
        tabla
        .drop(columns=seged)
        .reset_index(drop=True)
    )


# =============================================================================
# 11. HŐMÉRSÉKLETI ALAPVALIDÁCIÓ
# =============================================================================

def homerseklet(
    f: dict,
    fvg_r: dict,
) -> pd.DataFrame:
    """A négy régió hőmérsékleti alapvalidációja."""

    eredmenyek = []

    # -------------------------------------------------------------------------
    # TRENTINO
    # -------------------------------------------------------------------------

    tr = f["tr_napi"]

    tr = tr[
        tr["station_id"].isin(TR_ID)
    ]

    tr_valtozok = [
        (
            "tmin",
            "temperature_min_c",
            "min_temp_c",
            "temperature_min_quality",
        ),
        (
            "tmean",
            "temperature_mean_c",
            "avg_temp_c",
            "temperature_mean_quality",
        ),
        (
            "tmax",
            "temperature_max_c",
            "max_temp_c",
            "temperature_max_quality",
        ),
    ]

    for valtozo, obs, era, minoseg in tr_valtozok:

        resz = tr[
            tr[minoseg].eq(1)
        ]

        metrikak = napi_metrikak(
            resz[obs],
            resz[era],
        )

        eredmenyek.append(
            {
                "regio": REGIOK[0],
                "valtozo": valtozo,
                **metrikak,
            }
        )

    # -------------------------------------------------------------------------
    # DÉL-TIROL
    # -------------------------------------------------------------------------

    st = f["st_napi"]

    st = st[
        st["station_code"].isin(ST_ID)
    ]

    st_valtozok = [
        (
            "tmin",
            "tmin_c",
            "min_temp_c",
        ),
        (
            "tmax",
            "tmax_c",
            "max_temp_c",
        ),
    ]

    for valtozo, obs, era in st_valtozok:

        metrikak = napi_metrikak(
            st[obs],
            st[era],
        )

        eredmenyek.append(
            {
                "regio": REGIOK[1],
                "valtozo": valtozo,
                **metrikak,
            }
        )

    # -------------------------------------------------------------------------
    # FVG — ENE + PIA, PONTOS PEARSON-R
    # -------------------------------------------------------------------------

    for valtozo in ("tmin", "tmean", "tmax"):

        primary = fvg_primary(
            f["fv_hom"],
            valtozo,
        )

        metrikak = summary_aggregalas(
            primary
        )

        # Az új, napi párokból számított korreláció.
        metrikak["pearson_r"] = fvg_r[valtozo]

        eredmenyek.append(
            {
                "regio": REGIOK[2],
                "valtozo": valtozo,
                **metrikak,
            }
        )

    # -------------------------------------------------------------------------
    # AUSZTRIA
    # -------------------------------------------------------------------------

    for valtozo in ("tmin", "tmean", "tmax"):

        sor = pooled(
            f["at_hom"],
            "Ausztria",
            valtozo,
        )

        eredmenyek.append(
            {
                "regio": REGIOK[3],
                "valtozo": valtozo,

                "n": int(sor["n"]),

                "megfigyelt_atlag": mezo(
                    sor,
                    "station_mean",
                    "station_mean_c",
                ),

                "era5_atlag": mezo(
                    sor,
                    "era5_mean",
                    "era5_mean_c",
                ),

                "mae": mezo(
                    sor,
                    "mae",
                    "mae_c",
                ),

                "rmse": mezo(
                    sor,
                    "rmse",
                    "rmse_c",
                ),

                "bias": mezo(
                    sor,
                    "bias",
                    "bias_c",
                ),

                "pearson_r": mezo(
                    sor,
                    "pearson_r",
                    "correlation",
                ),
            }
        )

    tabla = pd.DataFrame(
        eredmenyek
    )

    tabla["allomasok"] = (
        tabla["regio"].map(ALLOMASOK)
    )

    return rendez(
        tabla,
        valtozo=True,
    )


# =============================================================================
# 12. MAGASSÁGKORREKCIÓS ÖSSZEHASONLÍTÁS
# =============================================================================

def korrekcio(
    f: dict,
) -> pd.DataFrame:
    """A magasságkorrekciós érzékenységvizsgálatok összesítése."""

    eredmenyek = []

    # -------------------------------------------------------------------------
    # TRENTINO
    # -------------------------------------------------------------------------

    tr = f["tr_kor"]

    tr = tr[
        tr["scope"].eq("combined")
        &
        tr["station_id"].eq("ALL")
    ]

    alap = egy_sor(
        tr[
            np.isclose(
                tr["lapse_rate_c_per_km"],
                0,
            )
        ],
        "Trentino nyers",
    )

    legjobb = tr.sort_values(
        [
            "rmse",
            "lapse_rate_c_per_km",
        ]
    ).iloc[0]

    eredmenyek.append(
        {
            "regio": REGIOK[0],
            "optimalizalas": "Napi középhőmérséklet (Tmean)",

            "rate": float(
                legjobb["lapse_rate_c_per_km"]
            ),

            "n": int(legjobb["n"]),

            "raw_mae": float(alap["mae"]),
            "corr_mae": float(legjobb["mae"]),

            "raw_rmse": float(alap["rmse"]),
            "corr_rmse": float(legjobb["rmse"]),

            "raw_bias": float(
                alap["bias_era5_minus_station"]
            ),

            "corr_bias": float(
                legjobb["bias_era5_minus_station"]
            ),
        }
    )

    # -------------------------------------------------------------------------
    # DÉL-TIROL
    # -------------------------------------------------------------------------

    st = f["st_napi"]

    st = st[
        st["station_code"].isin(ST_ID)
    ]

    obs = pd.concat(
        [
            st["tmin_c"],
            st["tmax_c"],
        ],
        ignore_index=True,
    )

    era = pd.concat(
        [
            st["min_temp_c"],
            st["max_temp_c"],
        ],
        ignore_index=True,
    )

    raw = napi_metrikak(
        obs,
        era,
    )

    st_kor = f["st_kor"]

    legjobb = egy_sor(
        st_kor[
            st_kor["variable"].eq("all_temperature")
            &
            st_kor["scope"].eq(
                "all_stations_all_variables"
            )
        ],
        "Dél-Tirol Tmin+Tmax optimum",
    )

    if raw["n"] != int(legjobb["n"]):
        raise ValueError(
            "Dél-Tirol: eltér a nyers és "
            "korrigált mintaszám."
        )

    eredmenyek.append(
        {
            "regio": REGIOK[1],
            "optimalizalas": "Napi Tmin és Tmax együttesen",

            "rate": float(
                legjobb["lapse_rate_c_per_km"]
            ),

            "n": raw["n"],

            "raw_mae": raw["mae"],
            "corr_mae": float(legjobb["mae_c"]),

            "raw_rmse": raw["rmse"],
            "corr_rmse": float(legjobb["rmse_c"]),

            "raw_bias": raw["bias"],
            "corr_bias": float(legjobb["bias_c"]),
        }
    )

    # -------------------------------------------------------------------------
    # FVG
    # -------------------------------------------------------------------------

    legjobb = pooled(
        f["fv_kor"],
        "FVG korrekció",
        "tmean",
    )

    eredmenyek.append(
        {
            "regio": REGIOK[2],
            "optimalizalas": "Napi középhőmérséklet (Tmean)",

            "rate": mezo(
                legjobb,
                "lapse_rate_c_per_km",
            ),

            "n": int(legjobb["n"]),

            "raw_mae": mezo(
                legjobb,
                "baseline_mae_c",
            ),

            "corr_mae": mezo(
                legjobb,
                "mae_c",
            ),

            "raw_rmse": mezo(
                legjobb,
                "baseline_rmse_c",
            ),

            "corr_rmse": mezo(
                legjobb,
                "rmse_c",
            ),

            "raw_bias": mezo(
                legjobb,
                "baseline_bias_c",
            ),

            "corr_bias": mezo(
                legjobb,
                "bias_c",
            ),
        }
    )

    # -------------------------------------------------------------------------
    # AUSZTRIA
    # -------------------------------------------------------------------------

    legjobb = pooled(
        f["at_kor"],
        "Ausztria korrekció",
        "tmean",
    )

    eredmenyek.append(
        {
            "regio": REGIOK[3],
            "optimalizalas": "Napi középhőmérséklet (Tmean)",

            "rate": mezo(
                legjobb,
                "best_lapse_rate_c_per_km",
                "lapse_rate_c_per_km",
            ),

            "n": int(legjobb["n"]),

            "raw_mae": mezo(
                legjobb,
                "baseline_mae",
                "baseline_mae_c",
            ),

            "corr_mae": mezo(
                legjobb,
                "corrected_mae",
                "mae_c",
            ),

            "raw_rmse": mezo(
                legjobb,
                "baseline_rmse",
                "baseline_rmse_c",
            ),

            "corr_rmse": mezo(
                legjobb,
                "corrected_rmse",
                "rmse_c",
            ),

            "raw_bias": mezo(
                legjobb,
                "baseline_bias",
                "baseline_bias_c",
            ),

            "corr_bias": mezo(
                legjobb,
                "corrected_bias",
                "bias_c",
            ),
        }
    )

    # -------------------------------------------------------------------------
    # JAVULÁSOK
    # -------------------------------------------------------------------------

    tabla = pd.DataFrame(
        eredmenyek
    )

    tabla["mae_javulas"] = (
        100
        * (tabla["raw_mae"] - tabla["corr_mae"])
        / tabla["raw_mae"]
    )

    tabla["rmse_javulas"] = (
        100
        * (tabla["raw_rmse"] - tabla["corr_rmse"])
        / tabla["raw_rmse"]
    )

    tabla["allomasok"] = (
        tabla["regio"].map(ALLOMASOK)
    )

    return rendez(tabla)


# =============================================================================
# 13. CSAPADÉK ALAPVALIDÁCIÓ
# =============================================================================

def csapadek(
    f: dict,
    fvg_r: dict,
) -> pd.DataFrame:
    """Folytonos csapadékvalidáció a négy régióra."""

    eredmenyek = []

    # -------------------------------------------------------------------------
    # TRENTINO
    # -------------------------------------------------------------------------

    tr = f["tr_napi"]

    tr = tr[
        tr["station_id"].isin(TR_ID)
        &
        tr["precipitation_usable"].eq(True)
    ]

    eredmenyek.append(
        {
            "regio": REGIOK[0],

            **napi_metrikak(
                tr["precipitation_mm"],
                tr["daily_precipitation_mm"],
            ),
        }
    )

    # -------------------------------------------------------------------------
    # DÉL-TIROL
    # -------------------------------------------------------------------------

    st = f["st_csap"]

    sor = egy_sor(
        st[
            st["station_code"].eq("ALL")
        ],
        "Dél-Tirol csapadék összesítő",
    )

    eredmenyek.append(
        {
            "regio": REGIOK[1],
            "n": int(sor["n"]),

            "megfigyelt_atlag": mezo(
                sor,
                "station_mean_mm",
            ),

            "era5_atlag": mezo(
                sor,
                "era5_mean_mm",
            ),

            "mae": mezo(sor, "mae_mm"),
            "rmse": mezo(sor, "rmse_mm"),
            "bias": mezo(sor, "bias_mm"),

            "pearson_r": mezo(
                sor,
                "correlation",
            ),
        }
    )

    # -------------------------------------------------------------------------
    # FVG — ENE + PIA, PONTOS PEARSON-R
    # -------------------------------------------------------------------------

    primary = fvg_primary(
        f["fv_csap"]
    )

    metrikak = summary_aggregalas(
        primary
    )

    metrikak["pearson_r"] = fvg_r["csapadek"]

    eredmenyek.append(
        {
            "regio": REGIOK[2],
            **metrikak,
        }
    )

    # -------------------------------------------------------------------------
    # AUSZTRIA
    # -------------------------------------------------------------------------

    sor = pooled(
        f["at_csap"],
        "Ausztria csapadék",
    )

    eredmenyek.append(
        {
            "regio": REGIOK[3],
            "n": int(sor["n"]),

            "megfigyelt_atlag": mezo(
                sor,
                "station_mean",
                "station_mean_mm",
            ),

            "era5_atlag": mezo(
                sor,
                "era5_mean",
                "era5_mean_mm",
            ),

            "mae": mezo(
                sor,
                "mae",
                "mae_mm",
            ),

            "rmse": mezo(
                sor,
                "rmse",
                "rmse_mm",
            ),

            "bias": mezo(
                sor,
                "bias",
                "bias_mm",
            ),

            "pearson_r": mezo(
                sor,
                "pearson_r",
                "correlation",
            ),
        }
    )

    tabla = pd.DataFrame(
        eredmenyek
    )

    tabla["allomasok"] = (
        tabla["regio"].map(ALLOMASOK)
    )

    return rendez(tabla)


# =============================================================================
# 14. CSAPADÉKKÜSZÖBÖK AGGREGÁLÁSA
# =============================================================================

def kuszob_aggregalas(
    adat: pd.DataFrame,
    regio: str,
    nevek: dict,
) -> list[dict]:
    """
    Csapadékküszöbök összesítése.

    Eseményszámokból:
        POD, FAR, CSI, FB

    Megfigyelt eseménynapokon:
        állomási és ERA5 csapadékátlag
        elemszámmal súlyozva
    """

    eredmenyek = []

    for kuszob, resz in adat.groupby(
        "threshold_mm"
    ):

        if float(kuszob) not in KUSZOBOK:
            continue

        def szam(nev: str) -> int:
            return int(
                pd.to_numeric(
                    resz[nevek[nev]],
                    errors="raise",
                ).sum()
            )

        n = szam("n")

        hit = szam("hits")
        miss = szam("misses")
        false = szam("false_alarms")
        neg = szam("correct_negatives")

        obs = szam("observed")
        era = szam("era5")

        # Kontingenciatábla ellenőrzése.
        if (
            hit + miss != obs
            or hit + false != era
            or hit + miss + false + neg != n
        ):
            raise ValueError(
                f"{regio}, {kuszob} mm: "
                "hibás kontingenciatábla."
            )

        suly = pd.to_numeric(
            resz[nevek["observed"]],
            errors="raise",
        )

        if (
            (suly < 0).any()
            or suly.sum() <= 0
        ):
            raise ValueError(
                f"{regio}, {kuszob} mm: "
                "érvénytelen eseményszám."
            )

        allomasi = float(
            np.average(
                resz[nevek["station_mean"]],
                weights=suly,
            )
        )

        modellezett = float(
            np.average(
                resz[nevek["era5_mean"]],
                weights=suly,
            )
        )

        eredmenyek.append(
            {
                "regio": regio,
                "threshold_mm": float(kuszob),
                "n": n,

                "observed_events": obs,
                "era5_events": era,

                "pod": (
                    hit / obs
                    if obs
                    else np.nan
                ),

                "far": (
                    false / era
                    if era
                    else np.nan
                ),

                "csi": (
                    hit / (hit + miss + false)
                    if hit + miss + false
                    else np.nan
                ),

                "frequency_bias": (
                    era / obs
                    if obs
                    else np.nan
                ),

                "station_event_mean_mm": allomasi,
                "era5_event_mean_mm": modellezett,

                "amount_bias_mm": (
                    modellezett - allomasi
                ),
            }
        )

    if len(eredmenyek) != 5:
        raise ValueError(
            f"{regio}: 5 helyett "
            f"{len(eredmenyek)} csapadékküszöb."
        )

    return eredmenyek


# =============================================================================
# 15. NÉGY RÉGIÓ CSAPADÉKKÜSZÖBEI
# =============================================================================

def kuszobok(
    f: dict,
) -> pd.DataFrame:
    """Öt csapadékküszöb négy régióban."""

    alap = {
        "n": "valid_days",
        "observed": "observed_events",
        "era5": "era5_events",
        "hits": "hits",
        "misses": "misses",
        "false_alarms": "false_alarms",
        "correct_negatives": "correct_negatives",
        "station_mean": "station_event_mean_mm",
        "era5_mean": "era5_on_station_event_mean_mm",
    }

    eredmenyek = []

    # -------------------------------------------------------------------------
    # TRENTINO
    # -------------------------------------------------------------------------

    tr = f["tr_kuszob"]

    tr = tr[
        tr["station_id"].isin(TR_ID)
    ]

    eredmenyek += kuszob_aggregalas(
        tr,
        REGIOK[0],
        alap,
    )

    # -------------------------------------------------------------------------
    # DÉL-TIROL
    # -------------------------------------------------------------------------

    st = f["st_kuszob"]

    st = st[
        st["station_code"].eq("ALL")
    ]

    eredmenyek += kuszob_aggregalas(
        st,
        REGIOK[1],
        {
            **alap,

            "n": "n_valid_pairs",
            "observed": "observed_event_days",
            "era5": "era5_event_days",

            "station_mean": (
                "observed_event_station_mean_mm"
            ),

            "era5_mean": (
                "observed_event_era5_mean_mm"
            ),
        },
    )

    # -------------------------------------------------------------------------
    # FVG
    # -------------------------------------------------------------------------

    fv = f["fv_kuszob"]

    fv = fv[
        fv["scope"].eq("station")
        &
        fv["station_code"].isin(FV_ID)
    ]

    if (
        len(fv) != 10
        or set(fv["station_code"]) != FV_ID
    ):
        raise ValueError(
            "Az FVG küszöbvalidációnál "
            "ENE+PIA 10 sorát vártuk."
        )

    eredmenyek += kuszob_aggregalas(
        fv,
        REGIOK[2],
        {
            **alap,
            "n": "valid_pairs",
        },
    )

    # -------------------------------------------------------------------------
    # AUSZTRIA
    # -------------------------------------------------------------------------

    at = f["at_kuszob"]

    at = at[
        at["scope_id"].eq("PRIMARY_POOLED")
    ]

    eredmenyek += kuszob_aggregalas(
        at,
        REGIOK[3],
        {
            **alap,

            "n": "n",

            "station_mean": (
                "observed_event_station_mean_mm"
            ),

            "era5_mean": (
                "observed_event_era5_mean_mm"
            ),
        },
    )

    return rendez(
        pd.DataFrame(eredmenyek),
        kuszob=True,
    )


# =============================================================================
# 16. MAGYAR SZAKDOLGOZATI FEJLÉCEK
# =============================================================================

HOMERSEKLET_OSZLOPOK = {
    "regio": "Régió",
    "allomasok": "Elsődleges referenciaállomások",
    "valtozo": "Hőmérsékleti változó",
    "n": "Érvényes állomásnapok száma",

    "megfigyelt_atlag": "Állomási átlag (°C)",
    "era5_atlag": "ERA5-átlag (°C)",

    "mae": "Átlagos abszolút hiba (MAE) (°C)",

    "rmse": (
        "Négyzetes középhiba négyzetgyöke (RMSE) (°C)"
    ),

    "bias": "Torzítás, ERA5 − állomás (°C)",

    "pearson_r": (
        "Pearson-féle korrelációs együttható (r)"
    ),
}

KORREKCIO_OSZLOPOK = {
    "regio": "Régió",
    "allomasok": "Elsődleges referenciaállomások",
    "optimalizalas": "Optimalizálás alapja",

    "rate": (
        "Legjobb közös magasságkorrekciós paraméter (°C/km)"
    ),

    "n": "Érvényes összehasonlítások száma",

    "raw_mae": (
        "Nyers átlagos abszolút hiba (MAE) (°C)"
    ),

    "corr_mae": (
        "Korrigált átlagos abszolút hiba (MAE) (°C)"
    ),

    "mae_javulas": "MAE csökkenése (%)",

    "raw_rmse": (
        "Nyers négyzetes középhiba négyzetgyöke (RMSE) (°C)"
    ),

    "corr_rmse": (
        "Korrigált négyzetes középhiba négyzetgyöke (RMSE) (°C)"
    ),

    "rmse_javulas": "RMSE csökkenése (%)",

    "raw_bias": (
        "Nyers torzítás, ERA5 − állomás (°C)"
    ),

    "corr_bias": (
        "Korrigált torzítás, ERA5 − állomás (°C)"
    ),
}

CSAPADEK_OSZLOPOK = {
    "regio": "Régió",
    "allomasok": "Elsődleges referenciaállomások",
    "n": "Érvényes állomásnapok száma",

    "megfigyelt_atlag": (
        "Állomási napi átlagos csapadék (mm)"
    ),

    "era5_atlag": "ERA5 napi átlagos csapadék (mm)",

    "mae": "Átlagos abszolút hiba (MAE) (mm)",

    "rmse": (
        "Négyzetes középhiba négyzetgyöke (RMSE) (mm)"
    ),

    "bias": "Torzítás, ERA5 − állomás (mm)",

    "pearson_r": (
        "Pearson-féle korrelációs együttható (r)"
    ),
}

KUSZOB_OSZLOPOK = {
    "regio": "Régió",
    "threshold_mm": "Csapadékküszöb (mm/nap)",
    "n": "Érvényes állomásnapok száma",

    "observed_events": "Megfigyelt események száma",
    "era5_events": "ERA5-események száma",

    "pod": "Találati valószínűség (POD)",

    "far": "Téves riasztási arány (FAR)",

    "csi": "Kritikus sikerességi index (CSI)",

    "frequency_bias": "Frekvenciatorzítás (FB)",

    "station_event_mean_mm": (
        "Állomási átlag a megfigyelt eseménynapokon (mm)"
    ),

    "era5_event_mean_mm": (
        "ERA5-átlag a megfigyelt eseménynapokon (mm)"
    ),

    "amount_bias_mm": (
        "Csapadékmennyiség torzítása, ERA5 − állomás (mm)"
    ),
}


# =============================================================================
# 17. MAGYAR TÁBLÁK ELŐÁLLÍTÁSA
# =============================================================================

def magyar_tabla(
    adat: pd.DataFrame,
    oszlopok: dict,
) -> pd.DataFrame:
    """Magyar fejlécű és rendezett dolgozati táblázat."""

    hianyzo = (
        set(oszlopok)
        - set(adat.columns)
    )

    if hianyzo:
        raise ValueError(
            f"Hiányzó dolgozati oszlopok: {hianyzo}"
        )

    return adat[
        list(oszlopok)
    ].rename(
        columns=oszlopok
    )


# =============================================================================
# 18. FŐPROGRAM
# =============================================================================

def main() -> None:
    """A négy magyar szakdolgozati CSV elkészítése."""

    print("=" * 94)

    print(
        "RÉGIÓKÖZI ERA5–ÁLLOMÁS VALIDÁCIÓ "
        "— MAGYAR SZAKDOLGOZATI TÁBLÁK"
    )

    print("=" * 94)

    # -------------------------------------------------------------------------
    # Források betöltése.
    # -------------------------------------------------------------------------

    print("Forrásfájlok betöltése...")

    f = betoltes()

    # -------------------------------------------------------------------------
    # FVG Pearson-korrelációk.
    # -------------------------------------------------------------------------

    print(
        "\nFVG pooled Pearson-korrelációk számítása "
        "és mintaszám-ellenőrzése..."
    )

    fvg_r = fvg_korrelaciok(f)

    # -------------------------------------------------------------------------
    # Mind a négy dolgozati összesítés.
    # -------------------------------------------------------------------------

    print(
        "\nHőmérséklet, magasságkorrekció, "
        "csapadék és küszöbök összesítése..."
    )

    hom = homerseklet(
        f,
        fvg_r,
    )

    hom["valtozo"] = (
        hom["valtozo"].map(VALTOZOK)
    )

    tablazatok = [
        (
            "dolgozat_homerseklet_alapvalidacio.csv",
            magyar_tabla(
                hom,
                HOMERSEKLET_OSZLOPOK,
            ),
        ),

        (
            "dolgozat_homerseklet_magassagkorrekcio.csv",
            magyar_tabla(
                korrekcio(f),
                KORREKCIO_OSZLOPOK,
            ),
        ),

        (
            "dolgozat_csapadek_alapvalidacio.csv",
            magyar_tabla(
                csapadek(f, fvg_r),
                CSAPADEK_OSZLOPOK,
            ),
        ),

        (
            "dolgozat_csapadek_kuszobvalidacio.csv",
            magyar_tabla(
                kuszobok(f),
                KUSZOB_OSZLOPOK,
            ),
        ),
    ]

    # -------------------------------------------------------------------------
    # Magyar CSV-exportok.
    # -------------------------------------------------------------------------

    KIMENET.mkdir(
        parents=True,
        exist_ok=True,
    )

    print("\nMENTETT DOLGOZATI TÁBLÁK")

    for nev, tabla in tablazatok:

        ut = KIMENET / nev

        tabla.to_csv(
            ut,
            index=False,
            sep=";",
            decimal=",",
            encoding="utf-8-sig",
            float_format="%.3f",
        )

        print(
            f"  {nev} — {len(tabla)} sor"
        )

    print()
    print(
        "FVG Pearson-r: minden változó "
        "napi párokból számítva."
    )

    print(
        "RÉGIÓKÖZI ÖSSZESÍTÉS BEFEJEZVE ✅"
    )


if __name__ == "__main__":
    main()
