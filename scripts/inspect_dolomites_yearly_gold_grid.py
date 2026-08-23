# ------------------------------------------------------------
# ERA5 TELJES DOLOMITOK NAPI GOLD GRID ELLENŐRZÉSE
# 2025
# ------------------------------------------------------------
#
# Ez a script ellenőrzi a teljes Dolomitok régió
# 2025-ös napi rácspontos Gold datasetjét.
#
# Vizsgáljuk:
#
#   - teljes rekordszámot,
#   - napok számát,
#   - rácspontok számát,
#   - időintervallumot,
#   - hiányzó értékeket,
#   - duplikált date/latitude/longitude rekordokat,
#   - 24 órás teljességet,
#   - alapvető meteorológiai tartományokat.
#
#
# Várt struktúra:
#
#   365 nap
#   × 50 ERA5 rácspont
#
#   = 18 250 rekord
#
# ------------------------------------------------------------


# Pandas:
# A Parquet fájl beolvasására
# és az ellenőrzésekhez használjuk.
import pandas as pd


# ------------------------------------------------------------
# 1. BEMENETI FÁJL
# ------------------------------------------------------------

FILE = (
    "data/processed/yearly/"
    "gold_era5_dolomites_daily_grid_2025.parquet"
)


# ------------------------------------------------------------
# 2. PARQUET BEOLVASÁSA
# ------------------------------------------------------------

df = pd.read_parquet(
    FILE
)


# ------------------------------------------------------------
# 3. ALAPINFORMÁCIÓK
# ------------------------------------------------------------

print()
print("============================================")
print("ERA5 2025 DOLOMITOK GOLD GRID ELLENŐRZÉS")
print("============================================")


print(
    f"Sorok száma: {len(df):,}"
)


print(
    f"Oszlopok: {list(df.columns)}"
)


# ------------------------------------------------------------
# 4. NAPOK SZÁMA
# ------------------------------------------------------------

unique_days = (
    df["date"]
    .nunique()
)


print(
    f"Napok száma: {unique_days:,}"
)


# ------------------------------------------------------------
# 5. RÁCSPONTOK SZÁMA
# ------------------------------------------------------------

grid_points = (
    df[
        [
            "latitude",
            "longitude",
        ]
    ]
    .drop_duplicates()
    .shape[0]
)


print(
    f"Rácspontok száma: {grid_points:,}"
)


# ------------------------------------------------------------
# 6. IDŐINTERVALLUM
# ------------------------------------------------------------

print(
    f"Első nap: {df['date'].min()}"
)

print(
    f"Utolsó nap: {df['date'].max()}"
)


# ------------------------------------------------------------
# 7. KOORDINÁTA-TARTOMÁNY
# ------------------------------------------------------------

print()

print(
    f"Latitude minimum: "
    f"{df['latitude'].min()}"
)

print(
    f"Latitude maximum: "
    f"{df['latitude'].max()}"
)

print(
    f"Longitude minimum: "
    f"{df['longitude'].min()}"
)

print(
    f"Longitude maximum: "
    f"{df['longitude'].max()}"
)


# ------------------------------------------------------------
# 8. HIÁNYZÓ ÉRTÉKEK
# ------------------------------------------------------------

missing_values = (
    df
    .isna()
    .sum()
)


print()
print("Hiányzó értékek:")
print(
    missing_values
)


total_missing_values = (
    missing_values.sum()
)


print(
    f"\nÖsszes hiányzó érték: "
    f"{total_missing_values:,}"
)


# ------------------------------------------------------------
# 9. DUPLIKÁLT REKORDOK
# ------------------------------------------------------------

# Egy:
#
#   date
#   + latitude
#   + longitude
#
# kombináció csak egyszer szerepelhet.
duplicate_rows = (
    df
    .duplicated(
        subset=[
            "date",
            "latitude",
            "longitude",
        ]
    )
    .sum()
)


print()

print(
    f"Duplikált date/latitude/longitude "
    f"rekordok száma: "
    f"{duplicate_rows:,}"
)


# ------------------------------------------------------------
# 10. 24 ÓRÁS TELJESSÉG
# ------------------------------------------------------------

# Minden napi rácspontos Gold rekord
# pontosan 24 órás Silver adatból kell készüljön.
invalid_hour_counts = (
    df[
        df["hour_count"] != 24
    ]
)


print()

print(
    f"Nem 24 órából készült "
    f"rácspont-napok száma: "
    f"{len(invalid_hour_counts):,}"
)


# Ha van hibás rekord,
# részletesen is kiírjuk.
if not invalid_hour_counts.empty:

    print()
    print("Hibás rekordok:")

    print(
        invalid_hour_counts[
            [
                "date",
                "latitude",
                "longitude",
                "hour_count",
            ]
        ]
    )


# ------------------------------------------------------------
# 11. ADATTÍPUSOK
# ------------------------------------------------------------

print()
print("Adattípusok:")
print(
    df.dtypes
)


# ------------------------------------------------------------
# 12. METEOROLÓGIAI TARTOMÁNYOK
# ------------------------------------------------------------

print()
print("Meteorológiai tartományok:")


# ------------------------------------------------------------
# Hőmérséklet
# ------------------------------------------------------------

print(
    f"Legalacsonyabb napi rácsponti "
    f"átlaghőmérséklet: "
    f"{df['avg_temp_c'].min():.3f} °C"
)


print(
    f"Legmagasabb napi rácsponti "
    f"átlaghőmérséklet: "
    f"{df['avg_temp_c'].max():.3f} °C"
)


print(
    f"Abszolút minimum hőmérséklet: "
    f"{df['min_temp_c'].min():.3f} °C"
)


print(
    f"Abszolút maximum hőmérséklet: "
    f"{df['max_temp_c'].max():.3f} °C"
)


# ------------------------------------------------------------
# Csapadék
# ------------------------------------------------------------

print(
    f"Minimum napi rácsponti csapadék: "
    f"{df['daily_precipitation_mm'].min():.3f} mm"
)


print(
    f"Maximum napi rácsponti csapadék: "
    f"{df['daily_precipitation_mm'].max():.3f} mm"
)


# ------------------------------------------------------------
# Szél
# ------------------------------------------------------------

print(
    f"Maximum napi átlagos rácsponti "
    f"szélsebesség: "
    f"{df['avg_wind_speed_10m'].max():.3f} m/s"
)


print(
    f"Maximum napi szélsebesség: "
    f"{df['max_wind_speed_10m'].max():.3f} m/s"
)


# ------------------------------------------------------------
# 13. ELSŐ REKORDOK
# ------------------------------------------------------------

print()
print("Első 5 rekord:")

print(
    df.head()
)


# ------------------------------------------------------------
# 14. VÉGSŐ VALIDÁCIÓ
# ------------------------------------------------------------

EXPECTED_DAYS = 365

EXPECTED_GRID_POINTS = 50

EXPECTED_ROWS = (
    EXPECTED_DAYS
    * EXPECTED_GRID_POINTS
)


# Napok száma.
if unique_days != EXPECTED_DAYS:

    raise ValueError(
        f"Hibás napszám: "
        f"{unique_days} "
        f"(várt: {EXPECTED_DAYS})"
    )


# Rácspontok száma.
if grid_points != EXPECTED_GRID_POINTS:

    raise ValueError(
        f"Hibás rácspontszám: "
        f"{grid_points} "
        f"(várt: {EXPECTED_GRID_POINTS})"
    )


# Teljes rekordszám.
if len(df) != EXPECTED_ROWS:

    raise ValueError(
        f"Hibás teljes rekordszám: "
        f"{len(df):,} "
        f"(várt: {EXPECTED_ROWS:,})"
    )


# Hiányzó értékek.
if total_missing_values != 0:

    raise ValueError(
        f"A Gold Grid dataset "
        f"{total_missing_values} "
        f"hiányzó értéket tartalmaz."
    )


# Duplikáció.
if duplicate_rows != 0:

    raise ValueError(
        f"A Gold Grid dataset "
        f"{duplicate_rows} "
        f"duplikált rekordot tartalmaz."
    )


# 24 órás teljesség.
if not invalid_hour_counts.empty:

    raise ValueError(
        "Nem minden napi Gold Grid rekord "
        "készült 24 órás Silver adatból."
    )


# ------------------------------------------------------------
# 15. ELLENŐRZÉS VÉGE
# ------------------------------------------------------------

print()
print("============================================")
print("ELLENŐRZÉS SIKERES")
print("============================================")

print(
    "A teljes Dolomitok 2025-ös "
    "ERA5 napi Gold Grid dataset "
    "szerkezetileg valid."
)

print("============================================")