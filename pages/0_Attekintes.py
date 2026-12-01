"""
Dolomites Weather – első Streamlit dashboard
ERA5 történeti klímaadatok, 1976–2025.
"""

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from dashboard.alpine_theme import style_alpine_plotly

from google.cloud import bigquery
from dashboard.alpine_theme import alpine_hero


# ============================================================
# 1. KONFIGURÁCIÓ
# ============================================================

PROJECT_ID = "dolomites-weather-thesis-2026"
DATASET = "weather_dolomites"
TABLE = "gold_era5_annual_grid_1976_2025"

LOCATION = "EU"

FIRST_YEAR = 1976
LAST_YEAR = 2025




# ============================================================
# 2. BIGQUERY-ADATOK BETÖLTÉSE
# ============================================================

@st.cache_data(
    ttl=3600,
    show_spinner="Éves ERA5-adatok lekérése a BigQueryből...",
)
def load_annual_data() -> pd.DataFrame:
    """
    Egyszer lekéri az 50 év × 50 rácspont adatait,
    majd gyorsítótárazza az eredményt.
    """

    sql = f"""
        SELECT
            year,
            latitude,
            longitude,
            mean_temp_c,
            total_precipitation_mm

        FROM `{PROJECT_ID}.{DATASET}.{TABLE}`

        WHERE year BETWEEN {FIRST_YEAR} AND {LAST_YEAR}

        ORDER BY
            year,
            latitude,
            longitude
    """

    client = bigquery.Client(
        project=PROJECT_ID,
        location=LOCATION,
    )

    data = client.query(
        sql,
        location=LOCATION,
    ).to_dataframe(
        create_bqstorage_client=False
    )

    expected = {
        "year",
        "latitude",
        "longitude",
        "mean_temp_c",
        "total_precipitation_mm",
    }

    if not expected.issubset(data.columns):
        raise ValueError(
            f"Hiányzó oszlopok: {expected - set(data.columns)}"
        )

    if data[list(expected)].isna().any().any():
        raise ValueError(
            "Hiányzó érték található az éves BigQuery-adatokban."
        )

    data["year"] = data["year"].astype(int)

    if sorted(data["year"].unique().tolist()) != list(
        range(FIRST_YEAR, LAST_YEAR + 1)
    ):
        raise ValueError(
            "Nem teljes az 1976–2025 közötti éves idősor."
        )

    if data.groupby("year").size().ne(50).any():
        raise ValueError(
            "Nem minden évhez tartozik pontosan 50 rácspont."
        )

    if data.duplicated(
        ["year", "latitude", "longitude"]
    ).any():
        raise ValueError(
            "Duplikált év/rácspont rekord található."
        )

    return data


# ============================================================
# 3. ÉVES AGGREGÁCIÓ
# ============================================================

def aggregate_yearly(
    data: pd.DataFrame,
) -> pd.DataFrame:
    """
    Kiszámítja az éves mutatókat.

    A területi nézetben az 50 rácspont egyenlő
    súlyú átlagát használjuk.

    Egyedi rácspont esetén annak saját
    éves értékeit jelenítjük meg.
    """

    return (
        data.groupby(
            "year",
            as_index=False,
        )
        .agg(
            mean_temp_c=(
                "mean_temp_c",
                "mean",
            ),
            precipitation_mm=(
                "total_precipitation_mm",
                "mean",
            ),
        )
        .sort_values("year")
    )


def format_hu(
    value: float,
    digits: int = 2,
) -> str:
    """Magyar tizedesvesszős számformázás."""

    return f"{value:.{digits}f}".replace(".", ",")


# ============================================================
# 4. INTERAKTÍV PLOTLY-GRAFIKON
# ============================================================

def plot_yearly(
    data: pd.DataFrame,
    column: str,
    title: str,
    unit: str,
    baseline: float,
) -> go.Figure:

    fig = go.Figure()

    fig.add_trace(
        go.Scatter(
            x=data["year"],
            y=data[column],
            mode="lines+markers",
            name="Éves érték",
            hovertemplate=(
                f"Év: %{{x}}"
                f"<br>Érték: %{{y:.2f}} {unit}"
                "<extra></extra>"
            ),
        )
    )

    fig.add_hline(
        y=baseline,
        line_dash="dash",
        line_color="gray",
        annotation_text="1991–2020 referenciaátlag",
        annotation_position="top left",
    )

    fig.update_layout(
        title=title,
        xaxis_title="Év",
        yaxis_title=unit,
        height=415,
        margin=dict(
            l=20,
            r=20,
            t=65,
            b=20,
        ),
        hovermode="x unified",
    )

    fig.update_xaxes(
        dtick=5,
    )

    return fig


# ============================================================
# 5. ALKALMAZÁS FEJLÉCE
# ============================================================

alpine_hero(
    title="Dolomitok – Éghajlati Obszervatórium",
    description=(
        "Ötven év meteorológiai adatai, műholdas "
        "megfigyelések és jövőbeli éghajlati "
        "projekciók egyetlen alpesi kutatóplatformon."
    ),
    eyebrow="ALPESI ÉGHAJLATKUTATÁS",
    tag="ERA5 1976–2025 · CMIP6 2027–2031 · GOOGLE CLOUD",
)


# ============================================================
# 6. ADATOK LEKÉRÉSE
# ============================================================

try:
    raw = load_annual_data()

except Exception as error:

    st.error(
        "Nem sikerült betölteni az adatokat a BigQueryből."
    )

    st.exception(error)
    st.stop()


# ============================================================
# 7. RÁCSPONTOK ÉS OLDALSÁV
# ============================================================

points = sorted(
    set(
        zip(
            raw["latitude"],
            raw["longitude"],
        )
    )
)

point_labels = {
    f"{lat:.2f}° N, {lon:.2f}° E": (lat, lon)
    for lat, lon in points
}

st.sidebar.header("Szűrők")

view = st.sidebar.selectbox(
    "Területi nézet",
    [
        "Az 50 rácspont átlaga",
        *point_labels.keys(),
    ],
)

start_year, end_year = st.sidebar.slider(
    "Időszak",
    min_value=FIRST_YEAR,
    max_value=LAST_YEAR,
    value=(FIRST_YEAR, LAST_YEAR),
    step=1,
)

st.sidebar.caption(
    "Adatforrás: BigQuery (EU). "
    "A lekérdezés 1 órára gyorsítótárazott."
)


# ============================================================
# 8. TERÜLETI SZŰRÉS
# ============================================================

if view == "Az 50 rácspont átlaga":

    selected = raw

    description = (
        "50 ERA5-rácspont egyenlő súlyú területi átlaga"
    )

    grid_count = 50

else:

    lat, lon = point_labels[view]

    selected = raw.loc[
        (raw["latitude"] == lat)
        & (raw["longitude"] == lon)
    ]

    description = (
        f"Kiválasztott ERA5-rácspont: {view}"
    )

    grid_count = 1


# ============================================================
# 9. IDŐBELI SZŰRÉS ÉS REFERENCIA
# ============================================================

all_years = aggregate_yearly(selected)

period = all_years.loc[
    all_years["year"].between(
        start_year,
        end_year,
    )
].copy()

baseline = all_years.loc[
    all_years["year"].between(
        1991,
        2020,
    )
]


# ============================================================
# 10. FŐ MUTATÓK
# ============================================================

st.subheader(description)

st.caption(
    "A hőmérséklet éves átlag, a csapadék éves összeg; "
    "a területi nézet mindkettőnél a rácspontok "
    "egyszerű átlagát mutatja."
)

k1, k2, k3, k4 = st.columns(4)

k1.metric(
    "Vizsgált évek",
    str(len(period)),
)

k2.metric(
    "Rácspontok",
    str(grid_count),
)

k3.metric(
    "Átlaghőmérséklet",
    f"{format_hu(period['mean_temp_c'].mean())} °C",
)

k4.metric(
    "Éves átlagos csapadék",
    (
        f"{format_hu(period['precipitation_mm'].mean(), 1)}"
        " mm"
    ),
)


# ============================================================
# 11. LINEÁRIS TRENDEK
# ============================================================

if len(period) >= 3:

    temp_trend = (
        np.polyfit(
            period["year"],
            period["mean_temp_c"],
            1,
        )[0]
        * 10
    )

    precip_trend = (
        np.polyfit(
            period["year"],
            period["precipitation_mm"],
            1,
        )[0]
        * 10
    )

    st.info(
        "**Kiválasztott időszak lineáris trendje:** "
        f"hőmérséklet {temp_trend:+.3f} °C/évtized; "
        f"csapadék {precip_trend:+.2f} mm/évtized. "
        "Ezek leíró trendbecslések, "
        "nem szignifikanciavizsgálatok."
    )

else:

    st.info(
        "Lineáris trendhez legalább három évet "
        "válassz ki."
    )


# ============================================================
# 12. DASHBOARD FÜLEK
# ============================================================

tab_temperature, tab_precipitation, tab_data = st.tabs(
    [
        "🌡️ Hőmérséklet",
        "🌧️ Csapadék",
        "📋 Éves adatok",
    ]
)


# ============================================================
# 13. HŐMÉRSÉKLET
# ============================================================

with tab_temperature:

    figure = plot_yearly(
        period,
        column="mean_temp_c",
        title="Éves átlaghőmérséklet",
        unit="°C",
        baseline=float(
            baseline["mean_temp_c"].mean()
        ),
    )

    st.plotly_chart(
        style_alpine_plotly(figure),
        width="stretch",
    )

    st.caption(
        "A szaggatott vonal az 1991–2020-as "
        "referencia-időszak átlaga."
    )


# ============================================================
# 14. CSAPADÉK
# ============================================================

with tab_precipitation:

    figure = plot_yearly(
        period,
        column="precipitation_mm",
        title="Éves csapadékösszeg",
        unit="mm/év",
        baseline=float(
            baseline["precipitation_mm"].mean()
        ),
    )

    st.plotly_chart(
        style_alpine_plotly(figure),
        width="stretch",
    )

    st.caption(
        "A csapadéktrend pozitív előjele önmagában "
        "nem jelent statisztikailag szignifikáns "
        "növekedést."
    )


# ============================================================
# 15. ADATTÁBLA ÉS CSV-EXPORT
# ============================================================

with tab_data:

    table = period.rename(
        columns={
            "year": "Év",
            "mean_temp_c": "Átlaghőmérséklet (°C)",
            "precipitation_mm": "Éves csapadék (mm)",
        }
    )

    st.dataframe(
        table.round(3),
        width="stretch",
        hide_index=True,
    )

    st.download_button(
        "📥 Szűrt adatok letöltése (CSV)",
        data=period.to_csv(
            index=False
        ).encode("utf-8-sig"),
        file_name=(
            f"dolomites_weather_"
            f"{start_year}_{end_year}.csv"
        ),
        mime="text/csv",
    )


# ============================================================
# 16. ADATFORRÁS
# ============================================================

st.divider()

st.caption(
    f"Forrás: {PROJECT_ID}.{DATASET}.{TABLE}. "
    "Az ERA5-rácspontok azonos súlyúak; "
    "az eredmények a vizsgált mintaterületet "
    "jellemzik, nem minden hegyvidéki helyszínt "
    "külön-külön."
)