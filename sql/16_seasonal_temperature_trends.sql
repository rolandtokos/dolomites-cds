-- ============================================================
-- DOLOMITOK ERA5 - EVSZAKOS HOMERSEKLETI TRENDEK
-- ============================================================
--
-- Idoszak: 1977-2025
-- Forras: historikus havi Gold Grid
--
-- DJF = tel   (december, januar, februar)
-- MAM = tavasz (marcius, aprilis, majus)
-- JJA = nyar  (junius, julius, augusztus)
-- SON = osz   (szeptember, oktober, november)
--
-- A december mindig a kovetkezo ev telehez tartozik.
-- Pelda: 1977 tele = 1976 december + 1977 januar/februar.
--
-- 1976 tele nem teljes, mert 1975 decembererol
-- nincs adatunk, ezert 1977-tol indulunk.
--
-- A havi homersekleteket a napok szamaval sulyozzuk,
-- majd az 50 racspont egyszeru atlagat kepezzuk.
--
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

        AVG(
            seasonal_mean_temp_c
        ) AS regional_mean_temp_c

    FROM seasonal_grid

    WHERE months_present = 3

    GROUP BY
        season_year,
        season
),

trends AS (
    SELECT
        season,

        COUNT(*) AS years,

        MIN(grid_points) AS min_grid_points,

        ROUND(
            10 * SAFE_DIVIDE(
                COVAR_SAMP(
                    CAST(season_year AS FLOAT64),
                    regional_mean_temp_c
                ),
                VAR_SAMP(
                    CAST(season_year AS FLOAT64)
                )
            ),
            4
        ) AS trend_c_per_decade,

        ROUND(
            POW(
                CORR(
                    CAST(season_year AS FLOAT64),
                    regional_mean_temp_c
                ),
                2
            ),
            4
        ) AS r_squared,

        ROUND(
            AVG(
                IF(
                    season_year BETWEEN 1977 AND 1986,
                    regional_mean_temp_c,
                    NULL
                )
            ),
            3
        ) AS first_decade_mean_c,

        ROUND(
            AVG(
                IF(
                    season_year BETWEEN 2016 AND 2025,
                    regional_mean_temp_c,
                    NULL
                )
            ),
            3
        ) AS last_decade_mean_c

    FROM seasonal_regional

    GROUP BY season
)

SELECT
    season,
    years,
    min_grid_points,
    trend_c_per_decade,
    r_squared,
    first_decade_mean_c,
    last_decade_mean_c,

    ROUND(
        last_decade_mean_c - first_decade_mean_c,
        3
    ) AS decade_difference_c

FROM trends

ORDER BY
    CASE season
        WHEN 'DJF' THEN 1
        WHEN 'MAM' THEN 2
        WHEN 'JJA' THEN 3
        WHEN 'SON' THEN 4
    END;