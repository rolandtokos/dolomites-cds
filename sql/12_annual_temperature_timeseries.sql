-- Dolomitok ERA5 – éves átlaghőmérsékletek
-- Időszak: 1976–2025
--
-- Az 50 ERA5-rácspont azonos súlyt kap
-- az éves térségi átlaghőmérsékletben.
--
-- A lekérdezés csak olvasási művelet.

SELECT
    year,
    AVG(mean_temp_c) AS regional_mean_temp_c

FROM
    `dolomites-weather-thesis-2026.weather_dolomites.gold_era5_annual_grid_1976_2025`

GROUP BY
    year

ORDER BY
    year;