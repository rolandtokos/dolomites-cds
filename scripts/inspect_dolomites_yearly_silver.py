# ------------------------------------------------------------
# ERA5 TELJES DOLOMITOK ÉVES SILVER PARQUET ELLENŐRZÉSE
# 2025
# ------------------------------------------------------------
#
# Ez a script ellenőrzi a teljes Dolomitok régió
# 2025-ös órás Silver Parquet datasetjét.
#
# Vizsgáljuk:
#
#   - teljes rekordszámot,
#   - napok számát,
#   - rácspontok számát,
#   - időintervallumot,
#   - hiányzó értékeket,
#   - duplikált tér-idő rekordokat,
#   - adattípusokat,
#   - alapvető meteorológiai tartományokat.
#
#
# Várt struktúra:
#
#   365 nap
#   × 24 óra
#   × 50 ERA5 rácspont
#
#   = 438 000 rekord
#
# ------------------------------------------------------------


# Pandas:
# A Parquet fájl beolvasásához
# és az ellenőrzésekhez használjuk.
import pandas as pd


# ------------------------------------------------------------
# 1. BEMENETI FÁJL
# ------------------------------------------------------------

FILE = (
    "data/processed/yearly/"
    "silver_era5_dolomites_hourly_grid_2025.parquet"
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
print("ERA5 2025 DOLOMITOK SILVER ELLENŐRZÉS")
print("============================================")


# Teljes rekordszám.
print(
    f"Sorok száma: {len(df):,}"
)


# Oszlopok.
print(
    f"Oszlopok: {list(df.columns)}"
)


# ------------------------------------------------------------
# 4. IDŐINTERVALLUM
# ------------------------------------------------------------

print(
    f"Első időpont: "
    f"{df['valid_time'].min()}"
)

print(
    f"Utolsó időpont: "
    f"{df['valid_time'].max()}"
)


# ------------------------------------------------------------
# 5. NAPOK SZÁMA
# ------------------------------------------------------------

unique_days = (
    df["valid_time"]
    .dt.date
    .nunique()
)

print(
    f"Napok száma: "
    f"{unique_days:,}"
)


# ------------------------------------------------------------
# 6. RÁCSPONTOK SZÁMA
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
    f"Rácspontok száma: "
    f"{grid_points:,}"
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


# Teljes hiányzó értékszám.
total_missing_values = (
    missing_values.sum()
)

print(
    f"\nÖsszes hiányzó érték: "
    f"{total_missing_values:,}"
)


# ------------------------------------------------------------
# 9. DUPLIKÁLT TÉR-IDŐ REKORDOK
# ------------------------------------------------------------

# Egy:
#
#   valid_time
#   + latitude
#   + longitude
#
# kombináció csak egyszer szerepelhet.
duplicate_rows = (
    df
    .duplicated(
        subset=[
            "valid_time",
            "latitude",
            "longitude",
        ]
    )
    .sum()
)

print()

print(
    f"Duplikált idő/rácspont rekordok száma: "
    f"{duplicate_rows:,}"
)


# ------------------------------------------------------------
# 10. ADATTÍPUSOK
# ------------------------------------------------------------

print()
print("Adattípusok:")
print(
    df.dtypes
)


# ------------------------------------------------------------
# 11. METEOROLÓGIAI TARTOMÁNYOK
# ------------------------------------------------------------

print()
print("Meteorológiai tartományok:")


# Hőmérséklet.
print(
    f"Minimum órás hőmérséklet: "
    f"{df['t2m_c'].min():.3f} °C"
)

print(
    f"Maximum órás hőmérséklet: "
    f"{df['t2m_c'].max():.3f} °C"
)


# Csapadék.
print(
    f"Minimum órás csapadék: "
    f"{df['tp_mm'].min():.3f} mm"
)

print(
    f"Maximum órás csapadék: "
    f"{df['tp_mm'].max():.3f} mm"
)


# Szél.
print(
    f"Maximum órás szélsebesség: "
    f"{df['wind_speed_10m'].max():.3f} m/s"
)


# ------------------------------------------------------------
# 12. ELSŐ REKORDOK
# ------------------------------------------------------------

print()
print("Első 5 rekord:")

print(
    df.head()
)


# ------------------------------------------------------------
# 13. VÉGSŐ VALIDÁCIÓ
# ------------------------------------------------------------

# 2025 nem szökőév.
EXPECTED_DAYS = 365

# A jelenlegi Dolomitok bounding box:
#
#   5 latitude
#   × 10 longitude
#   = 50 rácspont.
EXPECTED_GRID_POINTS = 50

# Várt teljes rekordszám.
EXPECTED_ROWS = (
    EXPECTED_DAYS
    * 24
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
        f"A Silver dataset "
        f"{total_missing_values} "
        f"hiányzó értéket tartalmaz."
    )


# Duplikáció.
if duplicate_rows != 0:

    raise ValueError(
        f"A Silver dataset "
        f"{duplicate_rows} "
        f"duplikált tér-idő rekordot tartalmaz."
    )


# ------------------------------------------------------------
# 14. ELLENŐRZÉS VÉGE
# ------------------------------------------------------------

print()
print("============================================")
print("ELLENŐRZÉS SIKERES")
print("============================================")

print(
    "A teljes Dolomitok 2025-ös "
    "ERA5 Silver dataset szerkezetileg valid."
)

print("============================================")