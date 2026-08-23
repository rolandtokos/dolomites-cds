# ------------------------------------------------------------
# ERA5 2025 ÉVES CSAPADÉK TÉRKÉP
# PASSO GIAU / DOLOMITOK TESZTTERÜLET
# ------------------------------------------------------------
#
# Ez a script a validált éves térbeli
# összesítésből készít csapadéktérképet.
#
# Bemenet:
#
#   data/processed/yearly/
#       gold_era5_spatial_summary_2025.parquet
#
# Kimenet:
#
#   reports/figures/
#       spatial_total_precipitation_2025.png
#
#
# Minden ERA5 rácspontot egy négyzet reprezentál.
#
# A négyzet értéke:
#
#   annual_total_precipitation_mm
#
# vagyis az adott rácspont teljes
# 2025-ös csapadékösszege.
#
# ------------------------------------------------------------


# Pathlib:
# Fájl- és mappaútvonalak kezelésére.
from pathlib import Path

# Pandas:
# Parquet beolvasására.
import pandas as pd

# Matplotlib:
# A térbeli ábra elkészítésére.
import matplotlib.pyplot as plt


# ------------------------------------------------------------
# 1. ALAPBEÁLLÍTÁSOK
# ------------------------------------------------------------

YEAR = 2025


# Éves térbeli összesítés.
INPUT_FILE = Path(
    "data/processed/yearly/"
    f"gold_era5_spatial_summary_{YEAR}.parquet"
)


# Ábrák mappája.
FIGURE_DIR = Path(
    "reports/figures"
)


# Kimeneti PNG.
OUTPUT_FILE = (
    FIGURE_DIR
    / f"spatial_total_precipitation_{YEAR}.png"
)


# ------------------------------------------------------------
# 2. DATASET BEOLVASÁSA
# ------------------------------------------------------------

def load_data() -> pd.DataFrame:
    """
    Beolvassa a validált éves
    térbeli ERA5 összesítést.
    """

    # Ellenőrizzük, hogy a fájl létezik-e.
    if not INPUT_FILE.exists():

        raise FileNotFoundError(
            f"Hiányzó térbeli dataset: "
            f"{INPUT_FILE}"
        )


    # Parquet beolvasása.
    df = pd.read_parquet(
        INPUT_FILE
    )


    print(
        f"Térbeli rekordok száma: "
        f"{len(df):,}"
    )


    return df


# ------------------------------------------------------------
# 3. CSAPADÉKTÉRKÉP
# ------------------------------------------------------------

def create_precipitation_map(
    df: pd.DataFrame,
) -> None:
    """
    Elkészíti a 2025-ös teljes éves
    csapadék térbeli ábráját.
    """

    # Kimeneti mappa biztosítása.
    FIGURE_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    # --------------------------------------------------------
    # Ábra létrehozása
    # --------------------------------------------------------

    fig, ax = plt.subplots(
        figsize=(9, 8)
    )


    # --------------------------------------------------------
    # ERA5 RÁCSPONTOK
    # --------------------------------------------------------

    # X tengely:
    # longitude
    #
    # Y tengely:
    # latitude
    #
    # Szín:
    # teljes éves csapadék.
    scatter = ax.scatter(
        df["longitude"],
        df["latitude"],
        c=df["annual_total_precipitation_mm"],
        s=900,
        marker="s",
    )


    # --------------------------------------------------------
    # SZÍNSKÁLA
    # --------------------------------------------------------

    colorbar = fig.colorbar(
        scatter,
        ax=ax,
    )

    colorbar.set_label(
        "Éves csapadékösszeg (mm)"
    )


    # --------------------------------------------------------
    # ÉRTÉKEK KIÍRÁSA
    # --------------------------------------------------------

    # A négyzetek közepére kiírjuk
    # az éves csapadékösszeget.
    for _, row in df.iterrows():

        ax.text(
            row["longitude"],
            row["latitude"],
            f"{row['annual_total_precipitation_mm']:.0f}",
            ha="center",
            va="center",
            fontsize=7,
        )


    # --------------------------------------------------------
    # TENGELYEK
    # --------------------------------------------------------

    ax.set_xlabel(
        "Longitude"
    )

    ax.set_ylabel(
        "Latitude"
    )


    # --------------------------------------------------------
    # CÍM
    # --------------------------------------------------------

    ax.set_title(
        "ERA5 – 2025 teljes éves csapadék\n"
        "Passo Giau / Dolomitok tesztterület"
    )


    # --------------------------------------------------------
    # SEGÉDRÁCS
    # --------------------------------------------------------

    ax.grid(
        alpha=0.3
    )


    # --------------------------------------------------------
    # LAYOUT
    # --------------------------------------------------------

    plt.tight_layout()


    # --------------------------------------------------------
    # MENTÉS
    # --------------------------------------------------------

    fig.savefig(
        OUTPUT_FILE,
        dpi=200,
        bbox_inches="tight",
    )


    plt.close(fig)


    print(
        f"Csapadéktérkép elkészült: "
        f"{OUTPUT_FILE}"
    )


# ------------------------------------------------------------
# 4. MAIN
# ------------------------------------------------------------

def main() -> None:
    """
    A csapadéktérkép elkészítésének
    teljes folyamata.
    """

    print()
    print("============================================")
    print(
        f"ERA5 TÉRBELI CSAPADÉKTÉRKÉP – {YEAR}"
    )
    print("============================================")
    print()


    # Dataset betöltése.
    df = load_data()


    # Térkép elkészítése.
    create_precipitation_map(
        df
    )


    print()
    print("============================================")
    print("CSAPADÉKTÉRKÉP ELKÉSZÜLT")
    print("============================================")
    print()


# ------------------------------------------------------------
# 5. SCRIPT BELÉPÉSI PONT
# ------------------------------------------------------------

if __name__ == "__main__":
    main()