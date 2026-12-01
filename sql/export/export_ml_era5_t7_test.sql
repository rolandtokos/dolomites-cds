
-- ============================================================
-- DOLOMITES WEATHER
-- Vertex AI - T+7 TEST EXPORT
--
-- Forrás:
-- ml_era5_t7_training_view
--
-- Időszak:
-- 2021-01-01 - 2025-12-24
--
-- Elvárt rekordszám: 90950
-- Bemeneti jellemzők: 21
-- Célváltozó: target_temp_c (T+7)
--
-- FONTOS:
-- Ezeket az adatokat nem használjuk modelltanításhoz.
-- ============================================================

EXPORT DATA OPTIONS (
  uri = 'gs://dolomites-weather-thesis-2026-data/vertex-ai/datasets/t7/test/test-*.csv',
  format = 'CSV',
  overwrite = false,
  header = true
)
AS

SELECT
  -- Rekordazonosítók
  date,
  grid_id,

  -- Földrajzi jellemzők
  latitude,
  longitude,

  -- Aktuális meteorológiai adatok
  avg_temp_c,
  min_temp_c,
  max_temp_c,
  daily_precipitation_mm,
  avg_wind_speed_10m,
  avg_surface_pressure_pa,

  -- Késleltetett meteorológiai változók
  temp_lag_1,
  temp_lag_3,
  temp_lag_7,
  temp_lag_29,
  precip_lag_1,
  precip_lag_7,
  wind_lag_1,

  -- Mozgóablakos aggregációk
  temp_mean_7d,
  temp_mean_30d,
  precip_sum_7d,

  -- Szezonalitás
  day_of_year_sin,
  day_of_year_cos,
  year,

  -- Három nappal későbbi hőmérséklet
  target_temp_c

FROM
  `dolomites-weather-thesis-2026.weather_dolomites.ml_era5_t7_training_view`

WHERE
  data_split = 'test';
