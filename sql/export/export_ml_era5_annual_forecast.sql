
-- ============================================================
-- DOLOMITES WEATHER
-- Vertex AI - 2027-2031 eves homerseklet-elorejelzes
--
-- Historikus ML-adatkeszlet exportalasa
-- Idoszak: 1976-2025
-- Racspontok: 50
-- Rekordok: 2500
--
-- A tanitasi es visszatesztelesi idoszakokat
-- kesobb a Python-program valasztja szet.
-- ============================================================

EXPORT DATA OPTIONS (
  uri = 'gs://dolomites-weather-thesis-2026-data/vertex-ai/datasets/annual_forecast/v1/annual-*.csv',
  format = 'CSV',
  overwrite = false,
  header = true
)
AS

SELECT
  year,
  grid_id,
  latitude,
  longitude,
  target_temp_c

FROM
  `dolomites-weather-thesis-2026.weather_dolomites.ml_era5_annual_forecast_view`

ORDER BY
  grid_id,
  year;
