# ERA5 lokális napi pipeline – futási összefoglaló

## Pipeline célja

Ez a prototípus azt demonstrálja, hogy az ERA5 NetCDF forrásadatokból
automatikusan előállítható egy elemzésre és későbbi BigQuery / ML feldolgozásra alkalmas adatkészlet.

## Pipeline lépések

1. Bemeneti NetCDF fájlok ellenőrzése
2. Instant és accumulated ERA5 változók beolvasása
3. Silver órás rácspontos tábla előállítása
4. Gold napi aggregált időjárási tábla előállítása
5. Grafikonok generálása
6. Futási összefoglaló készítése

## Fő eredmények

| Mutató | Érték |
|---|---:|
| Időintervallum kezdete | 2025-07-08 00:00:00+00:00 |
| Időintervallum vége | 2025-07-11 23:00:00+00:00 |
| Rácspontok száma | 25 |
| Silver sorok száma | 2400 |
| Gold napi rekordok száma | 4 |
| Átlaghőmérséklet minimuma | 7.69 °C |
| Átlaghőmérséklet maximuma | 11.41 °C |
| Legnagyobb napi átlagos szélsebesség | 1.94 m/s |
| Legnagyobb napi átlagos csapadék | 0.667 mm |

## Kimeneti fájlok

- `data/processed/silver_era5_hourly_grid.csv`
- `data/processed/gold_era5_daily_weather.csv`
- `reports/figures/daily_avg_temperature.png`
- `reports/figures/daily_avg_precipitation.png`
- `reports/figures/daily_avg_wind_speed.png`

## Következő lépés

A következő fejlesztési lépés a Gold és Silver táblák feltöltése Google Cloud Storage-ba,
majd BigQuery-be. Ezzel a lokális prototípusból GCP-alapú adatpipeline lesz.
