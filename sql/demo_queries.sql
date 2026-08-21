-- ============================================================
-- ERA5 GCP PIPELINE DEMO QUERIES
-- Project: dolomites-weather-thesis-2026
-- Dataset: weather_dolomites
-- ============================================================

-- 1. Gold napi időjárási tábla megtekintése
SELECT
  date,
  avg_temp_c,
  min_temp_c,
  max_temp_c,
  avg_wind_speed_10m,
  avg_precipitation_mm,
  row_count
FROM `dolomites-weather-thesis-2026.weather_dolomites.gold_era5_daily_weather`
ORDER BY date;


-- 2. Összefoglaló statisztikák a vizsgált időszakra
SELECT
  COUNT(*) AS days_count,
  ROUND(AVG(avg_temp_c), 2) AS period_avg_temp_c,
  ROUND(MIN(min_temp_c), 2) AS period_min_temp_c,
  ROUND(MAX(max_temp_c), 2) AS period_max_temp_c,
  ROUND(AVG(avg_wind_speed_10m), 2) AS period_avg_wind_speed_10m,
  ROUND(SUM(avg_precipitation_mm), 3) AS period_total_avg_precipitation_mm
FROM `dolomites-weather-thesis-2026.weather_dolomites.gold_era5_daily_weather`;


-- 3. Silver tábla rácsponti minta
SELECT
  valid_time,
  latitude,
  longitude,
  t2m_c,
  wind_speed_10m,
  tp_mm
FROM `dolomites-weather-thesis-2026.weather_dolomites.silver_era5_hourly_grid`
ORDER BY valid_time, latitude, longitude
LIMIT 20;


-- 4. Napi csapadék és hőmérséklet együtt
SELECT
  date,
  avg_temp_c,
  avg_precipitation_mm
FROM `dolomites-weather-thesis-2026.weather_dolomites.gold_era5_daily_weather`
ORDER BY date;


-- 5. Rácspontok száma és sorok ellenőrzése a Silver táblában
SELECT
  COUNT(*) AS total_rows,
  COUNT(DISTINCT CONCAT(CAST(latitude AS STRING), "_", CAST(longitude AS STRING))) AS grid_points,
  COUNT(DISTINCT valid_time) AS hourly_timestamps
FROM `dolomites-weather-thesis-2026.weather_dolomites.silver_era5_hourly_grid`;