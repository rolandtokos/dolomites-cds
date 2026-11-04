
"""
A csapadékesemények felismerése négy alpesi régióban (2010–2025).

Bemenet:
    data/processed/stations/cross_region/
    dolgozat_csapadek_kuszobvalidacio.csv

Kimenet:
    reports/figures/cross_region/
    dolgozat_csapadek_csi.png
    dolgozat_csapadek_csi.pdf

Módszertan:
    CSI = találatok / (találatok + kihagyások + téves riasztások)

A magasabb CSI jobb eseményfelismerést jelent.
A régiók napi csapadék-időablaka eltérhet.
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


# ============================================================
# 1. BEMENETEK ÉS KIMENETEK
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
# 2. RÉGIÓK ÉS CSAPADÉKKÜSZÖBÖK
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

SZINEK = {
    "Trentino": "#263C5C",
    "Dél-Tirol": "#C27A41",
    "Friuli–Venezia Giulia": "#098F87",
    "Ausztria (Kelet-Tirol)": "#7D66AB",
}


# ============================================================
# 3. MAGYAR SZÁMFORMÁTUM
# ============================================================

def magyar_szam(
    ertek: float,
    tizedes: int = 3,
) -> str:
    """Tizedesvessző használata a feliratokban."""

    return (
        f"{ertek:.{tizedes}f}"
        .replace(".", ",")
    )


# ============================================================
# 4. ADATOK BETÖLTÉSE ÉS ELLENŐRZÉSE
# ============================================================

def adatok_betoltese() -> pd.DataFrame:
    """
    A teljes régió–küszöb mátrix ellenőrzése.

    Elvárt adatmennyiség:
        4 régió × 5 csapadékküszöb = 20 sor.
    """

    if not BEMENET.is_file():
        raise FileNotFoundError(
            f"Hiányzik a bemeneti CSV: {BEMENET}"
        )

    adat = pd.read_csv(
        BEMENET,
        sep=";",
        decimal=",",
        encoding="utf-8-sig",
    )

    oszlopok = [
        "Régió",
        "Csapadékküszöb (mm/nap)",
        "Kritikus sikerességi index (CSI)",
    ]

    hianyzo = (
        set(oszlopok)
        - set(adat.columns)
    )

    if hianyzo:
        raise ValueError(
            f"Hiányzó oszlopok: {sorted(hianyzo)}"
        )

    adat = (
        adat[oszlopok]
        .rename(
            columns={
                "Régió": "regio",

                "Csapadékküszöb (mm/nap)": (
                    "kuszob"
                ),

                "Kritikus sikerességi index (CSI)": (
                    "csi"
                ),
            }
        )
    )

    adat["kuszob"] = pd.to_numeric(
        adat["kuszob"],
        errors="raise",
    )

    adat["csi"] = pd.to_numeric(
        adat["csi"],
        errors="raise",
    )

    # --------------------------------------------------------
    # Adatmennyiség és duplikációk ellenőrzése.
    # --------------------------------------------------------

    if len(adat) != len(REGIOK) * len(KUSZOBOK):
        raise ValueError(
            f"20 adatsort várunk, "
            f"de {len(adat)} található."
        )

    if adat.duplicated(
        ["regio", "kuszob"]
    ).any():
        raise ValueError(
            "Azonos régió–csapadékküszöb pár "
            "többször szerepel."
        )

    # --------------------------------------------------------
    # Numerikus értékek ellenőrzése.
    # --------------------------------------------------------

    if not np.isfinite(
        adat[["kuszob", "csi"]].to_numpy()
    ).all():
        raise ValueError(
            "Hiányzó vagy nem véges numerikus "
            "érték a CSV-ben."
        )

    if not adat["csi"].between(
        0,
        1,
    ).all():
        raise ValueError(
            "A CSI értéke csak 0 és 1 között lehet."
        )

    # --------------------------------------------------------
    # Régiók és küszöbök közös mátrixa.
    # --------------------------------------------------------

    matrix = adat.pivot(
        index="kuszob",
        columns="regio",
        values="csi",
    )

    if (
        set(matrix.index) != set(KUSZOBOK)
        or set(matrix.columns) != set(REGIOK)
    ):
        raise ValueError(
            "Hiányzó vagy váratlan régió, "
            "illetve csapadékküszöb."
        )

    return matrix.loc[
        KUSZOBOK,
        REGIOK,
    ]


# ============================================================
# 5. CSI-ÁBRA KÉSZÍTÉSE
# ============================================================

def abra_keszitese(
    matrix: pd.DataFrame,
) -> tuple[Path, Path]:
    """
    Magyar feliratú CSI-vonaldiagram készítése.

    Mentés:
        - 300 dpi PNG
        - vektoros PDF
    """

    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 11,
        "axes.unicode_minus": False,
        "pdf.fonttype": 42,
    })

    fig, ax = plt.subplots(
        figsize=(12, 6.8)
    )

    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    # A küszöböket kategóriaként ábrázoljuk.
    # Így az öt vizsgált érték mind jól olvasható.

    x = np.arange(
        len(KUSZOBOK)
    )

    # --------------------------------------------------------
    # Négy régió vonaldiagramja.
    # --------------------------------------------------------

    for regio in REGIOK:

        ax.plot(
            x,
            matrix[regio].to_numpy(),
            marker="o",
            markersize=8,
            linewidth=2.8,
            label=regio,
            color=SZINEK[regio],
            zorder=3,
        )

    # --------------------------------------------------------
    # Tengelyek.
    # --------------------------------------------------------

    ax.set_xlim(
        -0.2,
        4.2,
    )

    ax.set_ylim(
        0,
        0.75,
    )

    ax.set_xticks(
        x,
        ["0,1", "1", "5", "10", "20"],
    )

    y_beosztas = np.arange(
        0,
        0.76,
        0.1,
    )

    ax.set_yticks(
        y_beosztas
    )

    ax.set_yticklabels(
        [
            magyar_szam(ertek, 1)
            for ertek in y_beosztas
        ]
    )

    ax.set_xlabel(
        "Napi csapadékküszöb (mm/nap)",
        labelpad=15,
    )

    ax.set_ylabel(
        "Kritikus sikerességi index (CSI)",
        labelpad=13,
    )

    # --------------------------------------------------------
    # Rácsvonalak és formázás.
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
            "Az ERA5 csapadékesemény-felismerése "
            "különböző küszöbértékeken"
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
        0.908,
        (
            "Kritikus sikerességi index (CSI) "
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
        bbox_to_anchor=(0.5, 1.19),
        ncol=4,
        frameon=False,
        fontsize=10.3,
        columnspacing=2.0,
        handlelength=2.5,
    )

    # --------------------------------------------------------
    # Módszertani megjegyzés.
    # --------------------------------------------------------

    fig.text(
        0.07,
        0.12,
        (
            "A magasabb CSI jobb eseményfelismerést "
            "jelez. A küszöbök a vízszintes tengelyen "
            "kategóriaként szerepelnek.\n"
            "A napi csapadék időbeli lehatárolása "
            "régiónként eltérhet; a régióközi összevetés "
            "ennek figyelembevételével értelmezendő."
        ),
        fontsize=9.2,
        color="#536274",
        linespacing=1.5,
    )

    fig.text(
        0.07,
        0.042,
        (
            "Forrás: saját számítás a 2010–2025 "
            "közötti ERA5–állomás validációk alapján."
        ),
        fontsize=9,
        color="#738395",
    )

    fig.subplots_adjust(
        left=0.14,
        right=0.94,
        top=0.73,
        bottom=0.28,
    )

    # ========================================================
    # 6. ÁBRA MENTÉSE
    # ========================================================

    KIMENET.mkdir(
        parents=True,
        exist_ok=True,
    )

    png = (
        KIMENET
        / "dolgozat_csapadek_csi.png"
    )

    pdf = (
        KIMENET
        / "dolgozat_csapadek_csi.pdf"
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
# 7. FŐPROGRAM
# ============================================================

def main() -> None:
    """Ábra elkészítése és eredmények ellenőrzése."""

    print(
        "ERA5 csapadékküszöbök — "
        "CSI-ábra készítése..."
    )

    matrix = adatok_betoltese()

    print()
    print("Ellenőrzött CSI-értékek:")

    print(
        matrix.round(3).to_string()
    )

    png, pdf = abra_keszitese(
        matrix
    )

    print()
    print(f"PNG: {png}")
    print(f"PDF: {pdf}")

    print()
    print("CSI-ábra elkészült ✅")


if __name__ == "__main__":
    main()
