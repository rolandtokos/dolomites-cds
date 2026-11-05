-- 01 - Historikus napi ERA5 Gold Grid tábla létrehozása.
-- Forrás: GCS-ből betöltött CSV-k (1976–2025); ez a DDL még NEM tölti be őket.
-- FONTOS: A CREATE TABLE IF NOT EXISTS a meglévő táblát nem írja felül.
CREATE TABLE IF NOT EXISTS
  `dolomites-weather-thesis-2026.weather_dolomites.gold_era5_daily_grid_1976_2025`
(
  date DATE NOT NULL,
  latitude FLOAT64 NOT NULL,
  longitude FLOAT64 NOT NULL,
  avg_temp_c FLOAT64,
  min_temp_c FLOAT64,
  max_temp_c FLOAT64,
  daily_precipitation_mm FLOAT64,
  avg_wind_speed_10m FLOAT64,
  max_wind_speed_10m FLOAT64,
  avg_u10 FLOAT64,
  avg_v10 FLOAT64,
  avg_surface_pressure_pa FLOAT64,
  hour_count INT64
)
PARTITION BY DATE_TRUNC(date, MONTH)
OPTIONS (
  description = 'Dolomitok ERA5 historikus napi racspontadatok, 1976-2025, 50 pont'
);
