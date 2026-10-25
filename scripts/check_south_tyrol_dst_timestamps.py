"""
South Tyrol Meteo API DST timestamp ellenőrzés
===============================================

Cél
---
Ellenőrizzük, hogyan viselkedik a South Tyrol Meteo
timeseries API a tavaszi és őszi óraátállításkor.

Erre azért van szükség, mert az API:

- télen CET;
- nyáron CEST

időbélyegeket használ.

A későbbi ERA5-validációban a station adatokat UTC-ra
fogjuk konvertálni, majd UTC naptári napokra aggregálni.

Vizsgált DST átmenetek 2025-ben
-------------------------------
Spring forward:
    2025-03-30
    CET -> CEST

Fall back:
    2025-10-26
    CEST -> CET

Tesztállomás
------------
83200MS = Bozen / Bolzano

Sensorok
--------
LT = air temperature
N  = precipitation
"""

from datetime import timedelta, timezone
import re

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


# ============================================================
# 3. SENSOROK
# ============================================================

SENSORS = [
    "LT",
    "N",
]


# ============================================================
# 4. DST TESZTIDŐSZAKOK
# ============================================================

PERIODS = {
    "spring_forward": {
        "date_from": "20250329",
        "date_to": "20250331",
        "transition_date": "2025-03-30",
    },

    "fall_back": {
        "date_from": "20251025",
        "date_to": "20251027",
        "transition_date": "2025-10-26",
    },
}


# ============================================================
# 5. CET / CEST UTC OFFSET
# ============================================================

TIMEZONE_OFFSETS = {
    "CET": timezone(
        timedelta(
            hours=1
        )
    ),

    "CEST": timezone(
        timedelta(
            hours=2
        )
    ),
}


# ============================================================
# 6. TIMESTAMP SZÉTSZEDÉSE
# ============================================================

def parse_timestamp(
    raw_timestamp: str,
) -> tuple[
    pd.Timestamp,
    str,
    pd.Timestamp,
]:
    """
    Egy API timestamp-et felbont:

        local naive timestamp
        timezone suffix
        UTC timestamp

    Példa:

        2025-07-01T12:00:00CEST

    ->

        local:
            2025-07-01 12:00

        suffix:
            CEST

        UTC:
            2025-07-01 10:00 UTC
    """

    match = re.match(
        r"^(.*?)(CET|CEST)$",
        raw_timestamp,
    )


    if match is None:

        raise ValueError(
            f"Ismeretlen timestamp formátum: "
            f"{raw_timestamp}"
        )


    local_text = match.group(
        1
    )

    timezone_suffix = match.group(
        2
    )


    local_timestamp = pd.Timestamp(
        local_text
    )


    offset = TIMEZONE_OFFSETS[
        timezone_suffix
    ]


    aware_timestamp = (
        local_timestamp
        .to_pydatetime()
        .replace(
            tzinfo=offset
        )
    )


    utc_timestamp = pd.Timestamp(
        aware_timestamp.astimezone(
            timezone.utc
        )
    )


    return (
        local_timestamp,
        timezone_suffix,
        utc_timestamp,
    )


# ============================================================
# 7. API LEKÉRÉS
# ============================================================

def fetch_timeseries(
    sensor_code: str,
    date_from: str,
    date_to: str,
) -> pd.DataFrame:
    """
    Lekéri a vizsgált sensor adatait.
    """

    response = requests.get(
        TIMESERIES_URL,
        params={
            "station_code": (
                STATION_CODE
            ),
            "sensor_code": (
                sensor_code
            ),
            "output_format": "JSON",
            "date_from": (
                date_from
            ),
            "date_to": (
                date_to
            ),
        },
        timeout=60,
    )


    response.raise_for_status()


    payload = response.json()


    dataframe = pd.DataFrame(
        payload
    )


    parsed = (
        dataframe[
            "DATE"
        ]
        .astype(
            str
        )
        .apply(
            parse_timestamp
        )
    )


    dataframe[
        "local_timestamp"
    ] = [
        value[
            0
        ]
        for value in parsed
    ]


    dataframe[
        "timezone_suffix"
    ] = [
        value[
            1
        ]
        for value in parsed
    ]


    dataframe[
        "utc_timestamp"
    ] = [
        value[
            2
        ]
        for value in parsed
    ]


    dataframe[
        "value"
    ] = pd.to_numeric(
        dataframe[
            "VALUE"
        ],
        errors="coerce",
    )


    return (
        dataframe
        .sort_values(
            "utc_timestamp"
        )
        .reset_index(
            drop=True
        )
    )


# ============================================================
# 8. DST IDŐSZAK KIÍRÁSA
# ============================================================

def inspect_transition(
    dataframe: pd.DataFrame,
    transition_date: str,
) -> None:
    """
    Kiírja az óraátállítás környezetét.

    Az adott helyi napon 00:00 és 05:00 közötti
    rekordokat vizsgáljuk.
    """

    transition_day = pd.Timestamp(
        transition_date
    )


    start = transition_day


    end = (
        transition_day
        +
        pd.Timedelta(
            hours=5
        )
    )


    subset = dataframe[
        (
            dataframe[
                "local_timestamp"
            ]
            >=
            start
        )
        &
        (
            dataframe[
                "local_timestamp"
            ]
            <=
            end
        )
    ].copy()


    print()

    print(
        "ÓRAÁTÁLLÍTÁS KÖRNYÉKE"
    )

    print(
        "------------------------------------------------------------"
    )


    print(
        subset[
            [
                "DATE",
                "local_timestamp",
                "timezone_suffix",
                "utc_timestamp",
                "value",
            ]
        ].to_string(
            index=False
        )
    )


# ============================================================
# 9. UTC INTERVALLUMOK
# ============================================================

def inspect_utc_intervals(
    dataframe: pd.DataFrame,
) -> None:
    """
    Ellenőrzi, hogy UTC-ban folytonos-e az idősor.

    Ha a CET/CEST kezelés helyes, az óraátállítás ellenére
    UTC-ban továbbra is:

        LT -> 10 perc
        N  -> 5 perc

    lesz a normál mintavételi intervallum.
    """

    differences = (
        dataframe[
            "utc_timestamp"
        ]
        .diff()
        .dropna()
        .dt
        .total_seconds()
        .div(
            60
        )
    )


    print()

    print(
        "UTC mintavételi intervallumok:"
    )


    print(
        differences
        .value_counts()
        .sort_index()
        .to_string()
    )


# ============================================================
# 10. DUPLIKÁLT HELYI IDŐPONTOK
# ============================================================

def inspect_duplicate_local_times(
    dataframe: pd.DataFrame,
) -> None:
    """
    Megkeresi a duplikált helyi timestamp-eket.

    Az őszi óraátállításkor várható, hogy például:

        02:10 CEST
        02:10 CET

    ugyanazt a local clock time-ot jelenti,
    de két külön valós időpont.
    """

    duplicated = dataframe[
        dataframe[
            "local_timestamp"
        ].duplicated(
            keep=False
        )
    ].copy()


    print()

    print(
        "Duplikált local timestamp-ek:"
    )

    print(
        "------------------------------------------------------------"
    )


    if duplicated.empty:

        print(
            "Nincs."
        )

        return


    print(
        duplicated[
            [
                "DATE",
                "local_timestamp",
                "timezone_suffix",
                "utc_timestamp",
                "value",
            ]
        ].to_string(
            index=False
        )
    )


# ============================================================
# 11. FŐPROGRAM
# ============================================================

def main() -> None:
    """
    Lefuttatja a tavaszi és őszi DST tesztet
    LT és N sensorokra.
    """

    print()

    print(
        "============================================================"
    )

    print(
        "SOUTH TYROL DST TIMESTAMP CHECK"
    )

    print(
        "============================================================"
    )


    for (
        period_name,
        period,
    ) in PERIODS.items():

        for sensor_code in SENSORS:

            print()

            print(
                "============================================================"
            )

            print(
                f"{period_name.upper()} | "
                f"SENSOR {sensor_code}"
            )

            print(
                "============================================================"
            )


            dataframe = fetch_timeseries(
                sensor_code=(
                    sensor_code
                ),
                date_from=(
                    period[
                        "date_from"
                    ]
                ),
                date_to=(
                    period[
                        "date_to"
                    ]
                ),
            )


            print(
                f"Recordok: {len(dataframe)}"
            )


            print()

            print(
                "Timezone suffix:"
            )


            print(
                dataframe[
                    "timezone_suffix"
                ]
                .value_counts()
                .to_string()
            )


            inspect_transition(
                dataframe,
                period[
                    "transition_date"
                ],
            )


            inspect_duplicate_local_times(
                dataframe
            )


            inspect_utc_intervals(
                dataframe
            )


    print()

    print(
        "============================================================"
    )

    print(
        "DST TIMESTAMP CHECK BEFEJEZVE ✅"
    )

    print(
        "============================================================"
    )


if __name__ == "__main__":

    main()