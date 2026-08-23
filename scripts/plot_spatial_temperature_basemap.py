# ------------------------------------------------------------
# ERA5 2025 ÉVES ÁTLAGHŐMÉRSÉKLET TÉRKÉP ALAPTÉRKÉPPEL
# PASSO GIAU / DOLOMITOK TESZTTERÜLET
# ------------------------------------------------------------
#
# Ez a script a validált éves térbeli összesítésből
# készít egy valódi alaptérképes ábrát.
#
# Bemenet:
#
#   data/processed/yearly/
#       gold_era5_spatial_summary_2025.parquet
#
# Kimenet:
#
#   reports/figures/
#       spatial_avg_temperature_basemap_2025.png
#
#
# A térkép:
#   - OpenStreetMap alapréteget használ
#   - az ERA5 rácspontokat színezett körökkel rajzolja ki
#   - a pontok színe az éves átlaghőmérsékletet jelzi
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
# OpenStreetMap háttértérkép hozzáadására használjuk.
import contextily as ctx


# ------------------------------------------------------------
# 1. ALAPBEÁLLÍTÁSOK
# ------------------------------------------------------------

YEAR = 2025

INPUT_FILE = Path(
    "data/processed/yearly/"
    f"gold_era5_spatial_summary_{YEAR}.parquet"
)

FIGURE_DIR = Path(
    "reports/figures"
)

OUTPUT_FILE = (
    FIGURE_DIR
    / f"spatial_avg_temperature_basemap_{YEAR}.png"
)


# ------------------------------------------------------------
# 2. ADAT BETÖLTÉSE
# ------------------------------------------------------------

def load_data() -> pd.DataFrame:
    """
    Beolvassa a validált éves térbeli összesítést.
    """

    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            f"Hiányzó bemeneti fájl: {INPUT_FILE}"
        )

    df = pd.read_parquet(INPUT_FILE)

    print(
        f"Térbeli rekordok száma: {len(df):,}"
    )

    return df


# ------------------------------------------------------------
# 3. GEODATAFRAME ELŐÁLLÍTÁSA
# ------------------------------------------------------------

def create_geodataframe(
    df: pd.DataFrame,
) -> gpd.GeoDataFrame:
    """
    A DataFrame-ből GeoDataFrame-et készít.
    """

    # WGS84 koordinátákból pontgeometriát készítünk.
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
# 4. TÉRKÉP KÉSZÍTÉSE
# ------------------------------------------------------------

def create_map(
    gdf: gpd.GeoDataFrame,
) -> None:
    """
    Elkészíti az éves átlaghőmérséklet
    alaptérképes ábráját.
    """

    FIGURE_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    # --------------------------------------------------------
    # Vetületváltás Web Mercatorba
    # --------------------------------------------------------

    # A contextily háttértérképhez célszerű
    # EPSG:3857 vetületet használni.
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
    # ERA5 pontok kirajzolása
    # --------------------------------------------------------

    gdf_3857.plot(
        ax=ax,
        column="annual_avg_temp_c",
        legend=True,
        markersize=180,
        alpha=0.9,
    )

    # --------------------------------------------------------
    # Háttértérkép hozzáadása
    # --------------------------------------------------------

    ctx.add_basemap(
        ax,
        source=ctx.providers.CartoDB.Positron,
    )

    # --------------------------------------------------------
    # Pontfeliratok
    # --------------------------------------------------------

    for _, row in gdf_3857.iterrows():
        ax.text(
            row.geometry.x,
            row.geometry.y,
            f"{row['annual_avg_temp_c']:.1f}",
            fontsize=8,
            ha="center",
            va="bottom",
        )

    # --------------------------------------------------------
    # Cím és tengelyek
    # --------------------------------------------------------

    ax.set_title(
        "ERA5 – 2025 éves átlaghőmérséklet\n"
        "OpenStreetMap alaptérképpel"
    )

    ax.set_axis_off()

    plt.tight_layout()

    # --------------------------------------------------------
    # Mentés
    # --------------------------------------------------------

    fig.savefig(
        OUTPUT_FILE,
        dpi=200,
        bbox_inches="tight",
    )

    plt.close(fig)

    print(
        f"Alaptérképes hőmérséklet-térkép elkészült: "
        f"{OUTPUT_FILE}"
    )


# ------------------------------------------------------------
# 5. MAIN
# ------------------------------------------------------------

def main() -> None:
    """
    A teljes térképkészítési folyamat futtatása.
    """

    print()
    print("============================================")
    print(
        f"ERA5 ALAPTÉRKÉPES HŐMÉRSÉKLET-TÉRKÉP – {YEAR}"
    )
    print("============================================")
    print()

    df = load_data()

    gdf = create_geodataframe(
        df
    )

    create_map(
        gdf
    )

    print()
    print("============================================")
    print("ALAPTÉRKÉPES TÉRKÉP ELKÉSZÜLT")
    print("============================================")
    print()


# ------------------------------------------------------------
# 6. SCRIPT BELÉPÉSI PONT
# ------------------------------------------------------------

if __name__ == "__main__":
    main()