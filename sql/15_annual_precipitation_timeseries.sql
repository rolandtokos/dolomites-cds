-- ============================================================
-- DOLOMITOK ERA5 – ÉVES CSAPADÉK-IDŐSOR
-- ============================================================
-- Időszak: 1976–2025
-- Forrás: éves ERA5 Gold Grid
--
-- Minden rácspont éves csapadékösszege szerepel.
-- A regionális érték az 50 rácspont egyszerű átlaga.
-- Mértékegység: mm/év.
-- A lekérdezés kizárólag olvas.
-- ============================================================

SELECT
    year,
    COUNT(*) AS grid_points,
    AVG(total_precipitation_mm) AS regional_precip_mm

FROM
    `dolomites-weather-thesis-2026.weather_dolomites.gold_era5_annual_grid_1976_2025`

WHERE
    year BETWEEN 1976 AND 2025

GROUP BY
    year

ORDER BY
    year;