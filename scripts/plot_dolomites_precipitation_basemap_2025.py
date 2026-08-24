# ------------------------------------------------------------
# ERA5 ÉVES CSAPADÉKTÉRKÉP
# DOLOMITOK VIZSGÁLATI RÉGIÓ – 2025
# ------------------------------------------------------------
#
# Ez a script a Dolomitok vizsgálati régió
# 2025-ös éves spatial summary datasetjéből
# alaptérképes csapadéktérképet készít.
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
#       dolomites_annual_precipitation_basemap_2025.png
#
#
# A térkép minden ERA5 rácspont esetén
# az éves teljes csapadékmennyiséget jeleníti meg.
#
# Használt változó:
#
#   annual_total_precipitation_mm
#
#
# FONTOS:
#
# Az éves csapadékmennyiség már a napi Gold Gridből
# származik.
#
# A napi csapadék számítása során az órás tp_mm értékek
# összeadásra kerültek, nem átlagolásra.
#
# Ezután a napi csapadékértékek éves összege adja:
#
#   annual_total_precipitation_mm
#
#
# A jelenlegi vizsgálati régió:
#
#   North = 46.75
#   West  = 10.75
#   South = 45.75
#   East  = 13.00
#
#
# ERA5 rács:
#
#   5 latitude
#   × 10 longitude
#
#   = 50 rácspont
#
#
# ------------------------------------------------------------


# ------------------------------------------------------------
# IMPORTOK
# ------------------------------------------------------------


# Pathlib:
# fájl- és mappaútvonalak kezelésére.
from pathlib import Path


# Pandas:
# a spatial summary Parquet dataset beolvasására.
import pandas as pd


# GeoPandas:
# a latitude és longitude koordinátákból
# térinformatikai pontokat készítünk.
import geopandas as gpd


# Matplotlib:
# a térkép elkészítésére és PNG fájlba mentésére.
import matplotlib.pyplot as plt


# Contextily:
# webes alaptérkép hozzáadására.
import contextily as ctx


# ------------------------------------------------------------
# 1. ALAPBEÁLLÍTÁSOK
# ------------------------------------------------------------


# Feldolgozandó év.
YEAR = 2025


# ------------------------------------------------------------
# Spatial summary bemenet
# ------------------------------------------------------------

INPUT_FILE = Path(
    "data/processed/yearly/"
    f"gold_era5_dolomites_spatial_summary_{YEAR}.parquet"
)


# ------------------------------------------------------------
# Ábrák kimeneti mappája
# ------------------------------------------------------------

FIGURE_DIR = Path(
    "reports/figures"
)


# ------------------------------------------------------------
# PNG kimenet
# ------------------------------------------------------------

OUTPUT_FILE = (
    FIGURE_DIR
    / f"dolomites_annual_precipitation_basemap_{YEAR}.png"
)


# ------------------------------------------------------------
# 2. ADATOK BETÖLTÉSE
# ------------------------------------------------------------

def load_data() -> pd.DataFrame:
    """
    Beolvassa a Dolomitok vizsgálati régió
    2025-ös éves spatial summary datasetjét.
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
    A latitude és longitude koordinátákból
    GeoPandas GeoDataFrame-et készít.

    Kiinduló CRS:

        EPSG:4326

    Ez a WGS84 latitude / longitude rendszer.

    A contextily alaptérképhez ezután
    EPSG:3857 Web Mercator rendszerre
    transzformáljuk a pontokat.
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
    # A contextily webes tile szolgáltatásai
    # EPSG:3857 rendszerben működnek.

    gdf = gdf.to_crs(
        epsg=3857
    )


    return gdf


# ------------------------------------------------------------
# 4. CSAPADÉKTÉRKÉP ELKÉSZÍTÉSE
# ------------------------------------------------------------

def create_precipitation_map(
    gdf: gpd.GeoDataFrame,
) -> None:
    """
    Elkészíti a Dolomitok vizsgálati régió
    2025-ös éves teljes csapadéktérképét.
    """


    # --------------------------------------------------------
    # ÁBRA LÉTREHOZÁSA
    # --------------------------------------------------------

    fig, ax = plt.subplots(
        figsize=(
            14,
            10,
        )
    )


    # --------------------------------------------------------
    # ERA5 RÁCSPONTOK KIRAJZOLÁSA
    # --------------------------------------------------------
    #
    # A pont színe az adott ERA5 rácspont
    # teljes 2025-ös csapadékmennyiségét mutatja.
    #
    # A "Blues" színskála intuitív:
    #
    #   világosabb → kevesebb csapadék
    #   sötétebb   → több csapadék

    gdf.plot(

        ax=ax,

        column="annual_total_precipitation_mm",

        cmap="Blues",

        markersize=180,

        alpha=0.90,

        edgecolor="black",

        linewidth=0.7,

        legend=True,

        legend_kwds={
            "label": "Éves teljes csapadék (mm)",
            "shrink": 0.75,
        },
    )


    # --------------------------------------------------------
    # ALAPTÉRKÉP HOZZÁADÁSA
    # --------------------------------------------------------
    #
    # A CartoDB Positron korábban stabilan működött
    # és jól olvasható hátteret adott.
    #
    # Ezért itt is ugyanazt használjuk.

    ctx.add_basemap(

        ax,

        source=ctx.providers.CartoDB.Positron,

        attribution_size=7,
    )


    # --------------------------------------------------------
    # CSAPADÉKÉRTÉKEK KIÍRÁSA
    # --------------------------------------------------------
    #
    # Minden ERA5 rácspont mellé kiírjuk
    # az éves teljes csapadékot.
    #
    # Példa:
    #
    #   1543 mm

    for _, row in gdf.iterrows():

        ax.annotate(

            text=(
                f"{row['annual_total_precipitation_mm']:.0f} mm"
            ),

            xy=(
                row.geometry.x,
                row.geometry.y,
            ),

            # A feliratot kissé a pont fölé helyezzük.
            xytext=(
                0,
                8,
            ),

            textcoords="offset points",

            ha="center",

            va="bottom",

            fontsize=7,

            fontweight="bold",
        )


    # --------------------------------------------------------
    # TÉRKÉP CÍME
    # --------------------------------------------------------

    ax.set_title(

        (
            "ERA5 éves teljes csapadékmennyiség – "
            f"Dolomitok vizsgálati régió ({YEAR})\n"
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
    # A Web Mercator X/Y koordináták helyett
    # a földrajzi kontextust maga az alaptérkép adja.

    ax.set_axis_off()


    # --------------------------------------------------------
    # LAYOUT RENDEZÉSE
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
    #
    # prezentációba és szakdolgozatba is megfelelő.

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
    A Dolomitok éves csapadéktérképének
    elkészítési folyamata.
    """


    print()

    print(
        "============================================"
    )

    print(
        f"ERA5 DOLOMITOK CSAPADÉKTÉRKÉP – {YEAR}"
    )

    print(
        "============================================"
    )

    print()


    # --------------------------------------------------------
    # DATASET BETÖLTÉSE
    # --------------------------------------------------------

    df = load_data()


    # --------------------------------------------------------
    # ALAPVETŐ RÁCSPONT VALIDÁCIÓ
    # --------------------------------------------------------
    #
    # A jelenlegi Dolomitok munkaterületen
    # pontosan 50 rácspontot várunk.

    expected_grid_points = 50


    if len(df) != expected_grid_points:

        raise ValueError(
            f"Hibás rácspontszám: "
            f"{len(df)} "
            f"(várt: {expected_grid_points})"
        )


    # --------------------------------------------------------
    # CSAPADÉKOSZLOP ELLENŐRZÉSE
    # --------------------------------------------------------
    #
    # Ellenőrizzük, hogy a spatial summary ténylegesen
    # tartalmazza-e a térképezendő változót.

    required_column = "annual_total_precipitation_mm"


    if required_column not in df.columns:

        raise ValueError(
            f"Hiányzó oszlop a datasetből: "
            f"{required_column}"
        )


    # --------------------------------------------------------
    # NEGATÍV CSAPADÉK ELLENŐRZÉSE
    # --------------------------------------------------------
    #
    # Fizikailag negatív éves csapadékmennyiség
    # nem lehet elfogadható.

    negative_precipitation_count = (
        df[
            df["annual_total_precipitation_mm"] < 0
        ].shape[0]
    )


    if negative_precipitation_count > 0:

        raise ValueError(
            "Negatív éves csapadékérték található "
            "a spatial summary datasetben."
        )


    # --------------------------------------------------------
    # GEODATAFRAME KÉSZÍTÉSE
    # --------------------------------------------------------

    gdf = create_geodataframe(
        df
    )


    # --------------------------------------------------------
    # TÉRKÉP ELKÉSZÍTÉSE
    # --------------------------------------------------------

    create_precipitation_map(
        gdf
    )


    # --------------------------------------------------------
    # ÖSSZEFOGLALÓ
    # --------------------------------------------------------

    print()

    print(
        "============================================"
    )

    print(
        "DOLOMITOK CSAPADÉKTÉRKÉP ELKÉSZÜLT"
    )

    print(
        "============================================"
    )


    print(
        f"Rácspontok száma: "
        f"{len(gdf):,}"
    )


    print(
        f"Minimum éves csapadék: "
        f"{gdf['annual_total_precipitation_mm'].min():.3f} mm"
    )


    print(
        f"Maximum éves csapadék: "
        f"{gdf['annual_total_precipitation_mm'].max():.3f} mm"
    )


    print(
        f"Latitude tartomány: "
        f"{df['latitude'].min()} "
        f"→ "
        f"{df['latitude'].max()}"
    )


    print(
        f"Longitude tartomány: "
        f"{df['longitude'].min()} "
        f"→ "
        f"{df['longitude'].max()}"
    )


    print(
        f"Kimenet: "
        f"{OUTPUT_FILE}"
    )


    print(
        "============================================"
    )

    print()


# ------------------------------------------------------------
# 6. SCRIPT BELÉPÉSI PONT
# ------------------------------------------------------------

if __name__ == "__main__":
    main()