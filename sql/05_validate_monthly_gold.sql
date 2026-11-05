-- 05 - A havi Gold tábla validálása.
-- Elvárt: 30 000 rekord, 600 hónap, 50 rácspont,
-- 913 150 forrásrekord, 0 hiányos rácspont-hónap.
-- A korábban mért negatív csapadékértékek darabszáma: 58 361.
SELECT
  COUNT(*) AS monthly_records,
  COUNT(DISTINCT month_start_date) AS months,
  COUNT(DISTINCT TO_JSON_STRING(
    STRUCT(latitude, longitude)
  )) AS grid_points,
  SUM(days_present) AS source_daily_records,
  COUNTIF(
    days_present != EXTRACT(DAY FROM LAST_DAY(month_start_date))
  ) AS incomplete_grid_months,
  SUM(negative_precip_corrections) AS tiny_negative_precip_values
FROM `dolomites-weather-thesis-2026.weather_dolomites.gold_era5_monthly_grid_1976_2025`;
