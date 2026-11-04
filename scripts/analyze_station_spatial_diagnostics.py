
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ERA5 — REFERENCIAÁLLOMÁSOK TÉRBELI DIAGNOSZTIKÁJA

Szakdolgozat:
A Dolomitok meteorológiai adatainak térbeli és időbeli elemzése.

A program feladatai:
    1. A 12 állomás térinformatikai adatainak ellenőrzése.
    2. A rácsponttávolságok regionális összehasonlítása.
    3. Az állomások magasságkülönbségeinek bemutatása.
    4. Nagy felbontású tudományos ábrák készítése.
    5. A hiányzó térinformatikai adatok dokumentálása.
    6. A hőmérsékleti RMSE/MAE fájlok felkutatása.

A program kizárólag a meglévő adatokat dolgozza fel.
Az eredeti állományokat nem módosítja.
"""

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

from matplotlib.patches import Patch


# ============================================================
# 1. PROJEKTBEÁLLÍTÁSOK
# ============================================================

PROJEKT = Path(__file__).resolve().parent.parent

ALAP = (
    PROJEKT
    / "reports/geospatial/stations/validation_12"
)

BEMENET = (
    ALAP
    / "station_era5_spatial_metadata_12.csv"
)

KIMENET = (
    ALAP
    / "spatial_analysis"
)


# A négy régió egységes megjelenítési színei.
SZINEK = {
    "Trentino": "#d95f02",
    "Dél-Tirol": "#1f78b4",
    "Friuli–Venezia Giulia": "#6a3d9a",
    "Ausztria (Kelet-Tirol)": "#238b45",
}


# ============================================================
# 2. HŐMÉRSÉKLETI VALIDÁCIÓS FORRÁSOK
# ============================================================

METRIKA_KONYVTARAK = {

    "Trentino": [
        "data/processed/analytics/stations/"
        "meteotrentino/validation",
    ],

    "Dél-Tirol": [
        "reports/validation/south_tyrol",
    ],

    "Friuli–Venezia Giulia": [
        "data/processed/stations/fvg/validation",
        "reports/validation/fvg",
    ],

    "Ausztria (Kelet-Tirol)": [
        "data/processed/stations/austria/validation",
        "reports/validation/austria",
    ],
}


# ============================================================
# 3. TÉRINFORMATIKAI METAADATOK BETÖLTÉSE
# ============================================================

def metaadatok_betoltese():
    """
    Beolvassa a 12 referenciaállomás metaadatait.

    Ellenőrzi:
        - a kötelező oszlopokat,
        - az állomások számát,
        - az ismétlődő azonosítókat,
        - a rácsponttávolságok érvényességét,
        - a közölt és újraszámított távolságokat.
    """

    if not BEMENET.exists():

        raise FileNotFoundError(
            f"Hiányzó állomási metaadatfájl: {BEMENET}"
        )

    adat = pd.read_csv(
        BEMENET,
        dtype={"station_id": "string"},
    )

    kotelezo = {
        "regio",
        "station_id",
        "latitude",
        "longitude",
        "reported_distance_km",
        "computed_distance_km",
        "absolute_elevation_difference_m",
        "era5_latitude",
        "era5_longitude",
    }

    hianyzok = kotelezo - set(adat.columns)

    if hianyzok:

        raise ValueError(
            f"Hiányzó oszlopok: {sorted(hianyzok)}"
        )

    if (
        len(adat) != 12
        or adat["regio"].nunique() != 4
    ):

        raise ValueError(
            "A bemenetnek 12 állomást és "
            "4 régiót kell tartalmaznia."
        )

    if adat.duplicated(
        ["regio", "station_id"]
    ).any():

        raise ValueError(
            "Duplikált állomásazonosítók találhatók."
        )

    if not set(adat["regio"]).issubset(SZINEK):

        raise ValueError(
            "Ismeretlen régió található az adatokban."
        )

    # --------------------------------------------------------
    # 3.1. Numerikus mezők egységesítése
    # --------------------------------------------------------

    szam_oszlopok = [
        "reported_distance_km",
        "computed_distance_km",
        "absolute_elevation_difference_m",
        "era5_latitude",
        "era5_longitude",
    ]

    for oszlop in szam_oszlopok:

        adat[oszlop] = pd.to_numeric(
            adat[oszlop],
            errors="coerce",
        )

    # A forrásból származó távolságot használjuk.
    # Mind a 12 állomás esetében rendelkezésre áll.
    adat["distance_km"] = (
        adat["reported_distance_km"]
    )

    if (
        adat["distance_km"].isna().any()
        or (adat["distance_km"] < 0).any()
    ):

        raise ValueError(
            "Hiányzó vagy negatív ERA5-távolság."
        )

    if (
        adat["absolute_elevation_difference_m"]
        .dropna()
        .lt(0)
        .any()
    ):

        raise ValueError(
            "Negatív abszolút magasságkülönbség."
        )

    # --------------------------------------------------------
    # 3.2. Távolságok konzisztencia-ellenőrzése
    # --------------------------------------------------------

    mindketto = adat[
        [
            "reported_distance_km",
            "computed_distance_km",
        ]
    ].notna().all(axis=1)

    elteresek = (
        adat.loc[
            mindketto,
            "reported_distance_km",
        ]
        -
        adat.loc[
            mindketto,
            "computed_distance_km",
        ]
    ).abs()

    if (elteresek > 0.5).any():

        raise ValueError(
            "A közölt és újraszámított távolság "
            "eltérése meghaladja a 0,5 km-t."
        )

    # --------------------------------------------------------
    # 3.3. Adatteljeség ellenőrzése
    # --------------------------------------------------------

    adat["van_era5_koordinata"] = (
        adat[
            [
                "era5_latitude",
                "era5_longitude",
            ]
        ]
        .notna()
        .all(axis=1)
    )

    adat["van_magassagkulonbseg"] = (
        adat["absolute_elevation_difference_m"]
        .notna()
    )

    return adat


# ============================================================
# 4. REGIONÁLIS STATISZTIKAI ÖSSZESÍTÉS
# ============================================================

def regionalis_osszesites(adat):
    """
    Régiónként kiszámítja:
        - állomások számát,
        - átlagos ERA5-távolságot,
        - legkisebb és legnagyobb távolságot,
        - átlagos abszolút magasságkülönbséget,
        - rendelkezésre álló magasságadatok számát.
    """

    return (
        adat.groupby(
            "regio",
            sort=False,
        )
        .agg(
            allomasok=(
                "station_id",
                "count",
            ),

            tavolsag_atlag_km=(
                "distance_km",
                "mean",
            ),

            tavolsag_min_km=(
                "distance_km",
                "min",
            ),

            tavolsag_max_km=(
                "distance_km",
                "max",
            ),

            magassag_adatok=(
                "absolute_elevation_difference_m",
                "count",
            ),

            magassag_elteres_atlag_m=(
                "absolute_elevation_difference_m",
                "mean",
            ),

            magassag_elteres_max_m=(
                "absolute_elevation_difference_m",
                "max",
            ),

            era5_koordinatak=(
                "van_era5_koordinata",
                "sum",
            ),
        )
        .reset_index()
    )


# ============================================================
# 5. ÁBRA — ÁLLOMÁSOK ÉS ERA5-RÁCSPONTOK TÁVOLSÁGA
# ============================================================

def tavolsag_abra(adat):
    """
    Vízszintes oszlopdiagram készítése.

    Az ábra mind a 12 referenciaállomást
    tartalmazza, régiónként eltérő színezéssel.
    """

    rendezett = adat.sort_values(
        "distance_km",
        ascending=True,
    )

    feliratok = [
        f"{s.station_id} · {s.regio}"
        for s in rendezett.itertuples()
    ]

    szinek = [
        SZINEK[regio]
        for regio in rendezett["regio"]
    ]

    abra, tengely = plt.subplots(
        figsize=(12, 7.5)
    )

    oszlopok = tengely.barh(
        feliratok,
        rendezett["distance_km"],
        color=szinek,
        height=0.68,
    )

    # A pontos távolságok feltüntetése.
    for oszlop, ertek in zip(
        oszlopok,
        rendezett["distance_km"],
    ):

        tengely.text(
            oszlop.get_width() + 0.2,
            oszlop.get_y()
            + oszlop.get_height() / 2,

            f"{ertek:.2f} km",

            ha="left",
            va="center",
            fontsize=9,
        )

    tengely.set_xlim(
        0,
        float(
            rendezett["distance_km"].max()
        ) * 1.28,
    )

    tengely.set_xlabel(
        "Állomás és ERA5-rácspont távolsága (km)"
    )

    tengely.set_title(
        "ERA5 — meteorológiai állomások "
        "földrajzi távolsága a rácsponttól"
    )

    tengely.grid(
        axis="x",
        alpha=0.2,
    )

    tengely.set_axisbelow(True)

    # Régiók jelmagyarázata.
    jelmagyarazat = [
        Patch(
            facecolor=szin,
            label=regio,
        )
        for regio, szin in SZINEK.items()
    ]

    tengely.legend(
        handles=jelmagyarazat,
        loc="lower right",
        fontsize=8,
    )

    abra.tight_layout()

    cel = (
        KIMENET
        / "era5_station_grid_distance_12.png"
    )

    abra.savefig(
        cel,
        dpi=300,
        bbox_inches="tight",
    )

    plt.close(abra)

    return cel


# ============================================================
# 6. ÁBRA — ÁLLOMÁSOK MAGASSÁGKÜLÖNBSÉGE
# ============================================================

def magassag_abra(adat):
    """
    A ténylegesen ismert magasságkülönbségeket
    ábrázolja.

    A hiányzó értékeket nem helyettesítjük nullával.
    """

    elerheto = adat.dropna(
        subset=[
            "absolute_elevation_difference_m"
        ]
    )

    if elerheto.empty:

        print(
            "Nincs magasságkülönbség-adat. "
            "Az ábra nem készül el."
        )

        return None

    rendezett = elerheto.sort_values(
        "absolute_elevation_difference_m"
    )

    feliratok = [
        f"{s.station_id} · {s.regio}"
        for s in rendezett.itertuples()
    ]

    szinek = [
        SZINEK[regio]
        for regio in rendezett["regio"]
    ]

    abra, tengely = plt.subplots(
        figsize=(12, 6.5)
    )

    oszlopok = tengely.barh(
        feliratok,
        rendezett[
            "absolute_elevation_difference_m"
        ],
        color=szinek,
        height=0.68,
    )

    maximum = max(
        1.0,
        float(
            rendezett[
                "absolute_elevation_difference_m"
            ].max()
        ),
    )

    # Az értékek feltüntetése méterben.
    for oszlop, ertek in zip(
        oszlopok,
        rendezett[
            "absolute_elevation_difference_m"
        ],
    ):

        tengely.text(
            oszlop.get_width()
            + maximum * 0.01,

            oszlop.get_y()
            + oszlop.get_height() / 2,

            f"{ertek:.0f} m",

            ha="left",
            va="center",
            fontsize=9,
        )

    tengely.set_xlim(
        0,
        maximum * 1.28,
    )

    tengely.set_xlabel(
        "Abszolút magasságkülönbség (m)"
    )

    tengely.set_title(
        "ERA5 — magassági reprezentativitás "
        f"({len(elerheto)}/12 állomás)"
    )

    tengely.grid(
        axis="x",
        alpha=0.2,
    )

    tengely.set_axisbelow(True)

    abra.tight_layout()

    cel = (
        KIMENET
        / "era5_station_elevation_difference_available.png"
    )

    abra.savefig(
        cel,
        dpi=300,
        bbox_inches="tight",
    )

    plt.close(abra)

    return cel


# ============================================================
# 7. HŐMÉRSÉKLETI VALIDÁCIÓS METRIKÁK KERESÉSE
# ============================================================

def metrika_forrasok_felderitese(adat):
    """
    Megkeresi a lehetséges hőmérsékleti
    validációs eredménytáblákat.

    Azonosítja:
        - az állomásazonosító oszlopát,
        - az RMSE/MAE mezőket,
        - a korrelációs és bias mezőket,
        - a mintában szereplő állomásokat.

    A metrikákat még nem kapcsoljuk össze.
    Előbb ellenőrizni kell az időszakokat,
    a meteorológiai változókat és mértékegységeket.
    """

    rekordok = []
    latott = set()

    for regio, konyvtarak in (
        METRIKA_KONYVTARAK.items()
    ):

        allomas_idk = set(
            adat.loc[
                adat["regio"] == regio,
                "station_id",
            ].astype(str)
        )

        for relativ in konyvtarak:

            gyoker = PROJEKT / relativ

            if not gyoker.exists():
                continue

            for fajl in sorted(
                gyoker.rglob("*.csv")
            ):

                if fajl.resolve() in latott:
                    continue

                latott.add(
                    fajl.resolve()
                )

                nev = fajl.name.lower()

                # Elsősorban összesítőket
                # és metrikafájlokat keresünk.
                if not any(
                    szo in nev
                    for szo in (
                        "summary",
                        "metric",
                        "validation",
                    )
                ):
                    continue

                # A részletes napi párokat és
                # egyéb diagnosztikai fájlokat
                # most kihagyjuk.
                if any(
                    szo in nev
                    for szo in (
                        "daily_pairs",
                        "elevation",
                        "date_alignment",
                        "coverage",
                        "threshold",
                        "skill",
                        "quality",
                        "sensor",
                        "wet_day",
                    )
                ):
                    continue

                try:

                    fejl = pd.read_csv(
                        fajl,
                        nrows=0,
                        encoding="utf-8-sig",
                    )

                    oszlopok = list(
                        fejl.columns
                    )

                except (
                    OSError,
                    UnicodeError,
                    ValueError,
                    pd.errors.ParserError,
                ):
                    continue

                # Statisztikai hibametrikák
                # lehetséges oszlopainak felismerése.
                metrikak = [
                    str(c)
                    for c in oszlopok
                    if any(
                        szo in str(c).lower()
                        for szo in (
                            "mae",
                            "rmse",
                            "bias",
                            "corr",
                            "pearson",
                        )
                    )
                ]

                if not metrikak:
                    continue

                # Azonosító oszlop megkeresése.
                id_mezo = next(
                    (
                        c for c in oszlopok
                        if str(c).lower() in (
                            "station_id",
                            "station_code",
                            "station_name",
                            "station",
                        )
                    ),
                    None,
                )

                egyezes = "nem ellenőrizhető"

                if id_mezo is not None:

                    try:

                        # Legfeljebb az első 2000 sort
                        # olvassuk a forrásellenőrzéshez.
                        minta = pd.read_csv(
                            fajl,
                            usecols=[id_mezo],
                            dtype="string",
                            nrows=2000,
                            encoding="utf-8-sig",
                        )

                        jelenlevok = set(
                            minta[id_mezo]
                            .dropna()
                            .str.strip()
                            .str.replace(
                                r"\.0$",
                                "",
                                regex=True,
                            )
                        )

                        kozos = sorted(
                            allomas_idk & jelenlevok
                        )

                        egyezes = (
                            ", ".join(kozos)
                            if kozos
                            else "nincs a mintában"
                        )

                    except (
                        OSError,
                        UnicodeError,
                        ValueError,
                        pd.errors.ParserError,
                    ):

                        egyezes = "nem olvasható"

                rekordok.append({

                    "regio": regio,

                    "forras": (
                        fajl.relative_to(PROJEKT)
                        .as_posix()
                    ),

                    "azonosito_mezo": (
                        id_mezo
                        if id_mezo is not None
                        else ""
                    ),

                    "talalt_allomasok_elso_2000_sorban": (
                        egyezes
                    ),

                    "hibametrika_oszlopok": (
                        " | ".join(metrikak)
                    ),

                    "osszes_oszlop": (
                        " | ".join(
                            map(str, oszlopok)
                        )
                    ),
                })

    return pd.DataFrame(
        rekordok,
        columns=[
            "regio",
            "forras",
            "azonosito_mezo",
            "talalt_allomasok_elso_2000_sorban",
            "hibametrika_oszlopok",
            "osszes_oszlop",
        ],
    )


# ============================================================
# 8. FŐPROGRAM
# ============================================================

def main():

    KIMENET.mkdir(
        parents=True,
        exist_ok=True,
    )

    print("=" * 88)
    print(
        "ERA5 — 12 ÁLLOMÁS TÉRBELI DIAGNOSZTIKÁJA"
    )
    print("=" * 88)

    # --------------------------------------------------------
    # 8.1. Állomási metaadatok
    # --------------------------------------------------------

    adat = metaadatok_betoltese()

    # --------------------------------------------------------
    # 8.2. Regionális összesítés
    # --------------------------------------------------------

    osszesites = regionalis_osszesites(
        adat
    )

    osszesites.to_csv(
        KIMENET
        / "era5_spatial_summary_by_region.csv",

        index=False,
        encoding="utf-8-sig",
        float_format="%.3f",
    )

    # --------------------------------------------------------
    # 8.3. Hiányzó térinformatikai adatok
    # --------------------------------------------------------

    hianyzo = adat.loc[
        ~adat["van_era5_koordinata"]
        |
        ~adat["van_magassagkulonbseg"],

        [
            "regio",
            "station_id",
            "van_era5_koordinata",
            "van_magassagkulonbseg",
        ],
    ]

    hianyzo.to_csv(
        KIMENET
        / "era5_spatial_missing_fields.csv",

        index=False,
        encoding="utf-8-sig",
    )

    # --------------------------------------------------------
    # 8.4. Tudományos ábrák elkészítése
    # --------------------------------------------------------

    tavolsag_fajl = tavolsag_abra(
        adat
    )

    magassag_fajl = magassag_abra(
        adat
    )

    # --------------------------------------------------------
    # 8.5. RMSE/MAE-források felderítése
    # --------------------------------------------------------

    metrikak = metrika_forrasok_felderitese(
        adat
    )

    metrikak.to_csv(
        KIMENET
        / "temperature_metric_sources_audit.csv",

        index=False,
        encoding="utf-8-sig",
    )

    # ========================================================
    # 9. EREDMÉNYEK MEGJELENÍTÉSE
    # ========================================================

    print("\nREGIONÁLIS ÖSSZESÍTÉS")
    print("-" * 88)

    print(
        osszesites.round(2)
        .to_string(index=False)
    )

    print("\nADATTELJESSÉG")
    print("-" * 88)

    print(
        "ERA5-távolsággal: "
        f"{adat['distance_km'].notna().sum()}/12"
    )

    print(
        "Magasságkülönbséggel: "
        f"{adat['van_magassagkulonbseg'].sum()}/12"
    )

    print(
        "ERA5-koordinátával: "
        f"{adat['van_era5_koordinata'].sum()}/12"
    )

    print("\nHŐMÉRSÉKLETI HIBAMETRIKA-FORRÁSOK")
    print("-" * 88)

    if metrikak.empty:

        print(
            "Nem találtunk megfelelő összesítőt "
            "a megvizsgált könyvtárakban."
        )

    else:

        for sor in metrikak.itertuples(
            index=False
        ):

            print(
                f"\n[{sor.regio}] {sor.forras}"
            )

            print(
                "Állomások: "
                f"{sor.talalt_allomasok_elso_2000_sorban}"
            )

            print(
                "Metrikák: "
                f"{sor.hibametrika_oszlopok}"
            )

    # --------------------------------------------------------
    # 9.1. Elkészült kimenetek
    # --------------------------------------------------------

    print("\nELKÉSZÜLT ÁLLOMÁNYOK")
    print("-" * 88)

    celok = [
        KIMENET
        / "era5_spatial_summary_by_region.csv",

        KIMENET
        / "era5_spatial_missing_fields.csv",

        tavolsag_fajl,

        magassag_fajl,

        KIMENET
        / "temperature_metric_sources_audit.csv",
    ]

    for cel in celok:

        if cel is not None:
            print(f"  {cel}")

    print("\n" + "=" * 88)

    print(
        "A TÉRBELI DIAGNOSZTIKA ELKÉSZÜLT."
    )

    print(
        "Következő lépés: a megfelelő "
        "RMSE/MAE metrikák összekapcsolása."
    )

    print("=" * 88)


# ============================================================
# 10. PROGRAM INDÍTÁSA
# ============================================================

if __name__ == "__main__":
    main()
