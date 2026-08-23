# ------------------------------------------------------------
# ERA5 ÉVES ÁTLAGHŐMÉRSÉKLET TÉRKÉP
# DOLOMITOK MUNKATERÜLET – 2025
# ------------------------------------------------------------
#
# Ez a script a teljes Dolomitok munkaterület
# 2025-ös ERA5 éves spatial summary datasetjéből
# alaptérképes hőmérsékleti térképet készít.
#
#
# Bemenet:
#
#   data/processed/yearly/
#       gold_era5_dolomites_spatial_summary_2025.parquet
#
#
# Kimenet:
#
#   reports/figures/
#       dolomites_annual_avg_temperature_basemap_2025.png
#
#
# A dataset jelenleg:
#
#   50 ERA5 rácspontot tartalmaz
#
# amely a következő téglalap alakú
# munkaterületet fedi le:
#
#   latitude:
#       45.75 → 46.75
#
#   longitude:
#       10.75 → 13.00
#
#
# FONTOS:
#
# Ez jelenleg még NEM a Dolomitok pontos
# földrajzi poligonja.
#
# A térkép a Dolomitokat lefedő
# téglalap alakú ERA5 munkaterületet mutatja.
#
# A későbbi GIS / Google Earth Engine
# feldolgozás során ezt pontosabb
# földrajzi poligonnal maszkolhatjuk.
#
# ------------------------------------------------------------


# ------------------------------------------------------------
# IMPORTOK
# ------------------------------------------------------------


# Pathlib:
# Fájl- és mappaútvonalak kezelésére.
from pathlib import Path


# Pandas:
# A spatial summary Parquet
# dataset beolvasására.
import pandas as pd


# GeoPandas:
# A latitude / longitude pontokból
# valódi térinformatikai objektumokat készítünk.
import geopandas as gpd


# Matplotlib:
# A térkép elkészítésére és mentésére.
import matplotlib.pyplot as plt


# Contextily:
# Webes alaptérkép hozzáadására.
import contextily as ctx


# ------------------------------------------------------------
# 1. ALAPBEÁLLÍTÁSOK
# ------------------------------------------------------------


# Feldolgozandó év.
YEAR = 2025


# ------------------------------------------------------------
# Bemeneti spatial summary
# ------------------------------------------------------------

INPUT_FILE = Path(
    "data/processed/yearly/"
    f"gold_era5_dolomites_spatial_summary_{YEAR}.parquet"
)


# ------------------------------------------------------------
# Kimeneti ábra mappája
# ------------------------------------------------------------

FIGURE_DIR = Path(
    "reports/figures"
)


# ------------------------------------------------------------
# Kimeneti PNG
# ------------------------------------------------------------

OUTPUT_FILE = (
    FIGURE_DIR
    / f"dolomites_annual_avg_temperature_basemap_{YEAR}.png"
)


# ------------------------------------------------------------
# 2. ADATOK BETÖLTÉSE
# ------------------------------------------------------------

def load_data() -> pd.DataFrame:
    """
    Beolvassa a teljes Dolomitok
    éves spatial summary datasetjét.
    """


    # --------------------------------------------------------
    # Fájl meglétének ellenőrzése
    # --------------------------------------------------------

    if not INPUT_FILE.exists():

        raise FileNotFoundError(
            f"Hiányzó spatial summary dataset: "
            f"{INPUT_FILE}"
        )


    # --------------------------------------------------------
    # Parquet beolvasása
    # --------------------------------------------------------

    df = pd.read_parquet(
        INPUT_FILE
    )


    print(
        f"Spatial summary betöltve: "
        f"{INPUT_FILE}"
    )


    print(
        f"Rácspontok száma: "
        f"{len(df):,}"
    )


    return df


# ------------------------------------------------------------
# 3. GEODATAFRAME ELKÉSZÍTÉSE
# ------------------------------------------------------------

def create_geodataframe(
    df: pd.DataFrame,
) -> gpd.GeoDataFrame:
    """
    A latitude és longitude mezőkből
    térinformatikai pontokat készít.

    Kiinduló koordinátarendszer:

        EPSG:4326

    Ez a hagyományos WGS84
    latitude / longitude rendszer.
    """


    # --------------------------------------------------------
    # GeoDataFrame létrehozása
    # --------------------------------------------------------

    gdf = gpd.GeoDataFrame(
        df.copy(),

        geometry=gpd.points_from_xy(
            df["longitude"],
            df["latitude"],
        ),

        crs="EPSG:4326",
    )


    # --------------------------------------------------------
    # Web Mercator konverzió
    # --------------------------------------------------------
    #
    # A contextily alaptérképei
    # EPSG:3857 Web Mercator
    # koordinátarendszerben működnek.
    #
    # Ezért a pontokat is ebbe
    # a koordinátarendszerbe alakítjuk.
    gdf = gdf.to_crs(
        epsg=3857
    )


    return gdf


# ------------------------------------------------------------
# 4. HŐMÉRSÉKLETI TÉRKÉP ELKÉSZÍTÉSE
# ------------------------------------------------------------

def create_temperature_map(
    gdf: gpd.GeoDataFrame,
) -> None:
    """
    Elkészíti a teljes Dolomitok munkaterület
    2025-ös éves átlaghőmérsékleti térképét.
    """


    # --------------------------------------------------------
    # Ábra létrehozása
    # --------------------------------------------------------

    fig, ax = plt.subplots(
        figsize=(
            13,
            10,
        )
    )


    # --------------------------------------------------------
    # ERA5 RÁCSPONTOK KIRAJZOLÁSA
    # --------------------------------------------------------
    #
    # Az egyes pontok színe az adott ERA5
    # rácspont 2025-ös éves átlaghőmérsékletét
    # jelöli.
    #
    # A legend=True automatikusan
    # színskálát készít.
    gdf.plot(
        ax=ax,

        column="annual_avg_temp_c",

        cmap="coolwarm",

        markersize=180,

        alpha=0.85,

        edgecolor="black",

        linewidth=0.7,

        legend=True,

        legend_kwds={
            "label": "Éves átlaghőmérséklet (°C)",
            "shrink": 0.75,
        },
    )


    # --------------------------------------------------------
    # ALAPTÉRKÉP HOZZÁADÁSA
    # --------------------------------------------------------
    #
    # Korábban az OpenStreetMap.Mapnik provider
    # közvetlen használata 403-as hibát adott.
    #
    # Ezért CartoDB Positron alaptérképet használunk.
    #
    # A CartoDB térkép az OpenStreetMap
    # térképi adataira épül.
    ctx.add_basemap(
        ax,

        source=ctx.providers.CartoDB.Positron,

        attribution_size=7,
    )


    # --------------------------------------------------------
    # RÁCSPONTOK ÉRTÉKEINEK KIÍRÁSA
    # --------------------------------------------------------
    #
    # Minden ERA5 pont fölé kiírjuk
    # az éves átlaghőmérsékletet.
    #
    # Példa:
    #
    #   6.4°
    #
    # Így nem csak a színből,
    # hanem számszerűen is leolvasható
    # az adott grid értéke.
    for _, row in gdf.iterrows():

        ax.annotate(

            text=(
                f"{row['annual_avg_temp_c']:.1f}°"
            ),

            xy=(
                row.geometry.x,
                row.geometry.y,
            ),

            xytext=(
                0,
                8,
            ),

            textcoords="offset points",

            ha="center",

            fontsize=7,

            fontweight="bold",
        )


    # --------------------------------------------------------
    # TÉRKÉP CÍME
    # --------------------------------------------------------

    ax.set_title(
        (
            "ERA5 éves átlaghőmérséklet – "
            f"Dolomitok munkaterület ({YEAR})\n"
            "50 ERA5 rácspont | "
            "CartoDB Positron alaptérkép"
        ),
        fontsize=15,
        pad=15,
    )


    # --------------------------------------------------------
    # TENGELYEK ELREJTÉSE
    # --------------------------------------------------------
    #
    # EPSG:3857 koordináták önmagukban
    # nem különösebben informatívak
    # egy prezentációs térképen.
    #
    # Ezért a tengelyeket elrejtjük.
    ax.set_axis_off()


    # --------------------------------------------------------
    # MARGÓK
    # --------------------------------------------------------

    plt.tight_layout()


    # --------------------------------------------------------
    # KIMENETI MAPPA BIZTOSÍTÁSA
    # --------------------------------------------------------

    FIGURE_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    # --------------------------------------------------------
    # PNG MENTÉSE
    # --------------------------------------------------------
    #
    # 300 DPI:
    # prezentációhoz és szakdolgozathoz
    # megfelelő felbontást biztosít.
    plt.savefig(
        OUTPUT_FILE,
        dpi=300,
        bbox_inches="tight",
    )


    # --------------------------------------------------------
    # TÉRKÉP MEGJELENÍTÉSE
    # --------------------------------------------------------

    plt.show()


    # --------------------------------------------------------
    # ÁBRA LEZÁRÁSA
    # --------------------------------------------------------

    plt.close(
        fig
    )


# ------------------------------------------------------------
# 5. MAIN
# ------------------------------------------------------------

def main() -> None:
    """
    A teljes hőmérsékleti
    térképezési folyamat futtatása.
    """


    print()
    print("============================================")
    print(
        f"ERA5 DOLOMITOK HŐMÉRSÉKLETI TÉRKÉP – {YEAR}"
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

    create_temperature_map(
        gdf
    )


    # --------------------------------------------------------
    # ÖSSZEFOGLALÓ
    # --------------------------------------------------------

    print()
    print("============================================")
    print("HŐMÉRSÉKLETI TÉRKÉP ELKÉSZÜLT")
    print("============================================")


    print(
        f"Rácspontok száma: "
        f"{len(gdf):,}"
    )


    print(
        f"Minimum éves átlaghőmérséklet: "
        f"{gdf['annual_avg_temp_c'].min():.3f} °C"
    )


    print(
        f"Maximum éves átlaghőmérséklet: "
        f"{gdf['annual_avg_temp_c'].max():.3f} °C"
    )


    print(
        f"Kimenet: "
        f"{OUTPUT_FILE}"
    )


    print("============================================")
    print()


# ------------------------------------------------------------
# 6. SCRIPT BELÉPÉSI PONT
# ------------------------------------------------------------

if __name__ == "__main__":
    main()