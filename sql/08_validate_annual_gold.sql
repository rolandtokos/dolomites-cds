-- 08 - Az éves Gold tábla validálása.
-- Elvárt: 2500 éves rácspontrekord, 50 év, 50 rácspont;
-- 913 150 forrásrekord, 0 hiányos rácspont-év;
-- 58 361 negatív csapadék korrekció.
SELECT
  COUNT(*) AS annual_records,
  COUNT(DISTINCT year) AS years,
  COUNT(DISTINCT TO_JSON_STRING(
    STRUCT(latitude, longitude)
  )) AS grid_points,
  SUM(days_present) AS source_daily_records,
  COUNTIF(
    days_present != DATE_DIFF(DATE(year + 1, 1, 1), DATE(year, 1, 1), DAY)
  ) AS incomplete_grid_years,
  SUM(negative_precip_corrections) AS negative_precip_corrections
FROM `dolomites-weather-thesis-2026.weather_dolomites.gold_era5_annual_grid_1976_2025`;
