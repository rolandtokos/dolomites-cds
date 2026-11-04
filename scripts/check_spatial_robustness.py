
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ERA5 — TÉRBELI HIBAÖSSZEFÜGGÉSEK ROBUSZTUSSÁGI ELLENŐRZÉSE

Szakdolgozat:
A Dolomitok meteorológiai adatainak térbeli és időbeli elemzése.

Feladatok:
    1. A 12 referenciaállomás Tmin/Tmax eredményeinek beolvasása.
    2. Pearson- és Spearman-korrelációk újraszámítása.
    3. Leave-one-out érzékenységvizsgálat.
    4. Régión belüli, központosított korrelációk számítása.
    5. A mértékegységek és forrásmetaadatok ellenőrzése.
    6. Ellenőrző CSV-táblák készítése.

Fontos:
    A régión belüli elemzés feltáró jellegű.
    Nem bizonyít ok-okozati összefüggést.

    Az eredeti adatokat a program nem módosítja.
"""

from pathlib import Path
import json

import pandas as pd


# ============================================================
# 1. PROJEKTBEÁLLÍTÁSOK
# ============================================================

PROJEKT = Path(__file__).resolve().parent.parent

ALAP = (
    PROJEKT
    / "reports/geospatial/stations/validation_12/"
    "spatial_analysis/rmse_spatial_relationships"
)

BEMENET = (
    ALAP / "temperature_tmin_tmax_spatial_24.csv"
)

KIMENET = (
    ALAP / "robustness_checks"
)

TERBELI_MUTATOK = {
    "era5_tavolsag_km": "Rácsponttávolság",

    "abszolut_magassagkulonbseg_m": (
        "Abszolút magasságkülönbség"
    ),
}


# ============================================================
# 2. ADATOK BETÖLTÉSE ÉS ELLENŐRZÉSE
# ============================================================

def adatok_betoltese():
    """
    A korábbi elemzés 24 Tmin/Tmax rekordjának
    beolvasása és alapvető ellenőrzése.
    """

    if not BEMENET.exists():
        raise FileNotFoundError(
            f"Nem található: {BEMENET}"
        )

    adat = pd.read_csv(
        BEMENET,
        dtype={"station_id": "string"},
    )

    kotelezo = {
        "regio",
        "station_id",
        "valtozo",
        "rmse_ertek",
        "mae_ertek",
        "era5_tavolsag_km",
        "abszolut_magassagkulonbseg_m",
        "mertekegyseg_ellenorzes",
        "tovabbi_forrasmezok_json",
        "forrasfajl",
    }

    hiany = kotelezo - set(adat.columns)

    if hiany:
        raise ValueError(
            f"Hiányzó oszlopok: {sorted(hiany)}"
        )

    adat["station_id"] = (
        adat["station_id"].str.strip()
    )

    # A statisztikai mezők numerikus átalakítása.
    for mezo in (
        "rmse_ertek",
        "mae_ertek",
        *TERBELI_MUTATOK,
    ):
        adat[mezo] = pd.to_numeric(
            adat[mezo],
            errors="coerce",
        )

    if (
        len(adat) != 24
        or set(adat["valtozo"]) != {"Tmin", "Tmax"}
    ):
        raise ValueError(
            "A bemenetnek 24 Tmin/Tmax "
            "metrikasort kell tartalmaznia."
        )

    if adat.duplicated([
        "regio",
        "station_id",
        "valtozo",
    ]).any():
        raise ValueError(
            "Duplikált állomás–változó pár található."
        )

    if adat[
        [
            "rmse_ertek",
            "mae_ertek",
            "era5_tavolsag_km",
        ]
    ].isna().any().any():
        raise ValueError(
            "Hiányzó RMSE, MAE vagy rácsponttávolság."
        )

    if (
        (adat["rmse_ertek"] < adat["mae_ertek"]).any()
        or (adat["mae_ertek"] < 0).any()
    ):
        raise ValueError(
            "Érvénytelen RMSE/MAE érték."
        )

    allomasok_szama = (
        adat[["regio", "station_id"]]
        .drop_duplicates()
        .shape[0]
    )

    if allomasok_szama != 12:
        raise ValueError(
            "Nem pontosan 12 különböző állomás található."
        )

    return adat


# ============================================================
# 3. KORRELÁCIÓK KISZÁMÍTÁSA
# ============================================================

def korrelacio(adat, x):
    """
    Pearson- és Spearman-korreláció számítása.

    Csak teljes és érvényes adatpárokat használunk.
    """

    resz = adat[
        [x, "rmse_ertek"]
    ].dropna()

    if (
        len(resz) < 3
        or resz[x].nunique() < 2
        or resz["rmse_ertek"].nunique() < 2
    ):
        return float("nan"), float("nan")

    pearson = resz[x].corr(
        resz["rmse_ertek"],
        method="pearson",
    )

    spearman = resz[x].corr(
        resz["rmse_ertek"],
        method="spearman",
    )

    return pearson, spearman


# ============================================================
# 4. LEAVE-ONE-OUT ÉRZÉKENYSÉGVIZSGÁLAT
# ============================================================

def erzekenyseg(adat):
    """
    Egyenként elhagyja a referenciaállomásokat,
    majd újraszámítja a korrelációkat.

    Ez megmutatja, hogy egyetlen állomás mennyire
    befolyásolja a teljes mintára számított eredményt.
    """

    reszletes = []
    osszesito = []

    for valtozo in ("Tmin", "Tmax"):

        alap = adat.loc[
            adat["valtozo"] == valtozo
        ].copy()

        for mezo, megnevezes in TERBELI_MUTATOK.items():

            minta = alap.dropna(
                subset=[mezo, "rmse_ertek"]
            ).copy()

            eredeti_r, eredeti_rho = korrelacio(
                minta,
                mezo,
            )

            sorok = []

            # ------------------------------------------------
            # 4.1. Állomások egyenkénti kihagyása
            # ------------------------------------------------

            for index, sor in minta.iterrows():

                maradek = minta.drop(
                    index=index
                )

                r, rho = korrelacio(
                    maradek,
                    mezo,
                )

                sorok.append({
                    "valtozo": valtozo,
                    "mutato": megnevezes,

                    "kihagyott_regio": sor["regio"],

                    "kihagyott_allomas": (
                        sor["station_id"]
                    ),

                    "maradek_n": len(maradek),

                    "pearson_r": r,
                    "spearman_rho": rho,
                })

            reszletes.extend(sorok)

            # ------------------------------------------------
            # 4.2. Korrelációváltozások összesítése
            # ------------------------------------------------

            pearsonok = pd.Series(
                [s["pearson_r"] for s in sorok],
                dtype=float,
            )

            spearmanok = pd.Series(
                [s["spearman_rho"] for s in sorok],
                dtype=float,
            )

            legnagyobb = max(
                sorok,
                key=lambda s: abs(
                    s["pearson_r"] - eredeti_r
                ),
            )

            osszesito.append({
                "valtozo": valtozo,
                "mutato": megnevezes,

                "eredeti_n": len(minta),

                "eredeti_pearson_r": eredeti_r,
                "eredeti_spearman_rho": eredeti_rho,

                "loo_pearson_min": pearsonok.min(),
                "loo_pearson_max": pearsonok.max(),

                "loo_spearman_min": spearmanok.min(),
                "loo_spearman_max": spearmanok.max(),

                "legnagyobb_hatast_kivalto_allomas": (
                    legnagyobb["kihagyott_allomas"]
                ),

                "max_abs_pearson_valtozas": abs(
                    legnagyobb["pearson_r"]
                    - eredeti_r
                ),
            })

    return (
        pd.DataFrame(osszesito),
        pd.DataFrame(reszletes),
    )


# ============================================================
# 5. RÉGIÓN BELÜLI KORRELÁCIÓK
# ============================================================

def region_beluli_korrelaciok(adat):
    """
    A régióátlagtól való eltérések kapcsolata.

    Módszer:
        - az egyes térbeli mutatókból kivonjuk
          a megfelelő régió átlagát,
        - az RMSE-értékekből szintén kivonjuk
          a megfelelő régió átlagát,
        - a központosított adatokra korrelációt
          számítunk.

    Ez feltáró érzékenységi ellenőrzés.
    Nem oksági becslés.
    """

    eredmeny = []

    for valtozo in ("Tmin", "Tmax"):

        for mezo, nev in TERBELI_MUTATOK.items():

            resz = adat.loc[
                adat["valtozo"] == valtozo,
                ["regio", mezo, "rmse_ertek"],
            ].dropna().copy()

            # A térbeli változó régión belüli eltérése.
            resz["x_kozpontositott"] = (
                resz[mezo]
                - resz.groupby("regio")[mezo]
                .transform("mean")
            )

            # Az RMSE régión belüli eltérése.
            resz["rmse_kozpontositott"] = (
                resz["rmse_ertek"]
                - resz.groupby("regio")["rmse_ertek"]
                .transform("mean")
            )

            if (
                len(resz) >= 4
                and resz["x_kozpontositott"].nunique() > 1
                and resz["rmse_kozpontositott"].nunique() > 1
            ):

                r = resz[
                    "x_kozpontositott"
                ].corr(
                    resz["rmse_kozpontositott"]
                )

            else:
                r = float("nan")

            eredmeny.append({
                "valtozo": valtozo,
                "mutato": nev,

                "n": len(resz),

                "regiok_szama": (
                    resz["regio"].nunique()
                ),

                "regio_kozpontositott_pearson_r": r,

                "megjegyzes": (
                    "Feltáró érzékenységi kontroll; "
                    "nem oksági becslés"
                ),
            })

    return pd.DataFrame(eredmeny)


# ============================================================
# 6. MÉRTÉKEGYSÉGEK ÉS FORRÁSMETAADATOK AUDITJA
# ============================================================

def modszertani_audit(adat):
    """
    Összegyűjti a mértékegységeket, a változóneveket
    és a módszertani szempontból releváns forrásmezőket.

    Cél:
        - a hiányzó mértékegységek azonosítása,
        - az időszakok és kiértékelési módszerek
          későbbi ellenőrzésének támogatása.
    """

    rekordok = []

    for sor in adat.itertuples(index=False):

        meta_szoveg = (
            sor.tovabbi_forrasmezok_json
        )

        try:

            meta = (
                json.loads(meta_szoveg)
                if isinstance(meta_szoveg, str)
                else {}
            )

        except json.JSONDecodeError as hiba:

            raise ValueError(
                "Hibás forrás-metaadat JSON: "
                f"{sor.regio}/{sor.station_id}"
            ) from hiba

        if not isinstance(meta, dict):
            raise ValueError(
                "A forrásmetaadat nem JSON-objektum."
            )

        # A módszertani összehasonlíthatósághoz
        # fontosnak tekintett metaadatok.
        relevans = {
            kulcs: ertek

            for kulcs, ertek in meta.items()

            if any(
                szo in kulcs.lower()

                for szo in (
                    "year",
                    "date",
                    "period",
                    "sample",
                    "count",
                    "time",
                    "aggregation",
                    "correction",
                    "method",
                    "unit",
                    "variable",
                    "measurement",
                    "n_pairs",
                )
            )
        }

        allapot = str(
            sor.mertekegyseg_ellenorzes
        )

        rekordok.append({
            "regio": sor.regio,

            "station_id": sor.station_id,

            "valtozo": sor.valtozo,

            "mertekegyseg_allapot": allapot,

            "forrasfajl": sor.forrasfajl,

            "forras_valtozo": (
                meta.get("variable", "")
            ),

            "forras_mertekegyseg": (
                meta.get("unit", "")
            ),

            "forras_leiro_mezok": json.dumps(
                relevans,
                ensure_ascii=False,
            ),

            "ellenorizendo": (
                "IGEN"
                if "nincs külön" in allapot
                else "NEM"
            ),
        })

    return pd.DataFrame(rekordok)


# ============================================================
# 7. EREDMÉNYEK MENTÉSE ÉS ÖSSZESÍTÉSE
# ============================================================

def main():

    print("=" * 85)
    print(
        "ERA5 — TÉRBELI HIBAÖSSZEFÜGGÉSEK ROBUSZTUSSÁGA"
    )
    print("=" * 85)

    # --------------------------------------------------------
    # 7.1. Adatok beolvasása
    # --------------------------------------------------------

    adat = adatok_betoltese()

    # --------------------------------------------------------
    # 7.2. Robusztussági elemzések
    # --------------------------------------------------------

    osszesito, reszletes = erzekenyseg(
        adat
    )

    regio = region_beluli_korrelaciok(
        adat
    )

    audit = modszertani_audit(
        adat
    )

    KIMENET.mkdir(
        parents=True,
        exist_ok=True,
    )

    # --------------------------------------------------------
    # 7.3. Kimeneti CSV-fájlok
    # --------------------------------------------------------

    fajlok = {
        "leave_one_out_summary.csv": osszesito,

        "leave_one_out_by_station.csv": reszletes,

        "region_centered_correlations.csv": regio,

        "temperature_source_methodology_audit.csv": audit,
    }

    for nev, tabla in fajlok.items():

        tabla.to_csv(
            KIMENET / nev,
            index=False,
            encoding="utf-8-sig",
            float_format="%.6f",
        )

    # ========================================================
    # 8. KONZOLOS EREDMÉNYEK
    # ========================================================

    print("\nEGYÁLLOMÁSOS ÉRZÉKENYSÉG")
    print("-" * 85)

    print(
        osszesito.round(3)
        .to_string(index=False)
    )

    print(
        "\nRÉGIÓN BELÜLI KÖZPONTOSÍTOTT "
        "KORRELÁCIÓK (FELTÁRÓ)"
    )
    print("-" * 85)

    megjelenitendo = [
        "valtozo",
        "mutato",
        "n",
        "regiok_szama",
        "regio_kozpontositott_pearson_r",
    ]

    print(
        regio[megjelenitendo]
        .round(3)
        .to_string(index=False)
    )

    ellenorizendo = (
        audit["ellenorizendo"]
        .eq("IGEN")
        .sum()
    )

    print(
        "\nKülön ellenőrzendő mértékegységű rekordok: "
        f"{ellenorizendo}/24"
    )

    print(
        "A korrelációkat csak a források módszertani "
        "egyeztetése után véglegesíthetjük."
    )

    print("\nMentett fájlok:")

    for nev in fajlok:
        print(f"  {KIMENET / nev}")


# ============================================================
# 9. PROGRAM INDÍTÁSA
# ============================================================

if __name__ == "__main__":
    main()
