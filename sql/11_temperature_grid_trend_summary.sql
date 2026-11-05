-- 11 - Rácspontonkénti trendek összefoglalása (korábbi javasolt lekérdezés).
-- Elvárt: 50 teljes rácspont; a trendértékek még mérendők.
WITH grid_trends AS (
  SELECT
    latitude,
    longitude,
    COUNT(*) AS years,
    10 * SAFE_DIVIDE(
      COVAR_SAMP(CAST(year AS FLOAT64), mean_temp_c),
      VAR_SAMP(CAST(year AS FLOAT64))
    ) AS trend_c_per_decade,
    POW(CORR(CAST(year AS FLOAT64), mean_temp_c), 2) AS r_squared
  FROM `dolomites-weather-thesis-2026.weather_dolomites.gold_era5_annual_grid_1976_2025`
  GROUP BY latitude, longitude
)
SELECT
  COUNT(*) AS total_grid_points,
  COUNTIF(years = 50) AS complete_grid_points,
  COUNTIF(trend_c_per_decade > 0) AS warming_grid_points,
  COUNTIF(trend_c_per_decade < 0) AS cooling_grid_points,
  ROUND(MIN(trend_c_per_decade), 4) AS min_trend_c_per_decade,
  ROUND(MAX(trend_c_per_decade), 4) AS max_trend_c_per_decade,
  ROUND(AVG(trend_c_per_decade), 4) AS avg_trend_c_per_decade,
  ROUND(AVG(r_squared), 4) AS mean_r_squared
FROM grid_trends;
