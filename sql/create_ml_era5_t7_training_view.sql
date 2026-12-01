
-- ============================================================
-- DOLOMITES WEATHER
-- Vertex AI - T+7 homerseklet-elorejelzes
--
-- Cel: het nappal kesobbi atlaghomerseklet becslese.
--
-- Bemenet: ugyanaz a 21 meteorologiai jellemzo,
-- amelyet a T+1 es T+3 modellnel hasznaltunk.
--
-- Celvaltozo: temp_t7_c -> target_temp_c
-- ============================================================

CREATE OR REPLACE VIEW
  `dolomites-weather-thesis-2026.weather_dolomites.ml_era5_t7_training_view`
AS

SELECT
  -- Rekordazonositok
  date,
  grid_id,

  -- Foldrajzi jellemzok
  latitude,
  longitude,

  -- Aktualis napi meteorologiai jellemzok
  avg_temp_c,
  min_temp_c,
  max_temp_c,
  daily_precipitation_mm,
  avg_wind_speed_10m,
  avg_surface_pressure_pa,

  -- Korabbi napok ertekei
  temp_lag_1,
  temp_lag_3,
  temp_lag_7,
  temp_lag_29,
  precip_lag_1,
  precip_lag_7,
  wind_lag_1,

  -- Mozgoablakos jellemzok
  temp_mean_7d,
  temp_mean_30d,
  precip_sum_7d,

  -- Szezonalitas
  day_of_year_sin,
  day_of_year_cos,
  year,

  -- Het nappal kesobbi homerseklet
  temp_t7_c AS target_temp_c,

  -- Idobeli adatfelosztas
  data_split

FROM
  `dolomites-weather-thesis-2026.weather_dolomites.ml_era5_daily_features`

WHERE
  temp_t7_c IS NOT NULL

  AND data_split IN (
    'train',
    'validation',
    'test'
  );
