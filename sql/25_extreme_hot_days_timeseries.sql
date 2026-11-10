-- ============================================================
-- DOLOMITOK ERA5 – SZÉLSŐSÉGESEN MELEG NAPOK IDŐSORA
-- ============================================================
--
-- Időszak: 1976–2025
-- Referencia: 1991–2020
--
-- Egy nap szélsőségesen meleg, ha a maximumhőmérséklet
-- meghaladja az adott rácspont és naptári hónap
-- referencia-időszaki 95. percentilisét.
--
-- Kimenet: 50 éves rekord.
-- Mértékegység: nap/év/rácspont.
-- ============================================================

WITH thresholds AS (
    SELECT DISTINCT
        latitude,
        longitude,
        EXTRACT(MONTH FROM date) AS calendar_month,

        PERCENTILE_CONT(
            max_temp_c,
            0.95
        ) OVER (
            PARTITION BY
                CAST(latitude AS STRING),
                CAST(longitude AS STRING),
                EXTRACT(MONTH FROM date)
        ) AS p95_max_temp_c

    FROM
        `dolomites-weather-thesis-2026.weather_dolomites.gold_era5_daily_grid_1976_2025`

    WHERE
        date >= DATE '1991-01-01'
        AND date < DATE '2021-01-01'
),

annual_grid AS (
    SELECT
        EXTRACT(YEAR FROM d.date) AS year,
        d.latitude,
        d.longitude,

        COUNT(*) AS days_present,

        COUNTIF(
            d.max_temp_c > t.p95_max_temp_c
        ) AS extreme_hot_days

    FROM
        `dolomites-weather-thesis-2026.weather_dolomites.gold_era5_daily_grid_1976_2025` AS d

    INNER JOIN thresholds AS t
        ON d.latitude = t.latitude
        AND d.longitude = t.longitude
        AND EXTRACT(MONTH FROM d.date) = t.calendar_month

    GROUP BY
        year,
        d.latitude,
        d.longitude
)

SELECT
    year,
    COUNT(*) AS grid_points,

    SUM(days_present) AS source_daily_records,

    AVG(extreme_hot_days)
        AS mean_hot_days_per_grid

FROM annual_grid

GROUP BY year

ORDER BY year;