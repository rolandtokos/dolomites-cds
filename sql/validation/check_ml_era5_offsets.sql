
-- ============================================================
-- DOLOMITES WEATHER
-- Vertex AI - ML temporal offset validation
--
-- Ellenőrzések:
-- 1. T+1 napos célváltozó helyessége
-- 2. T+3 napos célváltozó helyessége
-- 3. T+7 napos célváltozó helyessége
-- 4. 29 napos késleltetés helyessége
--
-- Elvárt eredmény:
-- 910650 ellenőrzött rekord, minden hibaszámláló 0.
-- ============================================================

WITH source_data AS (
  SELECT
    date,

    FORMAT(
      '%.8f|%.8f',
      latitude,
      longitude
    ) AS grid_id,

    avg_temp_c

  FROM
    `dolomites-weather-thesis-2026.weather_dolomites.gold_era5_daily_grid_1976_2025`

  WHERE
    date BETWEEN DATE '1976-01-01'
             AND DATE '2025-12-31'
    AND hour_count = 24
)

SELECT

  COUNT(*) AS checked_records,

  -- T+1 nap.
  COUNTIF(
    s1.date IS NULL
    OR f.temp_t1_c IS DISTINCT FROM s1.avg_temp_c
  ) AS invalid_t1,

  -- T+3 nap.
  COUNTIF(
    s3.date IS NULL
    OR f.temp_t3_c IS DISTINCT FROM s3.avg_temp_c
  ) AS invalid_t3,

  -- T+7 nap.
  COUNTIF(
    s7.date IS NULL
    OR f.temp_t7_c IS DISTINCT FROM s7.avg_temp_c
  ) AS invalid_t7,

  -- 29 nappal korábbi hőmérséklet.
  COUNTIF(
    s29.date IS NULL
    OR f.temp_lag_29 IS DISTINCT FROM s29.avg_temp_c
  ) AS invalid_lag29

FROM
  `dolomites-weather-thesis-2026.weather_dolomites.ml_era5_daily_features` AS f

LEFT JOIN source_data AS s1
  ON f.grid_id = s1.grid_id
  AND s1.date = DATE_ADD(f.date, INTERVAL 1 DAY)

LEFT JOIN source_data AS s3
  ON f.grid_id = s3.grid_id
  AND s3.date = DATE_ADD(f.date, INTERVAL 3 DAY)

LEFT JOIN source_data AS s7
  ON f.grid_id = s7.grid_id
  AND s7.date = DATE_ADD(f.date, INTERVAL 7 DAY)

LEFT JOIN source_data AS s29
  ON f.grid_id = s29.grid_id
  AND s29.date = DATE_SUB(f.date, INTERVAL 29 DAY);
