#!/usr/bin/env python3

"""
Dolomites Weather
Domborzati ERA5-lefedettségi térkép, 50 rácspont.

Források:
- ERA5-rácscellák: saját GeoJSON
- Területhatár: saját GeoJSON
- Domborzati háttér: Esri World Terrain

Kimenet:
- Nagy felbontású PNG
- Vektoros elemeket is tartalmazó PDF
"""

from pathlib import Path

import contextily as cx
import geopandas as gpd

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt

from matplotlib.lines import Line2D
from matplotlib.patches import Patch


# ============================================================
# 1. KONFIGURÁCIÓ
# ============================================================

ROOT = Path(__file__).resolve().parents[1]

GRID_PATH = (
    ROOT
    / "data/processed/analytics/gis/era5_grid_cells.geojson"
)

COVER_PATH = (
    ROOT
    / "data/processed/analytics/gis/"
    "era5_grid_coverage_international.geojson"
)

OUTPUT_PNG = (
    ROOT
    / "reports/figures/"
    "era5_topographic_coverage_50_points.png"
)

OUTPUT_PDF = (
    ROOT
    / "reports/figures/"
    "era5_topographic_coverage_50_points.pdf"
)


# ============================================================
# 2. GEOJSON-RÉTEGEK BETÖLTÉSE
# ============================================================

def load_layers():

    cells = gpd.read_file(GRID_PATH)
    coverage = gpd.read_file(COVER_PATH)

    if len(cells) != 50 or len(coverage) != 1:
        raise ValueError(
            f"Hibás GeoJSON-méret: {len(cells)} cella, "
            f"{len(coverage)} lefedettségi objektum."
        )

    if not {
        "latitude",
        "longitude",
    }.issubset(cells.columns):
        raise ValueError(
            "Hiányoznak a rácspont-koordináták."
        )

    if cells.crs is None or coverage.crs is None:
        raise ValueError(
            "Hiányzik valamelyik réteg koordinátarendszere."
        )

    if (
        cells.geometry.isna().any()
        or coverage.geometry.isna().any()
    ):
        raise ValueError(
            "Hiányzó geometria a GeoJSON-ban."
        )

    if (
        not cells.geometry.is_valid.all()
        or not coverage.geometry.is_valid.all()
    ):
        raise ValueError(
            "Érvénytelen poligon-geometria."
        )

    # A rácspontok koordinátáit nem a geometriai
    # középpont becsléséből számítjuk:
    # az eredeti ERA5 latitude/longitude
    # attribútumokat használjuk.

    points = gpd.GeoDataFrame(
        cells[["latitude", "longitude"]].copy(),
        geometry=gpd.points_from_xy(
            cells["longitude"],
            cells["latitude"],
        ),
        crs="EPSG:4326",
    )

    if points.duplicated(
        ["latitude", "longitude"]
    ).any():
        raise ValueError(
            "Duplikált ERA5-rácspont."
        )

    # A térképi háttér Web Mercator
    # vetületet használ.

    return (
        cells.to_crs(epsg=3857),
        coverage.to_crs(epsg=3857),
        points.to_crs(epsg=3857),
    )


# ============================================================
# 3. DOMBORZATI TÉRKÉP
# ============================================================

def make_map(cells, coverage, points):

    west, south, east, north = coverage.total_bounds

    width = east - west
    height = north - south

    padding_x = width * 0.065
    padding_y = height * 0.09

    fig, ax = plt.subplots(
        figsize=(15, 9),
        facecolor="white",
    )

    fig.subplots_adjust(
        left=0.045,
        right=0.965,
        top=0.84,
        bottom=0.11,
    )

    ax.set_xlim(
        west - padding_x,
        east + padding_x,
    )

    ax.set_ylim(
        south - padding_y,
        north + padding_y,
    )

    ax.set_aspect("equal")

    # --------------------------------------------------------
    # VALÓDI DOMBORZATI ALAPTÉRKÉP
    # --------------------------------------------------------

    print(
        "Valódi domborzati térképcsempék lekérése "
        "(Esri World Terrain)..."
    )

    try:

        cx.add_basemap(
            ax,
            source=cx.providers.Esri.WorldTopoMap,
            zoom=9,
            attribution=False,
            reset_extent=True,
        )

    except Exception as exc:

        plt.close(fig)

        raise RuntimeError(
            "Nem sikerült letölteni a domborzati hátteret. "
            "Ellenőrizd az internetkapcsolatot, "
            "majd próbáld újra."
        ) from exc

    # --------------------------------------------------------
    # ERA5-RÁCSCELLÁK
    # --------------------------------------------------------

    # Enyhe, áttetsző kitöltés, hogy a domborzat
    # továbbra is jól látszódjon.

    cells.plot(
        ax=ax,
        color="#d7f1ff",
        alpha=0.04,
        zorder=2,
    )

    # Világos rácscellahatárok.

    cells.boundary.plot(
        ax=ax,
        color="#ffffff",
        linewidth=0.9,
        alpha=0.80,
        zorder=3,
    )

    # --------------------------------------------------------
    # TELJES VIZSGÁLATI TERÜLET HATÁRA
    # --------------------------------------------------------

    # Fehér külső kontúr a jó láthatóságért.

    coverage.boundary.plot(
        ax=ax,
        color="white",
        linewidth=6.0,
        zorder=4,
    )

    # Vastag sötétkék határvonal.

    coverage.boundary.plot(
        ax=ax,
        color="#0e3556",
        linewidth=3.5,
        zorder=5,
    )

    # --------------------------------------------------------
    # 50 ERA5-RÁCSPONT
    # --------------------------------------------------------

    # Fehér, sötét szegélyű nagy jelölők.

    points.plot(
        ax=ax,
        markersize=145,
        facecolor="white",
        edgecolor="#0e3556",
        linewidth=1.7,
        zorder=6,
    )

    # Középen élénk kék pont.

    points.plot(
        ax=ax,
        markersize=53,
        color="#119fd0",
        zorder=7,
    )

    # Az eredeti térképkivágat megtartása.

    ax.set_xlim(
        west - padding_x,
        east + padding_x,
    )

    ax.set_ylim(
        south - padding_y,
        north + padding_y,
    )

    ax.set_axis_off()

    # --------------------------------------------------------
    # JELMAGYARÁZAT
    # --------------------------------------------------------

    legend_items = [

        Line2D(
            [0],
            [0],
            marker="o",
            linestyle="none",
            markersize=11,
            markerfacecolor="#119fd0",
            markeredgecolor="#0e3556",
            markeredgewidth=2,
            label="50 ERA5-rácspont",
        ),

        Patch(
            facecolor="#d7f1ff",
            edgecolor="#7294af",
            label="ERA5-rácscellák (0,25°)",
        ),

        Line2D(
            [0],
            [0],
            color="#0e3556",
            linewidth=3,
            label="A vizsgálati terület határa",
        ),
    ]

    ax.legend(
        handles=legend_items,
        loc="lower left",
        fontsize=11,
        frameon=True,
        facecolor="white",
        framealpha=0.94,
        borderpad=1,
    )

    # --------------------------------------------------------
    # CÍM ÉS FORRÁSMEGJELÖLÉS
    # --------------------------------------------------------

    fig.suptitle(
        "Dolomitok és környező alpesi térségek",
        fontsize=23,
        fontweight="bold",
        color="#102c45",
        y=0.965,
    )

    fig.text(
        0.5,
        0.912,
        "Az ERA5 vizsgálati terület földrajzi "
        "lefedettsége | 50 rácspont",
        ha="center",
        fontsize=15,
        color="#3e5870",
    )

    fig.text(
        0.5,
        0.055,
        "Topográfiai alaptérkép: © Esri, "
        "GIS User Community  |  "
        "ERA5-rácsháló: saját GeoJSON-feldolgozás  |  "
        "EPSG:3857",
        ha="center",
        fontsize=9,
        color="#4b6476",
    )

    # --------------------------------------------------------
    # PNG ÉS PDF MENTÉSE
    # --------------------------------------------------------

    OUTPUT_PNG.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    fig.savefig(
        OUTPUT_PNG,
        dpi=200,
        facecolor="white",
    )

    fig.savefig(
        OUTPUT_PDF,
        facecolor="white",
    )

    plt.close(fig)


# ============================================================
# 4. FŐPROGRAM
# ============================================================

def main():

    print("=" * 72)
    print("ERA5 – DOMBORZATI LEFEDETTSÉGI TÉRKÉP")
    print("=" * 72)

    cells, coverage, points = load_layers()

    print(
        f"Ellenőrzött adatok: "
        f"{len(cells)} cella, "
        f"{len(points)} pont, "
        "1 terület"
    )

    make_map(
        cells,
        coverage,
        points,
    )

    print("\nElkészült fájlok:")

    print(
        OUTPUT_PNG.relative_to(ROOT)
    )

    print(
        OUTPUT_PDF.relative_to(ROOT)
    )

    print("\nSikeres térképgenerálás!")


if __name__ == "__main__":
    main()