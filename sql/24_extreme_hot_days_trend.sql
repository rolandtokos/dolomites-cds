-- ============================================================
-- DOLOMITOK ERA5 – SZÉLSŐSÉGESEN MELEG NAPOK
-- ============================================================
--
-- Vizsgált időszak: 1976–2025
-- Referencia-időszak: 1991–2020
--
-- Definíció:
--   Napi maximumhőmérséklet > havi 95. percentilis
--
-- A referencia-küszöb külön készül:
--   - minden ERA5-rácspontra
--   - minden naptári hónapra
--
-- Az eredmény egy rácspontra jutó éves
-- szélsőségesen meleg napok átlagos száma.
--
-- A lekérdezés kizárólag olvas.
-- ============================================================

WITH reference_thresholds AS (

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
        ) AS monthly_p95_c

    FROM
        `dolomites-weather-thesis-2026.weather_dolomites.gold_era5_daily_grid_1976_2025`

    WHERE
        date >= DATE '1991-01-01'
        AND date < DATE '2021-01-01'
),

classified_days AS (

    SELECT
        EXTRACT(YEAR FROM d.date) AS year,
        d.latitude,
        d.longitude,

        d.max_temp_c > r.monthly_p95_c
            AS is_extreme_hot_day

    FROM
        `dolomites-weather-thesis-2026.weather_dolomites.gold_era5_daily_grid_1976_2025` AS d

    INNER JOIN reference_thresholds AS r

        ON d.latitude = r.latitude
        AND d.longitude = r.longitude

        AND EXTRACT(MONTH FROM d.date)
            = r.calendar_month
),

annual_grid AS (

    SELECT
        year,
        latitude,
        longitude,

        COUNT(*) AS observed_days,

        COUNTIF(is_extreme_hot_day)
            AS extreme_hot_days

    FROM classified_days

    GROUP BY
        year,
        latitude,
        longitude
),

annual_regional AS (

    SELECT
        year,

        COUNT(*) AS grid_points,

        SUM(observed_days) AS source_records,

        AVG(extreme_hot_days)
            AS mean_hot_days_per_grid

    FROM annual_grid

    GROUP BY year
)

SELECT
    COUNT(*) AS years,

    MIN(grid_points) AS min_grid_points,

    SUM(source_records) AS source_daily_records,

    ROUND(
        AVG(
            IF(
                year BETWEEN 1976 AND 1985,
                mean_hot_days_per_grid,
                NULL
            )
        ),
        2
    ) AS mean_hot_days_1976_1985,

    ROUND(
        AVG(
            IF(
                year BETWEEN 2016 AND 2025,
                mean_hot_days_per_grid,
                NULL
            )
        ),
        2
    ) AS mean_hot_days_2016_2025,

    ROUND(
        AVG(
            IF(
                year BETWEEN 2016 AND 2025,
                mean_hot_days_per_grid,
                NULL
            )
        )
        -
        AVG(
            IF(
                year BETWEEN 1976 AND 1985,
                mean_hot_days_per_grid,
                NULL
            )
        ),
        2
    ) AS decade_difference_days,

    ROUND(
        10 * SAFE_DIVIDE(
            COVAR_SAMP(
                CAST(year AS FLOAT64),
                mean_hot_days_per_grid
            ),
            VAR_SAMP(CAST(year AS FLOAT64))
        ),
        3
    ) AS trend_hot_days_per_decade,

    ROUND(
        AVG(
            IF(
                year BETWEEN 1991 AND 2020,
                mean_hot_days_per_grid,
                NULL
            )
        ),
        2
    ) AS baseline_mean_hot_days,

    COUNTIF(
        grid_points != 50
        OR source_records !=
            DATE_DIFF(
                DATE(year + 1, 1, 1),
                DATE(year, 1, 1),
                DAY
            ) * 50
    ) AS incomplete_years

FROM annual_regional;