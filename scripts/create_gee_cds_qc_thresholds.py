# ------------------------------------------------------------
# GEE ↔ CDS ADATFORRÁS-KONZISZTENCIA QC
# ------------------------------------------------------------
#
# CÉL
# ------------------------------------------------------------
#
# Ez a script a korábban elkészített teljes 2025-ös
# GEE ↔ CDS napi összehasonlítás eredményeiből
# automatikus Quality Control (QC) küszöböket készít.
#
# FONTOS:
#
# Ez NEM meteorológiai anomáliaelemzés.
#
# Itt nem azt vizsgáljuk, hogy:
#
#   "szokatlanul meleg volt-e egy nap?"
#
# hanem azt, hogy:
#
#   "a Google Earth Engine ERA5 és a CDS ERA5
#    ugyanazt az adatállapotot szolgáltatja-e?"
#
#
# MIÉRT VAN ERRE SZÜKSÉG?
# ------------------------------------------------------------
#
# A korábbi vizsgálatban azt találtuk, hogy:
#
#   2025-01-01 ... 2025-01-04
#
# között a GEE és CDS között szokatlanul nagy eltérés volt.
#
# Háromoldalú kontrollt is végeztünk:
#
#   friss CDS
#       ↕
#   helyi CDS
#       ↕
#   GEE
#
# és azt láttuk, hogy:
#
#   friss CDS = helyi CDS
#
# miközben bizonyos január eleji napokon:
#
#   GEE != CDS
#
#
# 2025-01-05-től viszont a két adatforrás újra
# gyakorlatilag numerikus pontossággal egyezett.
#
#
# EZ A SCRIPT:
# ------------------------------------------------------------
#
# 1. betölti a napi GEE ↔ CDS hibametrikákat;
#
# 2. létrehoz egy "normál" referencia-időszakot
#    2025-01-05 és 2025-12-31 között;
#
# 3. minden MAE metrikára kiszámolja:
#
#       median
#       95. percentilis
#       99. percentilis
#       maximum
#
# 4. létrehoz egy első, empirikus QC-küszöböt:
#
#       QC threshold =
#           3 × baseline 99. percentilis
#
# 5. megjelöli azokat a napokat,
#    ahol valamelyik GEE ↔ CDS eltérés
#    meghaladja a küszöböt;
#
# 6. CSV fájlba menti:
#
#       - a kiszámított QC küszöböket
#       - a napi QC flag-eket
#
#
# FONTOS TUDOMÁNYOS MEGJEGYZÉS
# ------------------------------------------------------------
#
# A 3 × 99. percentilis egyelőre NEM végleges
# tudományos határérték.
#
# Ez egy első empirikus QC-szabály.
#
# Azért használjuk, mert először azt szeretnénk látni,
# hogy a normál 2025-ös viselkedéshez képest
# automatikusan kiugrik-e a már ismert
# január 1–4-i inkonzisztencia.
#
# Később, amikor több történelmi év CDS spot checkje
# rendelkezésre áll, ezt a szabályt újraértékeljük.
# ------------------------------------------------------------


from pathlib import Path

import pandas as pd


# ------------------------------------------------------------
# 1. INPUT / OUTPUT BEÁLLÍTÁSOK
# ------------------------------------------------------------

# A teljes 2025-ös GEE ↔ CDS validáció során
# létrehozott napi hibametrikákat tartalmazó fájl.
#
# Ebben minden naphoz külön MAE / RMSE / bias /
# maximum abszolút eltérés szerepel.

INPUT_FILE = Path(
    "reports/validation/"
    "gee_historical_vs_cds_2025_daily_metrics.csv"
)


# Ide mentjük a QC eredményeket.

OUTPUT_DIR = Path(
    "reports/validation"
)


# ------------------------------------------------------------
# 2. BASELINE KEZDETE
# ------------------------------------------------------------

# 2025-01-01 és 2025-01-04 között már bizonyítottan
# adatforrás-inkonzisztenciát találtunk.
#
# Emiatt ezt az időszakot NEM használjuk arra,
# hogy megtanuljuk, mi számít "normális"
# GEE ↔ CDS eltérésnek.
#
# A baseline ezért január 5-től indul.

BASELINE_START = pd.Timestamp(
    "2025-01-05"
)


# ------------------------------------------------------------
# 3. QC KÜSZÖB SZORZÓ
# ------------------------------------------------------------

# Első empirikus szabály:
#
#   threshold = baseline 99. percentilis × 3
#
# Ez szándékosan konzervatívabb,
# mint egyszerűen a 99. percentilist használni.

THRESHOLD_FACTOR = 3.0


# ------------------------------------------------------------
# 4. FÁJL ELLENŐRZÉSE
# ------------------------------------------------------------

# Ha a korábbi validációs fájl nincs meg,
# ne kapjunk később nehezen értelmezhető hibát.

if not INPUT_FILE.exists():

    raise FileNotFoundError(
        "Nem található a napi validációs fájl:\n"
        f"{INPUT_FILE}"
    )


# ------------------------------------------------------------
# 5. ADATOK BETÖLTÉSE
# ------------------------------------------------------------

print(
    "============================================"
)

print(
    "GEE ↔ CDS ADATFORRÁS-KONZISZTENCIA QC"
)

print(
    "============================================"
)


daily = pd.read_csv(
    INPUT_FILE
)


# A CSV-ből beolvasott dátum kezdetben szöveg.
#
# Pandas datetime formátummá alakítjuk,
# hogy dátum alapján biztonságosan tudjunk szűrni.

daily["date"] = pd.to_datetime(
    daily["date"]
)


print(
    f"Betöltött napok száma: {len(daily)}"
)

print(
    f"Teljes időszak: "
    f"{daily['date'].min().date()} → "
    f"{daily['date'].max().date()}"
)


# ------------------------------------------------------------
# 6. MAE OSZLOPOK KIVÁLASZTÁSA
# ------------------------------------------------------------

# A napi validációs CSV többféle hibametrikát tartalmaz:
#
#   *_mae
#   *_rmse
#   *_bias
#   *_max_abs
#
# A QC első változatában a MAE-t használjuk,
# mert egyszerűen értelmezhető:
#
# átlagosan mekkora az abszolút eltérés
# a GEE és CDS között egy adott napon.

mae_columns = [
    column
    for column in daily.columns
    if column.endswith("_mae")
]


if not mae_columns:

    raise ValueError(
        "Nem található egyetlen *_mae oszlop sem."
    )


print()

print(
    f"Vizsgált MAE metrikák száma: "
    f"{len(mae_columns)}"
)


# ------------------------------------------------------------
# 7. NORMÁL BASELINE LÉTREHOZÁSA
# ------------------------------------------------------------

# A már ismert január 1–4-i anomáliát
# kizárjuk a normál referenciaeloszlásból.

baseline = daily[
    daily["date"] >= BASELINE_START
].copy()


if baseline.empty:

    raise ValueError(
        "A baseline időszak üres."
    )


print()

print(
    f"Baseline napok száma: "
    f"{len(baseline)}"
)

print(
    f"Baseline időszak: "
    f"{baseline['date'].min().date()} → "
    f"{baseline['date'].max().date()}"
)


# ------------------------------------------------------------
# 8. QC KÜSZÖBÖK KISZÁMÍTÁSA
# ------------------------------------------------------------

# Ebbe a listába gyűjtjük minden változó
# statisztikáit és a végleges első QC-küszöböt.

threshold_rows = []


for column in mae_columns:

    values = baseline[
        column
    ].dropna()


    # --------------------------------------------------------
    # ROBUSZTUS REFERENCIASTATISZTIKÁK
    # --------------------------------------------------------
    #
    # median:
    #   tipikus normál eltérés
    #
    # q95:
    #   a normál napok 95%-a ez alatt van
    #
    # q99:
    #   a normál napok 99%-a ez alatt van
    #
    # baseline_max:
    #   a normál időszak legnagyobb mért eltérése
    # --------------------------------------------------------

    median = float(
        values.median()
    )

    q95 = float(
        values.quantile(
            0.95
        )
    )

    q99 = float(
        values.quantile(
            0.99
        )
    )

    baseline_max = float(
        values.max()
    )


    # --------------------------------------------------------
    # ELSŐ QC KÜSZÖB
    # --------------------------------------------------------
    #
    # A 99. percentilis háromszorosát használjuk.
    #
    # A tiny lower bound csak arra szolgál,
    # hogy matematikailag soha ne legyen 0
    # a küszöb akkor sem, ha egy változó
    # tökéletesen egyezne.

    qc_threshold = max(
        q99 * THRESHOLD_FACTOR,
        1e-12,
    )


    threshold_rows.append(
        {
            "metric": column,
            "baseline_median": median,
            "baseline_q95": q95,
            "baseline_q99": q99,
            "baseline_max": baseline_max,
            "threshold_factor": THRESHOLD_FACTOR,
            "qc_threshold": qc_threshold,
        }
    )


thresholds = pd.DataFrame(
    threshold_rows
)


# ------------------------------------------------------------
# 9. NAPI QC FLAG-EK ELŐÁLLÍTÁSA
# ------------------------------------------------------------

# Minden MAE metrikához készítünk egy boolean oszlopot:
#
#   True  = küszöb feletti eltérés
#   False = normál tartomány
#
# Például:
#
# flag_avg_temp_c_mae
#
# Ha True, akkor az adott napi hőmérsékleti
# GEE ↔ CDS eltérés szokatlanul nagy.

flag_columns = []


for _, threshold_row in thresholds.iterrows():

    metric = threshold_row[
        "metric"
    ]

    threshold = threshold_row[
        "qc_threshold"
    ]


    flag_column = (
        f"flag_{metric}"
    )


    daily[
        flag_column
    ] = (
        daily[
            metric
        ]
        > threshold
    )


    flag_columns.append(
        flag_column
    )


# ------------------------------------------------------------
# 10. NAPONKÉNTI FLAG DARABSZÁM
# ------------------------------------------------------------

# Például:
#
# qc_flag_count = 0
#     nincs probléma
#
# qc_flag_count = 1
#     egy változó lépte át a küszöböt
#
# qc_flag_count = 6
#     egyszerre hat változó viselkedett
#     szokatlanul
#
# Ez később nagyon hasznos lesz annak eldöntésére,
# hogy mennyire súlyos egy adatforrás-inkonzisztencia.

daily[
    "qc_flag_count"
] = (
    daily[
        flag_columns
    ]
    .sum(
        axis=1
    )
)


# Egy egyszerű összesített flag is készül.

daily[
    "qc_flag"
] = (
    daily[
        "qc_flag_count"
    ]
    > 0
)


# ------------------------------------------------------------
# 11. FLAGELT METRIKÁK LISTÁJA
# ------------------------------------------------------------

# Olvasható formában azt is elmentjük,
# hogy melyik változók okozták a flag-et.
#
# Például:
#
# avg_temp_c_mae;daily_precipitation_mm_mae

def get_flagged_metrics(
    row,
):

    flagged_metrics = []


    for flag_column in flag_columns:

        if row[
            flag_column
        ]:

            metric_name = (
                flag_column
                .replace(
                    "flag_",
                    "",
                    1,
                )
            )

            flagged_metrics.append(
                metric_name
            )


    return ";".join(
        flagged_metrics
    )


daily[
    "flagged_metrics"
] = daily.apply(
    get_flagged_metrics,
    axis=1,
)


# ------------------------------------------------------------
# 12. QC KÜSZÖBÖK KIÍRÁSA
# ------------------------------------------------------------

print()

print(
    "============================================"
)

print(
    "EMPIRIKUS QC KÜSZÖBÖK"
)

print(
    "============================================"
)

print()

print(
    thresholds.to_string(
        index=False
    )
)


# ------------------------------------------------------------
# 13. FLAGELT NAPOK
# ------------------------------------------------------------

flagged = daily[
    daily[
        "qc_flag"
    ]
].copy()


print()

print(
    "============================================"
)

print(
    "FLAGELT NAPOK"
)

print(
    "============================================"
)


if flagged.empty:

    print(
        "Nem található flagelt nap."
    )

else:

    print(
        flagged[
            [
                "date",
                "qc_flag_count",
                "flagged_metrics",
            ]
        ]
        .sort_values(
            [
                "qc_flag_count",
                "date",
            ],
            ascending=[
                False,
                True,
            ],
        )
        .to_string(
            index=False
        )
    )


# ------------------------------------------------------------
# 14. ÖSSZEFOGLALÓ
# ------------------------------------------------------------

print()

print(
    "Összes vizsgált nap:",
    len(daily),
)

print(
    "Flagelt napok:",
    len(flagged),
)

print(
    "Nem flagelt napok:",
    len(daily) - len(flagged),
)


# ------------------------------------------------------------
# 15. OUTPUT FÁJLOK
# ------------------------------------------------------------

OUTPUT_DIR.mkdir(
    parents=True,
    exist_ok=True,
)


threshold_file = (
    OUTPUT_DIR
    /
    "gee_cds_qc_thresholds_2025.csv"
)


flag_file = (
    OUTPUT_DIR
    /
    "gee_cds_qc_flags_2025.csv"
)


# A threshold fájl később dokumentálja,
# pontosan milyen szabály alapján flageltünk.

thresholds.to_csv(
    threshold_file,
    index=False,
)


# A napi fájl minden nap összes eredeti metrikáját,
# illetve az új QC flag-eket is tartalmazza.

daily.to_csv(
    flag_file,
    index=False,
)


print()

print(
    "============================================"
)

print(
    "QC ELEMZÉS BEFEJEZVE"
)

print(
    "============================================"
)

print(
    f"QC küszöbök:"
    f"\n  {threshold_file}"
)

print(
    f"Napi QC eredmény:"
    f"\n  {flag_file}"
)