
-- ============================================================
-- DOLOMITES WEATHER
-- 2027-2031 homersekleti elorejelzes
-- Historikus eves adatok minosegellenorzese
--
-- Elvart:
--   50 ev (1976-2025)
--   50 racspont evente
--   2500 rekord
--   Hianyzok es duplikaciok nelkul
--   Teljes napi es oras lefedettseg
-- ============================================================

WITH yearly_checks AS (
  SELECT
    year,

    COUNT(*) AS record_count,

    COUNT(DISTINCT FORMAT(
      '%.6f|%.6f',
      latitude,
      longitude
    )) AS unique_grid_count,

    COUNTIF(
      year IS NULL
      OR latitude IS NULL
      OR longitude IS NULL
      OR mean_temp_c IS NULL
      OR days_present IS NULL
      OR hours_present IS NULL
    ) AS missing_records,

    COUNTIF(
      year_start_date IS NULL
      OR year_start_date != DATE(year, 1, 1)
    ) AS invalid_dates,

    COUNTIF(
      days_present != DATE_DIFF(
        DATE(year + 1, 1, 1),
        DATE(year, 1, 1),
        DAY
      )
      OR hours_present != 24 * DATE_DIFF(
        DATE(year + 1, 1, 1),
        DATE(year, 1, 1),
        DAY
      )
    ) AS incomplete_records

  FROM
    `dolomites-weather-thesis-2026.weather_dolomites.gold_era5_annual_grid_1976_2025`

  GROUP BY year
)

SELECT
  COUNT(*) AS total_years,

  MIN(year) AS first_year,
  MAX(year) AS last_year,

  SUM(record_count) AS total_records,

  MIN(unique_grid_count) AS min_grids_per_year,
  MAX(unique_grid_count) AS max_grids_per_year,

  SUM(missing_records) AS missing_records,
  SUM(invalid_dates) AS invalid_dates,
  SUM(incomplete_records) AS incomplete_records,

  COUNTIF(
    record_count != 50
    OR unique_grid_count != 50
  ) AS invalid_years,

  CASE
    WHEN COUNT(*) = 50
      AND MIN(year) = 1976
      AND MAX(year) = 2025
      AND SUM(record_count) = 2500
      AND MIN(unique_grid_count) = 50
      AND MAX(unique_grid_count) = 50
      AND SUM(missing_records) = 0
      AND SUM(invalid_dates) = 0
      AND SUM(incomplete_records) = 0
      AND COUNTIF(
        record_count != 50
        OR unique_grid_count != 50
      ) = 0

    THEN 'PASS'
    ELSE 'FAIL'
  END AS qc_status

FROM yearly_checks;
