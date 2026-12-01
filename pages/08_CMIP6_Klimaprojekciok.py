
# ============================================================
# DOLOMITES WEATHER - STREAMLIT
# CMIP6 klimaprojekciok, 2027-2031
#
# Adatforras:
# BigQuery Gold - 10 modelles CMIP6 ensemble
#
# SSP2-4.5 es SSP5-8.5 forgatokonyvek
# ============================================================

import pandas as pd
import pydeck as pdk
import plotly.graph_objects as go
import streamlit as st
from dashboard.alpine_theme import style_alpine_plotly
from dashboard.alpine_theme import alpine_section_header
from google.cloud import bigquery


PROJECT_ID = "dolomites-weather-thesis-2026"

TABLE_ID = (
    "dolomites-weather-thesis-2026."
    "weather_dolomites."
    "gold_cmip6_ensemble_2027_2031"
)

SCENARIOS = {
    "SSP2-4.5": "ssp245",
    "SSP5-8.5": "ssp585",
}

METRICS = {
    "Éves átlaghőmérséklet (°C)": (
        "temp_adjusted_mean_c"
    ),
    "Hőmérséklet-változás (°C)": "delta_mean_c",
    "Modellközi szórás (°C)": "temp_model_std_c",
    "Nyers CMIP6-csapadék (mm/év)": (
        "precip_raw_mean_mm"
    ),
}


@st.cache_data(ttl=3600, show_spinner="BigQuery adatok betöltése...")
def load_data():
    """A teljes Gold klimatablazat lekerdezese."""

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
            temp_adjusted_median_c,
            temp_model_std_c,
            temp_model_min_c,
            temp_model_max_c,
            delta_mean_c,
            precip_raw_mean_mm,
            precip_model_std_mm,
            precip_delta_mean_mm
        FROM `{TABLE_ID}`
        ORDER BY scenario, year, grid_id
    """

    rows = client.query(
        query,
        location="EU",
    ).result()

    data = pd.DataFrame(
        [dict(row.items()) for row in rows]
    )

    if len(data) != 500:
        raise ValueError(
            f"500 helyett {len(data)} CMIP6 rekord."
        )

    if data[["scenario", "year", "grid_id"]].duplicated().any():
        raise ValueError("Duplikalt CMIP6 rekord.")

    if set(data["scenario"]) != {"ssp245", "ssp585"}:
        raise ValueError("Hianyzo CMIP6 forgatokonyv.")

    if set(data["year"]) != set(range(2027, 2032)):
        raise ValueError("Hianyzo CMIP6 ev.")

    if data["models"].ne(10).any():
        raise ValueError("Nem mindegyik rekord 10 modellbol all.")

    return data


def map_colors(data, metric, reference_data=None):
    """Folytonos ertekek szinezesenek elokeszitese."""

    result = data.copy()

    values = result[metric].astype(float)

    # Azonos színtartomány minden évre és forgatókönyvre.
    # A kiválasztott 50 rekord színezéséhez a teljes
    # 500 rekordos CMIP6-adatkészlet adja a határokat.
    reference = (
        reference_data
        if reference_data is not None
        else data
    )

    reference_values = reference[metric].astype(float)

    minimum = float(reference_values.min())
    maximum = float(reference_values.max())

    # A hőmérséklet-változás skálája nullaközéppontú.
    if metric == "delta_mean_c":
        limit = max(abs(minimum), abs(maximum), 0.1)
        minimum = -limit
        maximum = limit

    if maximum > minimum:
        normalized = (
            (values - minimum) / (maximum - minimum)
        )
    else:
        normalized = pd.Series(
            0.5,
            index=result.index,
        )

    # Kek -> sarga -> voros skala.
    result["color"] = [
        [
            int(40 + 210 * value),
            int(120 + 70 * (1 - abs(2 * value - 1))),
            int(220 - 185 * value),
            210,
        ]
        for value in normalized
    ]

    result["map_value"] = values.round(3)

    return result


def main():

    alpine_section_header(
        title='Jövőbeli klímaprojekciók',
        eyebrow='CMIP6 · ÉGHAJLATI FORGATÓKÖNYVEK · 2027–2031',
    )

    st.caption(
        "CMIP6 | 10 klímamodell | 50 rácspont | 2027–2031"
    )

    st.info(
        "A megjelenített adatok forgatókönyv-alapú "
        "éghajlati projekciók, nem determinisztikus "
        "éves időjárás-előrejelzések."
    )

    try:
        data = load_data()

    except Exception as error:
        st.error(
            "Nem sikerült betölteni a BigQuery-adatokat."
        )
        st.exception(error)
        st.stop()

    left, middle, right = st.columns(3)

    with left:
        scenario_label = st.selectbox(
            "Forgatókönyv",
            options=list(SCENARIOS),
        )

    with middle:
        year = st.selectbox(
            "Vizsgált év",
            options=list(range(2027, 2032)),
        )

    with right:
        metric_label = st.selectbox(
            "Térképen megjelenített mutató",
            options=list(METRICS),
        )

    scenario = SCENARIOS[scenario_label]
    metric = METRICS[metric_label]

    selected = data.loc[
        (data["scenario"] == scenario)
        & (data["year"] == year)
    ].copy()

    if len(selected) != 50:
        st.error("Hiányos a kiválasztott évi adatkészlet.")
        st.stop()

    st.subheader(f"{scenario_label} – {year}")

    c1, c2, c3 = st.columns(3)

    c1.metric(
        "Átlaghőmérséklet",
        f"{selected['temp_adjusted_mean_c'].mean():.2f} °C",
    )

    c2.metric(
        "Historikus referenciához viszonyított változás",
        f"{selected['delta_mean_c'].mean():+.2f} °C",
    )

    c3.metric(
        "Átlagos modellközi szórás",
        f"{selected['temp_model_std_c'].mean():.2f} °C",
    )

    st.subheader("Térbeli eloszlás")

    colored = map_colors(
        selected,
        metric,
        reference_data=data,
    )

    layer = pdk.Layer(
        "ScatterplotLayer",
        data=colored,
        get_position="[longitude, latitude]",
        get_fill_color="color",
        get_radius=6500,
        radius_min_pixels=5,
        radius_max_pixels=14,
        pickable=True,
        opacity=0.85,
    )

    view = pdk.ViewState(
        latitude=float(selected["latitude"].mean()),
        longitude=float(selected["longitude"].mean()),
        zoom=7.5,
        pitch=0,
    )

    deck = pdk.Deck(
        layers=[layer],
        initial_view_state=view,
        tooltip={
            "html": (
                "<b>Rácspont:</b> {grid_id}"
                "<br/><b>Érték:</b> {map_value}"
            )
        },
        map_style=None,
    )

    st.pydeck_chart(deck, width="stretch")

    st.caption(
        "A színskála a 2027–2031 közötti összes év "
        "és mindkét SSP-forgatókönyv adataira "
        "egységesen van beállítva. "
        "Az azonos mutatóval készült térképek "
        "színei így közvetlenül összehasonlíthatók."
    )

    st.subheader("Éves hőmérsékleti projekciók")

    yearly = (
        data.groupby(
            ["scenario", "year"],
            as_index=False,
        )["temp_adjusted_mean_c"]
        .mean()
    )

    chart_data = yearly.pivot(
        index="year",
        columns="scenario",
        values="temp_adjusted_mean_c",
    ).rename(
        columns={
            "ssp245": "SSP2-4.5",
            "ssp585": "SSP5-8.5",
        }
    )

    figure = go.Figure()

    for scenario_name, color in [
        ("SSP2-4.5", "#59D5C7"),
        ("SSP5-8.5", "#E8BD78"),
    ]:
        figure.add_trace(
            go.Scatter(
                x=chart_data.index,
                y=chart_data[scenario_name],
                mode="lines+markers",
                name=scenario_name,
                line=dict(
                    color=color,
                    width=3,
                ),
                marker=dict(
                    size=9,
                    color=color,
                    line=dict(
                        color="#0C1D2B",
                        width=1.5,
                    ),
                ),
                hovertemplate=(
                    "%{x}. év<br>"
                    "%{y:.3f} °C"
                    "<extra>%{fullData.name}</extra>"
                ),
            )
        )

    figure.update_layout(
        height=390,
        hovermode="x unified",
        margin=dict(
            l=25,
            r=20,
            t=25,
            b=30,
        ),
        xaxis=dict(
            title="Év",
            dtick=1,
        ),
        yaxis=dict(
            title="Éves átlaghőmérséklet (°C)",
            ticksuffix=" °C",
        ),
        legend=dict(
            orientation="h",
            x=0,
            y=1.12,
        ),
    )

    st.plotly_chart(
        style_alpine_plotly(figure),
        width="stretch",
    )

    st.subheader("A kiválasztott év rácspontjai")

    st.dataframe(
        selected[
            [
                "grid_id",
                "temp_adjusted_mean_c",
                "delta_mean_c",
                "temp_model_std_c",
                "precip_raw_mean_mm",
            ]
        ].rename(
            columns={
                "grid_id": "Rácspont",
                "temp_adjusted_mean_c": "Hőmérséklet (°C)",
                "delta_mean_c": "Változás (°C)",
                "temp_model_std_c": "Modellközi szórás (°C)",
                "precip_raw_mean_mm": "Nyers csapadék (mm)",
            }
        ),
        hide_index=True,
        width="stretch",
    )

    st.warning(
        "A hőmérsékleti projekció ERA5-referenciához "
        "igazított CMIP6-eredmény. A csapadékadat "
        "nyers CMIP6 ensemble-átlag. A modellközi "
        "szórás nem statisztikai konfidenciaintervallum."
    )

    st.caption(
        "Adatforrás: NASA NEX-GDDP-CMIP6, "
        "ERA5; feldolgozás: Google Earth Engine, "
        "BigQuery és Python."
    )


if __name__ == "__main__":
    main()
