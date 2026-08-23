# ------------------------------------------------------------
# ÉVES ERA5 GOLD PARQUET ELLENŐRZÉSE
# ------------------------------------------------------------
#
# Ez a script ellenőrzi a teljes 2025-ös Gold Parquet fájlt.
#
# Vizsgáljuk:
#   - napi rekordok számát,
#   - időintervallumot,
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
FILE = "data/processed/yearly/gold_era5_daily_weather_2025.parquet"


# ------------------------------------------------------------
# 2. PARQUET BEOLVASÁSA
# ------------------------------------------------------------

# A Gold Parquet fájl betöltése pandas DataFrame-be.
df = pd.read_parquet(FILE)


# ------------------------------------------------------------
# 3. ALAPVETŐ INFORMÁCIÓK
# ------------------------------------------------------------

print()
print("============================================")
print("ERA5 2025 GOLD PARQUET ELLENŐRZÉS")
print("============================================")

# Teljes napi rekordmennyiség.
print(f"Sorok száma: {len(df):,}")

# Oszlopnevek kiírása.
print(f"Oszlopok: {list(df.columns)}")


# ------------------------------------------------------------
# 4. IDŐINTERVALLUM
# ------------------------------------------------------------

# Első nap.
print(f"Első nap: {df['date'].min()}")

# Utolsó nap.
print(f"Utolsó nap: {df['date'].max()}")


# ------------------------------------------------------------
# 5. HIÁNYZÓ ÉRTÉKEK
# ------------------------------------------------------------

# Megszámoljuk minden oszlopban
# a hiányzó értékeket.
missing_values = df.isna().sum()

print()
print("Hiányzó értékek:")
print(missing_values)


# ------------------------------------------------------------
# 6. DUPLIKÁLT NAPOK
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
# 7. NAPI SILVER REKORDSZÁM ELLENŐRZÉSE
# ------------------------------------------------------------

# Egy teljes nap:
#
#   24 óra × 25 rácspont
#   = 600 Silver rekord
#
# Ezért minden Gold rekord row_count értékének
# 600-nak kell lennie.
invalid_row_counts = df[
    df["row_count"] != 600
]

print()
print(
    f"Nem 600 Silver rekordból készült napok száma: "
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
# 8. ADATTÍPUSOK
# ------------------------------------------------------------

print()
print("Adattípusok:")
print(df.dtypes)


# ------------------------------------------------------------
# 9. ALAPVETŐ METEOROLÓGIAI TARTOMÁNYOK
# ------------------------------------------------------------

print()
print("Meteorológiai tartományok:")


# ------------------------------------------------------------
# Hőmérséklet
# ------------------------------------------------------------

print(
    f"Napi átlaghőmérséklet minimum: "
    f"{df['avg_temp_c'].min():.2f} °C"
)

print(
    f"Napi átlaghőmérséklet maximum: "
    f"{df['avg_temp_c'].max():.2f} °C"
)


# ------------------------------------------------------------
# Szél
# ------------------------------------------------------------

print(
    f"Maximum napi átlagos szélsebesség: "
    f"{df['avg_wind_speed_10m'].max():.2f} m/s"
)


# ------------------------------------------------------------
# Csapadék
# ------------------------------------------------------------

# A vizsgált 25 ERA5 rácspont napi csapadékösszegének
# legmagasabb térbeli átlaga.
print(
    f"Maximum régiós napi átlagos csapadék: "
    f"{df['avg_daily_precipitation_mm'].max():.3f} mm"
)

# Az év során előforduló legnagyobb
# napi csapadékösszeg egyetlen rácsponton.
print(
    f"Maximum napi rácsponti csapadék: "
    f"{df['max_daily_precipitation_mm'].max():.3f} mm"
)


# ------------------------------------------------------------
# 10. ELSŐ REKORDOK
# ------------------------------------------------------------

print()
print("Első 5 rekord:")
print(df.head())


# ------------------------------------------------------------
# 11. VÉGSŐ ELLENŐRZÉSEK
# ------------------------------------------------------------

# 2025 nem szökőév, ezért 365 napot várunk.
if len(df) != 365:
    raise ValueError(
        f"Hibás napi rekordszám: {len(df)} "
        f"(várt: 365)"
    )

# Nem lehet hiányzó érték.
if df.isna().sum().sum() != 0:
    raise ValueError(
        "A Gold dataset hiányzó értékeket tartalmaz."
    )

# Nem lehet duplikált nap.
if duplicate_days != 0:
    raise ValueError(
        f"Duplikált napok száma: {duplicate_days}"
    )

# Minden napnak 600 Silver rekordból kell készülnie.
if not invalid_row_counts.empty:
    raise ValueError(
        "Nem minden Gold nap készült "
        "600 Silver rekordból."
    )


# ------------------------------------------------------------
# 12. ELLENŐRZÉS VÉGE
# ------------------------------------------------------------

print()
print("============================================")
print("ELLENŐRZÉS SIKERES")
print("============================================")
print(
    "A 2025-ös ERA5 Gold dataset "
    "szerkezetileg valid."
)
print("============================================")