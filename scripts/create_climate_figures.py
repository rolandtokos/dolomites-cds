from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
import numpy as np
import pandas as pd


# ------------------------------------------------------------
# 1. ALAPBEÁLLÍTÁSOK
# ------------------------------------------------------------

START_YEAR = 1976
END_YEAR = 2025

BASELINE_START = 1991
BASELINE_END = 2020

ANALYTICS_DIR = Path(
    "data/processed/analytics"
)

FIGURES_DIR = (
    ANALYTICS_DIR
    /
    "figures"
)


ANNUAL_INPUT = (
    ANALYTICS_DIR
    /
    (
        "regional_annual_climate_"
        f"{START_YEAR}_{END_YEAR}.parquet"
    )
)


SEASONAL_INPUT = (
    ANALYTICS_DIR
    /
    (
        "regional_seasonal_climate_"
        f"{START_YEAR}_{END_YEAR}.parquet"
    )
)


TRENDS_INPUT = (
    ANALYTICS_DIR
    /
    (
        "climate_trends_"
        f"{START_YEAR}_{END_YEAR}.csv"
    )
)


SEASON_NAMES = {
    "DJF": "Tél (DJF)",
    "MAM": "Tavasz (MAM)",
    "JJA": "Nyár (JJA)",
    "SON": "Ősz (SON)",
}


SEASON_ORDER = [
    "DJF",
    "MAM",
    "JJA",
    "SON",
]


SOURCE_NOTE = (
    "Adatforrás: ERA5 reanalízis. "
    "A régiós értékek földrajzi szélesség alapján "
    "területarányosan súlyozott átlagok."
)


# ------------------------------------------------------------
# 2. ÁBRAFORMÁZÁS
# ------------------------------------------------------------

plt.rcParams.update(
    {
        "font.size": 11,
        "axes.titlesize": 15,
        "axes.labelsize": 12,
        "legend.fontsize": 10,
        "xtick.labelsize": 10,
        "ytick.labelsize": 10,
        "figure.titlesize": 17,
        "axes.spines.top": False,
        "axes.spines.right": False,
    }
)


# ------------------------------------------------------------
# 3. SEGÉDFÜGGVÉNYEK
# ------------------------------------------------------------

def hungarian_decimal(
    value: float,
    decimals: int = 3,
) -> str:

    return (
        f"{value:.{decimals}f}"
        .replace(
            ".",
            ",",
        )
    )


def signed_hungarian_decimal(
    value: float,
    decimals: int = 3,
) -> str:

    return (
        f"{value:+.{decimals}f}"
        .replace(
            ".",
            ",",
        )
    )


def format_p_value(
    p_value: float,
) -> str:

    if p_value < 0.001:

        return "p < 0,001"

    return (
        "p = "
        +
        f"{p_value:.4f}"
        .replace(
            ".",
            ",",
        )
    )


def significance_text(
    p_value: float,
) -> str:

    if p_value < 0.05:

        return "Szignifikáns trend: igen"

    return "Szignifikáns trend: nem"


def comma_tick_formatter(
    value: float,
    position: int,
) -> str:

    return (
        f"{value:.1f}"
        .replace(
            ".",
            ",",
        )
    )


def get_annual_trend(
    trends: pd.DataFrame,
    metric: str,
) -> pd.Series:

    result = trends[
        (
            trends[
                "scope"
            ]
            ==
            "annual"
        )
        &
        (
            trends[
                "metric"
            ]
            ==
            metric
        )
    ]

    if len(result) != 1:

        raise ValueError(
            "Nem található egyértelmű éves trend "
            f"ehhez a mutatóhoz: {metric}"
        )

    return (
        result
        .iloc[0]
    )


def get_seasonal_trend(
    trends: pd.DataFrame,
    season: str,
    metric: str,
) -> pd.Series:

    result = trends[
        (
            trends[
                "scope"
            ]
            ==
            "seasonal"
        )
        &
        (
            trends[
                "season"
            ]
            ==
            season
        )
        &
        (
            trends[
                "metric"
            ]
            ==
            metric
        )
    ]

    if len(result) != 1:

        raise ValueError(
            "Nem található egyértelmű évszakos trend: "
            f"{season} / {metric}"
        )

    return (
        result
        .iloc[0]
    )


def calculate_trend_values(
    years: np.ndarray,
    trend: pd.Series,
) -> np.ndarray:

    slope = float(
        trend[
            "slope_per_year"
        ]
    )

    intercept = float(
        trend[
            "intercept"
        ]
    )

    return (
        slope
        *
        years
        +
        intercept
    )


def save_figure(
    fig: plt.Figure,
    filename: str,
) -> None:

    FIGURES_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    png_path = (
        FIGURES_DIR
        /
        f"{filename}.png"
    )

    pdf_path = (
        FIGURES_DIR
        /
        f"{filename}.pdf"
    )

    fig.savefig(
        png_path,
        dpi=300,
        bbox_inches="tight",
    )

    fig.savefig(
        pdf_path,
        bbox_inches="tight",
    )

    print(
        f"  PNG: {png_path}"
    )

    print(
        f"  PDF: {pdf_path}"
    )


# ------------------------------------------------------------
# 4. ÉVES ÁTLAGHŐMÉRSÉKLET
# ------------------------------------------------------------

def create_temperature_figure(
    annual_df: pd.DataFrame,
    trends: pd.DataFrame,
) -> None:

    trend = get_annual_trend(
        trends,
        "regional_avg_temp_c",
    )


    years = (
        annual_df[
            "year"
        ]
        .to_numpy(
            dtype=float
        )
    )


    temperatures = (
        annual_df[
            "regional_avg_temp_c"
        ]
        .to_numpy(
            dtype=float
        )
    )


    trend_values = (
        calculate_trend_values(
            years,
            trend,
        )
    )


    baseline = annual_df[
        annual_df[
            "year"
        ]
        .between(
            BASELINE_START,
            BASELINE_END,
        )
    ]


    baseline_temperature = float(
        baseline[
            "regional_avg_temp_c"
        ]
        .mean()
    )


    fig, ax = plt.subplots(
        figsize=(
            11,
            6.5,
        )
    )


    ax.plot(
        years,
        temperatures,
        marker="o",
        markersize=3.5,
        linewidth=1.3,
        label=(
            "Éves régiós átlaghőmérséklet"
        ),
    )


    ax.plot(
        years,
        trend_values,
        linewidth=2.5,
        label=(
            "Lineáris trend"
        ),
    )


    ax.axhline(
        baseline_temperature,
        linestyle="--",
        linewidth=1.5,
        label=(
            f"{BASELINE_START}–{BASELINE_END}-as "
            "klimatológiai normál "
            f"({hungarian_decimal(baseline_temperature)} °C)"
        ),
    )


    annotation = (
        "Lineáris trend\n"
        "\n"
        "Változás: "
        f"{signed_hungarian_decimal(trend['slope_per_decade'])} "
        "°C / évtized\n"
        "95%-os konfidenciaintervallum:\n"
        f"{signed_hungarian_decimal(trend['ci95_lower_per_decade'])} – "
        f"{signed_hungarian_decimal(trend['ci95_upper_per_decade'])} "
        "°C / évtized\n"
        f"{format_p_value(float(trend['p_value']))}\n"
        f"{significance_text(float(trend['p_value']))}\n"
        f"R² = {hungarian_decimal(trend['r_squared'])}"
    )


    ax.text(
        0.02,
        0.97,
        annotation,
        transform=ax.transAxes,
        verticalalignment="top",
        fontsize=9.5,
        bbox={
            "boxstyle": "round,pad=0.5",
            "facecolor": "white",
            "alpha": 0.9,
        },
    )


    ax.set_title(
        "Az éves átlaghőmérséklet változása "
        "a Dolomitok térségében (1976–2025)"
    )


    ax.set_xlabel(
        "Év"
    )


    ax.set_ylabel(
        "Éves régiós átlaghőmérséklet (°C)"
    )


    ax.yaxis.set_major_formatter(
        FuncFormatter(
            comma_tick_formatter
        )
    )


    ax.grid(
        True,
        alpha=0.25,
    )


    ax.legend(
        loc="lower right",
    )


    fig.text(
        0.5,
        0.015,
        SOURCE_NOTE,
        ha="center",
        fontsize=9,
    )


    fig.tight_layout(
        rect=[
            0,
            0.05,
            1,
            1,
        ]
    )


    save_figure(
        fig,
        "annual_temperature_trend_1976_2025",
    )


    plt.close(
        fig
    )


# ------------------------------------------------------------
# 5. ÉVES CSAPADÉKÖSSZEG
# ------------------------------------------------------------

def create_precipitation_figure(
    annual_df: pd.DataFrame,
    trends: pd.DataFrame,
) -> None:

    trend = get_annual_trend(
        trends,
        "regional_annual_precipitation_mm",
    )


    years = (
        annual_df[
            "year"
        ]
        .to_numpy(
            dtype=float
        )
    )


    precipitation = (
        annual_df[
            "regional_annual_precipitation_mm"
        ]
        .to_numpy(
            dtype=float
        )
    )


    trend_values = (
        calculate_trend_values(
            years,
            trend,
        )
    )


    baseline = annual_df[
        annual_df[
            "year"
        ]
        .between(
            BASELINE_START,
            BASELINE_END,
        )
    ]


    baseline_precipitation = float(
        baseline[
            "regional_annual_precipitation_mm"
        ]
        .mean()
    )


    fig, ax = plt.subplots(
        figsize=(
            11,
            6.5,
        )
    )


    ax.plot(
        years,
        precipitation,
        marker="o",
        markersize=3.5,
        linewidth=1.3,
        label=(
            "Régiós átlagos éves csapadékösszeg"
        ),
    )


    ax.plot(
        years,
        trend_values,
        linewidth=2.5,
        label=(
            "Lineáris trend"
        ),
    )


    ax.axhline(
        baseline_precipitation,
        linestyle="--",
        linewidth=1.5,
        label=(
            f"{BASELINE_START}–{BASELINE_END}-as "
            "klimatológiai normál "
            f"({hungarian_decimal(baseline_precipitation, 1)} mm)"
        ),
    )


    annotation = (
        "Lineáris trend\n"
        "\n"
        "Változás: "
        f"{signed_hungarian_decimal(trend['slope_per_decade'])} "
        "mm / évtized\n"
        "95%-os konfidenciaintervallum:\n"
        f"{signed_hungarian_decimal(trend['ci95_lower_per_decade'])} – "
        f"{signed_hungarian_decimal(trend['ci95_upper_per_decade'])} "
        "mm / évtized\n"
        f"{format_p_value(float(trend['p_value']))}\n"
        f"{significance_text(float(trend['p_value']))}\n"
        f"R² = {hungarian_decimal(trend['r_squared'])}"
    )


    ax.text(
        0.02,
        0.97,
        annotation,
        transform=ax.transAxes,
        verticalalignment="top",
        fontsize=9.5,
        bbox={
            "boxstyle": "round,pad=0.5",
            "facecolor": "white",
            "alpha": 0.9,
        },
    )


    ax.set_title(
        "Az éves csapadékösszeg változása "
        "a Dolomitok térségében (1976–2025)"
    )


    ax.set_xlabel(
        "Év"
    )


    ax.set_ylabel(
        "Régiós átlagos éves csapadékösszeg (mm)"
    )


    ax.yaxis.set_major_formatter(
        FuncFormatter(
            comma_tick_formatter
        )
    )


    ax.grid(
        True,
        alpha=0.25,
    )


    ax.legend(
        loc="upper right",
    )


    fig.text(
        0.5,
        0.015,
        SOURCE_NOTE,
        ha="center",
        fontsize=9,
    )


    fig.tight_layout(
        rect=[
            0,
            0.05,
            1,
            1,
        ]
    )


    save_figure(
        fig,
        "annual_precipitation_trend_1976_2025",
    )


    plt.close(
        fig
    )


# ------------------------------------------------------------
# 6. ÉVSZAKOS HŐMÉRSÉKLETI TRENDEK
# ------------------------------------------------------------

def create_seasonal_temperature_figure(
    seasonal_df: pd.DataFrame,
    trends: pd.DataFrame,
) -> None:

    fig, axes = plt.subplots(
        2,
        2,
        figsize=(
            12,
            9,
        ),
    )


    axes = (
        axes
        .flatten()
    )


    for ax, season in zip(
        axes,
        SEASON_ORDER,
    ):

        season_df = (
            seasonal_df[
                seasonal_df[
                    "season"
                ]
                ==
                season
            ]
            .sort_values(
                "year"
            )
        )


        trend = get_seasonal_trend(
            trends,
            season,
            "season_avg_temp_c",
        )


        years = (
            season_df[
                "year"
            ]
            .to_numpy(
                dtype=float
            )
        )


        temperatures = (
            season_df[
                "season_avg_temp_c"
            ]
            .to_numpy(
                dtype=float
            )
        )


        trend_values = (
            calculate_trend_values(
                years,
                trend,
            )
        )


        ax.plot(
            years,
            temperatures,
            marker="o",
            markersize=2.7,
            linewidth=1.0,
            label=(
                "Évszakos átlaghőmérséklet"
            ),
        )


        ax.plot(
            years,
            trend_values,
            linewidth=2.2,
            label=(
                "Lineáris trend"
            ),
        )


        ax.set_title(
            SEASON_NAMES[
                season
            ]
        )


        annotation = (
            "Trend: "
            f"{signed_hungarian_decimal(trend['slope_per_decade'])} "
            "°C / évtized\n"
            "95%-os konfidenciaintervallum:\n"
            f"{signed_hungarian_decimal(trend['ci95_lower_per_decade'])} – "
            f"{signed_hungarian_decimal(trend['ci95_upper_per_decade'])} "
            "°C / évtized\n"
            f"{format_p_value(float(trend['p_value']))}"
            "  |  "
            f"R² = {hungarian_decimal(trend['r_squared'])}"
        )


        ax.text(
            0.03,
            0.96,
            annotation,
            transform=ax.transAxes,
            verticalalignment="top",
            fontsize=8.4,
            bbox={
                "boxstyle": "round,pad=0.4",
                "facecolor": "white",
                "alpha": 0.9,
            },
        )


        ax.set_xlabel(
            "Év"
        )


        ax.set_ylabel(
            "Évszakos átlaghőmérséklet (°C)"
        )


        ax.yaxis.set_major_formatter(
            FuncFormatter(
                comma_tick_formatter
            )
        )


        ax.grid(
            True,
            alpha=0.25,
        )


    handles, labels = (
        axes[0]
        .get_legend_handles_labels()
    )


    fig.suptitle(
        "Az évszakos átlaghőmérséklet változása "
        "a Dolomitok térségében (1976–2025)",
        y=0.985,
    )


    fig.text(
        0.5,
        0.945,
        (
            "A trendérték az adott évszak "
            "átlaghőmérsékletének évtizedenkénti "
            "változását mutatja."
        ),
        ha="center",
        fontsize=10,
    )


    fig.legend(
        handles,
        labels,
        loc="lower center",
        ncol=2,
        bbox_to_anchor=(
            0.5,
            0.04,
        ),
    )


    fig.text(
        0.5,
        0.012,
        (
            "Meteorológiai évszakok: "
            "DJF = december–január–február (tél), "
            "MAM = március–április–május (tavasz), "
            "JJA = június–július–augusztus (nyár), "
            "SON = szeptember–október–november (ősz). "
            "Adatforrás: ERA5 reanalízis."
        ),
        ha="center",
        fontsize=8.2,
    )


    fig.tight_layout(
        rect=[
            0,
            0.085,
            1,
            0.91,
        ]
    )


    save_figure(
        fig,
        "seasonal_temperature_trends_1976_2025",
    )


    plt.close(
        fig
    )


# ------------------------------------------------------------
# 7. FŐPROGRAM
# ------------------------------------------------------------

def main() -> None:

    print()

    print(
        "============================================"
    )

    print(
        "DOLOMITOK KLÍMAÁBRÁK"
    )

    print(
        "============================================"
    )


    for input_path in [
        ANNUAL_INPUT,
        SEASONAL_INPUT,
        TRENDS_INPUT,
    ]:

        if not input_path.exists():

            raise FileNotFoundError(
                "Hiányzó bemeneti fájl: "
                f"{input_path}"
            )


    print(
        "Elemzési adatok beolvasása..."
    )


    annual_df = pd.read_parquet(
        ANNUAL_INPUT
    )


    seasonal_df = pd.read_parquet(
        SEASONAL_INPUT
    )


    trends = pd.read_csv(
        TRENDS_INPUT
    )


    print(
        f"Éves adatsor rekordjainak száma: "
        f"{len(annual_df):,}"
    )


    print(
        f"Évszakos adatsor rekordjainak száma: "
        f"{len(seasonal_df):,}"
    )


    print()

    print(
        "Éves átlaghőmérsékleti ábra készítése..."
    )


    create_temperature_figure(
        annual_df,
        trends,
    )


    print()

    print(
        "Éves csapadékösszeg-ábra készítése..."
    )


    create_precipitation_figure(
        annual_df,
        trends,
    )


    print()

    print(
        "Évszakos hőmérsékleti trendábra készítése..."
    )


    create_seasonal_temperature_figure(
        seasonal_df,
        trends,
    )


    print()

    print(
        "============================================"
    )

    print(
        "A KLÍMAÁBRÁK SIKERESEN ELKÉSZÜLTEK ✅"
    )

    print(
        "============================================"
    )


    print(
        f"Kimeneti könyvtár: "
        f"{FIGURES_DIR}"
    )


    print()

    print(
        "Elkészült ábrák:"
    )


    print(
        "  1. Az éves átlaghőmérséklet "
        "változása és lineáris trendje"
    )


    print(
        "  2. Az éves csapadékösszeg "
        "változása és lineáris trendje"
    )


    print(
        "  3. Az évszakos átlaghőmérséklet "
        "változása és lineáris trendjei"
    )


    print(
        "============================================"
    )


if __name__ == "__main__":
    main()