-- ============================================================
-- DOLOMITOK ERA5 – ÉVSZAKOS HŐMÉRSÉKLETI IDŐSOROK
-- ============================================================
--
-- Időszak: 1977–2025
-- DJF = tél, MAM = tavasz, JJA = nyár, SON = ősz
--
-- December a következő év teléhez tartozik.
-- A havi átlagokat a hónap napjainak számával súlyozzuk.
-- A regionális átlagban mind az 50 rácspont azonos súlyú.
--
-- Az eredmény évszakonként 49 éves érték.
-- ============================================================

WITH monthly AS (
    SELECT
        month_start_date,
        latitude,
        longitude,
        days_present,
        mean_temp_c,

        CASE
            WHEN EXTRACT(MONTH FROM month_start_date) = 12
                THEN EXTRACT(YEAR FROM month_start_date) + 1
            ELSE EXTRACT(YEAR FROM month_start_date)
        END AS season_year,

        CASE
            WHEN EXTRACT(MONTH FROM month_start_date)
                IN (12, 1, 2) THEN 'DJF'
            WHEN EXTRACT(MONTH FROM month_start_date)
                IN (3, 4, 5) THEN 'MAM'
            WHEN EXTRACT(MONTH FROM month_start_date)
                IN (6, 7, 8) THEN 'JJA'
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

        SAFE_DIVIDE(
            SUM(mean_temp_c * days_present),
            SUM(days_present)
        ) AS seasonal_mean_temp_c

    FROM monthly

    WHERE season_year BETWEEN 1977 AND 2025

    GROUP BY
        season_year,
        season,
        latitude,
        longitude
),

seasonal_regional AS (
    SELECT
        season_year,
        season,
        COUNT(*) AS grid_points,
        AVG(seasonal_mean_temp_c) AS regional_mean_temp_c

    FROM seasonal_grid

    WHERE months_present = 3

    GROUP BY season_year, season
)

SELECT
    season_year,
    season,
    grid_points,
    regional_mean_temp_c

FROM seasonal_regional

ORDER BY
    season_year,
    season;