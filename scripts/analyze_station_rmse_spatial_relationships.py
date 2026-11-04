
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ERA5 — HŐMÉRSÉKLETI HIBA ÉS TÉRBELI ELTÉRÉSEK KAPCSOLATA

Szakdolgozat:
A Dolomitok meteorológiai adatainak térbeli és időbeli elemzése.

A program feladata:
    1. A regionális hőmérsékleti változónevek egységesítése.
    2. A csapadékadatok kizárása a hőmérsékleti elemzésből.
    3. A napi minimum- és maximumhőmérséklet külön vizsgálata.
    4. Pearson- és Spearman-korrelációk számítása.
    5. Négy, 300 dpi felbontású tudományos ábra készítése.
    6. Az adatminőségi és módszertani korlátok dokumentálása.

Fontos:
    A hőmérsékleti változókat nem keverjük össze.
    Az állomások száma 12, nem 24.
    A hiányzó magasságadatokat nem pótoljuk nullával.
    A program nem módosítja az eredeti adatokat.
"""

import json
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd


# ============================================================
# 1. PROJEKTBEÁLLÍTÁSOK
# ============================================================

PROJEKT = Path(__file__).resolve().parent.parent

ALAP = (
    PROJEKT
    / "reports/geospatial/stations/validation_12/spatial_analysis"
)

BEMENET = (
    ALAP
    / "temperature_spatial_metric_candidates.csv"
)

KIMENET = (
    ALAP
    / "rmse_spatial_relationships"
)


# ============================================================
# 2. RÉGIÓK ÉS METEOROLÓGIAI VÁLTOZÓK
# ============================================================

# A korábbi térképeken használt regionális színek.
REGIO_SZINEK = {
    "Trentino": "#d95f02",
    "Dél-Tirol": "#1f78b4",
    "Friuli–Venezia Giulia": "#6a3d9a",
    "Ausztria (Kelet-Tirol)": "#238b45",
}

# A különböző regionális adatforrásokban szereplő
# változónevek egységesítése.
VALTOZO_NEVEK = {
    "min_temperature": "Tmin",
    "tmin": "Tmin",

    "max_temperature": "Tmax",
    "tmax": "Tmax",

    "mean_temperature": "Tmean",
    "tmean": "Tmean",

    "precipitation": "Csapadék",
}

# A vizsgált két térinformatikai mutató.
TERBELI_MUTATOK = {
    "era5_tavolsag_km": (
        "rácsponttávolság",
        "Állomás és ERA5-rácspont távolsága (km)",
    ),

    "abszolut_magassagkulonbseg_m": (
        "magasságkülönbség",
        "Abszolút magasságkülönbség (m)",
    ),
}


# ============================================================
# 3. FORRÁS-METAADATOK FELDOLGOZÁSA
# ============================================================

def forras_metaadatai(ertek):
    """
    A korábbi script által megőrzött
    JSON-formátumú metaadatok beolvasása.
    """

    if pd.isna(ertek) or not str(ertek).strip():
        return {}

    objektum = json.loads(str(ertek))

    if not isinstance(objektum, dict):
        raise ValueError(
            "A forrás-metaadatnak JSON-objektumnak kell lennie."
        )

    return objektum


def valtozo_azonositasa(meta):
    """
    A meteorológiai változó egységes azonosítása.

    Ismeretlen változó esetén nem találgatunk.
    """

    nev = str(
        meta.get("variable", "")
    ).strip().lower()

    return VALTOZO_NEVEK.get(
        nev,
        "Ismeretlen",
    )


def mertekegyseg_allapota(meta, valtozo):
    """
    A hőmérsékleti mértékegység ellenőrzése.

    Megkülönböztetjük:
        - a forrásban dokumentált Celsius-fokot,
        - a külön nem dokumentált mértékegységet.
    """

    egyseg = str(
        meta.get("unit", "")
    ).strip().lower()

    if valtozo == "Csapadék":
        return "csapadék – kizárva"

    if egyseg in {
        "degc",
        "°c",
        "c",
        "celsius",
        "degrees_celsius",
    }:
        return "forrásban °C-ként jelölve"

    if not egyseg:
        return "nincs külön megadva – ellenőrizendő"

    raise ValueError(
        f"Váratlan hőmérsékleti mértékegység: {egyseg}"
    )


# ============================================================
# 4. EGYSÉGES HŐMÉRSÉKLETI ADATKÉSZLET
# ============================================================

def adatok_elokeszitese():
    """
    A 12 állomás közös Tmin/Tmax adatkészletének
    ellenőrzött előállítása.

    A csapadék- és Tmean-rekordokat kizárjuk
    ebből a vizsgálatból.
    """

    if not BEMENET.exists():
        raise FileNotFoundError(
            f"Hiányzó bemeneti fájl: {BEMENET}"
        )

    adat = pd.read_csv(
        BEMENET,
        dtype={"station_id": "string"},
    )

    kotelezo = {
        "regio",
        "station_id",
        "mae_ertek",
        "rmse_ertek",
        "era5_tavolsag_km",
        "abszolut_magassagkulonbseg_m",
        "tovabbi_forrasmezok_json",
        "forrasfajl",
    }

    hianyzo = kotelezo - set(adat.columns)

    if hianyzo:
        raise ValueError(
            f"Hiányzó oszlopok: {sorted(hianyzo)}"
        )

    adat["station_id"] = (
        adat["station_id"]
        .astype("string")
        .str.strip()
    )

    adat["regio"] = (
        adat["regio"]
        .astype("string")
        .str.strip()
    )

    # --------------------------------------------------------
    # 4.1. Eredeti meteorológiai változók felismerése
    # --------------------------------------------------------

    metaadatok = (
        adat["tovabbi_forrasmezok_json"]
        .apply(forras_metaadatai)
    )

    adat["valtozo"] = (
        metaadatok.apply(
            valtozo_azonositasa
        )
    )

    adat["mertekegyseg_ellenorzes"] = [
        mertekegyseg_allapota(meta, valtozo)
        for meta, valtozo in zip(
            metaadatok,
            adat["valtozo"],
        )
    ]

    print("\nEREDETI METRIKASOROK VÁLTOZÓNKÉNT")
    print(
        adat["valtozo"]
        .value_counts()
        .to_string()
    )

    if (adat["valtozo"] == "Ismeretlen").any():
        raise ValueError(
            "Azonosítatlan meteorológiai változó! "
            "Ellenőrizd a forrás 'variable' mezőjét."
        )

    # --------------------------------------------------------
    # 4.2. Csak a Tmin és Tmax adatok megtartása
    # --------------------------------------------------------

    tiszta = adat.loc[
        adat["valtozo"].isin([
            "Tmin",
            "Tmax",
        ])
    ].copy()

    szam_mezok = [
        "mae_ertek",
        "rmse_ertek",
        "era5_tavolsag_km",
        "abszolut_magassagkulonbseg_m",
    ]

    for mezo in szam_mezok:
        tiszta[mezo] = pd.to_numeric(
            tiszta[mezo],
            errors="coerce",
        )

    # --------------------------------------------------------
    # 4.3. Duplikált állomás–változó párok ellenőrzése
    # --------------------------------------------------------

    if tiszta.duplicated([
        "regio",
        "station_id",
        "valtozo",
    ]).any():
        raise ValueError(
            "Egy állomáshoz és változóhoz "
            "több metrikasor tartozik!"
        )

    if len(tiszta) != 24:
        raise ValueError(
            f"24 Tmin/Tmax sort vártunk, "
            f"de {len(tiszta)} található."
        )

    allomasok_szama = (
        tiszta[
            ["regio", "station_id"]
        ]
        .drop_duplicates()
        .shape[0]
    )

    if allomasok_szama != 12:
        raise ValueError(
            "Nem pontosan 12 különböző állomás szerepel!"
        )

    if set(tiszta["regio"]) != set(REGIO_SZINEK):
        raise ValueError(
            "Nem egyezik a négy vizsgált régió!"
        )

    # --------------------------------------------------------
    # 4.4. Mindkét változó meglétének ellenőrzése
    # --------------------------------------------------------

    eloszlas = tiszta.pivot_table(
        index=["regio", "station_id"],
        columns="valtozo",
        values="rmse_ertek",
        aggfunc="count",
    )

    if not (
        (eloszlas["Tmin"] == 1)
        &
        (eloszlas["Tmax"] == 1)
    ).all():
        raise ValueError(
            "Nem minden állomásnak van pontosan "
            "egy Tmin és egy Tmax metrikasora!"
        )

    # --------------------------------------------------------
    # 4.5. Metrikaértékek ellenőrzése
    # --------------------------------------------------------

    if tiszta[
        [
            "mae_ertek",
            "rmse_ertek",
            "era5_tavolsag_km",
        ]
    ].isna().any().any():
        raise ValueError(
            "Hiányzó MAE, RMSE vagy ERA5-távolság!"
        )

    if (
        (tiszta["mae_ertek"] < 0).any()
        or
        (
            tiszta["rmse_ertek"]
            < tiszta["mae_ertek"]
        ).any()
    ):
        raise ValueError(
            "Érvénytelen MAE/RMSE érték!"
        )

    if (
        tiszta["era5_tavolsag_km"] < 0
    ).any():
        raise ValueError(
            "Negatív ERA5-rácsponttávolság!"
        )

    # --------------------------------------------------------
    # 4.6. Állomáson belüli térbeli adatok ellenőrzése
    # --------------------------------------------------------

    for _, resz in tiszta.groupby(
        ["regio", "station_id"]
    ):

        for mezo in (
            "era5_tavolsag_km",
            "abszolut_magassagkulonbseg_m",
        ):

            if resz[mezo].dropna().nunique() > 1:
                raise ValueError(
                    f"Ellentmondó térbeli adatok: {mezo}"
                )

    return adat, tiszta


# ============================================================
# 5. KORRELÁCIÓK KISZÁMÍTÁSA
# ============================================================

def korrelaciok_szamitasa(tiszta):
    """
    Pearson- és Spearman-korrelációk számítása.

    A Tmin és Tmax változókat külön értékeljük.

    A korrelációkat csak elegendő számú, érvényes
    megfigyelés és változó értékek mellett számítjuk.
    """

    eredmenyek = []

    for valtozo in ("Tmin", "Tmax"):

        resz = tiszta[
            tiszta["valtozo"] == valtozo
        ]

        for mezo, (nev, _) in TERBELI_MUTATOK.items():

            parok = resz[
                [mezo, "rmse_ertek"]
            ].dropna()

            n = len(parok)

            if (
                n >= 3
                and parok[mezo].nunique() > 1
                and parok["rmse_ertek"].nunique() > 1
            ):

                pearson = parok[mezo].corr(
                    parok["rmse_ertek"],
                    method="pearson",
                )

                spearman = parok[mezo].corr(
                    parok["rmse_ertek"],
                    method="spearman",
                )

            else:

                pearson = float("nan")
                spearman = float("nan")

            eredmenyek.append({
                "valtozo": valtozo,
                "terbeli_mutato": nev,
                "allomasok_szama": n,
                "pearson_r": pearson,
                "spearman_rho": spearman,
            })

    return pd.DataFrame(eredmenyek)


# ============================================================
# 6. TUDOMÁNYOS PONTDIAGRAMOK
# ============================================================

def pontdiagram(tiszta, korrelaciok, valtozo, mezo):
    """
    Egy meteorológiai változó és egy
    térinformatikai mutató kapcsolatának ábrázolása.

    Az állomások régiónként külön színt kapnak.

    A kis minta miatt nem illesztünk
    automatikusan regressziós egyenest.
    """

    nev, tengelyfelirat = TERBELI_MUTATOK[mezo]

    resz = tiszta[
        tiszta["valtozo"] == valtozo
    ].dropna(
        subset=[
            mezo,
            "rmse_ertek",
        ]
    )

    stat = korrelaciok[
        (korrelaciok["valtozo"] == valtozo)
        &
        (korrelaciok["terbeli_mutato"] == nev)
    ].iloc[0]

    abra, tengely = plt.subplots(
        figsize=(10, 6.5)
    )

    # --------------------------------------------------------
    # 6.1. Állomások megjelenítése régiónként
    # --------------------------------------------------------

    for regio, szin in REGIO_SZINEK.items():

        regio_adat = resz[
            resz["regio"] == regio
        ]

        if regio_adat.empty:
            continue

        tengely.scatter(
            regio_adat[mezo],
            regio_adat["rmse_ertek"],
            color=szin,
            s=75,
            alpha=0.9,
            label=regio,
            edgecolors="white",
            linewidths=0.8,
        )

        # Az állomásazonosítók megjelenítése.
        for sor in regio_adat.itertuples(
            index=False
        ):

            tengely.annotate(
                str(sor.station_id),

                (
                    getattr(sor, mezo),
                    sor.rmse_ertek,
                ),

                xytext=(6, 5),
                textcoords="offset points",
                fontsize=8,
            )

    # --------------------------------------------------------
    # 6.2. Ábra feliratai
    # --------------------------------------------------------

    tengely.set_title(
        f"ERA5 — {valtozo} RMSE és {nev}"
    )

    tengely.set_xlabel(
        tengelyfelirat
    )

    tengely.set_ylabel(
        "RMSE (feltételezett °C; ellenőrizendő)"
    )

    tengely.grid(alpha=0.2)
    tengely.set_axisbelow(True)

    tengely.legend(
        loc="best",
        fontsize=8,
    )

    # --------------------------------------------------------
    # 6.3. Korrelációs eredmények az ábrán
    # --------------------------------------------------------

    informacio = (
        f"n = {int(stat['allomasok_szama'])} állomás\n"
        f"Pearson r = {stat['pearson_r']:.3f}\n"
        f"Spearman ρ = {stat['spearman_rho']:.3f}"
    )

    tengely.text(
        0.02,
        0.98,
        informacio,
        transform=tengely.transAxes,
        va="top",
        ha="left",
        fontsize=9,
        bbox={
            "facecolor": "white",
            "edgecolor": "#dddddd",
            "alpha": 0.9,
        },
    )

    abra.tight_layout()

    # --------------------------------------------------------
    # 6.4. PNG mentése
    # --------------------------------------------------------

    cel = (
        KIMENET
        / f"era5_{valtozo.lower()}_rmse_vs_{mezo}.png"
    )

    abra.savefig(
        cel,
        dpi=300,
        bbox_inches="tight",
    )

    plt.close(abra)

    return cel


# ============================================================
# 7. FŐPROGRAM ÉS EREDMÉNYEK MENTÉSE
# ============================================================

def main():

    KIMENET.mkdir(
        parents=True,
        exist_ok=True,
    )

    print("=" * 87)
    print("ERA5 — Tmin/Tmax RMSE ÉS TÉRINFORMATIKAI ELTÉRÉSEK")
    print("=" * 87)

    # --------------------------------------------------------
    # 7.1. Hőmérsékleti adatok egységesítése
    # --------------------------------------------------------

    eredeti, tiszta = adatok_elokeszitese()

    # --------------------------------------------------------
    # 7.2. Korrelációk számítása
    # --------------------------------------------------------

    korrelaciok = korrelaciok_szamitasa(
        tiszta
    )

    # --------------------------------------------------------
    # 7.3. Egységes adatok mentése
    # --------------------------------------------------------

    tiszta_cel = (
        KIMENET
        / "temperature_tmin_tmax_spatial_24.csv"
    )

    tiszta.to_csv(
        tiszta_cel,
        index=False,
        encoding="utf-8-sig",
    )

    # --------------------------------------------------------
    # 7.4. Korrelációs eredmények mentése
    # --------------------------------------------------------

    stat_cel = (
        KIMENET
        / "temperature_spatial_correlations.csv"
    )

    korrelaciok.to_csv(
        stat_cel,
        index=False,
        encoding="utf-8-sig",
        float_format="%.6f",
    )

    # --------------------------------------------------------
    # 7.5. Négy tudományos ábra elkészítése
    # --------------------------------------------------------

    abra_fajlok = []

    for valtozo in ("Tmin", "Tmax"):

        for mezo in TERBELI_MUTATOK:

            cel = pontdiagram(
                tiszta,
                korrelaciok,
                valtozo,
                mezo,
            )

            abra_fajlok.append(cel)

    # --------------------------------------------------------
    # 7.6. Adatminőségi ellenőrzés
    # --------------------------------------------------------

    hianyzo_mertekegyseg = int(
        tiszta["mertekegyseg_ellenorzes"]
        .str.startswith("nincs külön")
        .sum()
    )

    hianyzo_magassag = int(
        tiszta[
            tiszta["valtozo"] == "Tmin"
        ]["abszolut_magassagkulonbseg_m"]
        .isna()
        .sum()
    )

    jelent = [
        "ERA5 — TÉRBELI HIBAKAPCSOLATOK: ELLENŐRZÉSI JELENTÉS",
        "=" * 75,

        f"Eredeti metrikasorok: {len(eredeti)}",

        f"Felhasznált Tmin/Tmax sorok: {len(tiszta)}",

        (
            "Kizárt Tmean sorok: "
            f"{(eredeti['valtozo'] == 'Tmean').sum()}"
        ),

        (
            "Kizárt csapadéksorok: "
            f"{(eredeti['valtozo'] == 'Csapadék').sum()}"
        ),

        (
            "Vizsgált egyedi állomások: "
            f"{tiszta[['regio', 'station_id']].drop_duplicates().shape[0]}"
        ),

        (
            "Hiányzó magasságkülönbség, állomásonként: "
            f"{hianyzo_magassag}"
        ),

        (
            "Külön nem dokumentált mértékegység, metrikasoronként: "
            f"{hianyzo_mertekegyseg}"
        ),

        "",

        "MÓDSZERTANI KORLÁTOK:",

        "- Az állomások száma kicsi (távolságnál n=12, magasságnál n=9).",

        "- A Tmin és Tmax változókat külön értékeljük.",

        "- A regionális források időszaka és számítási módszere",

        "  a végleges összehasonlítás előtt ellenőrzendő.",

        "- A regionális mértékegységek egyezése ellenőrzendő.",

        "- A korreláció nem bizonyít ok-okozati összefüggést.",

        "- A hiányzó magasságadatokat nem pótoljuk nullával.",
    ]

    jelent_cel = (
        KIMENET
        / "temperature_spatial_quality_report.txt"
    )

    jelent_cel.write_text(
        "\n".join(jelent) + "\n",
        encoding="utf-8",
    )

    # ========================================================
    # 8. EREDMÉNYEK MEGJELENÍTÉSE
    # ========================================================

    print("\nKORRELÁCIÓK — FELTÁRÓ ELEMZÉS")
    print("-" * 87)

    print(
        korrelaciok
        .round(3)
        .to_string(index=False)
    )

    print("\nADATMINŐSÉGI ELLENŐRZÉS")
    print("-" * 87)

    for sor in jelent[2:9]:
        print(sor)

    print("\nELKÉSZÜLT FÁJLOK")
    print("-" * 87)

    for fajl in (
        tiszta_cel,
        stat_cel,
        jelent_cel,
        *abra_fajlok,
    ):
        print(f"  {fajl}")

    print("\n" + "=" * 87)

    print(
        "A TÉRBELI HIBADIAGNOSZTIKA ELKÉSZÜLT."
    )

    print(
        "A régiók módszertani összehasonlíthatóságát "
        "még ellenőrizni kell."
    )

    print("=" * 87)


# ============================================================
# 9. PROGRAM INDÍTÁSA
# ============================================================

if __name__ == "__main__":
    main()
