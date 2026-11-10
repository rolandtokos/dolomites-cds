-- ============================================================
-- DOLOMITOK ERA5 – NYÁRI HŐMÉRSÉKLET ÉS CSAPADÉK
-- ============================================================
-- Időszak: 1977–2025
-- Évszak: JJA (június, július, augusztus)
--
-- Minden rácspontnál:
--   hőmérséklet = napi súlyozású nyári átlag
--   csapadék = három hónap összege
--
-- A regionális érték az 50 rácspont egyszerű átlaga.
-- A lekérdezés csak olvas.
-- ============================================================

WITH summer_grid AS (
    SELECT
        EXTRACT(YEAR FROM month_start_date) AS year,
        latitude,
        longitude,

        COUNT(*) AS months_present,

        SAFE_DIVIDE(
            SUM(mean_temp_c * days_present),
            SUM(days_present)
        ) AS summer_temp_c,

        SUM(total_precipitation_mm) AS summer_precip_mm

    FROM
        `dolomites-weather-thesis-2026.weather_dolomites.gold_era5_monthly_grid_1976_2025`

    WHERE
        month_start_date >= DATE '1977-01-01'
        AND month_start_date < DATE '2026-01-01'
        AND EXTRACT(MONTH FROM month_start_date)
            IN (6, 7, 8)

    GROUP BY
        year,
        latitude,
        longitude

    HAVING
        months_present = 3
)

SELECT
    year,
    COUNT(*) AS grid_points,
    AVG(summer_temp_c) AS mean_summer_temp_c,
    AVG(summer_precip_mm) AS mean_summer_precip_mm

FROM summer_grid

GROUP BY year

ORDER BY year;