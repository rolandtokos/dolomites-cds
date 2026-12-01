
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
from dashboard.alpine_theme import alpine_section_header
from branca.colormap import LinearColormap
from google.cloud import bigquery
from streamlit_folium import st_folium
from dashboard.cmip6_overlay import (
    add_cmip6_layer,
    cmip6_sidebar,
    load_cmip6_data,
)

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
    cmip6_data: pd.DataFrame | None = None,
    cmip6_settings: tuple[str, int, str] | None = None,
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

    if cmip6_data is not None and cmip6_settings is not None:
        add_cmip6_layer(m, cmip6_data, *cmip6_settings)

    # Az iframe-en belüli Leaflet-vezérlők alpesi stílusa.
    m.get_root().header.add_child(
        folium.Element(
            """
            <style>
                .legend.leaflet-control {
                    background: rgba(10, 28, 40, 0.94);
                    border: 1px solid rgba(98, 221, 208, 0.38);
                    border-radius: 12px;
                    padding: 10px 12px 8px;
                    box-shadow: 0 8px 26px rgba(0,0,0,0.28);
                }

                /* A színskála és a felirat külön sorba kerül. */
                .legend.leaflet-control svg {
                    height: 68px !important;
                    overflow: visible;
                }

                .legend.leaflet-control svg g.key rect {
                    height: 10px !important;
                }

                .legend.leaflet-control svg text {
                    fill: #f0f7f8 !important;
                    font-family: Arial, sans-serif;
                }

                .legend.leaflet-control svg .caption {
                    transform: translateY(15px);
                    font-size: 12px;
                    font-weight: 600;
                }

                .leaflet-control-layers {
                    border-radius: 10px !important;
                    border: 1px solid #47707a !important;
                    box-shadow: 0 5px 18px rgba(0,0,0,0.25);
                }

                .leaflet-control-layers-expanded {
                    background: #102837 !important;
                    color: #edf6f6 !important;
                    padding: 12px 14px !important;
                }

                .leaflet-control-layers-expanded label {
                    color: #edf6f6 !important;
                }

                .leaflet-control-zoom a {
                    background: #102837 !important;
                    color: #edf6f6 !important;
                    border-color: #355665 !important;
                }

                .leaflet-control-zoom a:hover {
                    background: #215162 !important;
                }
            </style>
            """
        )
    )

    folium.LayerControl(
        collapsed=True,
        position="topleft",
    ).add_to(m)

    return m


# ============================================================
# 5. STREAMLIT FELHASZNÁLÓI FELÜLET
# ============================================================
alpine_section_header(
    title='Műholdas és klímatérkép',
    eyebrow='GOOGLE EARTH ENGINE · ERA5 · CMIP6',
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

st.sidebar.divider()
st.sidebar.header("🗺️ Meteorológiai nézet")

data_mode = st.sidebar.radio(
    "Adatforrás",
    [
        "ERA5 historikus (1976–2025)",
        "CMIP6 projekció (2027–2031)",
    ],
    key="gee_data_mode",
)

# A rácspontok megjelenítését nézetenként tároljuk.
# A felhasználó mindkét nézetben felülbírálhatja
# az alapértelmezett láthatóságot.

is_era5_view = data_mode.startswith("ERA5")

grid_state_key = (
    "gee_show_grid_era5"
    if is_era5_view
    else "gee_show_grid_cmip6"
)

show_grid = st.sidebar.checkbox(
    "ERA5-rácspontok",
    value=is_era5_view,
    key=grid_state_key,
)

# Alapértékek a közös térképépítő számára.
metric_name = "Nincs"
year = 2025
month = 7
opacity = 0.55
cmip6_settings = None

if data_mode.startswith("ERA5"):
    st.sidebar.subheader("ERA5 meteorológiai adatok")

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
        "A meteorológiai réteg historikus havi ERA5-adat. "
        "A Sentinel–2 háttér 2025 nyári kompozit."
    )

else:
    cmip6_settings = cmip6_sidebar(
        show_toggle=False
    )

# A főoldali alcím az aktív meteorológiai nézetet követi.

if is_era5_view:
    st.caption(
        "HISTORIKUS KLÍMA • "
        "ERA5 1976–2025 • "
        "50 meteorológiai rácspont • "
        "12 referenciaállomás • "
        "Sentinel–2 műholdas háttér (2025)"
    )
else:
    st.caption(
        "JÖVŐBELI ÉGHAJLATI FORGATÓKÖNYVEK • "
        "CMIP6 2027–2031 • "
        "10 klímamodell • "
        "50 rácspont • "
        "Sentinel–2 műholdas háttér (2025)"
    )

cmip6_data = None

if cmip6_settings is not None:
    try:
        cmip6_data = load_cmip6_data()
    except Exception:
        LOGGER.exception('CMIP6 BigQuery adatbetöltési hiba')
        st.error('A CMIP6 réteg most nem érhető el.')
        cmip6_settings = None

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

if cmip6_settings is not None and cmip6_data is not None:
    scenario, projection_year, projection_metric = cmip6_settings

    scenario_label = {
        "ssp245": "SSP2-4.5",
        "ssp585": "SSP5-8.5",
    }[scenario]

    st.subheader(
        f"CMIP6 · {scenario_label} · {projection_year} – "
        f"{projection_metric}"
    )

elif met_url:
    st.subheader(
        f"ERA5 · {metric_name} – "
        f"{year}. {MONTH_NAMES[month - 1]}"
    )

else:
    st.subheader("Műholdas állomás- és rácsponttérkép")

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
    cmip6_data,
    cmip6_settings,
)

st_folium(
    m,
    height=690,
    width=None,
    returned_objects=[],
)

# ============================================================
# TÉRKÉP ALATTI INFORMÁCIÓK
# ============================================================

if cmip6_settings is not None and cmip6_data is not None:

    scenario, projection_year, projection_metric = (
        cmip6_settings
    )

    selected_projection = cmip6_data.loc[
        (cmip6_data["scenario"] == scenario)
        & (cmip6_data["year"] == projection_year)
    ]

    if len(selected_projection) != 50:
        st.error(
            "A kiválasztott CMIP6-projekció hiányos."
        )
        st.stop()

    mean_temperature = (
        selected_projection["temp_adjusted_mean_c"].mean()
    )

    mean_change = (
        selected_projection["delta_mean_c"].mean()
    )

    mean_spread = (
        selected_projection["temp_model_std_c"].mean()
    )

    c1, c2, c3 = st.columns(3)

    c1.metric(
        "Éves átlaghőmérséklet",
        f"{mean_temperature:.2f} °C",
    )

    c2.metric(
        "Historikus referenciához viszonyított változás",
        f"{mean_change:+.2f} °C",
    )

    c3.metric(
        "Átlagos modellközi szórás",
        f"{mean_spread:.2f} °C",
    )

    st.caption(
        "10 klímamodell · 50 rácspont · "
        "ERA5-höz igazított hőmérséklet · "
        "1995–2014-es referencia-időszak."
    )

    st.info(
        "A térképen forgatókönyv-alapú "
        "éghajlati projekció látható, "
        "nem az adott év időjárásának pontos előrejelzése. "
        "A modellközi szórás nem konfidenciaintervallum. "
        "A nyers CMIP6-csapadékadatok nem "
        "ERA5-korrigáltak."
    )

else:

    st.caption(
        "🔴 Meteorológiai állomások | "
        "🔵 ERA5-rácspontok. "
        "ERA5: körülbelül 28 km-es reanalízis-rács; "
        "nem helyi mérőállomási mérés."
    )

    if met_url:
        st.info(
            "ERA5 historikus havi adatok. "
            "Hőmérsékleti színskála: −15…30 °C; "
            "csapadék: 0…400 mm/hónap. "
            "A Sentinel–2 műholdkép 2025 nyári "
            "kompozit, nem a kiválasztott ERA5-hónap "
            "egyidejű felvétele."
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

# ============================================================
# ADATTÁBLÁK ÉS ADATFORRÁSOK
# ============================================================

if cmip6_settings is not None and cmip6_data is not None:

    scenario, projection_year, projection_metric = (
        cmip6_settings
    )

    st.subheader("📊 CMIP6 – részletes rácsponti adatok")

    st.caption(
        "A kiválasztott forgatókönyv és év "
        "mind az 50 rácspontjának eredménye."
    )

    projection_table = selected_projection[
        [
            "grid_id",
            "latitude",
            "longitude",
            "temp_adjusted_mean_c",
            "delta_mean_c",
            "temp_model_std_c",
            "precip_raw_mean_mm",
        ]
    ].copy()

    projection_table = projection_table.rename(
        columns={
            "grid_id": "Rácspont",
            "latitude": "Szélesség",
            "longitude": "Hosszúság",
            "temp_adjusted_mean_c": "Hőmérséklet (°C)",
            "delta_mean_c": "Változás (°C)",
            "temp_model_std_c": "Modellközi szórás (°C)",
            "precip_raw_mean_mm": "Nyers csapadék (mm/év)",
        }
    )

    st.dataframe(
        projection_table,
        hide_index=True,
        width="stretch",
    )

    st.download_button(
        label="📥 CMIP6 adatok letöltése (CSV)",
        data=projection_table.to_csv(
            index=False
        ).encode("utf-8-sig"),
        file_name=(
            f"dolomites_cmip6_"
            f"{scenario}_{projection_year}.csv"
        ),
        mime="text/csv",
        key="download_cmip6_projection",
    )

    st.caption(
        "A hőmérsékletek ERA5-referenciához igazított "
        "CMIP6-projekciók. A csapadékértékek nyers "
        "CMIP6-modellátlagok, nem ERA5-korrigált adatok."
    )

    with st.expander("📍 Referencia meteorológiai állomások"):
        st.dataframe(
            stations_df,
            hide_index=True,
            width="stretch",
        )

    with st.expander("📋 Historikus ERA5-rácspontok"):
        st.dataframe(
            grid_df,
            hide_index=True,
            width="stretch",
        )

    st.caption(
        "Adatforrások: NASA NEX-GDDP-CMIP6, "
        "ECMWF ERA5 / Copernicus Climate Change Service, "
        "Google Earth Engine, Copernicus Sentinel–2, "
        "USGS SRTM. A projekciók 10 klímamodell "
        "együttes feldolgozásából származnak. "
        "Contains modified Copernicus Climate Change "
        "Service information (2026)."
    )

else:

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
