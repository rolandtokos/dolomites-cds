# ------------------------------------------------------------
# ERA5 TELJES DOLOMITOK ÉVES TÉRBELI ÖSSZEFOGLALÓ ELLENŐRZÉSE
# 2025
# ------------------------------------------------------------
#
# Ez a script ellenőrzi a teljes Dolomitok régió
# 2025-ös éves spatial summary datasetjét.
#
#
# Bemenet:
#
#   data/processed/yearly/
#       gold_era5_dolomites_spatial_summary_2025.parquet
#
#
# Várt struktúra:
#
#   50 ERA5 rácspont
#   × 1 éves összefoglaló rekord
#
#   = 50 rekord
#
#
# Vizsgáljuk:
#
#   - teljes rekordszámot,
#   - egyedi rácspontok számát,
#   - koordináta-tartományt,
#   - hiányzó értékeket,
#   - duplikált rácspontokat,
#   - day_count értékeket,
#   - alapvető meteorológiai tartományokat.
#
# ------------------------------------------------------------


# ------------------------------------------------------------
# IMPORTOK
# ------------------------------------------------------------

# Pandas:
# A Parquet dataset beolvasására
# és a validációs műveletekre használjuk.
import pandas as pd


# ------------------------------------------------------------
# 1. BEMENETI FÁJL
# ------------------------------------------------------------

FILE = (
    "data/processed/yearly/"
    "gold_era5_dolomites_spatial_summary_2025.parquet"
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
print("ERA5 2025 DOLOMITOK SPATIAL SUMMARY ELLENŐRZÉS")
print("============================================")


# Teljes rekordszám.
print(
    f"Sorok száma: "
    f"{len(df):,}"
)


# Oszlopnevek.
print(
    f"Oszlopok: "
    f"{list(df.columns)}"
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
    f"Rácspontok száma: "
    f"{grid_points:,}"
)


# ------------------------------------------------------------
# 5. KOORDINÁTA-TARTOMÁNY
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
# 6. NAPOK SZÁMA RÁCSPONTONKÉNT
# ------------------------------------------------------------

print()


print(
    f"Minimum day_count: "
    f"{df['day_count'].min()}"
)


print(
    f"Maximum day_count: "
    f"{df['day_count'].max()}"
)


# ------------------------------------------------------------
# 7. HIÁNYZÓ ÉRTÉKEK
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
# 8. DUPLIKÁLT RÁCSPONTOK
# ------------------------------------------------------------

duplicate_grid_points = (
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
    f"{duplicate_grid_points:,}"
)


# ------------------------------------------------------------
# 9. ADATTÍPUSOK
# ------------------------------------------------------------

print()
print("Adattípusok:")


print(
    df.dtypes
)


# ------------------------------------------------------------
# 10. HŐMÉRSÉKLETI TARTOMÁNYOK
# ------------------------------------------------------------

print()
print("Hőmérsékleti tartományok:")


# Legalacsonyabb éves átlaghőmérséklet
# az összes ERA5 rácspont között.
print(
    f"Éves átlaghőmérséklet minimum: "
    f"{df['annual_avg_temp_c'].min():.3f} °C"
)


# Legmagasabb éves átlaghőmérséklet
# az összes ERA5 rácspont között.
print(
    f"Éves átlaghőmérséklet maximum: "
    f"{df['annual_avg_temp_c'].max():.3f} °C"
)


# Az egész év legalacsonyabb
# rácsponti hőmérséklete.
print(
    f"Abszolút éves minimum: "
    f"{df['annual_min_temp_c'].min():.3f} °C"
)


# Az egész év legmagasabb
# rácsponti hőmérséklete.
print(
    f"Abszolút éves maximum: "
    f"{df['annual_max_temp_c'].max():.3f} °C"
)


# ------------------------------------------------------------
# 11. CSAPADÉK TARTOMÁNYOK
# ------------------------------------------------------------

print()
print("Csapadék tartományok:")


# Legkisebb éves csapadékösszeg
# az 50 rácspont között.
print(
    f"Éves csapadék minimum: "
    f"{df['annual_total_precipitation_mm'].min():.3f} mm"
)


# Legnagyobb éves csapadékösszeg
# az 50 rácspont között.
print(
    f"Éves csapadék maximum: "
    f"{df['annual_total_precipitation_mm'].max():.3f} mm"
)


# Legnagyobb egyetlen napi csapadékérték
# bármelyik rácsponton.
print(
    f"Maximum napi csapadék: "
    f"{df['max_daily_precipitation_mm'].max():.3f} mm"
)


# ------------------------------------------------------------
# 12. SZÉL
# ------------------------------------------------------------

print()
print("Szél tartományok:")


print(
    f"Éves átlagos szélsebesség minimum: "
    f"{df['annual_avg_wind_speed_10m'].min():.3f} m/s"
)


print(
    f"Éves átlagos szélsebesség maximum: "
    f"{df['annual_avg_wind_speed_10m'].max():.3f} m/s"
)


print(
    f"Maximum szélsebesség a teljes munkaterületen: "
    f"{df['annual_max_wind_speed_10m'].max():.3f} m/s"
)


# ------------------------------------------------------------
# 13. FELSZÍNI LÉGNYOMÁS
# ------------------------------------------------------------

print()
print("Felszíni légnyomás:")


print(
    f"Éves átlagos felszíni légnyomás minimum: "
    f"{df['annual_avg_surface_pressure_pa'].min():.3f} Pa"
)


print(
    f"Éves átlagos felszíni légnyomás maximum: "
    f"{df['annual_avg_surface_pressure_pa'].max():.3f} Pa"
)


# ------------------------------------------------------------
# 14. ELSŐ REKORDOK
# ------------------------------------------------------------

print()
print("Első 5 rekord:")


print(
    df.head()
)


# ------------------------------------------------------------
# 15. VÉGSŐ VALIDÁCIÓ
# ------------------------------------------------------------


# A jelenlegi ERA5 bounding box:
#
#   5 latitude
#   × 10 longitude
#
#   = 50 rácspont.
EXPECTED_GRID_POINTS = 50


# 2025 nem szökőév.
EXPECTED_DAYS = 365


# ------------------------------------------------------------
# Rekordszám
# ------------------------------------------------------------

if len(df) != EXPECTED_GRID_POINTS:

    raise ValueError(
        f"Hibás spatial summary rekordszám: "
        f"{len(df):,} "
        f"(várt: {EXPECTED_GRID_POINTS:,})"
    )


# ------------------------------------------------------------
# Egyedi rácspontok
# ------------------------------------------------------------

if grid_points != EXPECTED_GRID_POINTS:

    raise ValueError(
        f"Hibás rácspontszám: "
        f"{grid_points} "
        f"(várt: {EXPECTED_GRID_POINTS})"
    )


# ------------------------------------------------------------
# Napok teljessége
# ------------------------------------------------------------

invalid_day_counts = (
    df[
        df["day_count"] != EXPECTED_DAYS
    ]
)


if not invalid_day_counts.empty:

    raise ValueError(
        f"Nem minden ERA5 rácspont "
        f"{EXPECTED_DAYS} napból készült."
    )


# ------------------------------------------------------------
# Hiányzó értékek
# ------------------------------------------------------------

if total_missing_values != 0:

    raise ValueError(
        f"A spatial summary dataset "
        f"{total_missing_values} "
        f"hiányzó értéket tartalmaz."
    )


# ------------------------------------------------------------
# Duplikáció
# ------------------------------------------------------------

if duplicate_grid_points != 0:

    raise ValueError(
        f"A spatial summary dataset "
        f"{duplicate_grid_points} "
        f"duplikált rácspontot tartalmaz."
    )


# ------------------------------------------------------------
# Negatív csapadék ellenőrzése
# ------------------------------------------------------------

negative_annual_precipitation = (
    df[
        "annual_total_precipitation_mm"
    ]
    < 0
).sum()


if negative_annual_precipitation != 0:

    raise ValueError(
        f"{negative_annual_precipitation} rácspontnál "
        f"negatív éves csapadék található."
    )


# ------------------------------------------------------------
# 16. ELLENŐRZÉS VÉGE
# ------------------------------------------------------------

print()
print("============================================")
print("ELLENŐRZÉS SIKERES")
print("============================================")


print(
    "A teljes Dolomitok 2025-ös ERA5 "
    "éves spatial summary dataset "
    "szerkezetileg valid."
)


print("============================================")