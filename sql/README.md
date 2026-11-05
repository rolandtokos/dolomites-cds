# Dolomites Weather – BigQuery SQL (1976–2025)

A korábban a terminálban lefuttatott / javasolt BigQuery SQL-lekérdezések verziókezelhető változatai.

- `01_*`, `04_*`, `07_*`: DDL/CTAS, új táblát hoznak létre **csak ha még nincs ilyen**. A meglévő táblákat NEM frissítik, NEM írják felül. Nem szükséges újra futtatni őket.
- `02_*`, `03_*`, `05_*`, `06_*`, `08_*`: csak SELECT alapú integritásvizsgálatok.
- `09_*`: a már lefuttatott 50 éves hőmérsékleti trend dokumentált SQL-je.
- `10_*`, `11_*`: további rácsponti trendvizsgálatok (még nem ellenőrzött eredmények).

## Futtatás

A projekt gyökerében:

```bash
bq --project_id=dolomites-weather-thesis-2026 --location=EU query --use_legacy_sql=false --format=pretty < sql/11_temperature_grid_trend_summary.sql
```

Vagy a SQL-fájl tartalma a BigQuery Studio SQL szerkesztőjébe másolható (csak az SQL, nem a `bq` parancs).

## Adatbetöltés (nem SQL)

A GCS -> BigQuery adatbetöltés az eredeti munkában `bq load` CLI-parancsokkal történt:
- 1976 külön próba: 18 300 rekord.
- 1977–2025 további 49 éves CSV egyszeri hozzáfűzése: összesen 913 150 rekord.
- A `2025_04_01_to_2025_04_04.csv` tesztfájlt nem töltöttük be.

**NE futtasd újra az egyszeri `bq load --noreplace` feltöltéseket:** megduplázhatják az adatokat. A teljes GCS oldali fájlintegritás-ellenőrző Python script már a repóban van: `scripts/audit_historical_gcs_daily.py`.

## Eredeti, ellenőrzött kimenetek

- Napi: 913 150 rekord, 18 263 nap, 50 év, 0 hibás év.
- Havi: 30 000 rekord, 600 hónap, 0 hiányos rácspont-hónap.
- Éves: 2500 rekord, 50 év, 0 hiányos rácspont-év.
- 58 361 apró negatív napi csapadék: 0.174625 mm összes korrekció 2500 rácspont-éven.
- 50 rácspont egyenlő súlyú hőmérsékleti trendje: +0.6509 Celsius-fok/évtized; R² = 0.8088. Statisztikai robusztusságot még vizsgálni kell.
