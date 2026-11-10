-- Dolomitok ERA5 – évszakos csapadék-idősorok
-- Időszak: 1977–2025
-- December a következő év teléhez tartozik.
-- Az évszakos csapadék rácspontonként havi összegekből áll.
-- A regionális érték az 50 rácspont egyszerű átlaga.

WITH monthly AS (
    SELECT
        month_start_date,
        latitude,
        longitude,
        total_precipitation_mm,

        CASE
            WHEN EXTRACT(MONTH FROM month_start_date) = 12
                THEN EXTRACT(YEAR FROM month_start_date) + 1
            ELSE EXTRACT(YEAR FROM month_start_date)
        END AS season_year,

        CASE
            WHEN EXTRACT(MONTH FROM month_start_date) IN (12, 1, 2)
                THEN 'DJF'
            WHEN EXTRACT(MONTH FROM month_start_date) IN (3, 4, 5)
                THEN 'MAM'
            WHEN EXTRACT(MONTH FROM month_start_date) IN (6, 7, 8)
                THEN 'JJA'
            ELSE 'SON'
        END AS season

    FROM
        `dolomites-weather-thesis-2026.weather_dolomites.gold_era5_monthly_grid_1976_2025`
),

seasonal_grid AS (
    SELECT
        season_year,
        season,
        latitude,
        longitude,
        COUNT(*) AS months_present,
        SUM(total_precipitation_mm) AS seasonal_precipitation_mm

    FROM monthly

    WHERE season_year BETWEEN 1977 AND 2025

    GROUP BY
        season_year, season, latitude, longitude
),

seasonal_regional AS (
    SELECT
        season_year,
        season,
        COUNT(*) AS grid_points,
        AVG(seasonal_precipitation_mm) AS regional_precip_mm

    FROM seasonal_grid

    WHERE months_present = 3

    GROUP BY season_year, season
)

SELECT
    season_year,
    season,
    grid_points,
    regional_precip_mm

FROM seasonal_regional

ORDER BY season_year, season;