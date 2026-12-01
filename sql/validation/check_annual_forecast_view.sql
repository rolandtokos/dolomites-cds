
-- ============================================================
-- DOLOMITES WEATHER
-- Vertex AI - 2027-2031 klimatologiai elorejelzes
--
-- ML-adatnezet ellenorzese racspontonkent
--
-- Elvart:
-- 50 racspont
-- 50 ev / racspont
-- 1976-2025
-- 2500 rekord
-- Nulla hianyzo vagy duplikalt rekord
-- ============================================================

WITH grid_checks AS (
  SELECT
    grid_id,

    COUNT(*) AS records_per_grid,
    COUNT(DISTINCT year) AS unique_years,

    MIN(year) AS first_year,
    MAX(year) AS last_year,

    COUNTIF(
      target_temp_c IS NULL
      OR latitude IS NULL
      OR longitude IS NULL
      OR year IS NULL
    ) AS missing_values,

    COUNT(*) - COUNT(DISTINCT year)
      AS duplicate_years

  FROM
    `dolomites-weather-thesis-2026.weather_dolomites.ml_era5_annual_forecast_view`

  GROUP BY grid_id
)

SELECT
  COUNT(*) AS total_grids,

  SUM(records_per_grid) AS total_records,

  MIN(records_per_grid) AS min_records_per_grid,
  MAX(records_per_grid) AS max_records_per_grid,

  SUM(missing_values) AS missing_values,
  SUM(duplicate_years) AS duplicate_years,

  COUNTIF(
    records_per_grid != 50
    OR unique_years != 50
    OR first_year != 1976
    OR last_year != 2025
  ) AS invalid_grids,

  CASE
    WHEN COUNT(*) = 50
      AND SUM(records_per_grid) = 2500
      AND MIN(records_per_grid) = 50
      AND MAX(records_per_grid) = 50
      AND SUM(missing_values) = 0
      AND SUM(duplicate_years) = 0
      AND COUNTIF(
        records_per_grid != 50
        OR unique_years != 50
        OR first_year != 1976
        OR last_year != 2025
      ) = 0
    THEN 'PASS'
    ELSE 'FAIL'
  END AS qc_status

FROM grid_checks;
