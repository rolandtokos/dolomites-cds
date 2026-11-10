-- ============================================================
-- DOLOMITOK ERA5 – NYÁRI HŐMÉRSÉKLET ÉS CSAPADÉK
-- RÁCSPONTONKÉNTI KORRELÁCIÓ
-- ============================================================
--
-- Időszak: 1977–2025
-- 49 nyár × 50 ERA5-rácspont = 2450 megfigyelés
--
-- Vizsgálatok:
--   1. Eredeti Pearson-korreláció rácspontonként
--   2. Lineáris időtrend eltávolítása rácspontonként
--   3. Detrendelt Pearson-korreláció rácspontonként
--
-- FONTOS:
-- A detrendelést minden rácsponton külön végezzük.
-- A lekérdezés kizárólag olvasási művelet.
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
        year,
        latitude,
        longitude

    HAVING COUNT(*) = 3
),

grid_parameters AS (
    SELECT
        *,

        AVG(CAST(year AS FLOAT64)) OVER (
            PARTITION BY CAST(latitude AS STRING), CAST(longitude AS STRING)
        ) AS mean_year,

        AVG(summer_temp_c) OVER (
            PARTITION BY CAST(latitude AS STRING), CAST(longitude AS STRING)
        ) AS mean_temp_c,

        AVG(summer_precip_mm) OVER (
            PARTITION BY CAST(latitude AS STRING), CAST(longitude AS STRING)
        ) AS mean_precip_mm,

        SAFE_DIVIDE(
            COVAR_SAMP(
                CAST(year AS FLOAT64),
                summer_temp_c
            ) OVER (
                PARTITION BY CAST(latitude AS STRING), CAST(longitude AS STRING)
            ),

            VAR_SAMP(
                CAST(year AS FLOAT64)
            ) OVER (
                PARTITION BY CAST(latitude AS STRING), CAST(longitude AS STRING)
            )
        ) AS temp_slope,

        SAFE_DIVIDE(
            COVAR_SAMP(
                CAST(year AS FLOAT64),
                summer_precip_mm
            ) OVER (
                PARTITION BY CAST(latitude AS STRING), CAST(longitude AS STRING)
            ),

            VAR_SAMP(
                CAST(year AS FLOAT64)
            ) OVER (
                PARTITION BY CAST(latitude AS STRING), CAST(longitude AS STRING)
            )
        ) AS precip_slope

    FROM summer_grid
),

detrended AS (
    SELECT
        year,
        latitude,
        longitude,
        summer_temp_c,
        summer_precip_mm,

        summer_temp_c - (
            mean_temp_c
            + temp_slope * (year - mean_year)
        ) AS temp_detrended,

        summer_precip_mm - (
            mean_precip_mm
            + precip_slope * (year - mean_year)
        ) AS precip_detrended

    FROM grid_parameters
)

SELECT
    latitude,
    longitude,

    COUNT(*) AS years,

    CORR(
        summer_temp_c,
        summer_precip_mm
    ) AS raw_pearson_r,

    CORR(
        temp_detrended,
        precip_detrended
    ) AS detrended_pearson_r

FROM detrended

GROUP BY
    latitude,
    longitude

ORDER BY
    latitude,
    longitude;