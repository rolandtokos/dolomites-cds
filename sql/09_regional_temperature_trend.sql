-- 09 - 1976–2025 átlaghőmérséklet-trend a 50 ERA5-rácspont egyenlő súlyú átlagára.
-- Egyenlő rácspontsúlyozás NEM területarányosan súlyozott Dolomitok-átlag.
-- A lineáris R^2 önmagában nem statisztikai szignifikancia.
-- Korábbi eredmény: +0.6509 Celsius-fok/évtized, R^2 = 0.8088.
WITH yearly AS (
  SELECT
    year,
    AVG(mean_temp_c) AS regional_mean_temp_c
  FROM `dolomites-weather-thesis-2026.weather_dolomites.gold_era5_annual_grid_1976_2025`
  GROUP BY year
)
SELECT
  COUNT(*) AS years,
  ROUND(MAX(IF(year = 1976, regional_mean_temp_c, NULL)), 3) AS temp_1976_c,
  ROUND(MAX(IF(year = 2025, regional_mean_temp_c, NULL)), 3) AS temp_2025_c,
  ROUND(AVG(IF(year BETWEEN 1976 AND 1985, regional_mean_temp_c, NULL)), 3)
    AS mean_1976_1985_c,
  ROUND(AVG(IF(year BETWEEN 2016 AND 2025, regional_mean_temp_c, NULL)), 3)
    AS mean_2016_2025_c,
  ROUND(
    AVG(IF(year BETWEEN 2016 AND 2025, regional_mean_temp_c, NULL))
    - AVG(IF(year BETWEEN 1976 AND 1985, regional_mean_temp_c, NULL)),
    3
  ) AS decade_mean_difference_c,
  ROUND(
    10 * SAFE_DIVIDE(
      COVAR_SAMP(CAST(year AS FLOAT64), regional_mean_temp_c),
      VAR_SAMP(CAST(year AS FLOAT64))
    ),
    4
  ) AS trend_c_per_decade,
  ROUND(POW(CORR(CAST(year AS FLOAT64), regional_mean_temp_c), 2), 4)
    AS r_squared
FROM yearly;
