"""
Dolomites Weather – ERA5 térképes elemzés.

50 rácspont, 1976–2025.
Forrás: BigQuery éves Gold tábla.
"""

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from dashboard.alpine_theme import style_alpine_plotly
from dashboard.alpine_theme import alpine_section_header

from google.cloud import bigquery


# ============================================================
# 1. KONFIGURÁCIÓ
# ============================================================

PROJECT = "dolomites-weather-thesis-2026"
DATASET = "weather_dolomites"
TABLE = "gold_era5_annual_grid_1976_2025"

TABLE_ID = f"{PROJECT}.{DATASET}.{TABLE}"



# ============================================================
# 2. ADATBETÖLTÉS
# ============================================================

@st.cache_data(ttl=3600)
def load_data():

    client = bigquery.Client(
        project=PROJECT,
        location="EU",
    )

    query = f"""
        SELECT
            year,
            latitude,
            longitude,
            mean_temp_c,
            total_precipitation_mm
        FROM `{TABLE_ID}`
        ORDER BY year, latitude, longitude
    """

    df = client.query(
        query,
        location="EU",
    ).to_dataframe(
        create_bqstorage_client=False
    )

    if len(df) != 2500:
        raise ValueError(
            f"2500 rekordot vártunk, kapott: {len(df)}"
        )

    if df.isna().any().any():
        raise ValueError(
            "Hiányzó érték van az éves táblában."
        )

    if df.duplicated(
        ["year", "latitude", "longitude"]
    ).any():
        raise ValueError(
            "Duplikált év/rácspont rekord."
        )

    if sorted(df["year"].unique()) != list(
        range(1976, 2026)
    ):
        raise ValueError(
            "Hiányos az 50 éves adatsor."
        )

    if df.groupby("year").size().ne(50).any():
        raise ValueError(
            "Valamelyik évben nem 50 rácspont szerepel."
        )

    return df


def hu(value, decimals=2):
    return (
        f"{value:,.{decimals}f}"
        .replace(",", " ")
        .replace(".", ",")
    )


# ============================================================
# 3. OLDAL
# ============================================================

alpine_section_header(
    title='Történeti éghajlati térkép',
    eyebrow='ERA5 · TÖRTÉNETI ÉGHAJLAT · 1976–2025',
)

st.caption(
    "50 ERA5-rácspont • 1976–2025 • Google BigQuery"
)

try:
    df = load_data()

except Exception as error:
    st.error("Nem sikerült betölteni a BigQuery-adatokat.")
    st.exception(error)
    st.stop()


# ============================================================
# 4. SZŰRŐK
# ============================================================

st.sidebar.header("Térképi beállítások")

year = st.sidebar.slider(
    "Vizsgált év",
    min_value=1976,
    max_value=2025,
    value=2025,
)

metric_name = st.sidebar.selectbox(
    "Megjelenített változó",
    [
        "Éves átlaghőmérséklet",
        "Éves csapadékösszeg",
    ],
)

METRICS = {
    "Éves átlaghőmérséklet": {
        "column": "mean_temp_c",
        "unit": "°C",
        "colors": "RdYlBu_r",
    },
    "Éves csapadékösszeg": {
        "column": "total_precipitation_mm",
        "unit": "mm",
        "colors": "Blues",
    },
}

config = METRICS[metric_name]

column = config["column"]
unit = config["unit"]

year_data = df.loc[
    df["year"] == year
].copy()

year_data["point_label"] = year_data.apply(
    lambda row: (
        f"{row['latitude']:.2f}° N, "
        f"{row['longitude']:.2f}° E"
    ),
    axis=1,
)


# ============================================================
# 5. ÁTLAGOS MUTATÓK
# ============================================================

mean_value = float(year_data[column].mean())
min_value = float(year_data[column].min())
max_value = float(year_data[column].max())

c1, c2, c3, c4 = st.columns(4)

c1.metric(
    "Vizsgált év",
    str(year),
)

c2.metric(
    "Rácspontok",
    str(len(year_data)),
)

c3.metric(
    f"Területi átlag ({unit})",
    hu(mean_value),
)

c4.metric(
    f"Rácsponti értéktartomány ({unit})",
    f"{hu(min_value, 1)} – {hu(max_value, 1)}",
)


# ============================================================
# 6. INTERAKTÍV FÖLDRAJZI TÉRKÉP
# ============================================================

st.subheader(
    f"{metric_name} – {year}"
)

st.caption(
    "A körök az ERA5-rácspontokat jelölik. "
    "A színezés a kiválasztott változót mutatja. "
    "A színskála azonos marad az évek váltásakor."
)

figure = px.scatter_map(
    year_data,
    lat="latitude",
    lon="longitude",
    color=column,
    hover_name="point_label",
    hover_data={
        "latitude": ":.2f",
        "longitude": ":.2f",
        column: ":.2f",
    },
    color_continuous_scale=config["colors"],
    range_color=[
        float(df[column].min()),
        float(df[column].max()),
    ],
    center={
        "lat": float(year_data["latitude"].mean()),
        "lon": float(year_data["longitude"].mean()),
    },
    zoom=6,
    map_style="open-street-map",
    height=600,
)

figure.update_traces(
    marker={
        "size": 15,
        "opacity": 0.9,
    }
)

figure.update_layout(
    margin=dict(l=0, r=0, t=0, b=0),
    coloraxis_colorbar=dict(
        title=unit
    ),
)

st.plotly_chart(
    figure,
    width="stretch",
    config={"scrollZoom": True},
)

st.caption(
    "Az alaptérkép internetkapcsolatot igényel. "
    "Az ERA5-rácspontok modelladatok, "
    "nem meteorológiai mérőállomások."
)


# ============================================================
# 7. RÁCSPONT KIVÁLASZTÁSA
# ============================================================

st.divider()

st.subheader("📈 Egy kiválasztott rácspont története")

points = (
    df[["latitude", "longitude"]]
    .drop_duplicates()
    .sort_values(["latitude", "longitude"])
)

point_options = {}

for row in points.itertuples(index=False):

    label = (
        f"{row.latitude:.2f}° N, "
        f"{row.longitude:.2f}° E"
    )

    point_options[label] = (
        row.latitude,
        row.longitude,
    )

selected_label = st.selectbox(
    "Rácspont kiválasztása",
    list(point_options.keys()),
)

lat, lon = point_options[selected_label]

point_history = df.loc[
    (df["latitude"] == lat)
    & (df["longitude"] == lon)
].sort_values("year")

regional_history = (
    df.groupby("year", as_index=False)[column]
    .mean()
    .sort_values("year")
)

comparison = go.Figure()

comparison.add_trace(
    go.Scatter(
        x=point_history["year"],
        y=point_history[column],
        mode="lines+markers",
        name="Kiválasztott rácspont",
    )
)

comparison.add_trace(
    go.Scatter(
        x=regional_history["year"],
        y=regional_history[column],
        mode="lines",
        line=dict(dash="dash"),
        name="50 rácspont átlaga",
    )
)

comparison.update_layout(
    title=f"{metric_name} – {selected_label}",
    xaxis_title="Év",
    yaxis_title=unit,
    height=440,
    hovermode="x unified",
)

st.plotly_chart(
    style_alpine_plotly(comparison),
    width="stretch",
)

st.caption(
    "Az idősor a teljes 1976–2025 közötti "
    "időszakot mutatja. A szaggatott vonal "
    "az 50 rácspont egyszerű átlaga."
)


# ============================================================
# 8. ADATTÁBLA ÉS EXPORT
# ============================================================

with st.expander("📋 Az adott év rácsponti adatai"):

    st.dataframe(
        year_data[
            [
                "latitude",
                "longitude",
                "mean_temp_c",
                "total_precipitation_mm",
            ]
        ].round(3),
        hide_index=True,
        width="stretch",
    )

    st.download_button(
        "📥 Éves rácsponti adatok letöltése",
        data=year_data[
            [
                "year",
                "latitude",
                "longitude",
                "mean_temp_c",
                "total_precipitation_mm",
            ]
        ].to_csv(index=False).encode("utf-8-sig"),
        file_name=f"era5_grid_{year}.csv",
        mime="text/csv",
    )

st.divider()

st.caption(
    f"BigQuery-adatforrás: {TABLE_ID}. "
    "A megjelenítés a vizsgált ERA5-mintaterület "
    "rácspontjaira vonatkozik."
)