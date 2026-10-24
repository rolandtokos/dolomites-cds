"""
MeteoTrentino Passo Rolle teszt-idősor elemzése
================================================

Mit csinál ez a script?
-----------------------
A MeteoTrentino historikus Hydstra rendszerből sikeresen
letöltött Passo Rolle (T0103) hőmérsékleti CSV-t dolgozza fel.

A tesztadat:

    állomás:
        T0103 / Passo Rolle

    változó:
        400.00 / Temperatura aria

    időszak:
        2025-01-01 – 2025-01-07

    felbontás:
        Point / eredeti mérési adatok

A letöltött CSV nem teljesen hagyományos CSV.

Az első négy sor több szintű fejléc:

    "Time","T0103",""
    "and","400.00",""
    "Date","Temp. aria (°C)",""
    "","Point","Qual"

Ezután kezdődnek a tényleges adatok:

    timestamp,value,quality,...

Például:

    00:00:00 01/01/2025,0.3,1,Sites:

A negyedik oszlop eleinte metadata-információkat is
tartalmaz:

    Sites:
    T0103 - Passo Rolle ...
    Variables:
    400 - Temperatura aria ...
    Qualities:
    1 - Dato buono
    255 - No data

Tehát a parsernek nem szabad feltételeznie, hogy minden
oszlop kizárólag mérési adat.

A script célja
--------------
1. beolvassa a MeteoTrentino CSV-t;
2. felismeri a tényleges mérési sorokat;
3. külön kigyűjti az embedded metadata szövegeket;
4. datetime típussá alakítja az időpontokat;
5. numerikussá alakítja a hőmérsékletet és quality flaget;
6. ellenőrzi:
   - időrendi sorrendet;
   - duplikált timestampet;
   - mintavételi időközt;
   - quality flag eloszlást;
   - hiányzó adatokat;
7. napi bontásban kiszámítja:
   - mérési pontok számát;
   - jó mérési pontok számát;
   - completeness %-ot;
   - átlaghőmérsékletet;
   - minimumot;
   - maximumot;
8. külön jelzi a részleges napokat;
9. elmenti a tisztított tesztadatot és napi összesítést.

Miért fontos ez?
----------------
Ez lesz a későbbi MeteoTrentino ingest pipeline alapja.

Mielőtt 2010–2025 teljes idősort töltünk le, bizonyítani
akarjuk, hogy:

- helyesen értelmezzük a timestampet;
- helyesen értelmezzük a QC kódokat;
- nincs észrevétlen duplikáció;
- értjük a dátumhatárok működését;
- tudjuk, hány mérés várható egy teljes napon.

15 perces mérésnél normál napon:

    24 óra × 4 mérés/óra = 96 mérés/nap

A teljes éves pipeline később a nyári/téli időszámítás
miatt ennél összetettebb lesz, ezért ebben a lépésben
még NEM lokalizáljuk timezone-ra az adatokat.
"""

from pathlib import Path

import csv

import pandas as pd


# ------------------------------------------------------------
# 1. INPUT FÁJL
# ------------------------------------------------------------

INPUT_FILE = Path(
    "data/raw/stations/meteotrentino/"
    "historical_timeseries_test/"
    "T0103_temperature_2025-01-01_2025-01-07_extracted/"
    "T0103.csv"
)


# ------------------------------------------------------------
# 2. OUTPUT KÖNYVTÁR
# ------------------------------------------------------------

OUTPUT_DIR = Path(
    "data/processed/analytics/stations/"
    "meteotrentino/diagnostics"
)


PARSED_OUTPUT_FILE = (
    OUTPUT_DIR
    /
    "T0103_temperature_2025-01-01_2025-01-07_parsed.csv"
)


DAILY_OUTPUT_FILE = (
    OUTPUT_DIR
    /
    "T0103_temperature_2025-01-01_2025-01-07_daily.csv"
)


# ------------------------------------------------------------
# 3. METEOTRENTINO KONFIGURÁCIÓ
# ------------------------------------------------------------

STATION_ID = "T0103"

STATION_NAME = "Passo Rolle"

VARIABLE_CODE = "400.00"

VARIABLE_NAME = "Temperatura aria"


# MeteoTrentino timestamp formátum.
TIMESTAMP_FORMAT = (
    "%H:%M:%S %d/%m/%Y"
)


# Az aktuális teszt alapján a natív mérés 15 perces.
EXPECTED_INTERVAL_MINUTES = 15


# Normál, DST-váltás nélküli napon ennyi mérési pontot
# várunk 15 perces adatok esetén.
EXPECTED_POINTS_PER_NORMAL_DAY = (
    24
    *
    60
    //
    EXPECTED_INTERVAL_MINUTES
)


# ------------------------------------------------------------
# 4. CSV BEOLVASÁSA
# ------------------------------------------------------------

def read_meteotrentino_csv(
    file_path: Path,
) -> tuple[
    pd.DataFrame,
    list[str],
]:
    """
    Beolvassa a MeteoTrentino Hydstra CSV-t.

    Nem használunk közvetlenül pandas.read_csv()-t,
    mert a fájl:

    - négysoros fejlécet tartalmaz;
    - az első mérési sorok negyedik oszlopában
      metadata is szerepel;
    - nem minden sor pontosan ugyanazt a logikai
      jelentést hordozza.

    Ezért Python csv.reader-rel soronként feldolgozzuk.

    Visszatérés
    -----------
    dataframe:
        A tényleges mérési sorok.

    metadata_lines:
        A negyedik és további oszlopokban talált
        nem üres metadata szövegek.
    """

    if not file_path.exists():

        raise FileNotFoundError(
            f"A MeteoTrentino teszt CSV nem található: "
            f"{file_path}"
        )


    measurements = []

    metadata_lines = []


    # A korábbi teszt alapján a fájl ISO-8859-1.
    with file_path.open(
        "r",
        encoding="ISO-8859-1",
        newline="",
    ) as csv_file:

        reader = csv.reader(
            csv_file
        )


        for line_number, row in enumerate(
            reader,
            start=1,
        ):

            # ------------------------------------------------
            # ÜRES SOR
            # ------------------------------------------------

            if not row:

                continue


            # ------------------------------------------------
            # METADATA KIGYŰJTÉSE
            # ------------------------------------------------

            # A MeteoTrentino az első mérési sorok
            # negyedik oszlopába metadata-szövegeket tesz.
            #
            # Ha négynél több oszlop lenne, azokat is
            # egyben kezeljük.
            if len(row) >= 4:

                extra_fields = [
                    field.strip()
                    for field in row[3:]
                    if field.strip()
                ]


                metadata_lines.extend(
                    extra_fields
                )


            # ------------------------------------------------
            # TÉNYLEGES ADATSOR FELISMERÉSE
            # ------------------------------------------------

            # Legalább timestamp, value, quality kell.
            if len(row) < 3:

                continue


            timestamp_text = (
                row[0].strip()
            )


            value_text = (
                row[1].strip()
            )


            quality_text = (
                row[2].strip()
            )


                       # A négy fejlécsor természetesen nem
            # értelmezhető timestampként.
            #
            # Csak azokat a sorokat vesszük át,
            # amelyek megfelelnek a MeteoTrentino
            # timestamp formátumának.
            #
            # Fontos: üres timestamp esetén a pandas
            # előfordulhat, hogy nem hibát dob, hanem
            # NaT értéket ad vissza.
            try:

                timestamp = pd.to_datetime(
                    timestamp_text,
                    format=TIMESTAMP_FORMAT,
                )


            except (
                ValueError,
                TypeError,
            ):

                continue


            # A MeteoTrentino negyedik fejlécsora:
            #
            #     "","Point","Qual"
            #
            # üres timestampet tartalmaz. Ezt a pandas
            # NaT-ként értelmezheti, ezért explicit
            # kiszűrjük.
            if pd.isna(
                timestamp
            ):

                continue


            # ------------------------------------------------
            # MÉRÉSI ÉRTÉK
            # ------------------------------------------------

            try:

                temperature_c = (
                    float(
                        value_text
                    )
                    if value_text
                    else None
                )


            except ValueError:

                temperature_c = None


            # ------------------------------------------------
            # QUALITY FLAG
            # ------------------------------------------------

            try:

                quality = (
                    int(
                        quality_text
                    )
                    if quality_text
                    else None
                )


            except ValueError:

                quality = None


            measurements.append(
                {
                    "station_id": STATION_ID,

                    "station_name": STATION_NAME,

                    "variable_code": VARIABLE_CODE,

                    "variable_name": VARIABLE_NAME,

                    "timestamp_local_raw": timestamp,

                    "temperature_c": temperature_c,

                    "quality_code": quality,

                    "source_line_number": line_number,
                }
            )


    dataframe = pd.DataFrame(
        measurements
    )


    return (
        dataframe,
        metadata_lines,
    )


# ------------------------------------------------------------
# 5. ALAPVETŐ STRUKTURÁLIS ELLENŐRZÉS
# ------------------------------------------------------------

def inspect_basic_structure(
    dataframe: pd.DataFrame,
) -> None:
    """
    A feldolgozott mérési adatok alapvető
    szerkezetét ellenőrzi.
    """

    print()

    print(
        "============================================"
    )

    print(
        "ALAPVETŐ ADATSTRUKTÚRA"
    )

    print(
        "============================================"
    )


    print(
        f"Mérési sorok száma: "
        f"{len(dataframe):,}"
    )


    if dataframe.empty:

        raise ValueError(
            "Nem sikerült MeteoTrentino mérési "
            "sorokat felismerni."
        )


    first_timestamp = (
        dataframe[
            "timestamp_local_raw"
        ].min()
    )


    last_timestamp = (
        dataframe[
            "timestamp_local_raw"
        ].max()
    )


    print(
        f"Első timestamp: "
        f"{first_timestamp}"
    )


    print(
        f"Utolsó timestamp: "
        f"{last_timestamp}"
    )


    print(
        f"Időtartam: "
        f"{last_timestamp - first_timestamp}"
    )


    print()

    print(
        "Első 5 feldolgozott sor:"
    )


    print(
        dataframe.head(
            5
        ).to_string(
            index=False
        )
    )


# ------------------------------------------------------------
# 6. METADATA KIÍRÁSA
# ------------------------------------------------------------

def inspect_embedded_metadata(
    metadata_lines: list[str],
) -> None:
    """
    Kiírja a CSV negyedik oszlopába ágyazott
    Hydstra metadata-információkat.
    """

    print()

    print(
        "============================================"
    )

    print(
        "CSV-BE ÁGYAZOTT METADATA"
    )

    print(
        "============================================"
    )


    if not metadata_lines:

        print(
            "Nem találtunk metadata szöveget."
        )

        return


    # Az eredeti sorrendet megtartjuk,
    # de az esetleges azonos ismétléseket kiszűrjük.
    unique_metadata = []


    for line in metadata_lines:

        if line not in unique_metadata:

            unique_metadata.append(
                line
            )


    for line in unique_metadata:

        print(
            f"  {line}"
        )


# ------------------------------------------------------------
# 7. DUPLIKÁLT TIMESTAMP ELLENŐRZÉSE
# ------------------------------------------------------------

def inspect_duplicates(
    dataframe: pd.DataFrame,
) -> None:
    """
    Ellenőrzi, hogy ugyanahhoz a timestamphez
    több mérési sor tartozik-e.
    """

    print()

    print(
        "============================================"
    )

    print(
        "DUPLIKÁLT TIMESTAMP ELLENŐRZÉS"
    )

    print(
        "============================================"
    )


    duplicate_mask = dataframe[
        "timestamp_local_raw"
    ].duplicated(
        keep=False
    )


    duplicates = dataframe[
        duplicate_mask
    ]


    print(
        f"Duplikált sorok száma: "
        f"{len(duplicates):,}"
    )


    if not duplicates.empty:

        print()

        print(
            duplicates.to_string(
                index=False
            )
        )


# ------------------------------------------------------------
# 8. IDŐLÉPÉS ELLENŐRZÉSE
# ------------------------------------------------------------

def inspect_sampling_interval(
    dataframe: pd.DataFrame,
) -> None:
    """
    Megvizsgálja a timestampkülönbségeket.

    Normál esetben 15 percet várunk.
    """

    print()

    print(
        "============================================"
    )

    print(
        "MINTAVÉTELI IDŐKÖZ"
    )

    print(
        "============================================"
    )


    ordered = dataframe.sort_values(
        "timestamp_local_raw"
    ).copy()


    ordered[
        "interval_minutes"
    ] = (
        ordered[
            "timestamp_local_raw"
        ]
        .diff()
        .dt.total_seconds()
        /
        60.0
    )


    interval_counts = (
        ordered[
            "interval_minutes"
        ]
        .dropna()
        .value_counts()
        .sort_index()
    )


    print(
        "Timestampkülönbségek:"
    )


    for interval, count in interval_counts.items():

        print(
            f"  {interval:g} perc: "
            f"{count:,} alkalom"
        )


    unexpected = ordered[
        (
            ordered[
                "interval_minutes"
            ].notna()
        )
        &
        (
            ordered[
                "interval_minutes"
            ]
            !=
            EXPECTED_INTERVAL_MINUTES
        )
    ]


    print()

    print(
        f"Nem {EXPECTED_INTERVAL_MINUTES} perces "
        f"lépések száma: "
        f"{len(unexpected):,}"
    )


    if not unexpected.empty:

        print()

        print(
            unexpected[
                [
                    "timestamp_local_raw",
                    "interval_minutes",
                ]
            ]
            .head(
                20
            )
            .to_string(
                index=False
            )
        )


# ------------------------------------------------------------
# 9. QUALITY FLAG ELEMZÉS
# ------------------------------------------------------------

def inspect_quality_codes(
    dataframe: pd.DataFrame,
) -> None:
    """
    Megmutatja a Hydstra quality flag eloszlását.

    A jelenlegi CSV metadata alapján:

        1   = Dato buono
        255 = No data

    Más állomásoknál / változóknál később további
    quality kódok is megjelenhetnek.
    """

    print()

    print(
        "============================================"
    )

    print(
        "QUALITY FLAG ELOSZLÁS"
    )

    print(
        "============================================"
    )


    quality_counts = (
        dataframe[
            "quality_code"
        ]
        .value_counts(
            dropna=False
        )
        .sort_index()
    )


    for quality_code, count in quality_counts.items():

        if pd.isna(
            quality_code
        ):

            description = (
                "hiányzó quality code"
            )


        elif quality_code == 1:

            description = (
                "Dato buono / jó adat"
            )


        elif quality_code == 255:

            description = (
                "No data"
            )


        else:

            description = (
                "egyéb Hydstra quality code"
            )


        print(
            f"  {quality_code}: "
            f"{count:,} "
            f"({description})"
        )


# ------------------------------------------------------------
# 10. HIÁNYZÓ ÉRTÉKEK
# ------------------------------------------------------------

def inspect_missing_values(
    dataframe: pd.DataFrame,
) -> None:
    """
    Ellenőrzi a hiányzó hőmérsékleti adatokat.
    """

    print()

    print(
        "============================================"
    )

    print(
        "HIÁNYZÓ ÉRTÉKEK"
    )

    print(
        "============================================"
    )


    missing_temperature = dataframe[
        "temperature_c"
    ].isna().sum()


    quality_255 = (
        dataframe[
            "quality_code"
        ]
        ==
        255
    ).sum()


    print(
        f"NaN hőmérséklet: "
        f"{missing_temperature:,}"
    )


    print(
        f"Quality 255: "
        f"{quality_255:,}"
    )


# ------------------------------------------------------------
# 11. NAPI ÖSSZESÍTÉS
# ------------------------------------------------------------

def create_daily_summary(
    dataframe: pd.DataFrame,
) -> pd.DataFrame:
    """
    Napi diagnosztikai összesítést készít.

    Csak quality_code == 1 adatot használunk
    a hőmérsékleti statisztikákhoz.

    FIGYELEM:
    ---------
    Ez még nem a végleges tudományos station Silver pipeline.

    A timezone és DST kezelését külön ellenőriznünk kell,
    mielőtt 2010–2025 teljes adatsorra aggregálunk.
    """

    working = dataframe.copy()


    # A jelenlegi timestampet még egyszerű,
    # timezone-naive helyi dátumként kezeljük.
    working[
        "local_date"
    ] = (
        working[
            "timestamp_local_raw"
        ].dt.date
    )


    working[
        "is_good_quality"
    ] = (
        working[
            "quality_code"
        ]
        ==
        1
    )


    # --------------------------------------------------------
    # ÖSSZES MÉRÉSI PONT NAPONTA
    # --------------------------------------------------------

    total_counts = (
        working
        .groupby(
            "local_date"
        )
        .size()
        .rename(
            "points_total"
        )
    )


    # --------------------------------------------------------
    # JÓ MINŐSÉGŰ PONTOK
    # --------------------------------------------------------

    good_quality = working[
        working[
            "is_good_quality"
        ]
        &
        working[
            "temperature_c"
        ].notna()
    ]


    good_counts = (
        good_quality
        .groupby(
            "local_date"
        )
        .size()
        .rename(
            "points_good"
        )
    )


    # --------------------------------------------------------
    # HŐMÉRSÉKLETI STATISZTIKÁK
    # --------------------------------------------------------

    temperature_stats = (
        good_quality
        .groupby(
            "local_date"
        )[
            "temperature_c"
        ]
        .agg(
            temperature_mean_c="mean",
            temperature_min_c="min",
            temperature_max_c="max",
        )
    )


    daily = pd.concat(
        [
            total_counts,
            good_counts,
            temperature_stats,
        ],
        axis=1,
    ).reset_index()


    daily[
        "points_good"
    ] = (
        daily[
            "points_good"
        ]
        .fillna(
            0
        )
        .astype(
            int
        )
    )


    # --------------------------------------------------------
    # COMPLETENESS
    # --------------------------------------------------------

    # Jelenlegi januári tesztben nincs DST váltás,
    # ezért egy teljes napra 96 pontot várunk.
    daily[
        "expected_points_normal_day"
    ] = (
        EXPECTED_POINTS_PER_NORMAL_DAY
    )


    daily[
        "completeness_pct"
    ] = (
        daily[
            "points_good"
        ]
        /
        EXPECTED_POINTS_PER_NORMAL_DAY
        *
        100.0
    )


    daily[
        "is_complete_normal_day"
    ] = (
        daily[
            "points_good"
        ]
        ==
        EXPECTED_POINTS_PER_NORMAL_DAY
    )


    # Olvashatóbb output.
    for column in (
        "temperature_mean_c",
        "temperature_min_c",
        "temperature_max_c",
        "completeness_pct",
    ):

        daily[
            column
        ] = daily[
            column
        ].round(
            3
        )


    return daily


# ------------------------------------------------------------
# 12. NAPI EREDMÉNYEK KIÍRÁSA
# ------------------------------------------------------------

def inspect_daily_summary(
    daily: pd.DataFrame,
) -> None:
    """
    Kiírja a napi completeness- és
    hőmérsékleti statisztikákat.
    """

    print()

    print(
        "============================================"
    )

    print(
        "NAPI DIAGNOSZTIKAI ÖSSZESÍTÉS"
    )

    print(
        "============================================"
    )


    print(
        daily.to_string(
            index=False
        )
    )


    partial_days = daily[
        ~daily[
            "is_complete_normal_day"
        ]
    ]


    print()

    print(
        f"Nem teljes normál napok száma: "
        f"{len(partial_days)}"
    )


    if not partial_days.empty:

        print()

        print(
            "Részleges napok:"
        )


        print(
            partial_days[
                [
                    "local_date",
                    "points_total",
                    "points_good",
                    "completeness_pct",
                ]
            ].to_string(
                index=False
            )
        )


# ------------------------------------------------------------
# 13. DÁTUMHATÁR DIAGNOSZTIKA
# ------------------------------------------------------------

def inspect_date_boundary(
    dataframe: pd.DataFrame,
) -> None:
    """
    Külön megvizsgálja a tesztlekérdezés záróhatárát.

    A lekérdezés:

        d1 = 01/01/2025
        d2 = 07/01/2025

    volt.

    Ha a legutolsó timestamp pontosan:

        00:00:00 07/01/2025

    akkor ez arra utal, hogy d2 felső időhatárként
    működik, és nem a teljes január 7-i napot jelenti.
    """

    print()

    print(
        "============================================"
    )

    print(
        "DÁTUMHATÁR ELLENŐRZÉS"
    )

    print(
        "============================================"
    )


    last_timestamp = dataframe[
        "timestamp_local_raw"
    ].max()


    expected_boundary = pd.Timestamp(
        "2025-01-07 00:00:00"
    )


    print(
        f"Utolsó timestamp: "
        f"{last_timestamp}"
    )


    if last_timestamp == expected_boundary:

        print()

        print(
            "ERŐS JEL:"
        )


        print(
            "A d2=07/01/2025 kérés pontosan "
            "2025-01-07 00:00-ig adott adatot."
        )


        print()

        print(
            "Ez alapján a d2 valószínűleg felső "
            "időhatárként működik."
        )


        print()

        print(
            "Ezért egy teljes 2025-01-01 – 2025-01-07 "
            "időszakhoz várhatóan ezt kell kérni:"
        )


        print(
            "  d1=01/01/2025"
        )


        print(
            "  d2=08/01/2025"
        )


    else:

        print(
            "A záróhatár nem a várt 2025-01-07 00:00."
        )


# ------------------------------------------------------------
# 14. OUTPUT MENTÉSE
# ------------------------------------------------------------

def save_outputs(
    dataframe: pd.DataFrame,
    daily: pd.DataFrame,
) -> None:
    """
    Elmenti a diagnosztikai feldolgozás eredményét.

    Ezek még nem végleges station Silver fájlok,
    csak a parser fejlesztését dokumentáló outputok.
    """

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    dataframe.to_csv(
        PARSED_OUTPUT_FILE,
        index=False,
    )


    daily.to_csv(
        DAILY_OUTPUT_FILE,
        index=False,
    )


    print()

    print(
        "============================================"
    )

    print(
        "DIAGNOSZTIKAI OUTPUTOK"
    )

    print(
        "============================================"
    )


    print(
        f"Parsed mérési adatok:"
    )


    print(
        f"  {PARSED_OUTPUT_FILE}"
    )


    print()

    print(
        f"Napi összesítés:"
    )


    print(
        f"  {DAILY_OUTPUT_FILE}"
    )


# ------------------------------------------------------------
# 15. FŐPROGRAM
# ------------------------------------------------------------

def main() -> None:
    """
    Lefuttatja a teljes MeteoTrentino
    teszt-CSV diagnosztikát.
    """

    print()

    print(
        "============================================"
    )

    print(
        "METEOTRENTINO TESZT CSV ELEMZÉS"
    )

    print(
        "============================================"
    )


    print(
        f"Input:"
    )


    print(
        f"  {INPUT_FILE}"
    )


    # --------------------------------------------------------
    # 15.1. CSV BEOLVASÁSA
    # --------------------------------------------------------

    (
        dataframe,
        metadata_lines,
    ) = read_meteotrentino_csv(
        INPUT_FILE
    )


    # --------------------------------------------------------
    # 15.2. ALAPVETŐ STRUKTÚRA
    # --------------------------------------------------------

    inspect_basic_structure(
        dataframe
    )


    # --------------------------------------------------------
    # 15.3. EMBEDDED METADATA
    # --------------------------------------------------------

    inspect_embedded_metadata(
        metadata_lines
    )


    # --------------------------------------------------------
    # 15.4. DUPLIKÁCIÓ
    # --------------------------------------------------------

    inspect_duplicates(
        dataframe
    )


    # --------------------------------------------------------
    # 15.5. MINTAVÉTELI IDŐKÖZ
    # --------------------------------------------------------

    inspect_sampling_interval(
        dataframe
    )


    # --------------------------------------------------------
    # 15.6. QUALITY FLAG
    # --------------------------------------------------------

    inspect_quality_codes(
        dataframe
    )


    # --------------------------------------------------------
    # 15.7. HIÁNYZÓ ADAT
    # --------------------------------------------------------

    inspect_missing_values(
        dataframe
    )


    # --------------------------------------------------------
    # 15.8. NAPI ÖSSZESÍTÉS
    # --------------------------------------------------------

    daily = create_daily_summary(
        dataframe
    )


    inspect_daily_summary(
        daily
    )


    # --------------------------------------------------------
    # 15.9. DÁTUMHATÁR
    # --------------------------------------------------------

    inspect_date_boundary(
        dataframe
    )


    # --------------------------------------------------------
    # 15.10. OUTPUT
    # --------------------------------------------------------

    save_outputs(
        dataframe,
        daily,
    )


    print()

    print(
        "============================================"
    )

    print(
        "TESZT CSV ELEMZÉS SIKERES ✅"
    )

    print(
        "============================================"
    )


# ------------------------------------------------------------
# 16. SCRIPT INDÍTÁSA
# ------------------------------------------------------------

if __name__ == "__main__":
    main()