-- ============================================================
-- DOLOMITOK ERA5 – NYARI HOMERSEKLET ES CSAPADEK KAPCSOLATA
-- ============================================================
--
-- Idoszak: 1977–2025
-- Evszak: JJA (junius, julius, augusztus)
--
-- A nyari atlaghomersekletet a napok szamaval sulyozzuk.
-- A nyari csapadekot osszegezzuk.
-- Mindketto az 50 racspont egyszeru teruleti atlaga.
--
-- Vizsgalat:
--   1. Pearson-korrelacio az eredeti idosorokon
--   2. Pearson-korrelacio linearis detrendeles utan
--
-- A lekerdezes nem modosit adatokat.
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

        SUM(total_precipitation_mm)
            AS summer_precip_mm

    FROM
        `dolomites-weather-thesis-2026.weather_dolomites.gold_era5_monthly_grid_1976_2025`

    WHERE
        month_start_date >= DATE '1977-01-01'
        AND month_start_date < DATE '2026-01-01'
        AND EXTRACT(MONTH FROM month_start_date)
            IN (6, 7, 8)

    GROUP BY
        year, latitude, longitude

    HAVING
        months_present = 3
),

summer_yearly AS (
    SELECT
        year,
        COUNT(*) AS grid_points,

        AVG(summer_temp_c) AS mean_temp_c,

        AVG(summer_precip_mm) AS mean_precip_mm

    FROM summer_grid

    GROUP BY year
),

regression_parameters AS (
    SELECT
        *,

        AVG(CAST(year AS FLOAT64)) OVER ()
            AS mean_year,

        AVG(mean_temp_c) OVER ()
            AS overall_mean_temp_c,

        AVG(mean_precip_mm) OVER ()
            AS overall_mean_precip_mm,

        SAFE_DIVIDE(
            COVAR_SAMP(
                CAST(year AS FLOAT64),
                mean_temp_c
            ) OVER (),
            VAR_SAMP(
                CAST(year AS FLOAT64)
            ) OVER ()
        ) AS temp_slope,

        SAFE_DIVIDE(
            COVAR_SAMP(
                CAST(year AS FLOAT64),
                mean_precip_mm
            ) OVER (),
            VAR_SAMP(
                CAST(year AS FLOAT64)
            ) OVER ()
        ) AS precip_slope

    FROM summer_yearly
),

detrended AS (
    SELECT
        year,
        grid_points,
        mean_temp_c,
        mean_precip_mm,

        mean_temp_c - (
            overall_mean_temp_c
            + temp_slope * (year - mean_year)
        ) AS temp_detrended,

        mean_precip_mm - (
            overall_mean_precip_mm
            + precip_slope * (year - mean_year)
        ) AS precip_detrended

    FROM regression_parameters
)

SELECT
    COUNT(*) AS years,

    MIN(grid_points) AS min_grid_points,

    ROUND(
        AVG(mean_temp_c), 3
    ) AS mean_summer_temp_c,

    ROUND(
        AVG(mean_precip_mm), 2
    ) AS mean_summer_precip_mm,

    ROUND(
        CORR(mean_temp_c, mean_precip_mm),
        4
    ) AS raw_pearson_r,

    ROUND(
        CORR(temp_detrended, precip_detrended),
        4
    ) AS detrended_pearson_r

FROM detrended;