"""
South Tyrol / Alto Adige timeseries szemantika vizsgálata
==========================================================

Cél
---
A hivatalos South Tyrol Open Meteo Data timeseries API
viselkedésének empirikus ellenőrzése.

Mielőtt több évtizednyi adatot letöltünk, tudnunk kell:

1. milyen gyakoriságúak az LT hőmérsékletmérések;
2. milyen gyakoriságúak az N csapadékmérések;
3. milyen időzónát jelölnek a timestamp-ek;
4. nyáron CET vagy CEST szerepel-e;
5. az N csapadékérték:
      - időlépcsőnkénti csapadék,
      - vagy folyamatos / kumulatív érték;
6. hogyan viselkedik egy napon belül a csapadéksor.

FONTOS
------
A hivatalos API dokumentáció szerint ezek:

    raw / non-validated / high-resolution

mérések.

Ez a script ezért még NEM validál ERA5 ellen.
Csak a forrásadat szemantikáját vizsgálja.

Tesztállomás
------------
83200MS = Bozen / Bolzano

Azért ezt használjuk elsőként, mert:

- low elevation candidate;
- közel van ERA5 grid centerhez;
- LT és N szenzor is elérhető;
- a hivatalos corrected daily datasetben is szerepel.

Tesztidőszakok
--------------
2025 január
2025 július

A két hónap segítségével az időzóna-jelölést is
össze tudjuk hasonlítani télen és nyáron.
"""

from collections import Counter
from pathlib import Path

import re

import numpy as np
import pandas as pd
import requests


# ============================================================
# 1. API
# ============================================================

TIMESERIES_URL = (
    "https://geoservices.buergernetz.bz.it/"
    "services/meteo/v1/timeseries"
)


# ============================================================
# 2. TESZTÁLLOMÁS
# ============================================================

STATION_CODE = "83200MS"
STATION_NAME = "Bozen / Bolzano"


# ============================================================
# 3. SENSOROK
# ============================================================

SENSORS = {
    "LT": "air_temperature",
    "N": "precipitation",
}


# ============================================================
# 4. TESZTIDŐSZAKOK
# ============================================================

PERIODS = {
    "winter": {
        "date_from": "20250101",
        "date_to": "20250201",
    },
    "summer": {
        "date_from": "20250701",
        "date_to": "20250801",
    },
}


# ============================================================
# 5. OUTPUT
# ============================================================

OUTPUT_DIR = Path(
    "data/raw/stations/south_tyrol/"
    "timeseries_semantics"
)


# ============================================================
# 6. HTTP
# ============================================================

REQUEST_TIMEOUT_SECONDS = 60


# ============================================================
# 7. TIMESTAMP FELDOLGOZÁS
# ============================================================

def extract_timezone_suffix(
    timestamp: str,
) -> str | None:
    """
    Kinyeri a timestamp végén található időzóna rövidítést.

    Példák:

        2025-01-01T12:00:00CET
            -> CET

        2025-07-01T12:00:00CEST
            -> CEST

    Ha nincs suffix, None-t ad vissza.
    """

    match = re.search(
        r"([A-Z]+)$",
        str(timestamp),
    )

    if match is None:
        return None

    return match.group(1)


def remove_timezone_suffix(
    timestamp: str,
) -> str:
    """
    Eltávolítja a timestamp végéről a CET / CEST
    vagy más betűs időzóna rövidítést.

    Ezzel a pandas biztonságosan tudja parse-olni a
    dátum-idő részt.

    Az eredeti timezone suffix külön oszlopban megmarad.
    """

    return re.sub(
        r"[A-Z]+$",
        "",
        str(timestamp),
    )


# ============================================================
# 8. API LEKÉRÉS
# ============================================================

def fetch_timeseries(
    sensor_code: str,
    date_from: str,
    date_to: str,
) -> pd.DataFrame:
    """
    Lekéri egy sensor timeseries adatát adott időszakra.

    Az API dokumentált paraméterei:

        station_code
        sensor_code
        output_format
        date_from
        date_to
    """

    params = {
        "station_code": STATION_CODE,
        "sensor_code": sensor_code,
        "output_format": "JSON",
        "date_from": date_from,
        "date_to": date_to,
    }


    response = requests.get(
        TIMESERIES_URL,
        params=params,
        timeout=REQUEST_TIMEOUT_SECONDS,
    )


    print(
        f"HTTP {response.status_code} | "
        f"{sensor_code} | "
        f"{date_from} -> {date_to}"
    )


    response.raise_for_status()


    payload = response.json()


    if not isinstance(
        payload,
        list,
    ):

        raise RuntimeError(
            f"Nem lista érkezett a timeseries API-ból "
            f"sensor={sensor_code}"
        )


    dataframe = pd.DataFrame(
        payload
    )


    if dataframe.empty:

        return dataframe


    required_columns = {
        "DATE",
        "VALUE",
    }


    missing_columns = (
        required_columns
        -
        set(
            dataframe.columns
        )
    )


    if missing_columns:

        raise RuntimeError(
            "Hiányzó timeseries mezők: "
            f"{sorted(missing_columns)}"
        )


    # --------------------------------------------------------
    # Eredeti timestamp megőrzése.
    # --------------------------------------------------------

    dataframe[
        "raw_timestamp"
    ] = dataframe[
        "DATE"
    ].astype(
        str
    )


    # --------------------------------------------------------
    # Timezone suffix külön oszlopban.
    # --------------------------------------------------------

    dataframe[
        "timezone_suffix"
    ] = dataframe[
        "raw_timestamp"
    ].apply(
        extract_timezone_suffix
    )


    # --------------------------------------------------------
    # Dátum-idő parse timezone suffix nélkül.
    # --------------------------------------------------------

    dataframe[
        "timestamp"
    ] = pd.to_datetime(
        dataframe[
            "raw_timestamp"
        ].apply(
            remove_timezone_suffix
        ),
        errors="coerce",
    )


    # --------------------------------------------------------
    # Numerikus érték.
    # --------------------------------------------------------

    dataframe[
        "value"
    ] = pd.to_numeric(
        dataframe[
            "VALUE"
        ],
        errors="coerce",
    )


    dataframe = (
        dataframe[
            [
                "raw_timestamp",
                "timestamp",
                "timezone_suffix",
                "value",
            ]
        ]
        .sort_values(
            "timestamp"
        )
        .reset_index(
            drop=True
        )
    )


    return dataframe


# ============================================================
# 9. MINTAVÉTELI INTERVALLUM
# ============================================================

def calculate_interval_distribution(
    dataframe: pd.DataFrame,
) -> Counter:
    """
    Kiszámítja az egymást követő mérési timestamp-ek
    közötti különbségeket percben.

    Például ha 10 perces a sensor:

        10.0 -> nagyon sok előfordulás

    Hiányzó időszakok miatt nagyobb intervallumok is
    előfordulhatnak.
    """

    timestamps = (
        dataframe[
            "timestamp"
        ]
        .dropna()
        .drop_duplicates()
        .sort_values()
    )


    differences = (
        timestamps
        .diff()
        .dropna()
        .dt
        .total_seconds()
        .div(
            60
        )
    )


    rounded = (
        differences
        .round(
            3
        )
        .tolist()
    )


    return Counter(
        rounded
    )


# ============================================================
# 10. ÁLTALÁNOS SENSOR SUMMARY
# ============================================================

def print_sensor_summary(
    dataframe: pd.DataFrame,
    sensor_code: str,
    period_name: str,
) -> None:
    """
    Általános timeseries összefoglaló.
    """

    print()

    print(
        "------------------------------------------------------------"
    )

    print(
        f"{period_name.upper()} | SENSOR {sensor_code}"
    )

    print(
        "------------------------------------------------------------"
    )


    if dataframe.empty:

        print(
            "Nincs adat."
        )

        return


    print(
        f"Recordok: {len(dataframe)}"
    )


    print(
        f"Első timestamp: "
        f"{dataframe['raw_timestamp'].iloc[0]}"
    )


    print(
        f"Utolsó timestamp: "
        f"{dataframe['raw_timestamp'].iloc[-1]}"
    )


    # --------------------------------------------------------
    # Timezone suffix.
    # --------------------------------------------------------

    timezone_counts = (
        dataframe[
            "timezone_suffix"
        ]
        .fillna(
            "<NONE>"
        )
        .value_counts()
    )


    print()

    print(
        "Timezone suffix:"
    )

    print(
        timezone_counts.to_string()
    )


    # --------------------------------------------------------
    # Measurement interval.
    # --------------------------------------------------------

    interval_distribution = (
        calculate_interval_distribution(
            dataframe
        )
    )


    print()

    print(
        "Leggyakoribb mintavételi intervallumok (perc):"
    )


    for (
        interval,
        count,
    ) in interval_distribution.most_common(
        10
    ):

        print(
            f"  {interval:8.3f} min : "
            f"{count}"
        )


    # --------------------------------------------------------
    # Value summary.
    # --------------------------------------------------------

    values = dataframe[
        "value"
    ]


    print()

    print(
        "VALUE summary:"
    )


    print(
        f"  valid:  {values.notna().sum()}"
    )

    print(
        f"  missing:{values.isna().sum()}"
    )

    print(
        f"  min:    {values.min()}"
    )

    print(
        f"  median: {values.median()}"
    )

    print(
        f"  mean:   {values.mean()}"
    )

    print(
        f"  max:    {values.max()}"
    )


    # --------------------------------------------------------
    # Első és utolsó minták.
    # --------------------------------------------------------

    print()

    print(
        "Első 5 mérés:"
    )

    print(
        dataframe.head(
            5
        ).to_string(
            index=False
        )
    )


    print()

    print(
        "Utolsó 5 mérés:"
    )

    print(
        dataframe.tail(
            5
        ).to_string(
            index=False
        )
    )


# ============================================================
# 11. CSAPADÉK SPECIÁLIS ELEMZÉS
# ============================================================

def analyze_precipitation_semantics(
    dataframe: pd.DataFrame,
    period_name: str,
) -> None:
    """
    Megvizsgálja az N sensor napi viselkedését.

    Két fő lehetőséget akarunk elkülöníteni:

    A)
    Időlépcsőnkénti csapadék:
        0, 0, 0.2, 0.5, 0, 0...

    B)
    Napon belüli kumulatív csapadék:
        0, 0, 0.2, 0.7, 0.7, 0.7...

    Ha kumulatív:
        egy napon belül az értékek jellemzően
        nem csökkennek.

    Ha időlépcsőnkénti:
        egy csapadékos érték után gyakran újra
        0 következik.
    """

    if dataframe.empty:

        return


    precipitation = dataframe.copy()


    precipitation[
        "date"
    ] = precipitation[
        "timestamp"
    ].dt.date


    daily_records = []


    for (
        observation_date,
        daily,
    ) in precipitation.groupby(
        "date"
    ):

        daily = (
            daily
            .sort_values(
                "timestamp"
            )
            .dropna(
                subset=[
                    "value",
                ]
            )
        )


        if daily.empty:

            continue


        values = daily[
            "value"
        ]


        differences = (
            values.diff()
            .dropna()
        )


        # ----------------------------------------------------
        # Egy kumulatív sorozatnál a különbségek nagy része
        # >= 0.
        # ----------------------------------------------------

        if len(
            differences
        ) > 0:

            non_decreasing_fraction = (
                differences
                .ge(
                    0
                )
                .mean()
            )

        else:

            non_decreasing_fraction = np.nan


        daily_records.append(
            {
                "date": (
                    observation_date
                ),

                "records": (
                    len(
                        daily
                    )
                ),

                "positive_records": int(
                    (
                        values
                        >
                        0
                    ).sum()
                ),

                "daily_sum_values": (
                    values.sum()
                ),

                "daily_max_value": (
                    values.max()
                ),

                "non_decreasing_fraction": (
                    non_decreasing_fraction
                ),
            }
        )


    daily_summary = pd.DataFrame(
        daily_records
    )


    print()

    print(
        "PRECIPITATION SEMANTICS"
    )

    print(
        "------------------------------------------------------------"
    )


    print(
        f"Időszak: {period_name}"
    )


    positive_values = precipitation[
        precipitation[
            "value"
        ]
        >
        0
    ]


    print(
        f"Pozitív N rekordok: "
        f"{len(positive_values)}"
    )


    print()

    print(
        "Első 20 pozitív mérés:"
    )


    print(
        positive_values.head(
            20
        ).to_string(
            index=False
        )
    )


    if daily_summary.empty:

        return


    print()

    print(
        "Napi non-decreasing fraction:"
    )


    print(
        "  median = "
        f"{daily_summary['non_decreasing_fraction'].median():.4f}"
    )


    print(
        "  mean   = "
        f"{daily_summary['non_decreasing_fraction'].mean():.4f}"
    )


    # --------------------------------------------------------
    # A legnagyobb daily SUM napok.
    # --------------------------------------------------------

    print()

    print(
        "Legnagyobb daily SUM értékű napok:"
    )


    print(
        daily_summary
        .sort_values(
            "daily_sum_values",
            ascending=False,
        )
        .head(
            10
        )
        .to_string(
            index=False,
            float_format=lambda value: (
                f"{value:.4f}"
            ),
        )
    )


    # --------------------------------------------------------
    # A legnagyobb daily MAX napok.
    # --------------------------------------------------------

    print()

    print(
        "Legnagyobb daily MAX értékű napok:"
    )


    print(
        daily_summary
        .sort_values(
            "daily_max_value",
            ascending=False,
        )
        .head(
            10
        )
        .to_string(
            index=False,
            float_format=lambda value: (
                f"{value:.4f}"
            ),
        )
    )


# ============================================================
# 12. FŐPROGRAM
# ============================================================

def main() -> None:
    """
    Lekéri és megvizsgálja a Bolzano LT és N
    timeseries mintákat télen és nyáron.
    """

    print()

    print(
        "============================================================"
    )

    print(
        "SOUTH TYROL TIMESERIES SEMANTICS"
    )

    print(
        "============================================================"
    )


    print(
        f"Station: {STATION_CODE} / {STATION_NAME}"
    )


    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    for (
        period_name,
        period,
    ) in PERIODS.items():

        for (
            sensor_code,
            sensor_name,
        ) in SENSORS.items():

            dataframe = fetch_timeseries(
                sensor_code=sensor_code,
                date_from=period[
                    "date_from"
                ],
                date_to=period[
                    "date_to"
                ],
            )


            # ------------------------------------------------
            # Raw-normalized CSV mentése.
            # ------------------------------------------------

            output_file = (
                OUTPUT_DIR
                /
                (
                    f"{STATION_CODE}_"
                    f"{sensor_code}_"
                    f"{period_name}_"
                    f"2025.csv"
                )
            )


            dataframe.to_csv(
                output_file,
                index=False,
            )


            print_sensor_summary(
                dataframe=dataframe,
                sensor_code=(
                    sensor_code
                ),
                period_name=(
                    period_name
                ),
            )


            # ------------------------------------------------
            # Csapadék külön szemantikai ellenőrzése.
            # ------------------------------------------------

            if sensor_code == "N":

                analyze_precipitation_semantics(
                    dataframe=dataframe,
                    period_name=(
                        period_name
                    ),
                )


    print()

    print(
        "============================================================"
    )

    print(
        "SOUTH TYROL TIMESERIES SEMANTICS BEFEJEZVE ✅"
    )

    print(
        "============================================================"
    )


if __name__ == "__main__":

    main()