
"""CMIP6 klímaprojekciók megjelenítése a közös Folium-térképen."""

import html

import folium
import pandas as pd
import streamlit as st
from branca.colormap import LinearColormap
from google.cloud import bigquery


PROJECT_ID = "dolomites-weather-thesis-2026"
TABLE_ID = (
    f"{PROJECT_ID}.weather_dolomites."
    "gold_cmip6_ensemble_2027_2031"
)

SCENARIOS = {
    "SSP2-4.5": "ssp245",
    "SSP5-8.5": "ssp585",
}

METRICS = {
    "Éves átlaghőmérséklet": {
        "column": "temp_adjusted_mean_c",
        "unit": "°C",
        "colors": [
            "#2563eb",
            "#38bdf8",
            "#facc15",
            "#dc2626",
        ],
    },
    "Hőmérséklet-változás": {
        "column": "delta_mean_c",
        "unit": "°C",
        "colors": [
            "#2563eb",
            "#f8fafc",
            "#dc2626",
        ],
    },
    "Modellközi szórás": {
        "column": "temp_model_std_c",
        "unit": "°C",
        "colors": [
            "#dbeafe",
            "#0284c7",
            "#082f49",
        ],
    },
    "Nyers CMIP6-csapadék": {
        "column": "precip_raw_mean_mm",
        "unit": "mm/év",
        "colors": [
            "#fef3c7",
            "#38bdf8",
            "#1e3a8a",
        ],
    },
}


@st.cache_data(ttl=3600, show_spinner="CMIP6-adatok betöltése...")
def load_cmip6_data() -> pd.DataFrame:
    """A Gold ensemble-adatkészlet lekérdezése és ellenőrzése."""

    client = bigquery.Client(project=PROJECT_ID)

    query = f"""
        SELECT
            scenario,
            year,
            grid_id,
            latitude,
            longitude,
            models,
            temp_adjusted_mean_c,
            delta_mean_c,
            temp_model_std_c,
            precip_raw_mean_mm
        FROM `{TABLE_ID}`
        ORDER BY scenario, year, grid_id
    """

    rows = client.query(query, location="EU").result()

    data = pd.DataFrame(
        [dict(row.items()) for row in rows]
    )

    if len(data) != 500:
        raise ValueError(
            f"Hiányos CMIP6-adatkészlet: {len(data)} / 500 rekord."
        )

    if set(data["scenario"]) != set(SCENARIOS.values()):
        raise ValueError("Hiányzó CMIP6-forgatókönyv.")

    if set(data["year"]) != set(range(2027, 2032)):
        raise ValueError("Hiányzó CMIP6-projekciós év.")

    if data.duplicated(
        ["scenario", "year", "grid_id"]
    ).any():
        raise ValueError("Duplikált CMIP6-rácspont.")

    if not data["models"].eq(10).all():
        raise ValueError("Nem minden rekord tíz modellt tartalmaz.")

    counts = data.groupby(["scenario", "year"])["grid_id"].nunique()

    if len(counts) != 10 or not counts.eq(50).all():
        raise ValueError("Hiányos éves rácspont-lefedettség.")

    numeric_columns = [
        "latitude",
        "longitude",
        "temp_adjusted_mean_c",
        "delta_mean_c",
        "temp_model_std_c",
        "precip_raw_mean_mm",
    ]

    data[numeric_columns] = data[numeric_columns].apply(
        pd.to_numeric,
        errors="raise",
    )

    if not data[numeric_columns].notna().all().all():
        raise ValueError("Hiányzó numerikus CMIP6-adat.")

    import numpy as np

    if not np.isfinite(
        data[numeric_columns].to_numpy(dtype=float)
    ).all():
        raise ValueError("Nem véges CMIP6-adat.")

    return data


def cmip6_sidebar(*, show_toggle: bool = True) -> tuple[str, int, str] | None:
    """A közös térkép CMIP6-beállításai."""

    st.sidebar.divider()
    st.sidebar.header("🌍 CMIP6 klímaprojekciók")

    if show_toggle:
        enabled = st.sidebar.checkbox(
            "CMIP6-réteg megjelenítése",
            value=False,
            key="gee_cmip6_enabled",
        )

        if not enabled:
            return None

    scenario_label = st.sidebar.selectbox(
        "Kibocsátási forgatókönyv",
        list(SCENARIOS),
        key="gee_cmip6_scenario",
    )

    year = st.sidebar.selectbox(
        "Projekció éve",
        list(range(2027, 2032)),
        key="gee_cmip6_year",
    )

    metric_label = st.sidebar.selectbox(
        "Megjelenített mutató",
        list(METRICS),
        key="gee_cmip6_metric",
    )

    st.sidebar.caption(
        "10 CMIP6-modell · 50 rácspont · "
        "ERA5-höz igazított hőmérsékletek"
    )

    if metric_label == "Nyers CMIP6-csapadék":
        st.sidebar.warning(
            "A csapadékértékek nem ERA5-korrigáltak."
        )

    return SCENARIOS[scenario_label], year, metric_label


def add_cmip6_layer(
    map_object: folium.Map,
    data: pd.DataFrame,
    scenario: str,
    year: int,
    metric_label: str,
) -> None:
    """A kiválasztott CMIP6-adatok hozzáadása a térképhez."""

    if scenario not in SCENARIOS.values():
        raise ValueError("Ismeretlen CMIP6-forgatókönyv.")

    if year not in range(2027, 2032):
        raise ValueError("Érvénytelen projekciós év.")

    if metric_label not in METRICS:
        raise ValueError("Ismeretlen klimatológiai mutató.")

    config = METRICS[metric_label]
    column = config["column"]
    unit = config["unit"]

    selection = data.loc[
        (data["scenario"] == scenario)
        & (data["year"] == year)
    ]

    if len(selection) != 50:
        raise ValueError("A kiválasztott CMIP6-réteg hiányos.")

    # Azonos színskála az összes évre és forgatókönyvre.
    minimum = float(data[column].min())
    maximum = float(data[column].max())

    # A változásnál a nulla legyen a divergens skála közepe.
    if column == "delta_mean_c":
        limit = max(abs(minimum), abs(maximum), 0.1)
        minimum, maximum = -limit, limit

    if minimum == maximum:
        minimum -= 0.5
        maximum += 0.5

    palette = LinearColormap(
        colors=config["colors"],
        vmin=minimum,
        vmax=maximum,
        caption=f"CMIP6 – {metric_label} ({unit})",
    )

    # Kompakt jelmagyarázat a sötét térképi stílushoz.
    palette.width = 360
    palette.height = 40
    palette.text_color = "#F0F7F8"

    layer = folium.FeatureGroup(
        name=f"CMIP6 {scenario.upper()} – {year}",
        show=True,
    )

    for point in selection.itertuples(index=False):
        value = float(getattr(point, column))
        color = palette(value)

        grid_id = html.escape(str(point.grid_id))

        popup = (
            f"<b>CMIP6-projekció – {year}</b><br>"
            f"Forgatókönyv: {scenario.upper()}<br>"
            f"Rácspont: {grid_id}<br>"
            f"{html.escape(metric_label)}: {value:.3f} {unit}<br>"
            f"Átlaghőmérséklet: "
            f"{point.temp_adjusted_mean_c:.3f} °C<br>"
            f"Változás: {point.delta_mean_c:+.3f} °C<br>"
            f"Modellközi szórás: "
            f"{point.temp_model_std_c:.3f} °C<br>"
            f"Modellek száma: {point.models}"
        )

        folium.CircleMarker(
            location=[
                float(point.latitude),
                float(point.longitude),
            ],
            radius=7,
            color="#0f172a",
            weight=1,
            fill=True,
            fill_color=color,
            fill_opacity=0.92,
            tooltip=f"{grid_id}: {value:.2f} {unit}",
            popup=folium.Popup(popup, max_width=350),
        ).add_to(layer)

    layer.add_to(map_object)
    palette.add_to(map_object)
