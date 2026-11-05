-- 06 - Negatív napi csapadékértékek nullára korrekciójának hatása.
-- A total_correction_mm a 2500 rácspont-év összesített értéke,
-- NEM egyetlen helyszín csapadéktöbblete.
-- Korábbi eredmény: 58 361 rekord; min -1.4901161193847656E-5 mm;
-- összes korrekció 0.174625 mm.
WITH annual_grid AS (
  SELECT
    EXTRACT(YEAR FROM date) AS year,
    latitude,
    longitude,
    COUNTIF(daily_precipitation_mm < 0) AS negative_days,
    MIN(daily_precipitation_mm) AS min_precip_mm,
    SUM(IF(daily_precipitation_mm < 0, -daily_precipitation_mm, 0))
      AS correction_mm
  FROM `dolomites-weather-thesis-2026.weather_dolomites.gold_era5_daily_grid_1976_2025`
  GROUP BY year, latitude, longitude
)
SELECT
  SUM(negative_days) AS negative_records,
  MIN(min_precip_mm) AS minimum_precip_mm,
  ROUND(SUM(correction_mm), 6) AS total_correction_mm,
  ROUND(AVG(correction_mm), 8) AS mean_correction_per_grid_year_mm,
  ROUND(MAX(correction_mm), 8) AS max_correction_per_grid_year_mm
FROM annual_grid;
