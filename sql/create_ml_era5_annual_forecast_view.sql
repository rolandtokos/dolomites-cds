
-- ============================================================
-- DOLOMITES WEATHER
-- Vertex AI - 2027-2031 klimatologiai elorejelzes
--
-- Historikus eves homersekleti adatnezet.
--
-- Adatforras: BigQuery Gold annual grid
-- Idoszak: 1976-2025
-- Racspontok: 50
-- Elvart rekordszam: 2500
--
-- Celvaltozo:
--   target_temp_c - eves atlaghomerseklet
--
-- A jovobeli meteorologiai valtozok nem szerepelnek
-- bemenetkent, mert a becsles idejen nem ismertek.
--
-- Az idorendi backtesting kesobb, a Python
-- tanitoprogramban tortenik.
-- ============================================================

CREATE OR REPLACE VIEW
  `dolomites-weather-thesis-2026.weather_dolomites.ml_era5_annual_forecast_view`
AS

SELECT
  year,

  -- Stabil racspontazonosito koordinatak alapjan
  FORMAT(
    '%.6f|%.6f',
    latitude,
    longitude
  ) AS grid_id,

  latitude,
  longitude,

  -- Elorejelzendo eves homerseklet
  mean_temp_c AS target_temp_c,

  -- Eredeti eves adatminosegi mezok
  days_present,
  hours_present

FROM
  `dolomites-weather-thesis-2026.weather_dolomites.gold_era5_annual_grid_1976_2025`

WHERE
  year BETWEEN 1976 AND 2025
  AND mean_temp_c IS NOT NULL;
