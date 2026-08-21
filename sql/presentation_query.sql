-- ============================================================
-- BigQuery prezentációs lekérdezés
-- Projekt: dolomites-weather-thesis-2026
-- Dataset: weather_dolomites
-- Tábla: gold_era5_daily_weather
-- ============================================================

SELECT
  date AS datum,
  ROUND(avg_temp_c, 2) AS atlag_homerseklet_c,
  ROUND(min_temp_c, 2) AS minimum_homerseklet_c,
  ROUND(max_temp_c, 2) AS maximum_homerseklet_c,
  ROUND(avg_wind_speed_10m, 2) AS atlagos_szel_mps,
  ROUND(avg_precipitation_mm, 3) AS atlagos_csapadek_mm,
  row_count AS rekordok_szama
FROM `dolomites-weather-thesis-2026.weather_dolomites.gold_era5_daily_weather`
ORDER BY date;