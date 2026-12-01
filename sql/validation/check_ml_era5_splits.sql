
-- ============================================================
-- DOLOMITES WEATHER
-- Vertex AI - ML dataset split validation
--
-- Ellenőrzések:
-- 1. Train / validation / test rekordszámok
-- 2. Rácspontok száma
-- 3. Időbeli lefedettség
-- ============================================================

SELECT
  data_split,

  COUNT(*) AS record_count,

  COUNT(DISTINCT grid_id) AS grid_count,

  MIN(date) AS first_date,

  MAX(date) AS last_date

FROM
  `dolomites-weather-thesis-2026.weather_dolomites.ml_era5_daily_features`

GROUP BY
  data_split

ORDER BY
  first_date;
