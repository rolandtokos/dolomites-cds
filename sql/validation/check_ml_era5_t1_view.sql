
-- ============================================================
-- DOLOMITES WEATHER
-- Vertex AI - T+1 training view validation
--
-- Ellenőrzések:
-- 1. Rekordszám adathalmazonként
-- 2. Rácspontok száma
-- 3. Időbeli lefedettség
-- 4. Hiányzó célváltozók
-- ============================================================

SELECT
  data_split,

  COUNT(*) AS record_count,

  COUNT(DISTINCT grid_id) AS grid_count,

  MIN(date) AS first_date,

  MAX(date) AS last_date,

  COUNTIF(
    target_temp_c IS NULL
  ) AS null_targets

FROM
  `dolomites-weather-thesis-2026.weather_dolomites.ml_era5_t1_training_view`

GROUP BY
  data_split

ORDER BY
  first_date;
