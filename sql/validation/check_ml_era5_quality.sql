
-- ============================================================
-- DOLOMITES WEATHER
-- Vertex AI - ML data quality validation
--
-- Ellenőrzések:
-- 1. Teljes rekordszám
-- 2. Duplikált dátum-rácspont kombinációk
-- 3. Hiányzó feature- és célértékek
-- 4. Hibás adatfelosztások
--
-- Elvárt:
-- total_records      = 910650
-- duplicate_records  = 0
-- records_with_nulls = 0
-- invalid_splits     = 0
-- ============================================================

SELECT

  COUNT(*) AS total_records,

  -- Duplikált dátum-rácspont kombinációk.
  COUNT(*) - COUNT(
    DISTINCT CONCAT(
      grid_id,
      '|',
      CAST(date AS STRING)
    )
  ) AS duplicate_records,

  -- Hiányzó bemeneti és célváltozók.
  COUNTIF(
    avg_temp_c IS NULL
    OR min_temp_c IS NULL
    OR max_temp_c IS NULL
    OR daily_precipitation_mm IS NULL
    OR avg_wind_speed_10m IS NULL
    OR avg_surface_pressure_pa IS NULL
    OR temp_lag_1 IS NULL
    OR temp_lag_3 IS NULL
    OR temp_lag_7 IS NULL
    OR temp_lag_29 IS NULL
    OR precip_lag_1 IS NULL
    OR precip_lag_7 IS NULL
    OR wind_lag_1 IS NULL
    OR temp_mean_7d IS NULL
    OR temp_mean_30d IS NULL
    OR precip_sum_7d IS NULL
    OR day_of_year_sin IS NULL
    OR day_of_year_cos IS NULL
    OR year IS NULL
    OR temp_t1_c IS NULL
    OR temp_t3_c IS NULL
    OR temp_t7_c IS NULL
  ) AS records_with_nulls,

  -- Adatfelosztás ellenőrzése.
  COUNTIF(
    data_split IS NULL
    OR data_split NOT IN (
      'train',
      'validation',
      'test'
    )
  ) AS invalid_splits

FROM
  `dolomites-weather-thesis-2026.weather_dolomites.ml_era5_daily_features`;
