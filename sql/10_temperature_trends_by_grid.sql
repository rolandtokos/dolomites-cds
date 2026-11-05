-- 10 - 50 éves átlaghőmérsékleti lineáris trend minden rácspontban.
-- Az egyes rácspontok eltérő felmelegedési ütemének vizsgálatához.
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
  latitude,
  longitude,
  years,
  ROUND(trend_c_per_decade, 4) AS trend_c_per_decade,
  ROUND(r_squared, 4) AS r_squared
FROM grid_trends
ORDER BY trend_c_per_decade DESC, latitude, longitude;
