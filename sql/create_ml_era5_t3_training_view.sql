
-- ============================================================
-- DOLOMITES WEATHER
-- Vertex AI - T+3 hőmérséklet-előrejelzés
--
-- Tanítóadat-nézet létrehozása.
--
-- Bemenet: 21 jellemző a megfigyelés napjáig.
-- Célváltozó: hőmérséklet 3 nappal később.
--
-- Az időalapú train / validation / test
-- felosztást változatlanul megtartjuk.
-- ============================================================

CREATE OR REPLACE VIEW
  `dolomites-weather-thesis-2026.weather_dolomites.ml_era5_t3_training_view`
AS

SELECT
  -- Rekordazonosítók
  date,
  grid_id,

  -- Földrajzi jellemzők
  latitude,
  longitude,

  -- Aktuális napi meteorológiai jellemzők
  avg_temp_c,
  min_temp_c,
  max_temp_c,
  daily_precipitation_mm,
  avg_wind_speed_10m,
  avg_surface_pressure_pa,

  -- Korábbi napok értékei
  temp_lag_1,
  temp_lag_3,
  temp_lag_7,
  temp_lag_29,
  precip_lag_1,
  precip_lag_7,
  wind_lag_1,

  -- Időablakos aggregációk
  temp_mean_7d,
  temp_mean_30d,
  precip_sum_7d,

  -- Szezonalitás
  day_of_year_sin,
  day_of_year_cos,
  year,

  -- Három nappal későbbi hőmérséklet
  temp_t3_c AS target_temp_c,

  -- Időalapú adatfelosztás
  data_split

FROM
  `dolomites-weather-thesis-2026.weather_dolomites.ml_era5_daily_features`

WHERE
  -- Csak teljes célváltozóval rendelkező rekordok
  temp_t3_c IS NOT NULL

  -- Kizárólag az előre definiált adathalmazok
  AND data_split IN ('train', 'validation', 'test');
