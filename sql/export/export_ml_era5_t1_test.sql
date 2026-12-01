
-- ============================================================
-- DOLOMITES WEATHER
-- Vertex AI - T+1 test data export
--
-- Forrás:
-- ml_era5_t1_training_view
--
-- Adathalmaz:
-- TEST (2021-2025)
--
-- Elvárt rekordszám: 90950
--
-- Cél:
-- BigQuery -> Cloud Storage
--
-- A tesztadatokat kizárólag a végső
-- modellkiértékeléshez használjuk.
-- ============================================================

EXPORT DATA OPTIONS (

  uri = 'gs://dolomites-weather-thesis-2026-data/vertex-ai/datasets/t1/test/test-*.csv',

  format = 'CSV',

  overwrite = true,

  header = true

)

AS

SELECT

  -- ==========================================================
  -- METAADATOK - NEM MODELLBEMENETEK
  -- ==========================================================

  date,
  grid_id,

  -- ==========================================================
  -- FÖLDRAJZI FEATURE-ÖK
  -- ==========================================================

  latitude,
  longitude,

  -- ==========================================================
  -- AKTUÁLIS METEOROLÓGIAI FEATURE-ÖK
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
  -- SZEZONÁLIS FEATURE-ÖK
  -- ==========================================================

  day_of_year_sin,
  day_of_year_cos,
  year,

  -- ==========================================================
  -- CÉLVÁLTOZÓ - T+1
  -- ==========================================================

  target_temp_c

FROM
  `dolomites-weather-thesis-2026.weather_dolomites.ml_era5_t1_training_view`

WHERE
  data_split = 'test';
