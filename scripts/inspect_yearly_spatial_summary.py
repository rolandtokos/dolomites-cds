# ------------------------------------------------------------
# ERA5 ÉVES TÉRBELI ÖSSZESÍTÉS ELLENŐRZÉSE
# PASSO GIAU / DOLOMITOK – 2025
# ------------------------------------------------------------
#
# Ez a script ellenőrzi a 25 rácspontos
# éves térbeli összesítést.
#
# Vizsgáljuk:
#
#   - teljes rekordszámot,
#   - rácspontok számát,
#   - hiányzó értékeket,
#   - duplikált koordinátákat,
#   - napi rekordok számát rácspontonként,
#   - meteorológiai értéktartományokat.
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
    "gold_era5_spatial_summary_2025.parquet"
)


# ------------------------------------------------------------
# 2. PARQUET BEOLVASÁSA
# ------------------------------------------------------------

df = pd.read_parquet(FILE)


# ------------------------------------------------------------
# 3. ALAPINFORMÁCIÓK
# ------------------------------------------------------------

print()
print("============================================")
print("ERA5 2025 TÉRBELI ÖSSZESÍTÉS ELLENŐRZÉS")
print("============================================")

print(
    f"Sorok száma: {len(df):,}"
)

print(
    f"Oszlopok: {list(df.columns)}"
)


# ------------------------------------------------------------
# 4. RÁCSPONTOK SZÁMA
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
# 5. HIÁNYZÓ ÉRTÉKEK
# ------------------------------------------------------------

missing_values = df.isna().sum()

print()
print("Hiányzó értékek:")
print(missing_values)

total_missing_values = (
    missing_values.sum()
)

print(
    f"\nÖsszes hiányzó érték: "
    f"{total_missing_values:,}"
)


# ------------------------------------------------------------
# 6. DUPLIKÁLT KOORDINÁTÁK
# ------------------------------------------------------------

duplicate_points = (
    df
    .duplicated(
        subset=[
            "latitude",
            "longitude",
        ]
    )
    .sum()
)

print()

print(
    f"Duplikált rácspontok száma: "
    f"{duplicate_points:,}"
)


# ------------------------------------------------------------
# 7. NAPI REKORDSZÁM ELLENŐRZÉSE
# ------------------------------------------------------------

# 2025-ben minden rácspontnak
# 365 napi Gold Grid rekordból kellett készülnie.
invalid_day_counts = df[
    df["day_count"] != 365
]

print()

print(
    f"Nem 365 napból készült "
    f"rácspontok száma: "
    f"{len(invalid_day_counts):,}"
)


# ------------------------------------------------------------
# 8. ADATTÍPUSOK
# ------------------------------------------------------------

print()
print("Adattípusok:")
print(df.dtypes)


# ------------------------------------------------------------
# 9. METEOROLÓGIAI TARTOMÁNYOK
# ------------------------------------------------------------

print()
print("Meteorológiai tartományok:")

print(
    f"Éves átlaghőmérséklet minimum: "
    f"{df['annual_avg_temp_c'].min():.3f} °C"
)

print(
    f"Éves átlaghőmérséklet maximum: "
    f"{df['annual_avg_temp_c'].max():.3f} °C"
)

print(
    f"Éves csapadék minimum: "
    f"{df['annual_total_precipitation_mm'].min():.3f} mm"
)

print(
    f"Éves csapadék maximum: "
    f"{df['annual_total_precipitation_mm'].max():.3f} mm"
)

print(
    f"Legnagyobb napi csapadék: "
    f"{df['max_daily_precipitation_mm'].max():.3f} mm"
)


# ------------------------------------------------------------
# 10. ELSŐ REKORDOK
# ------------------------------------------------------------

print()
print("Első 5 rekord:")
print(
    df.head()
)


# ------------------------------------------------------------
# 11. VÉGSŐ VALIDÁCIÓ
# ------------------------------------------------------------

# Pontosan 25 rácspontot várunk.
if len(df) != 25:

    raise ValueError(
        f"Hibás rekordszám: "
        f"{len(df)} "
        f"(várt: 25)"
    )


if grid_points != 25:

    raise ValueError(
        f"Hibás rácspontszám: "
        f"{grid_points} "
        f"(várt: 25)"
    )


# Nem lehet hiányzó érték.
if total_missing_values != 0:

    raise ValueError(
        f"A térbeli dataset "
        f"{total_missing_values} "
        f"hiányzó értéket tartalmaz."
    )


# Nem lehet duplikált koordináta.
if duplicate_points != 0:

    raise ValueError(
        f"Duplikált rácspontok száma: "
        f"{duplicate_points}"
    )


# Minden rácspontnak 365 napból kell készülnie.
if not invalid_day_counts.empty:

    raise ValueError(
        "Nem minden rácspont "
        "365 napi rekordból készült."
    )


# ------------------------------------------------------------
# 12. ELLENŐRZÉS VÉGE
# ------------------------------------------------------------

print()
print("============================================")
print("ELLENŐRZÉS SIKERES")
print("============================================")

print(
    "A 2025-ös ERA5 éves térbeli "
    "összesítés szerkezetileg valid."
)

print("============================================")