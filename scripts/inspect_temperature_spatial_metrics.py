
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ERA5 — HŐMÉRSÉKLETI HIBAMETRIKÁK ÉS TÉRINFORMATIKAI ADATOK EGYEZTETÉSE

A program célja:
    1. A 12 referenciaállomás térinformatikai metaadatainak betöltése.
    2. A négy régió hőmérsékleti validációs tábláinak ellenőrzése.
    3. Az RMSE/MAE értékek állomáshoz rendelése veszteségmentesen.
    4. A különböző meteorológiai változók és kiértékelési
       beállítások felismerésének előkészítése.
    5. Ellenőrző CSV készítése a következő elemzéshez.

FONTOS:
    Egy állomáshoz több validációs sor is tartozhat.
    Ezek közül a program NEM választ önkényesen, és NEM átlagolja
    az RMSE/MAE értékeket. A végleges térbeli korrelációs vizsgálat
    csak a hőmérsékleti változók egyeztetése után következik.

    Az eredeti fájlokat a program nem módosítja.
"""

from pathlib import Path
import json
import pandas as pd


# ============================================================
# 1. PROJEKTÚTVONALAK
# ============================================================

PROJEKT = Path(__file__).resolve().parent.parent

ALAP = PROJEKT / "reports/geospatial/stations/validation_12"

TERBELI_FAJL = ALAP / "station_era5_spatial_metadata_12.csv"

KIMENET = ALAP / "spatial_analysis"

# Csak a HŐMÉRSÉKLETI validációs táblákat használjuk.
# A csapadék RMSE-értékei (mm) nem keverhetők a °C-os értékekkel.
HOMERSEKLETI_FORRASOK = {
    "Trentino": (
        "data/processed/analytics/stations/meteotrentino/validation/"
        "era5_vs_meteotrentino_summary_2010_2025.csv"
    ),
    "Dél-Tirol": (
        "reports/validation/south_tyrol/"
        "south_tyrol_temperature_validation_summary_2010_2025.csv"
    ),
    "Friuli–Venezia Giulia": (
        "data/processed/stations/fvg/validation/"
        "fvg_era5_temperature_metrics_2010_2025.csv"
    ),
    "Ausztria (Kelet-Tirol)": (
        "data/processed/stations/austria/validation/"
        "austria_era5_temperature_metrics_2010_2025.csv"
    ),
}

AZONOSITO_NEVEK = (
    "station_id",
    "station_code",
    "station_name",
    "station",
)

MAE_NEVEK = ("mae_c", "mae")

RMSE_NEVEK = ("rmse_c", "rmse")

BIAS_NEVEK = (
    "bias_era5_minus_station_c",
    "bias_era5_minus_station",
    "bias_c",
    "bias",
)

KORRELACIO_NEVEK = (
    "pearson_r",
    "correlation",
)

# Ezekből az oszlopokból láthatjuk például, hogy napi átlag-,
# maximum- vagy minimumhőmérsékletet értékeltünk-e.
LEIRO_KULCSSZAVAK = (
    "variable",
    "parameter",
    "element",
    "quantity",
    "type",
    "aggregation",
    "statistic",
    "measurement",
    "target",
    "period",
    "method",
    "correction",
    "adjust",
    "season",
    "sensor",
    "unit",
    "year",
    "temperature",
    "field",
)


# ============================================================
# 2. FÁJLOK BIZTONSÁGOS BEOLVASÁSA
# ============================================================

def csv_beolvasasa(fajl: Path) -> pd.DataFrame:
    """
    CSV beolvasása állomásazonosítók megőrzésével.
    """

    if not fajl.exists():
        raise FileNotFoundError(
            f"Hiányzó adatfájl: {fajl}"
        )

    for kodolas in (
        "utf-8-sig",
        "cp1252",
        "latin-1",
    ):
        try:
            return pd.read_csv(
                fajl,
                dtype="string",
                encoding=kodolas,
                sep=None,
                engine="python",
            )

        except UnicodeError:
            continue

    raise ValueError(
        f"Nem sikerült beolvasni: {fajl}"
    )


def oszlop_keresese(
    adat: pd.DataFrame,
    nevek,
) -> str | None:
    """
    Az első megfelelő oszlop azonosítása.
    """

    oszlopok = {
        str(c).strip().lower(): c
        for c in adat.columns
    }

    return next(
        (
            oszlopok[n]
            for n in nevek
            if n in oszlopok
        ),
        None,
    )


def ertek_szamma(ertek):
    """
    Hiányzó és tizedesvesszős értékek
    biztonságos átalakítása.
    """

    if pd.isna(ertek):
        return None

    szoveg = (
        str(ertek)
        .strip()
        .replace(",", ".")
    )

    szam = pd.to_numeric(
        szoveg,
        errors="coerce",
    )

    return (
        None
        if pd.isna(szam)
        else float(szam)
    )


def azonosito_tisztitasa(ertek):
    """
    Állomásazonosítók egységesítése.

    Példák:
        55.0  → 55
        T0032 → T0032
    """

    if pd.isna(ertek):
        return ""

    szoveg = str(ertek).strip()

    return (
        szoveg[:-2]
        if szoveg.endswith(".0")
        else szoveg
    )


# ============================================================
# 3. TÉRINFORMATIKAI METAADATOK ELLENŐRZÉSE
# ============================================================

def terbeli_adatok_betoltese() -> pd.DataFrame:
    """
    A 12 állomás azonosítóinak és
    metaadatainak ellenőrzése.
    """

    adat = csv_beolvasasa(
        TERBELI_FAJL
    )

    kotelezo = {
        "regio",
        "station_id",
        "latitude",
        "longitude",
        "reported_distance_km",
        "absolute_elevation_difference_m",
    }

    hianyzo = kotelezo - set(
        adat.columns
    )

    if hianyzo:
        raise ValueError(
            "Hiányzó térinformatikai mezők: "
            f"{sorted(hianyzo)}"
        )

    adat["station_id"] = (
        adat["station_id"]
        .map(azonosito_tisztitasa)
    )

    adat["regio"] = (
        adat["regio"].str.strip()
    )

    if (
        len(adat) != 12
        or adat["regio"].nunique() != 4
    ):
        raise ValueError(
            "Nem pontosan 12 állomás és "
            "4 régió szerepel a táblában."
        )

    if adat.duplicated(
        ["regio", "station_id"]
    ).any():
        raise ValueError(
            "Duplikált régió–állomásazonosító található."
        )

    return adat


# ============================================================
# 4. VALIDÁCIÓS METRIKÁK ÖSSZEKAPCSOLÁSA
# ============================================================

def metrikak_osszekapcsolasa(
    terbeli: pd.DataFrame,
) -> pd.DataFrame:
    """
    Minden hőmérsékleti metrikasort az állomásához rendel.

    Nem választ ki tetszőleges sort akkor sem,
    ha egy állomáshoz több hőmérsékleti változó
    vagy kiértékelési módszer tartozik.
    """

    rekordok = []

    # Régió és állomásazonosító alapján
    # gyorsan visszakereshető metaadatok.
    elvart = {
        (str(s.regio), str(s.station_id)): s
        for s in terbeli.itertuples(index=False)
    }

    for regio, relativ in HOMERSEKLETI_FORRASOK.items():

        fajl = PROJEKT / relativ

        adat = csv_beolvasasa(fajl)

        azonosito = oszlop_keresese(
            adat,
            AZONOSITO_NEVEK,
        )

        mae_mezo = oszlop_keresese(
            adat,
            MAE_NEVEK,
        )

        rmse_mezo = oszlop_keresese(
            adat,
            RMSE_NEVEK,
        )

        bias_mezo = oszlop_keresese(
            adat,
            BIAS_NEVEK,
        )

        r_mezo = oszlop_keresese(
            adat,
            KORRELACIO_NEVEK,
        )

        if not (
            azonosito
            and mae_mezo
            and rmse_mezo
        ):
            raise ValueError(
                f"{regio}: hiányzó azonosító, "
                "MAE vagy RMSE.\n"
                f"Oszlopok: {list(adat.columns)}"
            )

        # Csak a 12 vizsgált referenciaállomás
        # metrikarekordjait használjuk fel.
        adat["_allomas_id"] = (
            adat[azonosito]
            .map(azonosito_tisztitasa)
        )

        ervenyes_kodok = {
            kod
            for r, kod in elvart
            if r == regio
        }

        adat = adat[
            adat["_allomas_id"].isin(
                ervenyes_kodok
            )
        ]

        print(
            f"\n{regio}: "
            f"{len(adat)} metrikasor"
        )

        # ----------------------------------------------------
        # 4.1. Metrikasorok feldolgozása
        # ----------------------------------------------------

        for eredeti_index, sor in adat.iterrows():

            kod = sor["_allomas_id"]

            ter = elvart[
                (regio, kod)
            ]

            mae = ertek_szamma(
                sor[mae_mezo]
            )

            rmse = ertek_szamma(
                sor[rmse_mezo]
            )

            bias = (
                ertek_szamma(sor[bias_mezo])
                if bias_mezo
                else None
            )

            korrelacio = (
                ertek_szamma(sor[r_mezo])
                if r_mezo
                else None
            )

            # ------------------------------------------------
            # 4.2. A változó és a módszertan megőrzése
            # ------------------------------------------------

            # Megőrizzük a forrás összes további
            # rendelkezésre álló metaadatát.
            kulon_mezok = {
                str(c): str(sor[c])
                for c in adat.columns
                if c not in {
                    azonosito,
                    mae_mezo,
                    rmse_mezo,
                    bias_mezo,
                    r_mezo,
                    "_allomas_id",
                }
                and pd.notna(sor[c])
            }

            # Az összehasonlíthatósághoz fontos
            # leíró mezőket külön is összegyűjtjük.
            leirok = {
                kulcs: ertek
                for kulcs, ertek in kulon_mezok.items()
                if any(
                    szo in kulcs.lower()
                    for szo in LEIRO_KULCSSZAVAK
                )
            }

            leiras = (
                "; ".join(
                    f"{k}={v}"
                    for k, v in leirok.items()
                )
                or "nincs egyértelmű változó-/módszerjelölés"
            )

            # ------------------------------------------------
            # 4.3. Metrikaértékek ellenőrzése
            # ------------------------------------------------

            hibak = []

            if mae is None or rmse is None:

                hibak.append(
                    "hiányzó MAE/RMSE"
                )

            elif (
                mae < 0
                or rmse < 0
                or rmse + 1e-8 < mae
            ):

                hibak.append(
                    "MAE/RMSE ellenőrzendő"
                )

            # ------------------------------------------------
            # 4.4. Egységes eredményrekord
            # ------------------------------------------------

            rekordok.append({

                "regio": regio,

                "station_id": kod,

                "station_name": str(
                    getattr(
                        ter,
                        "station_name",
                        kod,
                    )
                ),

                "forras_sorszam": (
                    int(eredeti_index) + 2
                ),

                "mae_ertek": mae,

                "rmse_ertek": rmse,

                "bias_ertek": bias,

                "pearson_r": korrelacio,

                "era5_tavolsag_km": (
                    ertek_szamma(
                        ter.reported_distance_km
                    )
                ),

                "abszolut_magassagkulonbseg_m": (
                    ertek_szamma(
                        ter.absolute_elevation_difference_m
                    )
                ),

                "valtozo_es_modszertan": leiras,

                "tovabbi_forrasmezok_json": (
                    json.dumps(
                        kulon_mezok,
                        ensure_ascii=False,
                    )
                ),

                "minosegi_figyelmeztetes": (
                    " | ".join(hibak)
                ),

                "forrasfajl": relativ,
            })

            print(
                f"  {kod} | "
                f"MAE={mae} | "
                f"RMSE={rmse} | "
                f"{leiras[:170]}"
            )

    return pd.DataFrame(rekordok)


# ============================================================
# 5. EREDMÉNYEK MENTÉSE ÉS ELLENŐRZÉSE
# ============================================================

def main():

    print("=" * 90)
    print(
        "ERA5 — HŐMÉRSÉKLETI METRIKÁK "
        "TÉRINFORMATIKAI EGYEZTETÉSE"
    )
    print("=" * 90)

    KIMENET.mkdir(
        parents=True,
        exist_ok=True,
    )

    # --------------------------------------------------------
    # 5.1. Állomási metaadatok betöltése
    # --------------------------------------------------------

    terbeli = terbeli_adatok_betoltese()

    # --------------------------------------------------------
    # 5.2. Hőmérsékleti metrikák összekapcsolása
    # --------------------------------------------------------

    eredmeny = metrikak_osszekapcsolasa(
        terbeli
    )

    # --------------------------------------------------------
    # 5.3. Eredmények mentése
    # --------------------------------------------------------

    cel = (
        KIMENET
        / "temperature_spatial_metric_candidates.csv"
    )

    eredmeny.to_csv(
        cel,
        index=False,
        encoding="utf-8-sig",
    )

    # --------------------------------------------------------
    # 5.4. Állomásonkénti sorok összesítése
    # --------------------------------------------------------

    darabszam = (
        eredmeny.groupby(
            ["regio", "station_id"]
        )
        .size()
        .rename("metrikasorok")
        .reset_index()
    )

    print("\n" + "=" * 90)
    print("ÁLLOMÁSONKÉNTI METRIKASOROK")
    print("=" * 90)

    print(
        darabszam.to_string(
            index=False
        )
    )

    # --------------------------------------------------------
    # 5.5. Hiányzó és többszörös egyezések
    # --------------------------------------------------------

    kulcsok = set(
        zip(
            eredmeny["regio"],
            eredmeny["station_id"],
        )
    )

    hianyzo = sorted(
        set(
            zip(
                terbeli["regio"],
                terbeli["station_id"],
            )
        )
        - kulcsok
    )

    tobb_sor = int(
        (
            darabszam["metrikasorok"] > 1
        ).sum()
    )

    figyelmeztetes = int(
        eredmeny[
            "minosegi_figyelmeztetes"
        ]
        .fillna("")
        .ne("")
        .sum()
    )

    # ========================================================
    # 6. ÖSSZESÍTÉS
    # ========================================================

    print("\nÖSSZESÍTÉS")
    print("-" * 90)

    print(
        f"Vizsgált állomások: {len(terbeli)}"
    )

    print(
        "Összekapcsolt metrikasorok: "
        f"{len(eredmeny)}"
    )

    print(
        "Több sorral rendelkező állomások: "
        f"{tobb_sor}"
    )

    print(
        "Metrikaérték-figyelmeztetések: "
        f"{figyelmeztetes}"
    )

    print(
        "Hiányzó állomások: "
        f"{hianyzo or 'nincsenek'}"
    )

    print(
        f"Mentett ellenőrző tábla: {cel}"
    )

    print("\nKÖVETKEZŐ FELADAT:")

    print(
        "Az azonos meteorológiai változók "
        "és időszakok kiválasztása;"
    )

    print(
        "csak utána következik az "
        "RMSE–távolság/magasság elemzés."
    )

    print("=" * 90)


# ============================================================
# 7. PROGRAM INDÍTÁSA
# ============================================================

if __name__ == "__main__":
    main()
