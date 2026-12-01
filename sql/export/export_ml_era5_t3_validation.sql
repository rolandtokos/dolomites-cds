
-- ============================================================
-- DOLOMITES WEATHER
-- Vertex AI - T+3 VALIDATION EXPORT
--
-- Forrás:
-- ml_era5_t3_training_view
--
-- Időszak:
-- 2016-01-01 - 2020-12-24
--
-- Elvárt rekordszám: 91000
--
-- Bemeneti jellemzők: 21
-- Célváltozó: target_temp_c (T+3)
-- ============================================================

EXPORT DATA OPTIONS (
  uri = 'gs://dolomites-weather-thesis-2026-data/vertex-ai/datasets/t3/validation/validation-*.csv',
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

  -- Késleltetett változók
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

  -- Három nappal későbbi célhőmérséklet
  target_temp_c

FROM
  `dolomites-weather-thesis-2026.weather_dolomites.ml_era5_t3_training_view`

WHERE
  data_split = 'validation';
