
"""Dolomites Weather: Sentinel–2 + 12 állomás + 50 ERA5-pont + havi ERA5-rétegek.

Éles Cloud Run szolgáltatásban Application Default Credentials használatával fut.
"""
from __future__ import annotations

import html
import logging
from datetime import date
from pathlib import Path

import ee
import folium
import google.auth
import pandas as pd
import streamlit as st
from branca.colormap import LinearColormap
from google.cloud import bigquery
from streamlit_folium import st_folium

# ============================================================
# 1. KONFIGURÁCIÓ
# ============================================================
PROJECT = "dolomites-weather-thesis-2026"
BQ_TABLE = f"{PROJECT}.weather_dolomites.gold_era5_annual_grid_1976_2025"
STATIONS_FILE = (
    Path(__file__).resolve().parents[1]
    / "reports/geospatial/stations/validation_12/validated_station_metadata_12.csv"
)
LOGGER = logging.getLogger(__name__)
MONTH_NAMES = (
    "január", "február", "március", "április", "május", "június",
    "július", "augusztus", "szeptember", "október", "november", "december",
)

# Időben rögzített színskálák: különböző évek is összehasonlíthatók.
METRICS = {
    "Hőmérséklet – havi átlag (°C)": {
        "band": "temperature_2m", "min": -15, "max": 30,
        "palette": [
            "172554", "2563eb", "38bdf8", "a5f3fc",
            "fef08a", "fb923c", "dc2626",
        ],
    },
    "Csapadék – havi összeg (mm)": {
        "band": "total_precipitation", "min": 0, "max": 400,
        "palette": [
            "fff7fb", "d0d1e6", "a6bddb", "74a9cf",
            "2b8cbe", "045a8d", "023858",
        ],
    },
}

st.set_page_config(
    page_title="GEE műholdas térkép | Dolomites Weather",
    page_icon="🛰️",
    layout="wide",
)


# ============================================================
# 2. HELYI ÁLLOMÁSOK + BIGQUERY-RÁCSPONTOK
# ============================================================
@st.cache_data(ttl=3600)
def load_stations() -> pd.DataFrame:
    columns = [
        "regio", "station_id", "station_name",
        "latitude", "longitude", "elevation_m",
    ]

    data = pd.read_csv(
        STATIONS_FILE,
        dtype={"station_id": "string"},
    )

    missing = sorted(set(columns) - set(data.columns))
    if missing:
        raise ValueError(f"Hiányzó állomásadat-oszlopok: {missing}")

    data = data[columns].rename(
        columns={"regio": "region"}
    ).copy()

    for field in ["latitude", "longitude", "elevation_m"]:
        data[field] = pd.to_numeric(
            data[field], errors="coerce"
        )

    data = data.dropna(
        subset=["latitude", "longitude"]
    )
    data = data.drop_duplicates(subset=["station_id"])

    if len(data) != 12:
        raise ValueError(
            f"12 állomást vártunk, kapott: {len(data)}"
        )

    if (
        not data.latitude.between(-90, 90).all()
        or not data.longitude.between(-180, 180).all()
    ):
        raise ValueError("Érvénytelen állomási koordináták.")

    return data.sort_values(
        ["region", "station_name"]
    ).reset_index(drop=True)


@st.cache_data(ttl=3600)
def load_grid() -> pd.DataFrame:
    client = bigquery.Client(
        project=PROJECT,
        location="EU",
    )

    sql = f"""
        SELECT DISTINCT latitude, longitude
        FROM `{BQ_TABLE}`
        ORDER BY latitude, longitude
    """

    data = client.query(
        sql, location="EU"
    ).to_dataframe(
        create_bqstorage_client=False
    )

    for field in ["latitude", "longitude"]:
        data[field] = pd.to_numeric(
            data[field], errors="coerce"
        )

    data = data.dropna().drop_duplicates().reset_index(
        drop=True
    )

    if len(data) != 50:
        raise ValueError(
            f"50 ERA5-rácspontot vártunk, kapott: {len(data)}"
        )

    return data


def get_bounds(
    stations: pd.DataFrame,
    grid: pd.DataFrame,
) -> tuple:

    latitude = pd.concat([
        stations.latitude,
        grid.latitude,
    ])
    longitude = pd.concat([
        stations.longitude,
        grid.longitude,
    ])

    return (
        (float(latitude.min()), float(longitude.min())),
        (float(latitude.max()), float(longitude.max())),
    )


def get_aoi(
    bounds: tuple,
    padding: float = 0.6,
) -> ee.Geometry:

    (south, west), (north, east) = bounds

    return ee.Geometry.Rectangle([
        west - padding,
        south - padding,
        east + padding,
        north + padding,
    ])


def init_ee() -> None:
    """Cloud Run szolgáltatásfiók; nincs böngészős bejelentkezés."""
    credentials, _ = google.auth.default()

    ee.Initialize(
        credentials,
        project=PROJECT,
    )


# ============================================================
# 3. GOOGLE EARTH ENGINE CSEMPERÉTEGEK
# ============================================================
@st.cache_data(
    ttl=600,
    show_spinner="Sentinel–2 műholdkép előállítása...",
)
def satellite_tiles(bounds: tuple) -> str:
    init_ee()
    aoi = get_aoi(bounds)

    def cloud_filter(image: ee.Image) -> ee.Image:
        scl = image.select("SCL")

        mask = (
            scl.neq(3)
            .And(scl.neq(8))
            .And(scl.neq(9))
            .And(scl.neq(10))
        )

        return image.updateMask(mask)

    image = (
        ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")
        .filterBounds(aoi)
        .filterDate("2025-06-01", "2025-10-01")
        .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 70))
        .map(cloud_filter)
        .median()
        .clip(aoi)
    )

    return image.getMapId({
        "bands": ["B4", "B3", "B2"],
        "min": 150,
        "max": 3500,
        "gamma": 1.2,
    })["tile_fetcher"].url_format


@st.cache_data(
    ttl=600,
    show_spinner="Domborzatárnyékolás előállítása...",
)
def relief_tiles(bounds: tuple) -> str:
    init_ee()

    image = ee.Terrain.hillshade(
        ee.Image("USGS/SRTMGL1_003")
    ).clip(get_aoi(bounds))

    return image.getMapId({
        "min": 0,
        "max": 255,
        "palette": ["000000", "FFFFFF"],
    })["tile_fetcher"].url_format


@st.cache_data(
    ttl=600,
    show_spinner="Havi ERA5-térképréteg számítása...",
)
def climate_tiles(
    metric_name: str,
    year: int,
    month: int,
    bounds: tuple,
) -> str:
    """ERA5 HOURLY: órás hőmérséklet átlag, órás csapadék összege."""

    init_ee()

    start = date(year, month, 1)

    end = (
        date(year + 1, 1, 1)
        if month == 12
        else date(year, month + 1, 1)
    )

    aoi = get_aoi(bounds)
    config = METRICS[metric_name]

    images = (
        ee.ImageCollection("ECMWF/ERA5/HOURLY")
        .filterDate(start.isoformat(), end.isoformat())
        .filterBounds(aoi)
        .select(config["band"])
    )

    if config["band"] == "temperature_2m":
        # Kelvin -> Celsius.
        # Az adott hónap órás hőmérsékleteinek átlaga.
        image = images.mean().subtract(273.15)

    else:
        # Méter -> milliméter.
        # Az ERA5 órás csapadékösszegeinek havi összege.
        image = images.sum().multiply(1000)

    return image.clip(aoi).getMapId({
        "min": config["min"],
        "max": config["max"],
        "palette": config["palette"],
    })["tile_fetcher"].url_format


# ============================================================
# 4. INTERAKTÍV TÉRKÉP ÖSSZEÁLLÍTÁSA
# ============================================================
def build_map(
    stations: pd.DataFrame,
    grid: pd.DataFrame,
    bounds: tuple,
    satellite_url: str | None,
    relief_url: str | None,
    climate_url: str | None,
    selected_metric: str,
    opacity: float,
    show_stations: bool,
    show_grid: bool,
) -> folium.Map:

    m = folium.Map(
        tiles="OpenStreetMap",
        control_scale=True,
    )

    if satellite_url:
        folium.TileLayer(
            tiles=satellite_url,
            attr="Earth Engine / Copernicus Sentinel-2",
            name="Sentinel–2 (2025 nyár)",
            overlay=True,
            show=True,
        ).add_to(m)

    if relief_url:
        folium.TileLayer(
            tiles=relief_url,
            attr="Earth Engine / USGS SRTM",
            name="SRTM domborzatárnyékolás",
            overlay=True,
            show=True,
            opacity=0.45,
        ).add_to(m)

    if climate_url:
        config = METRICS[selected_metric]

        folium.TileLayer(
            tiles=climate_url,
            attr="Earth Engine / ECMWF ERA5 / Copernicus C3S",
            name=selected_metric,
            overlay=True,
            show=True,
            opacity=opacity,
        ).add_to(m)

        LinearColormap(
            colors=[
                "#" + color
                for color in config["palette"]
            ],
            vmin=config["min"],
            vmax=config["max"],
            caption=selected_metric,
        ).add_to(m)

    station_layer = folium.FeatureGroup(
        name="12 meteorológiai állomás",
        show=show_stations,
    )

    for station in stations.itertuples(index=False):
        name = html.escape(str(station.station_name))
        region = html.escape(str(station.region))
        code = html.escape(str(station.station_id))

        elevation = (
            "nincs adat"
            if pd.isna(station.elevation_m)
            else f"{station.elevation_m:.0f} m"
        )

        popup = (
            f"<b>{name}</b><br>"
            f"Állomáskód: {code}<br>"
            f"Régió: {region}<br>"
            f"Magasság: {elevation}<br>"
            f"Koordináta: "
            f"{station.latitude:.5f}, "
            f"{station.longitude:.5f}"
        )

        folium.CircleMarker(
            [station.latitude, station.longitude],
            radius=7,
            color="#b91c1c",
            fill=True,
            fill_color="#ef4444",
            fill_opacity=0.95,
            tooltip=f"{name} ({code})",
            popup=folium.Popup(
                popup,
                max_width=330,
            ),
        ).add_to(station_layer)

    station_layer.add_to(m)

    grid_layer = folium.FeatureGroup(
        name="50 ERA5-rácspont",
        show=show_grid,
    )

    for point in grid.itertuples(index=False):
        label = (
            f"{point.latitude:.4f}° N, "
            f"{point.longitude:.4f}° E"
        )

        folium.CircleMarker(
            [point.latitude, point.longitude],
            radius=4,
            color="#1d4ed8",
            fill=True,
            fill_color="#38bdf8",
            fill_opacity=0.9,
            tooltip=f"ERA5: {label}",
            popup=f"<b>ERA5-rácspont</b><br>{label}",
        ).add_to(grid_layer)

    grid_layer.add_to(m)

    m.fit_bounds(
        bounds,
        padding=(16, 16),
    )

    folium.LayerControl(
        collapsed=False,
    ).add_to(m)

    return m


# ============================================================
# 5. STREAMLIT FELHASZNÁLÓI FELÜLET
# ============================================================
st.title("🛰️ Google Earth Engine – Dolomitok")

st.caption(
    "Sentinel–2 (2025 nyár) • "
    "ERA5 havi térképek (1976–2025) • "
    "12 meteorológiai állomás • "
    "50 ERA5-rácspont"
)

try:
    stations_df = load_stations()
    grid_df = load_grid()

except Exception:
    LOGGER.exception(
        "Állomás- vagy BigQuery-adatok betöltési hibája"
    )

    st.error(
        "Nem sikerült betölteni az állomásokat "
        "vagy az ERA5-rácspontokat."
    )

    st.stop()

bounds = get_bounds(
    stations_df,
    grid_df,
)

st.sidebar.header("🛰️ Műhold- és domborzatrétegek")

show_satellite = st.sidebar.checkbox(
    "Sentinel–2 műholdkép",
    value=True,
)

show_relief = st.sidebar.checkbox(
    "Domborzatárnyékolás (SRTM)",
    value=False,
)

show_stations = st.sidebar.checkbox(
    "Meteorológiai állomások",
    value=True,
)

show_grid = st.sidebar.checkbox(
    "ERA5-rácspontok",
    value=True,
)

st.sidebar.divider()
st.sidebar.header("🌡️🌧️ Meteorológiai réteg")

metric_name = st.sidebar.selectbox(
    "Változó",
    ["Nincs", *METRICS.keys()],
    index=1,
)

year = st.sidebar.slider(
    "Év",
    1976,
    2025,
    2025,
)

month = st.sidebar.selectbox(
    "Hónap",
    list(range(1, 13)),
    index=6,
    format_func=lambda value: MONTH_NAMES[
        value - 1
    ].capitalize(),
)

opacity = st.sidebar.slider(
    "Meteorológiai réteg fedettsége",
    0.20,
    0.95,
    0.55,
    0.05,
)

st.sidebar.caption(
    "A műholdkép mindig 2025 nyári kompozit; "
    "a meteorológiai réteg a kiválasztott hónap "
    "adatait mutatja."
)

sat_url = None
rel_url = None
met_url = None

if show_satellite:
    try:
        sat_url = satellite_tiles(bounds)
    except Exception:
        LOGGER.exception("Sentinel–2 réteg hiba")
        st.warning(
            "A Sentinel–2 műholdréteg most nem érhető el."
        )

if show_relief:
    try:
        rel_url = relief_tiles(bounds)
    except Exception:
        LOGGER.exception("SRTM réteg hiba")
        st.warning(
            "A domborzatárnyékolás most nem érhető el."
        )

if metric_name in METRICS:
    try:
        met_url = climate_tiles(
            metric_name,
            year,
            month,
            bounds,
        )
    except Exception:
        LOGGER.exception(
            "ERA5 meteorológiai réteg hiba"
        )
        st.warning(
            "Az ERA5-réteg nem érhető el. "
            "A részletes ok a Cloud Run naplóban látható."
        )

st.subheader(
    f"{metric_name} – {year}. {MONTH_NAMES[month - 1]}"
    if met_url
    else "Műholdas állomás- és rácsponttérkép"
)

m = build_map(
    stations_df,
    grid_df,
    bounds,
    sat_url,
    rel_url,
    met_url,
    metric_name,
    opacity,
    show_stations,
    show_grid,
)

st_folium(
    m,
    height=690,
    width=None,
    returned_objects=[],
)

st.caption(
    "🔴 Meteorológiai állomások | "
    "🔵 ERA5-rácspontok. "
    "ERA5: ~28 km-es reanalízis-rács; "
    "nem helyi mérőállomási mérés. "
    "A hőmérséklet a havi órás átlag (°C), "
    "a csapadék az órás értékek havi összege (mm)."
)

if met_url:
    st.info(
        "Időben rögzített színskálák: "
        "hőmérséklet −15…30 °C, "
        "csapadék 0…400 mm/hónap. "
        "A szélső értékeken kívül a színek telítődnek. "
        "A műholdképet ne tekintsük a kiválasztott "
        "ERA5-hónap egyidejű felvételének."
    )

c1, c2, c3 = st.columns(3)

c1.metric(
    "Meteorológiai állomások",
    len(stations_df),
)

c2.metric(
    "ERA5-rácspontok",
    len(grid_df),
)

c3.metric(
    "ERA5-réteg",
    "Aktív"
    if met_url
    else (
        "Kikapcsolva"
        if metric_name == "Nincs"
        else "Hiba"
    ),
)

with st.expander("📍 Meteorológiai állomások"):
    st.dataframe(
        stations_df,
        hide_index=True,
        width="stretch",
    )

with st.expander("📋 ERA5-rácspontok"):
    st.dataframe(
        grid_df,
        hide_index=True,
        width="stretch",
    )

st.caption(
    "Adatforrás: ECMWF ERA5 HOURLY / "
    "Copernicus Climate Change Service, "
    "Copernicus Sentinel–2, USGS SRTM és BigQuery. "
    "Contains modified Copernicus Climate Change "
    "Service information (2026). "
    "Az Európai Bizottság és az ECMWF "
    "nem felel az adatok felhasználásáért."
)
