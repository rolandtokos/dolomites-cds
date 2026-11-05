-- 07 - Éves Gold Grid tábla közvetlenül a napi Gold adatokból.
-- Elvárt: 50 év x 50 rácspont = 2500 rekord.
-- Napokkal súlyozott éves átlag: AVG(napi átlag), nem a 12 havi átlag számtani közepe.
-- FIGYELEM: IF NOT EXISTS miatt meglévő tábla esetén NEM frissít.
CREATE TABLE IF NOT EXISTS
  `dolomites-weather-thesis-2026.weather_dolomites.gold_era5_annual_grid_1976_2025`
OPTIONS (
  description = 'Dolomitok ERA5 eves klimastatisztikak, 1976-2025, 50 racspont'
)
AS
SELECT
  DATE_TRUNC(date, YEAR) AS year_start_date,
  EXTRACT(YEAR FROM date) AS year,
  latitude,
  longitude,
  COUNT(*) AS days_present,
  SUM(hour_count) AS hours_present,
  AVG(avg_temp_c) AS mean_temp_c,
  AVG(min_temp_c) AS mean_daily_min_temp_c,
  AVG(max_temp_c) AS mean_daily_max_temp_c,
  MIN(min_temp_c) AS absolute_min_temp_c,
  MAX(max_temp_c) AS absolute_max_temp_c,
  SUM(GREATEST(daily_precipitation_mm, 0)) AS total_precipitation_mm,
  AVG(avg_wind_speed_10m) AS mean_wind_speed_10m,
  MAX(max_wind_speed_10m) AS max_wind_speed_10m,
  AVG(avg_u10) AS mean_u10,
  AVG(avg_v10) AS mean_v10,
  AVG(avg_surface_pressure_pa) AS mean_surface_pressure_pa,
  COUNTIF(daily_precipitation_mm < 0) AS negative_precip_corrections
FROM `dolomites-weather-thesis-2026.weather_dolomites.gold_era5_daily_grid_1976_2025`
GROUP BY year_start_date, year, latitude, longitude;
