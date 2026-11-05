-- 03 - Az 50 éves napi BigQuery-tábla integritásvizsgálata.
-- Elvárt: 50 év; 1976–2025; 913 150 rekord; 18 263 nap;
-- 0 duplikált dátum/rácspont pár, hiányzó adat, hibás óra, jelentős negatív csapadék.
WITH yearly AS (
  SELECT
    EXTRACT(YEAR FROM date) AS year,
    COUNT(*) AS records,
    COUNT(DISTINCT date) AS days,
    COUNT(DISTINCT TO_JSON_STRING(
      STRUCT(latitude, longitude)
    )) AS grid_points,
    COUNT(*) - COUNT(DISTINCT TO_JSON_STRING(
      STRUCT(date, latitude, longitude)
    )) AS duplicates,
    COUNTIF(hour_count IS NULL OR hour_count != 24) AS invalid_hours,
    COUNTIF(
      avg_temp_c IS NULL OR min_temp_c IS NULL OR max_temp_c IS NULL
      OR daily_precipitation_mm IS NULL OR avg_wind_speed_10m IS NULL
      OR max_wind_speed_10m IS NULL OR avg_u10 IS NULL OR avg_v10 IS NULL
      OR avg_surface_pressure_pa IS NULL
    ) AS missing_weather,
    COUNTIF(daily_precipitation_mm < -0.0001) AS significant_negative_precip
  FROM `dolomites-weather-thesis-2026.weather_dolomites.gold_era5_daily_grid_1976_2025`
  GROUP BY year
),
checked AS (
  SELECT
    *,
    DATE_DIFF(DATE(year + 1, 1, 1), DATE(year, 1, 1), DAY) AS expected_days
  FROM yearly
)
SELECT
  COUNT(*) AS years,
  MIN(year) AS first_year,
  MAX(year) AS last_year,
  SUM(records) AS total_records,
  SUM(days) AS total_days,
  SUM(expected_days) * 50 AS expected_records,
  SUM(duplicates) AS duplicate_pairs,
  SUM(invalid_hours) AS invalid_hours,
  SUM(missing_weather) AS missing_weather,
  SUM(significant_negative_precip) AS significant_negative_precip,
  COUNTIF(
    records != expected_days * 50 OR days != expected_days
    OR grid_points != 50 OR duplicates > 0 OR invalid_hours > 0
    OR missing_weather > 0 OR significant_negative_precip > 0
  ) AS problematic_years
FROM checked;
