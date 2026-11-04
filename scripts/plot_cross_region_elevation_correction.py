
"""
Magasságkorrekció hatásának bemutatása a négy alpesi régióban.

Bemenet:
    data/processed/stations/cross_region/
    dolgozat_homerseklet_magassagkorrekcio.csv

Kimenet:
    reports/figures/cross_region/
    dolgozat_magassagkorrekcio_rmse.png
    dolgozat_magassagkorrekcio_rmse.pdf

FONTOS:
Dél-Tirolban Tmin+Tmax együttes RMSE,
a többi régióban Tmean RMSE szerepel.

A régiók közötti abszolút RMSE-értékek ezért nem
teljesen azonos változóra vonatkoznak.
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
    / "dolgozat_homerseklet_magassagkorrekcio.csv"
)

KIMENET = (
    GYOKER
    / "reports/figures/cross_region"
)


# ============================================================
# 2. RÉGIÓSORREND
# ============================================================

REGIOK = [
    "Trentino",
    "Dél-Tirol",
    "Friuli–Venezia Giulia",
    "Ausztria (Kelet-Tirol)",
]


# ============================================================
# 3. MAGYAR CSV-OSZLOPOK
# ============================================================

OSZLOPOK = {
    "regio": "Régió",

    "optimalizalas": "Optimalizálás alapja",

    "nyers": (
        "Nyers négyzetes középhiba "
        "négyzetgyöke (RMSE) (°C)"
    ),

    "korrigalt": (
        "Korrigált négyzetes középhiba "
        "négyzetgyöke (RMSE) (°C)"
    ),

    "javulas": "RMSE csökkenése (%)",

    "param": (
        "Legjobb közös magasságkorrekciós "
        "paraméter (°C/km)"
    ),
}


# ============================================================
# 4. MAGYAR SZÁMFORMÁTUM
# ============================================================

def magyar_szam(
    ertek: float,
    tizedes: int = 2,
) -> str:
    """Szám megjelenítése magyar tizedesvesszővel."""

    return (
        f"{ertek:.{tizedes}f}"
        .replace(".", ",")
    )


# ============================================================
# 5. ADATOK BETÖLTÉSE ÉS ELLENŐRZÉSE
# ============================================================

def beolvasas() -> pd.DataFrame:
    """A dolgozati CSV beolvasása és ellenőrzése."""

    if not BEMENET.is_file():
        raise FileNotFoundError(
            f"Nem található a bemeneti fájl: {BEMENET}"
        )

    tabla = pd.read_csv(
        BEMENET,
        sep=";",
        decimal=",",
        encoding="utf-8-sig",
    )

    hianyzo = (
        set(OSZLOPOK.values())
        - set(tabla.columns)
    )

    if hianyzo:
        raise ValueError(
            f"Hiányzó CSV-oszlopok: {sorted(hianyzo)}"
        )

    tabla = tabla.rename(
        columns={
            ertek: kulcs
            for kulcs, ertek in OSZLOPOK.items()
        }
    )

    if (
        len(tabla) != 4
        or set(tabla["regio"]) != set(REGIOK)
    ):
        raise ValueError(
            "Pontosan a négy kijelölt régió "
            "egy-egy sora szükséges."
        )

    if tabla["regio"].duplicated().any():
        raise ValueError(
            "Egy régió többször szerepel."
        )

    for oszlop in (
        "nyers",
        "korrigalt",
        "javulas",
        "param",
    ):
        tabla[oszlop] = pd.to_numeric(
            tabla[oszlop],
            errors="raise",
        )

        if not np.isfinite(
            tabla[oszlop]
        ).all():
            raise ValueError(
                f"Nem véges érték: {oszlop}"
            )

    if (
        tabla[["nyers", "korrigalt"]] <= 0
    ).any().any():
        raise ValueError(
            "Az RMSE-értékeknek pozitívnak kell lenniük."
        )

    # A CSV három tizedesre kerekített értékeinek
    # konzisztenciaellenőrzése.

    ujraszamolt = (
        100
        * (
            tabla["nyers"]
            - tabla["korrigalt"]
        )
        / tabla["nyers"]
    )

    if (
        np.abs(
            ujraszamolt - tabla["javulas"]
        ) > 0.06
    ).any():
        raise ValueError(
            "Az RMSE-csökkenés nem egyezik "
            "a nyers és korrigált értékekkel."
        )

    # Dél-Tirol módszertani ellenőrzése.

    del_tirol_alap = tabla.loc[
        tabla["regio"] == "Dél-Tirol",
        "optimalizalas",
    ].iloc[0]

    if not (
        "Tmin" in del_tirol_alap
        and "Tmax" in del_tirol_alap
    ):
        raise ValueError(
            "Dél-Tirolnál Tmin+Tmax "
            "optimalizálási alapot várunk."
        )

    return (
        tabla
        .set_index("regio")
        .loc[REGIOK]
        .reset_index()
    )


# ============================================================
# 6. ÁBRA ELKÉSZÍTÉSE
# ============================================================

def abra_keszitese(
    tabla: pd.DataFrame,
) -> tuple[Path, Path]:
    """
    Nyers és korrigált RMSE-értékeket összehasonlító
    magyar feliratú pont–vonal diagram.

    Kimenet:
        - 300 dpi PNG
        - vektoros PDF
    """

    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 11,
        "axes.unicode_minus": False,
        "pdf.fonttype": 42,
    })

    # Egységes, nyomtatásban is jól olvasható színek.

    nyers_szin = "#283B56"
    korrigalt_szin = "#0C8F85"
    vonal_szin = "#B9C6D2"
    betu_szin = "#26384A"

    fig, ax = plt.subplots(
        figsize=(12, 6.7)
    )

    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    # Fentről lefelé a kijelölt régiósorrend.

    y = np.arange(len(tabla))[::-1]

    # --------------------------------------------------------
    # Nyers és korrigált értékeket összekötő vonalak.
    # --------------------------------------------------------

    for i, sor in tabla.iterrows():
        ax.plot(
            [
                sor["korrigalt"],
                sor["nyers"],
            ],
            [
                y[i],
                y[i],
            ],
            color=vonal_szin,
            linewidth=3,
            zorder=1,
        )

    # --------------------------------------------------------
    # Nyers RMSE: négyzet alakú jelölő.
    # --------------------------------------------------------

    ax.scatter(
        tabla["nyers"],
        y,
        color=nyers_szin,
        marker="s",
        s=125,
        zorder=3,
        label="Korrekció nélkül",
    )

    # --------------------------------------------------------
    # Korrigált RMSE: kör alakú jelölő.
    # --------------------------------------------------------

    ax.scatter(
        tabla["korrigalt"],
        y,
        color=korrigalt_szin,
        marker="o",
        s=135,
        zorder=4,
        label="Magasságkorrekcióval",
    )

    # --------------------------------------------------------
    # Jobb oldali javulási százalékok.
    # --------------------------------------------------------

    jobb_oldal = (
        float(tabla["nyers"].max())
        + 0.75
    )

    ax.text(
        jobb_oldal,
        y[0] + 0.55,
        "RMSE-csökkenés",
        fontsize=10,
        fontweight="bold",
        color=betu_szin,
    )

    # --------------------------------------------------------
    # Pontértékek és százalékos javulások.
    # --------------------------------------------------------

    for i, sor in tabla.iterrows():

        # Nyers RMSE a négyzet fölött.

        ax.annotate(
            magyar_szam(sor["nyers"]),
            (
                sor["nyers"],
                y[i],
            ),
            xytext=(0, 12),
            textcoords="offset points",
            ha="center",
            color=nyers_szin,
            fontsize=10,
            fontweight="bold",
        )

        # Korrigált RMSE a kör alatt.

        ax.annotate(
            magyar_szam(sor["korrigalt"]),
            (
                sor["korrigalt"],
                y[i],
            ),
            xytext=(0, -20),
            textcoords="offset points",
            ha="center",
            color=korrigalt_szin,
            fontsize=10,
            fontweight="bold",
        )

        # RMSE-csökkenés a jobb oldalon.

        ax.text(
            jobb_oldal,
            y[i],
            (
                f"{magyar_szam(sor['javulas'], 1)}%"
            ),
            va="center",
            color=korrigalt_szin,
            fontsize=13,
            fontweight="bold",
        )

    # --------------------------------------------------------
    # Régiófeliratok.
    # --------------------------------------------------------

    regiok_megjelenites = [
        "Trentino",
        "Dél-Tirol*",
        "Friuli–Venezia Giulia",
        "Ausztria (Kelet-Tirol)",
    ]

    ax.set_yticks(
        y,
        labels=regiok_megjelenites,
    )

    ax.tick_params(
        axis="y",
        length=0,
        pad=10,
        labelcolor=betu_szin,
    )

    ax.tick_params(
        axis="x",
        length=0,
        labelcolor=betu_szin,
    )

    ax.set_xlim(
        0,
        jobb_oldal + 1.25,
    )

    ax.set_ylim(
        -0.6,
        3.75,
    )

    ax.set_xticks(
        np.arange(0, 7, 1)
    )

    # --------------------------------------------------------
    # Finom rácsvonalak.
    # --------------------------------------------------------

    ax.grid(
        axis="x",
        color="#E3E8ED",
        linewidth=0.8,
    )

    ax.set_axisbelow(True)

    ax.set_xlabel(
        "Négyzetes középhiba négyzetgyöke (RMSE, °C)",
        labelpad=12,
    )

    for szel in ax.spines.values():
        szel.set_visible(False)

    # --------------------------------------------------------
    # Jelmagyarázat.
    # --------------------------------------------------------

    ax.legend(
        frameon=False,
        loc="upper center",
        bbox_to_anchor=(0.5, 1.13),
        ncol=2,
        fontsize=10,
        handletextpad=0.6,
        columnspacing=2.4,
    )

    # --------------------------------------------------------
    # Magyar cím és alcím.
    # --------------------------------------------------------

    fig.suptitle(
        (
            "A magasságkorrekció hatása "
            "az ERA5 hőmérsékleti hibájára"
        ),
        x=0.05,
        y=0.97,
        ha="left",
        fontsize=17,
        fontweight="bold",
        color=betu_szin,
    )

    fig.text(
        0.05,
        0.91,
        (
            "Állomási validáció négy alpesi régióban "
            "| 2010–2025"
        ),
        color="#63768A",
        fontsize=11,
    )

    # --------------------------------------------------------
    # Módszertani megjegyzés.
    # --------------------------------------------------------

    fig.text(
        0.05,
        0.10,
        (
            "* Dél-Tirol: napi Tmin és Tmax együttesen; "
            "a többi régió: napi Tmean.\n"
            "Az RMSE-értékek régiók között eltérő "
            "hőmérsékleti változóra vonatkoznak; "
            "a változás régión belül értelmezhető."
        ),
        color="#536274",
        fontsize=9.5,
        linespacing=1.5,
    )

    fig.text(
        0.05,
        0.035,
        (
            "Forrás: saját számítás a 2010–2025 "
            "közötti ERA5–állomás validációk alapján."
        ),
        color="#738395",
        fontsize=9,
    )

    fig.subplots_adjust(
        left=0.26,
        right=0.93,
        top=0.75,
        bottom=0.25,
    )

    # ========================================================
    # 7. ÁBRA MENTÉSE
    # ========================================================

    KIMENET.mkdir(
        parents=True,
        exist_ok=True,
    )

    alap = (
        KIMENET
        / "dolgozat_magassagkorrekcio_rmse"
    )

    png = alap.with_suffix(".png")
    pdf = alap.with_suffix(".pdf")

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
# 8. FŐPROGRAM
# ============================================================

def main() -> None:
    """Az első szakdolgozati ábra elkészítése."""

    print(
        "Régióközi magasságkorrekció: "
        "RMSE-ábra készítése..."
    )

    tabla = beolvasas()

    print()
    print("Ellenőrzött régiós eredmények:")

    for _, sor in tabla.iterrows():

        print(
            f"  {sor['regio']}: "
            f"{magyar_szam(sor['nyers'])} → "
            f"{magyar_szam(sor['korrigalt'])} °C "
            f"({magyar_szam(sor['javulas'], 1)}% csökkenés)"
        )

    png, pdf = abra_keszitese(
        tabla
    )

    print()
    print(f"PNG: {png}")
    print(f"PDF: {pdf}")

    print()
    print("Ábra elkészült ✅")


if __name__ == "__main__":
    main()
