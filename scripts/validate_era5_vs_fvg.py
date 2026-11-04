"""
ERA5 és ARPA FVG / OSMER állomásadatok napi validációja.

A script célja
--------------
A kiválasztott FVG meteorológiai állomások 2010–2025 közötti napi
megfigyeléseit összehasonlítja a legközelebbi ERA5 gridpont napi adataival.

Vizsgált állomások
------------------
Elsődleges:
    ENE - Enemonzo
    PIA - Piancavallo

Érzékenységi:
    FSP - Forni di Sopra

Időillesztés
------------
Az OSMER történeti archívum napi táblájának hivatalos megjegyzése:

    "dati dalle 00 alle 24 UTC"

Vagyis az OSMER napi adatok 00:00–24:00 UTC időablakot fednek le.

A projekt ERA5 Silver napi aggregációja ugyanezt az UTC-napot használja,
ezért az állomási és ERA5 dátumok közvetlenül illeszthetők:

    station date D <-> ERA5 date D

Nincs szükség dátumeltolásra.

Bias definíció
--------------
Minden folytonos változónál:

    bias = ERA5 - állomás

Tehát:

    negatív bias -> ERA5 alulbecsül
    pozitív bias -> ERA5 felülbecsül

Vizsgált hőmérsékleti változók
------------------------------
- napi minimum-hőmérséklet
- napi középhőmérséklet
- napi maximum-hőmérséklet

Metrikák:
- elemszám
- MAE
- RMSE
- bias
- Pearson-korreláció

Csapadék
--------
Folytonos metrikák:
- elemszám
- átlagos állomási csapadék
- átlagos ERA5 csapadék
- MAE
- RMSE
- bias
- Pearson-korreláció

Eseményküszöbök:
    0.1, 1.0, 5.0, 10.0, 20.0 mm/nap

Eseménymetrikák:
- POD
- FAR
- CSI
- Frequency Bias

Kimenetek
---------
Illesztett napi állomány:

    data/processed/stations/fvg/validation/
        fvg_era5_aligned_daily_2010_2025.parquet

Hőmérsékleti metrikák:

    fvg_era5_temperature_metrics_2010_2025.csv

Csapadék folytonos metrikák:

    fvg_era5_precipitation_metrics_2010_2025.csv

Csapadék eseménymetrikák:

    fvg_era5_precipitation_threshold_metrics_2010_2025.csv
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

PROJEKT_GYOKER = Path(__file__).resolve().parents[1]

ERA5_PARQUET = (
    PROJEKT_GYOKER
    / "data"
    / "processed"
    / "historical"
    / "silver_era5_dolomites_daily_1976_2025.parquet"
)

FVG_PARQUET = (
    PROJEKT_GYOKER
    / "data"
    / "processed"
    / "stations"
    / "fvg"
    / "fvg_selected_daily_2010_2025.parquet"
)

KIMENET_KONYVTAR = (
    PROJEKT_GYOKER
    / "data"
    / "processed"
    / "stations"
    / "fvg"
    / "validation"
)

ILLESZTETT_PARQUET = (
    KIMENET_KONYVTAR
    / "fvg_era5_aligned_daily_2010_2025.parquet"
)

HOMERSEKLET_METRIKAK_CSV = (
    KIMENET_KONYVTAR
    / "fvg_era5_temperature_metrics_2010_2025.csv"
)

CSAPADEK_METRIKAK_CSV = (
    KIMENET_KONYVTAR
    / "fvg_era5_precipitation_metrics_2010_2025.csv"
)

CSAPADEK_KUSZOB_METRIKAK_CSV = (
    KIMENET_KONYVTAR
    / "fvg_era5_precipitation_threshold_metrics_2010_2025.csv"
)


# ============================================================================
# 3. VALIDÁCIÓS IDŐSZAK
# ============================================================================

KEZDO_DATUM = pd.Timestamp("2010-01-01")
ZARO_DATUM = pd.Timestamp("2025-12-31")


# ============================================================================
# 4. CSAPADÉK ESEMÉNYKÜSZÖBÖK
# ============================================================================

CSAPADEK_KUSZOBOK_MM = [
    0.1,
    1.0,
    5.0,
    10.0,
    20.0,
]


# ============================================================================
# 5. SEGÉDFÜGGVÉNYEK
# ============================================================================


def biztonsagos_osztas(
    szamlalo: float,
    nevezo: float,
) -> float:
    """
    Nullával való osztás esetén NaN értéket ad vissza.
    """

    if nevezo == 0:
        return float("nan")

    return szamlalo / nevezo


def pearson_korrelacio(
    megfigyelt: pd.Series,
    modell: pd.Series,
) -> float:
    """
    Pearson-korreláció számítása két azonos hosszúságú numerikus sorozatra.

    Két érvényes pontnál kevesebb esetén NaN az eredmény.
    """

    if len(megfigyelt) < 2:
        return float("nan")

    if (
        megfigyelt.nunique(dropna=True) < 2
        or modell.nunique(dropna=True) < 2
    ):
        return float("nan")

    return float(
        megfigyelt.corr(
            modell,
            method="pearson",
        )
    )


def folytonos_metrikak(
    megfigyelt: pd.Series,
    modell: pd.Series,
) -> dict:
    """
    Általános folytonos validációs metrikák számítása.

    Bias definíció:

        ERA5 - állomás
    """

    parok = pd.DataFrame(
        {
            "megfigyelt": megfigyelt,
            "modell": modell,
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
        parok["modell"]
        - parok["megfigyelt"]
    )

    abszolut_hiba = hiba.abs()

    negyzetes_hiba = (
        hiba ** 2
    )

    return {
        "n": len(parok),
        "station_mean": float(
            parok["megfigyelt"].mean()
        ),
        "era5_mean": float(
            parok["modell"].mean()
        ),
        "mae": float(
            abszolut_hiba.mean()
        ),
        "rmse": float(
            math.sqrt(
                negyzetes_hiba.mean()
            )
        ),
        "bias": float(
            hiba.mean()
        ),
        "pearson_r": pearson_korrelacio(
            parok["megfigyelt"],
            parok["modell"],
        ),
    }


# ============================================================================
# 6. BEMENETEK BETÖLTÉSE
# ============================================================================


def fvg_betoltese() -> pd.DataFrame:
    """
    Betölti a kiválasztott FVG állomások napi állományát.
    """

    if not FVG_PARQUET.exists():

        raise FileNotFoundError(
            f"Nem található FVG Parquet:\n{FVG_PARQUET}"
        )

    adat = pd.read_parquet(
        FVG_PARQUET
    )

    adat = adat[
        adat["date"].between(
            KEZDO_DATUM,
            ZARO_DATUM,
            inclusive="both",
        )
    ].copy()

    return adat


def era5_betoltese() -> pd.DataFrame:
    """
    Betölti az ERA5 Silver napi adatokat, majd leszűkíti a validációs időszakra.
    """

    if not ERA5_PARQUET.exists():

        raise FileNotFoundError(
            f"Nem található ERA5 Silver Parquet:\n{ERA5_PARQUET}"
        )

    adat = pd.read_parquet(
        ERA5_PARQUET,
        columns=[
            "date",
            "latitude",
            "longitude",
            "avg_temp_c",
            "min_temp_c",
            "max_temp_c",
            "daily_precipitation_mm",
            "hour_count",
        ],
    )

    adat = adat[
        adat["date"].between(
            KEZDO_DATUM,
            ZARO_DATUM,
            inclusive="both",
        )
    ].copy()

    return adat


# ============================================================================
# 7. ÁLLOMÁS -> ERA5 GRID HOZZÁRENDELÉS
# ============================================================================


def grid_koordinatak_kinyerese(
    fvg: pd.DataFrame,
) -> pd.DataFrame:
    """
    A nearest_era5_grid_id mezőből kinyeri az ERA5 lat/lon koordinátát.

    Példa:

        46.50_12.75

    ->
        era5_latitude = 46.50
        era5_longitude = 12.75
    """

    eredmeny = fvg.copy()

    reszek = (
        eredmeny[
            "nearest_era5_grid_id"
        ]
        .str.split(
            "_",
            n=1,
            expand=True,
        )
    )

    if reszek.shape[1] != 2:

        raise RuntimeError(
            "Nem sikerült feldolgozni a nearest_era5_grid_id mezőt."
        )

    eredmeny[
        "era5_latitude"
    ] = pd.to_numeric(
        reszek[0],
        errors="raise",
    )

    eredmeny[
        "era5_longitude"
    ] = pd.to_numeric(
        reszek[1],
        errors="raise",
    )

    return eredmeny


# ============================================================================
# 8. ERA5 ÉS ÁLLOMÁSI ADATOK ILLESZTÉSE
# ============================================================================


def napi_adatok_illesztese(
    fvg: pd.DataFrame,
    era5: pd.DataFrame,
) -> pd.DataFrame:
    """
    Dátum + hozzárendelt ERA5 gridpont alapján összekapcsolja az adatokat.

    Az OSMER napi időablaka 00–24 UTC, ezért:

        station date D
        =
        ERA5 date D

    Nincs dátumeltolás.
    """

    fvg = grid_koordinatak_kinyerese(
        fvg
    )

    era5_atnevezett = era5.rename(
        columns={
            "latitude": (
                "era5_latitude"
            ),
            "longitude": (
                "era5_longitude"
            ),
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
                "era5_precip_mm_raw"
            ),
        }
    )

    illesztett = fvg.merge(
        era5_atnevezett,
        on=[
            "date",
            "era5_latitude",
            "era5_longitude",
        ],
        how="left",
        validate="m:1",
    )

    return illesztett


# ============================================================================
# 9. ERA5 CSAPADÉK QC
# ============================================================================


def era5_csapadek_qc(
    adat: pd.DataFrame,
) -> pd.DataFrame:
    """
    Az ERA5 napi csapadékot validációs munkapéldányban kezeli.

    Az ERA5/GEE feldolgozásban előfordulhatnak nagyon kis negatív
    lebegőpontos értékek a 0 mm közelében.

    A nyers értéket megőrizzük:

        era5_precip_mm_raw

    A validációhoz külön oszlop készül:

        era5_precip_mm

    amelyben a negatív értékeket 0 mm-re vágjuk.
    """

    eredmeny = adat.copy()

    negativ_maszk = (
        eredmeny[
            "era5_precip_mm_raw"
        ]
        < 0
    )

    negativ_db = int(
        negativ_maszk.sum()
    )

    if negativ_db:

        minimum = float(
            eredmeny.loc[
                negativ_maszk,
                "era5_precip_mm_raw",
            ].min()
        )

        print(
            "ERA5 negatív napi csapadékértékek: "
            f"{negativ_db}"
        )

        print(
            "Legkisebb negatív érték: "
            f"{minimum:.12f} mm"
        )

        print(
            "A validációs munkapéldányban ezeket 0 mm-re vágjuk."
        )

    eredmeny[
        "era5_precip_mm"
    ] = (
        eredmeny[
            "era5_precip_mm_raw"
        ]
        .clip(
            lower=0.0
        )
    )

    return eredmeny


# ============================================================================
# 10. ILLESZTÉS ELLENŐRZÉSE
# ============================================================================


def illesztes_ellenorzese(
    adat: pd.DataFrame,
) -> None:
    """
    Ellenőrzi, hogy minden FVG station-date sorhoz megvan-e az ERA5 sor.
    """

    print()
    print("=" * 100)
    print("ILLESZTÉS ELLENŐRZÉSE")
    print("=" * 100)

    print(
        f"Illesztett sorok: {len(adat)}"
    )

    hianyzo_era5 = int(
        adat[
            "era5_temp_mean_c"
        ].isna().sum()
    )

    print(
        "ERA5 középhőmérséklet nélküli sorok: "
        f"{hianyzo_era5}"
    )

    hibas_oraszam = int(
        (
            adat["hour_count"]
            != 24
        ).sum()
    )

    print(
        "hour_count != 24 sorok: "
        f"{hibas_oraszam}"
    )

    duplikalt = int(
        adat.duplicated(
            subset=[
                "station_code",
                "date",
            ],
            keep=False,
        ).sum()
    )

    print(
        "Duplikált station-date sorok: "
        f"{duplikalt}"
    )

    if hianyzo_era5:
        raise RuntimeError(
            "Hiányzó ERA5 napi sor található az illesztésben."
        )

    if hibas_oraszam:
        raise RuntimeError(
            "Nem minden illesztett ERA5 nap tartalmaz 24 órát."
        )

    if duplikalt:
        raise RuntimeError(
            "Duplikált station-date sor található."
        )

    print(
        "Illesztés: RENDBEN"
    )


# ============================================================================
# 11. HŐMÉRSÉKLETI VALIDÁCIÓ
# ============================================================================


def homerseklet_validacio(
    adat: pd.DataFrame,
) -> pd.DataFrame:
    """
    Tmin, Tmean és Tmax validáció állomásonként és pooled FVG szinten.
    """

    valtozok = {
        "tmin": (
            "temp_min_c",
            "era5_temp_min_c",
        ),
        "tmean": (
            "temp_mean_c",
            "era5_temp_mean_c",
        ),
        "tmax": (
            "temp_max_c",
            "era5_temp_max_c",
        ),
    }

    rekordok = []

    allomasok = (
        adat[
            [
                "station_code",
                "station_name",
                "validation_role",
                "elevation_m",
                "nearest_era5_grid_id",
                "nearest_era5_distance_km",
            ]
        ]
        .drop_duplicates()
        .sort_values(
            "station_code"
        )
    )

    for _, meta in allomasok.iterrows():

        allomas_adat = adat[
            adat["station_code"]
            == meta["station_code"]
        ]

        for valtozo_nev, (
            station_oszlop,
            era5_oszlop,
        ) in valtozok.items():

            metrika = folytonos_metrikak(
                allomas_adat[
                    station_oszlop
                ],
                allomas_adat[
                    era5_oszlop
                ],
            )

            rekordok.append(
                {
                    "scope": "station",
                    "station_code": (
                        meta["station_code"]
                    ),
                    "station_name": (
                        meta["station_name"]
                    ),
                    "validation_role": (
                        meta["validation_role"]
                    ),
                    "elevation_m": (
                        meta["elevation_m"]
                    ),
                    "nearest_era5_grid_id": (
                        meta[
                            "nearest_era5_grid_id"
                        ]
                    ),
                    "nearest_era5_distance_km": (
                        meta[
                            "nearest_era5_distance_km"
                        ]
                    ),
                    "variable": valtozo_nev,
                    **metrika,
                }
            )

    # ----------------------------------------------------------------------
    # Pooled FVG:
    #
    # minden station-day pár egy közös mintába kerül.
    # Ez nem térbeli átlag, hanem az összes érvényes station-day pár
    # együttes validációja.
    # ----------------------------------------------------------------------

    for valtozo_nev, (
        station_oszlop,
        era5_oszlop,
    ) in valtozok.items():

        metrika = folytonos_metrikak(
            adat[
                station_oszlop
            ],
            adat[
                era5_oszlop
            ],
        )

        rekordok.append(
            {
                "scope": "pooled",
                "station_code": "ALL",
                "station_name": "FVG pooled",
                "validation_role": "all",
                "elevation_m": np.nan,
                "nearest_era5_grid_id": np.nan,
                "nearest_era5_distance_km": np.nan,
                "variable": valtozo_nev,
                **metrika,
            }
        )

    return pd.DataFrame(
        rekordok
    )


# ============================================================================
# 12. CSAPADÉK FOLYTONOS VALIDÁCIÓ
# ============================================================================


def csapadek_validacio(
    adat: pd.DataFrame,
) -> pd.DataFrame:
    """
    Napi csapadék folytonos metrikák állomásonként és pooled szinten.
    """

    rekordok = []

    csoportok = []

    for allomas_kod, csoport in adat.groupby(
        "station_code",
        sort=True,
    ):

        elso = csoport.iloc[0]

        csoportok.append(
            (
                "station",
                allomas_kod,
                elso["station_name"],
                elso["validation_role"],
                csoport,
            )
        )

    csoportok.append(
        (
            "pooled",
            "ALL",
            "FVG pooled",
            "all",
            adat,
        )
    )

    for (
        scope,
        allomas_kod,
        allomas_nev,
        szerep,
        csoport,
    ) in csoportok:

        metrika = folytonos_metrikak(
            csoport["precip_mm"],
            csoport["era5_precip_mm"],
        )

        rekordok.append(
            {
                "scope": scope,
                "station_code": allomas_kod,
                "station_name": allomas_nev,
                "validation_role": szerep,
                **metrika,
            }
        )

    return pd.DataFrame(
        rekordok
    )


# ============================================================================
# 13. CSAPADÉK ESEMÉNYMETRIKÁK
# ============================================================================


def kuszob_metrikak(
    megfigyelt: pd.Series,
    modell: pd.Series,
    kuszob: float,
) -> dict:
    """
    Bináris csapadékesemény-metrikák egy megadott küszöbre.

    Esemény:

        napi csapadék >= küszöb
    """

    parok = pd.DataFrame(
        {
            "station": megfigyelt,
            "era5": modell,
        }
    ).dropna()

    station_esemeny = (
        parok["station"]
        >= kuszob
    )

    era5_esemeny = (
        parok["era5"]
        >= kuszob
    )

    talalat = int(
        (
            station_esemeny
            & era5_esemeny
        ).sum()
    )

    kihagyas = int(
        (
            station_esemeny
            & ~era5_esemeny
        ).sum()
    )

    teves_riasztas = int(
        (
            ~station_esemeny
            & era5_esemeny
        ).sum()
    )

    helyes_nem_esemeny = int(
        (
            ~station_esemeny
            & ~era5_esemeny
        ).sum()
    )

    megfigyelt_esemenyek = (
        talalat
        + kihagyas
    )

    era5_esemenyek = (
        talalat
        + teves_riasztas
    )

    pod = biztonsagos_osztas(
        talalat,
        talalat + kihagyas,
    )

    far = biztonsagos_osztas(
        teves_riasztas,
        talalat + teves_riasztas,
    )

    csi = biztonsagos_osztas(
        talalat,
        talalat
        + kihagyas
        + teves_riasztas,
    )

    frequency_bias = biztonsagos_osztas(
        era5_esemenyek,
        megfigyelt_esemenyek,
    )

    # ----------------------------------------------------------------------
    # Csapadékmennyiség azokon a napokon, amikor a station szerint
    # valóban elérte a küszöböt.
    #
    # Ez különösen a >=20 mm nehéz csapadék eseményeknél lesz hasznos.
    # ----------------------------------------------------------------------

    station_event_parok = parok[
        station_esemeny
    ]

    if station_event_parok.empty:

        station_event_mean = np.nan
        era5_on_station_event_mean = np.nan
        amount_bias = np.nan

    else:

        station_event_mean = float(
            station_event_parok[
                "station"
            ].mean()
        )

        era5_on_station_event_mean = float(
            station_event_parok[
                "era5"
            ].mean()
        )

        amount_bias = (
            era5_on_station_event_mean
            - station_event_mean
        )

    return {
        "valid_pairs": len(parok),
        "observed_events": (
            megfigyelt_esemenyek
        ),
        "era5_events": (
            era5_esemenyek
        ),
        "hits": talalat,
        "misses": kihagyas,
        "false_alarms": teves_riasztas,
        "correct_negatives": (
            helyes_nem_esemeny
        ),
        "pod": pod,
        "far": far,
        "csi": csi,
        "frequency_bias": (
            frequency_bias
        ),
        "station_event_mean_mm": (
            station_event_mean
        ),
        "era5_on_station_event_mean_mm": (
            era5_on_station_event_mean
        ),
        "amount_bias_on_station_events_mm": (
            amount_bias
        ),
    }


def csapadek_kuszob_validacio(
    adat: pd.DataFrame,
) -> pd.DataFrame:
    """
    Eseményküszöbös csapadékvalidáció állomásonként és pooled szinten.
    """

    rekordok = []

    csoportok = []

    for allomas_kod, csoport in adat.groupby(
        "station_code",
        sort=True,
    ):

        elso = csoport.iloc[0]

        csoportok.append(
            (
                "station",
                allomas_kod,
                elso["station_name"],
                elso["validation_role"],
                csoport,
            )
        )

    csoportok.append(
        (
            "pooled",
            "ALL",
            "FVG pooled",
            "all",
            adat,
        )
    )

    for (
        scope,
        allomas_kod,
        allomas_nev,
        szerep,
        csoport,
    ) in csoportok:

        for kuszob in (
            CSAPADEK_KUSZOBOK_MM
        ):

            metrika = kuszob_metrikak(
                csoport["precip_mm"],
                csoport["era5_precip_mm"],
                kuszob,
            )

            rekordok.append(
                {
                    "scope": scope,
                    "station_code": (
                        allomas_kod
                    ),
                    "station_name": (
                        allomas_nev
                    ),
                    "validation_role": (
                        szerep
                    ),
                    "threshold_mm": (
                        kuszob
                    ),
                    **metrika,
                }
            )

    return pd.DataFrame(
        rekordok
    )


# ============================================================================
# 14. EREDMÉNYEK KIÍRÁSA
# ============================================================================


def eredmenyek_kiirasa(
    homerseklet: pd.DataFrame,
    csapadek: pd.DataFrame,
    kuszobok: pd.DataFrame,
) -> None:
    """
    A legfontosabb baseline eredményeket áttekinthetően kiírja.
    """

    print()
    print("=" * 100)
    print("HŐMÉRSÉKLETI BASELINE")
    print("=" * 100)

    print(
        homerseklet[
            [
                "station_code",
                "station_name",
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
    print("=" * 100)
    print("CSAPADÉK FOLYTONOS BASELINE")
    print("=" * 100)

    print(
        csapadek[
            [
                "station_code",
                "station_name",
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
    print("=" * 100)
    print("CSAPADÉK ESEMÉNYMETRIKÁK")
    print("=" * 100)

    print(
        kuszobok[
            [
                "station_code",
                "threshold_mm",
                "observed_events",
                "era5_events",
                "pod",
                "far",
                "csi",
                "frequency_bias",
                "amount_bias_on_station_events_mm",
            ]
        ].to_string(
            index=False
        )
    )


# ============================================================================
# 15. FŐPROGRAM
# ============================================================================


def main() -> None:
    """
    Az ERA5 ↔ FVG baseline validáció teljes munkafolyamata.
    """

    print(
        "FVG állomásadatok betöltése..."
    )

    fvg = fvg_betoltese()

    print(
        f"FVG sorok: {len(fvg):,}"
    )

    print(
        "ERA5 Silver betöltése..."
    )

    era5 = era5_betoltese()

    print(
        f"ERA5 validációs időszak sorai: {len(era5):,}"
    )

    print(
        "FVG állomások illesztése a hozzárendelt ERA5 gridpontokhoz..."
    )

    illesztett = napi_adatok_illesztese(
        fvg,
        era5,
    )

    illesztett = era5_csapadek_qc(
        illesztett
    )

    illesztes_ellenorzese(
        illesztett
    )

    # ----------------------------------------------------------------------
    # A teljes illesztett napi állomány mentése azért hasznos, mert az
    # elevation correction, seasonality és további diagnosztika már ebből
    # dolgozhat újabb join nélkül.
    # ----------------------------------------------------------------------

    KIMENET_KONYVTAR.mkdir(
        parents=True,
        exist_ok=True,
    )

    illesztett.to_parquet(
        ILLESZTETT_PARQUET,
        index=False,
    )

    print()
    print(
        "Hőmérsékleti baseline számítása..."
    )

    homerseklet = homerseklet_validacio(
        illesztett
    )

    print(
        "Csapadék folytonos baseline számítása..."
    )

    csapadek = csapadek_validacio(
        illesztett
    )

    print(
        "Csapadék eseményküszöbök számítása..."
    )

    kuszobok = (
        csapadek_kuszob_validacio(
            illesztett
        )
    )

    homerseklet.to_csv(
        HOMERSEKLET_METRIKAK_CSV,
        index=False,
    )

    csapadek.to_csv(
        CSAPADEK_METRIKAK_CSV,
        index=False,
    )

    kuszobok.to_csv(
        CSAPADEK_KUSZOB_METRIKAK_CSV,
        index=False,
    )

    eredmenyek_kiirasa(
        homerseklet,
        csapadek,
        kuszobok,
    )

    print()
    print("=" * 100)
    print("MENTETT FÁJLOK")
    print("=" * 100)

    print(
        ILLESZTETT_PARQUET
    )

    print(
        HOMERSEKLET_METRIKAK_CSV
    )

    print(
        CSAPADEK_METRIKAK_CSV
    )

    print(
        CSAPADEK_KUSZOB_METRIKAK_CSV
    )


if __name__ == "__main__":
    main()