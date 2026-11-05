-- 02 - Az első, 1976-os GCS -> BigQuery próbabelöltés ellenőrzése.
-- Elvárt: 18 300 rekord, 366 nap, 50 rácspont, 0 duplikáció, 0 hibás óraszám.
-- Megőrzött ellenőrzés; jelenleg az összes év betöltött.
SELECT
  COUNT(*) AS records,
  COUNT(DISTINCT date) AS unique_days,
  COUNT(DISTINCT TO_JSON_STRING(STRUCT(latitude, longitude))) AS grid_points,
  COUNT(*) - COUNT(DISTINCT TO_JSON_STRING(
    STRUCT(date, latitude, longitude)
  )) AS duplicate_pairs,
  COUNTIF(hour_count IS NULL OR hour_count != 24) AS invalid_hour_counts,
  MIN(date) AS first_date,
  MAX(date) AS last_date
FROM `dolomites-weather-thesis-2026.weather_dolomites.gold_era5_daily_grid_1976_2025`
WHERE date >= DATE '1976-01-01'
  AND date < DATE '1977-01-01';
