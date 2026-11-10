-- ============================================================
-- DOLOMITOK ERA5 – ÉVSZAKOS CSAPADÉKTRENDEK
-- ============================================================
--
-- Időszak: 1977–2025 (49 teljes évszakév)
-- Forrás: historikus havi Gold Grid
--
-- DJF = tél, MAM = tavasz
-- JJA = nyár, SON = ősz
--
-- December a következő év teléhez tartozik.
-- Példa: 1977 tele = 1976.12 + 1977.01 + 1977.02
--
-- A csapadékot évszakonként összegezzük rácspontonként,
-- majd az 50 rácspont átlagát vesszük.
-- Mértékegység: mm/évszak és mm/évtized.
-- ============================================================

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

        SUM(total_precipitation_mm)
            AS seasonal_precipitation_mm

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

        AVG(seasonal_precipitation_mm)
            AS regional_precipitation_mm

    FROM seasonal_grid

    WHERE months_present = 3

    GROUP BY
        season_year,
        season
)

SELECT
    season,

    COUNT(*) AS years,

    MIN(grid_points) AS min_grid_points,

    ROUND(
        AVG(regional_precipitation_mm),
        2
    ) AS mean_seasonal_precip_mm,

    ROUND(
        10 * SAFE_DIVIDE(
            COVAR_SAMP(
                CAST(season_year AS FLOAT64),
                regional_precipitation_mm
            ),
            VAR_SAMP(
                CAST(season_year AS FLOAT64)
            )
        ),
        3
    ) AS trend_mm_per_decade,

    ROUND(
        POW(
            CORR(
                CAST(season_year AS FLOAT64),
                regional_precipitation_mm
            ),
            2
        ),
        4
    ) AS r_squared,

    ROUND(
        AVG(
            IF(
                season_year BETWEEN 1977 AND 1986,
                regional_precipitation_mm,
                NULL
            )
        ),
        2
    ) AS first_decade_mean_mm,

    ROUND(
        AVG(
            IF(
                season_year BETWEEN 2016 AND 2025,
                regional_precipitation_mm,
                NULL
            )
        ),
        2
    ) AS last_decade_mean_mm

FROM seasonal_regional

GROUP BY season

ORDER BY
    CASE season
        WHEN 'DJF' THEN 1
        WHEN 'MAM' THEN 2
        WHEN 'JJA' THEN 3
        WHEN 'SON' THEN 4
    END;