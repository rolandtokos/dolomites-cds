
"""
Az ERA5 csapadékmennyiség-torzítása négy alpesi régióban.

Vizsgált időszak:
    2010–2025

Vizsgált küszöbök:
    0,1 / 1 / 5 / 10 / 20 mm/nap

Bemenet:
    data/processed/stations/cross_region/
    dolgozat_csapadek_kuszobvalidacio.csv

Kimenetek:
    reports/figures/cross_region/
    dolgozat_csapadek_mennyisegi_torzitas.png
    dolgozat_csapadek_mennyisegi_torzitas.pdf

Módszertan:
    A torzítás az állomáson megfigyelt küszöbértéket
    elérő napokra vonatkozik.

    Torzítás = ERA5-átlag - állomási átlag

    Negatív érték: az ERA5 alábecsüli a csapadékot.
    Pozitív érték: az ERA5 túlbecsüli a csapadékot.

    Az elemzés nem kizárólag a sikeresen felismert
    csapadékeseményeket tartalmazza.
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


# ============================================================
# 1. ÚTVONALAK
# ============================================================

GYOKER = Path(__file__).resolve().parents[1]

BEMENET = (
    GYOKER
    / "data/processed/stations/cross_region"
    / "dolgozat_csapadek_kuszobvalidacio.csv"
)

KIMENET = (
    GYOKER
    / "reports/figures/cross_region"
)


# ============================================================
# 2. RÉGIÓK ÉS KÜSZÖBÖK
# ============================================================

REGIOK = [
    "Trentino",
    "Dél-Tirol",
    "Friuli–Venezia Giulia",
    "Ausztria (Kelet-Tirol)",
]

KUSZOBOK = [
    0.1,
    1.0,
    5.0,
    10.0,
    20.0,
]


# ============================================================
# 3. ÁBRÁZOLÁSI STÍLUS
# ============================================================

# Ugyanazok a régiószínek, mint a CSI-ábrán.

SZINEK = {
    "Trentino": "#263C5C",
    "Dél-Tirol": "#C27A41",
    "Friuli–Venezia Giulia": "#098F87",
    "Ausztria (Kelet-Tirol)": "#7D66AB",
}

JELLOK = {
    "Trentino": "o",
    "Dél-Tirol": "s",
    "Friuli–Venezia Giulia": "D",
    "Ausztria (Kelet-Tirol)": "^",
}

VONALSTILUSOK = {
    "Trentino": "-",
    "Dél-Tirol": "--",
    "Friuli–Venezia Giulia": "-",
    "Ausztria (Kelet-Tirol)": "--",
}


# ============================================================
# 4. MAGYAR SZÁMFORMÁTUM
# ============================================================

def magyar_szam(
    ertek: float,
    tizedes: int = 1,
) -> str:
    """Tizedesvesszővel jeleníti meg a számokat."""

    return (
        f"{ertek:.{tizedes}f}"
        .replace(".", ",")
    )


# ============================================================
# 5. ADATOK BEOLVASÁSA
# ============================================================

def adatok_betoltese() -> pd.DataFrame:
    """
    Beolvassa és ellenőrzi a magyar dolgozati CSV-t.

    Elvárt adatmennyiség:
        4 régió × 5 küszöb = 20 rekord.
    """

    if not BEMENET.is_file():
        raise FileNotFoundError(
            f"Nem található a bemeneti CSV: {BEMENET}"
        )

    adat = pd.read_csv(
        BEMENET,
        sep=";",
        decimal=",",
        encoding="utf-8-sig",
    )

    # --------------------------------------------------------
    # Magyar oszlopnevek.
    # --------------------------------------------------------

    oszlopok = {
        "Régió": "regio",

        "Csapadékküszöb (mm/nap)": "kuszob",

        "Érvényes állomásnapok száma": "n",

        "Megfigyelt események száma": (
            "megfigyelt_esemenyek"
        ),

        "Állomási átlag a megfigyelt eseménynapokon (mm)": (
            "allomasi_atlag"
        ),

        "ERA5-átlag a megfigyelt eseménynapokon (mm)": (
            "era5_atlag"
        ),

        "Csapadékmennyiség torzítása, ERA5 − állomás (mm)": (
            "torzitas"
        ),
    }

    hianyzo = (
        set(oszlopok)
        - set(adat.columns)
    )

    if hianyzo:
        raise ValueError(
            "Hiányzó CSV-oszlopok: "
            f"{sorted(hianyzo)}"
        )

    adat = (
        adat[
            list(oszlopok)
        ]
        .rename(columns=oszlopok)
        .copy()
    )

    # --------------------------------------------------------
    # Numerikus oszlopok ellenőrzése.
    # --------------------------------------------------------

    szamoszlopok = [
        "kuszob",
        "n",
        "megfigyelt_esemenyek",
        "allomasi_atlag",
        "era5_atlag",
        "torzitas",
    ]

    for oszlop in szamoszlopok:

        adat[oszlop] = pd.to_numeric(
            adat[oszlop],
            errors="raise",
        )

    if not np.isfinite(
        adat[szamoszlopok].to_numpy(dtype=float)
    ).all():

        raise ValueError(
            "Hiányzó vagy nem véges numerikus érték."
        )

    # --------------------------------------------------------
    # Rekordszám és duplikációk.
    # --------------------------------------------------------

    if len(adat) != 20:
        raise ValueError(
            f"20 adatsort vártam, "
            f"de {len(adat)} található."
        )

    if adat.duplicated(
        ["regio", "kuszob"]
    ).any():

        raise ValueError(
            "Duplikált régió–küszöb kombináció."
        )

    if (
        set(adat["regio"]) != set(REGIOK)
        or set(adat["kuszob"]) != set(KUSZOBOK)
    ):

        raise ValueError(
            "Hiányzó vagy váratlan régió, "
            "illetve csapadékküszöb."
        )

    # --------------------------------------------------------
    # Mintaszámok és csapadékértékek.
    # --------------------------------------------------------

    if (
        (adat["n"] <= 0).any()
        or (adat["megfigyelt_esemenyek"] <= 0).any()
        or (
            adat["megfigyelt_esemenyek"]
            > adat["n"]
        ).any()
    ):

        raise ValueError(
            "Érvénytelen mintaszám vagy eseményszám."
        )

    if (
        (adat["allomasi_atlag"] < 0).any()
        or (adat["era5_atlag"] < 0).any()
    ):

        raise ValueError(
            "Negatív átlagos csapadékmennyiség."
        )

    # --------------------------------------------------------
    # Torzítás konzisztenciaellenőrzése.
    # --------------------------------------------------------

    # A CSV három tizedesre kerekített értékei miatt
    # kis numerikus eltérés elfogadható.

    ujraszamolt = (
        adat["era5_atlag"]
        - adat["allomasi_atlag"]
    )

    if not np.allclose(
        ujraszamolt,
        adat["torzitas"],
        rtol=0,
        atol=0.003,
    ):

        raise ValueError(
            "A CSV mennyiségi torzítása nem egyezik "
            "az ERA5- és állomási átlag különbségével."
        )

    # --------------------------------------------------------
    # Egységes sorrend.
    # --------------------------------------------------------

    adat["regio"] = pd.Categorical(
        adat["regio"],
        categories=REGIOK,
        ordered=True,
    )

    adat = (
        adat
        .sort_values(
            ["regio", "kuszob"]
        )
        .reset_index(drop=True)
    )

    return adat


# ============================================================
# 6. RÉGIÓ–KÜSZÖB MÁTRIX
# ============================================================

def matrix_keszitese(
    adat: pd.DataFrame,
) -> pd.DataFrame:
    """
    A mennyiségi torzításokat közös mátrixba rendezi.

    Sorok:
        csapadékküszöbök

    Oszlopok:
        régiók
    """

    matrix = adat.pivot(
        index="kuszob",
        columns="regio",
        values="torzitas",
    )

    if (
        matrix.shape != (5, 4)
        or matrix.isna().any().any()
    ):

        raise ValueError(
            "Hiányos régió–küszöb mátrix."
        )

    return matrix.loc[
        KUSZOBOK,
        REGIOK,
    ]


# ============================================================
# 7. CSAPADÉKTORZÍTÁSI ÁBRA
# ============================================================

def abra_keszitese(
    matrix: pd.DataFrame,
) -> tuple[Path, Path]:
    """
    Magyar nyelvű csapadékmennyiség-torzítási ábra.

    Vízszintes tengely:
        megfigyelt napi csapadékküszöb

    Függőleges tengely:
        ERA5 - állomás mennyiségi torzítás

    Kimenetek:
        300 dpi PNG és vektoros PDF.
    """

    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 11,
        "axes.unicode_minus": False,
        "pdf.fonttype": 42,
    })

    fig, ax = plt.subplots(
        figsize=(12.5, 7),
    )

    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    # --------------------------------------------------------
    # Kategóriatengely.
    # --------------------------------------------------------

    x = np.arange(
        len(KUSZOBOK)
    )

    # --------------------------------------------------------
    # Régiónkénti vonalak.
    # --------------------------------------------------------

    for regio in REGIOK:

        ertekek = matrix[
            regio
        ].to_numpy()

        ax.plot(
            x,
            ertekek,
            marker=JELLOK[regio],
            markersize=8,
            linewidth=2.8,
            linestyle=VONALSTILUSOK[regio],
            color=SZINEK[regio],
            label=regio,
            zorder=3,
        )

    # --------------------------------------------------------
    # Nulla vonal.
    # --------------------------------------------------------

    # A nulla választja el az alábecslést
    # a túlbecsléstől.

    ax.axhline(
        y=0,
        color="#54677A",
        linewidth=1.5,
        linestyle="--",
        zorder=2,
    )

    # --------------------------------------------------------
    # A 20 mm-es végpontok feliratai.
    # --------------------------------------------------------

    for regio in REGIOK:

        vegso_ertek = float(
            matrix.loc[
                20.0,
                regio,
            ]
        )

        ax.text(
            4.13,
            vegso_ertek,
            (
                f"{magyar_szam(vegso_ertek)} mm"
            ),
            ha="left",
            va="center",
            fontsize=10,
            fontweight="bold",
            color=SZINEK[regio],
        )

    # --------------------------------------------------------
    # Tengelyek.
    # --------------------------------------------------------

    ax.set_xlim(
        -0.2,
        4.8,
    )

    ax.set_ylim(
        -31,
        5,
    )

    ax.set_xticks(
        x,
        ["0,1", "1", "5", "10", "20"],
    )

    y_beosztas = np.arange(
        -30,
        6,
        5,
    )

    ax.set_yticks(
        y_beosztas
    )

    ax.set_yticklabels(
        [
            magyar_szam(ertek, 0)
            for ertek in y_beosztas
        ]
    )

    ax.set_xlabel(
        "Napi csapadékküszöb (mm/nap)",
        labelpad=15,
    )

    ax.set_ylabel(
        "Átlagos csapadékmennyiség-torzítás (mm)",
        labelpad=13,
    )

    # --------------------------------------------------------
    # Segédrács.
    # --------------------------------------------------------

    ax.grid(
        axis="y",
        color="#DFE6EB",
        linewidth=0.9,
    )

    ax.set_axisbelow(True)

    for gerinc in ax.spines.values():
        gerinc.set_visible(False)

    ax.tick_params(
        length=0,
        pad=8,
        colors="#26384A",
    )

    # --------------------------------------------------------
    # Cím és alcím.
    # --------------------------------------------------------

    fig.suptitle(
        (
            "Az ERA5 csapadékmennyiség-torzítása "
            "a megfigyelt eseménynapokon"
        ),
        x=0.07,
        y=0.965,
        ha="left",
        fontsize=16,
        fontweight="bold",
        color="#26384A",
    )

    fig.text(
        0.07,
        0.907,
        (
            "Napi csapadékküszöbök szerint "
            "| 2010–2025"
        ),
        fontsize=11,
        color="#62758B",
    )

    # --------------------------------------------------------
    # Jelmagyarázat.
    # --------------------------------------------------------

    ax.legend(
        loc="upper center",
        bbox_to_anchor=(0.5, 1.22),
        ncol=4,
        frameon=False,
        fontsize=10,
        columnspacing=1.8,
        handlelength=2.7,
    )

    # --------------------------------------------------------
    # Módszertani megjegyzés.
    # --------------------------------------------------------

    fig.text(
        0.07,
        0.115,
        (
            "A torzítás az állomáson megfigyelt "
            "küszöbértéket elérő napokra vonatkozik "
            "(ERA5 − állomás).\n"
            "Negatív érték: alábecslés; pozitív érték: "
            "túlbecslés. A napi mérési időablakok "
            "régiónként eltérhetnek."
        ),
        fontsize=9.3,
        color="#536274",
        linespacing=1.5,
    )

    fig.text(
        0.07,
        0.040,
        (
            "Forrás: saját számítás a 2010–2025 "
            "közötti ERA5–állomás validációk alapján."
        ),
        fontsize=9,
        color="#738395",
    )

    fig.subplots_adjust(
        left=0.13,
        right=0.94,
        top=0.73,
        bottom=0.28,
    )

    # ========================================================
    # 8. ÁBRA MENTÉSE
    # ========================================================

    KIMENET.mkdir(
        parents=True,
        exist_ok=True,
    )

    png = (
        KIMENET
        / "dolgozat_csapadek_mennyisegi_torzitas.png"
    )

    pdf = (
        KIMENET
        / "dolgozat_csapadek_mennyisegi_torzitas.pdf"
    )

    fig.savefig(
        png,
        dpi=300,
        facecolor="white",
    )

    fig.savefig(
        pdf,
        facecolor="white",
    )

    plt.close(fig)

    return png, pdf


# ============================================================
# 9. FŐPROGRAM
# ============================================================

def main() -> None:
    """Elkészíti a harmadik szakdolgozati ábrát."""

    print("=" * 90)
    print("ERA5 — CSAPADÉKMENNYISÉG-TORZÍTÁS")
    print("=" * 90)

    print()
    print("Magyar dolgozati CSV betöltése...")

    adat = adatok_betoltese()

    matrix = matrix_keszitese(
        adat
    )

    print()
    print("Ellenőrzött mennyiségi torzítások (mm):")

    print(
        matrix.round(3).to_string()
    )

    print()
    print("Ábra készítése...")

    png, pdf = abra_keszitese(
        matrix
    )

    print()
    print(f"PNG: {png}")
    print(f"PDF: {pdf}")

    print()
    print("Csapadékmennyiség-torzítási ábra elkészült ✅")


if __name__ == "__main__":
    main()
