
-- ============================================================
-- DOLOMITES WEATHER
-- Vertex AI - T+1 CSV export ellenőrzése
--
-- Cél:
-- Cloud Storage CSV-fájlok ellenőrzése BigQueryből.
--
-- Elvárt rekordszám: 728700
-- ============================================================

-- 1. Külső tábla létrehozása a Cloud Storage CSV-khez.

CREATE OR REPLACE EXTERNAL TABLE
  `dolomites-weather-thesis-2026.weather_dolomites.ml_era5_t1_train_export_check`
(
  date DATE,
  grid_id STRING,

  latitude FLOAT64,
  longitude FLOAT64,

  avg_temp_c FLOAT64,
  min_temp_c FLOAT64,
  max_temp_c FLOAT64,

  daily_precipitation_mm FLOAT64,
  avg_wind_speed_10m FLOAT64,
  avg_surface_pressure_pa FLOAT64,

  temp_lag_1 FLOAT64,
  temp_lag_3 FLOAT64,
  temp_lag_7 FLOAT64,
  temp_lag_29 FLOAT64,

  precip_lag_1 FLOAT64,
  precip_lag_7 FLOAT64,

  wind_lag_1 FLOAT64,

  temp_mean_7d FLOAT64,
  temp_mean_30d FLOAT64,
  precip_sum_7d FLOAT64,

  day_of_year_sin FLOAT64,
  day_of_year_cos FLOAT64,
  year INT64,

  target_temp_c FLOAT64
)

OPTIONS (
  format = 'CSV',

  uris = [
    'gs://dolomites-weather-thesis-2026-data/vertex-ai/datasets/t1/train/train-*.csv'
  ],

  -- Minden CSV-fájl első sora fejléc.
  skip_leading_rows = 1
);

-- ============================================================
-- 2. EXPORTÁLT REKORDOK ELLENŐRZÉSE
-- ============================================================

SELECT
  COUNT(*) AS exported_records,

  COUNT(DISTINCT grid_id) AS grid_count,

  COUNT(DISTINCT CONCAT(
    CAST(date AS STRING),
    '|',
    grid_id
  )) AS unique_date_grid_pairs,

  MIN(date) AS first_date,
  MAX(date) AS last_date,

  COUNTIF(target_temp_c IS NULL) AS null_targets

FROM
  `dolomites-weather-thesis-2026.weather_dolomites.ml_era5_t1_train_export_check`;
