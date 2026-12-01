
-- ============================================================
-- DOLOMITES WEATHER
-- Vertex AI - T+7 TRAIN EXPORT
--
-- Forras: ml_era5_t7_training_view
-- Idoszak: 1976-01-30 - 2015-12-24
-- Elvart rekordszam: 728700
-- Bemeneti jellemzok: 21
-- Celvaltozo: target_temp_c (T+7)
--
-- A tesztadatokat NEM hasznaljuk tanitashoz.
-- ============================================================

EXPORT DATA OPTIONS (
  uri = 'gs://dolomites-weather-thesis-2026-data/vertex-ai/datasets/t7/train/train-*.csv',
  format = 'CSV',
  overwrite = false,
  header = true
)
AS

SELECT
  -- Rekordazonositok
  date,
  grid_id,

  -- Foldrajzi jellemzok
  latitude,
  longitude,

  -- Aktualis napi meteorologiai adatok
  avg_temp_c,
  min_temp_c,
  max_temp_c,
  daily_precipitation_mm,
  avg_wind_speed_10m,
  avg_surface_pressure_pa,

  -- Korabbi napok meteorologiai adatai
  temp_lag_1,
  temp_lag_3,
  temp_lag_7,
  temp_lag_29,
  precip_lag_1,
  precip_lag_7,
  wind_lag_1,

  -- Mozgoablakos aggregaciok
  temp_mean_7d,
  temp_mean_30d,
  precip_sum_7d,

  -- Szezonalitas
  day_of_year_sin,
  day_of_year_cos,
  year,

  -- Het nappal kesobbi atlaghomerseklet
  target_temp_c

FROM
  `dolomites-weather-thesis-2026.weather_dolomites.ml_era5_t7_training_view`

WHERE
  data_split = 'train';
