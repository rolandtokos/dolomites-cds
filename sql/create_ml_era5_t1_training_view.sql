
-- ============================================================
-- DOLOMITES WEATHER
-- Vertex AI - T+1 napos tanítóadatok
--
-- Feature whitelist:
-- csak az előrejelzéskor ismert bemeneti változók.
--
-- Target:
-- következő nap átlaghőmérséklete (Celsius).
-- ============================================================

CREATE OR REPLACE VIEW
  `dolomites-weather-thesis-2026.weather_dolomites.ml_era5_t1_training_view`

OPTIONS (
  description = 'Vertex AI T+1 temperature training dataset'
)

AS

SELECT

  -- ==========================================================
  -- METAADATOK - NEM MODELLBEMENETEK
  -- ==========================================================

  date,
  grid_id,
  data_split,

  -- ==========================================================
  -- FÖLDRAJZI FEATURE-ÖK
  -- ==========================================================

  latitude,
  longitude,

  -- ==========================================================
  -- AKTUÁLIS NAPI METEOROLÓGIAI FEATURE-ÖK
  -- ==========================================================

  avg_temp_c,
  min_temp_c,
  max_temp_c,

  daily_precipitation_mm,
  avg_wind_speed_10m,
  avg_surface_pressure_pa,

  -- ==========================================================
  -- KÉSLELTETETT FEATURE-ÖK
  -- ==========================================================

  temp_lag_1,
  temp_lag_3,
  temp_lag_7,
  temp_lag_29,

  precip_lag_1,
  precip_lag_7,

  wind_lag_1,

  -- ==========================================================
  -- GÖRDÜLŐ STATISZTIKÁK
  -- ==========================================================

  temp_mean_7d,
  temp_mean_30d,
  precip_sum_7d,

  -- ==========================================================
  -- IDŐBELI FEATURE-ÖK
  -- ==========================================================

  day_of_year_sin,
  day_of_year_cos,
  year,

  -- ==========================================================
  -- CÉLVÁLTOZÓ
  -- ==========================================================

  temp_t1_c AS target_temp_c

FROM
  `dolomites-weather-thesis-2026.weather_dolomites.ml_era5_daily_features`;
