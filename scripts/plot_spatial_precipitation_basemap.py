# ------------------------------------------------------------
# ERA5 2025 ÉVES CSAPADÉKTÉRKÉP ALAPTÉRKÉPPEL
# PASSO GIAU / DOLOMITOK TESZTTERÜLET
# ------------------------------------------------------------
#
# Ez a script a validált éves térbeli összesítésből
# készít egy valódi alaptérképes csapadékábrát.
#
# Bemenet:
#
#   data/processed/yearly/
#       gold_era5_spatial_summary_2025.parquet
#
# Kimenet:
#
#   reports/figures/
#       spatial_total_precipitation_basemap_2025.png
#
#
# A térkép:
#   - CartoDB Positron alaptérképet használ
#   - az ERA5 rácspontokat színezett körökkel rajzolja ki
#   - a pontok színe az éves csapadékösszeget jelzi
#
# FONTOS:
# A contextily a háttértérképet internetről tölti le,
# ezért működő internetkapcsolat szükséges.
#
# ------------------------------------------------------------


# Pathlib:
# Fájl- és mappaútvonalak kezelésére használjuk.
from pathlib import Path

# Pandas:
# A Parquet fájl beolvasására használjuk.
import pandas as pd

# GeoPandas:
# A pontgeometriák létrehozására és vetületváltásra használjuk.
import geopandas as gpd

# Matplotlib:
# Az ábra elkészítésére használjuk.
import matplotlib.pyplot as plt

# Contextily:
# A háttértérkép hozzáadására használjuk.
import contextily as ctx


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
    / f"spatial_total_precipitation_basemap_{YEAR}.png"
)


# ------------------------------------------------------------
# 2. ADAT BETÖLTÉSE
# ------------------------------------------------------------

def load_data() -> pd.DataFrame:
    """
    Beolvassa a validált éves
    térbeli ERA5 összesítést.
    """

    # Ellenőrizzük,
    # hogy a bemeneti fájl létezik-e.
    if not INPUT_FILE.exists():

        raise FileNotFoundError(
            f"Hiányzó bemeneti fájl: "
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
# 3. GEODATAFRAME ELŐÁLLÍTÁSA
# ------------------------------------------------------------

def create_geodataframe(
    df: pd.DataFrame,
) -> gpd.GeoDataFrame:
    """
    A pandas DataFrame-ből
    GeoDataFrame-et készít.

    A longitude és latitude oszlopokból
    pontgeometriákat hozunk létre.
    """

    # WGS84 koordinátákból
    # pontgeometriát készítünk.
    gdf = gpd.GeoDataFrame(
        df,
        geometry=gpd.points_from_xy(
            df["longitude"],
            df["latitude"],
        ),
        crs="EPSG:4326",
    )


    return gdf


# ------------------------------------------------------------
# 4. CSAPADÉKTÉRKÉP KÉSZÍTÉSE
# ------------------------------------------------------------

def create_map(
    gdf: gpd.GeoDataFrame,
) -> None:
    """
    Elkészíti a 2025-ös teljes éves
    csapadékösszeg alaptérképes ábráját.
    """


    # --------------------------------------------------------
    # Kimeneti mappa biztosítása
    # --------------------------------------------------------

    FIGURE_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    # --------------------------------------------------------
    # Vetületváltás
    # --------------------------------------------------------

    # Az eredeti koordinátáink WGS84-ben vannak:
    #
    #   EPSG:4326
    #
    # A contextily alaptérképeihez
    # Web Mercator vetületet használunk:
    #
    #   EPSG:3857
    gdf_3857 = gdf.to_crs(
        epsg=3857
    )


    # --------------------------------------------------------
    # Ábra létrehozása
    # --------------------------------------------------------

    fig, ax = plt.subplots(
        figsize=(10, 9)
    )


    # --------------------------------------------------------
    # ERA5 RÁCSPONTOK KIRAJZOLÁSA
    # --------------------------------------------------------

    # Minden ERA5 rácspontot egy körrel rajzolunk ki.
    #
    # A pont színét az adott rácspont
    # teljes éves csapadékösszege határozza meg.
    gdf_3857.plot(
        ax=ax,
        column="annual_total_precipitation_mm",
        legend=True,
        markersize=180,
        alpha=0.9,
    )


    # --------------------------------------------------------
    # HÁTTÉRTÉRKÉP
    # --------------------------------------------------------

    # A közvetlen OpenStreetMap tile szerver
    # korábban 403 hibát adott,
    # ezért CartoDB Positron háttértérképet használunk.
    ctx.add_basemap(
        ax,
        source=ctx.providers.CartoDB.Positron,
    )


    # --------------------------------------------------------
    # CSAPADÉKÉRTÉKEK KIÍRÁSA
    # --------------------------------------------------------

    # Mivel jelenleg csak 25 ERA5 rácspontunk van,
    # minden ponthoz kiírjuk az éves csapadékösszeget.
    #
    # Az értékeket egész milliméterre kerekítjük,
    # hogy a térkép könnyen olvasható maradjon.
    for _, row in gdf_3857.iterrows():

        ax.text(
            row.geometry.x,
            row.geometry.y,
            f"{row['annual_total_precipitation_mm']:.0f}",
            fontsize=7,
            ha="center",
            va="bottom",
        )


    # --------------------------------------------------------
    # CÍM
    # --------------------------------------------------------

    ax.set_title(
        "ERA5 – 2025 teljes éves csapadék\n"
        "CartoDB Positron alaptérképpel"
    )


    # --------------------------------------------------------
    # TENGELYEK ELREJTÉSE
    # --------------------------------------------------------

    # A Web Mercator koordináták
    # itt nem különösebben informatívak,
    # ezért a tengelyeket elrejtjük.
    ax.set_axis_off()


    # --------------------------------------------------------
    # LAYOUT
    # --------------------------------------------------------

    plt.tight_layout()


    # --------------------------------------------------------
    # ÁBRA MENTÉSE
    # --------------------------------------------------------

    fig.savefig(
        OUTPUT_FILE,
        dpi=200,
        bbox_inches="tight",
    )


    # Matplotlib memória felszabadítása.
    plt.close(fig)


    print(
        f"Alaptérképes csapadéktérkép elkészült: "
        f"{OUTPUT_FILE}"
    )


# ------------------------------------------------------------
# 5. MAIN
# ------------------------------------------------------------

def main() -> None:
    """
    A teljes alaptérképes
    csapadéktérkép-folyamat futtatása.
    """


    print()
    print("============================================")
    print(
        f"ERA5 ALAPTÉRKÉPES CSAPADÉKTÉRKÉP – {YEAR}"
    )
    print("============================================")
    print()


    # --------------------------------------------------------
    # Dataset betöltése
    # --------------------------------------------------------

    df = load_data()


    # --------------------------------------------------------
    # GeoDataFrame készítése
    # --------------------------------------------------------

    gdf = create_geodataframe(
        df
    )


    # --------------------------------------------------------
    # Térkép elkészítése
    # --------------------------------------------------------

    create_map(
        gdf
    )


    print()
    print("============================================")
    print("ALAPTÉRKÉPES CSAPADÉKTÉRKÉP ELKÉSZÜLT")
    print("============================================")
    print()


# ------------------------------------------------------------
# 6. SCRIPT BELÉPÉSI PONT
# ------------------------------------------------------------

# A main() csak akkor fut le,
# ha ezt a fájlt közvetlenül indítjuk.
if __name__ == "__main__":
    main()