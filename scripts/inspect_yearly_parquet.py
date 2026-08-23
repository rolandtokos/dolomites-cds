# ------------------------------------------------------------
# ÉVES ERA5 GOLD PARQUET ELLENŐRZÉSE
# ------------------------------------------------------------
#
# Ez a script ellenőrzi a teljes 2025-ös Gold Parquet fájlt.
#
# Vizsgáljuk:
#   - napi rekordok számát,
#   - időintervallumot,
#   - szükséges oszlopok meglétét,
#   - hiányzó értékeket,
#   - duplikált napokat,
#   - napi Silver rekordszámot,
#   - adattípusokat,
#   - alapvető meteorológiai értéktartományokat.
#
# ------------------------------------------------------------


# Pandas:
# A Parquet fájl beolvasásához és ellenőrzéséhez használjuk.
import pandas as pd


# ------------------------------------------------------------
# 1. BEMENETI FÁJL
# ------------------------------------------------------------

# A teljes 2025-ös éves Gold dataset.
FILE = (
    "data/processed/yearly/"
    "gold_era5_daily_weather_2025.parquet"
)


# ------------------------------------------------------------
# 2. PARQUET BEOLVASÁSA
# ------------------------------------------------------------

# A Gold Parquet fájl betöltése pandas DataFrame-be.
df = pd.read_parquet(FILE)


# ------------------------------------------------------------
# 3. ELVÁRT GOLD OSZLOPOK
# ------------------------------------------------------------

# Ezeknek az oszlopoknak szerepelniük kell
# a jelenlegi Gold adatsémában.
required_columns = [
    "date",
    "avg_temp_c",
    "min_temp_c",
    "max_temp_c",
    "avg_surface_pressure_pa",
    "avg_wind_speed_10m",
    "max_wind_speed_10m",
    "avg_daily_precipitation_mm",
    "max_daily_precipitation_mm",
    "row_count",
]


# Megkeressük, hiányzik-e valamelyik elvárt oszlop.
missing_columns = [
    column
    for column in required_columns
    if column not in df.columns
]


# Ha hiányzik valamelyik oszlop,
# akkor egyértelmű hibaüzenettel leállunk.
if missing_columns:
    raise ValueError(
        f"Hiányzó Gold oszlopok: {missing_columns}"
    )


# ------------------------------------------------------------
# 4. ALAPVETŐ INFORMÁCIÓK
# ------------------------------------------------------------

print()
print("============================================")
print("ERA5 2025 GOLD PARQUET ELLENŐRZÉS")
print("============================================")


# Teljes napi rekordmennyiség.
print(
    f"Sorok száma: {len(df):,}"
)


# Oszlopnevek kiírása.
print(
    f"Oszlopok: {list(df.columns)}"
)


# ------------------------------------------------------------
# 5. IDŐINTERVALLUM
# ------------------------------------------------------------

# Első nap.
print(
    f"Első nap: {df['date'].min()}"
)


# Utolsó nap.
print(
    f"Utolsó nap: {df['date'].max()}"
)


# ------------------------------------------------------------
# 6. HIÁNYZÓ ÉRTÉKEK
# ------------------------------------------------------------

# Megszámoljuk minden oszlopban
# a hiányzó értékeket.
missing_values = df.isna().sum()


print()
print("Hiányzó értékek:")
print(missing_values)


# A teljes Gold datasetben lévő
# hiányzó értékek száma.
total_missing_values = missing_values.sum()


print(
    f"\nÖsszes hiányzó érték: "
    f"{total_missing_values:,}"
)


# ------------------------------------------------------------
# 7. DUPLIKÁLT NAPOK
# ------------------------------------------------------------

# Egy Gold datasetben egy napnak
# pontosan egyszer kell szerepelnie.
duplicate_days = df.duplicated(
    subset=["date"]
).sum()


print()

print(
    f"Duplikált napok száma: "
    f"{duplicate_days:,}"
)


# ------------------------------------------------------------
# 8. NAPI SILVER REKORDSZÁM ELLENŐRZÉSE
# ------------------------------------------------------------

# A jelenlegi Passo Giau dataset:
#
#   24 óra × 25 rácspont
#   = 600 Silver rekord / nap
#
# Ezért minden Gold rekord row_count értékének
# 600-nak kell lennie.
EXPECTED_ROWS_PER_DAY = 600


# Megkeressük azokat a napokat,
# amelyek nem 600 Silver rekordból készültek.
invalid_row_counts = df[
    df["row_count"] != EXPECTED_ROWS_PER_DAY
]


print()

print(
    f"Nem {EXPECTED_ROWS_PER_DAY} Silver rekordból "
    f"készült napok száma: "
    f"{len(invalid_row_counts):,}"
)


# Ha van hibás nap,
# kiírjuk őket részletesen.
if not invalid_row_counts.empty:

    print()
    print("Hibás napok:")

    print(
        invalid_row_counts[
            [
                "date",
                "row_count",
            ]
        ]
    )


# ------------------------------------------------------------
# 9. ADATTÍPUSOK
# ------------------------------------------------------------

print()
print("Adattípusok:")
print(df.dtypes)


# ------------------------------------------------------------
# 10. ALAPVETŐ METEOROLÓGIAI TARTOMÁNYOK
# ------------------------------------------------------------

print()
print("Meteorológiai tartományok:")


# ------------------------------------------------------------
# Hőmérséklet
# ------------------------------------------------------------

# Legalacsonyabb napi regionális átlaghőmérséklet.
print(
    f"Napi átlaghőmérséklet minimum: "
    f"{df['avg_temp_c'].min():.2f} °C"
)


# Legmagasabb napi regionális átlaghőmérséklet.
print(
    f"Napi átlaghőmérséklet maximum: "
    f"{df['avg_temp_c'].max():.2f} °C"
)


# ------------------------------------------------------------
# Szél
# ------------------------------------------------------------

# A legmagasabb napi átlagos
# 10 méteres szélsebesség.
print(
    f"Maximum napi átlagos szélsebesség: "
    f"{df['avg_wind_speed_10m'].max():.2f} m/s"
)


# ------------------------------------------------------------
# Csapadék
# ------------------------------------------------------------

# A vizsgált ERA5 rácspontok napi csapadékösszegének
# legmagasabb térbeli átlaga.
#
# Ez a vizsgált régió átlagos napi
# csapadékösszegét reprezentálja.
print(
    f"Maximum régiós napi átlagos csapadék: "
    f"{df['avg_daily_precipitation_mm'].max():.3f} mm"
)


# Az év során előforduló legmagasabb
# napi csapadékösszeg egyetlen ERA5 rácsponton.
print(
    f"Maximum napi rácsponti csapadék: "
    f"{df['max_daily_precipitation_mm'].max():.3f} mm"
)


# ------------------------------------------------------------
# 11. ELSŐ REKORDOK
# ------------------------------------------------------------

print()
print("Első 5 rekord:")

print(
    df.head()
)


# ------------------------------------------------------------
# 12. VÉGSŐ VALIDÁCIÓ
# ------------------------------------------------------------

# Ha hiányzó érték van,
# hibával jelezzük.
if total_missing_values != 0:
    raise ValueError(
        f"A Gold dataset "
        f"{total_missing_values} hiányzó értéket tartalmaz."
    )


# Ha duplikált nap van,
# hibával jelezzük.
if duplicate_days != 0:
    raise ValueError(
        f"A Gold dataset "
        f"{duplicate_days} duplikált napot tartalmaz."
    )


# Ha nem teljes napot találunk,
# hibával jelezzük.
if not invalid_row_counts.empty:
    raise ValueError(
        "Nem minden Gold nap teljes Silver adatból készült."
    )


# 2025 nem szökőév,
# ezért pontosan 365 napi rekordot várunk.
if len(df) != 365:
    raise ValueError(
        f"Hibás napi rekordszám: "
        f"{len(df)} (várt: 365)"
    )


# ------------------------------------------------------------
# 13. ELLENŐRZÉS VÉGE
# ------------------------------------------------------------

print()
print("============================================")
print("ELLENŐRZÉS SIKERES")
print("============================================")

print(
    "A 2025-ös ERA5 Gold dataset "
    "szerkezetileg és tartalmilag valid."
)

print("============================================")