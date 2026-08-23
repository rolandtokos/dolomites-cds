# ------------------------------------------------------------
# ERA5 2025 ÉVES ÁTLAGHŐMÉRSÉKLET TÉRKÉP
# PASSO GIAU / DOLOMITOK
# ------------------------------------------------------------
#
# Ez a script a már validált éves térbeli
# összesítésből készít egy egyszerű térképet.
#
# Bemenet:
#
#   data/processed/yearly/
#       gold_era5_spatial_summary_2025.parquet
#
# Kimenet:
#
#   reports/figures/
#       spatial_avg_temperature_2025.png
#
#
# A térkép minden ERA5 rácspontot egy négyzettel
# ábrázol.
#
# A négyzet színe az adott rácspont
# 2025-ös éves átlaghőmérsékletét mutatja.
#
# Ez még nem végleges GIS térkép.
# Első célunk a térbeli adat helyességének
# vizuális ellenőrzése.
#
# ------------------------------------------------------------


# Pathlib:
# Fájl- és mappaútvonalak kezelésére használjuk.
from pathlib import Path

# Pandas:
# A Parquet fájl beolvasására használjuk.
import pandas as pd

# Matplotlib:
# A térbeli ábra elkészítésére használjuk.
import matplotlib.pyplot as plt


# ------------------------------------------------------------
# 1. ALAPBEÁLLÍTÁSOK
# ------------------------------------------------------------

YEAR = 2025


# Bemeneti dataset.
INPUT_FILE = Path(
    "data/processed/yearly/"
    f"gold_era5_spatial_summary_{YEAR}.parquet"
)


# Ábrák mappája.
FIGURE_DIR = Path(
    "reports/figures"
)


# Kimeneti kép.
OUTPUT_FILE = (
    FIGURE_DIR
    / f"spatial_avg_temperature_{YEAR}.png"
)


# ------------------------------------------------------------
# 2. DATASET BEOLVASÁSA
# ------------------------------------------------------------

def load_data() -> pd.DataFrame:
    """
    Beolvassa a validált éves
    térbeli ERA5 összesítést.
    """

    # Ellenőrizzük,
    # hogy létezik-e a bemeneti fájl.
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
# 3. HŐMÉRSÉKLET-TÉRKÉP
# ------------------------------------------------------------

def create_temperature_map(
    df: pd.DataFrame,
) -> None:
    """
    Elkészíti a 2025-ös éves átlaghőmérséklet
    egyszerű térbeli ábráját.
    """

    # Biztosítjuk,
    # hogy a kimeneti mappa létezzen.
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
    # ERA5 rácspontok kirajzolása
    # --------------------------------------------------------

    # X tengely:
    # longitude
    #
    # Y tengely:
    # latitude
    #
    # A szín:
    # éves átlaghőmérséklet.
    scatter = ax.scatter(
        df["longitude"],
        df["latitude"],
        c=df["annual_avg_temp_c"],
        s=900,
        marker="s",
    )


    # --------------------------------------------------------
    # Színskála
    # --------------------------------------------------------

    colorbar = fig.colorbar(
        scatter,
        ax=ax,
    )

    colorbar.set_label(
        "Éves átlaghőmérséklet (°C)"
    )


    # --------------------------------------------------------
    # Rácsponti értékek kiírása
    # --------------------------------------------------------

    # Minden négyzet közepére
    # kiírjuk az éves átlaghőmérsékletet.
    #
    # Ez most azért hasznos,
    # mert csak 25 pontunk van,
    # és vizuálisan könnyen ellenőrizhetjük az adatot.
    for _, row in df.iterrows():

        ax.text(
            row["longitude"],
            row["latitude"],
            f"{row['annual_avg_temp_c']:.1f}",
            ha="center",
            va="center",
            fontsize=8,
        )


    # --------------------------------------------------------
    # Tengelyfeliratok
    # --------------------------------------------------------

    ax.set_xlabel(
        "Longitude"
    )

    ax.set_ylabel(
        "Latitude"
    )


    # --------------------------------------------------------
    # Cím
    # --------------------------------------------------------

    ax.set_title(
        "ERA5 – 2025 éves átlaghőmérséklet\n"
        "Passo Giau / Dolomitok tesztterület"
    )


    # --------------------------------------------------------
    # Rácsvonal
    # --------------------------------------------------------

    # Segíti a koordináták vizuális követését.
    ax.grid(
        alpha=0.3
    )


    # --------------------------------------------------------
    # Layout
    # --------------------------------------------------------

    plt.tight_layout()


    # --------------------------------------------------------
    # Ábra mentése
    # --------------------------------------------------------

    fig.savefig(
        OUTPUT_FILE,
        dpi=200,
        bbox_inches="tight",
    )


    # Memória felszabadítása.
    plt.close(fig)


    print(
        f"Térkép elkészült: "
        f"{OUTPUT_FILE}"
    )


# ------------------------------------------------------------
# 4. MAIN
# ------------------------------------------------------------

def main() -> None:
    """
    A teljes térképkészítési folyamat futtatása.
    """

    print()
    print("============================================")
    print(
        f"ERA5 TÉRBELI HŐMÉRSÉKLET-TÉRKÉP – {YEAR}"
    )
    print("============================================")
    print()


    # Dataset betöltése.
    df = load_data()


    # Hőmérséklet-térkép elkészítése.
    create_temperature_map(
        df
    )


    print()
    print("============================================")
    print("TÉRKÉP ELKÉSZÜLT")
    print("============================================")
    print()


# ------------------------------------------------------------
# 5. SCRIPT BELÉPÉSI PONT
# ------------------------------------------------------------

if __name__ == "__main__":
    main()